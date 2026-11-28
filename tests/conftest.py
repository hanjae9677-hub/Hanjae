import pytest
from jevtrader.jev_client import Decision, DIRECTIONS, REGIMES, RISK_STATES

def make_decision(**kw):
    direction = kw.pop("direction", "long")
    conf = kw.pop("conf", 0.9)
    rest = (1 - conf) / 2
    base = dict(
        regime="trending", regime_p={r: 0.25 for r in REGIMES},
        direction=direction, direction_p={d: (conf if d == direction else rest) for d in DIRECTIONS},
        toxic_flow=False, toxic_flow_p=0.1,
        setup_quality=3, setup_quality_p={0: .1, 1: .1, 2: .1, 3: .7},
        risk_state="safe", risk_state_p={r: 1/3 for r in RISK_STATES},
        schema_version="test", latency_ms=1.0,
        direction_confidence=conf)
    base.update(kw)
    return Decision(**base)

@pytest.fixture
def decision():
    return make_decision
