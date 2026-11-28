import pytest

from jevtrader import paper_v2 as pv


def test_trade_ledger_realised_pnl_and_costs():
    st = pv.new_state(now_ms=0)
    pv.trade(st, "hl:BTC", 1.0, 100.0, 1, "open")
    assert st["positions"]["hl:BTC"] == {"qty": 1.0, "avg": 100.0}
    pv.trade(st, "hl:BTC", -1.0, 110.0, 2, "close")
    assert "hl:BTC" not in st["positions"]
    cost = (100 + 110) * pv.LEG_COST["hl"]
    assert st["cash"] == pytest.approx(10_000 + 10 - cost)
    assert st["fees_total"] == pytest.approx(cost)


def test_short_and_equity_mark():
    st = pv.new_state(now_ms=0)
    pv.trade(st, "dydx:ETH", -2.0, 50.0, 1, "open")
    eq = pv.equity(st, {"dydx:ETH": 45.0})
    assert eq == pytest.approx(10_000 - 100 * pv.LEG_COST["dydx"] + 10)


def test_funding_sign_long_pays_short_receives():
    st = pv.new_state(now_ms=0)
    pv.trade(st, "hl:SOL", -10.0, 10.0, 1, "short")
    pv.trade(st, "dydx:SOL", 10.0, 10.0, 1, "long")
    c0 = st["cash"]
    rs = pv.book_funding(st, "hl:SOL", [(1, 0.0001), (2, 0.0001)], 10.0)    # short receives
    rl = pv.book_funding(st, "dydx:SOL", [(1, 0.00004)], 10.0)               # long pays
    assert rs == pytest.approx(0.02) and rl == pytest.approx(-0.004)
    assert st["cash"] == pytest.approx(c0 + 0.016)


def test_tranches_split_into_three_days():
    st = pv.new_state(now_ms=0)
    pv.set_target(st, "hl:BTC", 3.0)
    px = {"hl:BTC": 100.0}
    for d in range(3):
        pv.work_tranches(st, px, d)
        assert st["positions"]["hl:BTC"]["qty"] == pytest.approx(d + 1)
    pv.work_tranches(st, px, 4)
    assert st["positions"]["hl:BTC"]["qty"] == pytest.approx(3.0)


def test_b_targets_hedged_and_sized():
    st = pv.new_state(now_ms=0)
    m7 = {"BTC": 3e-5, "ETH": -2e-5, "SOL": 1e-7}          # SOL below the hurdle
    px = {f"{v}:{c}": 100.0 for v in ("hl", "dydx") for c in m7}
    pv.b_targets(st, m7, px, 10_000)
    assert st["b_sides"] == {"BTC": 1, "ETH": -1}
    per_leg = 10_000 * pv.CFG.b_capital * pv.CFG.b_leverage / 2 / pv.CFG.b_top / 100
    assert st["targets"]["hl:BTC"] == pytest.approx(-per_leg) and st["targets"]["dydx:BTC"] == pytest.approx(per_leg)
    assert st["targets"]["hl:ETH"] == pytest.approx(per_leg) and st["targets"]["dydx:ETH"] == pytest.approx(-per_leg)


def test_c_targets_capped_per_coin():
    st = pv.new_state(now_ms=0)
    pv.c_targets(st, {"BTC": 1.0, "ETH": -0.01}, 0.05, {"hlc:BTC": 100.0, "hlc:ETH": 100.0}, 10_000)
    assert abs(st["targets"]["hlc:BTC"]) * 100 <= 10_000 * pv.CFG.c_max_coin + 1e-9
    assert st["targets"]["hlc:ETH"] < 0


def test_drawdown_stop_flattens_and_halts():
    st = pv.new_state(now_ms=0)
    pv.trade(st, "hl:BTC", 10.0, 100.0, 1, "open")
    px = {"hl:BTC": 40.0}                                     # -600 = -6% of equity
    why = pv.check_stops(st, pv.equity(st, px), px, 2)
    assert why and st["halted"] and not st["positions"]
    with pytest.raises(PermissionError):
        pv.reset_halt(st, "ok")
    pv.reset_halt(st, pv.RESET_PHRASE)
    assert st["halted"] is None
