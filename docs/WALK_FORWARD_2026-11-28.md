# Walk-forward test, 2026-11-28

Script: `scripts/walk_forward.py` · data: Hyperliquid + dYdX 1h candles, 2026-05-30 → 2026-11-28
Model: rule-based stand-in for Jev (not Jev). Calibrator fitted only from in-sample outcomes.

- In-sample (tuning): 2026-05-30 → 2026-09-29
- Out-of-sample (one run, no tuning): 2026-09-29 → 2026-11-28
- Grid: signal direction (momentum / contrarian) × entry prob (0.80 / 0.90) × bracket
  (2%/1.5R, 3%/2R, 1.5%/2R) × max hold (4 / 12 / 24 h) = 36 configs, 5 asset classes

| | In-sample P&L (5 classes) | Out-of-sample P&L |
|---|---|---|
| Best IS config (contrarian, 1.5% stop, 2R, 24h) | +$1,155 | **−$990** |
| Best IS config per class | — | **−$1,246** |
| Current settings + IS-learned calibrator | $0 (no trades) | **$0 (no trades)** |

7 of 36 configs were positive in-sample, and the best one lost out-of-sample: the
in-sample gains were fitting noise. Learned win probabilities for a 2R bracket were
0.33–0.39 (no-edge level is 0.33), below the cost-adjusted breakeven, so the current
settings correctly refuse to trade. Decision: no strategy setting is changed on this
evidence; profitability needs a model with measured edge (Jev, calibrated nightly).

## 1-year rerun (2h bars)

Data: 2025-11-28 → 2026-11-28. Some xyz markets start later (gold Dec–Jan, S&P 500 Mar,
Korea Feb–Apr), so those classes cover less than a year.

- In-sample: 2025-11-28 → 2026-07-30 · Out-of-sample: 2026-07-30 → 2026-11-28 · same 36-config grid

| | In-sample P&L | Out-of-sample P&L |
|---|---|---|
| Best IS config (contrarian, 3% stop, 2R, 24h) | +$1,020 | **−$831** |
| Best IS config per class | — | **−$1,428** |
| Current settings + IS-learned calibrator | $0 (no trades) | **$0 (no trades)** |

9 of 36 configs were positive in-sample; the best lost out-of-sample, as in the 6-month
test. Learned 2R win probabilities: 0.32–0.40 (no-edge 0.33). Settings unchanged.
