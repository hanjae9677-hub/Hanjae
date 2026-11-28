import pytest
from jevtrader.risk import KillSwitch, OrderIntent, RiskManager

def rm(tmp_path):
    return RiskManager(kill=KillSwitch(str(tmp_path / "KILL")))

def chk(r, o, **kw):
    base = dict(equity=10_000, peak_equity=10_000, day_start_equity=10_000, positions={},
                marks={"BTC": 100}, spread_bps=2, snapshot_age_ms=100, now_ms=0)
    base.update(kw)
    return r.check(o, **base)

def test_small_order_ok(tmp_path):
    assert chk(rm(tmp_path), OrderIntent("BTC", "buy", 4, 100)).ok

def test_order_and_position_caps(tmp_path):
    v = chk(rm(tmp_path), OrderIntent("BTC", "buy", 20, 100))
    assert not v.ok and any("max_order_frac" in s for s in v.reasons)
    v = chk(rm(tmp_path), OrderIntent("BTC", "buy", 4, 100), positions={"BTC": 8})
    assert not v.ok and any("max_position_frac" in s for s in v.reasons)

def test_drawdown_trips_kill_and_blocks_entries(tmp_path):
    r = rm(tmp_path)
    v = chk(r, OrderIntent("BTC", "buy", 1, 100), equity=8_400, peak_equity=10_000, day_start_equity=8_400)
    assert not v.ok and r.kill.tripped
    # Still blocked after equity recovers: kill is latched.
    assert not chk(r, OrderIntent("BTC", "buy", 1, 100)).ok

def test_reduce_only_allowed_when_killed(tmp_path):
    r = rm(tmp_path)
    r.kill.trip("test")
    assert chk(r, OrderIntent("BTC", "sell", 5, 100, reduce_only=True), positions={"BTC": 5}).ok
    assert not chk(r, OrderIntent("BTC", "sell", 6, 100, reduce_only=True), positions={"BTC": 5}).ok

def test_daily_loss(tmp_path):
    r = rm(tmp_path)
    assert not chk(r, OrderIntent("BTC", "buy", 1, 100), equity=9_650, day_start_equity=10_000).ok
    assert r.kill.tripped

def test_manual_kill_file(tmp_path):
    r = rm(tmp_path)
    (tmp_path / "KILL").write_text("stop")
    assert not chk(r, OrderIntent("BTC", "buy", 1, 100)).ok

def test_reset_needs_confirmation(tmp_path):
    r = rm(tmp_path)
    r.kill.trip("x")
    with pytest.raises(PermissionError):
        r.kill.operator_reset("yes")

def test_stale_and_wide(tmp_path):
    assert not chk(rm(tmp_path), OrderIntent("BTC", "buy", 1, 100), snapshot_age_ms=5_000).ok
    assert not chk(rm(tmp_path), OrderIntent("BTC", "buy", 1, 100), spread_bps=40).ok

def test_rate_limit(tmp_path):
    r = rm(tmp_path)
    for i in range(30):
        assert chk(r, OrderIntent("BTC", "buy", 0.01, 100), now_ms=i).ok
    assert not chk(r, OrderIntent("BTC", "buy", 0.01, 100), now_ms=31).ok
