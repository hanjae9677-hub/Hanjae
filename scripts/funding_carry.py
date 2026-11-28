"""Delta-neutral funding carry: long spot + short perp while longs pay shorts.

  python3 scripts/funding_carry.py var-big var-ml               # last year (HL)
  python3 scripts/funding_carry.py var-hl-funding-old var-ml --tag old   # prior year, unseen

Rules (fixed before looking at results):
  - Decide every Monday 00:00 UTC per market from the trailing 7-day mean hourly
    funding f7. Enter if f7 * 168 (a week of funding) > 16 bps (half the 32 bps
    round trip: 2 legs x (5 bps fee + 3 bps slippage), in and out). Exit when f7 <= 0.
  - While in, the short perp receives each hour's funding rate times notional
    (pays it when the rate is negative).
  - The spot leg is assumed to track the perp (no basis P&L). That is the main
    simplification: Hyperliquid has spot for only a few of these assets, so in
    practice the hedge sits on another venue, with transfer and venue risk.
  - Concentrated variant (chosen after seeing the equal-weight result, so judged on
    the unseen year only): each Monday hold the 10 markets with the highest f7 that
    clear the hurdle; keep a holding while it ranks in the top 20 with f7 > 0.
  - Stock/commodity perps (xyz:*) are reported separately: their "spot" hedge would
    be the real share or future, outside crypto.
Return is per unit of perp notional; capital needed is ~1.2x notional (spot plus
perp margin at 5x), so return on capital is about 1/1.2 of the figures.
"""
import argparse, glob, json, os
import numpy as np, pandas as pd

LEG_COST = float(os.environ.get("CARRY_LEG_COST", 0.0008))   # avg per leg per trade (default 5 fee + 3 slippage)
ENTRY_HURDLE = 2 * LEG_COST  # weekly funding must beat half the round trip
HOUR, WEEK = 3_600_000, 7 * 86_400_000


def run_coin(funding):
    f = pd.DataFrame(funding, columns=["ts", "rate"]).sort_values("ts")
    f["ts"] = (f["ts"] // HOUR) * HOUR
    f = f.groupby("ts")["rate"].mean()
    if len(f) < 24 * 30:
        return None
    idx = pd.RangeIndex(int(f.index.min()), int(f.index.max()) + HOUR, HOUR)
    r = f.reindex(idx).fillna(0.0)
    ts = r.index.to_numpy(); rate = r.to_numpy()
    f7 = pd.Series(rate).rolling(168, min_periods=168).mean().to_numpy()
    monday = ((ts // HOUR) % 168 == ((4 * 24) % 168))   # 1970-01-01 was a Thursday: +4 days = Monday 00:00
    held, pnl, trades, hours_in = False, np.zeros(len(r)), 0, 0
    for i in range(len(r)):
        if held:
            pnl[i] += rate[i]; hours_in += 1
        if monday[i] and not np.isnan(f7[i]):
            if not held and f7[i] * 168 > ENTRY_HURDLE:
                held = True; pnl[i] -= 2 * LEG_COST; trades += 1
            elif held and f7[i] <= 0:
                held = False; pnl[i] -= 2 * LEG_COST
    days = len(r) / 24
    return {"days": round(days), "net_return": float(pnl.sum()), "gross_funding": float(pnl.sum() + trades * 4 * LEG_COST),
            "trades": trades, "time_in_pct": round(hours_in / len(r) * 100, 1),
            "apr_when_in": float(pnl.sum() / (hours_in / 8760)) if hours_in else 0.0,
            "mean_rate_apr": float(rate.mean() * 8760), "series": pd.Series(pnl, index=ts)}


def run_topn(fund_by_coin, n=10, keep=20):
    """Concentrated book: each Monday hold the n markets with the highest trailing
    7-day funding (that clear the entry hurdle); keep a holding while it stays in
    the top `keep` with f7 > 0 (less churn). Capital in n equal slots."""
    rates = {}
    for c, fu in fund_by_coin.items():
        f = pd.DataFrame(fu, columns=["ts", "rate"]); f["ts"] = (f["ts"] // HOUR) * HOUR
        rates[c] = f.groupby("ts")["rate"].mean()
    R = pd.DataFrame(rates).sort_index()
    R = R.reindex(pd.RangeIndex(int(R.index.min()), int(R.index.max()) + HOUR, HOUR))
    live = R.notna()
    R = R.fillna(0.0)
    F7 = R.rolling(168, min_periods=168).mean().where(live)
    ts = R.index.to_numpy()
    monday = ((ts // HOUR) % 168 == 96)
    held, pnl, swaps = set(), np.zeros(len(R)), 0
    cols = list(R.columns); Rv = R.to_numpy(); F7v = F7.to_numpy()
    for i in range(len(R)):
        if held:
            pnl[i] += sum(Rv[i, cols.index(c)] for c in held) / n
        if monday[i]:
            f7 = pd.Series(F7v[i], index=cols).dropna()
            if f7.empty:
                continue
            rank = f7.rank(ascending=False)
            stay = {c for c in held if c in rank and rank[c] <= keep and f7[c] > 0}
            cand = [c for c in f7.sort_values(ascending=False).index if f7[c] * 168 > ENTRY_HURDLE and c not in stay]
            new = set(cand[: max(0, n - len(stay))])
            out_ = held - stay
            pnl[i] -= (len(out_) + len(new)) * 2 * LEG_COST / n
            swaps += len(out_) + len(new)
            held = stay | new
    book = pd.Series(pnl, index=ts)
    weekly = book.groupby(book.index // WEEK).sum()
    eq = (1 + book).cumprod(); half = book.index[len(book) // 2]
    return {"n": n, "keep": keep, "return_pct": round(book.sum() * 100, 2),
            "apr_pct": round(book.sum() / (len(book) / 8760) * 100, 2),
            "H1_pct": round(book[book.index < half].sum() * 100, 2), "H2_pct": round(book[book.index >= half].sum() * 100, 2),
            "worst_week_pct": round(weekly.min() * 100, 3), "losing_weeks_pct": round((weekly < 0).mean() * 100, 1),
            "max_drawdown_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 3), "swaps": swaps,
            "weekly": [[int(k * WEEK), round(v * 100, 4)] for k, v in weekly.items()],
            "daily": [[int(k * 86_400_000), round(float(v), 7)] for k, v in book.groupby(book.index // 86_400_000).sum().items()]}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("data"); ap.add_argument("out"); ap.add_argument("--tag", default="last")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    res, series = {}, {}
    for p in sorted(glob.glob(os.path.join(a.data, "*.json"))):
        d = json.load(open(p))
        r = run_coin(d["funding"])
        if r:
            series[d["coin"]] = r.pop("series")
            res[d["coin"]] = {k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()}
    crypto = [c for c in res if not c.startswith("xyz:")]
    # equal-weight book: one slot of notional per crypto market, whole period
    S = pd.DataFrame({c: series[c] for c in crypto}).fillna(0.0)
    book = S.mean(axis=1)
    weekly = book.groupby(book.index // WEEK).sum()
    eq = (1 + book).cumprod(); dd = float((1 - eq / eq.cummax()).max())
    half = book.index[len(book) // 2]
    summary = {
        "markets": len(crypto), "days": round(len(book) / 24),
        "book_return_on_notional_pct": round(book.sum() * 100, 2),
        "book_apr_on_notional_pct": round(book.sum() / (len(book) / 8760) * 100, 2),
        "H1_pct": round(book[book.index < half].sum() * 100, 2), "H2_pct": round(book[book.index >= half].sum() * 100, 2),
        "worst_week_pct": round(weekly.min() * 100, 3), "losing_weeks_pct": round((weekly < 0).mean() * 100, 1),
        "max_drawdown_pct": round(dd * 100, 3),
        "markets_positive": sum(1 for c in crypto if res[c]["net_return"] > 0),
        "avg_time_in_pct": round(np.mean([res[c]["time_in_pct"] for c in crypto]), 1),
    }
    top = sorted(crypto, key=lambda c: -res[c]["net_return"])
    print(json.dumps(summary, indent=1))
    print("best:", [(c, round(res[c]["net_return"] * 100, 2), res[c]["time_in_pct"]) for c in top[:8]])
    print("worst:", [(c, round(res[c]["net_return"] * 100, 2), res[c]["time_in_pct"]) for c in top[-5:]])
    xyz = {c: round(v["net_return"] * 100, 2) for c, v in res.items() if c.startswith("xyz:")}
    if xyz:
        print("xyz (hedge outside crypto):", xyz)
    fb = {}
    for p in sorted(glob.glob(os.path.join(a.data, "*.json"))):
        d = json.load(open(p))
        if not d["coin"].startswith("xyz:") and len(d["funding"]) >= 24 * 30:
            fb[d["coin"]] = d["funding"]
    top10 = run_topn(fb, 10, 20)
    print("top10:", {k: v for k, v in top10.items() if k not in ("weekly", "daily")})
    json.dump({"summary": summary, "top10": top10, "markets": res, "xyz": xyz,
               "weekly_book_pct": [[int(k * WEEK), round(v * 100, 4)] for k, v in weekly.items()]},
              open(os.path.join(a.out, f"funding_carry_{a.tag}.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
