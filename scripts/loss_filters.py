"""Loss-period trading bans and reversal, applied to daily TSMOM (vol-targeted 20%).

  python3 scripts/loss_filters.py var-daily var-ml

The strategy is always computed in the background ("shadow"); a filter decides each
day, from data up to the previous close, whether to hold the book (1), stay flat (0)
or, for the reversal variants, hold the opposite book (-1). Switching the book on/off
costs its gross exposure x 8 bps; reversing costs twice that.

Filters (each fixed before looking; thresholds are round numbers, not searched):
  F1 own-momentum-60   trade only if the shadow's trailing 60-day return > 0
  F2 own-momentum-20   same with 20 days
  F3 own-drawdown      stop when the shadow is >10% below its 1-year high; resume at a new 20-day high
  F4 btc-regime        longs only when BTC > its 200-day average, shorts only when below
  F5 vol-regime        trade only when BTC 30-day vol is above its 1-year median
  R1 reverse-60        hold the opposite book when the shadow's trailing 60-day return < 0
  R2 reverse-20        same with 20 days
Design window: 2024-01-01 onward (Hyperliquid era). Confirmation window: 2021-2023,
never used for these choices. A filter "passes" only if it beats the plain strategy in
BOTH windows on return and on max drawdown.
"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trend_daily as td

COST = 0.0008


def book(P):
    W = td.weights(P, "tsmom")
    net, gross, to = td.backtest(P, W)
    scale = (0.20 / (net.rolling(60).std() * np.sqrt(365))).clip(upper=1.0).shift(1).fillna(0.0)
    Wv = W.mul(scale, axis=0)
    R = P.pct_change().fillna(0.0)
    Wp = Wv.shift(1).fillna(0.0)
    long_r = (Wp.clip(lower=0) * R).sum(axis=1)
    short_r = (Wp.clip(upper=0) * R).sum(axis=1)
    to = (Wv - Wv.shift(1).fillna(0.0)).abs().sum(axis=1)
    fund = Wp.clip(lower=0).sum(axis=1) * td.LONG_FUND
    gross_exp = Wp.abs().sum(axis=1)
    return long_r, short_r, to, fund, gross_exp


def apply(sig_long, sig_short, long_r, short_r, to, fund, gexp):
    """sig_* in {-1,0,1} decided at t-1 close for each side."""
    sl, ss = sig_long.shift(1).fillna(1), sig_short.shift(1).fillna(1)
    r = sl * long_r + ss * short_r
    trade_cost = to * COST * ((sl != 0) | (ss != 0))
    switch = ((sl.diff().abs().fillna(0) + ss.diff().abs().fillna(0)) / 2) * gexp * COST
    f = fund * (sl > 0) - fund * (sl < 0) * 0          # reversed longs (shorts) get no funding credit
    return r - trade_cost - switch - f


def stats(r):
    eq = (1 + r).cumprod()
    return {"ret_pct": round((eq.iloc[-1] - 1) * 100, 1), "ann_pct": round((eq.iloc[-1] ** (365 / len(r)) - 1) * 100, 1),
            "sharpe": round(r.mean() / r.std() * np.sqrt(365), 2) if r.std() > 0 else None,
            "max_dd_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 1),
            "time_in_pct": None}


def main():
    P = td.load(sys.argv[1]); P = P[P.index >= "2020-10-01"]
    lr, sr, to, fund, gexp = book(P)
    base = lr + sr - to * COST - fund
    sh = (1 + base).cumprod()
    one = pd.Series(1.0, index=base.index)
    btc = P["BTC"]; btc_vol = np.log(btc).diff().rolling(30).std()
    sig = {
        "plain": (one, one),
        "F1 own-momentum-60": ((sh / sh.shift(60) - 1 > 0).astype(float),) * 2,
        "F2 own-momentum-20": ((sh / sh.shift(20) - 1 > 0).astype(float),) * 2,
        "F4 btc-regime": ((btc > btc.rolling(200).mean()).astype(float), (btc < btc.rolling(200).mean()).astype(float)),
        "F5 vol-regime": ((btc_vol > btc_vol.rolling(365).median()).astype(float),) * 2,
        "R1 reverse-60": ((sh / sh.shift(60) - 1 > 0).astype(float) * 2 - 1,) * 2,
        "R2 reverse-20": ((sh / sh.shift(20) - 1 > 0).astype(float) * 2 - 1,) * 2,
    }
    # F3 own drawdown with resume at a new 20-day high (path dependent)
    on, s3 = True, []
    hi365 = sh.rolling(365, min_periods=60).max(); hi20 = sh.rolling(20).max()
    for t in sh.index:
        if on and sh[t] < 0.9 * hi365[t]:
            on = False
        elif not on and sh[t] >= hi20[t]:
            on = True
        s3.append(1.0 if on else 0.0)
    sig["F3 own-drawdown"] = (pd.Series(s3, index=sh.index),) * 2
    windows = {"design 2024+": ("2024-01-01", "2027-01-01"), "confirm 2021-2023": ("2021-01-01", "2024-01-01")}
    res = {}
    for name, (a, b) in sig.items():
        r = apply(a.reindex(base.index).fillna(0), b.reindex(base.index).fillna(0), lr, sr, to, fund, gexp)
        res[name] = {w: stats(r[(r.index >= x) & (r.index < y)]) for w, (x, y) in windows.items()}
        res[name]["by_year"] = {str(y): round(((1 + r[r.index.year == y]).prod() - 1) * 100, 1) for y in range(2021, 2027)}
    p = res["plain"]
    for name, v in res.items():
        ok = all(v[w]["ret_pct"] > p[w]["ret_pct"] and v[w]["max_dd_pct"] < p[w]["max_dd_pct"] for w in windows) if name != "plain" else None
        v["pass"] = ok
        print(f"{name:20s} pass={ok!s:5s} design {v['design 2024+']['ret_pct']:7.1f}% dd {v['design 2024+']['max_dd_pct']:5.1f}% | confirm {v['confirm 2021-2023']['ret_pct']:7.1f}% dd {v['confirm 2021-2023']['max_dd_pct']:5.1f}% | {v['by_year']}")
    json.dump(res, open(os.path.join(sys.argv[2], "loss_filters_tsmom.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
