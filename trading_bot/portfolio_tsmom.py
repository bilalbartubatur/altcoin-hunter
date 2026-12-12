from __future__ import annotations

"""Daily multi-lookback Donchian time-series momentum portfolio research engine.

Signals are computed on completed daily candles and filled at the next open.
This module is research-only: it never submits orders.
"""
from dataclasses import dataclass
from math import sqrt
from statistics import mean
from typing import Iterable


@dataclass(frozen=True)
class DailyBar:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass
class Position:
    side: int
    entry: float
    qty: float
    stop: float
    highest: float
    lowest: float
    entry_fee: float


def true_range(prev_close: float, bar: DailyBar) -> float:
    return max(bar.high - bar.low, abs(bar.high - prev_close), abs(bar.low - prev_close))


def atr(bars: list[DailyBar], period: int = 20) -> float:
    if period < 2 or len(bars) < period + 1:
        raise ValueError("not enough daily bars for ATR")
    ranges = [true_range(bars[i-1].close, bars[i]) for i in range(1, len(bars))]
    value = mean(ranges[:period])
    for item in ranges[period:]:
        value = (value * (period - 1) + item) / period
    return value


def donchian(bars: list[DailyBar], lookback: int) -> tuple[float, float]:
    """Previous-bar channel; current bar is deliberately excluded."""
    if lookback < 2 or len(bars) < lookback + 1:
        raise ValueError("not enough bars for Donchian channel")
    window = bars[-lookback-1:-1]
    return max(x.high for x in window), min(x.low for x in window)


def direction_signal(bars: list[DailyBar], entry_fast: int = 20,
                     entry_slow: int = 55) -> int:
    """Return +1/-1 only when both breakout lookbacks agree; else 0."""
    if len(bars) < entry_slow + 1:
        return 0
    fast_hi, fast_lo = donchian(bars, entry_fast)
    slow_hi, slow_lo = donchian(bars, entry_slow)
    close = bars[-1].close
    if close > fast_hi and close > slow_hi:
        return 1
    if close < fast_lo and close < slow_lo:
        return -1
    return 0


def exit_signal(bars: list[DailyBar], side: int, fast: int = 10, slow: int = 20) -> bool:
    if len(bars) < slow + 1:
        return False
    hi_fast, lo_fast = donchian(bars, fast)
    hi_slow, lo_slow = donchian(bars, slow)
    close = bars[-1].close
    return close < max(hi_fast, hi_slow) and close < min(hi_fast, hi_slow) if side == 1 else (
        close > min(lo_fast, lo_slow) and close > max(lo_fast, lo_slow)
    )


def size_position(equity: float, price: float, atr_value: float,
                  risk_fraction: float = 0.003, stop_atr: float = 3.0,
                  max_notional_fraction: float = 0.15) -> float:
    if min(equity, price, atr_value, risk_fraction, stop_atr, max_notional_fraction) <= 0:
        return 0.0
    risk_qty = equity * risk_fraction / (stop_atr * atr_value)
    cap_qty = equity * max_notional_fraction / price
    return min(risk_qty, cap_qty)


def portfolio_backtest(data: dict[str, list[DailyBar]], start_equity: float = 10_000.0,
                       fee: float = 0.0005, slippage: float = 0.0005,
                       risk_fraction: float = 0.003, max_positions: int = 8,
                       max_gross_fraction: float = 1.0) -> dict:
    """Conservative next-open portfolio simulation with ATR trailing stops."""
    if not data or start_equity <= 0:
        raise ValueError("data and positive starting equity are required")
    timestamps = sorted({b.timestamp for rows in data.values() for b in rows})
    indexed = {symbol: {b.timestamp: b for b in rows} for symbol, rows in data.items()}
    equity, peak, max_dd = start_equity, start_equity, 0.0
    positions: dict[str, Position] = {}
    trades: list[dict] = []
    last_close: dict[str, float] = {}
    warmup = 120

    for day_index, ts in enumerate(timestamps):
        todays = {s: indexed[s][ts] for s in data if ts in indexed[s]}
        if not todays:
            continue
        # Stops and exits are evaluated using today's OHLC; new signals use yesterday's close.
        for symbol in list(positions):
            if symbol not in todays:
                continue
            p, bar = positions[symbol], todays[symbol]
            p.highest, p.lowest = max(p.highest, bar.high), min(p.lowest, bar.low)
            trail = p.highest - 3.0 * atr(data[symbol][:data[symbol].index(bar)+1]) if p.side == 1 else (
                p.lowest + 3.0 * atr(data[symbol][:data[symbol].index(bar)+1])
            )
            p.stop = max(p.stop, trail) if p.side == 1 else min(p.stop, trail)
            stop_hit = bar.low <= p.stop if p.side == 1 else bar.high >= p.stop
            # Exit channel uses data through yesterday only.
            prior = data[symbol][:data[symbol].index(bar)]
            channel_exit = len(prior) >= 21 and exit_signal(prior, p.side)
            if stop_hit or channel_exit:
                raw_exit = min(bar.open, p.stop) if p.side == 1 and stop_hit else (
                    max(bar.open, p.stop) if p.side == -1 and stop_hit else bar.open
                )
                fill = raw_exit * (1 - slippage if p.side == 1 else 1 + slippage)
                gross = (fill - p.entry) * p.qty * p.side
                exit_fee = abs(fill * p.qty) * fee
                net = gross - exit_fee - p.entry_fee
                equity += gross - exit_fee
                trades.append({"symbol": symbol, "side": "LONG" if p.side == 1 else "SHORT",
                               "entry": p.entry, "exit": fill, "net_pnl": net,
                               "reason": "ATR_STOP" if stop_hit else "DONCHIAN_EXIT"})
                del positions[symbol]
                peak = max(peak, equity)
                max_dd = max(max_dd, (peak-equity)/peak if peak else 0.0)

        # Signals from completed previous daily candle; entry at today's open.
        candidates = []
        for symbol, bar in todays.items():
            rows = data[symbol]
            idx = rows.index(bar)
            if idx < warmup or symbol in positions or idx == 0:
                continue
            prior = rows[:idx]
            side = direction_signal(prior)
            if side:
                candidates.append((symbol, side, bar, atr(prior)))
        candidates.sort(key=lambda x: x[0])
        for symbol, side, bar, atr_value in candidates:
            if len(positions) >= max_positions:
                break
            gross_notional = sum(p.entry * p.qty for p in positions.values())
            if gross_notional >= equity * max_gross_fraction:
                break
            fill = bar.open * (1 + slippage if side == 1 else 1 - slippage)
            qty = size_position(equity, fill, atr_value, risk_fraction=risk_fraction)
            remaining_cap = max(0.0, equity * max_gross_fraction - gross_notional)
            qty = min(qty, remaining_cap / fill if fill > 0 else 0.0)
            if qty <= 0:
                continue
            entry_fee = fill * qty * fee
            equity -= entry_fee
            stop = fill - 3 * atr_value if side == 1 else fill + 3 * atr_value
            positions[symbol] = Position(side, fill, qty, stop, fill, fill, entry_fee)
        for symbol, bar in todays.items():
            last_close[symbol] = bar.close

    # Liquidate remaining positions at final close, conservatively.
    for symbol, p in list(positions.items()):
        px = last_close.get(symbol, p.entry)
        fill = px * (1 - slippage if p.side == 1 else 1 + slippage)
        gross = (fill - p.entry) * p.qty * p.side
        exit_fee = abs(fill * p.qty) * fee
        equity += gross - exit_fee
        trades.append({"symbol": symbol, "side": "LONG" if p.side == 1 else "SHORT",
                       "entry": p.entry, "exit": fill,
                       "net_pnl": gross - exit_fee - p.entry_fee, "reason": "END_OF_TEST"})
    wins = [t["net_pnl"] for t in trades if t["net_pnl"] > 0]
    losses = [t["net_pnl"] for t in trades if t["net_pnl"] <= 0]
    loss_sum = abs(sum(losses))
    return {
        "start_equity": start_equity, "end_equity": round(equity, 2),
        "net_return_pct": round((equity/start_equity-1)*100, 3),
        "max_drawdown_pct": round(max_dd*100, 3), "trades": len(trades),
        "win_rate_pct": round(len(wins)/len(trades)*100, 2) if trades else 0.0,
        "profit_factor": round(sum(wins)/loss_sum, 4) if loss_sum else None,
        "net_pnl": round(equity-start_equity, 2), "trade_log": trades,
        "symbols": len(data), "lookbacks": {"entry": [20, 55], "exit": [10, 20]},
        "risk_fraction_per_position": risk_fraction, "atr_stop_multiple": 3.0,
        "fee_per_side": fee, "slippage_per_side": slippage,
    }
