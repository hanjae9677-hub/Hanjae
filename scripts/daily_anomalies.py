"""More daily strategies on Hyperliquid perps, each rule fixed before looking:

  python3 scripts/daily_anomalies.py var-daily var-ml

  tsmom_ensemble  average of sign(return) over 7/14/28/56/112 days, x 0.4/vol, gross <= 1,
                  weekly; then the 20% book-vol target (as TSMOM).
  xs_reversal_1d  daily: long the bottom fifth by 1-day return, short the top fifth.
  xs_reversal_7d  weekly: same on 7-day return.
  low_vol         weekly: long the lowest-volatility fifth (30d), short the highest.
  bab             weekly: long the lowest-beta fifth (90d beta to BTC), short the highest,
                  each side scaled to beta 1 so the book is beta-neutral.
  vol_breakout    per coin: when 20-day Bollinger width is in its lowest 20% of the past
                  year and close breaks the 20-day high (low), go long (short) for 10 days.
  btc_sma         BTC only: long above the 200-day average, short below.
Costs 8 bps per unit turnover; longs pay 10%/yr funding. Design window 2024+, confirm
window 2021-2023. Pass = positive in both windows with Sharpe > 0.5 in both.
"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trend_daily as td


def vt(P, W, target=0.20):
    net, _, _ = td.backtest(P, W)
    s = (target / (net.rolling(60).std() * np.sqrt(365))).clip(upper=1.0).shift(1).fillna(0.0)
    return W.mul(s, axis=0)


def weekly(P, fn):
    W = pd.DataFrame(0.0, index=P.index, columns=P.columns); last = pd.Series(0.0, index=P.columns)
    for t in P.index:
        if t.dayofweek == 0:
            last = fn(t)
        W.loc[t] = last
    return W


def quint(score, ok, q=0.2):
    s = score.where(ok).dropna(); w = pd.Series(0.0, index=score.index)
    if len(s) >= 10:
        r = s.rank(pct=True); lo, hi = r[r <= q].index, r[r > 1 - q].index
        w[lo] = 0.5 / len(lo); w[hi] = -0.5 / len(hi)
    return w


def strategies(P):
    R = P.pct_change(); lv = np.log(P).diff()
    vol30 = lv.rolling(30).std() * np.sqrt(365)
    ok = P.notna() & P.shift(120).notna()
    out = {}
    lbs = (7, 14, 28, 56, 112)
    def ens(t):
        sig = sum(np.sign(P.loc[t] / P.shift(l).loc[t] - 1) for l in lbs) / len(lbs)
        w = (sig * 0.4 / vol30.loc[t]).where(ok.loc[t], 0).replace([np.inf, -np.inf], 0).fillna(0)
        g = w.abs().sum(); return w / g if g > 1 else w
    out["tsmom_ensemble"] = vt(P, weekly(P, ens))
    W = pd.DataFrame(0.0, index=P.index, columns=P.columns)
    r1 = R
    for t in P.index:
        W.loc[t] = -quint(r1.loc[t], ok.loc[t]) * 1.0          # long losers: quint gives +low/-high on score, so flip
    out["xs_reversal_1d"] = -W * -1                           # long bottom (low 1d return), short top
    out["xs_reversal_1d"] = W.mul(-1)
    out["xs_reversal_7d"] = weekly(P, lambda t: quint(P.loc[t] / P.shift(7).loc[t] - 1, ok.loc[t]))
    out["low_vol"] = weekly(P, lambda t: quint(vol30.loc[t], ok.loc[t]))
    btc = lv["BTC"]
    beta = lv.rolling(90).cov(btc).div(btc.rolling(90).var(), axis=0)
    def bab(t):
        b = beta.loc[t].where(ok.loc[t]).dropna(); w = pd.Series(0.0, index=P.columns)
        if len(b) >= 10:
            r = b.rank(pct=True); lo, hi = r[r <= 0.2].index, r[r > 0.8].index
            bl, bh = b[lo].mean(), b[hi].mean()
            if bl > 0.1 and bh > 0.1:
                w[lo] = (1 / bl) / len(lo); w[hi] = -(1 / bh) / len(hi)
                g = w.abs().sum(); w = w / g if g > 1 else w
        return w
    out["bab"] = weekly(P, bab)
    ma, sd = P.rolling(20).mean(), P.rolling(20).std()
    width = 4 * sd / ma
    lowq = width.rolling(365, min_periods=120).quantile(0.2)
    hi20, lo20 = P.shift(1).rolling(20).max(), P.shift(1).rolling(20).min()
    sig = pd.DataFrame(0.0, index=P.index, columns=P.columns)
    comp = (width.shift(1) <= lowq.shift(1))
    sig[(P > hi20) & comp] = 1.0; sig[(P < lo20) & comp] = -1.0
    hold = sig.replace(0, np.nan).ffill(limit=9).fillna(0.0).where(ok, 0.0)
    n = hold.abs().sum(axis=1).replace(0, np.nan)
    out["vol_breakout"] = hold.div(n.clip(lower=10), axis=0).fillna(0.0)
    b = P["BTC"]; wb = pd.DataFrame(0.0, index=P.index, columns=P.columns)
    wb["BTC"] = np.where(b > b.rolling(200).mean(), 1.0, -1.0); wb.loc[b.rolling(200).mean().isna(), "BTC"] = 0
    out["btc_sma"] = wb
    return out


def stats(r):
    eq = (1 + r).cumprod()
    return {"ret_pct": round((eq.iloc[-1] - 1) * 100, 1), "sharpe": round(r.mean() / r.std() * np.sqrt(365), 2) if r.std() > 0 else None,
            "max_dd_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 1)}


def main():
    P = td.load(sys.argv[1]); P = P[P.index >= "2020-06-01"]
    res = {}
    for name, W in strategies(P).items():
        net, _, to = td.backtest(P, W)
        d = net[net.index >= "2024-01-01"]; c = net[(net.index >= "2021-01-01") & (net.index < "2024-01-01")]
        sd, sc = stats(d), stats(c)
        ok = bool(sd["ret_pct"] > 0) and bool(sc["ret_pct"] > 0) and bool((sd["sharpe"] or 0) > 0.5) and bool((sc["sharpe"] or 0) > 0.5)  # noqa
        _unused = sd["ret_pct"] > 0 and sc["ret_pct"] > 0 and (sd["sharpe"] or 0) > 0.5 and (sc["sharpe"] or 0) > 0.5
        res[name] = {"design_2024+": sd, "confirm_2021_2023": sc, "pass": ok, "turnover_per_day": round(float(to.mean()), 3),
                     "by_year": {str(y): round(((1 + net[net.index.year == y]).prod() - 1) * 100, 1) for y in range(2021, 2027)}}
        print(f"{name:15s} pass={ok!s:5s} design {sd} | confirm {sc} | {res[name]['by_year']}", flush=True)
    json.dump(res, open(os.path.join(sys.argv[2], "daily_anomalies.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
