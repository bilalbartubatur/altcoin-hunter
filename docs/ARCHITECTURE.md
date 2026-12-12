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


## Trading engine: competitor-informed design

The hybrid paper engine is kept separate from the Midas/spot discovery scanner. It evaluates liquid USDT perpetuals on OKX/Binance public market data and does not send orders.

### What was adopted from established open-source systems

- **Freqtrade:** multi-timeframe strategy structure, explicit dry-run-first operation, fee-aware backtests, and bias/protection validation. Freqtrade documents lookahead analysis because full-dataframe indicator calculations can accidentally leak future candles; this project therefore uses closed candles and next-bar-open fills in the historical simulator. Freqtrade also provides stop-loss guards, max-drawdown locks and cooldown protections; these are validation targets for our own risk layer, not claims that all are implemented.
- **Hummingbot:** position lifecycle should be managed independently from signal generation. Its PositionExecutor uses triple barriers (stop loss, take profit and time limit), with optional trailing stops. Our current backtest has stop/target exits and conservative stop-first collision handling; time-limit and trailing-stop exits remain future work.

### Current strategy revision

- 4h EMA20/EMA50 regime alignment plus 1h EMA20/EMA50 alignment.
- ADX >= 18 to avoid weak directional conditions.
- RSI bounds to avoid chasing the most extended momentum candles.
- Entry confirmation by either a 20-bar range break with at least 1.10x relative volume, or a directional EMA20 pullback/reclaim with at least 0.90x relative volume.
- ATR-based stop distance and 3R target.
- Trade diagnostics now report aggregate, LONG/SHORT and per-symbol results.

### Validation gates before any live execution

1. All unit tests pass.
2. Corrected fee accounting reconciles trade net PnL to ending equity.
3. Compare old and revised strategy over identical data, costs and universe.
4. Split chronological data into development and untouched out-of-sample windows; do not tune on the final window.
5. Add lookahead checks and recursive-indicator stability checks.
6. Add historical funding, exchange contract/precision rules, liquidation and mark-to-market drawdown.
7. Add position persistence/reconciliation, exchange-side protective orders, time-limit exits and cooldown/drawdown protections.
8. Complete a sustained paper-forward run before any live mode is considered.

A positive backtest alone is not sufficient. The fixed current-symbol universe has survivorship bias, and a flat funding estimate is not a substitute for historical funding records.
