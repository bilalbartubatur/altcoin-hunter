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


def evaluate(symbol: str, candles_1h: list[Candle], candles_4h: list[Candle]) -> Signal | None:
    """
    Trend-pullback continuation system (v2):
    - 4h EMA50/EMA200 regime plus positive/negative EMA50 slope.
    - 1h EMA20/EMA50 alignment and EMA20 slope.
    - Wait for a pullback into EMA20 and a confirmed reclaim/rejection.
    - Avoid late, overheated moves with bounded ADX/RSI and volume filters.
    - No standalone breakout chasing.
    Caller must pass completed candles only and align 4h bars by close time.
    """
    if len(candles_1h) < 80 or len(candles_4h) < 210:
        return None

    closes1 = [c.close for c in candles_1h]
    closes4 = [c.close for c in candles_4h]
    price = closes1[-1]
    volatility = atr(candles_1h, 14)
    if not all(isfinite(x) and x > 0 for x in (price, volatility)):
        return None
    atr_pct = volatility / price
    if not 0.002 <= atr_pct <= 0.08:
        return None

    macro_fast = ema(closes4, 50)
    macro_slow = ema(closes4, 200)
    macro_fast_prev = ema(closes4[:-12], 50)
    exec_fast = ema(closes1, 20)
    exec_slow = ema(closes1, 50)
    exec_fast_prev = ema(closes1[:-6], 20)
    strength = adx(candles_1h, 14)
    momentum = rsi(closes1, 14)

    # ADX measures trend strength, not direction. Direction comes from aligned
    # averages and their slopes. Very extended ADX readings are filtered out.
    if not 20 <= strength <= 42:
        return None

    previous = candles_1h[-2]
    current = candles_1h[-1]
    previous_ema20 = ema(closes1[:-1], 20)
    volume_base = sum(c.volume for c in candles_1h[-21:-1]) / 20
    volume_ratio = current.volume / volume_base if volume_base > 0 else 0.0
    if not 0.70 <= volume_ratio <= 2.80:
        return None

    bullish = (
        macro_fast > macro_slow
        and macro_fast > macro_fast_prev
        and candles_4h[-1].close > macro_fast
        and exec_fast > exec_slow
        and exec_fast > exec_fast_prev
        and price > exec_slow
    )
    bearish = (
        macro_fast < macro_slow
        and macro_fast < macro_fast_prev
        and candles_4h[-1].close < macro_fast
        and exec_fast < exec_slow
        and exec_fast < exec_fast_prev
        and price < exec_slow
    )

    side = None
    reasons: list[str] = []
    if bullish:
        # Require a genuine touch/pierce of EMA20 followed by a bullish close
        # back above it; this avoids buying an already extended candle.
        touched = previous.low <= previous_ema20 * 1.003
        reclaimed = previous.close <= previous_ema20 and price > exec_fast
        held_reclaim = touched and current.close > current.open and price > exec_fast
        if touched and (reclaimed or held_reclaim) and 48 <= momentum <= 64:
            side = "LONG"
            reasons.extend((
                "4h bullish EMA50/EMA200 regime with rising EMA50",
                "1h EMA20/EMA50 trend alignment",
                "EMA20 pullback touch and bullish reclaim",
            ))
    elif bearish:
        touched = previous.high >= previous_ema20 * 0.997
        reclaimed = previous.close >= previous_ema20 and price < exec_fast
        held_rejection = touched and current.close < current.open and price < exec_fast
        if touched and (reclaimed or held_rejection) and 36 <= momentum <= 52:
            side = "SHORT"
            reasons.extend((
                "4h bearish EMA50/EMA200 regime with falling EMA50",
                "1h EMA20/EMA50 trend alignment",
                "EMA20 pullback touch and bearish rejection",
            ))

    if side is None:
        return None

    # Keep score interpretable; it is a signal-strength label, not a probability.
    trend_separation = abs(exec_fast - exec_slow) / price * 10_000
    score = min(95.0, 68.0 + min(12.0, (strength - 20.0) * 0.5)
                + min(8.0, trend_separation * 0.15)
                + min(7.0, abs(volume_ratio - 0.7) * 3.0))
    stop_distance = max(1.8 * volatility, price * 0.006)
    reward_multiple = 2.5
    if side == "LONG":
        stop, target = price - stop_distance, price + reward_multiple * stop_distance
    else:
        stop, target = price + stop_distance, price - reward_multiple * stop_distance
    if stop <= 0 or target <= 0:
        return None

    reasons.extend((
        f"Wilder ADX {strength:.1f}",
        f"Wilder RSI {momentum:.1f}",
        f"relative volume {volume_ratio:.2f}x",
        f"planned reward/risk {reward_multiple:.1f}R",
    ))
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
