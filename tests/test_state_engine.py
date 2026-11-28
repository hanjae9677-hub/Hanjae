import pytest
from jevtrader.state_engine import (AccountState, BookUpdate, CausalityError, StateEngine,
                                    Trade, approx_tokens, snapshot_to_text)

def book(ts, bid=100.0, ask=100.1, recv=None):
    return BookUpdate("BTC", ts, recv if recv is not None else ts + 5,
                      ((bid, 2.0), (bid - .1, 3.0)), ((ask, 1.0), (ask + .1, 1.0)))

ACCT = AccountState(10_000, 11_000, 10_200, {"BTC": 5.0})

def test_snapshot_fields_and_math():
    e = StateEngine()
    e.on_book(book(1000))
    s = e.snapshot("BTC", 2000, ACCT)
    assert s["mid"] == pytest.approx(100.05)
    assert s["spread_bps"] == pytest.approx(0.1 / 100.05 * 1e4, abs=0.01)
    assert s["imb_l5"] == pytest.approx((5 - 2) / 7, abs=1e-3)
    assert s["drawdown"] == pytest.approx(1 - 10_000 / 11_000, abs=1e-4)
    assert s["inv_frac"] == pytest.approx(5 * 100.05 / 10_000, abs=1e-4)

def test_snapshot_under_400_tokens():
    e = StateEngine()
    e.on_book(book(1000))
    assert approx_tokens(snapshot_to_text(e.snapshot("BTC", 1500, ACCT))) < 400

def test_no_future_book():
    e = StateEngine()
    e.on_book(book(5000))
    with pytest.raises(CausalityError):
        e.snapshot("BTC", 4000, ACCT)

def test_received_late_is_future():
    e = StateEngine()
    e.on_book(book(1000, recv=3000))
    with pytest.raises(CausalityError):
        e.snapshot("BTC", 2000, ACCT)

def test_out_of_order_rejected():
    e = StateEngine()
    e.on_book(book(2000))
    with pytest.raises(CausalityError):
        e.on_book(book(1000))

def test_future_trades_excluded():
    e = StateEngine()
    e.on_book(book(1000))
    e.on_trade(Trade("BTC", 1500, 1501, 100, 1, True))
    e.on_trade(Trade("BTC", 2500, 2501, 100, 9, False))   # after as_of
    s = e.snapshot("BTC", 2000, ACCT)
    assert s["n_trades_60s"] == 1 and s["flow_imb_60s"] == 1.0

def test_crossed_book_rejected():
    with pytest.raises(ValueError):
        StateEngine().on_book(book(1, bid=101, ask=100))
