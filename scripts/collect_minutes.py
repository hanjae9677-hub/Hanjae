"""Hyperliquid 15m (~52 days) and 5m (~17 days) candles for the markets in var-big
(the 5000-candle limit sets the depth). Funding is reused from var-big.
  python3 scripts/collect_minutes.py var-big var-min
"""
import glob, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collect_bigdata import post  # noqa: E402

src, out = sys.argv[1], sys.argv[2]
for iv, ms in (("15m", 900_000), ("5m", 300_000)):
    os.makedirs(os.path.join(out, iv), exist_ok=True)
    end = int(time.time() * 1000) // ms * ms
    for p in sorted(glob.glob(os.path.join(src, "*.json"))):
        d = json.load(open(p)); c = d["coin"]
        dst = os.path.join(out, iv, os.path.basename(p))
        if os.path.exists(dst):
            continue
        cand = post({"type": "candleSnapshot", "req": {"coin": c, "interval": iv,
                     "startTime": end - 5000 * ms, "endTime": end}})
        json.dump({"coin": c, "candles": cand, "funding": d["funding"]}, open(dst, "w"))
        print(iv, c, len(cand), flush=True); time.sleep(0.3)
