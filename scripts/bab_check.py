"""BAB with the 20% book-vol target, its correlation with TSMOM, and what it holds.
  python3 scripts/bab_check.py var-daily var-ml"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trend_daily as td
import daily_anomalies as da
from xs_short_mom import _bab, MAJORS

P0 = td.load(sys.argv[1]); P0 = P0[P0.index >= "2020-06-01"]
res = {}
for uni, P in (("all", P0), ("majors", P0[MAJORS])):
    W = _bab(P)
    Wv = da.vt(P, W, 0.20)
    net, _, to = td.backtest(P, Wv)
    net = net[net.index >= "2021-01-01"]
    res[uni] = {"all": da.stats(net), "by_year": {str(y): round(((1 + net[net.index.year == y]).prod() - 1) * 100, 1) for y in range(2021, 2027)},
                "design_2024+": da.stats(net[net.index >= "2024-01-01"]), "confirm_2021_2023": da.stats(net[net.index < "2024-01-01"])}
    if uni == "all":
        bab_net = net
        last = W.iloc[-1]; res["holdings_now"] = {c: round(float(x), 3) for c, x in last[last != 0].sort_values().items()}
    print(uni, res[uni])
tw = td.weights(P0, "tsmom"); tn, _, _ = td.backtest(P0, da.vt(P0, tw, 0.20)); tn = tn[tn.index >= "2021-01-01"]
res["corr_bab_tsmom"] = round(float(bab_net.corr(tn)), 3)
m = (1 + bab_net).groupby(bab_net.index.to_period("M")).prod() - 1
res["worst_months"] = {str(k): round(v * 100, 1) for k, v in m.nsmallest(5).items()}
print("corr with TSMOM", res["corr_bab_tsmom"], "worst months", res["worst_months"])
print("holdings now", res["holdings_now"])
json.dump(res, open(os.path.join(sys.argv[2], "bab_check.json"), "w"), indent=1)
