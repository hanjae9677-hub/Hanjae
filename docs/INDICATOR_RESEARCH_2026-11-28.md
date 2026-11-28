# Technical-indicator research, 2026-11-28

Data: `scripts/collect_bigdata.py` — Hyperliquid 2h candles + hourly funding, 1 year,
49 markets (top 40 crypto perps by volume + 9 xyz stocks/commodities), 210,988 bars.
Features: 28 causal indicators (`src/jevtrader/indicators.py`; causality checked by
recomputing on truncated data). Label: enter at bar close, 2% stop / 3% target,
intrabar resolution, 7-day horizon, net of 18 bps round-trip cost.

## 1. Walk-forward ML (`scripts/ml_walkforward.py`), monthly folds, ~8 months traded

| Strategy | Trades | Net per trade | Hit | t |
|---|---|---|---|---|
| Gradient boosting (28 indicators) | 6,220 | −23.4 bps | 39.1% | −7.6 |
| Logistic regression | 451 | −36.3 bps | 36.6% | −3.2 |
| Shuffled predictions (no information) | 11,993 | −20.4 bps | 39.5% | −9.2 |
| Always long | 27,777 | −24.1 bps | 38.8% | −16.5 |

Out-of-sample rank correlation of predicted vs realised outcome: +0.005 (long), −0.016 (short).

Unseen period (train on the HL year, trade dYdX BTC/ETH/SOL 2024-11 → 2025-11, price
features only): GBM 272 trades, −4.2 bps, t −0.28 (shuffled −24.9 bps).

## 2. Single indicators (`scripts/indicator_ic.py`)
Momentum/overbought indicators (24h return, MA distance, RSI, Bollinger %B) correlate
negatively with the next 24h return in both half-years (−0.03…−0.05, pooled).

## 3. Cross-sectional check (`scripts/xs_reversal.py`), long bottom fifth / short top fifth, daily
Only distance from the 20-bar EMA kept the same sign in both halves (IC t −2.6, −2.1);
its gross spread (+13 / +34 bps per day, t 0.6 / 1.6) is not significant and is negative
after costs (−23 / −2 bps per day). RSI was significant in one half only. The pooled
correlations in step 2 were mostly market-wide moves, not a tradable ranking.

## Conclusion
No indicator or indicator model beat costs out of sample. Nothing was integrated into
the trading system. What could change the picture: lower execution cost (maker orders),
data the price chart does not contain (order flow, liquidations, on-chain), or Jev.
