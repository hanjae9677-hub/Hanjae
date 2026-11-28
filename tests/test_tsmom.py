import numpy as np
import pandas as pd

from jevtrader.config import RISK
from jevtrader.tsmom import raw_weights, target_weights


def _prices(n=200, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-01-01", periods=n, freq="D")
    up = 100 * np.exp(np.cumsum(rng.normal(0.004, 0.03, n)))
    dn = 100 * np.exp(np.cumsum(rng.normal(-0.004, 0.03, n)))
    young = np.r_[np.full(n - 30, np.nan), 100 * np.exp(np.cumsum(rng.normal(0, 0.03, 30)))]
    return pd.DataFrame({"UP": up, "DN": dn, "YOUNG": young}, index=idx)


def test_signs_follow_28d_trend_and_young_coins_excluded():
    P = _prices()
    w = raw_weights(P, P.index[-1])
    assert np.sign(w["UP"]) == np.sign(P["UP"].iloc[-1] / P["UP"].iloc[-29] - 1)
    assert np.sign(w["DN"]) == np.sign(P["DN"].iloc[-1] / P["DN"].iloc[-29] - 1)
    assert w["YOUNG"] == 0.0 and w.abs().sum() <= 1 + 1e-9


def test_hard_limits_always_hold():
    P = _prices(seed=3)
    tw = target_weights(P)
    ws = tw["weights"]
    assert all(abs(x) <= RISK.max_position_frac for x in ws.values())
    assert sum(abs(x) for x in ws.values()) <= RISK.max_gross_frac + 1e-9


def test_no_lookahead():
    P = _prices(seed=5)
    t = P.index[150]
    a = target_weights(P, t)["weights"]
    b = target_weights(P.loc[:t], t)["weights"]
    assert a == b
