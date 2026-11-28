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
│   ├── calendar_gate.py   # event blackouts (FOMC, unlocks), hard rule
│   ├── backtest.py        # record Hyperliquid tape / replay via Agent.tick
│   ├── runner.py          # 24/7 paper runner, heartbeat, day rollover
│   ├── dashboard.py/.html # live dashboard + kill-switch button
│   ├── venues/hyperliquid.py  # public market data (no order routing)
│   └── review/            # nightly.py (calibration) + deep.py (Claude escalations)
├── ops/                   # systemd units, nightly timer, healthcheck, env example
├── tests/                 # 44 tests, all passing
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
| # | Item | Status |
|---|---|---|
| 1 | Jev wire format verified against docs.typesafe.ai (`POST /v1/systemone`, choice/score/noul) | **Done.** `jev_client.py`, fixture test in `tests/test_integrations.py`. Model pinned to `jev-1.14.0` |
| 2 | Exchange adapter: Hyperliquid public market data | **Done** (`venues/hyperliquid.py`). Order routing is **not** built: it needs EIP-712 wallet signing and is a separate gated phase |
| 3 | Event calendar gate, enforced in code | **Done** (`calendar_gate.py`, `research/events.json`: FOMC Dec 9). Unlock events still to be added from Tokenomist |
| 4 | Record and replay through the live `Agent.tick` | **Done** (`backtest.py record/replay`) |
| 5 | Deep-review worker (Claude, structured output, fails safe to hold) | **Done** (`review/deep.py`). Needs `ANTHROPIC_API_KEY` to give real verdicts |
| 6 | Supervision: systemd units, nightly timer, heartbeat, healthcheck | **Done** (`ops/`) |
| 6b | Live dashboard with kill-switch button (`dashboard.py`, localhost by default, token required off-host) | **Done** |
| 6c | Target-position sizing (no pyramiding, clean flips) and drift trim back to the position cap | **Done** (found in the demo run) |
| 7 | Live order routing + exchange-side stop orders | Not started: requires an operator decision and a funded wallet |

## Phase 4: Test-first build. Gate: tests green, no limit reachable by the model
- 44 tests passing: `PYTHONPATH=src python3 -m pytest -q`.
- Coverage: causality and token budget; every policy gate and the quarter-Kelly math; hard limits and the latched kill switch; flatten-on-kill in the loop; calendar blackout; deep-review pause and fail-safe; Jev reply parsing and rejection; Hyperliquid parsers; replay through the live path; nightly report.
- Live smoke test (2026-11-28): 4 minutes on real Hyperliquid BTC and HYPE data with the stub model. 30 ticks, 0 errors, 0 trades (correct: the calibrator has no evidence yet), 10 escalations, all resolved to hold.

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
