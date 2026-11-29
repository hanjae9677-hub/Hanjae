import numpy as np
import pandas as pd
import pytest

from jevtrader import paper_v2 as pv, paper_v3 as p3


def test_hlp_accrue_and_deposit():
    st = p3.new_state(now_ms=0)
    p3.hlp_target(st, 10_000)
    dep = 10_000 * p3.CFG3.h_capital
    assert st["hlp"]["value"] == pytest.approx(dep) and st["cash"] == pytest.approx(10_000 - dep)
    assert p3.hlp_accrue(st, 100.0, 1_000_000.0) == 0.0          # first sighting only records
    r = p3.hlp_accrue(st, 1_100.0, 1_000_000.0)                    # +0.1%
    assert r == pytest.approx(0.001) and st["hlp"]["value"] == pytest.approx(dep * 1.001)
    assert p3.equity(st, {}) == pytest.approx(10_000 + dep * 0.001)


def test_maker_costs_only_for_spread_legs():
    st = p3.new_state(now_ms=0)
    p3.with_maker_costs(pv.trade, st, "hl:BTC", 1.0, 100.0, 1, "x")
    p3.with_maker_costs(pv.trade, st, "hlc:BTC", 1.0, 100.0, 1, "x")
    costs = [t["cost"] for t in st["trades"]]
    assert costs[0] == pytest.approx(100 * p3.MAKER_COST["hl"], abs=1e-4)
    assert costs[1] == pytest.approx(100 * pv.LEG_COST["hlc"], abs=1e-4)
    assert pv.LEG_COST["hl"] == 0.00075                          # restored afterwards


def test_bab_weights_beta_neutral_shape():
    rng = np.random.default_rng(1)
    idx = pd.date_range("2026-01-01", periods=200, freq="D")
    m = rng.normal(0, 0.03, 200)
    cols = {}
    for i, c in enumerate(p3.MAJORS):
        beta = 0.4 + 0.1 * i
        cols[c] = 100 * np.exp(np.cumsum(beta * m + rng.normal(0, 0.01, 200)))
    cols["BTC"] = 100 * np.exp(np.cumsum(m))
    P = pd.DataFrame(cols, index=idx)
    w = p3.bab_weights(P, idx[-1])
    assert w and sum(abs(x) for x in w.values()) <= 1 + 1e-9
    longs = [c for c, x in w.items() if x > 0]; shorts = [c for c, x in w.items() if x < 0]
    assert "ADA" in longs or "ETH" in longs                       # low-beta names are bought
    assert set(longs).isdisjoint(shorts)


def test_b_targets_use_maker_hurdle():
    st = p3.new_state(now_ms=0)
    m7 = {"BTC": 1.0e-5}                                          # 16.8 bps/week: above maker hurdle (7.5), below taker (22.5)
    px = {"hl:BTC": 100.0, "dydx:BTC": 100.0}
    p3.b_targets(st, m7, px, 10_000)
    assert st["b_sides"] == {"BTC": 1}
    pv_st = pv.new_state(now_ms=0); pv.b_targets(pv_st, m7, px, 10_000)
    assert pv_st["b_sides"] == {}
