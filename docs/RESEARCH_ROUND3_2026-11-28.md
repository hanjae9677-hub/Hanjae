# Research round 3: every method to make money (2026-11-28)

Protocol: rules fixed before looking; a method passes only if it also earns on a period
not used to design it (older years, the other venue, or a third funding year). All
results net of costs, on capital. Paper only.

## Passed
| Source | Evidence | 2-yr annual (capital) | Max DD |
|---|---|---|---|
| A funding carry (spot long + perp short, top 10) | 3 periods positive: +26.1% (2023-05→24-11), +13.9%, +8.8%/yr; maker perp leg +26.4/+14.4/+9.5 | +10.4% | 0.2% |
| B HL↔dYdX funding spread, BTC/ETH/SOL only, maker | 3 periods: +2.1 / +2.0 / +5.8%/yr (taker +0.4 / +0.9 / +4.4) | +4.0% | 0.5% |
| C TSMOM, 20% vol target | 2021–26: +72, −8, +12, +18, +29, +24% | +30.5% | 22.5% |
| D BAB on majors (beta-neutral) | 2021–26: +9, +39, +17, +84, +19, −19%; robust to 2x costs | +7.6% | 27.7% |
| H Hyperliquid HLP vault | 2023 (May→) +19.6, 2024 +79.1, 2025 +19.0, 2026 +9.7% | +16.4% | 0.8% |

Correction during the round: a live order-book check showed dYdX books for every overlapping
coin except BTC/ETH/SOL have 22–282 bps spreads and almost no depth, so the earlier 16-coin
spread results (+9.9 / +6.6%/yr) were not tradable and were dropped.

Correlations near zero. Current-system mixes (2024-11 → 2026-11, on capital):
- v3.1 stable (40% H, 20% B, 15% C, 5% D, 20% cash): +12.4%/yr, max DD 3.3% (y1 +16.8, y2 +8.1)
- v3.1 balanced (40% H, 15% B, 30% C, 5% D, 10% cash): +17.0%/yr, max DD 7.0% (y1 +22.5, y2 +11.8)
- HLP alone: +16.4%/yr, max DD 0.8% (single-venue risk)
v3.1 weights were set after seeing B's weakness (risk choice, not an optimum).

## Failed (asked-for ideas in bold)
- **Loss-period bans** on TSMOM (own 60/20-day momentum, 10% drawdown stop, BTC 200-day
  regime, vol regime) and on the funding strategies: none beat the plain rule in both windows.
- **Reversal**: reverse after losses (60/20 days), 1d/7d reversal → momentum, pairs mean
  reversion → continuation, reversed indicator model: lost in 2024–26 or decayed.
- HL funding cross-section (long low / short high funding): −23% then +37%.
- TSMOM lookback ensemble, low-vol, vol breakout, BTC 200-day trend, weekday and 2h-slot effects.
- Earlier rounds: indicator ML, 10 entry signals × 2h/15m/5m, parameter searches, XS momentum,
  cross-venue price arbitrage (see INDICATOR_RESEARCH_*, WALK_FORWARD_*).

## Running
- paper-v2 (conservative, taker costs) and paper-v3 (v3.1 stable mix) books, both with the
  spread limited to BTC/ETH/SOL,
  stepped daily at 00:23 UTC by a scheduled task; status pages under paper*/report.html.
