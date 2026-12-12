# ALTCOIN HUNTER — Two independent research engines

This change adds two separate research tracks. They are not blended into one strategy.

## A. Daily multi-lookback TSMOM (Binance USD-M target)

- Daily completed-candle signals; no 1h EMA pullback or 20-bar range engine.
- Entry requires simultaneous 20-day and 55-day Donchian breakout.
- Exit uses 10-day / 20-day Donchian channel logic and a 3 ATR trailing stop.
- ATR risk sizing: 0.30% equity risk per position, 15% per-symbol notional cap, 8 positions, 100% gross-notional cap.
- Intended universe: top 20 active USDT perpetual contracts by 24h quote volume, refreshed before each research run.
- Signals are filled at the next daily open; fee and slippage charged on both sides.
- Survivorship bias is present if today's top-20 list is applied to the entire historical period. The run must disclose symbol start dates and missing history.

## B. Cointegration / relative-value research (OKX maker-only execution design)

- Rolling OLS hedge ratio and residual z-score are implemented as a signal primitive.
- Entry threshold |z| >= 2.0; intended exit when |z| <= 0.5; stop threshold must be added by the portfolio simulator before any paper deployment.
- This module is not a proof of cointegration by itself. Pair selection must add an Engle-Granger test and correct for multiple comparisons before a pair is approved.
- OKX CCXT order params enforce postOnly=True. Maker orders can remain unfilled or be cancelled; the eventual simulator must model queue position, partial fills, and adverse selection.
- No authenticated order placement is implemented.

## Safety and validation status

- Research-only. No live orders or API secrets.
- The TSMOM backtest module is a pure simulator; an exchange-data runner/workflow is required before any performance claim.
- The pairs module currently supplies signal math and a post-only parameter guard, not a complete backtest or execution engine.
- Do not combine TSMOM and pairs results into one equity curve.
