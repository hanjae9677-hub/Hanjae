# Strategy v2 (2026-11-28)

## Why the redesign
- Direction prediction has no edge even before costs: the 28-indicator model made about
  −5 bps per trade gross; 30 signal × timeframe combinations had ~0 excess return over the
  market. Cheaper execution cannot turn that positive. (docs/INDICATOR_RESEARCH_*.md)
- Three sources survived an unseen year: funding carry, cross-venue funding spread, daily
  time-series momentum. Their returns are nearly uncorrelated (carry vs trend −0.01, spread
  vs trend 0.03), so they belong in one portfolio, sized on capital, not judged one by one
  on notional.

## Engines
| Engine | Rule | Capital per unit notional | Runs on current system |
|---|---|---|---|
| A carry | long spot + short perp, top-10 trailing-7d funding, weekly | 1.2 | no (needs a spot venue) |
| B spread | short perp where funding is higher, long on the other venue, top 5, weekly | 0.667 (3x per leg) | yes (Hyperliquid + dYdX) |
| C trend | 28-day sign, 0.4/vol sizing, book vol target 20%, weekly (`src/jevtrader/tsmom.py`) | 1 | yes |

## Results on capital, 2024-11-28 → 2026-11-28 (`scripts/portfolio_v2.py`)
| Profile | A/B/C capital | Annual | Max DD | Worst month | Year 1 | Year 2 |
|---|---|---|---|---|---|---|
| Conservative | 55/30/15 | +11.9% | 1.9% | −0.8% | +14.6% | +9.4% |
| Balanced | 35/25/40 | +17.5% | 8.3% | −3.9% | +20.3% | +14.8% |
| Aggressive | 20/20/60 (C ×1.5) | +31.5% | 19.5% | −9.7% | +35.5% | +27.7% |
| Current system only | 0/50/50 | +18.4% | 10.9% | −5.1% | +21.5% | +15.5% |

Year 1 was never used to choose rules. Trend had weaker years outside this window (2022 −8.3%,
2023 +12.2% at the 20% vol target); funding data before 2024-11 was not tested.

## Required changes before running it
1. Risk layer: replace the single 30% gross cap with per-engine limits (B is long and short
   the same coin, so its gross is large while net is ~0). Keep the 15% portfolio drawdown stop.
   Operator decision.
2. B engine: hourly funding from both venues, weekly paired orders, one-leg-filled and margin
   monitoring. 3. C engine: weekly TSMOM orders. 4. 4–8 weeks paper, compare fills and funding
   received with the backtest. 5. Live only with separate approval and wallet signing.
