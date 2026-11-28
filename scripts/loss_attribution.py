"""Why does the backtest lose? Decompose P&L for each class of a suite run.
Usage: python3 scripts/loss_attribution.py var-6m [var-6m-b ...]
  - execution cost = fee + |fill - mid| * qty  (spread + modelled slippage)
  - gross P&L      = net P&L + execution cost  (what the signals made at mid)
  - signal edge    = forward mid return over the 4h hold in the signal's direction,
                     at every entry fill, vs the round-trip cost it has to beat
  - exits, long/short, payoff ratio, assumed vs realised win rate
"""
import bisect, json, os, sys
from collections import defaultdict

CLASSES = ["crypto", "gold_commodities", "korea", "us_equities", "dydx_crypto"]
H = 4 * 3600 * 1000


def analyse(d):
    recs = [json.loads(l) for l in open(f"{d}/decisions.jsonl")]
    res = json.load(open(f"{d}/result.json"))
    mids = defaultdict(list)
    for r in recs:
        mids[r["sym"]].append((r["ts"], r["snap"]["mid"]))
    fills = [r for r in recs if "fill" in r]
    fee = sum(r["fill"]["fee"] for r in fills)
    slip = sum(abs(r["fill"]["price"] - r["snap"]["mid"]) * r["fill"]["qty"] for r in fills)
    turnover = sum(r["fill"]["price"] * r["fill"]["qty"] for r in fills)
    net = res["equity"] - 10_000
    # signal edge at entries
    fwd, pw = [], []
    for r in fills:
        if r["action"] != "TRADE":
            continue
        ser = mids[r["sym"]]; ts = [t for t, _ in ser]
        j = bisect.bisect_left(ts, r["ts"] + H)
        if j >= len(ser):
            continue
        sgn = 1 if r["fill"]["side"] == "buy" else -1
        fwd.append(sgn * (ser[j][1] / r["snap"]["mid"] - 1) * 1e4)
        if r["reason"].startswith("p_win="):
            pw.append(float(r["reason"].split()[0].split("=")[1]))
    # P&L by exit reason and side, from cash flows per round trip
    pos, avg, side0, trip_pnl = defaultdict(float), defaultdict(float), {}, defaultdict(float)
    by_exit, by_side, wins, losses = defaultdict(float), defaultdict(float), [], []
    stop_r = []
    for r in fills:
        f, c = r["fill"], r["sym"]
        q = f["qty"] if f["side"] == "buy" else -f["qty"]
        trip_pnl[c] -= f["fee"]
        if pos[c] == 0 or (pos[c] > 0) == (q > 0):
            if pos[c] == 0:
                side0[c] = "long" if q > 0 else "short"
            avg[c] = (avg[c] * abs(pos[c]) + f["price"] * abs(q)) / (abs(pos[c]) + abs(q))
            pos[c] += q
            continue
        closed = min(abs(q), abs(pos[c]))
        trip_pnl[c] += closed * (f["price"] - avg[c]) * (1 if pos[c] > 0 else -1)
        pos[c] += q if abs(q) <= abs(pos[c]) else -pos[c]
        if abs(pos[c]) < 1e-12:
            why = r["reason"].split(":")[0] if r["action"] != "TRADE" else "flip"
            if why == "exit stop":
                stop_r.append((f["price"] / avg[c] - 1) * (1 if side0[c] == "long" else -1))
            by_exit[why] += trip_pnl[c]; by_side[side0[c]] += trip_pnl[c]
            (wins if trip_pnl[c] > 0 else losses).append(trip_pnl[c])
            trip_pnl[c] = 0.0
            rest = abs(q) - closed
            if rest > 1e-12:
                pos[c] = rest * (1 if q > 0 else -1); avg[c] = f["price"]
                side0[c] = "long" if q > 0 else "short"
    n = len(wins) + len(losses)
    rt_cost_bps = 2 * (fee + slip) / turnover * 1e4 if turnover else 0
    return {
        "net": round(net, 0), "exec_cost": round(fee + slip, 0), "fees": round(fee, 0),
        "spread_slip": round(slip, 0), "gross": round(net + fee + slip, 0),
        "turnover_x": round(turnover / 10_000, 1), "round_trips": n,
        "edge_bps": round(sum(fwd) / len(fwd), 1) if fwd else None, "n_entries": len(fwd),
        "edge_hit": round(sum(1 for x in fwd if x > 0) / len(fwd) * 100, 1) if fwd else None,
        "rt_cost_bps": round(rt_cost_bps, 1),
        "assumed_p_win": round(sum(pw) / len(pw), 3) if pw else None,
        "realised_win_pct": round(len(wins) / n * 100, 1) if n else None,
        "avg_win": round(sum(wins) / len(wins), 2) if wins else None,
        "avg_loss": round(sum(losses) / len(losses), 2) if losses else None,
        "by_exit": {k: round(v, 0) for k, v in sorted(by_exit.items())},
        "by_side": {k: round(v, 0) for k, v in by_side.items()},
        "worst_stop_pct": round(min(stop_r) * 100, 2) if stop_r else None,
        "avg_stop_pct": round(sum(stop_r) / len(stop_r) * 100, 2) if stop_r else None,
    }


if __name__ == "__main__":
    out = {}
    for src in sys.argv[1:]:
        for c in CLASSES:
            d = os.path.join(src, c)
            if os.path.exists(f"{d}/result.json"):
                out[f"{src}/{c}"] = a = analyse(d)
                print(f"{src}/{c}", json.dumps(a, ensure_ascii=False))
    json.dump(out, open(os.path.join(sys.argv[1], "loss_attribution.json"), "w"), indent=1)
