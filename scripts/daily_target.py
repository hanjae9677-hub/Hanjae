"""Can a 1-2% per day target be reached? Two honest ways to try, on strategies already tested.

  python3 scripts/daily_target.py var-xyz var-ml

1. Leverage: scale the daily returns of the best candidates by L (costs scale too) and see
   the average day, the compound growth, the worst drawdown and whether the account is wiped
   out (a day losing 100% or more, or equity below 10% of the start).
2. A take-profit target on the trade itself: the stock-perp volatility breakout with a
   +1% / +2% take-profit (and optionally a -1% / -2% stop) inside the day, 2h bars, 10 bps.
   Bars after the entry bar only, so an exit is never assumed inside the bar that entered.
"""
import glob, json, os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from jevtrader.indicators import candles_frame  # noqa: E402

COST = 0.0010


def load(src, cls):
    out = {}
    for p in sorted(glob.glob(os.path.join(src, f"{cls}__*.json"))):
        j = json.load(open(p))
        if len(j["h2"]) < 1500: continue
        df = candles_frame(j["h2"]); df["t"] = pd.to_datetime(df["ts"] - 1, unit="ms"); df["day"] = df["t"].dt.floor("D")
        out[os.path.basename(p)[:-5].split("__")[1]] = df
    return out


def vb_day(g, prev_rng, tp=None, sl=None, k=0.5):
    """One UTC day of 2h bars. Returns the trade return (net of cost) or 0 if no entry."""
    o = g["o"].iloc[0]; up = o + k * prev_rng
    bars = g[["h", "l", "c"]].values
    for i, (h, l, c) in enumerate(bars):
        if h >= up:
            for h2, l2, c2 in bars[i + 1:]:
                if sl is not None and l2 <= up * (1 - sl): return -sl - COST          # stop first if both (conservative)
                if tp is not None and h2 >= up * (1 + tp): return tp - COST
            return bars[-1][2] / up - 1 - COST
    return 0.0


def vb_book(D, tp=None, sl=None):
    R = {}
    for name, df in D.items():
        days = list(df.groupby("day"))
        rs = {}
        for (d0, g0), (d1, g1) in zip(days[:-1], days[1:]):
            if len(g1) < 11 or len(g0) < 11: continue
            rs[d1] = vb_day(g1, g0["h"].max() - g0["l"].min(), tp, sl)
        R[name] = pd.Series(rs)
    return pd.DataFrame(R).mean(axis=1).dropna()


def lev_stats(r, L, per_year=365):
    x = (L * r).clip(lower=-1.0)
    eq = (1 + x).cumprod()
    wiped = bool((x <= -1).any() or (eq < 0.1).any())
    yrs = len(r) / per_year
    cagr = (eq.iloc[-1] ** (1 / yrs) - 1) * 100 if eq.iloc[-1] > 0 else -100.0
    daily_geo = ((eq.iloc[-1]) ** (1 / (len(r) * 365 / per_year)) - 1) * 100 if eq.iloc[-1] > 0 else -100.0
    return {"L": L, "avg_day_pct": round(float(x.mean() * 100 * per_year / 365), 3), "geo_day_pct": round(float(daily_geo), 3),
            "cagr_pct": round(float(cagr), 1), "max_dd_pct": round(float((1 - eq / eq.cummax()).max() * 100), 1),
            "worst_day_pct": round(float(x.min() * 100), 1), "days_ge_1pct": round(float((x >= 0.01).mean() * 100), 1), "wiped": wiped}


def main():
    src, out = sys.argv[1:3]
    S = load(src, "stock")
    res = {"leverage": {}, "targets": {}}
    base = vb_book(S)
    pv = json.load(open(os.path.join(out, "portfolio_v3.json")))
    eqs = {k: pd.Series({pd.Timestamp(d): v for d, v in pts}) for k, pts in pv["equity"].items()}
    series = {"주식 무기한선물 변동성 돌파 (10bps)": (base, 365)}
    v31 = eqs["균형형 v3.1 (현재 시스템)"]; r31 = v31.pct_change().dropna()
    series["코인 v3.1 균형형"] = (r31, len(r31) / ((v31.index[-1] - v31.index[0]).days / 365))
    for name, (r, py) in series.items():
        mu = r.mean() * py / 365
        res["leverage"][name] = {"needed_L_for_1pct_avg": round(0.01 / mu, 1) if mu > 0 else None,
                                 "kelly_L": round(float(r.mean() / r.var()), 1),
                                 "rows": [lev_stats(r, L, py) for L in (1, 2, 3, 5, 10, 20, 30, 50)]}
        print("==", name, "needed L for 1%/day avg:", res["leverage"][name]["needed_L_for_1pct_avg"], "kelly L:", res["leverage"][name]["kelly_L"])
        for x in res["leverage"][name]["rows"]:
            print("  ", x)
    for tp in (None, 0.01, 0.02):
        for sl in (None, 0.01, 0.02):
            b = vb_book(S, tp, sl)
            eq = (1 + b).cumprod(); yrs = len(b) / 365
            key = f"tp={tp} sl={sl}"
            res["targets"][key] = {"tp": tp, "sl": sl, "cagr_pct": round(float((eq.iloc[-1] ** (1 / yrs) - 1) * 100), 1),
                                   "sharpe": round(float(b.mean() / b.std() * np.sqrt(365)), 2), "max_dd_pct": round(float((1 - eq / eq.cummax()).max() * 100), 1),
                                   "avg_day_pct": round(float(b.mean() * 100), 3)}
            print(key, res["targets"][key])
    json.dump(res, open(os.path.join(out, "daily_target.json"), "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
