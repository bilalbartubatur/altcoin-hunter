# Hybrid LONG/SHORT paper engine

This module is an initial autonomous **paper-trading** engine. It does not place real orders.

## Design
- Universe: active USDT-margined perpetual markets on OKX or Binance.
- Large caps and altcoins are both included, ranked by reported quote volume.
- 4h and 1h EMA20/EMA50 alignment; ADX trend-strength filter, bounded RSI momentum, and either volume-confirmed 20-bar breakout/breakdown or EMA20 pullback/reclaim.
- LONG and SHORT paper positions, ATR stops, 3R targets, risk-based quantity, fees and slippage. Backtest reports also break down results by direction and symbol.
- Closed candles only; current forming candle is excluded.
- Default risk 0.5% equity, maximum 3 concurrent positions, 2% daily realized-loss lock.

## Run
Python 3.11+:
```bash
pip install -r requirements.txt
cp trading_bot/.env.example .env
python -m trading_bot.run
```
Set `EXCHANGE=okx` or `EXCHANGE=binance`. The process polls every 15 minutes by default and writes `web/paper_bot.json`.

## Explicit limitations
- Public market data only; no API key is read and no private endpoint or order method is called.
- This is not production-ready live execution. Funding, margin, liquidation, exchange-specific contract sizing, precision, minimum notional, partial fills, order reconciliation, persistent restart recovery and protective exchange-side orders are not implemented.
- The current persistence writes a snapshot but does not yet reload it after restart.
- Candle-level stop/target collision handling needs OHLC-aware conservative stop-first logic in a later iteration; the current mark call uses the latest closed close.
- Validate on historical out-of-sample data and continuous paper forward testing before considering live use.
