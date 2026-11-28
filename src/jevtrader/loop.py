"""Live loop: snapshot -> Jev -> policy -> risk -> execute -> log.

Order of authority on every tick:
  1. kill switch / hard limits (risk.py)   - cannot be overridden
  2. policy gates and sizing (policy.py)   - code
  3. Jev decision                          - judgment input only
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import asdict

from .calibration import BinnedCalibrator
from .escalation import Escalation, EscalationQueue
from .execution import PaperBroker
from .jev_client import DEFAULT_SCHEMA, DecisionModel
from .policy import decide
from .risk import OrderIntent, RiskManager
from .state_engine import AccountState, StateEngine, approx_tokens, snapshot_to_text

MAX_STATE_TOKENS = 400


class Agent:
    def __init__(self, model: DecisionModel, broker: PaperBroker, risk: RiskManager,
                 calib: BinnedCalibrator, theses: dict[str, str],
                 schema: dict = DEFAULT_SCHEMA, log_path: str = "var/decisions.jsonl"):
        self.model, self.broker, self.risk, self.calib = model, broker, risk, calib
        self.theses, self.schema = theses, schema
        self.engine = StateEngine()
        self.escalations = EscalationQueue(os.path.join(os.path.dirname(log_path), "escalations.jsonl"))
        self.log_path = log_path
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        self.peak = broker.cash
        self.day_start = broker.cash

    def _marks(self) -> dict[str, float]:
        return {s: (st.book.bids[0][0] + st.book.asks[0][0]) / 2
                for s, st in self.engine.symbols.items() if st.book}

    def tick(self, symbol: str, now_ms: int) -> dict:
        marks = self._marks()
        equity = self.broker.equity(marks)
        self.peak = max(self.peak, equity)
        acct = AccountState(equity, self.peak, self.day_start, dict(self.broker.positions))
        snap = self.engine.snapshot(symbol, now_ms, acct)
        text = snapshot_to_text(snap)
        assert approx_tokens(text) < MAX_STATE_TOKENS, "snapshot too large"

        rec: dict = {"ts": now_ms, "sym": symbol, "snap": snap, "schema": self.schema["version"]}
        try:
            d = self.model.decide(f"STATE:{text}", self.theses[symbol], self.schema)
        except Exception as ex:                      # timeout, bad payload, etc.
            rec.update(action="HOLD", reason=f"model error: {type(ex).__name__}")
            return self._log(rec)
        rec["decision"] = asdict(d)

        act = decide(d, self.calib)
        rec.update(action=act.kind, reason=act.reason)
        book = self.engine.symbols[symbol].book
        pos = self.broker.positions.get(symbol, 0.0)

        if act.kind == "ESCALATE":
            self.escalations.push(Escalation(now_ms, symbol, act.reason, snap, asdict(d)))
            return self._log(rec)
        if act.kind == "FLATTEN" and pos != 0:
            o = OrderIntent(symbol, "sell" if pos > 0 else "buy", abs(pos), snap["mid"], reduce_only=True)
        elif act.kind == "TRADE":
            target_qty = act.size_frac * equity / snap["mid"]
            o = OrderIntent(symbol, act.side, target_qty, snap["mid"])
        else:
            return self._log(rec)

        v = self.risk.check(o, equity=equity, peak_equity=self.peak, day_start_equity=self.day_start,
                            positions=self.broker.positions, marks=marks,
                            spread_bps=snap["spread_bps"], snapshot_age_ms=snap["age_ms"], now_ms=now_ms)
        if not v.ok and act.kind == "TRADE":
            # Shrink to the largest size the hard limits allow, then re-check once.
            L = self.risk.limits
            cap_qty = min(L.max_order_frac, L.max_position_frac) * equity / snap["mid"] - (
                abs(pos) if (pos > 0) == (o.side == "buy") else 0)
            if cap_qty > 0 and cap_qty < o.qty:
                o = OrderIntent(symbol, o.side, cap_qty * 0.999, o.price)
                v = self.risk.check(o, equity=equity, peak_equity=self.peak,
                                    day_start_equity=self.day_start, positions=self.broker.positions,
                                    marks=marks, spread_bps=snap["spread_bps"],
                                    snapshot_age_ms=snap["age_ms"], now_ms=now_ms)
        rec["risk"] = {"ok": v.ok, "reasons": v.reasons}
        if v.ok:
            f = self.broker.submit(o, book.bids[0][0], book.asks[0][0], now_ms)
            rec["fill"] = asdict(f)
        return self._log(rec)

    def _log(self, rec: dict) -> dict:
        with open(self.log_path, "a") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")
        return rec
