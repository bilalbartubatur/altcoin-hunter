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


def rsi(values: list[float], period: int = 14) -> float:
    if len(values) < period + 1:
        raise ValueError("not enough values for RSI")
    changes = [b-a for a, b in zip(values[:-1], values[1:])][-period:]
    gains = sum(max(x, 0.0) for x in changes) / period
    losses = sum(max(-x, 0.0) for x in changes) / period
    if losses == 0:
        return 100.0 if gains > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + gains / losses)


def adx(candles: list[Candle], period: int = 14) -> float:
    """Simple rolling ADX estimate; used as a trend-strength filter, not direction."""
    if len(candles) < period * 2 + 1:
        raise ValueError("not enough candles for ADX")
    plus_dm, minus_dm, true_ranges = [], [], []
    for previous, current in zip(candles[:-1], candles[1:]):
        up = current.high - previous.high
        down = previous.low - current.low
        plus_dm.append(up if up > down and up > 0 else 0.0)
        minus_dm.append(down if down > up and down > 0 else 0.0)
        true_ranges.append(max(current.high-current.low,
                               abs(current.high-previous.close),
                               abs(current.low-previous.close)))
    dx = []
    for i in range(len(true_ranges) - period + 1):
        tr_sum = sum(true_ranges[i:i+period])
        if tr_sum <= 0:
            continue
        plus_di = 100.0 * sum(plus_dm[i:i+period]) / tr_sum
        minus_di = 100.0 * sum(minus_dm[i:i+period]) / tr_sum
        denominator = plus_di + minus_di
        dx.append(100.0 * abs(plus_di-minus_di) / denominator if denominator else 0.0)
    if not dx:
        return 0.0
    return sum(dx[-period:]) / len(dx[-period:])


def evaluate(symbol: str, candles_1h: list[Candle], candles_4h: list[Candle]) -> Signal | None:
    """Closed-candle trend continuation. Caller must exclude still-forming candles."""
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
    trend_strength = adx(candles_1h)
    momentum = rsi(closes1)
    if trend_strength < 18:
        return None

    previous_high = max(c.high for c in candles_1h[-21:-1])
    previous_low = min(c.low for c in candles_1h[-21:-1])
    volume_baseline = sum(c.volume for c in candles_1h[-21:-1]) / 20
    volume_ratio = candles_1h[-1].volume / volume_baseline if volume_baseline > 0 else 0.0

    # A continuation can enter on a confirmed range break or on an EMA20 retest
    # that closes back in trend direction. No current/future candle is referenced.
    previous_ema = ema(closes1[:-1], 20)
    bullish_regime = fast4 > slow4 and price > fast1 > slow1
    bearish_regime = fast4 < slow4 and price < fast1 < slow1

    side = None
    reasons: list[str] = []
    confirmation = 0.0

    if bullish_regime and 50 <= momentum <= 78:
        breakout = price > previous_high and volume_ratio >= 1.10
        pullback = (
            candles_1h[-2].low <= previous_ema * 1.01
            and candles_1h[-1].close > fast1
            and candles_1h[-1].close > candles_1h[-1].open
            and volume_ratio >= 0.90
        )
        if breakout or pullback:
            side = "LONG"
            reasons.append("4h/1h bullish EMA trend alignment")
            if breakout:
                reasons.append("20-bar high breakout with volume confirmation")
                confirmation += 10
            else:
                reasons.append("EMA20 pullback reclaim in bullish trend")
                confirmation += 5

    elif bearish_regime and 22 <= momentum <= 50:
        breakdown = price < previous_low and volume_ratio >= 1.10
        pullback = (
            candles_1h[-2].high >= previous_ema * 0.99
            and candles_1h[-1].close < fast1
            and candles_1h[-1].close < candles_1h[-1].open
            and volume_ratio >= 0.90
        )
        if breakdown or pullback:
            side = "SHORT"
            reasons.append("4h/1h bearish EMA trend alignment")
            if breakdown:
                reasons.append("20-bar low breakdown with volume confirmation")
                confirmation += 10
            else:
                reasons.append("EMA20 pullback rejection in bearish trend")
                confirmation += 5

    if side is None:
        return None

    strength_points = min(15.0, max(0.0, (trend_strength - 18.0) * 0.75))
    volume_points = min(10.0, max(0.0, (volume_ratio - 0.80) * 10.0))
    score = min(100.0, 55.0 + strength_points + volume_points + confirmation)
    if score < 68:
        return None

    stop_distance = max(2.0 * volatility, price * 0.008)
    if side == "LONG":
        stop, target = price - stop_distance, price + 3.0 * stop_distance
    else:
        stop, target = price + stop_distance, price - 3.0 * stop_distance
    if stop <= 0 or target <= 0:
        return None

    reasons.extend((f"ADX trend strength {trend_strength:.1f}",
                    f"RSI momentum {momentum:.1f}",
                    f"relative volume {volume_ratio:.2f}x"))
    return Signal(symbol, side, round(score, 2), price, stop, target, volatility, tuple(reasons))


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
