import json
import random
from jevtrader.calibration import BinnedCalibrator
from jevtrader.execution import PaperBroker, live_enabled
from jevtrader.jev_client import RuleBasedStub
from jevtrader.loop import Agent
from jevtrader.review import nightly
from jevtrader.risk import KillSwitch, RiskManager
from jevtrader.state_engine import BookUpdate, Trade

class Boom:
    def decide(self, *a):
        raise TimeoutError

def run_sim(tmp_path, model, n=600, seed=1):
    random.seed(seed)
    cal = BinnedCalibrator()
    for i in range(500):
        cal.update(0.9, i < 330)
    ag = Agent(model, PaperBroker(10_000), RiskManager(kill=KillSwitch(str(tmp_path / "K"))),
               cal, {"BTC": "test thesis"}, log_path=str(tmp_path / "decisions.jsonl"))
    px = 100.0
    for i in range(n):
        ts = i * 60_000
        px *= 1 + random.gauss(0.0004, 0.002)
        ag.engine.on_trade(Trade("BTC", ts, ts + 1, px, random.random(), random.random() < 0.6))
        ag.engine.on_book(BookUpdate("BTC", ts, ts + 2, ((px - .01, 3), (px - .02, 3)),
                                     ((px + .01, 2), (px + .02, 2))))
        ag.tick("BTC", ts + 10)
    return ag

def test_loop_respects_limits(tmp_path):
    ag = run_sim(tmp_path, RuleBasedStub())
    recs = [json.loads(l) for l in open(tmp_path / "decisions.jsonl")]
    assert len(recs) == 600
    marks = ag._marks()
    eq = ag.broker.equity(marks)
    for s, q in ag.broker.positions.items():
        assert abs(q) * marks[s] <= 0.10 * eq * 1.10   # cap + drift band before trim
    assert any("fill" in r for r in recs)

def test_model_failure_holds(tmp_path):
    ag = run_sim(tmp_path, Boom(), n=5)
    assert ag.broker.positions == {}

def test_nightly_review(tmp_path):
    run_sim(tmp_path, RuleBasedStub())
    rep = nightly.run(str(tmp_path / "decisions.jsonl"), str(tmp_path / "rev"),
                      calib_path=str(tmp_path / "none.json"))
    assert rep["n_labeled"] > 0 and rep["brier"] is not None
    assert rep["proposal"]["requires_operator_approval"] is True
    assert (tmp_path / "rev" / "calibrator.proposed.json").exists()

def test_live_off_by_default(monkeypatch):
    monkeypatch.delenv("JEV_LIVE", raising=False)
    assert not live_enabled()
