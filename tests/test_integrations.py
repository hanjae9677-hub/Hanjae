import json
import urllib.error
import os

import pytest

from jevtrader.backtest import replay
from jevtrader.calendar_gate import CalendarGate, Event, load_events
from jevtrader.calibration import BinnedCalibrator
from jevtrader.execution import PaperBroker
from jevtrader.jev_client import DEFAULT_SCHEMA, JevHTTP, RuleBasedStub, build_state, parse_response
from jevtrader.loop import Agent
from jevtrader.review import deep
from jevtrader.risk import KillSwitch, RiskManager
from jevtrader.runner import ROOT, load_theses
from jevtrader.venues.hyperliquid import parse_book, parse_trades

# Shapes copied from docs.typesafe.ai (choice / score / noul answers).
JEV_REPLY = {
    "model": "jev-1.14.0",
    "answers": {
        "regime": {"type": "choice", "choice": "trending", "confidence": 0.7,
                   "probabilities": {"trending": .82, "mean_reverting": .1, "high_vol": .06, "crisis": .02}},
        "direction": {"type": "choice", "choice": "long", "confidence": 0.66,
                      "probabilities": {"long": .86, "short": .04, "neutral": .10}},
        "toxic_flow": {"type": "noul", "noul": 0.12},
        "setup_quality": {"type": "score", "score": 2.3, "confidence": 0.5,
                          "legend": {"0": "a", "1": "b", "2": "c", "3": "d"},
                          "probabilities": {"0": .02, "1": .08, "2": .48, "3": .42}},
        "risk_state": {"type": "choice", "choice": "safe", "confidence": 0.9,
                       "probabilities": {"safe": .93, "near_limit": .05, "reduce": .02}},
    },
    "usage": {"input_tokens": 900},
}


def test_parse_jev_reply():
    d = parse_response(JEV_REPLY, DEFAULT_SCHEMA, 81.0)
    assert d.direction == "long" and d.direction_conf == pytest.approx(0.86)
    assert d.direction_confidence == pytest.approx(0.66)
    assert d.setup_quality == pytest.approx(2.3) and d.setup_quality_p[2] == .48
    assert d.toxic_flow is False and d.model == "jev-1.14.0"


def test_parse_rejects_bad_probabilities():
    bad = json.loads(json.dumps(JEV_REPLY))
    bad["answers"]["direction"]["probabilities"]["long"] = 0.5
    with pytest.raises(ValueError):
        parse_response(bad, DEFAULT_SCHEMA, 1.0)


def test_request_shape(monkeypatch):
    c = JevHTTP(api_key="test")
    body = c.request_body({"x": 1}, DEFAULT_SCHEMA)
    assert body["model"] == "jev-1.14.0" and set(body["questions"]) == {
        "regime", "direction", "toxic_flow", "setup_quality", "risk_state"}
    for q in body["questions"].values():
        assert q["type"] in ("choice", "score", "noul") and "instructions" in q
    assert len(body["questions"]["setup_quality"]["criteria"]) == 4


def test_build_state_splits_account():
    snap = {"sym": "BTC", "mid": 1.0, "inv_frac": .01, "drawdown": .02, "day_pnl": -.001}
    s = build_state(snap, "t")
    assert s["account"] == {"inv_frac": .01, "drawdown": .02, "day_pnl": -.001}
    assert "drawdown" not in s["market"] and s["thesis"] == "t"


def test_hyperliquid_parsers():
    raw = {"coin": "BTC", "time": 1000, "levels": [[{"px": "100", "sz": "1", "n": 1}],
                                                     [{"px": "101", "sz": "2", "n": 1}]]}
    b = parse_book(raw, 1005)
    assert b.bids[0] == (100.0, 1.0) and b.asks[0] == (101.0, 2.0) and b.recv_ts_ms == 1005
    t = parse_trades([{"coin": "BTC", "side": "A", "px": "100", "sz": "0.5", "time": 2, "tid": 1},
                      {"coin": "BTC", "side": "B", "px": "101", "sz": "1", "time": 1, "tid": 2}], 5)
    assert [x.event_ts_ms for x in t] == [1, 2] and t[0].aggressor_buy and not t[1].aggressor_buy


def test_calendar_gate_and_events_file():
    ev = load_events(str(ROOT / "research" / "events.json"))
    assert ev and all(e.source for e in ev)
    g = CalendarGate([Event("x", 10_000_000, ("*",), 60_000, 60_000, "s")])
    assert g.blackout("BTC", 9_950_000) and g.blackout("ETH", 10_060_000)
    assert g.blackout("BTC", 10_070_000) is None


def test_theses_loaded_for_tradable_coins():
    assert set(load_theses()) == {"BTC", "HYPE"}


def _tape(path, n=300):
    import random
    random.seed(3)
    px = 100.0
    with open(path, "w") as f:
        for i in range(n):
            ts = i * 60_000
            px *= 1 + random.gauss(0.0005, 0.002)
            f.write(json.dumps({"kind": "trade", "symbol": "BTC", "event_ts_ms": ts, "recv_ts_ms": ts + 1,
                                "price": px, "size": 1.0, "aggressor_buy": random.random() < .6}) + "\n")
            f.write(json.dumps({"kind": "book", "symbol": "BTC", "event_ts_ms": ts, "recv_ts_ms": ts + 2,
                                "bids": [[px - .01, 3]], "asks": [[px + .01, 2]]}) + "\n")


def _agent(tmp_path, **kw):
    cal = BinnedCalibrator()
    for i in range(500):
        cal.update(0.9, i < 330)
    return Agent(RuleBasedStub(), PaperBroker(10_000), RiskManager(kill=KillSwitch(str(tmp_path / "K"))),
                 cal, {"BTC": "t"}, log_path=str(tmp_path / "d.jsonl"), **kw)


def test_replay_uses_live_path(tmp_path):
    _tape(tmp_path / "tape.jsonl")
    out = replay(str(tmp_path / "tape.jsonl"), _agent(tmp_path))
    assert out["ticks"] == 300
    recs = [json.loads(l) for l in open(tmp_path / "d.jsonl")]
    assert any("fill" in r for r in recs)


def test_blackout_blocks_entries_in_loop(tmp_path):
    _tape(tmp_path / "tape.jsonl")
    gate = CalendarGate([Event("all", 0, ("*",), 0, 10**12, "s")])
    replay(str(tmp_path / "tape.jsonl"), _agent(tmp_path, calendar=gate))
    recs = [json.loads(l) for l in open(tmp_path / "d.jsonl")]
    assert not any("fill" in r for r in recs)
    assert any(r["reason"].startswith("event blackout") for r in recs)


def test_kill_switch_flattens(tmp_path):
    _tape(tmp_path / "tape.jsonl", n=150)
    ag = _agent(tmp_path)
    replay(str(tmp_path / "tape.jsonl"), ag)
    ag.broker.positions["BTC"] = 1.0                 # hold something to flatten
    ag.broker.cash -= 100.0
    ag.risk.kill.trip("test")
    rec = ag.tick("BTC", 150 * 60_000)
    assert rec["action"] == "FLATTEN" and ag.broker.positions["BTC"] == pytest.approx(0)


def test_deep_review_pause_blocks_and_fails_safe(tmp_path):
    ov = deep.apply_verdict({}, "BTC", "pause_symbol", now_ms=0)
    assert ov["BTC"]["mode"] == "pause_symbol"
    assert deep.apply_verdict(ov, "BTC", "resume", 1) == {}
    assert deep.apply_verdict(ov, "BTC", "hold", 1) == ov

    class Broken:
        class messages:
            @staticmethod
            def create(**kw):
                raise ValueError("boom")
    with pytest.raises(ValueError):          # unexpected errors surface, not silently trade
        deep.ask_claude({"reason": "r", "snapshot": {}, "decision": {}}, "t", Broken())

    path = tmp_path / "ov.json"
    json.dump({"BTC": {"mode": "pause_symbol", "until_ms": 10**15}}, open(path, "w"))
    _tape(tmp_path / "tape.jsonl")
    replay(str(tmp_path / "tape.jsonl"), _agent(tmp_path, overrides_path=str(path)))
    recs = [json.loads(l) for l in open(tmp_path / "d.jsonl")]
    assert not any("fill" in r for r in recs)


def test_deep_review_reply_parsing(tmp_path):
    class Block:
        type = "text"
        text = json.dumps({"verdict": "reduce", "rationale": "vol"})

    class Resp:
        stop_reason = "end_turn"
        content = [Block()]

    class Client:
        class messages:
            @staticmethod
            def create(**kw):
                assert kw["model"] == "claude-opus-5-5"
                assert kw["output_config"]["format"]["type"] == "json_schema"
                return Resp()
    v = deep.ask_claude({"reason": "r", "snapshot": {}, "decision": {}}, "t", Client())
    assert v["verdict"] == "reduce"


def test_deep_worker_fails_safe_without_credentials(tmp_path, monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    esc = tmp_path / "e.jsonl"
    esc.write_text(json.dumps({"ts_ms": 1, "symbol": "BTC", "reason": "r",
                               "snapshot": {}, "decision": {}}) + "\n")

    class NoCreds:
        class messages:
            @staticmethod
            def create(**kw):
                raise TypeError("Could not resolve authentication method")
    n = deep.process(str(esc), str(tmp_path / "ov.json"), {}, str(tmp_path / "cur"), NoCreds())
    assert n == 1
    v = json.loads(open(str(esc) + ".verdicts").read())
    assert v["verdict"] == "hold" and json.load(open(tmp_path / "ov.json")) == {}


def test_dashboard_state_and_kill(tmp_path):
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer
    from jevtrader import dashboard
    _tape(tmp_path / "tape.jsonl", n=120)
    ag = _agent(tmp_path)
    replay(str(tmp_path / "tape.jsonl"), ag)
    var = str(tmp_path)
    os.rename(tmp_path / "d.jsonl", tmp_path / "decisions.jsonl")
    json.dump({"ts": 1, "equity": 10000, "positions": {}, "kill": None, "ticks": 1, "errors": 0},
              open(tmp_path / "heartbeat.json", "w"))
    s = dashboard.summarize(var)
    assert s["series"]["BTC"] and s["fills"] and s["actions"]
    srv = ThreadingHTTPServer(("127.0.0.1", 0), dashboard.make_handler(var, "tok"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    try:
        assert b"jev-trader" in urllib.request.urlopen(base + "/").read()
        assert json.loads(urllib.request.urlopen(base + "/api/state").read())["fills"]
        req = urllib.request.Request(base + "/api/kill", method="POST")
        with pytest.raises(urllib.error.HTTPError):          # wrong/missing token
            urllib.request.urlopen(req)
        assert not os.path.exists(tmp_path / "KILL")
        req = urllib.request.Request(base + "/api/kill", method="POST", headers={"X-Dash-Token": "tok"})
        urllib.request.urlopen(req)
        assert os.path.exists(tmp_path / "KILL")
    finally:
        srv.shutdown()


def test_opposite_signal_flattens_then_cools_down(tmp_path):
    from jevtrader.policy import Action
    import jevtrader.loop as loop_mod
    _tape(tmp_path / "tape.jsonl", n=40)
    ag = _agent(tmp_path)
    replay(str(tmp_path / "tape.jsonl"), ag, tick_every_ms=10**12)    # ingest data, ~1 tick
    ag.broker.positions.clear(); ag.broker.cash = 10_000; ag.last_exit.clear()
    seq = iter([Action("TRADE", "buy", 0.05, "x"), Action("TRADE", "buy", 0.05, "x"),
                Action("TRADE", "sell", 0.05, "x"), Action("TRADE", "sell", 0.05, "x")])
    orig = loop_mod.decide
    loop_mod.decide = lambda d, c, **kw: next(seq)
    try:
        t = 39 * 60_000 + 10
        r1 = ag.tick("BTC", t); r2 = ag.tick("BTC", t + 1)
        r3 = ag.tick("BTC", t + 2)               # opposite signal: flatten only, no flip
        r4 = ag.tick("BTC", t + 3)               # same signal again: still cooling down
    finally:
        loop_mod.decide = orig
    assert "fill" in r1 and r2["action"] == "HOLD"           # no pyramiding
    assert r3["action"] == "FLATTEN" and ag.broker.positions["BTC"] == pytest.approx(0, abs=1e-12)
    assert r4["action"] == "HOLD" and r4["reason"].startswith("cooldown")


def test_dydx_parsing_and_dedupe():
    from jevtrader.venues import dydx
    raw = {"bids": [{"price": "99", "size": "1"}, {"price": "100", "size": "2"}],
           "asks": [{"price": "102", "size": "1"}, {"price": "101", "size": "0.5"}]}
    b = dydx.parse_book(raw, "BTC-USD", 5)
    assert b.bids[0] == (100.0, 2.0) and b.asks[0] == (101.0, 0.5) and b.event_ts_ms == 5
    t = dydx.parse_trades({"trades": [{"id": "a", "side": "SELL", "size": "0.1", "price": "100",
                                       "createdAt": "2026-11-28T16:35:48.151Z"}]}, "BTC-USD", 9)
    assert t[0].aggressor_buy is False and t[0].event_ts_ms == 1795883748151


def test_paper_broker_walks_book_and_partially_fills():
    from jevtrader.execution import PaperBroker
    from jevtrader.risk import OrderIntent
    br = PaperBroker(10_000)
    f = br.submit(OrderIntent("X", "buy", 3.0, 100), 99, 100, 1, levels=((100, 1.0), (102, 1.0)))
    assert abs(f.qty - 2.0) < 1e-12                       # only visible size fills
    assert abs(f.price / (1 + 3e-4) - 101.0) < 1e-9       # VWAP of the two levels, plus slippage
    assert abs(br.positions["X"] - 2.0) < 1e-12
