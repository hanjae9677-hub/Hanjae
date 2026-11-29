"""Hyperliquid xyz (HIP-3) stock / index / FX / commodity perps: 2h candles (max ~1 year)
and daily candles, for cross-asset day-trading tests.
  python3 scripts/collect_xyz.py var-xyz"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collect_bigdata import post  # noqa: E402
MARKETS = {
    "stock": ["NVDA", "TSLA", "AAPL", "MSFT", "GOOGL", "AMZN", "META", "AMD", "NFLX", "TSM", "COIN", "PLTR", "SMSN", "SKHX", "HYUNDAI"],
    "index": ["SP500", "XYZ100", "KR200", "JP225", "NIFTY", "IBOV", "EWY", "EWJ", "EWZ", "EWT"],
    "fx": ["EUR", "JPY", "GBP", "KRW", "DXY"],
    "commodity": ["GOLD", "SILVER", "CL", "BRENTOIL", "COPPER", "NATGAS", "PLATINUM", "PALLADIUM", "URANIUM", "CORN", "WHEAT"],
    "vol": ["VIX"],
}
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
end = int(time.time() * 1000) // 7_200_000 * 7_200_000
for cls, names in MARKETS.items():
    for n in names:
        c = "xyz:" + n; p = os.path.join(out, f"{cls}__{n}.json")
        if os.path.exists(p):
            continue
        try:
            h2 = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "2h", "startTime": end - 5000 * 7_200_000, "endTime": end}})
            d1 = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "1d", "startTime": end - 2000 * 86_400_000, "endTime": end}})
            json.dump({"coin": c, "class": cls, "h2": h2, "d1": d1}, open(p, "w"))
            print(cls, n, len(h2), "x2h", len(d1), "days", flush=True)
        except Exception as e:
            print(cls, n, "failed", e, flush=True)
        time.sleep(0.4)
