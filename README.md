# ALTCOIN HUNTER

Centralized-exchange crypto research scanner with a strictly simulated paper portfolio. Solana DEX tokens and on-chain swaps are out of scope. The research scanner remains paper-only. A separate experimental hybrid LONG/SHORT perpetual paper engine is in `trading_bot/`; it uses public market data only and does not place real orders.

## Current implementation

- Midas Kripto public asset directory is the eligibility universe; official listing/delisting notices adjust it.
- Technical candles and 24h turnover are Binance public USDT market-data proxies, not Midas execution prices. Only matching, sufficiently liquid Midas symbols are evaluated.
- BREAKOUT, TREND and RECOVERY hunter evaluations; Solana DEX / NEW-token discovery is disabled.
- Opportunity, market risk, provider-derived security score, confidence, reasons and warnings are separate fields.
- Technical indicators use closed 1-hour candles only; BTC EMA50/EMA200 regime and relative strength adjust the technical score.
- Security is displayed as CHECKED only when a valid provider score exists; otherwise NOT ASSESSED / CHECK INCOMPLETE. Missing data is not scored as safe.
- GitHub Actions attempts scans and Pages publication every 15 minutes; GitHub may delay scheduled jobs.
- Mobile-first dashboard with source diagnostics and paper portfolio monitoring. 
- Paper engine: long-only, max two positions, 0.5% equity risk per trade, 3% daily loss lock, ATR-based stop (3%-8%), 2R target, 0.1% fee and 0.1% slippage per side.\n- Paper entries require opportunity >=75, confidence >=65, risk <=35, a technical hunter signal, and a valid ATR estimate.\n- Paper positions use Binance reference prices for Midas-listed symbols. These are not Midas quotes, executable fills, or evidence that Midas Kripto exposes a trading API.

## Known limitations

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
