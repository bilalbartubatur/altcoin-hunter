from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Candle:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class Signal:
    symbol: str
    side: str
    score: float
    entry: float
    stop: float
    target: float
    atr: float
    reasons: tuple[str, ...]


def ema(values: list[float], period: int) -> float:
    if len(values) < period or period < 2:
        raise ValueError("not enough values for EMA")
    alpha = 2.0 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = value * alpha + result * (1 - alpha)
    return result


def atr(candles: list[Candle], period: int = 14) -> float:
    if len(candles) < period + 1:
        raise ValueError("not enough candles for ATR")
    ranges = []
    for previous, current in zip(candles[-period-1:-1], candles[-period:]):
        ranges.append(max(current.high-current.low, abs(current.high-previous.close),
                          abs(current.low-previous.close)))
    return sum(ranges) / len(ranges)


def evaluate(symbol: str, candles_1h: list[Candle], candles_4h: list[Candle]) -> Signal | None:
    """Closed-candle trend continuation / breakout. No look-ahead: caller supplies closed bars."""
    if len(candles_1h) < 60 or len(candles_4h) < 60:
        return None
    closes1 = [c.close for c in candles_1h]
    closes4 = [c.close for c in candles_4h]
    price = closes1[-1]
    volatility = atr(candles_1h)
    if not all(isfinite(x) and x > 0 for x in (price, volatility)) or volatility / price > 0.12:
        return None

    fast4, slow4 = ema(closes4, 20), ema(closes4, 50)
    fast1, slow1 = ema(closes1, 20), ema(closes1, 50)
    recent_high = max(c.high for c in candles_1h[-21:-1])
    recent_low = min(c.low for c in candles_1h[-21:-1])
    long_regime = fast4 > slow4 and price > fast1 and fast1 > slow1
    short_regime = fast4 < slow4 and price < fast1 and fast1 < slow1

    side = None
    reasons = []
    score = 0.0
    if long_regime:
        side = "LONG"
        score = 55
        reasons.append("4h bullish regime")
        if price > recent_high:
            score += 20
            reasons.append("1h range breakout")
        if candles_1h[-1].volume > sum(c.volume for c in candles_1h[-21:-1]) / 20:
            score += 10
            reasons.append("volume above 20-bar average")
    elif short_regime:
        side = "SHORT"
        score = 55
        reasons.append("4h bearish regime")
        if price < recent_low:
            score += 20
            reasons.append("1h range breakdown")
        if candles_1h[-1].volume > sum(c.volume for c in candles_1h[-21:-1]) / 20:
            score += 10
            reasons.append("volume above 20-bar average")
    if side is None or score < 65:
        return None

    stop_distance = max(2.0 * volatility, price * 0.008)
    if side == "LONG":
        stop, target = price - stop_distance, price + 3.0 * stop_distance
    else:
        stop, target = price + stop_distance, price - 3.0 * stop_distance
    if stop <= 0 or target <= 0:
        return None
    return Signal(symbol, side, min(score, 100), price, stop, target, volatility, tuple(reasons))


def position_size(equity: float, risk_fraction: float, entry: float, stop: float,
                  max_notional_fraction: float = 0.5) -> float:
    if equity <= 0 or not 0 < risk_fraction <= 0.02 or entry <= 0 or stop <= 0:
        return 0.0
    distance = abs(entry - stop)
    if distance <= 0:
        return 0.0
    risk_qty = equity * risk_fraction / distance
    notional_cap_qty = equity * max_notional_fraction / entry
    return max(0.0, min(risk_qty, notional_cap_qty))
