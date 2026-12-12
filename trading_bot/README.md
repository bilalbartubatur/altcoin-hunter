# Hybrid LONG/SHORT paper engine (BTC / ETH / SOL)

This is a research and paper-trading system. It does **not** place real orders.

## Strategy components

The current version combines established strategy concepts rather than importing an unverified black-box strategy:

- **Turtle / Donchian-style breakout:** 20-bar channel breakouts, directionally filtered.
- **Trend following:** 4h EMA50/EMA200 regime with 1h EMA20/EMA50 execution alignment.
- **Pullback continuation:** EMA20 retest and reclaim/rejection in the established 4h regime.
- **Wilder indicators:** Wilder ATR, RSI and ADX calculations for volatility, momentum and trend strength.
- **Risk management:** risk-based quantity, ATR stop, 2.5R target, fee/slippage assumptions, maximum two concurrent positions.
- **Universe:** BTC, ETH and SOL USDT perpetual swaps only.

LONG and SHORT are both enabled. Breakout and pullback entries are separately identified in each trade's signal reasons.

## Research and backtesting

The historical test downloads up to 730 days of 1h and 4h OKX public OHLCV. It uses next-hour-open entries, stop-first handling when both stop and target are touched in one candle, 5 bps fee and 5 bps slippage per side, and a flat adverse funding proxy. The funding proxy is not historical funding data.

The 4h trend filter needs 200 completed 4h candles plus warmup. Signal evaluation starts only after sufficient history is available. The current three-symbol universe is deliberately narrow and still has survivorship bias.

A positive in-sample result is not sufficient. Before live consideration, require:
1. Separate in-sample and untouched out-of-sample periods.
2. Walk-forward testing without selecting parameters on the final test period.
3. Separate LONG and SHORT profitability after costs.
4. Positive expectancy across more than one market regime.
5. Mark-to-market drawdown and liquidation/margin modeling.
6. Continuous paper forward testing and exchange-specific execution checks.

## Run paper mode

Python 3.11+:
```bash
pip install -r requirements.txt
cp trading_bot/.env.example .env
python -m trading_bot.run
```

Set `EXCHANGE=okx` or `EXCHANGE=binance`. The process polls every 15 minutes by default and writes `web/paper_bot.json`.

## Safety and limitations

- Public market data only; no API key is read and no private endpoint or order method is called.
- Live orders are disabled. This is not production-ready live execution.
- Funding is an adverse flat proxy, not historical exchange funding. No liquidation/margin simulation or exchange-side protective orders exist.
- The backtest uses a fixed BTC/ETH/SOL universe, so it is not free of survivorship or selection bias.
- Candle-level stop/target collisions use conservative stop-first handling.
- Paper state is written to disk but restart recovery is not yet implemented.
- A successful backtest does not guarantee future profitability. Do not enable real orders based on one backtest.
