# Market regime and candidate setups — as of 2026-11-28

Each claim below is tagged with how sure I am of it:
- **[SRC]**: stated by a cited source. The figure is the source's, not mine.
- **[CONFLICT]**: sources disagree. A range is shown.
- **[EST]**: my estimate or inference.
- **[SPEC]**: speculation. No data behind it yet.
- **[TO VERIFY]**: needed before anything trades, and not checked in this session.

**Update (same day):** after the session's network was widened, primary exchange data was pulled directly from the Hyperliquid public API (section 1b). Those figures supersede the snippet-based ones where they overlap.

Limits of the first pass: the sandbox could not reach primary dashboards (DefiLlama, Tokenomist, Glassnode, CME FedWatch, the TypeSafe docs). Everything here comes from web-search snippets of news and price pages dated around 2026-11-27/28. I did not invent any metric. Wherever a metric is missing, it is marked [TO VERIFY].

## 1. Regime: risk-off, late-stage deleveraging (crisis-adjacent, not crisis)

| Signal | Reading | Tag | Source |
|---|---|---|---|
| BTC price | ~$59.2k–$61.6k on Nov 27–28, down ~26% from October | [CONFLICT] small spread | [CoinGecko](https://www.coingecko.com/en/coins/bitcoin), [Coinglass](https://www.coinglass.com/currencies/BTC), [crypto.news](https://crypto.news/bitcoin-monthly-price-etf-outflows-november-2026/) |
| BTC ATH | ~$126.2k, so price is ~53% below it | [SRC] | Coinglass |
| BTC dominance | ~58–58.5%; total market cap ~$2.05T | [SRC] | [CoinMarketCap](https://coinmarketcap.com/), [Blockchain.com](https://www.blockchain.com/explorer/prices) |
| Spot BTC ETF flows | November net outflows $4.7B–$5.8B, reported as a record, led by IBIT | [CONFLICT] | [crypto.news](https://crypto.news/bitcoin-monthly-price-etf-outflows-november-2026/), [altcoinbuzz](https://www.altcoinbuzz.io/bitcoin-leverage-falls-to-29-3b-as-etf-outflows-hit-4-34b), [SoSoValue](https://sosovalue.com/assets/etf/us-btc-spot) |
| Open interest | $29.3B, down 12% in the week to Nov 23 and the lowest since March (Glassnode via press), vs $40.45B on Coinglass | [CONFLICT] different scopes | altcoinbuzz, [Coinglass futures](https://www.coinglass.com/currencies/BTC/futures) |
| Funding | Low and positive (~0.008%/8h); negative earlier in November | [SRC] | [tokenpost](https://tokenpost.com/news/investing/64138), crypto.news |
| Sentiment | Fear & Greed 11 (extreme fear) | [SRC] | Coinglass |
| Stablecoin liquidity | Stables ~84% of 24h volume. Total supply trend: [TO VERIFY] on DefiLlama | [SRC]/[TO VERIFY] | Blockchain.com |
| ETH | ETH ~$1,639, so ETH/BTC ≈ **0.0278** (resolves the 0.026–0.032 conflict; see 1b) | [SRC: Hyperliquid API] | section 1b |
| Macro | FOMC Dec 8–9. One source reports a hold at 3.75–4.00% on Oct 28 with hike dissents; an older source conflicts | [CONFLICT] | [edgeX news](https://pro.edgex.exchange/en-US/news/article/fed-holds-rates-bitcoin-december-fomc), [Cointelegraph](https://cointelegraph.com/news/fed-divided-2026-outlook-means-bitcoin-and-crypto) |

## 1b. Primary data: Hyperliquid public API, 2026-11-28 13:44 UTC

Pulled with `POST https://api.hyperliquid.xyz/info` (`metaAndAssetCtxs`, `l2Book`). These are Hyperliquid perp figures only, not market-wide.

| Coin | Mark px | Funding (per interval, as reported) | Open interest | 24h notional volume |
|---|---|---|---|---|
| BTC | $58,993 | −0.00085% | 36,421 BTC (≈$2.15B) [EST: OI × mark] | $2.81B |
| ETH | $1,638.8 | +0.00125% | 621,189 ETH (≈$1.02B) [EST] | $0.74B |
| HYPE | $62.42 | +0.00091% | 18.48M HYPE (≈$1.15B) [EST] | $0.43B |

- ETH/BTC = 1,638.8 / 58,993 ≈ **0.0278** [EST, from primary prices]. That is below every snippet source, so the ETH weakness in C3 is real, and also already very extended.
- BTC funding on Hyperliquid is slightly **negative** and every perp shows a negative premium. That is consistent with shorts paying or a neutral book, not crowded longs.
- HYPE at ~$62 sits near the "record high" levels that press reported earlier in 2026, while BTC is ~53% below its ATH. That is strong relative strength, and it **raises** the priced-in risk for C2.
- BTC book at 13:44 UTC: top of book $59,086 bid with a ~0.17 bps spread. Liquidity is fine for small size.

**Read [EST]:** institutions are distributing (ETF outflows) while derivatives leverage has mostly cleared already (OI down, funding near flat). That mix usually means very volatile, two-sided chop rather than a clean trend. Fat-tailed downside stays live into a possibly hawkish FOMC. **Live implication:** default `regime` priors toward `high_vol`. Keep size small, because Kelly inputs are the least reliable in this regime. Expect frequent escalations, and accept them.

## 2. Candidate setups (not finalists)

I am deliberately not calling these "finalists". A finalist requires verified supply, unlock, revenue, TVL, user and holder data, and I could only partly verify two of the five. The compiled schemas are in `research/schemas/*.json`. They run in **paper mode only** until every [TO VERIFY] is cleared.

### C1. BTC capitulation mean reversion (long, tactical)
- **Thesis:** leverage flushed out (OI at a multi-month low [SRC]), funding is neutral [SRC], and sentiment is at an extreme [SRC]. Forced sellers are mostly gone, so downside moves should increasingly get absorbed. [EST]
- **Catalysts:** *Confirmed:* FOMC Dec 8–9 (a volatility event in either direction). *Speculative:* ETF flows turning positive. [SPEC]
- **Value accrual:** not applicable (monetary asset). The edge is positioning, not fundamentals.
- **Bear case:** the ETF selling is structural (allocators de-risking), not forced, and it can continue whatever leverage does. A hawkish FOMC, with a hike priced at a meaningful probability [CONFLICT], reprices all duration-like risk. "Extreme fear" readings can persist for weeks. Low OI also means less fuel for a short squeeze.
- **Invalidation:** a new low that comes with **rising** OI and **negative** funding, which means new shorts are pressing and this is not a liquidation. Weekly ETF outflows re-accelerating past the November pace also invalidates it.
- **Priced in?** Partly. Fear 11 is consensus. The contrarian trade is crowded at the narrative level, though not yet in positioning.

### C2. HYPE buyback flow (long, conditional on volume)
- **Primary check (1b):** price ≈ $62.4, 24h Hyperliquid volume ≈ $0.43B on HYPE and $2.81B on BTC. Holding near highs during a market-wide drawdown means a lot of good news is already in the price.
- **Thesis:** ~99% of trading fees go into open-market HYPE buybacks [SRC: [crypto.news](https://crypto.news/why-hype-is-different-inside-hyperliquids-buyback/)]. Q2 2026 revenue was $169M, with $141M directed to buybacks [SRC]. Cumulative buybacks are reported at $1.16B–$1.3B [CONFLICT]. Value demonstrably accrues to the token.
- **Bear case:** buybacks scale with volume, so they shrink in a bear market. They already fell ~40% from Q3 2025 to Q1 2026 [SRC: [KuCoin](https://www.kucoin.com/news/flash/hyperliquid-records-283m-crypto-buyback-largest-since-january-2026)]. Monthly unlocks of ~9.9M HYPE reportedly **exceed** buybacks [SRC], which means net supply is inflationary. Also: concentration of perp-DEX market share, regulatory risk, and the fact that an insurance-fund-style buyer can stop.
- **Needed before trading:** November volume and buyback totals; current unlock schedule and insider share; FDV/revenue multiple vs. CEX equity comps. [TO VERIFY]
- **Invalidation:** two consecutive weeks of buybacks below unlock emissions while price falls. A volume share loss to competitors.
- **Organic or incentive?** Fees are organic. Part of the volume may be points or airdrop farming elsewhere in the sector. [EST]

### C3. ETH/BTC relative weakness (pair short ETH / long BTC) [SPEC]
- **Thesis:** in risk-off phases dominance rises (now ~58% [SRC]) and high-beta L1s underperform.
- **Bear case:** the trend is crowded after a long downtrend, and an ETH-specific catalyst (ETF staking flows, an upgrade) would squeeze it. The ETH/BTC level itself is unverified [CONFLICT].
- **Invalidation:** ETH/BTC makes a higher high on ETH-led spot volume.

### C4. Unlock supply-overhang shorts [SPEC]
- **Thesis:** low-float, high-FDV tokens with large December unlocks and little revenue tend to bleed into and after the unlock. [EST, a well-documented pattern but not verified for 2026]
- **Status:** the December 2026 unlock calendar is **not verified**. The searches only returned December 2025 data. Nothing trades until it is pulled from Tokenomist.
- **Bear case:** unlocks are telegraphed and often priced in. Borrow costs and squeezes on thin books are severe. Market makers often hedge ahead of time, so the overhang has already been sold.

### C5. FOMC event-risk overlay (not a trade)
- Forces `setup_quality = 0` within ±2h of the decision unless there is a clean post-event trend. This is a **code gate** as well as a prompt hint (see the build plan, phase 4 backlog). Its job is to keep the system alive.

## 3. Organic vs incentive, priced-in, and accrual summary

| | Edge type | Accrual to token | Priced in? | Survives costs? |
|---|---|---|---|---|
| C1 | Positioning | n/a | Partly | Only at 4h+ horizons. Microstructure edges on BTC are taken by HFT [EST] |
| C2 | Fundamental flow | Yes (buybacks) | Unknown [TO VERIFY multiples] | Likely at swing horizons [EST] |
| C3 | Relative beta | n/a | Mostly | Funding on two legs eats into it [EST] |
| C4 | Supply | Negative | Often yes | Borrow cost is the binding constraint |
| C5 | Risk overlay | n/a | n/a | Reduces costs |
