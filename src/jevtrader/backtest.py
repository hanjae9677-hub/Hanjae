"""Record live market data and replay it through the exact live code path.

Record:  python -m jevtrader.backtest record BTC,ETH,HYPE var/tape.jsonl --minutes 60
Replay:  python -m jevtrader.backtest replay var/tape.jsonl --out var/bt

Replay feeds events in receive-time order and ticks the Agent at each book
update, so the backtest uses Agent.tick unchanged (no separate sim logic).
Fills are paper fills at the recorded touch plus modelled slippage, which is
optimistic: treat a backtest as an upper bound.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from dataclasses import asdict

from .state_engine import BookUpdate, Trade


def record(coins: list[str], path: str, minutes: float, interval_s: float = 2.0) -> int:
    from .venues.hyperliquid import HyperliquidFeed
    feed = HyperliquidFeed(coins)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    n, end = 0, time.time() + minutes * 60
    with open(path, "a") as f:
        while time.time() < end:
            for c in coins:
                try:
                    book, trades = feed.poll(c)
                except Exception as ex:          # network blip: log and keep going
                    f.write(json.dumps({"kind": "error", "coin": c, "err": repr(ex)}) + "\n")
                    continue
                for t in trades:
                    f.write(json.dumps({"kind": "trade", **asdict(t)}) + "\n")
                f.write(json.dumps({"kind": "book", **asdict(book)}) + "\n")
                n += 1
            f.flush()
            time.sleep(interval_s)
    return n


def load_tape(path: str):
    events = []
    with open(path) as f:
        for line in f:
            r = json.loads(line)
            k = r.pop("kind")
            if k == "book":
                r["bids"] = tuple(tuple(x) for x in r["bids"])
                r["asks"] = tuple(tuple(x) for x in r["asks"])
                events.append(BookUpdate(**r))
            elif k == "trade":
                events.append(Trade(**r))
    events.sort(key=lambda e: (e.recv_ts_ms, 0 if isinstance(e, Trade) else 1))
    return events


def replay(tape: str, agent, tick_every_ms: int = 60_000) -> dict:
    """Tick each symbol at most once per tick_every_ms of tape time."""
    last_tick: dict[str, int] = {}
    n_ticks = 0
    for e in load_tape(tape):
        if isinstance(e, Trade):
            agent.engine.on_trade(e)
            continue
        st = agent.engine.symbols.get(e.symbol)
        if st and st.last_event_ts >= e.event_ts_ms:
            continue                              # duplicate or stale snapshot
        agent.engine.on_book(e)
        if e.recv_ts_ms - last_tick.get(e.symbol, -10**18) >= tick_every_ms:
            agent.tick(e.symbol, e.recv_ts_ms)
            last_tick[e.symbol] = e.recv_ts_ms
            n_ticks += 1
    marks = agent._marks()
    return {"ticks": n_ticks, "equity": agent.broker.equity(marks),
            "positions": dict(agent.broker.positions)}


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("coins"); r.add_argument("path")
    r.add_argument("--minutes", type=float, default=60)
    p = sub.add_parser("replay")
    p.add_argument("tape"); p.add_argument("--out", default="var/bt")
    p.add_argument("--tick-ms", type=int, default=60_000)
    a = ap.parse_args()
    if a.cmd == "record":
        print(record(a.coins.split(","), a.path, a.minutes))
    else:
        from .runner import build_agent
        agent = build_agent(log_dir=a.out, use_stub=True)
        print(json.dumps(replay(a.tape, agent, a.tick_ms), indent=2))


if __name__ == "__main__":
    main()
