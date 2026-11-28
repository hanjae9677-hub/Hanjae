"""What the conservative paper configuration (paper_v2.CFG) would have done over the
2 years of funding data: B sleeve = top-5 cross-venue spread at 40% of equity in notional
per leg; C sleeve = TSMOM at a 10% book-vol target times 20% of equity, 2% per-coin cap;
40% cash. Split entries are ignored here (they cost little and delay entries by 2 days).
  python3 scripts/conservative_backtest.py var-daily var-ml"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import trend_daily as td
from portfolio_v2 import daily, stats
from jevtrader.paper_v2 import CFG

src = sys.argv[2]
import portfolio_v2; portfolio_v2.SRC = src
B = daily("funding_spread_liq_taker", "all") * (CFG.b_capital * CFG.b_leverage / 2)   # BTC/ETH/SOL
P = td.load(sys.argv[1]); P = P[P.index >= "2020-10-01"]
W = td.weights(P, "tsmom")
net, _, _ = td.backtest(P, W)
scale = (CFG.c_vol_target / (net.rolling(60).std() * np.sqrt(365))).clip(upper=1.0).shift(1).fillna(0.0)
Wc = (W.mul(scale, axis=0) * CFG.c_capital).clip(-CFG.c_max_coin, CFG.c_max_coin)
C, _, _ = td.backtest(P, Wc)
idx = B.index.intersection(C.index)
tot = B.loc[idx] + C.loc[idx]
res = {"B_sleeve": stats(B.loc[idx]), "C_sleeve": stats(C.loc[idx]), "total": stats(tot)}
Clong = C[C.index >= "2021-01-01"]
res["C_sleeve_by_year"] = {str(y): round(((1 + Clong[Clong.index.year == y]).prod() - 1) * 100, 1) for y in sorted(set(Clong.index.year))}
eq = (1 + tot).cumprod()
res["equity"] = [[str(t.date()), round(float(v), 5)] for t, v in eq.iloc[::3].items()]
for k in ("B_sleeve", "C_sleeve", "total"):
    print(k, res[k])
print("C sleeve by year", res["C_sleeve_by_year"])
json.dump(res, open(os.path.join(src, "conservative_backtest.json"), "w"), indent=1)
