"""Pairs mean reversion and calendar effects, rules fixed before looking.

  python3 scripts/pairs_season.py var-daily var-big var-ml

Pairs: all 105 pairs of 15 majors, daily. z = (log ratio - 60d mean) / 60d std.
  Enter when |z| > 2 (short the rich leg, long the cheap one, 1 unit each), exit when
  |z| < 0.5 or after 20 days. Book = equal weight over open pairs, gross <= 1.
  Cost 8 bps per leg trade (4 per round trip). Design 2024+, confirm 2021-2023.
Calendar (daily): mean equal-weight market return by weekday; the best and worst weekday
  in the design window are traded (long best day / short worst day, majors equal weight)
  in the confirm window, and vice versa.
Calendar (2h bars, 1 year, 49 markets): mean market return by UTC 2h slot in the first
  half; long the best slot, short the worst in the second half.
"""
import glob, itertools, json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import trend_daily as td
from xs_short_mom import MAJORS
from jevtrader.indicators import candles_frame

COST = 0.0008


def pairs(P):
    L = np.log(P[MAJORS])
    R = P[MAJORS].pct_change().fillna(0.0)
    pnl = pd.Series(0.0, index=P.index); n_open = pd.Series(0, index=P.index)
    books = []
    for a, b in itertools.combinations(MAJORS, 2):
        x = L[a] - L[b]; z = (x - x.rolling(60).mean()) / x.rolling(60).std()
        pos, age, p = 0, 0, np.zeros(len(P))
        for i in range(1, len(P)):
            if pos == 0:
                if z.iloc[i - 1] > 2: pos, age = -1, 0
                elif z.iloc[i - 1] < -2: pos, age = 1, 0
                if pos: p[i] -= 2 * COST
            else:
                age += 1
                if abs(z.iloc[i - 1]) < 0.5 or age >= 20 or np.isnan(z.iloc[i - 1]):
                    p[i] -= 2 * COST; pos = 0
            if pos:
                p[i] += pos * (R[a].iloc[i] - R[b].iloc[i]) / 2
        books.append(pd.Series(p, index=P.index))
        n_open = n_open + (pd.Series(p, index=P.index) != 0).astype(int)
    S = pd.concat(books, axis=1)
    active = (S != 0).sum(axis=1).clip(lower=1)
    return S.sum(axis=1) / np.maximum(active, 10)          # at least 10 slots so one pair is <= 10%


def stats(r):
    eq = (1 + r).cumprod()
    return {"ret_pct": round((eq.iloc[-1] - 1) * 100, 1), "sharpe": round(r.mean() / r.std() * np.sqrt(365), 2) if r.std() > 0 else None,
            "max_dd_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 1)}


def main():
    P = td.load(sys.argv[1]); P = P[P.index >= "2020-06-01"]
    res = {}
    pr = pairs(P)
    res["pairs"] = {"design_2024+": stats(pr[pr.index >= "2024-01-01"]), "confirm_2021_2023": stats(pr[(pr.index >= "2021-01-01") & (pr.index < "2024-01-01")]),
                    "by_year": {str(y): round(((1 + pr[pr.index.year == y]).prod() - 1) * 100, 1) for y in range(2021, 2027)}}
    print("pairs", res["pairs"], flush=True)
    mk = P[MAJORS].pct_change().mean(axis=1)
    d, c = mk[mk.index >= "2024-01-01"], mk[(mk.index >= "2021-01-01") & (mk.index < "2024-01-01")]
    out = {}
    for fit, test, name in ((d, c, "design->confirm"), (c, d, "confirm->design")):
        by = fit.groupby(fit.index.dayofweek).mean()
        best, worst = int(by.idxmax()), int(by.idxmin())
        r = test.where(test.index.dayofweek == best, 0) - test.where(test.index.dayofweek == worst, 0)
        r = r - ((test.index.dayofweek == best) | (test.index.dayofweek == worst)) * 2 * COST
        out[name] = {"best_day": best, "worst_day": worst, **stats(pd.Series(r, index=test.index))}
    res["weekday"] = out; print("weekday", out, flush=True)
    rows = []
    for p in glob.glob(os.path.join(sys.argv[2], "*.json")):
        j = json.load(open(p))
        if j["coin"].startswith("xyz:") or len(j["candles"]) < 3000:
            continue
        df = candles_frame(j["candles"]); df["r"] = df["c"].pct_change(); df["coin"] = j["coin"]
        rows.append(df[["ts", "r", "coin"]])
    X = pd.concat(rows); m2 = X.groupby("ts")["r"].mean().dropna()
    m2.index = pd.to_datetime(m2.index, unit="ms"); slot = m2.index.hour
    half = m2.index[len(m2) // 2]
    a, b = m2[m2.index < half], m2[m2.index >= half]
    out2 = {}
    for fit, test, name in ((a, b, "H1->H2"), (b, a, "H2->H1")):
        by = fit.groupby(fit.index.hour).mean(); best, worst = int(by.idxmax()), int(by.idxmin())
        r = test.where(test.index.hour == best, 0) - test.where(test.index.hour == worst, 0)
        r = r - ((test.index.hour == best) | (test.index.hour == worst)) * 2 * COST
        out2[name] = {"best_slot_utc": best, "worst_slot_utc": worst, **stats(pd.Series(r, index=test.index))}
    res["hour_slot"] = out2; print("hour slot", out2)
    json.dump(res, open(os.path.join(sys.argv[3], "pairs_season.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
