"""Historical backtest from Hyperliquid candles through the unchanged Agent.tick.

Usage:
  python3 scripts/candle_backtest.py OUT_DIR --coins BTC,ETH --days 30 --interval 15m
  python3 scripts/candle_backtest.py OUT_DIR --suite      # 4 asset classes, 30d, 15m

The public API serves only the most recent 5000 candles per interval, so 30 days
needs 15m bars. Historical L2 books and trades are not available, so each candle
becomes:
  - a book at the candle close: mid=close, spread = the coin's live spread
    measured once at run time (floored at 0.5 bps), 5 equal-size levels per
    side -> imb_l5 is always 0 (unknown)
  - two synthetic trades: buy volume = vol*(close-low)/(high-low), sell = rest
For bars longer than 1m the state engine's return/vol window is widened to two
bars, so the field named ret_5m is really a 2-bar return. Needs
var-demo/calibrator.json (an ASSUMED 60% win-rate calibrator, not a measured one).
"""
import argparse, json, os, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from jevtrader.state_engine import BookUpdate, StateEngine, Trade  # noqa: E402
from jevtrader.runner import build_agent  # noqa: E402
from jevtrader.review import nightly  # noqa: E402

SUITE = {
    "crypto": ["BTC", "ETH", "HYPE"],
    "gold_commodities": ["xyz:GOLD", "xyz:SILVER", "xyz:CL"],
    "korea": ["xyz:KR200", "xyz:SMSN", "xyz:SKHX"],
    "us_equities": ["xyz:SP500", "xyz:XYZ100", "xyz:NVDA"],
}
MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "1h": 3_600_000, "2h": 7_200_000}
DYDX_RES = {"1m": "1MIN", "5m": "5MINS", "15m": "15MINS", "1h": "1HOUR", "2h": "1HOUR"}  # 2h: built from 1h
DYDX_SUITE = {"dydx_crypto": ["BTC-USD", "ETH-USD", "SOL-USD"]}


def post(body):
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    for i in range(5):
        try:
            return json.loads(urllib.request.urlopen(req, timeout=20).read())
        except Exception as e:
            print("retry", e); time.sleep(2 * 2 ** i)
    raise RuntimeError("fetch failed")


def intrabar_exit(ag, sym, o, h, l, ts, spread):
    """Stops/targets inside a bar, as a live agent (exit_check every few seconds)
    or a resting stop order would see them: gap through at the open fills at the
    open; otherwise at the barrier. If a bar crosses both, the stop is assumed
    first (conservative). Only exits; no model call."""
    pos, e = ag.broker.positions.get(sym, 0.0), ag.entries.get(sym)
    if not pos or not e:
        return None
    s, R, px0 = ag.gates.stop_frac, ag.gates.reward_to_risk, e["px"]
    eps = 1e-9
    if pos > 0:
        stop, tgt = px0 * (1 - s), px0 * (1 + R * s)
        x = (o if o <= stop or o >= tgt else stop * (1 - eps) if l <= stop
             else tgt * (1 + eps) if h >= tgt else None)
    else:
        stop, tgt = px0 * (1 + s), px0 * (1 - R * s)
        x = (o if o >= stop or o <= tgt else stop * (1 + eps) if h >= stop
             else tgt * (1 - eps) if l <= tgt else None)
    if x is None:
        return None
    hs = x * spread / 2
    ag.engine.on_book(BookUpdate(sym, ts, ts, tuple((x - hs - i * hs, 1.0) for i in range(5)),
                                 tuple((x + hs + i * hs, 1.0) for i in range(5))))
    return ag.exit_check(sym, ts)


def fetch_dydx(coins, interval, start, end):
    """dYdX candles mapped to Hyperliquid's shape. The book mid is the candle's
    orderbookMidPriceClose (trades are sparse on dYdX, so last-trade close lags)."""
    from jevtrader.venues import dydx
    out = {}
    src_ms = 3_600_000 if interval == "2h" else MS[interval]
    for c in coins:
        rows = []
        for k in dydx.candles(c, DYDX_RES[interval], start, end):
            t = dydx.iso_ms(k["startedAt"])
            mid = float(k.get("orderbookMidPriceClose") or k["close"])
            rows.append({"t": t, "T": t + src_ms - 1, "o": k["open"], "h": k["high"],
                         "l": k["low"], "c": mid, "tc": k["close"], "v": k["baseTokenVolume"]})
        if src_ms != MS[interval]:              # aggregate 1h -> 2h buckets
            agg = {}
            for r in rows:
                b = r["t"] // MS[interval] * MS[interval]
                a = agg.get(b)
                if a is None:
                    agg[b] = {**r, "t": b, "T": b + MS[interval] - 1}
                else:
                    a.update(h=str(max(float(a["h"]), float(r["h"]))), l=str(min(float(a["l"]), float(r["l"]))),
                             c=r["c"], tc=r["tc"], v=str(float(a["v"]) + float(r["v"])))
            rows = [agg[b] for b in sorted(agg)]
        b = dydx.parse_book(dydx._get(f"/orderbooks/perpetualMarket/{c}"), c, 0)
        bid, ask = b.bids[0][0], b.asks[0][0]
        out[c] = {"candles": rows, "spread": max(0.5e-4, (ask - bid) / ((ask + bid) / 2))}
    return out


def fetch(coins, interval, start, end, cache, venue="hyperliquid"):
    if os.path.exists(cache):
        return json.load(open(cache))
    if venue == "dydx":
        out = fetch_dydx(coins, interval, start, end)
        json.dump(out, open(cache, "w"))
        return out
    out, step = {}, MS[interval] * 4000
    for c in coins:
        rows, t = {}, start
        while t < end:
            for k in post({"type": "candleSnapshot", "req": {"coin": c, "interval": interval,
                           "startTime": t, "endTime": min(end, t + step)}}):
                rows[k["t"]] = k
            t += step; time.sleep(0.4)
        b = post({"type": "l2Book", "coin": c})["levels"]
        bid, ask = float(b[0][0]["px"]), float(b[1][0]["px"])
        out[c] = {"candles": [rows[k] for k in sorted(rows)],
                  "spread": max(0.5e-4, (ask - bid) / ((ask + bid) / 2))}
    json.dump(out, open(cache, "w"))
    return out


def run(out, coins, days, interval, venue="hyperliquid", auto_reset=False, demo_calib=False, intrabar=True):
    os.makedirs(out, exist_ok=True)
    bar = MS[interval]
    end = int(time.time() // (bar / 1000) * bar)
    start = end - int(days * 86_400_000)
    data = fetch(coins, interval, start, end, f"{out}/candles.json", venue)
    for f in ("calibrator.json", "DEMO_NOTICE.json"):
        if os.path.exists(f"{out}/{f}"):
            os.remove(f"{out}/{f}")
        if demo_calib:          # demo: ASSUMED 60% win rate. Without it: the no-edge prior.
            open(f"{out}/{f}", "w").write(open(os.path.join(ROOT, "var-demo", f)).read())
    if os.path.exists(f"{out}/decisions.jsonl"):
        os.remove(f"{out}/decisions.jsonl")
    agent = build_agent(log_dir=out, use_stub=True)
    if bar > 60_000:
        agent.engine = StateEngine(vol_window_ms=2 * bar + 1)
    agent.theses = {c: f"{c}: short-horizon momentum confirmed by order flow (stub test)"
                    for c in coins}

    events = []
    for c in coins:
        for k in data[c]["candles"]:
            T = int(k["T"]) + 1
            o, h, l, cl, v = (float(k[x]) for x in "ohlcv")
            tc = float(k.get("tc", cl))     # last-trade close for the flow proxy; cl is the book mid
            if intrabar:
                events.append((T - 3, 2, (c, o, h, l, data[c]["spread"])))
            frac = (tc - l) / (h - l) if h > l else 0.5
            if v > 0:
                if frac > 0: events.append((T - 2, 0, Trade(c, T - 2, T - 2, cl, v * frac, True)))
                if frac < 1: events.append((T - 1, 0, Trade(c, T - 1, T - 1, cl, v * (1 - frac), False)))
            hs = cl * data[c]["spread"] / 2
            bids = tuple((cl - hs - i * hs, 1.0) for i in range(5))
            asks = tuple((cl + hs + i * hs, 1.0) for i in range(5))
            events.append((T, 1, BookUpdate(c, T, T, bids, asks)))
    events.sort(key=lambda e: (e[0], e[1]))

    day, curve, last_ts, resets = None, [], None, []
    for ts, kind, e in events:
        if day is not None and ts // 86_400_000 != day:
            if auto_reset:
                # ASSUMPTION (variant B): an operator reviews every halt the next UTC day
                # and resumes. A latched kill switch is reset, and after a drawdown halt
                # (flat, drawdown > 10%) the peak is re-based so the agent may trade again.
                eq = agent.broker.equity(agent._marks())
                flat = all(abs(q) < 1e-12 for q in agent.broker.positions.values())
                if agent.risk.kill.tripped:
                    agent.risk.kill.operator_reset("I have reviewed the breach")
                    resets.append([ts, "kill"])
                    agent.peak = eq
                elif flat and agent.peak > 0 and 1 - eq / agent.peak > 0.10:
                    resets.append([ts, "drawdown"])
                    agent.peak = eq
            agent.new_day()
        day = ts // 86_400_000
        if kind == 0:
            agent.engine.on_trade(e); continue
        if kind == 2:
            intrabar_exit(agent, *e[:4], ts, e[4]); continue
        agent.engine.on_book(e)
        agent.tick(e.symbol, ts)
        if ts != last_ts:
            curve.append([ts, round(agent.broker.equity(agent._marks()), 2)]); last_ts = ts

    pk, mdd = 0.0, 0.0
    for _, v in curve:
        pk = max(pk, v); mdd = max(mdd, 1 - v / pk)
    recs = [json.loads(x) for x in open(f"{out}/decisions.jsonl")]
    fills = [r for r in recs if "fill" in r]
    exits = {}
    for r in fills:
        if r["reason"].startswith("exit"):
            k = r["reason"].split(":")[0][5:]; exits[k] = exits.get(k, 0) + 1
    cs = {c: data[c]["candles"] for c in coins}
    res = {
        "coins": coins, "interval": interval, "venue": venue, "intrabar": intrabar, "start": start, "end": end,
        "bars": {c: len(v) for c, v in cs.items()},
        "first_bar": {c: int(v[0]["t"]) for c, v in cs.items()},
        "spread_bps": {c: round(data[c]["spread"] * 1e4, 2) for c in coins},
        "equity": round(agent.broker.equity(agent._marks()), 2), "max_dd": round(mdd, 4),
        "entries": sum(1 for r in fills if r["action"] == "TRADE"), "exits": exits,
        "fees": round(sum(r["fill"]["fee"] for r in fills), 2),
        "killed": agent.risk.kill.tripped, "auto_reset": auto_reset, "resets": resets,
        "buy_hold": {c: round(float(v[-1]["c"]) / float(v[0]["o"]) - 1, 4) for c, v in cs.items()},
    }
    rev = nightly.run(f"{out}/decisions.jsonl", f"{out}/review", f"{out}/calibrator.json")
    res["brier"] = rev.get("brier"); res["n_labeled"] = rev.get("n_labeled")
    res["reliability"] = rev.get("reliability")
    json.dump(curve, open(f"{out}/equity.json", "w"))
    json.dump(res, open(f"{out}/result.json", "w"), indent=1)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--coins", default="BTC,HYPE")
    ap.add_argument("--days", type=float, default=30)
    ap.add_argument("--interval", default="15m", choices=list(MS))
    ap.add_argument("--suite", action="store_true")
    ap.add_argument("--venue", default="hyperliquid", choices=["hyperliquid", "dydx"])
    ap.add_argument("--demo-calib", action="store_true",
                    help="ASSUMPTION: use the demo calibrator (60%% win rate, not measured). "
                         "Default is the no-edge calibrator, which trades only with measured edge.")
    ap.add_argument("--close-only", action="store_true",
                    help="check stops/targets only at bar closes (the old, pessimistic model)")
    ap.add_argument("--auto-reset", action="store_true",
                    help="ASSUMPTION: operator resumes after every halt the next UTC day")
    a = ap.parse_args()
    if a.suite:
        suite = DYDX_SUITE if a.venue == "dydx" else SUITE
        allres = {name: run(os.path.join(a.out, name), coins, a.days, a.interval, a.venue, a.auto_reset, a.demo_calib, not a.close_only)
                  for name, coins in suite.items()}
        json.dump(allres, open(os.path.join(a.out, "suite.json"), "w"), indent=1)
        for n, r in allres.items():
            print(n, r["equity"], r["max_dd"], r["entries"], r["exits"], r["brier"], r["bars"])
    else:
        print(json.dumps(run(a.out, a.coins.split(","), a.days, a.interval, a.venue, a.auto_reset, a.demo_calib, not a.close_only), indent=1))


if __name__ == "__main__":
    main()
