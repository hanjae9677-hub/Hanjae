"""Fresh check of the 15m near-miss (capitulation: -8% over 24 x 15m bars, then
long) on dYdX 15m candles from windows inside 2024-11 -> 2025-11, a period never
used for any choice. Same event definition, horizons and cost as event_study.py.
  python3 scripts/fresh_minutes.py var-fresh-dydx-15m
"""
import json, os, sys, time
from datetime import datetime, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts")); sys.path.insert(0, os.path.join(ROOT, "src"))
from jevtrader.venues import dydx  # noqa: E402

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
COINS = ["BTC-USD", "ETH-USD", "SOL-USD", "DOGE-USD", "LINK-USD", "AVAX-USD", "XRP-USD",
         "LTC-USD", "ADA-USD", "NEAR-USD", "AAVE-USD", "SUI-USD"]
WINDOWS = [("2025-01-05", "2025-02-25"), ("2025-04-01", "2025-05-22"), ("2025-08-01", "2025-09-21")]
ms = lambda d: int(datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
for w0, w1 in WINDOWS:
    d = os.path.join(out, w0); os.makedirs(d, exist_ok=True)
    for c in COINS:
        p = os.path.join(d, c + ".json")
        if os.path.exists(p):
            continue
        rows = []
        for k in dydx.candles(c, "15MINS", ms(w0), ms(w1)):
            t = dydx.iso_ms(k["startedAt"])
            rows.append({"t": t, "T": t + 900_000 - 1, "o": k["open"], "h": k["high"], "l": k["low"],
                         "c": k.get("orderbookMidPriceClose") or k["close"], "v": k["baseTokenVolume"]})
        json.dump({c: {"candles": rows}}, open(p, "w"))
        print(w0, c, len(rows), flush=True)
