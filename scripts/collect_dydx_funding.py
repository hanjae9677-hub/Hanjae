"""dYdX v4 hourly funding history (1 year) for markets also listed on Hyperliquid.
  python3 scripts/collect_dydx_funding.py var-dydx-funding
  python3 scripts/collect_dydx_funding.py var-dydx-funding-old 2025-11-28   # the year before a date
Writes <out>/<TICKER>.json = [[ts_ms, hourly_rate, oracle_price], ...] oldest first."""
import json, os, sys, time
from datetime import datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from jevtrader.venues.dydx import _get, iso_ms  # noqa: E402

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
END = int(datetime.strptime(sys.argv[2], "%Y-%m-%d").timestamp() * 1000) if len(sys.argv) > 2 else int(time.time() * 1000)
COINS = ["BTC", "ETH", "SOL", "DOGE", "LINK", "AVAX", "XRP", "LTC", "ADA", "NEAR", "AAVE", "SUI",
         "BNB", "BCH", "DOT", "UNI", "ARB", "OP", "APT", "INJ", "TIA", "SEI", "WLD", "PEPE"]
start = END - 366 * 86_400_000
ONLY = os.environ.get("COINS")
for c in (ONLY.split(",") if ONLY else COINS):
    t = f"{c}-USD"; p = os.path.join(out, t + ".json")
    if os.path.exists(p):
        continue
    rows = {}
    before = datetime.utcfromtimestamp(END / 1000).strftime("%Y-%m-%dT%H:%M:%S.000Z") if len(sys.argv) > 2 else None
    try:
        while True:
            q = f"/historicalFunding/{t}?limit=100" + (f"&effectiveBeforeOrAt={before}" if before else "")
            page = _get(q)["historicalFunding"]
            if not page:
                break
            for r in page:
                rows[iso_ms(r["effectiveAt"])] = (float(r["rate"]), float(r["price"]))
            oldest = min(iso_ms(r["effectiveAt"]) for r in page)
            if oldest <= start or len(page) < 100:
                break
            before = datetime.utcfromtimestamp((oldest - 1) / 1000).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            time.sleep(0.2)
    except Exception as e:
        print(t, "failed", e, flush=True); continue
    data = [[k, v[0], v[1]] for k, v in sorted(rows.items()) if start <= k <= END]
    json.dump(data, open(p, "w")); print(t, len(data), flush=True)
