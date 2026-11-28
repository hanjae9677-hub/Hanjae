"""Hard limits and gate thresholds.

Everything in this file is owned by code and the operator. The model never
reads or writes these values. Changing them requires a code change that goes
through review (see docs/BUILD_PLAN.md, phase 5).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RiskLimits:
    max_drawdown: float = 0.15          # fraction of peak equity; breach -> kill switch
    max_daily_loss: float = 0.03        # fraction of start-of-day equity
    max_position_frac: float = 0.10     # |notional| / equity, per symbol
    max_gross_frac: float = 0.30        # sum |notional| / equity, all symbols
    max_order_frac: float = 0.05        # single order notional / equity
    max_spread_bps: float = 25.0        # refuse to trade wider books
    max_snapshot_age_ms: int = 2_000    # stale data -> no trade
    max_orders_per_hour: int = 30


@dataclass(frozen=True)
class GateConfig:
    min_setup_quality: int = 2          # 0..3
    min_direction_conf: float = 0.80    # strictly greater than
    escalate_below_conf: float = 0.60   # route to deep review below this
    kelly_cap: float = 0.25             # never more than quarter Kelly
    # Payoff assumptions used by Kelly. These come from the strategy's
    # stop/target in code, not from the model.
    reward_to_risk: float = 1.5
    stop_frac: float = 0.02             # stop distance as fraction of entry
    # Exits enforced by loop.py on every tick (same barriers the review labels with):
    # stop at -stop_frac, target at +reward_to_risk*stop_frac. max_hold_ms=None means
    # no time exit: a position closes only at its stop, its target, an opposite
    # signal or a risk rule. (A 4h time exit was removed 2026-11-28: most of those
    # exits closed near flat and only paid costs.)
    max_hold_ms: int | None = None
    # How long the review waits for a decision's stop/target before labeling it by
    # the return so far (also caps time-exit-free labels in backtests).
    label_horizon_ms: int = 7 * 24 * 3600 * 1000
    # Anti-churn: an opposite signal only flattens (no one-order flip), and no new
    # entry on a symbol for reentry_cooldown_ms after any exit.
    reentry_cooldown_ms: int = 60 * 60 * 1000
    # False: while a position is open, an opposite signal is ignored and only the
    # stop/target (or risk rules) close it.
    exit_on_opposite: bool = True
    # Edge guard: if the last edge_guard_trips round trips on a symbol lost money in
    # total (net of fees), pause new entries there, then start a fresh window. Each
    # repeat doubles the pause (7, 14, 28, 56 days max); a profitable window resets
    # it. Can only make the agent more conservative.
    edge_guard_trips: int = 20
    edge_guard_pause_ms: int = 7 * 24 * 3600 * 1000
    edge_guard_max_doublings: int = 3


@dataclass(frozen=True)
class CostModel:
    taker_fee_bps: float = 5.0
    slippage_bps: float = 3.0           # replaced nightly by measured slippage

    @property
    def round_trip_bps(self) -> float:
        return 2 * (self.taker_fee_bps + self.slippage_bps)


RISK = RiskLimits()
GATES = GateConfig()
COSTS = CostModel()
