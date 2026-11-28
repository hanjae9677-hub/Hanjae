"""Today's TSMOM target book (paper): fetch Hyperliquid daily candles, compute target
weights with the hard limits applied, and print the orders that would move a paper
book of EQUITY from its current positions to the target. No orders are sent.
  python3 scripts/tsmom_today.py var-daily-live --equity 10000
"""
import argparse, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src")); sys.path.insert(0, os.path.join(ROOT, "scripts"))
from collect_bigdata import post  # noqa: E402
from jevtrader.tsmom import closes, target_weights  # noqa: E402

COINS = ["BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "AVAX", "LINK", "BNB", "LTC", "TRX", "UNI", "AAVE",
         "CRV", "NEAR", "SUI", "HYPE", "ENA", "TAO", "ONDO", "WLD", "ARB", "kPEPE", "ZEC", "XMR"]
ap = argparse.ArgumentParser(); ap.add_argument("cache"); ap.add_argument("--equity", type=float, default=10_000)
ap.add_argument("--positions", default=None, help="json {coin: qty} of the current paper book")
a = ap.parse_args(); os.makedirs(a.cache, exist_ok=True)
end = int(time.time() * 1000) // 86_400_000 * 86_400_000
daily = {}
for c in COINS:
    cand = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "1d", "startTime": end - 200 * 86_400_000, "endTime": end}})
    daily[c] = [k for k in cand if int(k["T"]) < end]          # completed days only
    time.sleep(0.2)
json.dump(daily, open(os.path.join(a.cache, "daily.json"), "w"))
P = closes(daily)
tw = target_weights(P)
px = P.iloc[-1]
cur = json.load(open(a.positions)) if a.positions else {}
orders = []
for c in sorted(set(tw["weights"]) | set(cur)):
    tgt_qty = tw["weights"].get(c, 0.0) * a.equity / px[c]
    d = tgt_qty - cur.get(c, 0.0)
    if abs(d * px[c]) >= 0.005 * a.equity:
        orders.append({"coin": c, "side": "buy" if d > 0 else "sell", "qty": round(abs(d), 6),
                       "notional": round(abs(d) * px[c], 2), "target_weight": tw["weights"].get(c, 0.0)})
out = {**tw, "equity": a.equity, "orders": orders, "note": "paper only; no orders sent"}
json.dump(out, open(os.path.join(a.cache, "target.json"), "w"), indent=1)
print(json.dumps(out, indent=1))
