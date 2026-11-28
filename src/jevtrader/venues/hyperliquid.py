"""Hyperliquid public market data (no keys needed).

Endpoint: POST https://api.hyperliquid.xyz/info
  {"type": "l2Book", "coin": "BTC"}       -> {"coin","time","levels":[[bids],[asks]]}, level = {"px","sz","n"}
  {"type": "recentTrades", "coin": "BTC"} -> [{"coin","side","px","sz","time","tid",...}]
  {"type": "metaAndAssetCtxs"}            -> [meta, [ctx per asset: markPx, funding, openInterest, ...]]

Trade `side` is "B" or "A". We treat "B" as an aggressive buy. That matches
how the field is commonly read, but it was not confirmed against official
docs in this session: check it before relying on flow features.

Order placement needs a signed (EIP-712) wallet action and is deliberately
NOT implemented. This module only feeds the paper broker.
"""
from __future__ import annotations

import json
import time
import urllib.request

from ..state_engine import BookUpdate, Trade

INFO_URL = "https://api.hyperliquid.xyz/info"


def _post(body: dict, timeout_s: float = 5.0):
    req = urllib.request.Request(INFO_URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout_s) as r:
        return json.loads(r.read())


def parse_book(raw: dict, recv_ts_ms: int, depth: int = 10) -> BookUpdate:
    bids, asks = raw["levels"]
    return BookUpdate(
        symbol=raw["coin"], event_ts_ms=int(raw["time"]), recv_ts_ms=recv_ts_ms,
        bids=tuple((float(l["px"]), float(l["sz"])) for l in bids[:depth]),
        asks=tuple((float(l["px"]), float(l["sz"])) for l in asks[:depth]),
    )


def parse_trades(raw: list, recv_ts_ms: int) -> list[Trade]:
    out = [Trade(t["coin"], int(t["time"]), recv_ts_ms, float(t["px"]), float(t["sz"]),
                 t["side"] == "B") for t in raw]
    return sorted(out, key=lambda t: t.event_ts_ms)


class HyperliquidFeed:
    """Polling feed. De-duplicates trades by tid so each print is seen once."""

    def __init__(self, coins: list[str], clock=lambda: int(time.time() * 1000)):
        self.coins, self.clock = coins, clock
        self._seen: dict[str, set] = {c: set() for c in coins}

    def poll(self, coin: str) -> tuple[BookUpdate, list[Trade]]:
        book_raw = _post({"type": "l2Book", "coin": coin})
        book = parse_book(book_raw, self.clock())
        trades_raw = _post({"type": "recentTrades", "coin": coin})
        recv = self.clock()
        fresh = [t for t in trades_raw if t["tid"] not in self._seen[coin]]
        self._seen[coin].update(t["tid"] for t in fresh)
        if len(self._seen[coin]) > 10_000:
            self._seen[coin] = {t["tid"] for t in trades_raw}
        return book, parse_trades(fresh, recv)

    @staticmethod
    def context(coins: list[str]) -> dict[str, dict]:
        meta, ctxs = _post({"type": "metaAndAssetCtxs"})
        names = [u["name"] for u in meta["universe"]]
        return {c: ctxs[names.index(c)] for c in coins if c in names}
