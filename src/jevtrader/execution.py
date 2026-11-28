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

    def submit(self, o: OrderIntent, best_bid: float, best_ask: float, ts_ms: int) -> Fill:
        slip = COSTS.slippage_bps / 1e4
        px = best_ask * (1 + slip) if o.side == "buy" else best_bid * (1 - slip)
        fee = abs(o.qty * px) * COSTS.taker_fee_bps / 1e4
        signed = o.qty if o.side == "buy" else -o.qty
        self.positions[o.symbol] = self.positions.get(o.symbol, 0.0) + signed
        self.cash -= signed * px + fee
        return Fill(o.symbol, o.side, o.qty, px, fee, ts_ms)

    def equity(self, marks: dict[str, float]) -> float:
        return self.cash + sum(q * marks.get(s, 0.0) for s, q in self.positions.items())


def live_enabled() -> bool:
    """Live trading needs BOTH an env flag and an operator-signed approval file."""
    return (os.environ.get("JEV_LIVE") == "1"
            and os.path.exists(os.environ.get("JEV_LIVE_APPROVAL", "/nonexistent")))
