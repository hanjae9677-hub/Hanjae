"""Strategy v3: every source that survived its tests, on capital, 2024-11-28 -> 2026-11-28.

  python3 scripts/portfolio_v3.py var-daily var-ml SCRATCH_DIR HLP_JSON

Sources (daily returns on capital):
  A carry      spot long + perp short, top 10, maker on the perp leg (funding_carry_maker_*), / 1.2
  B spread     HL vs dYdX perps on BTC/ETH/SOL only (other coins' dYdX books are not tradable),
               maker both legs (funding_spread_liq_maker_*), 2x per leg -> / 1.0
  C trend      TSMOM, 20% book-vol target
  D bab        beta-neutral long low-beta / short high-beta, 20% book-vol target (majors universe)
  H hlp        Hyperliquid HLP vault (deposit USDC), from the vault's pnl / account value history
               (~13-day steps spread evenly over the days in each step)
Profiles are fixed weights (not optimised). "Current system" = what runs on Hyperliquid + dYdX
without an outside spot venue (B, C, D, H).
"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trend_daily as td
import daily_anomalies as da
from xs_short_mom import _bab, MAJORS
from portfolio_v2 import stats

DAY = 86_400_000
PROFILES = {
    "안정형 (현재 시스템)": {"B": 0.45, "C": 0.10, "D": 0.05, "H": 0.30, "cash": 0.10},
    "균형형 (현재 시스템)": {"B": 0.35, "C": 0.25, "D": 0.10, "H": 0.25, "cash": 0.05},
    "안정형 (+현물 거래소)": {"A": 0.35, "B": 0.30, "C": 0.10, "D": 0.05, "H": 0.15, "cash": 0.05},
    "균형형 (+현물 거래소)": {"A": 0.30, "B": 0.25, "C": 0.25, "D": 0.10, "H": 0.10},
    "HLP만": {"H": 1.0},
    # after the liquidity check showed B is weak (BTC/ETH/SOL only: ~2-6%/yr), weight moved
    # from B to HLP and cash; chosen after seeing that, so read as a risk choice, not an optimum
    "안정형 v3.1 (현재 시스템)": {"B": 0.20, "C": 0.15, "D": 0.05, "H": 0.40, "cash": 0.20},
    "균형형 v3.1 (현재 시스템)": {"B": 0.15, "C": 0.30, "D": 0.05, "H": 0.40, "cash": 0.10},
}


def series(path_fmt, key, div):
    s = {}
    for tag in ("old", "last"):
        d = json.load(open(path_fmt.format(tag)))[key]["daily"]
        for t, v in d:
            s[pd.Timestamp(t, unit="ms")] = s.get(pd.Timestamp(t, unit="ms"), 0.0) + v
    return pd.Series(s).sort_index() / div


def hlp_daily(path):
    v = json.load(open(path)); d = dict(v["portfolio"])["allTime"]
    av = [(int(t), float(x)) for t, x in d["accountValueHistory"]]; pn = [float(x) for _, x in d["pnlHistory"]]
    out = {}
    for i in range(1, len(av)):
        if av[i - 1][1] < 1e6:
            continue
        r = (pn[i] - pn[i - 1]) / av[i - 1][1]
        days = pd.date_range(pd.Timestamp(av[i - 1][0], unit="ms").normalize() + pd.Timedelta(days=1),
                             pd.Timestamp(av[i][0], unit="ms").normalize())
        if len(days):
            per = (1 + r) ** (1 / len(days)) - 1
            for dday in days:
                out[dday] = per
    return pd.Series(out).sort_index()


def main():
    daily_dir, src, scratch, hlp = sys.argv[1:5]
    A = series(os.path.join(scratch, "funding_carry_maker_{}.json"), "top10", 1.2)
    B = series(os.path.join(scratch, "funding_spread_liq_maker_{}.json"), "all", 1.0)   # BTC/ETH/SOL only
    P = td.load(daily_dir); P = P[P.index >= "2020-06-01"]
    C, _, _ = td.backtest(P, da.vt(P, td.weights(P, "tsmom"), 0.20))
    Pm = P[MAJORS]; D, _, _ = td.backtest(Pm, da.vt(Pm, _bab(Pm), 0.20))
    H = hlp_daily(hlp)
    idx = A.index.intersection(B.index).intersection(C.index).intersection(D.index).intersection(H.index)
    src_s = {"A": A, "B": B, "C": C, "D": D, "H": H}
    S = pd.DataFrame({k: v.reindex(idx) for k, v in src_s.items()}).fillna(0.0)
    out = {"period": [str(idx[0].date()), str(idx[-1].date())], "days": len(idx),
           "sources": {k: stats(S[k]) for k in S}, "corr": S.corr().round(2).to_dict(), "profiles": {}, "equity": {}}
    for name, w in PROFILES.items():
        r = sum(w.get(k, 0.0) * S[k] for k in S)
        out["profiles"][name] = {**stats(r), "weights": w}
        out["equity"][name] = [[str(t.date()), round(float(v), 5)] for t, v in (1 + r).cumprod().iloc[::3].items()]
    for k, v in out["sources"].items():
        print(f"{k}", v)
    print("corr\n", S.corr().round(2))
    for k, v in out["profiles"].items():
        print(f"{k:22s}", {x: y for x, y in v.items() if x not in ("weights",)})
    json.dump(out, open(os.path.join(src, "portfolio_v3.json"), "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
