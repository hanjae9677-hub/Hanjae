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


def _bracket_agent(tmp_path):
    from jevtrader.loop import Agent
    from jevtrader.execution import PaperBroker
    from jevtrader.risk import RiskManager, KillSwitch
    from jevtrader.calibration import BinnedCalibrator
    from jevtrader.jev_client import RuleBasedStub
    from jevtrader.state_engine import BookUpdate
    a = Agent(RuleBasedStub(), PaperBroker(10_000), RiskManager(kill=KillSwitch(str(tmp_path / "K"))),
              BinnedCalibrator(), {"BTC": "t"}, log_path=str(tmp_path / "d.jsonl"))
    def book(ts, mid):
        a.engine.on_book(BookUpdate("BTC", ts, ts, ((mid - 0.5, 5.0),), ((mid + 0.5, 5.0),)))
    return a, book


def test_stop_target_and_optional_time_exits(tmp_path):
    import dataclasses
    for move, ts, want, hold in ((-0.021, 60_000, "exit stop", None), (+0.031, 60_000, "exit target", None),
                                 (0.0, 4 * 3600_000 + 1, "exit time", 4 * 3600_000)):
        a, book = _bracket_agent(tmp_path)
        a.gates = dataclasses.replace(a.gates, max_hold_ms=hold)
        book(1, 50_000.0)
        a.broker.positions["BTC"] = 0.01
        a.broker.cash -= 500
        a._track_entry("BTC", 0.0, 0.01, 50_000.0, 1)
        book(ts, 50_000.0 * (1 + move))
        rec = a.tick("BTC", ts)
        assert rec["action"] == "FLATTEN" and rec["reason"].startswith(want), rec["reason"]
        assert "fill" in rec and abs(a.broker.positions["BTC"]) < 1e-12
        assert "BTC" not in a.entries


def test_no_time_exit_by_default(tmp_path):
    a, book = _bracket_agent(tmp_path)
    assert a.gates.max_hold_ms is None
    book(1, 50_000.0)
    a.broker.positions["BTC"] = 0.01; a.broker.cash -= 500
    a._track_entry("BTC", 0.0, 0.01, 50_000.0, 1)
    book(30 * 24 * 3600_000, 50_000.0)              # a month later, price unchanged
    rec = a.tick("BTC", 30 * 24 * 3600_000)
    assert not rec["reason"].startswith("exit")


def test_entry_tracking_average_and_flip(tmp_path):
    a, _ = _bracket_agent(tmp_path)
    a._track_entry("BTC", 0.0, 1.0, 100.0, 1)
    a._track_entry("BTC", 1.0, 2.0, 110.0, 2)
    assert a.entries["BTC"] == {"px": 105.0, "ts": 1}
    a._track_entry("BTC", 2.0, 1.0, 120.0, 3)          # partial reduce keeps entry
    assert a.entries["BTC"]["px"] == 105.0
    a._track_entry("BTC", 1.0, -1.0, 90.0, 4)          # flip resets
    assert a.entries["BTC"] == {"px": 90.0, "ts": 4}


def _fill(sym, side, qty, px, fee=0.0):
    from jevtrader.execution import Fill
    return Fill(sym, side, qty, px, fee, 0)


def test_edge_guard_pauses_after_losing_window(tmp_path):
    a, _ = _bracket_agent(tmp_path)
    n = a.gates.edge_guard_trips
    for i in range(n):
        a._track_trip("BTC", _fill("BTC", "buy", 1, 100), 1.0, i)
        a._track_trip("BTC", _fill("BTC", "sell", 1, 99), 0.0, i)      # -1 each
    assert a.paused_until["BTC"] > n and a.trips["BTC"] == []
    assert a.last_exit["BTC"] == n - 1


def test_edge_guard_keeps_trading_when_window_profitable(tmp_path):
    a, _ = _bracket_agent(tmp_path)
    for i in range(a.gates.edge_guard_trips + 5):
        a._track_trip("BTC", _fill("BTC", "buy", 1, 100), 1.0, i)
        a._track_trip("BTC", _fill("BTC", "sell", 1, 101), 0.0, i)
    assert "BTC" not in a.paused_until and len(a.trips["BTC"]) == a.gates.edge_guard_trips


def test_edge_guard_pause_doubles_on_repeat(tmp_path):
    a, _ = _bracket_agent(tmp_path)
    n, base = a.gates.edge_guard_trips, a.gates.edge_guard_pause_ms
    ends = []
    for w in range(5):
        for i in range(n):
            a._track_trip("BTC", _fill("BTC", "buy", 1, 100), 1.0, 0)
            a._track_trip("BTC", _fill("BTC", "sell", 1, 99), 0.0, 0)
        ends.append(a.paused_until["BTC"])
    assert ends == [base, 2 * base, 4 * base, 8 * base, 8 * base]


def test_exit_check_only_exits(tmp_path):
    a, book = _bracket_agent(tmp_path)
    book(1, 50_000.0)
    assert a.exit_check("BTC", 1) is None                     # flat: nothing to do
    a.broker.positions["BTC"] = 0.01; a.broker.cash -= 500
    a._track_entry("BTC", 0.0, 0.01, 50_000.0, 1)
    book(2, 49_800.0)
    assert a.exit_check("BTC", 2) is None                     # inside the bracket
    book(3, 48_990.0)
    rec = a.exit_check("BTC", 3)
    assert rec["action"] == "FLATTEN" and rec["reason"].startswith("exit stop")
    assert abs(a.broker.positions["BTC"]) < 1e-12


def test_opposite_signal_can_be_ignored(tmp_path):
    import dataclasses
    from jevtrader.policy import Action
    import jevtrader.loop as loop_mod
    a, book = _bracket_agent(tmp_path)
    a.gates = dataclasses.replace(a.gates, exit_on_opposite=False)
    for i in range(6):
        book(i * 60_000, 50_000.0)
    a.broker.positions["BTC"] = 0.01; a.broker.cash -= 500
    a._track_entry("BTC", 0.0, 0.01, 50_000.0, 0)
    orig = loop_mod.decide
    loop_mod.decide = lambda d, c, **kw: Action("TRADE", "sell", 0.05, "x")
    try:
        rec = a.tick("BTC", 5 * 60_000)
    finally:
        loop_mod.decide = orig
    assert rec["action"] == "HOLD" and rec["reason"].startswith("opposite signal ignored")
    assert a.broker.positions["BTC"] == 0.01
