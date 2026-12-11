from __future__ import annotations
from math import sqrt

def ema(values: list[float], period: int) -> float | None:
    if period <= 0 or len(values) < period: return None
    alpha = 2 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]: result = alpha * value + (1 - alpha) * result
    return result

def rsi(values: list[float], period: int = 14) -> float | None:
    if len(values) <= period: return None
    changes = [b-a for a,b in zip(values[:-1], values[1:])]
    gains = [max(x, 0) for x in changes[-period:]]
    losses = [max(-x, 0) for x in changes[-period:]]
    avg_gain, avg_loss = sum(gains)/period, sum(losses)/period
    if avg_loss == 0: return 100.0 if avg_gain else 50.0
    return 100 - 100 / (1 + avg_gain / avg_loss)

def atr(candles: list[dict], period: int = 14) -> float | None:
    if len(candles) <= period: return None
    trs=[]
    for prev, cur in zip(candles[:-1], candles[1:]):
        trs.append(max(cur['high']-cur['low'], abs(cur['high']-prev['close']), abs(cur['low']-prev['close'])))
    return sum(trs[-period:]) / period

def relative_volume(candles: list[dict], period: int = 20) -> float | None:
    if len(candles) <= period: return None
    baseline = sum(c['volume'] for c in candles[-period-1:-1]) / period
    return candles[-1]['volume'] / baseline if baseline > 0 else None
