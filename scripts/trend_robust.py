"""Robustness of the daily momentum results (trend_daily.py): universe limited to
coins listed since 2020 (less survivorship), Hyperliquid-era only (2024+),
2x costs, 3x long funding, and 14/56-day lookbacks next to the 28-day default.
These are sensitivity checks, not a search: the 28-day rules stay the reference.
  python3 scripts/trend_robust.py var-daily var-ml"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trend_daily as td

P0 = td.load(sys.argv[1]); P0 = P0[P0.index >= "2020-10-01"]
MAJORS = ["BTC", "ETH", "SOL", "ADA", "DOGE", "LINK", "AVAX", "BNB", "XRP", "LTC", "TRX", "UNI", "AAVE", "CRV", "NEAR"]
out = {}


def run(P, rule, lookback=28, cost=0.0008, fund=0.10, since="2021-01-01"):
    orig = (td.COST, td.LONG_FUND)
    td.COST, td.LONG_FUND = cost, fund / 365
    if lookback != 28:
        Pl = P
        ret = P / P.shift(lookback) - 1
        _w = td.weights.__wrapped__ if hasattr(td.weights, "__wrapped__") else None
    W = weights_lb(P, rule, lookback)
    net, _, to = td.backtest(P, W)
    td.COST, td.LONG_FUND = orig
    net = net[net.index >= since]
    s = td.stats(net)
    s["by_year"] = {str(y): td.stats(net[net.index.year == y])["return_pct"] for y in sorted(set(net.index.year))}
    return s


def weights_lb(P, rule, lb):
    if lb == 28:
        return td.weights(P, rule)
    # same rules with a different lookback for the 28-day return
    Q = P.copy()
    orig_shift = pd.DataFrame.shift
    ret = P / P.shift(lb) - 1
    vol = np.log(P).diff().rolling(30).std() * np.sqrt(365)
    ok = P.notna() & P.shift(max(60, lb + 5)).notna()
    W = pd.DataFrame(0.0, index=P.index, columns=P.columns); last = pd.Series(0.0, index=P.columns)
    for t in P.index:
        if t.dayofweek == 0:
            o = ok.loc[t]
            if rule == "tsmom":
                w = (np.sign(ret.loc[t]) * (0.4 / vol.loc[t])).where(o, 0).fillna(0)
            else:
                r = ret.loc[t].where(o).dropna(); w = pd.Series(0.0, index=P.columns)
                if len(r) >= 10:
                    q = r.rank(pct=True); w[q[q > 0.8].index] = 1.0; w[q[q <= 0.2].index] = -1.0
            g = w.abs().sum(); last = w / g if g > 1 else w
        W.loc[t] = last
    return W


cases = {
    "reference (all coins, 2021+)": dict(P=P0),
    "majors since 2020 only": dict(P=P0[MAJORS]),
    "HL era 2024+": dict(P=P0, since="2024-01-01"),
    "costs x2": dict(P=P0, cost=0.0016),
    "long funding 30%/yr": dict(P=P0, fund=0.30),
    "lookback 14d": dict(P=P0, lookback=14),
    "lookback 56d": dict(P=P0, lookback=56),
    "majors + costs x2 + funding 30%": dict(P=P0[MAJORS], cost=0.0016, fund=0.30),
}
for rule in ("xs_mom", "tsmom"):
    out[rule] = {}
    for name, kw in cases.items():
        r = run(rule=rule, **kw); out[rule][name] = r
        print(f"{rule:7s} {name:34s} ret {r['return_pct']:8.1f}%  sharpe {r['sharpe']}  maxDD {r['max_dd_pct']}%  {r['by_year']}", flush=True)
json.dump(out, open(os.path.join(sys.argv[2], "trend_robust.json"), "w"), indent=1)
