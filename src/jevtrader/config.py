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
    # stop at -stop_frac, target at +reward_to_risk*stop_frac, time exit after max_hold_ms.
    max_hold_ms: int = 4 * 3600 * 1000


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
