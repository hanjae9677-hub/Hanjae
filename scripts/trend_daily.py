"""Daily trend / momentum on Hyperliquid perps, 2021 -> now, three textbook rules.

  python3 scripts/trend_daily.py var-daily var-ml

Rules (fixed in advance, no parameters searched):
  tsmom      every Monday, each coin: sign of its 28-day return, sized to equal risk
             (0.4 / annualised 30-day vol), weights scaled so gross exposure <= 1.
  long_trend every Monday, long (equal weight) the coins whose close > 50-day SMA, else cash.
  xs_mom     every Monday, long the top fifth and short the bottom fifth by 28-day
             return, equal weight, gross 1.
Costs: 8 bps per unit of turnover (fee + slippage). Funding: longs are charged 10%
a year, shorts get nothing (conservative: in most years shorts receive funding).
Only coins with 60+ days of history count. Caveat: the coin list is today's top
markets, so coins that died along the way are missing (survivorship bias, which
flatters long-only rules most).
"""
import glob, json, os, sys
import numpy as np, pandas as pd

COST, LONG_FUND = 0.0008, 0.10 / 365


def load(path):
    px = {}
    for p in sorted(glob.glob(os.path.join(path, "*.json"))):
        d = json.load(open(p))
        if d["coin"].startswith("xyz:") or len(d["candles"]) < 120:
            continue
        s = pd.Series({pd.Timestamp(int(k["t"]), unit="ms"): float(k["c"]) for k in d["candles"]})
        px[d["coin"]] = s
    P = pd.DataFrame(px).sort_index()
    return P


def weights(P, rule):
    ret28 = P / P.shift(28) - 1
    vol = np.log(P).diff().rolling(30).std() * np.sqrt(365)
    sma50 = P.rolling(50).mean()
    ok = P.notna() & P.shift(60).notna()
    W = pd.DataFrame(0.0, index=P.index, columns=P.columns)
    mondays = P.index[P.index.dayofweek == 0]
    last = pd.Series(0.0, index=P.columns)
    for t in P.index:
        if t in mondays:
            o = ok.loc[t]
            if rule == "tsmom":
                w = (np.sign(ret28.loc[t]) * (0.4 / vol.loc[t])).where(o, 0).fillna(0)
            elif rule == "long_trend":
                w = ((P.loc[t] > sma50.loc[t]) & o).astype(float)
            else:  # xs_mom
                r = ret28.loc[t].where(o).dropna()
                w = pd.Series(0.0, index=P.columns)
                if len(r) >= 10:
                    q = r.rank(pct=True)
                    w[q[q > 0.8].index] = 1.0; w[q[q <= 0.2].index] = -1.0
            g = w.abs().sum()
            last = w / g if g > 1 else w
            if rule == "long_trend" and g > 0:
                last = w / g
        W.loc[t] = last
    return W


def backtest(P, W):
    R = P.pct_change().fillna(0.0)
    Wp = W.shift(1).fillna(0.0)                         # trade at close, earn from next day
    gross = (Wp * R).sum(axis=1)
    turnover = (W - W.shift(1).fillna(0.0)).abs().sum(axis=1)
    fund = Wp.clip(lower=0).sum(axis=1) * LONG_FUND
    net = gross - turnover * COST - fund
    return net, gross, turnover


def stats(r):
    if len(r) < 20:
        return None
    eq = (1 + r).cumprod()
    return {"return_pct": round((eq.iloc[-1] - 1) * 100, 1),
            "sharpe": round(r.mean() / r.std() * np.sqrt(365), 2) if r.std() > 0 else None,
            "max_dd_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 1)}


def main():
    P = load(sys.argv[1]); out = sys.argv[2]
    P = P[P.index >= "2020-10-01"]
    btc = P["BTC"].pct_change().fillna(0)
    res = {"coins": int(P.shape[1]), "start": str(P.index[0].date()), "end": str(P.index[-1].date())}
    for rule in ("tsmom", "long_trend", "xs_mom"):
        W = weights(P, rule)
        net, gross, to = backtest(P, W)
        net = net[net.index >= "2021-01-01"]
        yrs = {str(y): stats(net[net.index.year == y]) for y in sorted(set(net.index.year))}
        res[rule] = {"all": stats(net), "by_year": yrs, "avg_daily_turnover": round(float(to.mean()), 3),
                     "equity": [[str(t.date()), round(float(v), 4)] for t, v in (1 + net).cumprod().iloc[::7].items()]}
        print(rule, json.dumps(res[rule]["all"]), {y: (v or {}).get("return_pct") for y, v in yrs.items()}, flush=True)
    b = btc[btc.index >= "2021-01-01"]
    res["btc_hold"] = {"all": stats(b), "by_year": {str(y): stats(b[b.index.year == y]) for y in sorted(set(b.index.year))},
                       "equity": [[str(t.date()), round(float(v), 4)] for t, v in (1 + b).cumprod().iloc[::7].items()]}
    print("btc_hold", json.dumps(res["btc_hold"]["all"]), {y: (v or {}).get("return_pct") for y, v in res["btc_hold"]["by_year"].items()})
    json.dump(res, open(os.path.join(out, "trend_daily.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
