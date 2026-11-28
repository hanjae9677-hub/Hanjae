"""Deterministic state engine.

Turns order-book updates and account state into one compact numeric snapshot.
Every derived number is computed here, never by the model. Causality rule:
a snapshot built "as of" time T may only use events with event_ts <= T, and
we also refuse to use events we received after T (recv_ts <= T), so replay
and live produce identical snapshots.
"""
from __future__ import annotations

import json
import math
from collections import deque
from dataclasses import dataclass, field


class CausalityError(ValueError):
    pass


@dataclass(frozen=True)
class BookUpdate:
    symbol: str
    event_ts_ms: int          # exchange timestamp
    recv_ts_ms: int           # our receive timestamp
    bids: tuple[tuple[float, float], ...]   # (price, size), best first
    asks: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class Trade:
    symbol: str
    event_ts_ms: int
    recv_ts_ms: int
    price: float
    size: float
    aggressor_buy: bool


@dataclass
class AccountState:
    equity: float
    peak_equity: float
    day_start_equity: float
    positions: dict[str, float] = field(default_factory=dict)   # symbol -> qty (signed)


@dataclass
class SymbolState:
    book: BookUpdate | None = None
    mids: deque = field(default_factory=lambda: deque(maxlen=600))     # (ts, mid)
    trades: deque = field(default_factory=lambda: deque(maxlen=2000))
    last_event_ts: int = -1


class StateEngine:
    def __init__(self, depth_levels: int = 5, vol_window_ms: int = 300_000,
                 flow_window_ms: int = 60_000):
        self.depth = depth_levels
        self.vol_window_ms = vol_window_ms
        self.flow_window_ms = flow_window_ms
        self.symbols: dict[str, SymbolState] = {}

    # ---- ingestion -------------------------------------------------------
    def _sym(self, s: str) -> SymbolState:
        return self.symbols.setdefault(s, SymbolState())

    def on_book(self, u: BookUpdate) -> None:
        st = self._sym(u.symbol)
        if u.event_ts_ms < st.last_event_ts:
            raise CausalityError(f"out-of-order book update for {u.symbol}")
        if u.recv_ts_ms < u.event_ts_ms - 5_000:
            raise CausalityError("recv_ts precedes event_ts by >5s: clock skew")
        if not u.bids or not u.asks or u.bids[0][0] >= u.asks[0][0]:
            raise ValueError(f"crossed or empty book for {u.symbol}")
        st.book = u
        st.last_event_ts = u.event_ts_ms
        st.mids.append((u.event_ts_ms, (u.bids[0][0] + u.asks[0][0]) / 2))

    def on_trade(self, t: Trade) -> None:
        self._sym(t.symbol).trades.append(t)

    # ---- snapshot --------------------------------------------------------
    def snapshot(self, symbol: str, as_of_ms: int, acct: AccountState) -> dict:
        st = self.symbols.get(symbol)
        if st is None or st.book is None:
            raise LookupError(f"no book for {symbol}")
        b = st.book
        if b.event_ts_ms > as_of_ms or b.recv_ts_ms > as_of_ms:
            raise CausalityError("latest book is from the future relative to as_of")

        best_bid, best_ask = b.bids[0][0], b.asks[0][0]
        mid = (best_bid + best_ask) / 2
        spread_bps = (best_ask - best_bid) / mid * 1e4
        bid_sz = sum(s for _, s in b.bids[: self.depth])
        ask_sz = sum(s for _, s in b.asks[: self.depth])
        imbalance = (bid_sz - ask_sz) / (bid_sz + ask_sz) if bid_sz + ask_sz else 0.0

        mids = [(ts, m) for ts, m in st.mids
                if as_of_ms - self.vol_window_ms <= ts <= as_of_ms]
        rv = _realized_vol_annualized(mids)
        ret_5m = (mids[-1][1] / mids[0][1] - 1) if len(mids) >= 2 else 0.0

        flow = [t for t in st.trades
                if as_of_ms - self.flow_window_ms <= t.event_ts_ms <= as_of_ms
                and t.recv_ts_ms <= as_of_ms]
        buy_v = sum(t.size for t in flow if t.aggressor_buy)
        sell_v = sum(t.size for t in flow if not t.aggressor_buy)
        flow_imb = (buy_v - sell_v) / (buy_v + sell_v) if buy_v + sell_v else 0.0
        big = max((t.size for t in flow), default=0.0)
        avg = (buy_v + sell_v) / len(flow) if flow else 0.0

        qty = acct.positions.get(symbol, 0.0)
        inv_frac = qty * mid / acct.equity if acct.equity > 0 else 0.0
        dd = 1 - acct.equity / acct.peak_equity if acct.peak_equity > 0 else 0.0
        day_pnl = acct.equity / acct.day_start_equity - 1 if acct.day_start_equity > 0 else 0.0

        return {
            "sym": symbol,
            "as_of": as_of_ms,
            "age_ms": as_of_ms - b.event_ts_ms,
            "mid": round(mid, 6),
            "spread_bps": round(spread_bps, 2),
            "imb_l5": round(imbalance, 3),
            "flow_imb_60s": round(flow_imb, 3),
            "max_trade_x_avg": round(big / avg, 2) if avg else 0.0,
            "n_trades_60s": len(flow),
            "rv_5m_ann": round(rv, 3),
            "ret_5m": round(ret_5m, 5),
            "inv_frac": round(inv_frac, 4),
            "drawdown": round(dd, 4),
            "day_pnl": round(day_pnl, 4),
        }


def _realized_vol_annualized(mids: list[tuple[int, float]]) -> float:
    if len(mids) < 3:
        return 0.0
    rets = [math.log(m2 / m1) for (_, m1), (_, m2) in zip(mids, mids[1:]) if m1 > 0]
    span_ms = mids[-1][0] - mids[0][0]
    if span_ms <= 0 or not rets:
        return 0.0
    var = sum(r * r for r in rets)                      # sum of squared returns
    year_ms = 365 * 24 * 3600 * 1000
    return math.sqrt(var * year_ms / span_ms)


def snapshot_to_text(snap: dict) -> str:
    """Compact serialization sent to Jev. Kept well under 400 tokens."""
    return json.dumps(snap, separators=(",", ":"))


def approx_tokens(text: str) -> int:
    # Conservative: ~3 chars/token for dense JSON with numbers.
    return math.ceil(len(text) / 3)
