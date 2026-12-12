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
    """EMA seeded with the first-period SMA; input must be chronological."""
    if period < 2 or len(values) < period:
        raise ValueError("not enough values for EMA")
    alpha = 2.0 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result += alpha * (value - result)
    return result


def _true_ranges(candles: list[Candle]) -> list[float]:
    return [
        max(c.high - c.low, abs(c.high - p.close), abs(c.low - p.close))
        for p, c in zip(candles[:-1], candles[1:])
    ]


def _wilder(values: list[float], period: int) -> float:
    if period < 2 or len(values) < period:
        raise ValueError("not enough values for Wilder smoothing")
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = (result * (period - 1) + value) / period
    return result


def atr(candles: list[Candle], period: int = 14) -> float:
    """Wilder ATR, using only completed candles supplied by the caller."""
    if len(candles) < period + 1:
        raise ValueError("not enough candles for ATR")
    return _wilder(_true_ranges(candles), period)


def rsi(values: list[float], period: int = 14) -> float:
    """Wilder RSI (not a simple rolling-average approximation)."""
    if period < 2 or len(values) < period + 1:
        raise ValueError("not enough values for RSI")
    changes = [b - a for a, b in zip(values[:-1], values[1:])]
    gains = [max(change, 0.0) for change in changes]
    losses = [max(-change, 0.0) for change in changes]
    avg_gain = _wilder(gains, period)
    avg_loss = _wilder(losses, period)
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def adx(candles: list[Candle], period: int = 14) -> float:
    """Wilder ADX; measures strength, not trend direction."""
    if period < 2 or len(candles) < period * 2 + 1:
        raise ValueError("not enough candles for ADX")
    plus_dm, minus_dm, true_ranges = [], [], []
    for previous, current in zip(candles[:-1], candles[1:]):
        up = current.high - previous.high
        down = previous.low - current.low
        plus_dm.append(up if up > down and up > 0 else 0.0)
        minus_dm.append(down if down > up and down > 0 else 0.0)
        true_ranges.append(max(
            current.high - current.low,
            abs(current.high - previous.close),
            abs(current.low - previous.close),
        ))

    sm_tr = sum(true_ranges[:period])
    sm_plus = sum(plus_dm[:period])
    sm_minus = sum(minus_dm[:period])
    dx_values = []

    def append_dx():
        if sm_tr <= 0:
            dx_values.append(0.0)
            return
        plus_di = 100.0 * sm_plus / sm_tr
        minus_di = 100.0 * sm_minus / sm_tr
        total = plus_di + minus_di
        dx_values.append(100.0 * abs(plus_di - minus_di) / total if total else 0.0)

    append_dx()
    for index in range(period, len(true_ranges)):
        sm_tr = sm_tr - sm_tr / period + true_ranges[index]
        sm_plus = sm_plus - sm_plus / period + plus_dm[index]
        sm_minus = sm_minus - sm_minus / period + minus_dm[index]
        append_dx()

    if len(dx_values) < period:
        raise ValueError("not enough DX values for ADX")
    return _wilder(dx_values, period)


def classify_regime(candles_1h: list[Candle], candles_4h: list[Candle]) -> str:
    """Classify completed-candle data into TREND, RANGE, HIGH_VOL or NO_TRADE."""
    if len(candles_1h) < 80 or len(candles_4h) < 210:
        return "UNKNOWN"
    price = candles_1h[-1].close
    volatility = atr(candles_1h, 14)
    if price <= 0 or not isfinite(volatility):
        return "UNKNOWN"
    atr_pct = volatility / price
    if atr_pct > 0.06:
        return "HIGH_VOL"
    strength = adx(candles_1h, 14)
    closes4 = [c.close for c in candles_4h]
    fast, slow = ema(closes4, 50), ema(closes4, 200)
    slope = fast - ema(closes4[:-12], 50)
    if strength >= 18 and fast != slow and abs(slope) / price > 0.00015:
        return "TREND"
    if strength < 18 and 0.002 <= atr_pct <= 0.04:
        return "RANGE"
    return "NO_TRADE"


def evaluate(symbol: str, candles_1h: list[Candle], candles_4h: list[Candle]) -> Signal | None:
    """Multi-regime signals: trend pullback or one bounded range reversion entry."""
    if len(candles_1h) < 80 or len(candles_4h) < 210:
        return None
    closes1, closes4 = [c.close for c in candles_1h], [c.close for c in candles_4h]
    price, volatility = closes1[-1], atr(candles_1h, 14)
    if not all(isfinite(x) and x > 0 for x in (price, volatility)):
        return None
    atr_pct = volatility / price
    if not 0.002 <= atr_pct <= 0.06:
        return None
    regime = classify_regime(candles_1h, candles_4h)
    strength, momentum = adx(candles_1h, 14), rsi(closes1, 14)
    current, previous = candles_1h[-1], candles_1h[-2]
    fast1, slow1 = ema(closes1, 20), ema(closes1, 50)
    prior_fast = ema(closes1[:-1], 20)
    volume_base = sum(c.volume for c in candles_1h[-21:-1]) / 20
    volume_ratio = current.volume / volume_base if volume_base > 0 else 0.0
    if not 0.5 <= volume_ratio <= 3.0:
        return None
    fast4, slow4 = ema(closes4, 50), ema(closes4, 200)
    slope4 = fast4 - ema(closes4[:-12], 50)
    side, reasons, stop_mult, target_mult = None, [], 1.8, 2.5
    if regime == "TREND":
        bull = fast4 > slow4 and slope4 > 0 and candles_4h[-1].close > fast4 and fast1 > slow1
        bear = fast4 < slow4 and slope4 < 0 and candles_4h[-1].close < fast4 and fast1 < slow1
        if bull and previous.low <= prior_fast * 1.004 and current.close > fast1 and current.close > current.open and 45 <= momentum <= 66:
            side = "LONG"
        elif bear and previous.high >= prior_fast * 0.996 and current.close < fast1 and current.close < current.open and 34 <= momentum <= 55:
            side = "SHORT"
        if side:
            reasons.extend(("regime=TREND", "4h macro direction aligned", "1h EMA20 pullback confirmation"))
    elif regime == "RANGE":
        window = closes1[-20:]
        mean = sum(window) / len(window)
        variance = sum((x - mean) ** 2 for x in window) / len(window)
        band = 2.0 * variance ** 0.5
        if price <= mean - band and momentum <= 35 and current.close > current.open:
            side, stop_mult, target_mult = "LONG", 1.5, 1.0
        elif price >= mean + band and momentum >= 65 and current.close < current.open:
            side, stop_mult, target_mult = "SHORT", 1.5, 1.0
        if side:
            reasons.extend(("regime=RANGE", "2-sigma envelope excursion", "RSI extreme reversal"))
    if side is None:
        return None
    score = min(92.0, 65.0 + min(12.0, abs(momentum - 50) * 0.35)
                + min(8.0, abs(fast1 - slow1) / price * 1000)
                + min(7.0, volume_ratio * 2))
    distance = max(stop_mult * volatility, price * 0.005)
    stop, target = ((price - distance, price + target_mult * distance) if side == "LONG"
                    else (price + distance, price - target_mult * distance))
    if stop <= 0 or target <= 0:
        return None
    reasons.extend((f"ADX {strength:.1f}", f"RSI {momentum:.1f}",
                    f"relative volume {volume_ratio:.2f}x",
                    f"planned reward/risk {target_mult / stop_mult:.2f}R"))
    return Signal(symbol, side, round(score, 2), price, stop, target, volatility, tuple(reasons))

def position_size(
    equity: float,
    risk_fraction: float,
    entry: float,
    stop: float,
    max_notional_fraction: float = 0.5,
) -> float:
    if (
        equity <= 0
        or not 0 < risk_fraction <= 0.02
        or entry <= 0
        or stop <= 0
        or not 0 < max_notional_fraction <= 1
    ):
        return 0.0
    distance = abs(entry - stop)
    if distance <= 0:
        return 0.0
    risk_qty = equity * risk_fraction / distance
    notional_cap_qty = equity * max_notional_fraction / entry
    return max(0.0, min(risk_qty, notional_cap_qty))
