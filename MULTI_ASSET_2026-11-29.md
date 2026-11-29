# Multi-asset research, 2026-11-29

Question: beyond crypto, which assets and which investing methods hold up?
Same protocol as before: textbook rules fixed before looking, a design window and a later
window the rules never saw, costs included, failures reported.

## Long history (FRED daily, design 1990-2007, test 2008-2026)
| Method | Test ann. | Sharpe | Max DD | Verdict |
|---|---|---|---|---|
| Nasdaq 100 buy and hold | 14.5% | 0.70 | 49.6% | pass (large drawdown) |
| Nasdaq 100 + 200-day MA (cash below) | 10.7% | 0.73 | 22.0% | pass, halves the drawdown |
| 60/40 Nasdaq 100 / US 10y | 9.7% | 0.76 | 33.8% | pass |
| Risk parity (NDX, 10y, oil) | 5.5% | 0.71 | 19.6% | weak (11.2% in design) |
| Diversified trend, 16 assets | 3.1% | 0.52 | 20.5% | weak |
| FX carry, 7 currencies | -0.2% | -0.01 | 17.5% | fail |
| Oil / gas hold or trend | ~0% | ~0.2 | >90% | fail |
Calendar rules (Halloween, turn of month) and RSI(2) were positive in both windows on the
Nasdaq indices but earn less than holding. Index prices exclude dividends.

## Day trading on Hyperliquid xyz perps (about one year, halves only)
Realistic cost is ~10 bps per round trip (taker 4.5 bps x 2 + spread); 6 bps assumes one
side fills as a limit order. Earlier drafts used 6 bps as the reference; that was one side only.
| Rule | 6 bps | 10 bps | 15 bps | Verdict |
|---|---|---|---|---|
| Stock perps, volatility breakout k=0.5 (15 names) | 27.3% | 19.8% | 11.0% | forward test |
| Commodity perps, intraday momentum 12h (8 names) | 43.1% | 23.7% | 3.1% | forward test, fragile |
| Commodity perps, volatility breakout | 8.0% | 1.6% | -5.9% | fail |
| Index perps, volatility breakout | 1.5% | -4.7% | -11.9% | fail |
| Stock perps, intraday momentum | -10.9% | -23.0% | -35.9% | fail |
| US-hours-only / off-hours-only long, FX perps (all rules) | negative at 6 bps | | | fail |

Stock breakout robustness: k 0.3/0.7 positive, leave-one-out minimum 18.9%, holding the same
exposure earns 3.1% (not market drift), both halves positive, 9/13 months positive. No unseen
period exists; the same rule on crypto went from 26.6%/yr (2021-23) to -1.6%/yr (2024-26).
Commodity momentum fails when the split hour moves (8h 5.1%, 10h 20.3%, 14h 4.1%, 16h -6.3%).

Both rules are frozen as of 2026-11-29 and scored daily from 2026-11-30 by
scripts/forward_daytrade_step.py (ledger on branch paper-v3, fwd/ledger.json). No judgement
before about 60 scored days.

Scripts: collect_fred.py, collect_xyz.py, multi_asset.py, cross_asset_day.py,
cross_asset_robust.py, forward_daytrade_step.py, build_allasset_data.py.
