"""Overnight review.

Reads the day's decision log, labels each decision with what happened next,
measures calibration (Brier score, reliability by bin), measures realized
slippage, refits the calibrator, and writes a PROPOSAL for tomorrow's schema
and config. It never deploys anything: a proposal ships only after tests pass
and the operator approves it (docs/BUILD_PLAN.md, phase 6).

Usage:
  python -m jevtrader.review.nightly var/decisions.jsonl var/review/2026-11-28
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict

from ..calibration import BinnedCalibrator
from ..config import GATES

HORIZON_MS = GATES.max_hold_ms or GATES.label_horizon_ms


def load(path: str) -> list[dict]:
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def _barrier(path: list[float], entry: float, long: bool) -> bool | None:
    """Triple barrier: target = R*stop, stop = stop_frac, vertical = horizon end.
    Matches how a trade actually resolves, so it is what the calibrator learns."""
    up, dn = GATES.reward_to_risk * GATES.stop_frac, GATES.stop_frac
    for m in path:
        r = m / entry - 1 if long else entry / m - 1
        if r >= up:
            return True
        if r <= -dn:
            return False
    return None


def label_outcomes(recs: list[dict], horizon_ms: int = HORIZON_MS) -> list[dict]:
    """Label each directional decision two ways:
      dir_won  - did mid move the called way by the horizon (scores Jev's question)
      won      - did a stop/target trade win (trains the sizing calibrator)
    Decisions whose horizon has not elapsed are left unlabeled, never guessed."""
    by_sym: dict[str, list[tuple[int, float]]] = defaultdict(list)
    for r in recs:
        by_sym[r["sym"]].append((r["ts"], r["snap"]["mid"]))
    out = []
    for r in recs:
        d = r.get("decision")
        if not d or d["direction"] == "neutral":
            continue
        series = by_sym[r["sym"]]
        long = d["direction"] == "long"
        entry = r["snap"]["mid"]
        path = [m for ts, m in series if r["ts"] < ts <= r["ts"] + horizon_ms]
        hit = _barrier(path, entry, long)
        if hit is not None:                   # stop or target reached: label now
            won = hit
            ret = next(m for m in path if _barrier([m], entry, long) is not None) / entry - 1
        else:                                 # neither: wait for the horizon
            end = [m for ts, m in series if ts >= r["ts"] + horizon_ms]
            if not end:
                continue
            ret = end[0] / entry - 1
            won = ret > 0 if long else ret < 0
        dir_won = ret > 0 if long else ret < 0
        out.append({"p": d["direction_p"][d["direction"]], "won": won, "dir_won": dir_won, "ret": ret,
                    "traded": "fill" in r, "action": r["action"], "reason": r.get("reason", "")})
    return out


def brier(rows: list[dict], key: str = "dir_won") -> float | None:
    """Brier score of Jev's direction probability against the direction outcome.
    0 = perfect, 0.25 = always saying 0.5. Lower is better."""
    if not rows:
        return None
    return sum((r["p"] - (1.0 if r[key] else 0.0)) ** 2 for r in rows) / len(rows)


def reliability(rows: list[dict], edges=(0.5, 0.6, 0.7, 0.8, 0.9, 1.0001)) -> list[dict]:
    table = []
    for lo, hi in zip(edges, edges[1:]):
        b = [r for r in rows if lo <= r["p"] < hi]
        if b:
            table.append({"bin": f"{lo:.2f}-{min(hi,1):.2f}", "n": len(b),
                          "mean_p": round(sum(r["p"] for r in b) / len(b), 3),
                          "dir_hit_rate": round(sum(r["dir_won"] for r in b) / len(b), 3),
                          "trade_win_rate": round(sum(r["won"] for r in b) / len(b), 3)})
    return table


def missed_trades(rows: list[dict]) -> dict:
    """Gated-out decisions that would have won vs lost, grouped by gate reason."""
    agg: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in rows:
        if not r["traded"]:
            agg[r["reason"].split(" ")[0]][0 if r["won"] else 1] += 1
    return {k: {"would_win": v[0], "would_lose": v[1]} for k, v in agg.items()}


def slippage_bps(recs: list[dict]) -> float | None:
    s = []
    for r in recs:
        f = r.get("fill")
        if f:
            mid = r["snap"]["mid"]
            s.append(abs(f["price"] / mid - 1) * 1e4)
    return sum(s) / len(s) if s else None


def propose(rows: list[dict], b: float | None, slip: float | None) -> dict:
    p = {"changes": [], "requires_operator_approval": True}
    rel = reliability(rows)
    over = [x for x in rel if x["n"] >= 30 and x["mean_p"] - x["dir_hit_rate"] > 0.10]
    if over:
        p["changes"].append({"type": "note", "detail": f"overconfident bins: {over}; "
                             "rely on calibrator, consider rewording direction prompt"})
    if b is not None and b > 0.25:
        p["changes"].append({"type": "pause_recommendation",
                             "detail": f"Brier {b:.3f} worse than coin-flip (0.25)"})
    if slip is not None:
        p["changes"].append({"type": "config", "key": "CostModel.slippage_bps",
                             "value": round(max(slip, 1.0), 2),
                             "detail": "measured mean slippage replaces assumption"})
    return p


def run(log_path: str, out_dir: str, calib_path: str = "var/calibrator.json") -> dict:
    recs = load(log_path)
    rows = label_outcomes(recs)
    calib = BinnedCalibrator.load(open(calib_path).read()) if os.path.exists(calib_path) else BinnedCalibrator()
    for r in rows:
        if r["traded"]:
            calib.update(r["p"], r["won"])
    b, slip = brier(rows), slippage_bps(recs)
    report = {
        "n_decisions": len(recs), "n_labeled": len(rows),
        "n_traded": sum(r["traded"] for r in rows),
        "brier": b, "reliability": reliability(rows),
        "missed": missed_trades(rows), "slippage_bps": slip,
        "proposal": propose(rows, b, slip),
    }
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "report.json"), "w") as f:
        json.dump(report, f, indent=2)
    with open(os.path.join(out_dir, "calibrator.proposed.json"), "w") as f:
        f.write(calib.dump())
    return report


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], sys.argv[2]), indent=2))
