"""Cross-sectional test of the one consistent pattern from indicator_ic.py:
assets that rose most over 24h tend to do worse over the next 24h.

At each 2h bar, rank liquid assets by a signal (24h return, RSI, MA distance),
then measure the next-24h return spread between the bottom and top fifth.
Market-wide moves cancel out. Rebalanced every 24h (non-overlapping), net of
costs (a full turnover of both legs costs ~2 x 18 bps per rebalance).
The sign is fixed from the first half and only the second half is "traded".
  python3 scripts/xs_reversal.py var-big var-ml
"""
import glob, json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts")); sys.path.insert(0, os.path.join(ROOT, "src"))
from ml_walkforward import build, COST  # noqa: E402


def run(data, sig, step=12):
    d = data[["ts", "coin", sig, "fwd24"]].dropna()
    ts = sorted(d["ts"].unique())[::step]                # non-overlapping 24h rebalances
    rows = []
    for t in ts:
        x = d[d["ts"] == t]
        if len(x) < 15:
            continue
        q = x[sig].rank(pct=True)
        lo, hi = x[q <= 0.2], x[q > 0.8]
        rows.append({"ts": t, "spread": lo["fwd24"].mean() - hi["fwd24"].mean(),
                     "ic": x[sig].rank().corr(x["fwd24"].rank()), "n": len(x)})
    return pd.DataFrame(rows)


def summ(r, cost):
    m, s = r["spread"].mean(), r["spread"].std()
    net = r["spread"] - cost
    return {"rebalances": len(r), "ic_mean": round(r["ic"].mean(), 4),
            "ic_t": round(r["ic"].mean() / (r["ic"].std() / np.sqrt(len(r))), 2),
            "gross_bps_per_day": round(m * 1e4, 1), "gross_t": round(m / (s / np.sqrt(len(r))), 2),
            "net_bps_per_day": round(net.mean() * 1e4, 1),
            "net_total_pct": round(net.sum() * 100, 1), "hit_net": round((net > 0).mean() * 100, 1)}


if __name__ == "__main__":
    data = build(sorted(glob.glob(os.path.join(sys.argv[1], "*.json")))).sort_values(["coin", "ts"])
    data["fwd24"] = data.groupby("coin")["r12"].shift(-12)
    mid = data["ts"].median()
    # full turnover of a long and a short book each day; real turnover is lower
    cost = 2 * COST
    out = {}
    for sig in ("r24", "rsi14", "ema20_dist", "bb_pctb", "rel_r24"):
        r = run(data, sig)
        h1, h2 = r[r["ts"] < mid], r[r["ts"] >= mid]
        out[sig] = {"H1": summ(h1, cost), "H2": summ(h2, cost)}
        print(sig, json.dumps(out[sig]))
    json.dump(out, open(os.path.join(sys.argv[2], "xs_reversal.json"), "w"), indent=1)
