# Binance USD-M Backtest — 2026-12-12

## Scope

- Exchange: Binance USD-M perpetual futures.
- Source: official Binance Vision monthly archives (1h/4h klines and funding-rate settlements).
- Window: 2024-12-01 00:00 UTC through 2026-11-30 23:59 UTC (730 complete UTC days).
- Symbols: BTCUSDT, ETHUSDT, SOLUSDT.
- Data: 52,560 1h candles, 13,140 4h candles, 6,570 historical funding events.
- Starting equity: 10,000 USDT.
- Fees: 5 bps per side; slippage: 5 bps per side.
- Entry: next 1h open; conservative stop-first handling when stop and target touch in the same candle.
- No liquidation model or order-book fill simulation. Funding uses historical settlement rates, with position notional approximated at entry price.

## Results

| Mode | Trades | Win rate | Profit factor | End equity | Net return | Max MTM drawdown |
|---|---:|---:|---:|---:|---:|---:|
| Research (global DD lock disabled) | 565 | 31.50% | 0.7612 | 6,424.55 USDT | -35.75% | 40.71% |
| Risk-capped (12% global DD lock) | 64 | 25.00% | 0.5291 | 8,918.35 USDT | -10.82% | 12.64% |

### Research-mode out-of-sample

The final chronological 25% begins 2026-06-01 12:00 UTC and contains 155 trades:

- Net PnL: -172.00 USDT.
- Win rate: 35.48%.
- Profit factor: 0.9464.
- SHORT: 91 trades, +286.31 USDT, PF 1.1566.
- LONG: 64 trades, -458.31 USDT, PF 0.6676.

In-sample contained 410 trades, -3,403.45 USDT net PnL, and PF 0.7107. The OOS result is materially better than in-sample but remains below breakeven after modeled costs; it is not evidence of a validated edge.

### Risk-capped-mode limitation

The 12% global drawdown guard stopped new entries before the OOS window. It produced 64 trades through 2025-03-26 and zero OOS trades. This run measures the guard's effect, not full-window strategy performance.

## Decision

The current combined Trend + Range strategy is not approved for live trading. Both modes lose money overall. Research-mode OOS is near breakeven but still negative, and the long side remains materially weak. Do not disable live risk protections to improve a backtest. Further work should isolate Trend and Range, diagnose per-trade features, and evaluate changes only on new chronological holdout data.
