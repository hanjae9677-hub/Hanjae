"""Live loop: snapshot -> Jev -> policy -> risk -> execute -> log.

Order of authority on every tick:
  1. kill switch / hard limits (risk.py)   - cannot be overridden
  2. bracket exits: stop / target (+ optional time) - code, before any model call
  3. policy gates and sizing (policy.py)   - code
  4. Jev decision                          - judgment input only
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import asdict

from .calendar_gate import CalendarGate
from .calibration import BinnedCalibrator
from .config import GATES, GateConfig
from .escalation import Escalation, EscalationQueue
from .execution import PaperBroker
from .jev_client import DEFAULT_SCHEMA, DecisionModel, build_state
from .policy import Action, decide
from .risk import OrderIntent, RiskManager
from .state_engine import AccountState, StateEngine, approx_tokens, snapshot_to_text

MAX_STATE_TOKENS = 400
MIN_ORDER_FRAC = 0.005          # skip orders below 0.5% of equity (dust)


class Agent:
    def __init__(self, model: DecisionModel, broker: PaperBroker, risk: RiskManager,
                 calib: BinnedCalibrator, theses: dict[str, str],
                 schema: dict = DEFAULT_SCHEMA, log_path: str = "var/decisions.jsonl",
                 calendar: CalendarGate | None = None, overrides_path: str | None = None,
                 gates: GateConfig = GATES, walk_book: bool = False):
        self.gates = gates
        self.walk_book = walk_book
        self.entries: dict[str, dict] = {}      # symbol -> {"px": avg entry, "ts": open time}
        self.trip_cash: dict[str, float] = {}   # running cash flow of the open round trip
        self.trips: dict[str, list] = {}        # symbol -> recent round-trip net P&L
        self.last_exit: dict[str, int] = {}     # symbol -> ts of last return to flat
        self.paused_until: dict[str, int] = {}  # edge guard
        self.guard_hits: dict[str, int] = {}    # consecutive losing windows per symbol
        self.model, self.broker, self.risk, self.calib = model, broker, risk, calib
        self.calendar = calendar or CalendarGate([])
        self.overrides_path = overrides_path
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

    def _override(self, symbol: str, now_ms: int) -> dict | None:
        """Deep-review verdicts (pause_symbol / reduce). Unreadable file -> ignore."""
        if not self.overrides_path or not os.path.exists(self.overrides_path):
            return None
        try:
            o = json.load(open(self.overrides_path)).get(symbol)
        except (OSError, ValueError):
            return None
        return o if o and o.get("until_ms", 0) > now_ms else None

    def new_day(self) -> None:
        """Call at the UTC day boundary: resets the daily-loss reference."""
        self.day_start = self.broker.equity(self._marks())

    def exit_check(self, symbol: str, now_ms: int) -> dict | None:
        """Exit-only pass: kill switch and stop/target, no model call. Cheap enough
        to run on every price update between model ticks, so stops fill near
        their level instead of at the next decision. Returns the record if it
        acted, else None (nothing logged)."""
        pos = self.broker.positions.get(symbol, 0.0)
        if pos == 0 or symbol not in self.entries:
            return None
        marks = self._marks()
        equity = self.broker.equity(marks)
        self.peak = max(self.peak, equity)
        acct = AccountState(equity, self.peak, self.day_start, dict(self.broker.positions))
        snap = self.engine.snapshot(symbol, now_ms, acct)
        rec: dict = {"ts": now_ms, "sym": symbol, "snap": snap, "schema": self.schema["version"],
                     "exit_check": True}
        book = self.engine.symbols[symbol].book
        self.risk.check_account(equity, self.peak, self.day_start)
        if self.risk.kill.tripped:
            rec.update(action="FLATTEN", reason=f"kill switch: {self.risk.kill.reason}")
            return self._execute(rec, OrderIntent(symbol, "sell" if pos > 0 else "buy", abs(pos),
                                                  snap["mid"], reduce_only=True),
                                 equity, marks, snap, book, now_ms)
        return self._bracket(rec, symbol, pos, snap, equity, marks, book, now_ms)

    def _bracket(self, rec, symbol, pos, snap, equity, marks, book, now_ms) -> dict | None:
        """Stop at -stop_frac, target at +R*stop_frac, optional time exit."""
        e = self.entries.get(symbol)
        if pos == 0 or not e:
            return None
        g = self.gates
        r = (snap["mid"] / e["px"] - 1) * (1 if pos > 0 else -1)
        why = ("stop" if r <= -g.stop_frac else
               "target" if r >= g.reward_to_risk * g.stop_frac else
               "time" if g.max_hold_ms and now_ms - e["ts"] >= g.max_hold_ms else None)
        if not why:
            return None
        rec.update(action="FLATTEN", reason=f"exit {why}: r={r:+.4f}")
        return self._execute(rec, OrderIntent(symbol, "sell" if pos > 0 else "buy", abs(pos),
                                              snap["mid"], reduce_only=True),
                             equity, marks, snap, book, now_ms)

    def tick(self, symbol: str, now_ms: int) -> dict:
        marks = self._marks()
        equity = self.broker.equity(marks)
        self.peak = max(self.peak, equity)
        acct = AccountState(equity, self.peak, self.day_start, dict(self.broker.positions))
        snap = self.engine.snapshot(symbol, now_ms, acct)
        if approx_tokens(snapshot_to_text(snap)) >= MAX_STATE_TOKENS:
            raise ValueError("snapshot exceeds token budget")

        rec: dict = {"ts": now_ms, "sym": symbol, "snap": snap, "schema": self.schema["version"]}
        book = self.engine.symbols[symbol].book
        pos = self.broker.positions.get(symbol, 0.0)

        # Kill switch tripped: no model call, just flatten what we hold.
        self.risk.check_account(equity, self.peak, self.day_start)
        if self.risk.kill.tripped:
            rec.update(action="FLATTEN", reason=f"kill switch: {self.risk.kill.reason}")
            if pos != 0:
                return self._execute(rec, OrderIntent(symbol, "sell" if pos > 0 else "buy",
                                                      abs(pos), snap["mid"], reduce_only=True),
                                     equity, marks, snap, book, now_ms)
            return self._log(rec)

        # Bracket exits. Sizing assumed a stop at -stop_frac and a target at
        # +R*stop_frac; these enforce exactly that.
        done = self._bracket(rec, symbol, pos, snap, equity, marks, book, now_ms)
        if done is not None:
            return done

        # Drift trim: if price moves pushed a position >10% over its cap, cut it
        # back to the cap before anything else. Code rule; no model involved.
        cap = self.risk.limits.max_position_frac * equity
        if pos != 0 and abs(pos) * snap["mid"] > cap * 1.10:
            excess = abs(pos) - cap * 0.999 / snap["mid"]
            rec.update(action="FLATTEN", reason="trim: exposure drifted above position cap")
            return self._execute(rec, OrderIntent(symbol, "sell" if pos > 0 else "buy", excess,
                                                  snap["mid"], reduce_only=True),
                                 equity, marks, snap, book, now_ms)

        try:
            d = self.model.decide(build_state(snap, self.theses[symbol]), self.theses[symbol],
                                  self.schema)
        except Exception as ex:                      # timeout, bad payload, etc.
            rec.update(action="HOLD", reason=f"model error: {type(ex).__name__}")
            return self._log(rec)
        rec["decision"] = asdict(d)

        act = decide(d, self.calib, g=self.gates)
        # Code-level overlays can only make the action more conservative.
        ev = self.calendar.blackout(symbol, now_ms)
        ov = self._override(symbol, now_ms)
        if ov and ov["mode"] == "reduce" and pos != 0:
            act = Action("FLATTEN", reason="deep review: reduce")
        elif act.kind == "TRADE" and ev:
            act = Action("HOLD", reason=f"event blackout: {ev.name}")
        elif act.kind == "TRADE" and ov:
            act = Action("HOLD", reason=f"deep review: {ov['mode']}")
        rec.update(action=act.kind, reason=act.reason)

        if act.kind == "ESCALATE":
            self.escalations.push(Escalation(now_ms, symbol, act.reason, snap, asdict(d)))
            return self._log(rec)
        if act.kind == "FLATTEN" and pos != 0:
            o = OrderIntent(symbol, "sell" if pos > 0 else "buy", abs(pos), snap["mid"], reduce_only=True)
        elif act.kind == "TRADE" and pos != 0 and (pos > 0) != (act.side == "buy"):
            # Opposite signal: flatten only (never flip in one order), or ignore it
            # and let the bracket close the trade when exit_on_opposite is off.
            if not self.gates.exit_on_opposite:
                rec.update(action="HOLD", reason=f"opposite signal ignored ({act.reason})")
                return self._log(rec)
            rec.update(action="FLATTEN", reason=f"opposite signal ({act.reason})")
            o = OrderIntent(symbol, "sell" if pos > 0 else "buy", abs(pos), snap["mid"], reduce_only=True)
        elif act.kind == "TRADE":
            # Target-position sizing: decide where the position should be, then
            # trade only the difference; repeated same-side signals do not pyramid.
            g = self.gates
            if pos == 0 and now_ms - self.last_exit.get(symbol, -10**18) < g.reentry_cooldown_ms:
                rec.update(action="HOLD", reason=f"cooldown after exit ({act.reason})")
                return self._log(rec)
            if pos == 0 and self.paused_until.get(symbol, 0) > now_ms:
                rec.update(action="HOLD", reason=f"edge guard: recent round trips lost money ({act.reason})")
                return self._log(rec)
            L = self.risk.limits
            frac = min(act.size_frac, L.max_position_frac * 0.999)
            sign = 1 if act.side == "buy" else -1
            target = sign * frac * equity / snap["mid"]
            delta = target - pos
            if sign * delta <= 0 or abs(delta) * snap["mid"] < MIN_ORDER_FRAC * equity:
                rec.update(action="HOLD", reason=f"at target ({act.reason})")
                return self._log(rec)
            qty = min(abs(delta), L.max_order_frac * 0.999 * equity / snap["mid"])
            o = OrderIntent(symbol, "buy" if delta > 0 else "sell", qty, snap["mid"])
        else:
            return self._log(rec)
        return self._execute(rec, o, equity, marks, snap, book, now_ms, shrink=act.kind == "TRADE")

    def _execute(self, rec, o, equity, marks, snap, book, now_ms, shrink=False) -> dict:
        symbol, pos = o.symbol, self.broker.positions.get(o.symbol, 0.0)
        v = self.risk.check(o, equity=equity, peak_equity=self.peak, day_start_equity=self.day_start,
                            positions=self.broker.positions, marks=marks,
                            spread_bps=snap["spread_bps"], snapshot_age_ms=snap["age_ms"], now_ms=now_ms)
        if not v.ok and shrink:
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
            lv = (book.asks if o.side == "buy" else book.bids) if self.walk_book else None
            f = self.broker.submit(o, book.bids[0][0], book.asks[0][0], now_ms, lv)
            if f.qty < o.qty * 0.999:
                rec["partial"] = {"wanted": o.qty, "filled": f.qty}
            rec["fill"] = asdict(f)
            after = self.broker.positions.get(symbol, 0.0)
            self._track_entry(symbol, pos, after, f.price, now_ms)
            self._track_trip(symbol, f, after, now_ms)
        return self._log(rec)

    def _track_trip(self, symbol: str, f, after: float, now_ms: int) -> None:
        """Round-trip P&L for the edge guard. Flips cannot happen in one order
        (opposite signals only flatten), so a trip ends exactly when flat."""
        signed = f.qty if f.side == "buy" else -f.qty
        self.trip_cash[symbol] = self.trip_cash.get(symbol, 0.0) - signed * f.price - f.fee
        if abs(after) > 1e-12:
            return
        pnl = self.trip_cash.pop(symbol)
        self.last_exit[symbol] = now_ms
        t = self.trips.setdefault(symbol, [])
        t.append(pnl)
        n = self.gates.edge_guard_trips
        if len(t) >= n:
            g = self.gates
            if sum(t[-n:]) < 0:
                k = min(self.guard_hits.get(symbol, 0), g.edge_guard_max_doublings)
                self.paused_until[symbol] = now_ms + g.edge_guard_pause_ms * 2 ** k
                self.guard_hits[symbol] = self.guard_hits.get(symbol, 0) + 1
                t.clear()                       # fresh window after the pause
            else:
                self.guard_hits.pop(symbol, None)
                del t[:-n]

    def _track_entry(self, symbol: str, before: float, after: float, px: float, now_ms: int) -> None:
        """Average entry on adds, unchanged on partial reduces, reset on flips."""
        e = self.entries.get(symbol)
        if abs(after) < 1e-12:
            self.entries.pop(symbol, None)
        elif e is None or before == 0 or (before > 0) != (after > 0):
            self.entries[symbol] = {"px": px, "ts": now_ms}
        elif abs(after) > abs(before):
            e["px"] = (e["px"] * abs(before) + px * (abs(after) - abs(before))) / abs(after)

    def _log(self, rec: dict) -> dict:
        with open(self.log_path, "a") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")
        return rec
