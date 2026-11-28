"""dYdX v4 public market data via the indexer (no keys needed).

  GET https://indexer.dydx.trade/v4/orderbooks/perpetualMarket/BTC-USD
      -> {"bids":[{"price","size"}], "asks":[...]}   (no exchange timestamp)
  GET .../v4/trades/perpetualMarket/BTC-USD?limit=100
      -> {"trades":[{"id","side":"BUY"|"SELL","size","price","createdAt",...}]}
  GET .../v4/candles/perpetualMarkets/BTC-USD?resolution=15MINS&limit=100&toISO=...
      -> {"candles":[{"startedAt","open","high","low","close","baseTokenVolume",
                      "orderbookMidPriceClose",...}]}   newest first

`side` is read as the taker (aggressor) side. That is how the indexer is
commonly described, but it was not confirmed against official docs in this
session. The orderbook has no exchange timestamp, so event time = receive
time. dYdX books are thin (top-of-book is often a few dollars), so the runner
fills paper orders by walking the visible book, not at the touch.

Order placement (signed Cosmos transactions) is deliberately NOT implemented.
"""
from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime

from ..state_engine import BookUpdate, Trade

BASE = "https://indexer.dydx.trade/v4"


def _get(path: str, timeout_s: float = 8.0):
    req = urllib.request.Request(BASE + path, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout_s) as r:
        return json.loads(r.read())


def iso_ms(s: str) -> int:
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)


def parse_book(raw: dict, ticker: str, recv_ts_ms: int, depth: int = 10) -> BookUpdate:
    bids = sorted(((float(l["price"]), float(l["size"])) for l in raw["bids"]), key=lambda x: -x[0])
    asks = sorted(((float(l["price"]), float(l["size"])) for l in raw["asks"]), key=lambda x: x[0])
    return BookUpdate(ticker, recv_ts_ms, recv_ts_ms, tuple(bids[:depth]), tuple(asks[:depth]))


def parse_trades(raw: dict, ticker: str, recv_ts_ms: int) -> list[Trade]:
    out = [Trade(ticker, iso_ms(t["createdAt"]), recv_ts_ms, float(t["price"]), float(t["size"]),
                 t["side"] == "BUY") for t in raw["trades"]]
    return sorted(out, key=lambda t: t.event_ts_ms)


class DydxFeed:
    """Same interface as HyperliquidFeed. De-duplicates trades by id."""

    def __init__(self, tickers: list[str], clock=lambda: int(time.time() * 1000)):
        self.tickers, self.clock = tickers, clock
        self._seen: dict[str, set] = {t: set() for t in tickers}

    def poll(self, ticker: str) -> tuple[BookUpdate, list[Trade]]:
        book = parse_book(_get(f"/orderbooks/perpetualMarket/{ticker}"), ticker, self.clock())
        raw = _get(f"/trades/perpetualMarket/{ticker}?limit=100")
        recv = self.clock()
        first = not self._seen[ticker]
        fresh = [t for t in raw["trades"] if t["id"] not in self._seen[ticker]]
        self._seen[ticker].update(t["id"] for t in fresh)
        if first:                      # history before start is not "new" flow
            return book, []
        return book, parse_trades({"trades": fresh}, ticker, recv)


def candles(ticker: str, resolution: str, start_ms: int, end_ms: int) -> list[dict]:
    """Oldest-first candles in [start_ms, end_ms), paging backwards 100 at a time."""
    out, to = {}, end_ms
    while to > start_ms:
        iso = datetime.utcfromtimestamp(to / 1000).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        page = _get(f"/candles/perpetualMarkets/{ticker}?resolution={resolution}&limit=100&toISO={iso}")["candles"]
        if not page:
            break
        for c in page:
            out[iso_ms(c["startedAt"])] = c
        oldest = min(iso_ms(c["startedAt"]) for c in page)
        if oldest >= to:
            break
        to = oldest - 1
        time.sleep(0.25)
    return [out[k] for k in sorted(out) if start_ms <= k < end_ms]
