# ALTCOIN HUNTER

Crypto research scanner with a strictly simulated paper portfolio. No live exchange credentials, wallet access, trade execution, or swap functionality.

## Current implementation

- Midas Kripto public asset directory is the eligibility universe; official listing/delisting notices adjust it.
- Technical candles and 24h turnover are Binance public USDT market-data proxies, not Midas execution prices. Only matching, sufficiently liquid Midas symbols are evaluated.
- Solana new-pool discovery through GeckoTerminal is kept separate from Midas-tradable candidates.
- NEW, BREAKOUT, TREND and RECOVERY hunter evaluations.
- Opportunity, market risk, provider-derived security score, confidence, reasons and warnings are separate fields.
- Technical indicators use closed 1-hour candles only; BTC EMA50/EMA200 regime and relative strength adjust the technical score.
- Security is displayed as CHECKED only when a valid provider score exists; otherwise NOT ASSESSED / CHECK INCOMPLETE. Missing data is not scored as safe.
- RugCheck is used for Solana NEW candidate security checks. Midas assets currently lack a verified chain/contract mapping, so contract-level security cannot honestly be claimed for them.
- GitHub Actions attempts scans and Pages publication every 15 minutes; GitHub may delay scheduled jobs.
- Mobile-first dashboard with source diagnostics and paper portfolio monitoring.\n- Paper engine: long-only, max two positions, 0.5% equity risk per trade, 3% daily loss lock, ATR-based stop (3%-8%), 2R target, 0.1% fee and 0.1% slippage per side.\n- Paper entries require opportunity >=75, confidence >=65, risk <=35, a technical hunter signal, and a valid ATR estimate. NEW DEX pools are excluded.\n- Paper positions use Binance reference prices for Midas-listed symbols. These are not Midas quotes, executable fills, or evidence that Midas Kripto exposes a trading API.

## Historical Solana DEX backtest

- `scanner.backtest` downloads hourly OHLCV candles from GeckoTerminal for the current top Solana pools (liquidity >= $100k and 24h volume >= $50k), up to 1,000 candles per pool.
- A closed-candle breakout baseline requires close above the previous 20-hour high, close > EMA20 > EMA50, and volume >= 1.5x the prior 20-hour average.
- The simulation includes 0.1% fee and 0.1% slippage per side, 0.5% equity risk, ATR stop, 2R target and a 168-hour time exit.
- Results are published to `web/backtest.json`. This is a current-pool sample, not a point-in-time historical universe; it has survivorship/selection bias. Each pool is simulated with its own $1,000 account, so aggregate PnL is not a shared-portfolio return.

## Known limitations

- GoPlus Solana security endpoint exists but requires authorization; no credentials are configured in this repository, so it is not falsely presented as an active source.
- RugCheck is one third-party signal, not an audit or safety guarantee. Cached-report misses fall back to the normal summary endpoint. If RugCheck still has no report, Solana finalized RPC checks mint/freeze authority and labels the result `BASIC_CHECKED`; this is not a full audit and does not inspect holder concentration, liquidity locks, honeypot behavior or all Token-2022 extensions. If both sources fail, the result remains unassessed.
- Forward signal observations are persisted in `web/history.json` and summarized at 1h/4h/24h/72h by Hunter. This is live paper observation, not a historical backtest; returns exclude fees, spread, slippage and execution constraints.
- Midas assets without matching Binance USDT candles or above-threshold volume are not technically evaluated.
- Midas's public directory does not establish order availability or execution price; confirm those in the Midas app.
- Paper trades are simulations with assumed fees/slippage and do not prove live execution quality. Midas-listed symbols currently use Binance price proxies.\n- Live trading is deliberately disabled. The separate midas.exchange API documentation is not assumed to belong to the Turkish Midas Kripto service; no live connector is enabled.\n- Signals are research candidates, not buy/sell instructions.

## Run locally

Python 3.11+
```bash
pip install -r requirements.txt
pytest -q
python -m scanner.main
```

The scanner writes `web/latest.json`. Never add API secrets or wallet private keys to the repository.
