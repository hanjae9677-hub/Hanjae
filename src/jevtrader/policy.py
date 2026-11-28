"""Policy: turn a validated Decision into an action. Gates and size live here.

Jev judges; this code decides. Three outcomes: TRADE, HOLD, ESCALATE.
"""
from __future__ import annotations

from dataclasses import dataclass

from .calibration import BinnedCalibrator
from .config import COSTS, GATES, CostModel, GateConfig
from .jev_client import Decision


@dataclass(frozen=True)
class Action:
    kind: str                 # "TRADE" | "HOLD" | "ESCALATE" | "FLATTEN"
    side: str | None = None   # "buy" | "sell"
    size_frac: float = 0.0    # fraction of equity to allocate (pre-risk-layer)
    reason: str = ""


def kelly_fraction(p_win: float, reward_to_risk: float) -> float:
    """Full Kelly for a binary bet paying b:1. Negative -> no bet."""
    b = reward_to_risk
    return max(0.0, p_win - (1 - p_win) / b)


def decide(d: Decision, calib: BinnedCalibrator, *, g: GateConfig = GATES,
           costs: CostModel = COSTS) -> Action:
    d.validate()

    # Escalation comes first: low confidence or crisis go to the deep reviewer.
    if d.regime == "crisis":
        return Action("FLATTEN" if d.risk_state == "reduce" else "ESCALATE",
                      reason="regime=crisis")
    if d.direction_confidence < g.escalate_below_conf:
        return Action("ESCALATE",
                      reason=f"jev confidence {d.direction_confidence:.2f} < {g.escalate_below_conf}")
    if d.risk_state == "reduce":
        return Action("FLATTEN", reason="risk_state=reduce")

    # Entry gates. All must pass.
    if d.direction == "neutral":
        return Action("HOLD", reason="neutral")
    if d.setup_quality < g.min_setup_quality:
        return Action("HOLD", reason=f"setup_quality {d.setup_quality} < {g.min_setup_quality}")
    if not d.direction_conf > g.min_direction_conf:
        return Action("HOLD", reason=f"conf {d.direction_conf:.2f} <= {g.min_direction_conf}")
    if d.risk_state != "safe":
        return Action("HOLD", reason=f"risk_state={d.risk_state}")
    if d.toxic_flow:
        return Action("HOLD", reason="toxic_flow")

    # Size: calibrated win prob, cost-adjusted payoff, quarter-Kelly cap.
    p = calib.win_prob(d.direction_conf)
    cost_in_r = (costs.round_trip_bps / 1e4) / g.stop_frac     # costs in units of risk
    b_net = g.reward_to_risk - cost_in_r
    loss_net = 1 + cost_in_r
    if b_net <= 0:
        return Action("HOLD", reason="costs exceed reward")
    # Growth-optimal risk fraction when a loss costs loss_net R and a win pays b_net R.
    f_full = max(0.0, p / loss_net - (1 - p) / b_net)
    f = g.kelly_cap * f_full
    if f <= 0:
        return Action("HOLD", reason=f"no calibrated edge (p_win={p:.3f})")
    # Kelly f is fraction of equity *at risk*; notional = risk / stop distance.
    size_frac = f / g.stop_frac
    side = "buy" if d.direction == "long" else "sell"
    return Action("TRADE", side=side, size_frac=size_frac,
                  reason=f"p_win={p:.3f} kelly={f_full:.3f} used={f:.3f}")
