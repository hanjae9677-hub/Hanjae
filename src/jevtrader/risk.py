"""Hard risk layer. Deterministic, checked before every order, model-proof.

The model's output never reaches this module except as a proposed order.
Nothing here reads a Decision. If any check fails the order is rejected.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from .config import RISK, RiskLimits

KILL_FILE = os.environ.get("JEV_KILL_FILE", "/tmp/jevtrader.KILL")


@dataclass(frozen=True)
class OrderIntent:
    symbol: str
    side: str            # "buy" | "sell"
    qty: float           # > 0
    price: float         # reference price for notional
    reduce_only: bool = False


@dataclass
class RiskVerdict:
    ok: bool
    reasons: list[str] = field(default_factory=list)


class KillSwitch:
    """Armed by default. Trips on breach, manual file, or explicit call.
    Once tripped it stays tripped until an operator resets it in code/CLI."""

    def __init__(self, kill_file: str = KILL_FILE):
        self.kill_file = kill_file
        self._tripped_reason: str | None = None

    def trip(self, reason: str) -> None:
        if self._tripped_reason is None:
            self._tripped_reason = reason

    @property
    def tripped(self) -> bool:
        if os.path.exists(self.kill_file):
            self.trip("manual kill file present")
        return self._tripped_reason is not None

    @property
    def reason(self) -> str | None:
        return self._tripped_reason

    def operator_reset(self, confirm: str) -> None:
        if confirm != "I have reviewed the breach":
            raise PermissionError("reset requires explicit operator confirmation")
        self._tripped_reason = None


class RiskManager:
    def __init__(self, limits: RiskLimits = RISK, kill: KillSwitch | None = None):
        self.limits = limits
        self.kill = kill or KillSwitch()
        self.orders_last_hour: list[int] = []

    def check_account(self, equity: float, peak_equity: float, day_start_equity: float) -> None:
        """Run every tick, even with no order pending, so breaches trip promptly."""
        L = self.limits
        dd = 1 - equity / peak_equity if peak_equity > 0 else 1.0
        if dd >= L.max_drawdown:
            self.kill.trip(f"max drawdown {dd:.2%} >= {L.max_drawdown:.0%}")
        day_loss = 1 - equity / day_start_equity if day_start_equity > 0 else 1.0
        if day_loss >= L.max_daily_loss:
            self.kill.trip(f"daily loss {day_loss:.2%} >= {L.max_daily_loss:.0%}")

    def check(self, o: OrderIntent, *, equity: float, peak_equity: float,
              day_start_equity: float, positions: dict[str, float],
              marks: dict[str, float], spread_bps: float, snapshot_age_ms: int,
              now_ms: int) -> RiskVerdict:
        L, r = self.limits, []

        # Account-level breaches trip the kill switch (the loop then flattens).
        self.check_account(equity, peak_equity, day_start_equity)

        cur = positions.get(o.symbol, 0.0)
        signed = o.qty if o.side == "buy" else -o.qty
        new = cur + signed
        reduces = abs(new) < abs(cur) and (cur == 0 or new * cur >= 0)

        if self.kill.tripped and not (o.reduce_only and reduces):
            r.append(f"kill switch: {self.kill.reason}")
        if o.qty <= 0 or o.price <= 0 or equity <= 0:
            r.append("invalid qty/price/equity")
        if o.reduce_only and not reduces:
            r.append("reduce_only order would not reduce")

        if not reduces:
            if o.qty * o.price > L.max_order_frac * equity:
                r.append("order notional above max_order_frac")
            if abs(new) * o.price > L.max_position_frac * equity:
                r.append("position would exceed max_position_frac")
            gross = sum(abs(q) * marks.get(s, 0.0) for s, q in positions.items() if s != o.symbol)
            if gross + abs(new) * o.price > L.max_gross_frac * equity:
                r.append("gross exposure would exceed max_gross_frac")
            if spread_bps > L.max_spread_bps:
                r.append(f"spread {spread_bps:.1f}bps > {L.max_spread_bps}")
            if snapshot_age_ms > L.max_snapshot_age_ms:
                r.append("stale market data")
            recent = [t for t in self.orders_last_hour if now_ms - t < 3_600_000]
            if len(recent) >= L.max_orders_per_hour:
                r.append("order rate limit")

        if not r:
            self.orders_last_hour = [t for t in self.orders_last_hour if now_ms - t < 3_600_000]
            self.orders_last_hour.append(now_ms)
        return RiskVerdict(ok=not r, reasons=r)
