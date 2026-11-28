"""Risk-managed TSMOM and a TSMOM + funding-carry mix.

  python3 scripts/portfolio_mix.py var-daily var-ml

- TSMOM with a portfolio volatility target: daily exposure scaled by
  min(1, 20% / trailing 60-day realised vol of the strategy), using only past data.
  (Standard practice; 20% fixed in advance, not searched.)
- 50/50 mix, rebalanced weekly, of vol-targeted TSMOM and the top-10 funding carry
  (funding_carry_{old,last}.json, 2024-11-28 -> 2026-11-28). Carry returns are per
  unit notional; its spot leg would sit on another venue (see funding_carry.py).
"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trend_daily as td

P = td.load(sys.argv[1]); P = P[P.index >= "2020-10-01"]; out = sys.argv[2]
net, _, _ = td.backtest(P, td.weights(P, "tsmom"))
vol = net.rolling(60).std() * np.sqrt(365)
scale = (0.20 / vol).clip(upper=1.0).shift(1).fillna(0.0)
vt = (net * scale)[net.index >= "2021-01-01"]
res = {"tsmom_vt20": {"all": td.stats(vt), "by_year": {str(y): td.stats(vt[vt.index.year == y]) for y in sorted(set(vt.index.year))},
                      "avg_exposure": round(float(scale[scale.index >= "2021-01-01"].mean()), 2)}}
print("tsmom vol-target 20%:", res["tsmom_vt20"]["all"], {y: v["return_pct"] for y, v in res["tsmom_vt20"]["by_year"].items()}, "avg exposure", res["tsmom_vt20"]["avg_exposure"])
# weekly mix with carry
wk = []
for tag in ("old", "last"):
    d = json.load(open(os.path.join(out, f"funding_carry_{tag}.json")))
    wk += d["top10"]["weekly"]
carry = pd.Series({pd.Timestamp(t, unit="ms"): v / 100 for t, v in wk}).sort_index()
carry = carry.groupby(carry.index.to_period("W")).sum()
ts_w = (1 + vt).groupby(vt.index.to_period("W")).prod() - 1
both = pd.concat([ts_w.rename("tsmom"), carry.rename("carry")], axis=1).dropna()
both["mix"] = 0.5 * both["tsmom"] + 0.5 * both["carry"]
def st(r):
    eq = (1 + r).cumprod()
    return {"return_pct": round((eq.iloc[-1] - 1) * 100, 1), "ann_pct": round(((eq.iloc[-1]) ** (52 / len(r)) - 1) * 100, 1),
            "sharpe": round(r.mean() / r.std() * np.sqrt(52), 2), "max_dd_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 1),
            "losing_weeks_pct": round((r < 0).mean() * 100, 1)}
res["mix_2y"] = {k: st(both[k]) for k in ("tsmom", "carry", "mix")}
res["mix_2y"]["weeks"] = len(both); res["mix_2y"]["start"] = str(both.index[0]); res["mix_2y"]["end"] = str(both.index[-1])
res["mix_weekly"] = [[str(i), round(r.tsmom, 5), round(r.carry, 5), round(r.mix, 5)] for i, r in both.iterrows()]
print("2-year weekly (", both.index[0], "->", both.index[-1], "):", json.dumps(res["mix_2y"]))
json.dump(res, open(os.path.join(out, "portfolio_mix.json"), "w"), indent=1)
