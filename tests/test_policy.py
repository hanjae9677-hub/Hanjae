from jevtrader.calibration import BinnedCalibrator
from jevtrader.config import GateConfig
from jevtrader.policy import decide

def trained(p_raw=0.9, win_rate=0.65, n=400):
    c = BinnedCalibrator()
    for i in range(n):
        c.update(p_raw, i < win_rate * n)
    return c

def test_trades_when_all_gates_pass(decision):
    a = decide(decision(), trained())
    assert a.kind == "TRADE" and a.side == "buy" and a.size_frac > 0

def test_quality_gate(decision):
    assert decide(decision(setup_quality=1), trained()).kind == "HOLD"

def test_conf_gate_is_strict(decision):
    assert decide(decision(conf=0.80), trained()).kind == "HOLD"

def test_risk_state_gate(decision):
    assert decide(decision(risk_state="near_limit"), trained()).kind == "HOLD"
    assert decide(decision(risk_state="reduce"), trained()).kind == "FLATTEN"

def test_toxic_flow_blocks(decision):
    assert decide(decision(toxic_flow=True), trained()).kind == "HOLD"

def test_escalation(decision):
    assert decide(decision(conf=0.55), trained()).kind == "ESCALATE"
    assert decide(decision(regime="crisis"), trained()).kind == "ESCALATE"

def test_no_size_without_calibration_evidence(decision):
    # Uncalibrated -> p_win = no-edge prior 1/(1+R) -> negative Kelly after costs.
    assert decide(decision(conf=0.95), BinnedCalibrator()).kind == "HOLD"

def test_quarter_kelly_cap(decision):
    g = GateConfig()
    a = decide(decision(), trained(win_rate=0.7))
    p = trained(win_rate=0.7).win_prob(0.9)
    cost_r = (2 * (5 + 3) / 1e4) / g.stop_frac
    full = p / (1 + cost_r) - (1 - p) / (g.reward_to_risk - cost_r)
    assert abs(a.size_frac - 0.25 * full / g.stop_frac) < 1e-9

def test_costs_can_kill_edge(decision):
    g = GateConfig(stop_frac=0.0005)   # tiny stop -> costs dominate
    assert decide(decision(), trained(), g=g).kind == "HOLD"
