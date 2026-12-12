# ALTCOIN HUNTER — Two independent research engines

This revision adds two distinct research tracks. Their positions and returns are never blended.

## A. Daily multi-lookback TSMOM — Binance USD-M

- Replaces the previous 1h EMA-pullback + 20-bar range strategy as the new directional research engine.
- Daily completed-candle signals; no 1h EMA pullback or range-reversion entry.
- Entry uses a 5-horizon Donchian ensemble (20/55/100/180/360 days), requiring at least 3 directional breakout votes.
- The 360-day maximum lookback is protected by a 365-day warmup; OOS data includes the same pre-test warmup so no pre-OOS entries are counted.
- Exit uses the 10-day/20-day Donchian exit channel and a 3 ATR trailing stop.
- ATR sizing risks 0.30% of equity per position, capped at 15% notional per symbol.
- Maximum 8 concurrent positions and 100% gross notional.
- Selects 20 contracts from a fixed USDT-perpetual candidate set, ranked by trailing 30-day quote turnover.
- Official Binance Vision daily klines and historical funding settlement archives are used. Positive funding costs longs and credits shorts; funding notional is approximated at entry price.
- Signals use completed daily candles and fill at the next daily open. Fees and slippage are each modeled at 5 bps per side.
- Historical funding coverage is reported per symbol. A report with fewer than 15 covered symbols fails CI validation.
- Fixed candidate list and current liquidity ranking create survivorship/selection bias. This is not a point-in-time historical universe.

## B. Cointegration pairs — signal research + OKX maker-only guard

- Rolling OLS hedge ratio, Engle-Granger cointegration test, and residual z-score are implemented.
- Entry requires cointegration p-value <= 0.05 and absolute residual z-score >= 2.0.
- Intended mean-reversion exit is |z| <= 0.5.
- The screen_pairs function ranks candidate pairs by Engle-Granger p-value.
- OKX CCXT order params enforce postOnly=True and tdMode=cross. The caller must handle unfilled orders, cancellations, repricing, partial fills and queue position.
- No authenticated OKX order placement or historical pairs portfolio backtest is enabled yet. The module is research-only; it does not send orders.

## Validation and safety

- GitHub Actions runs the full pytest suite and the 730-day Binance daily TSMOM backtest.
- Research outputs include chronological in-sample and final 25% out-of-sample metrics, plus separate Long/Short trade statistics.
- A 2x execution-cost stress scenario doubles commission and slippage from 5 bps to 10 bps per side and reports full-window, in-sample and OOS results.
- The OOS split uses a 120-day indicator warmup before the OOS entry window.
- Backtest costs include commissions, slippage and historical funding where archives are available; no liquidation or order-book queue model exists.
- No live orders, API keys, or real-money execution are enabled. A positive historical result is not proof of a durable edge.

## Previous 20/55-day TSMOM baseline (superseded 2026-12-12)

The completed 730-day Binance Vision run (2024-12-01 through 2026-11-30) used 20 USDT perpetuals, 43,800 historical funding events across all 20 symbols, 5 bps commission and 5 bps slippage per side:

- Full window: 159 trades, +5.616% net return, PF 1.3471, 47.80% win rate, 4.584% maximum marked drawdown.
- In-sample through 2026-05-31: 107 trades, +0.624%, PF 1.0566.
- Final 25% OOS entry window from 2026-06-01: 55 trades, +4.719%, PF 1.9857, 54.55% win rate, 3.993% maximum drawdown.
- The OOS sample is still only 55 trades; it is too small to establish a robust edge. The current-liquidity candidate universe is not point-in-time and therefore has survivorship/selection bias.
- Funding cashflows use entry notional as a proxy for mark notional at each funding settlement. Liquidation, market impact, maker queue and partial-fill behavior are not modeled.

These figures are research results, not a live-trading approval. Keep all real orders disabled pending a longer point-in-time, walk-forward validation.


## Multi-horizon TSMOM revision (2026-12-12)

The directional engine now uses five Donchian horizons (20, 55, 100, 180 and 360 daily bars). Each horizon votes bullish, bearish or neutral based on the completed close relative to the previous-bar channel; at least three votes in one direction are required. The longest horizon requires 365 bars of warmup. Long and Short statistics are reported separately.

The 730-day run now includes a base-cost case (5 bps commission + 5 bps slippage per side) and a 2x cost stress case (10 bps + 10 bps per side). The final 25% OOS entry window uses a 365-day warmup before its start. These changes increase the warmup requirement and may reduce the number of OOS trades. The 2x scenario is intentionally harsher than the guide's 3–5 bps slippage suggestion; it is a stress test, not a claim about actual fills.


## Latest multi-horizon Binance TSMOM backtest (2026-12-12)

GitHub Actions run: https://github.com/bilalbartubatur/altcoin-hunter/actions/runs/49025679418

The revised five-horizon strategy (20/55/100/180/360; 3-vote threshold) was tested on Binance USD-M daily data from 2024-12-01 through 2026-11-30. The data set covered 20 contracts and 43,800 historical funding events.

### Base costs: 5 bps commission + 5 bps slippage per side

- Full window: 60 trades, +2.611% net return, PF 1.4839, 46.67% win rate, 3.804% maximum drawdown.
- Full-window Long: 28 trades, -15.95 USDT net PnL, PF 0.9584, 32.14% win rate.
- Full-window Short: 32 trades, +277.05 USDT net PnL, PF 2.7761, 59.38% win rate.
- In-sample: 19 trades, +3.737%, PF 6.7028. This is a small sample and should not be interpreted as strong evidence.
- Final 25% OOS entry window from 2026-06-01, with 365-day warmup from 2025-06-01: 44 trades, -1.589%, PF 0.6402, 36.36% win rate, 4.129% maximum drawdown.
- OOS Long: 22 trades, -128.81 USDT net PnL, PF 0.5764, 27.27% win rate.
- OOS Short: 22 trades, -30.13 USDT net PnL, PF 0.7812, 45.45% win rate.

### 2x execution-cost stress: 10 bps commission + 10 bps slippage per side

- Full window: +2.407% net return, PF 1.4376, 3.917% maximum drawdown.
- OOS: -1.735% net return, PF 0.6151, 4.244% maximum drawdown.
- Both OOS Long and OOS Short remain negative after the stress test.

### Research decision

**FAIL — not approved for live trading.** The full-window result is positive, but the OOS sample has only 44 trades (below the 100-trade target), PF is below 1.30, and both Long and Short have negative OOS PnL. The in-sample window contains only 19 trades. Do not optimize parameters against this OOS window; preserve it as a holdout. The next defensible step is a new point-in-time universe and additional untouched walk-forward windows, not simply tuning the 3-vote threshold until this OOS period turns positive.

The fixed candidate list and current liquidity ranking still create survivorship/selection bias. Funding uses entry notional as a proxy at settlement; liquidation, order-book queue, partial fills and market impact are not modeled. These results are not evidence of a durable edge.
