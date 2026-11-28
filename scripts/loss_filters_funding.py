"""Loss-period ban on the funding strategies (daily series from funding_spread.py /
funding_carry.py): trade only when the strategy's own trailing 28-day P&L (computed in the
background) is positive. Toggling costs half a round trip of the book. Designed on the
latest year (where B's first half lost), confirmed on earlier years.
  python3 scripts/loss_filters_funding.py var-ml"""
import json, os, sys
import numpy as np, pandas as pd
SRC = sys.argv[1]
HALF_RT = {"funding_spread": 0.00225, "funding_carry": 0.0016}
res = {}
for name, key in (("funding_spread", "top5"), ("funding_carry", "top10")):
    res[name] = {}
    for tag in ("old", "last", "2023"):
        p = os.path.join(SRC, f"{name}_{tag}.json")
        if not os.path.exists(p):
            continue
        d = json.load(open(p))[key]["daily"]
        r = pd.Series({pd.Timestamp(t, unit="ms"): v for t, v in d}).sort_index()
        on = (r.rolling(28).sum().shift(1) > 0).astype(float)
        on.iloc[:28] = 1.0
        tog = on.diff().abs().fillna(0) * HALF_RT[name]
        rf = r * on - tog
        res[name][tag] = {"plain_pct": round(r.sum() * 100, 2), "filtered_pct": round(rf.sum() * 100, 2),
                          "plain_dd_pct": round(float((1 - (1 + r).cumprod() / (1 + r).cumprod().cummax()).max()) * 100, 2),
                          "filtered_dd_pct": round(float((1 - (1 + rf).cumprod() / (1 + rf).cumprod().cummax()).max()) * 100, 2),
                          "time_on_pct": round(on.mean() * 100, 1)}
    print(name, res[name])
json.dump(res, open(os.path.join(SRC, "loss_filters_funding.json"), "w"), indent=1)
