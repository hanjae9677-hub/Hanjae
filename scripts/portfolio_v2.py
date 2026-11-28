"""Strategy v2: one portfolio of the three sources that survived out-of-sample tests,
measured on capital (not notional), at three risk levels.

  python3 scripts/portfolio_v2.py var-daily var-ml

Sources (daily returns, 2024-11-28 -> 2026-11-28; the first year was never used to
choose any rule):
  A carry   long spot + short perp, top-10 funding (funding_carry.py). Capital per unit
            notional ~1.2 (spot paid in full + perp margin) -> return on capital = r / 1.2.
            Needs a spot venue outside the current system.
  B spread  short perp on the higher-funding venue, long on the other, top 5
            (funding_spread.py). Margin at 3x on each leg -> capital 0.667 per unit
            notional -> return on capital = r / 0.667. Runs on Hyperliquid + dYdX today.
  C trend   daily TSMOM with a 20% volatility target (tsmom.py rule), equity basis.
Profiles are fixed capital weights (chosen, not optimised; see PROFILES), rebalanced
daily. "Now" uses only what the current system can trade (B + C).
"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trend_daily as td

SRC = sys.argv[2]
DAY = 86_400_000
PROFILES = {
    "보수형": {"A": 0.55, "B": 0.30, "C": 0.15, "C_lev": 1.0},
    "균형형": {"A": 0.35, "B": 0.25, "C": 0.40, "C_lev": 1.0},
    "공격형": {"A": 0.20, "B": 0.20, "C": 0.60, "C_lev": 1.5},
    "지금 시스템만 (B+C)": {"A": 0.00, "B": 0.50, "C": 0.50, "C_lev": 1.0},
}


def daily(name, key):
    s = {}
    for tag in ("old", "last"):
        d = json.load(open(os.path.join(SRC, f"{name}_{tag}.json")))
        for t, v in d[key]["daily"]:
            s[pd.Timestamp(t, unit="ms")] = s.get(pd.Timestamp(t, unit="ms"), 0.0) + v
    return pd.Series(s).sort_index()


def stats(r):
    eq = (1 + r).cumprod()
    yrs = len(r) / 365
    m = (1 + r).groupby(r.index.to_period("M")).prod() - 1
    return {"total_pct": round((eq.iloc[-1] - 1) * 100, 1), "ann_pct": round((eq.iloc[-1] ** (1 / yrs) - 1) * 100, 1),
            "vol_pct": round(r.std() * np.sqrt(365) * 100, 1),
            "sharpe": round(r.mean() / r.std() * np.sqrt(365), 2) if r.std() > 0 else None,
            "max_dd_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 1),
            "worst_month_pct": round(m.min() * 100, 1), "losing_months": int((m < 0).sum()), "months": int(len(m)),
            "y1_pct": round(((1 + r[r.index < r.index[0] + pd.Timedelta(days=365)]).prod() - 1) * 100, 1),
            "y2_pct": round(((1 + r[r.index >= r.index[0] + pd.Timedelta(days=365)]).prod() - 1) * 100, 1)}


def main():
    A = daily("funding_carry", "top10") / 1.2
    B = daily("funding_spread", "top5") / 0.667
    P = td.load(sys.argv[1]); P = P[P.index >= "2020-10-01"]
    net, _, _ = td.backtest(P, td.weights(P, "tsmom"))
    scale = (0.20 / (net.rolling(60).std() * np.sqrt(365))).clip(upper=1.0).shift(1).fillna(0.0)
    C = net * scale
    idx = A.index.intersection(B.index).intersection(C.index)
    A, B, C = A.loc[idx], B.loc[idx], C.loc[idx]
    out = {"period": [str(idx[0].date()), str(idx[-1].date())], "days": len(idx),
           "sources": {"A 펀딩비 캐리": stats(A), "B 거래소 간 펀딩비 차익": stats(B), "C 추세추종 TSMOM": stats(C)},
           "corr": {"A-B": round(float(A.corr(B)), 2), "A-C": round(float(A.corr(C)), 2), "B-C": round(float(B.corr(C)), 2)},
           "profiles": {}, "equity": {}}
    for name, w in PROFILES.items():
        r = w["A"] * A + w["B"] * B + w["C"] * w["C_lev"] * C
        out["profiles"][name] = {**stats(r), "weights": w}
        out["equity"][name] = [[str(t.date()), round(float(v), 5)] for t, v in (1 + r).cumprod().iloc[::3].items()]
    for k, v in out["sources"].items():
        print(f"{k:20s}", v)
    print("corr", out["corr"])
    for k, v in out["profiles"].items():
        print(f"{k:16s}", {x: y for x, y in v.items() if x != "weights"})
    json.dump(out, open(os.path.join(SRC, "portfolio_v2.json"), "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
