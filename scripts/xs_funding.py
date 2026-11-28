"""Cross-sectional funding strategy on Hyperliquid perps only (no spot, no second venue).

  python3 scripts/xs_funding.py var-daily var-ml FUNDING_DIR [FUNDING_DIR ...]

Rule (fixed before looking at results):
  - Every Monday, rank coins (with 60+ days of price history and 7 days of funding) by
    their trailing 7-day mean hourly funding rate.
  - Long the lowest-funding fifth, short the highest-funding fifth, equal weight,
    0.5 gross per side (dollar-neutral).
  - Daily P&L = sum(w * price return) + funding: a position pays w * daily funding sum
    (longs pay positive funding, shorts receive it).
  - Costs: 8 bps per unit of turnover.
Rationale: carry (shorts collect from crowded longs) plus the tendency of crowded,
high-funding coins to underperform. Variants reported, not chosen: tertiles; and a
version that only keeps the funding (price legs hedged away) for attribution.
"""
import glob, json, os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import trend_daily as td

COST, DAY = 0.0008, 86_400_000


def load_funding(dirs):
    f = {}
    for d in dirs:
        for p in glob.glob(os.path.join(d, "*.json")):
            j = json.load(open(p))
            if j["coin"].startswith("xyz:"):
                continue
            s = pd.Series({int(t) // DAY * DAY: float(r) for t, r in j["funding"]}) if False else None
            rows = pd.DataFrame(j["funding"], columns=["ts", "rate"])
            rows["day"] = pd.to_datetime(rows["ts"] // DAY * DAY, unit="ms")
            daily = rows.groupby("day")["rate"].agg(["sum", "count"])
            prev = f.get(j["coin"])
            f[j["coin"]] = daily if prev is None else pd.concat([prev, daily]).groupby(level=0).last()
    F = pd.DataFrame({c: v["sum"] for c, v in f.items()}).sort_index()
    N = pd.DataFrame({c: v["count"] for c, v in f.items()}).sort_index()
    return F.where(N >= 20)            # a day needs most of its 24 hourly prints


def run(P, F, q=0.2, funding_only=False):
    idx = F.index.intersection(P.index)
    P, F = P.reindex(idx), F.reindex(idx)
    cols = [c for c in F.columns if c in P.columns]
    P, F = P[cols], F[cols]
    R = P.pct_change()
    f7 = F.rolling(7, min_periods=6).mean()
    hist = P.notna() & P.shift(60).notna()
    W = pd.DataFrame(0.0, index=idx, columns=cols); last = pd.Series(0.0, index=cols)
    for t in idx:
        if t.dayofweek == 0:
            s = f7.loc[t].where(hist.loc[t]).dropna()
            w = pd.Series(0.0, index=cols)
            if len(s) >= 10:
                r = s.rank(pct=True)
                lo, hi = r[r <= q].index, r[r > 1 - q].index
                w[lo] = 0.5 / len(lo); w[hi] = -0.5 / len(hi)
            last = w
        W.loc[t] = last
    Wp = W.shift(1).fillna(0.0)
    price = (Wp * R.fillna(0.0)).sum(axis=1)
    fund = -(Wp * F.fillna(0.0)).sum(axis=1)
    to = (W - W.shift(1).fillna(0.0)).abs().sum(axis=1)
    net = (0 if funding_only else price) + fund - to * COST
    return net, price, fund, to


def stats(r):
    r = r[r.index >= r.index[0] + pd.Timedelta(days=8)]
    eq = (1 + r).cumprod()
    return {"days": len(r), "total_pct": round((eq.iloc[-1] - 1) * 100, 1),
            "ann_pct": round((eq.iloc[-1] ** (365 / len(r)) - 1) * 100, 1),
            "sharpe": round(r.mean() / r.std() * np.sqrt(365), 2) if r.std() > 0 else None,
            "max_dd_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 1)}


def main():
    P = td.load(sys.argv[1]); out = sys.argv[2]
    F = load_funding(sys.argv[3:])
    res = {"coins": int(F.shape[1]), "start": str(F.dropna(how="all").index[0].date()), "end": str(F.index[-1].date())}
    periods = {"2023-05→2024-11": ("2023-05-01", "2024-11-28"), "2024-11→2025-11": ("2024-11-28", "2025-11-28"),
               "2025-11→2026-11": ("2025-11-28", "2026-11-29")}
    for name, q, fo in (("quintile", 0.2, False), ("tertile", 1 / 3, False), ("quintile_funding_only", 0.2, True)):
        net, price, fund, to = run(P, F, q, fo)
        res[name] = {}
        for pn, (a, b) in periods.items():
            m = (net.index >= a) & (net.index < b)
            if m.sum() > 60 and net[m].abs().sum() > 0:
                res[name][pn] = {**stats(net[m]), "price_pct": round(price[m].sum() * 100, 1),
                                 "funding_pct": round(fund[m].sum() * 100, 1), "turnover_per_day": round(float(to[m].mean()), 3)}
        print(name, json.dumps(res[name]), flush=True)
    json.dump(res, open(os.path.join(out, "xs_funding.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
