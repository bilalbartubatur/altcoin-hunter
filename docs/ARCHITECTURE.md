# Architecture

## Runtime flow

1. GitHub Actions installs Python dependencies and runs the unit test suite.
2. Midas Kripto's public asset directory and listing/delisting notices define the primary eligible symbol universe.
3. Binance public USDT market-data endpoints provide a candle/volume proxy for the Midas-listed symbols that have a matching Binance pair and pass the liquidity threshold. These are not Midas execution prices.
4. GeckoTerminal provides newly created Solana pools and included base-token metadata; these remain a separate DEX discovery universe.
5. RugCheck summary reports are requested for Solana NEW candidates. Missing or failed reports remain UNKNOWN.
6. NEW evaluates DEX pool age, liquidity, turnover, and available security findings.
7. BREAKOUT, TREND, and RECOVERY evaluate Binance 1-hour proxy candles for the Midas universe.
8. The scan serializes a timestamped `web/latest.json` and deploys the dashboard to GitHub Pages.

## Hunter definitions

- NEW: recent Solana DEX pools, with liquidity/volume context and RugCheck report; not necessarily purchasable on Midas.
- Midas tradable universe: sourced from Midas's official public asset directory and listing/delisting notices; technical data coverage is limited to matching Binance USDT pairs above the volume threshold.
- BREAKOUT: prior 20-candle resistance, relative volume, RSI, ADX and taker-buy share.
- TREND: EMA20/50/100 alignment, ADX, actual candle swing higher-high/higher-low structure and 20-candle BTC-relative performance.
- RECOVERY: EMA20 reclaim, RSI/momentum recovery and proximity to recent swing lows.

## Data integrity and safety

1. Solana assets are keyed by mint address; Midas-listed assets by symbol with Binance proxy candles.
2. Missing security data is UNKNOWN, never a clean security approval.
3. RugCheck normalized risk is inverted only for the displayed security score; a reported normalized risk of 90 or above vetoes the signal.
4. Vetoed signals rank below non-vetoed candidates.
5. Any source or candle-fetch errors make the scan status PARTIAL.
6. No exchange credentials, wallet connection, order placement or swap execution exists.

## Confirmed validation

- A GitHub Actions run successfully fetched 100 assets from Binance and GeckoTerminal and produced 260 signals.
- Binance public market data and GeckoTerminal returned successfully in that run.
- RugCheck returned successfully for the DEX candidates in a subsequent scanner run.
- Unit tests are executed before each scheduled/manual scan; see the latest Actions run for the exact count and result.

## Remaining work

- Durable historical scan storage and forward outcome tracking at 1h/4h/24h/72h.
- More extensive recorded-fixture, rate-limit, timeout, malformed-payload and regression tests.
- Solana DEX candle-based technical evaluation and verified cross-market token identity.
- More extensive false-breakout validation and cross-market relative-strength research.
- Long-running reliability observation. A successful individual run is not proof of continuous production reliability.
