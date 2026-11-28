"""Robustness of the two candidates from daily_anomalies.py:
  xs_mom_7d : weekly, long the top fifth by 7-day return, short the bottom fifth
              (the reverse of xs_reversal_7d, which lost in every year)
  bab       : beta-neutral long low-beta / short high-beta (as daily_anomalies.py)
Checks: majors-only universe (coins listed since 2020: less survivorship), costs x2,
3-day and 14-day lookbacks next to 7, design 2024+ / confirm 2021-2023, gross vs net.
  python3 scripts/xs_short_mom.py var-daily var-ml"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trend_daily as td
import daily_anomalies as da

MAJORS = ["BTC", "ETH", "SOL", "ADA", "DOGE", "LINK", "AVAX", "BNB", "XRP", "LTC", "TRX", "UNI", "AAVE", "CRV", "NEAR"]


def xs_mom(P, lb, q=0.2):
    ok = P.notna() & P.shift(120).notna()
    return da.weekly(P, lambda t: -da.quint(P.loc[t] / P.shift(lb).loc[t] - 1, ok.loc[t], q))


def bab(P):
    return da.strategies(P)["bab"] if False else _bab(P)


def _bab(P):
    lv = np.log(P).diff(); ok = P.notna() & P.shift(120).notna(); btc = lv["BTC"]
    beta = lv.rolling(90).cov(btc).div(btc.rolling(90).var(), axis=0)
    def f(t):
        b = beta.loc[t].where(ok.loc[t]).dropna(); w = pd.Series(0.0, index=P.columns)
        if len(b) >= 8:
            r = b.rank(pct=True); lo, hi = r[r <= 0.2].index, r[r > 0.8].index
            bl, bh = b[lo].mean(), b[hi].mean()
            if bl > 0.1 and bh > 0.1:
                w[lo] = (1 / bl) / len(lo); w[hi] = -(1 / bh) / len(hi)
                g = w.abs().sum(); w = w / g if g > 1 else w
        return w
    return da.weekly(P, f)


def run(P, W, cost=0.0008):
    o = td.COST; td.COST = cost
    net, gross, to = td.backtest(P, W); td.COST = o
    out = {}
    for name, (a, b) in {"design_2024+": ("2024-01-01", "2027-01-01"), "confirm_2021_2023": ("2021-01-01", "2024-01-01")}.items():
        m = (net.index >= a) & (net.index < b)
        out[name] = {**da.stats(net[m]), "gross_pct": round(gross[m].sum() * 100, 1)}
    out["by_year"] = {str(y): round(((1 + net[net.index.year == y]).prod() - 1) * 100, 1) for y in range(2021, 2027)}
    out["pass"] = bool(all(out[k]["ret_pct"] > 0 and (out[k]["sharpe"] or 0) > 0.5 for k in ("design_2024+", "confirm_2021_2023")))
    return out


def main():
    P0 = td.load(sys.argv[1]); P0 = P0[P0.index >= "2020-06-01"]
    res = {}
    cases = {}
    for lb in (3, 7, 14):
        cases[f"xs_mom_{lb}d all"] = (P0, lambda P, lb=lb: xs_mom(P, lb), 0.0008)
    cases["xs_mom_7d majors"] = (P0[MAJORS], lambda P: xs_mom(P, 7), 0.0008)
    cases["xs_mom_7d costs x2"] = (P0, lambda P: xs_mom(P, 7), 0.0016)
    cases["xs_mom_7d majors costs x2"] = (P0[MAJORS], lambda P: xs_mom(P, 7), 0.0016)
    cases["bab all"] = (P0, _bab, 0.0008)
    cases["bab majors"] = (P0[MAJORS], _bab, 0.0008)
    cases["bab costs x2"] = (P0, _bab, 0.0016)
    cases["bab majors costs x2"] = (P0[MAJORS], _bab, 0.0016)
    for name, (P, fn, c) in cases.items():
        r = run(P, fn(P), c); res[name] = r
        print(f"{name:26s} pass={r['pass']!s:5s} design {r['design_2024+']} | confirm {r['confirm_2021_2023']} | {r['by_year']}", flush=True)
    json.dump(res, open(os.path.join(sys.argv[2], "xs_short_mom.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
