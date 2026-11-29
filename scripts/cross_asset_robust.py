"""Robustness of the two cross-asset day-trading results that looked good
(stock-perp volatility breakout, commodity-perp intraday momentum). Nothing here is used to
pick parameters; it only asks whether the result survives small changes.

  python3 scripts/cross_asset_robust.py var-xyz var-ml

  - per-asset results and cost sensitivity (0 / 3 / 6 / 10 / 15 bps per round trip)
  - leave-one-out: class book without each asset in turn (is it one asset?)
  - parameter neighbours: VB k 0.3 / 0.5 / 0.7; IM split hour 8 / 12 / 16
  - weekdays only (underlying cash markets open) vs all days
  - exposure-adjusted drift: VB is long only part of the time; compare with holding
    for the same fraction of days
  - monthly hit rate of the class book
"""
import glob, json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from jevtrader.indicators import candles_frame  # noqa: E402


def frame(j):
    df = candles_frame(j["h2"]); df["t"] = pd.to_datetime(df["ts"] - 1, unit="ms")
    df["day"] = df["t"].dt.floor("D"); df["hr"] = df["t"].dt.hour + 1
    return df


def daily(df):
    g = df.groupby("day")
    return pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last(), "n": g.size()})


def vb(d, k, cost):
    rng = (d["h"] - d["l"]).shift(1); up = d["o"] + k * rng
    r = pd.Series(np.where(d["h"] >= up, d["c"] / up - 1 - cost, 0.0), index=d.index)
    return r[(d["n"] >= 11) & rng.notna()]


def im(df, d, split, cost):
    mid = df[df["hr"] == split].set_index("day")["c"]
    first = mid / d["o"].reindex(mid.index) - 1; rest = d["c"].reindex(mid.index) / mid - 1
    return (np.sign(first) * rest - cost).dropna()


def st(r):
    r = r.dropna()
    if len(r) < 40: return None
    eq = (1 + r).cumprod(); yrs = len(r) / 365
    return {"ann": round((eq.iloc[-1] ** (1 / yrs) - 1) * 100, 1), "sh": round(r.mean() / r.std() * np.sqrt(365), 2) if r.std() > 0 else None,
            "dd": round(float((1 - eq / eq.cummax()).max()) * 100, 1), "days": len(r)}


def main():
    src, out = sys.argv[1:3]
    A = {}
    for p in sorted(glob.glob(os.path.join(src, "*.json"))):
        j = json.load(open(p))
        if len(j["h2"]) < 1500: continue
        cls, name = os.path.basename(p)[:-5].split("__")
        df = frame(j); A[name] = (cls, df, daily(df))
    res = {"span": {n: [str(d.index[0].date()), str(d.index[-1].date())] for n, (_, _, d) in A.items()}}
    tests = {"stock_vb": ("stock", lambda df, d, c, **kw: vb(d, kw.get("k", 0.5), c)),
             "commodity_im": ("commodity", lambda df, d, c, **kw: im(df, d, kw.get("split", 12), c)),
             "index_vb": ("index", lambda df, d, c, **kw: vb(d, kw.get("k", 0.5), c)),
             "commodity_vb": ("commodity", lambda df, d, c, **kw: vb(d, kw.get("k", 0.5), c)),
             "stock_im": ("stock", lambda df, d, c, **kw: im(df, d, kw.get("split", 12), c))}
    for tname, (cls, fn) in tests.items():
        names = [n for n, v in A.items() if v[0] == cls]
        R = {}
        r = {"per_asset": {}, "cost": {}, "loo": {}, "neighbours": {}}
        for cost in (0.0, 0.0003, 0.0006, 0.0010, 0.0015):
            ser = {n: fn(A[n][1], A[n][2], cost) for n in names}
            b = pd.DataFrame(ser).mean(axis=1).dropna()
            r["cost"][f"{cost*1e4:.0f}bps"] = st(b)
            if cost == 0.0006:
                R = ser
                for n, s in ser.items():
                    h = s.index[len(s) // 2]
                    r["per_asset"][n] = {"all": st(s), "H1": st(s[s.index < h]), "H2": st(s[s.index >= h]),
                                         "c15": st(fn(A[n][1], A[n][2], 0.0015))}
        b = pd.DataFrame(R).mean(axis=1).dropna()
        for n in names:
            r["loo"][n] = st(pd.DataFrame({k: v for k, v in R.items() if k != n}).mean(axis=1).dropna())
        if tname.endswith("vb"):
            for k in (0.3, 0.5, 0.7):
                r["neighbours"][f"k={k}"] = st(pd.DataFrame({n: fn(A[n][1], A[n][2], 0.0006, k=k) for n in names}).mean(axis=1).dropna())
        else:
            for s in (8, 10, 12, 14, 16):
                r["neighbours"][f"split={s}"] = st(pd.DataFrame({n: fn(A[n][1], A[n][2], 0.0006, split=s) for n in names}).mean(axis=1).dropna())
        wd = b[b.index.dayofweek < 5]; we = b[b.index.dayofweek >= 5]
        r["weekday"] = st(wd); r["weekend_mean_bps"] = round(float(we.mean() * 1e4), 1) if len(we) else None
        r["weekday_mean_bps"] = round(float(wd.mean() * 1e4), 1)
        m = (1 + b).resample("ME").prod() - 1
        r["monthly"] = {str(k.date())[:7]: round(float(v) * 100, 2) for k, v in m.items()}
        r["months_positive"] = f"{int((m > 0).sum())}/{len(m)}"
        if tname.endswith("vb"):
            ex = pd.DataFrame({n: (fn(A[n][1], A[n][2], 0.0) != 0).astype(float) for n in names}).mean(axis=1)
            hold = pd.DataFrame({n: A[n][2]["c"].pct_change() for n in names}).mean(axis=1).reindex(b.index)
            r["exposure_pct"] = round(float(ex.mean()) * 100, 1)
            r["hold_same_exposure_ann"] = round(float(((1 + hold.mean() * ex.mean()) ** 365 - 1) * 100), 1)
            r["hold_ann"] = st(hold)
        res[tname] = r
        print(f"== {tname} ({len(names)} assets) months+ {r['months_positive']}")
        print("  cost:", {k: (v['ann'], v['sh']) for k, v in r['cost'].items() if v})
        print("  neighbours:", {k: (v['ann'], v['sh']) for k, v in r['neighbours'].items() if v})
        print("  weekday:", r['weekday'], "mean bps wd/we", r['weekday_mean_bps'], r['weekend_mean_bps'])
        print("  loo min/max ann:", min(v['ann'] for v in r['loo'].values() if v), max(v['ann'] for v in r['loo'].values() if v))
        print("  per asset sharpe (6bps all, H1, H2, 15bps ann):", {n: (v['all']['sh'], v['H1'] and v['H1']['sh'], v['H2'] and v['H2']['sh'], v['c15'] and v['c15']['ann']) for n, v in r['per_asset'].items() if v['all']})
        if "exposure_pct" in r:
            print("  exposure", r["exposure_pct"], "% · hold same exposure ann", r["hold_same_exposure_ann"], "· hold", r["hold_ann"])
    json.dump(res, open(os.path.join(out, "cross_asset_robust.json"), "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
