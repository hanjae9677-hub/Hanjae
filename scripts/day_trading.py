"""Day-trading strategies, per asset: which coin suits day trading, if any?

  python3 scripts/day_trading.py var-daily var-big var-ml

Every position opens and closes within the same UTC day. Rules fixed before looking:
  vb        volatility breakout (Larry Williams, k=0.5): buy when the day's high reaches
            open + 0.5 x (previous day's high - low); fill at that level; sell at the close.
  vb_ma5    same, only on days whose open is above the 5-day average close.
  vb_ls     long and short: short when the low reaches open - 0.5 x previous range. If both
            levels are hit the same day, the worse of the two outcomes is booked.
  im_12h    intraday momentum (2h bars, 1 year): sign of 00:00-12:00 UTC return decides a
            long or short from 12:00 to 24:00 UTC.
Costs: 15 bps per round trip (fees + slippage); 10 and 25 bps reported for vb.
Design window 2021-2023, test window 2024-2026 (daily strategies); halves for im_12h.
Asset selection is judged by the rank correlation between the two windows: if the coins
that were best in 2021-23 are not also better in 2024-26, picking "the best coin" from a
backtest is noise.
"""
import glob, json, os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from jevtrader.indicators import candles_frame  # noqa: E402

DESIGN, TEST = ("2021-01-01", "2024-01-01"), ("2024-01-01", "2027-01-01")


def load_daily(d):
    out = {}
    for p in glob.glob(os.path.join(d, "*.json")):
        j = json.load(open(p))
        if len(j["candles"]) < 300:
            continue
        df = pd.DataFrame(j["candles"])
        df.index = pd.to_datetime(df["t"].astype("int64"), unit="ms")
        df = df[["o", "h", "l", "c", "v"]].astype(float)
        out[j["coin"]] = df[df.index >= "2020-06-01"]
    return out


def vb_returns(df, k=0.5, cost=0.0015, ma=False, ls=False):
    rng = (df["h"] - df["l"]).shift(1)
    up = df["o"] + k * rng
    dn = df["o"] - k * rng
    long_hit = df["h"] >= up
    r_long = np.where(long_hit, df["c"] / up - 1 - cost, 0.0)
    if ma:
        ok = df["o"] > df["c"].rolling(5).mean().shift(1)
        r_long = np.where(ok, r_long, 0.0)
    if not ls:
        r = pd.Series(r_long, index=df.index)
    else:
        short_hit = df["l"] <= dn
        r_short = np.where(short_hit, 1 - df["c"] / dn - cost, 0.0)
        both = long_hit & short_hit
        r = pd.Series(np.where(both, np.minimum(r_long, r_short), r_long + r_short), index=df.index)
    return r[rng.notna()]


def stats(r):
    if len(r) < 60:
        return None
    traded = (r != 0)
    eq = (1 + r).cumprod()
    yrs = len(r) / 365
    return {"ret_pct": round((eq.iloc[-1] - 1) * 100, 1), "ann_pct": round((eq.iloc[-1] ** (1 / yrs) - 1) * 100, 1),
            "sharpe": round(r.mean() / r.std() * np.sqrt(365), 2) if r.std() > 0 else None,
            "max_dd_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 1),
            "trade_days_pct": round(traded.mean() * 100, 1),
            "win_pct": round((r[traded] > 0).mean() * 100, 1) if traded.any() else None,
            "avg_trade_bps": round(r[traded].mean() * 1e4, 1) if traded.any() else None}


def window(r, w):
    return r[(r.index >= w[0]) & (r.index < w[1])]


def per_asset(D, fn):
    rows = {}
    for c, df in D.items():
        r = fn(df)
        a, b = stats(window(r, DESIGN)), stats(window(r, TEST))
        bh_d = window(df["c"], DESIGN); bh_t = window(df["c"], TEST)
        rows[c] = {"design": a, "test": b,
                   "bh_test_pct": round((bh_t.iloc[-1] / bh_t.iloc[0] - 1) * 100, 1) if len(bh_t) > 60 else None}
    both = {c: v for c, v in rows.items() if v["design"] and v["test"]}
    if len(both) >= 8:
        x = pd.Series({c: v["design"]["sharpe"] or 0 for c, v in both.items()})
        y = pd.Series({c: v["test"]["sharpe"] or 0 for c, v in both.items()})
        rc = round(float(x.rank().corr(y.rank())), 3)
        top = list(x.sort_values(ascending=False).index[:5])
        top5_test = round(float(np.mean([both[c]["test"]["ann_pct"] for c in top])), 1)
        all_test = round(float(np.mean([v["test"]["ann_pct"] for v in both.values()])), 1)
    else:
        rc, top, top5_test, all_test = None, [], None, None
    # equal-weight book over all coins with data that day (test window)
    R = pd.DataFrame({c: fn(df) for c, df in D.items()})
    book = R.mean(axis=1, skipna=True)
    return {"assets": rows, "rank_corr_design_test": rc, "top5_by_design": top, "top5_test_ann_pct": top5_test,
            "all_coins_test_ann_pct": all_test, "book_design": stats(window(book, DESIGN)), "book_test": stats(window(book, TEST)),
            "n_both": len(both)}


def intraday_momentum(big_dir, cost=0.0015):
    rows = {}
    for p in glob.glob(os.path.join(big_dir, "*.json")):
        j = json.load(open(p))
        if len(j["candles"]) < 3000:
            continue
        df = candles_frame(j["candles"])
        df["t"] = pd.to_datetime(df["ts"] - 1, unit="ms")     # bar close time
        df["day"] = df["t"].dt.floor("D"); df["hr"] = df["t"].dt.hour + df["t"].dt.minute / 60
        g = df.groupby("day")
        first = g.apply(lambda x: x.loc[x["hr"] <= 12, "c"].iloc[-1] / x["o"].iloc[0] - 1 if (x["hr"] <= 12).any() else np.nan)
        mid = g.apply(lambda x: x.loc[x["hr"] <= 12, "c"].iloc[-1] if (x["hr"] <= 12).any() else np.nan)
        close = g["c"].last()
        r = np.sign(first) * (close / mid - 1) - cost
        r = r.dropna()
        h = r.index[len(r) // 2]
        rows[j["coin"]] = {"H1": stats(r[r.index < h]) if len(r[r.index < h]) >= 60 else None,
                           "H2": stats(r[r.index >= h]) if len(r[r.index >= h]) >= 60 else None, "series": r}
    both = {c: v for c, v in rows.items() if v["H1"] and v["H2"]}
    x = pd.Series({c: v["H1"]["sharpe"] or 0 for c, v in both.items()}); y = pd.Series({c: v["H2"]["sharpe"] or 0 for c, v in both.items()})
    book = pd.DataFrame({c: v["series"] for c, v in rows.items()}).mean(axis=1)
    h = book.index[len(book) // 2]
    return {"rank_corr_H1_H2": round(float(x.rank().corr(y.rank())), 3), "book_H1": stats(book[book.index < h]), "book_H2": stats(book[book.index >= h]),
            "top5_by_H1": list(x.sort_values(ascending=False).index[:5]),
            "top5_H2_ann_pct": round(float(np.mean([both[c]["H2"]["ann_pct"] for c in x.sort_values(ascending=False).index[:5]])), 1),
            "assets": {c: {"H1": v["H1"], "H2": v["H2"]} for c, v in rows.items()}}


def main():
    D = load_daily(sys.argv[1]); out = {}
    D = {c: d for c, d in D.items() if not c.startswith("xyz:")}
    strategies = {
        "vb (15bps)": lambda df: vb_returns(df),
        "vb (10bps)": lambda df: vb_returns(df, cost=0.0010),
        "vb (25bps)": lambda df: vb_returns(df, cost=0.0025),
        "vb_ma5": lambda df: vb_returns(df, ma=True),
        "vb_ls": lambda df: vb_returns(df, ls=True),
    }
    for name, fn in strategies.items():
        res = per_asset(D, fn); out[name] = res
        print(f"{name:12s} book design {res['book_design']} | test {res['book_test']}")
        print(f"{'':12s} rank corr design→test {res['rank_corr_design_test']} (n={res['n_both']}) · top5 by design {res['top5_by_design']} → test ann {res['top5_test_ann_pct']}% vs all coins {res['all_coins_test_ann_pct']}%", flush=True)
    im = intraday_momentum(sys.argv[2]); out["im_12h"] = im
    print(f"im_12h       book H1 {im['book_H1']} | H2 {im['book_H2']} · rank corr {im['rank_corr_H1_H2']} · top5 H1 {im['top5_by_H1']} → H2 ann {im['top5_H2_ann_pct']}%")
    json.dump(out, open(os.path.join(sys.argv[3], "day_trading.json"), "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
