"""Cross-venue funding spread: short the perp on the venue that pays more funding,
long the same coin's perp on the other venue. Both legs are perps on the same
coin, so price moves cancel; income is the funding difference.

  python3 scripts/funding_spread.py var-big var-dydx-funding var-ml
  python3 scripts/funding_spread.py var-hl-funding-old var-dydx-funding-old var-ml --tag old

Rules (fixed before looking at results):
  - Every Monday 00:00 UTC per coin: m7 = trailing 7-day mean of (HL rate - dYdX rate),
    hourly rates. Enter if |m7| * 168 > 18 bps (half a round trip), direction
    s = sign(m7): s=+1 short HL / long dYdX, s=-1 the reverse. Exit when s*m7 <= 0.
  - Income each hour: s * (HL rate - dYdX rate) per unit notional.
  - Cost per leg per trade: HL 4.5 bps fee + 3 bps slippage; dYdX 5 bps fee + 10 bps
    slippage (thin books). A round trip (4 leg-trades) is ~45 bps.
  - Not modelled: the small price gap between venues at entry/exit (median ~5 bps,
    95% under ~15 bps for BTC/ETH in the last year) and margin top-ups when price runs.
  - Variants: all overlapping coins equal weight; and the top 5 by |m7| each Monday.
Capital: both legs need margin; at 5x on each venue that is ~0.4x notional.
"""
import argparse, glob, json, os
import numpy as np, pandas as pd

HL_LEG = float(os.environ.get("SPREAD_HL_LEG", 0.00075))   # taker 4.5 + 3 slippage; maker ~1.5 + 2
DY_LEG = float(os.environ.get("SPREAD_DY_LEG", 0.0015))    # taker 5 + 10 slippage; maker ~1 + 3
RT = 2 * (HL_LEG + DY_LEG)                 # in + out, both legs
HURDLE = RT / 2
HOUR, WEEK = 3_600_000, 7 * 86_400_000


def hourly(rows):
    s = pd.Series({int(r[0]) // HOUR * HOUR: float(r[1]) for r in rows})
    return s.groupby(level=0).mean().sort_index()


def load(hl_dir, dy_dir):
    pairs = {}
    for p in glob.glob(os.path.join(dy_dir, "*.json")):
        t = os.path.basename(p)[:-5]; coin = t.split("-")[0]
        hp = os.path.join(hl_dir, coin + ".json")
        if not os.path.exists(hp):
            continue
        only = os.environ.get("SPREAD_COINS")
        if only and coin not in only.split(","):
            continue
        h = hourly(json.load(open(hp))["funding"]); d = hourly(json.load(open(p)))
        idx = h.index.intersection(d.index)
        if len(idx) > 24 * 60:
            pairs[coin] = (h.loc[idx] - d.loc[idx])
    return pairs


def book(diffs, top=None):
    D = pd.DataFrame(diffs).sort_index()
    D = D.reindex(pd.RangeIndex(int(D.index.min()), int(D.index.max()) + HOUR, HOUR))
    live = D.notna(); D = D.fillna(0.0)
    M7 = D.rolling(168, min_periods=168).mean().where(live)
    ts = D.index.to_numpy(); monday = (ts // HOUR) % 168 == 96
    cols = list(D.columns); Dv = D.to_numpy(); Mv = M7.to_numpy()
    slots = top or len(cols)
    side = {}; pnl = np.zeros(len(D)); trades = 0
    for i in range(len(D)):
        for c, s in side.items():
            pnl[i] += s * Dv[i, cols.index(c)] / slots
        if monday[i]:
            m = pd.Series(Mv[i], index=cols).dropna()
            for c in list(side):                       # exits
                if c not in m or side[c] * m[c] <= 0 or (top and c not in m.abs().nlargest(2 * top).index):
                    pnl[i] -= RT / 2 / slots; del side[c]; trades += 1
            cand = m[(m.abs() * 168 > HURDLE)].abs().sort_values(ascending=False)
            for c in cand.index:
                if c in side:
                    continue
                if top and len(side) >= top:
                    break
                side[c] = 1 if m[c] > 0 else -1
                pnl[i] -= RT / 2 / slots; trades += 1
    b = pd.Series(pnl, index=ts)
    wk = b.groupby(b.index // WEEK).sum(); eq = (1 + b).cumprod(); half = b.index[len(b) // 2]
    return {"coins": len(cols), "slots": slots, "return_pct": round(b.sum() * 100, 2),
            "apr_pct": round(b.sum() / (len(b) / 8760) * 100, 2),
            "H1_pct": round(b[b.index < half].sum() * 100, 2), "H2_pct": round(b[b.index >= half].sum() * 100, 2),
            "worst_week_pct": round(wk.min() * 100, 3), "losing_weeks_pct": round((wk < 0).mean() * 100, 1),
            "max_drawdown_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 3), "trades": trades,
            "weekly": [[int(k * WEEK), round(v * 100, 4)] for k, v in wk.items()],
            "daily": [[int(k * 86_400_000), round(float(v), 7)] for k, v in b.groupby(b.index // 86_400_000).sum().items()]}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("hl"); ap.add_argument("dydx"); ap.add_argument("out")
    ap.add_argument("--tag", default="last")
    a = ap.parse_args()
    print(f"costs per leg-trade: HL {HL_LEG*1e4:.1f} bps, dYdX {DY_LEG*1e4:.1f} bps")
    diffs = load(a.hl, a.dydx)
    stats = {c: {"mean_diff_apr_pct": round(v.mean() * 8760 * 100, 2), "abs_mean_apr_pct": round(v.abs().mean() * 8760 * 100, 2)}
             for c, v in diffs.items()}
    print("coins:", len(diffs), {c: s["mean_diff_apr_pct"] for c, s in stats.items()})
    res = {"all": book(diffs), "top5": book(diffs, 5), "per_coin": stats}
    for k in ("all", "top5"):
        print(k, {x: y for x, y in res[k].items() if x not in ("weekly", "daily")})
    json.dump(res, open(os.path.join(a.out, f"funding_spread_{a.tag}.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
