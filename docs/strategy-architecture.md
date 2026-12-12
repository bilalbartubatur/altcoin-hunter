# Strategy architecture and implementation status

The strategy classifies completed candles into TREND, RANGE, HIGH_VOL, and NO_TRADE.
TREND uses higher-timeframe direction and a confirmed 1h pullback. RANGE uses one
bounded mean-reversion entry at a two-standard-deviation envelope with RSI confirmation.
It deliberately does not recursively average down or use martingale sizing.

Portfolio protections include a 2% daily loss lock, a 12% realized-equity drawdown
lock, per-side lockout after three stops in a rolling 24-hour window, a 12-hour
symbol cooldown, a maximum concurrent position count, and a total-notional ceiling.
Positions have price stop/target barriers and a 36-hour maximum holding-time barrier.

Limitations that remain explicit:
- No historical L2 order-book archive: maker queue position, post-only fill probability,
  and adverse selection cannot be validated. Backtest retains conservative taker-style
  fee/slippage assumptions; do not interpret results as maker performance.
- Historical funding rates are not yet fetched. Funding remains a flat adverse proxy,
  not funding arbitrage.
- No authenticated live OMS, exchange-side protective orders, dead-man switch, or
  user-stream recovery is enabled. Live trading remains disabled.
- No recursive grid, martingale, DCA, or unstucking is enabled; these require inventory
  and liquidation-aware simulation before safe evaluation.
- Chronological out-of-sample results remain diagnostic and need walk-forward and
  forward paper validation. No profitability guarantee is implied.
