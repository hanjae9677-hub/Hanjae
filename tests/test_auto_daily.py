import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import auto_daily  # noqa: E402
from build_local_home import build  # noqa: E402

BOOK = {"as_of": "2026-11-29T00:23+00:00", "equity": 10012.5, "start": 10000.0, "pnl": 12.5, "funding_total": 3.1,
        "fees_total": 1.2, "hlp_earned": 0.4, "halted": None, "events": ["tranche: 3 fills"], "b_coins": ["BTC"]}


def test_history_keeps_one_row_per_day(tmp_path):
    d = str(tmp_path)
    auto_daily.append_history(d, {"v2": BOOK, "v3": None})
    h = auto_daily.append_history(d, {"v2": dict(BOOK, equity=10020.0), "v3": BOOK})
    assert len(h) == 1 and h[0]["v2"] == 10020.0 and h[0]["v3"] == 10012.5


def test_summary_flags_errors_and_halts():
    s = auto_daily.summary_line({"v2": dict(BOOK, halted="max drawdown"), "v3": BOOK}, None, ["v2 보수형 실행 실패"])
    assert s.startswith("오류:") and "정지됨" in s and "v3.1 안정형" in s


def test_home_page_renders_with_and_without_history(tmp_path):
    d = str(tmp_path)
    res = {"finished": "2026-11-29T00:25:00Z", "errors": [], "books": {"v2": BOOK, "v3": dict(BOOK, halted="daily loss")},
           "forward": {"stock_vb_10bps": {"days": 3, "return_pct": 0.4, "hit_days": 2}}}
    build(d, res, [{"date": "2026-11-29", "v2": 10012.5, "v3": 10012.5}])
    page = open(os.path.join(d, "index.html")).read()
    assert "정지됐습니다" in page and "이틀 이상" in page and "아직 판단하기에는" in page
    build(d, res, [{"date": "2026-11-28", "v2": 10000.0, "v3": 10000.0}, {"date": "2026-11-29", "v2": 10012.5, "v3": 9990.0}])
    assert "<polyline" in open(os.path.join(d, "index.html")).read()


def test_refuses_live_mode(monkeypatch):
    monkeypatch.setenv("JEV_LIVE", "1")
    monkeypatch.setattr(sys, "argv", ["auto_daily.py", "/tmp/nowhere"])
    try:
        auto_daily.main()
    except SystemExit as e:
        assert "paper" in str(e.code)
    else:
        raise AssertionError("live mode was not refused")
