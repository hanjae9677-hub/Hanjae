"""Intraday momentum, checked hard. Rule: at a split hour H (UTC), take the sign of the
return from the day's 00:00 open to H; hold that direction until 24:00 UTC; flat overnight.

  python3 scripts/im_deep.py var-big var-fresh-dydx-2024-11-28 var-ml

Reported (nothing is chosen from these; H=12 and 15 bps stay the reference):
  - split hour 8 / 12 / 16, costs 10 / 15 / 25 bps
  - crypto vs stock/commodity perps (xyz:)
  - liquid majors only (BTC, ETH, SOL)
  - unseen check: dYdX 2h candles 2024-11 -> 2025-11 (another venue, a year before)
  - a strength filter (trade only when |first-part return| is above its trailing
    30-day median) as a variant
"""
import glob, json, os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from jevtrader.indicators import candles_frame  # noqa: E402


def daily_parts(df, split):
    """df: candles_frame (ts = bar close). Returns per UTC day: first-part return, rest-of-day return."""
    t = pd.to_datetime(df["ts"] - 1, unit="ms")
    # day open = previous bar's close, so open and close use the same price series
    # (on dYdX "c" is the book mid while "o" is a trade price; mixing them adds the spread)
    x = pd.DataFrame({"day": t.dt.floor("D"), "hr": t.dt.hour + t.dt.minute / 60 + 1 / 60, "o": df["c"].shift(1).values, "c": df["c"].values})
    out = []
    for day, g in x.groupby("day"):
        g = g.sort_values("hr")
        first = g[g["hr"] <= split + 1e-9]
        if first.empty or first["hr"].iloc[-1] < split - 0.01 or g["hr"].iloc[-1] < 23.9:
            continue
        o0, mid, close = g["o"].iloc[0], first["c"].iloc[-1], g["c"].iloc[-1]
        out.append((day, mid / o0 - 1, close / mid - 1))
    return pd.DataFrame(out, columns=["day", "first", "rest"]).set_index("day")


def strat(parts, cost, filt=False):
    sig = np.sign(parts["first"])
    if filt:
        thr = parts["first"].abs().rolling(30, min_periods=10).median().shift(1)
        sig = sig.where(parts["first"].abs() > thr, 0.0)
    return sig * parts["rest"] - cost * (sig != 0)


def stats(r):
    if len(r) < 40:
        return None
    eq = (1 + r).cumprod(); yrs = len(r) / 365
    return {"days": len(r), "ann_pct": round((eq.iloc[-1] ** (1 / yrs) - 1) * 100, 1),
            "sharpe": round(r.mean() / r.std() * np.sqrt(365), 2) if r.std() > 0 else None,
            "max_dd_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 1),
            "hit_pct": round((r[r != 0] > 0).mean() * 100, 1), "avg_bps": round(r[r != 0].mean() * 1e4, 1)}


def load(paths):
    out = {}
    for p in paths:
        j = json.load(open(p))
        if "candles" in j:
            out[j["coin"]] = j["candles"]
        else:
            for c, v in j.items():
                out[c.replace("-USD", "")] = v["candles"]
    return {c: v for c, v in out.items() if len(v) >= 2000}


def book(P, split, cost, coins=None, filt=False):
    R = {}
    for c, parts in P[split].items():
        if coins is None or c in coins:
            R[c] = strat(parts, cost, filt)
    if not R:
        return None
    b = pd.DataFrame(R).mean(axis=1).dropna()
    h = b.index[len(b) // 2]
    return {"all": stats(b), "H1": stats(b[b.index < h]), "H2": stats(b[b.index >= h]), "n": len(R)}


def main():
    big, fresh, out = sys.argv[1:4]
    HL = load(sorted(glob.glob(os.path.join(big, "*.json"))))
    DY = load(sorted(glob.glob(os.path.join(fresh, "dydx_crypto", "candles.json")) + glob.glob(os.path.join(fresh, "more", "*.json"))))
    res = {}
    for name, src in (("hyperliquid_2025_26", HL), ("dydx_2024_25_unseen", DY)):
        P = {s: {c: daily_parts(candles_frame(v), s) for c, v in src.items()} for s in (8, 12, 16)}
        crypto = [c for c in src if not c.startswith("xyz:")]
        xyz = [c for c in src if c.startswith("xyz:")]
        r = {}
        for s in (8, 12, 16):
            for cost in (0.0010, 0.0015, 0.0025):
                r[f"split{s}_cost{int(cost*1e4)}_crypto"] = book(P, s, cost, crypto)
        r["split12_cost15_majors"] = book(P, 12, 0.0015, ["BTC", "ETH", "SOL"])
        r["split12_cost15_xyz"] = book(P, 12, 0.0015, xyz) if xyz else None
        r["split12_cost15_crypto_filtered"] = book(P, 12, 0.0015, crypto, filt=True)
        per = {}
        for c in crypto:
            st = stats(strat(P[12][c], 0.0015))
            if st:
                per[c] = st
        r["per_coin_split12"] = per
        res[name] = r
        print(f"== {name} ({len(crypto)} crypto, {len(xyz)} xyz)")
        for k, v in r.items():
            if k != "per_coin_split12" and v:
                print(f"  {k:32s} all {v['all']} | H1 sharpe {v['H1'] and v['H1']['sharpe']} H2 sharpe {v['H2'] and v['H2']['sharpe']}")
        best = sorted(per.items(), key=lambda kv: -(kv[1]['sharpe'] or -9))
        print("  per coin (split12, 15bps), sharpe:", [(c, s['sharpe'], s['ann_pct']) for c, s in best])
    json.dump(res, open(os.path.join(out, "im_deep.json"), "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
