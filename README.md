# jev-trader

An autonomous crypto trading agent: **paper mode only**. Jev (TypeSafe) gives a typed judgment on each tick. Code owns every gate, size and limit. Claude reviews escalations and drafts nightly schema changes for operator approval.

> Not financial advice. There is no demonstrated edge yet. The system is designed to measure whether one exists before risking money.

## Quick start
```bash
pip install anthropic            # only needed for the deep-review worker
export PYTHONPATH=src
python3 -m pytest -q             # 44 tests

# Paper trade on live Hyperliquid data (stub model if no Jev key)
python3 -m jevtrader.runner --interval 60
export TYPESAFE_API_KEY=...      # switches the runner to real Jev (jev-1.14.0)

# Deep review of escalations (Claude), and the nightly calibration report
export ANTHROPIC_API_KEY=...
python3 -m jevtrader.review.deep
python3 -m jevtrader.review.nightly var/decisions.jsonl var/review/$(date -u +%F)

# Record a tape and replay it through the live code path
python3 -m jevtrader.backtest record BTC,HYPE var/tape.jsonl --minutes 60
python3 -m jevtrader.backtest replay var/tape.jsonl --out var/bt

# Live dashboard (positions, P&L, decisions, kill-switch button)
python3 -m jevtrader.dashboard --var var --port 8787   # open http://127.0.0.1:8787

# Emergency stop: positions are flattened, new entries are blocked
touch var/KILL
```

## Order of authority on every tick
1. Hard limits and kill switch (`risk.py`): max drawdown 15%, daily loss 3%, per-symbol 10%, gross 30%, order size, spread, stale data, rate limit.
2. Code overlays: event blackouts (`calendar_gate.py`) and deep-review pauses.
3. Policy gates (`policy.py`): setup_quality ≥ 2, direction probability > 0.80, risk_state safe, no toxic flow. Size is quarter-Kelly on a **calibrated** win probability, after costs.
4. Jev's answer: judgment input only.

See `docs/BUILD_PLAN.md` for phases and status, and `research/regime-and-setups.md` for the market research.

## Conservative v2 paper run

Forward paper test of strategy v2 (docs/STRATEGY_V2.md) on live prices and funding, no
real orders: 40% cash, 40% Hyperliquid/dYdX funding spread, 20% TSMOM, 3-day split
entries, 5% drawdown stop. One step per day:

    PYTHONPATH=src python3 scripts/paper_v2_step.py var/paper
    python3 scripts/build_paper_report.py var/paper var/paper/report.html

On a server: install ops/jevtrader-paper-v2.{service,timer} (daily 00:23 UTC). The book
started on 2026-11-28 is kept on the `paper-v2` branch (paper/); copy paper/state.json
and paper/backtest.json to var/paper/ to continue it.
