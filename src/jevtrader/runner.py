"""24/7 paper-trading runner on live Hyperliquid or dYdX data.

  python -m jevtrader.runner --venue dydx --coins BTC-USD,ETH-USD --stub

  python -m jevtrader.runner                 # Jev if TYPESAFE_API_KEY is set, else stub
  python -m jevtrader.runner --stub --minutes 5

Writes var/decisions.jsonl, var/escalations.jsonl, var/heartbeat.json.
Touch var/KILL to trip the kill switch (positions are then flattened).
Live order routing is not implemented; JEV_LIVE=1 makes the runner refuse to start.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .calendar_gate import CalendarGate, load_events
from .calibration import BinnedCalibrator
from .execution import PaperBroker
from .jev_client import JevHTTP, RuleBasedStub
from .loop import Agent
from .risk import KillSwitch, RiskManager

ROOT = Path(__file__).resolve().parents[2]


def load_theses(schema_dir: Path = ROOT / "research" / "schemas") -> dict[str, str]:
    """coin -> thesis, for schemas that target a single tradable coin."""
    out = {}
    for p in sorted(glob.glob(str(schema_dir / "*.json"))):
        s = json.load(open(p))
        if s.get("coin"):
            out[s["coin"]] = s["thesis"]
    return out


def build_agent(log_dir: str = "var", use_stub: bool = False, cash: float = 10_000.0,
                walk_book: bool = False) -> Agent:
    os.makedirs(log_dir, exist_ok=True)
    if use_stub or not os.environ.get("TYPESAFE_API_KEY"):
        model = RuleBasedStub()
    else:
        model = JevHTTP()
    calib_path = os.path.join(log_dir, "calibrator.json")
    calib = BinnedCalibrator.load(open(calib_path).read()) if os.path.exists(calib_path) \
        else BinnedCalibrator()
    events = ROOT / "research" / "events.json"
    cal = CalendarGate(load_events(str(events)) if events.exists() else [])
    risk = RiskManager(kill=KillSwitch(os.path.join(log_dir, "KILL")))
    return Agent(model, PaperBroker(cash), risk, calib, load_theses(),
                 log_path=os.path.join(log_dir, "decisions.jsonl"), calendar=cal,
                 overrides_path=os.path.join(log_dir, "overrides.json"), walk_book=walk_book)


def _utc_day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def run(agent: Agent, coins: list[str], interval_s: float, minutes: float | None,
        log_dir: str, venue: str = "hyperliquid") -> dict:
    if venue == "dydx":
        from .venues.dydx import DydxFeed
        feed = DydxFeed(coins)
    else:
        from .venues.hyperliquid import HyperliquidFeed
        feed = HyperliquidFeed(coins)
    end = time.time() + minutes * 60 if minutes else float("inf")
    day = _utc_day(int(time.time() * 1000))
    stats = {"ticks": 0, "errors": 0, "actions": {}}
    while time.time() < end:
        now = int(time.time() * 1000)
        if _utc_day(now) != day:
            day = _utc_day(now)
            agent.new_day()
        for c in coins:
            try:
                book, trades = feed.poll(c)
                for t in trades:
                    agent.engine.on_trade(t)
                st = agent.engine.symbols.get(c)
                if st is None or book.event_ts_ms > st.last_event_ts:
                    agent.engine.on_book(book)
                rec = agent.tick(c, int(time.time() * 1000))
                stats["ticks"] += 1
                stats["actions"][rec["action"]] = stats["actions"].get(rec["action"], 0) + 1
            except Exception as ex:          # keep running; every error is logged
                stats["errors"] += 1
                with open(os.path.join(log_dir, "errors.log"), "a") as f:
                    f.write(f"{now} {c} {type(ex).__name__}: {ex}\n")
        marks = agent._marks()
        hb = {"ts": int(time.time() * 1000), "equity": round(agent.broker.equity(marks), 2),
              "positions": agent.broker.positions, "kill": agent.risk.kill.reason, **stats}
        tmp = os.path.join(log_dir, "heartbeat.json.tmp")
        json.dump(hb, open(tmp, "w"))
        os.replace(tmp, os.path.join(log_dir, "heartbeat.json"))
        time.sleep(interval_s)
    return stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--coins", default=None, help="comma list; default = coins with a schema")
    ap.add_argument("--interval", type=float, default=60.0, help="seconds between ticks")
    ap.add_argument("--minutes", type=float, default=None, help="stop after N minutes")
    ap.add_argument("--stub", action="store_true", help="use the rule-based stub, not Jev")
    ap.add_argument("--var", default="var")
    ap.add_argument("--venue", default="hyperliquid", choices=["hyperliquid", "dydx"])
    a = ap.parse_args()
    if os.environ.get("JEV_LIVE") == "1":
        sys.exit("Live order routing is not implemented. Unset JEV_LIVE to paper trade.")
    agent = build_agent(a.var, a.stub, walk_book=True)
    coins = a.coins.split(",") if a.coins else sorted(agent.theses)
    for c in coins:                  # BTC-USD falls back to the BTC thesis, else generic
        agent.theses.setdefault(c, agent.theses.get(c.split("-")[0],
                                f"{c}: short-horizon momentum confirmed by order flow"))
    print(f"venue={a.venue} model={type(agent.model).__name__} coins={coins} interval={a.interval}s", flush=True)
    print(json.dumps(run(agent, coins, a.interval, a.minutes, a.var, a.venue)))


if __name__ == "__main__":
    main()
