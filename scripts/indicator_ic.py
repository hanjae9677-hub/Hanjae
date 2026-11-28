"""Univariate check: does any single indicator rank future returns? Spearman
correlation (information coefficient) of each feature with the 2%/3% bracket
outcome and with the plain 24h forward return, per half-year, across all assets.
No fitting, so no tuning bias; with 28 features a few |IC| ~0.02 appear by chance.
  python3 scripts/indicator_ic.py var-big var-ml
"""
import glob, json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from ml_walkforward import build, COST  # noqa: E402
from jevtrader.indicators import FEATURES  # noqa: E402

data = build(sorted(glob.glob(os.path.join(sys.argv[1], "*.json"))))
data = data.sort_values(["coin", "ts"])
data["fwd24"] = data.groupby("coin")["r12"].shift(-12)          # next 24h log return (12 x 2h)
mid = data["ts"].median()
rows = []
for f in FEATURES:
    r = {"feature": f}
    for half, d in (("H1", data[data["ts"] < mid]), ("H2", data[data["ts"] >= mid])):
        for tgt in ("ret_long", "fwd24"):
            ok = d[[f, tgt]].dropna()
            r[f"{tgt}_{half}"] = round(float(ok[f].rank().corr(ok[tgt].rank())), 4) if len(ok) > 1000 else None
    rows.append(r)
t = pd.DataFrame(rows)
t["same_sign_fwd24"] = np.sign(t["fwd24_H1"]) == np.sign(t["fwd24_H2"])
t = t.reindex(t["fwd24_H2"].abs().sort_values(ascending=False).index)
print(t.to_string(index=False))
t.to_csv(os.path.join(sys.argv[2], "indicator_ic.csv"), index=False)
