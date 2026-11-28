"""Execution. Paper broker by default; live requires two explicit switches."""
from __future__ import annotations

import os
from dataclasses import dataclass

from .config import COSTS
from .risk import OrderIntent


@dataclass
class Fill:
    symbol: str
    side: str
    qty: float
    price: float
    fee: float
    ts_ms: int


class PaperBroker:
    """Fills at the touch plus modelled slippage. Optimistic by design is a
    known bias; nightly review compares it to measured live slippage."""

    def __init__(self, cash: float):
        self.cash = cash
        self.positions: dict[str, float] = {}

    def submit(self, o: OrderIntent, best_bid: float, best_ask: float, ts_ms: int,
               levels: tuple | None = None) -> Fill:
        """levels: the opposite side of the book [(px, size), ...]. When given, the
        order walks the visible book (VWAP) and only the visible size fills."""
        slip = COSTS.slippage_bps / 1e4
        qty = o.qty
        if levels:
            left, cost = o.qty, 0.0
            for lpx, lsz in levels:
                take = min(left, lsz)
                cost += take * lpx
                left -= take
                if left <= 1e-12:
                    break
            qty = o.qty - max(left, 0.0)
            if qty <= 0:
                raise ValueError("no visible liquidity")
            touch = cost / qty
        else:
            touch = best_ask if o.side == "buy" else best_bid
        px = touch * (1 + slip) if o.side == "buy" else touch * (1 - slip)
        fee = abs(qty * px) * COSTS.taker_fee_bps / 1e4
        signed = qty if o.side == "buy" else -qty
        self.positions[o.symbol] = self.positions.get(o.symbol, 0.0) + signed
        self.cash -= signed * px + fee
        return Fill(o.symbol, o.side, qty, px, fee, ts_ms)

    def equity(self, marks: dict[str, float]) -> float:
        return self.cash + sum(q * marks.get(s, 0.0) for s, q in self.positions.items())


def live_enabled() -> bool:
    """Live trading needs BOTH an env flag and an operator-signed approval file."""
    return (os.environ.get("JEV_LIVE") == "1"
            and os.path.exists(os.environ.get("JEV_LIVE_APPROVAL", "/nonexistent")))
