"""1-week historical backtest from Hyperliquid 1m candles through the unchanged Agent.tick.
Usage: python3 scripts/candle_backtest.py OUT_DIR [DAYS]  (needs var-demo/calibrator.json)
Historical L2 books and trades are not available from the public API, so each candle becomes:
  - a book at the candle close: mid=close, spread=median observed live (BTC .17bps, HYPE .16bps),
    5 equal-size levels per side  -> imb_l5 is always 0 (unknown)
  - two synthetic trades: buy volume = vol*(close-low)/(high-low), sell = rest (close-location proxy)
"""
import json, os, sys, time, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from jevtrader.state_engine import BookUpdate, Trade
from jevtrader.runner import build_agent
from jevtrader.review import nightly

out = sys.argv[1]; days = float(sys.argv[2]) if len(sys.argv) > 2 else 7
COINS, SPREAD = ["BTC", "HYPE"], {"BTC": 0.17e-4, "HYPE": 0.16e-4}
end = int(time.time() // 60 * 60_000); start = end - int(days * 86_400_000)
cache = f"{out}/candles.json"

def post(body):
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    for i in range(5):
        try:
            return json.loads(urllib.request.urlopen(req, timeout=20).read())
        except Exception as e:
            print("retry", e); time.sleep(2 * 2 ** i)
    raise RuntimeError("fetch failed")

os.makedirs(out, exist_ok=True)
if os.path.exists(cache):
    candles = json.load(open(cache))
else:
    candles = {}
    for c in COINS:
        rows, t = {}, start
        while t < end:
            chunk = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "1m",
                          "startTime": t, "endTime": min(end, t + 2 * 86_400_000)}})
            for k in chunk: rows[k["t"]] = k
            t += 2 * 86_400_000; time.sleep(0.5)
        candles[c] = [rows[k] for k in sorted(rows)]
    json.dump(candles, open(cache, "w"))
for c in COINS:
    print(c, len(candles[c]), "candles")

for f in ("calibrator.json", "DEMO_NOTICE.json"):
    open(f"{out}/{f}", "w").write(open(os.path.join(ROOT, "var-demo", f)).read())
agent = build_agent(log_dir=out, use_stub=True)

events = []
for c in COINS:
    for k in candles[c]:
        T = int(k["T"]) + 1
        o, h, l, cl, v = (float(k[x]) for x in "ohlcv")
        frac = (cl - l) / (h - l) if h > l else 0.5
        if v > 0:
            if frac > 0: events.append((T - 2, 0, Trade(c, T - 2, T - 2, cl, v * frac, True)))
            if frac < 1: events.append((T - 1, 0, Trade(c, T - 1, T - 1, cl, v * (1 - frac), False)))
        hs = cl * SPREAD[c] / 2
        lv = [(cl - hs - i * hs, 1.0) for i in range(5)], [(cl + hs + i * hs, 1.0) for i in range(5)]
        events.append((T, 1, BookUpdate(c, T, T, tuple(lv[0]), tuple(lv[1]))))
events.sort(key=lambda e: (e[0], e[1]))

day = None; equity_curve = []
for ts, kind, e in events:
    d = ts // 86_400_000
    if day is not None and d != day:
        agent.new_day()
    day = d
    if kind == 0:
        agent.engine.on_trade(e); continue
    agent.engine.on_book(e)
    agent.tick(e.symbol, ts)
    if e.symbol == COINS[0]:
        equity_curve.append([ts, round(agent.broker.equity(agent._marks()), 2)])

marks = agent._marks()
res = {"start": start, "end": end, "equity": agent.broker.equity(marks),
       "positions": dict(agent.broker.positions), "killed": agent.risk.kill.tripped
       if hasattr(agent.risk.kill, "tripped") else None,
       "first": {c: float(candles[c][0]["o"]) for c in COINS},
       "last": {c: float(candles[c][-1]["c"]) for c in COINS}}
json.dump(equity_curve, open(f"{out}/equity.json", "w"))
json.dump({"ts": end, "equity": res["equity"], "positions": res["positions"], "errors": 0,
           "kill": None}, open(f"{out}/heartbeat.json", "w"))
rev = nightly.run(f"{out}/decisions.jsonl", f"{out}/review", f"{out}/calibrator.json")
res["review"] = rev
json.dump(res, open(f"{out}/result.json", "w"), indent=1, default=str)
print(json.dumps(res, indent=1, default=str)[:3000])
