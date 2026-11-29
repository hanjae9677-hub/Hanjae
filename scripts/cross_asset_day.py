"""Day trading across asset classes on Hyperliquid xyz perps (stocks, indices, FX, commodities),
~6-16 months of 2h bars. Same rules as for crypto, fixed before looking:

  python3 scripts/cross_asset_day.py var-xyz var-ml

  vb        volatility breakout k=0.5 on UTC days (enter at open + 0.5 x previous range,
            exit at the day's close), long only
  im12      intraday momentum: sign of 00:00-12:00 UTC return, held 12:00-24:00 UTC
  us_hours  long only during US cash hours (14:00-20:00 UTC bars) vs
  off_hours long only outside them (the 'overnight effect' for stocks)
Cost 6 bps per round trip for stocks/indices/FX/commodities perps (Hyperliquid taker 4.5 bps
fee + ~1.5 bps slippage on these books), 15 bps reported for comparison.
Halves of each asset's history are compared; per-class equal-weight books are reported.
"""
import glob, json, os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from jevtrader.indicators import candles_frame  # noqa: E402


def frames(j):
    df = candles_frame(j["h2"])
    df["t"] = pd.to_datetime(df["ts"] - 1, unit="ms")
    df["day"] = df["t"].dt.floor("D"); df["hr"] = df["t"].dt.hour + 1          # hour at bar close
    return df


def day_rules(df, cost):
    out = {}
    g = df.groupby("day")
    o = g["o"].first(); h = g["h"].max(); l = g["l"].min(); c = g["c"].last(); n = g.size()
    full = n >= 11
    rng = (h - l).shift(1); up = o + 0.5 * rng
    out["vb"] = pd.Series(np.where(h >= up, c / up - 1 - cost, 0.0), index=o.index)[full & rng.notna()]
    mid = df[df["hr"] == 12].set_index("day")["c"]
    first = mid / o.reindex(mid.index) - 1
    rest = c.reindex(mid.index) / mid - 1
    out["im12"] = (np.sign(first) * rest - cost).dropna()
    us = df[(df["hr"] > 14) & (df["hr"] <= 20)]
    off = df[~((df["hr"] > 14) & (df["hr"] <= 20))]
    r_us = (us["c"] / us["o"] - 1).groupby(us["day"]).apply(lambda x: (1 + x).prod() - 1)
    r_off = (off["c"] / off["o"] - 1).groupby(off["day"]).apply(lambda x: (1 + x).prod() - 1)
    out["us_hours"] = r_us - cost
    out["off_hours"] = r_off - cost
    out["hold"] = c.pct_change().dropna()
    return out


def stats(r):
    r = r.dropna()
    if len(r) < 40:
        return None
    eq = (1 + r).cumprod(); yrs = len(r) / 365
    return {"days": len(r), "ann_pct": round((eq.iloc[-1] ** (1 / yrs) - 1) * 100, 1),
            "sharpe": round(r.mean() / r.std() * np.sqrt(365), 2) if r.std() > 0 else None,
            "max_dd_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 1)}


def main():
    src, out = sys.argv[1:3]
    res = {"assets": {}, "classes": {}}
    by_class = {}
    for cost_name, cost in (("6bps", 0.0006), ("15bps", 0.0015)):
        books = {}
        for p in sorted(glob.glob(os.path.join(src, "*.json"))):
            j = json.load(open(p))
            if len(j["h2"]) < 1500:
                continue
            cls, name = os.path.basename(p)[:-5].split("__")
            rr = day_rules(frames(j), cost)
            if cost_name == "6bps":
                res["assets"][name] = {"class": cls}
            for rule, r in rr.items():
                h = r.index[len(r) // 2]
                key = f"{rule}_{cost_name}"
                res["assets"][name][key] = {"H1": stats(r[r.index < h]), "H2": stats(r[r.index >= h]), "all": stats(r)}
                books.setdefault((cls, rule), []).append(r.rename(name))
        for (cls, rule), lst in books.items():
            b = pd.concat(lst, axis=1).mean(axis=1, skipna=True).dropna()
            h = b.index[len(b) // 2]
            res["classes"].setdefault(cls, {})[f"{rule}_{cost_name}"] = {"H1": stats(b[b.index < h]), "H2": stats(b[b.index >= h]), "all": stats(b), "n": len(lst)}
    for cls, v in res["classes"].items():
        print(f"== {cls}")
        for k in ("hold_6bps", "vb_6bps", "vb_15bps", "im12_6bps", "us_hours_6bps", "off_hours_6bps"):
            x = v.get(k)
            if x:
                print(f"  {k:16s} n={x['n']:2d} all {x['all']} | H1 sharpe {x['H1'] and x['H1']['sharpe']} H2 sharpe {x['H2'] and x['H2']['sharpe']}")
    rows = []
    for a, v in res["assets"].items():
        for rule in ("vb_6bps", "im12_6bps", "off_hours_6bps"):
            x = v.get(rule)
            if x and x["H1"] and x["H2"]:
                rows.append((a, v["class"], rule, x["H1"]["sharpe"], x["H2"]["sharpe"]))
    for rule in ("vb_6bps", "im12_6bps", "off_hours_6bps"):
        sub = [(a, h1, h2) for a, c, r, h1, h2 in rows if r == rule]
        if len(sub) >= 8:
            s1 = pd.Series({a: h1 for a, h1, _ in sub}); s2 = pd.Series({a: h2 for a, _, h2 in sub})
            res.setdefault("persistence", {})[rule] = {"rank_corr": round(float(s1.rank().corr(s2.rank())), 3), "n": len(sub),
                                                       "both_positive": [a for a, h1, h2 in sub if (h1 or 0) > 0.5 and (h2 or 0) > 0.5]}
    print("persistence", res.get("persistence"))
    json.dump(res, open(os.path.join(out, "cross_asset_day.json"), "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
