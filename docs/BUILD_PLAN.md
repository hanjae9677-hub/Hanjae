# Build plan: six phases, each with an operator approval gate

**About AgenKit:** the spec asks for this to be built with AgenKit (agenkit.xyz). I could not verify that it exists. The domain does not resolve from this environment, and a web search found no trace of it. I did **not** install any third-party harness into Claude Code. The phases below follow the shape the spec describes (spec, architecture, plan, test-first build, review, ship), and each one ends with an explicit gate. If you vet AgenKit and want it, point it at this file. Nothing here depends on it.

```
jev-trader/
├── pyproject.toml
├── src/jevtrader/
│   ├── config.py          # hard limits, gates, cost model (code-owned)
│   ├── state_engine.py    # order book -> causal numeric snapshot (<400 tokens)
│   ├── jev_client.py      # typed schema, Decision, HTTP adapter, test stub
│   ├── calibration.py     # raw Jev prob -> empirical win prob (no-edge prior)
│   ├── policy.py          # gates, escalation routing, quarter-Kelly sizing
│   ├── risk.py            # kill switch + pre-order hard checks (model-proof)
│   ├── escalation.py      # deep-review queue; can only narrow behaviour
│   ├── execution.py       # paper broker; live needs env flag + approval file
│   ├── loop.py            # tick: snapshot -> Jev -> policy -> risk -> fill -> log
│   └── review/nightly.py  # Brier, reliability, misses, slippage, proposal
├── tests/                 # 29 tests, all passing
├── research/regime-and-setups.md
├── research/schemas/*.json  # one compiled Jev schema per candidate
└── docs/BUILD_PLAN.md
```

## Phase 1: Spec. Gate: operator signs the limits
- Deliverables: `src/jevtrader/config.py` (limit values) and `research/regime-and-setups.md`.
- The operator must explicitly choose: venue(s), symbols, max capital, the 15% max drawdown, daily loss limit (default 3%), per-symbol cap (10%), and gross cap (30%).
- **Status:** drafted. Waiting for you.

## Phase 2: Architecture. Gate: authority ordering reviewed
- Brain/reflex split: Jev returns a typed judgment. `policy.py` decides. `risk.py` can veto anything. A Decision never reaches `risk.py`.
- The escalation path is asynchronous. The loop holds or reduces while waiting and never adds risk because of an escalation.
- **Status:** done (see module docstrings).

## Phase 3: Plan. Gate: backlog approved
Ordered backlog of what is still missing:
1. Verify the Jev wire format against docs.typesafe.ai. Fix `_to_request`/`_from_response` and record a fixture response in `tests/fixtures/jev_response.json`.
2. Exchange adapter (`src/jevtrader/venues/<venue>.py`): websocket book and trades, REST orders, reduce-only, and server-side stop orders as a second line of defence.
3. Event calendar gate (`src/jevtrader/calendar_gate.py`) for FOMC and unlock windows (C4, C5).
4. Backtest harness on recorded L2 data (`src/jevtrader/backtest.py`), reusing `Agent.tick` so replay matches live.
5. Deep-review worker (`src/jevtrader/review/deep.py`) that reads `var/escalations.jsonl`, calls the Claude Messages API, and writes `hold|reduce|pause_symbol|resume`.
6. Process supervision: systemd unit or container healthcheck, heartbeat, and alerting on kill-switch trips.

## Phase 4: Test-first build. Gate: tests green, no limit reachable by the model
- Done: `tests/test_state_engine.py` (causality, crossed books, token budget), `tests/test_policy.py` (every gate, strict 0.80, quarter-Kelly math, costs killing the edge, no size without calibration evidence), `tests/test_risk.py` (caps, latched kill, reduce-only under kill, manual kill file, rate limit), `tests/test_loop_and_review.py` (600-tick simulation stays within caps, a model exception leads to hold, nightly report, live off by default).
- Run: `cd jev-trader && python3 -m pytest -q`

## Phase 5: Review. Gate: second reviewer signs off
- Checklist: grep for any limit read from model output (there must be none); confirm `Decision.validate()` runs before policy; confirm all timestamps follow `event_ts <= as_of` and `recv_ts <= as_of`; confirm costs are counted in Kelly; confirm the kill switch latches.

## Phase 6: Ship. Gate: staged rollout
1. **Paper, 2+ weeks**, on live data with the real Jev endpoint. The nightly review runs, but its proposals are not applied automatically.
2. **Live, tiny size** (≤1% of intended capital), only after the calibrator has ≥50 resolved trades in the bins it trades and Brier beats 0.25 by a margin. `JEV_LIVE=1` plus a signed approval file named by `JEV_LIVE_APPROVAL`.
3. Scale up only on measured net-of-cost performance, never on a backtest.

## Overnight loop (runs every night, ships nothing on its own)
```
00:05 UTC  python -m jevtrader.review.nightly var/decisions.jsonl var/review/$(date +%F)
           -> report.json: Brier, reliability bins, missed trades by gate, measured slippage
           -> calibrator.proposed.json
           -> proposal: schema prompt edits, slippage update, pause recommendations
00:20 UTC  deep model reads report.json + escalations, drafts schema v(n+1) under research/schemas/
00:40 UTC  pytest + replay of the day's tape against v(n+1); diff of actions vs v(n)
           -> operator approval -> swap the calibrator/schema file; limits are NEVER auto-edited
```
The loop improves the parts the model touches: the prompts, and the calibration map trained on outcomes. It cannot change the hard limits.
