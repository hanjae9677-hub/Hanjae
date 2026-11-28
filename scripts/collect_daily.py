"""Hyperliquid daily candles, as far back as the API serves (5000 bars), for the
markets in var-big. Used for trend/momentum tests over several years.
  python3 scripts/collect_daily.py var-big var-daily"""
import glob, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collect_bigdata import post  # noqa: E402
src, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
end = int(time.time() * 1000) // 86_400_000 * 86_400_000
for p in sorted(glob.glob(os.path.join(src, "*.json"))):
    c = json.load(open(p))["coin"]; dst = os.path.join(out, os.path.basename(p))
    if os.path.exists(dst):
        continue
    cand = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "1d", "startTime": end - 5000 * 86_400_000, "endTime": end}})
    json.dump({"coin": c, "candles": cand}, open(dst, "w")); print(c, len(cand), flush=True); time.sleep(0.3)
