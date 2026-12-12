from __future__ import annotations
from collections import defaultdict, deque
from datetime import datetime, timezone

class TripleBarrierConfig:
    """Price target, protective stop, and maximum holding time."""
    def __init__(self, take_profit_r=2.5, stop_loss_atr=2.0, max_holding_hours=36):
        if min(take_profit_r, stop_loss_atr, max_holding_hours) <= 0:
            raise ValueError("triple-barrier values must be positive")
        self.take_profit_r = float(take_profit_r)
        self.stop_loss_atr = float(stop_loss_atr)
        self.max_holding_hours = int(max_holding_hours)

class RiskGuard:
    """Daily/global circuit breakers, per-side stop lockout, cooldown and notional cap."""
    def __init__(self, start_equity, daily_loss_limit=0.02, max_drawdown=0.12,
                 max_positions=2, max_total_notional_fraction=1.0,
                 stop_limit=3, stop_window_hours=24, cooldown_hours=12):
        if start_equity <= 0 or not 0 < daily_loss_limit < 1 or not 0 < max_drawdown < 1:
            raise ValueError("invalid risk guard configuration")
        self.daily_loss_limit, self.max_drawdown = daily_loss_limit, max_drawdown
        self.max_positions, self.max_total_notional_fraction = max_positions, max_total_notional_fraction
        self.stop_limit = stop_limit
        self.stop_window_ms, self.cooldown_ms = stop_window_hours*3600000, cooldown_hours*3600000
        self.peak_equity, self.day_start_equity = start_equity, start_equity
        self.day_key, self.daily_locked, self.global_locked = None, False, False
        self.stop_times = defaultdict(deque)
        self.side_locked_until = {"LONG": 0, "SHORT": 0}
        self.cooldown_until = defaultdict(int)
    def observe_equity(self, equity, timestamp_ms):
        day = datetime.fromtimestamp(timestamp_ms/1000, timezone.utc).date().isoformat()
        if day != self.day_key:
            self.day_key, self.day_start_equity, self.daily_locked = day, equity, False
        self.peak_equity = max(self.peak_equity, equity)
        if equity <= self.day_start_equity*(1-self.daily_loss_limit): self.daily_locked = True
        if equity <= self.peak_equity*(1-self.max_drawdown): self.global_locked = True
    def can_open(self, side, symbol, timestamp_ms, equity, positions):
        self.observe_equity(equity, timestamp_ms)
        if side not in ("LONG", "SHORT") or self.global_locked or self.daily_locked: return False
        if symbol in positions or len(positions) >= self.max_positions: return False
        if timestamp_ms < self.side_locked_until[side] or timestamp_ms < self.cooldown_until[symbol]: return False
        notional = sum(float(p["entry"])*float(p["qty"]) for p in positions.values())
        return notional < equity*self.max_total_notional_fraction
    def record_close(self, side, symbol, timestamp_ms, reason, net_pnl):
        self.cooldown_until[symbol] = timestamp_ms + self.cooldown_ms
        if reason == "STOP":
            stops = self.stop_times[side]
            stops.append(timestamp_ms)
            while stops and timestamp_ms-stops[0] > self.stop_window_ms: stops.popleft()
            if len(stops) >= self.stop_limit:
                self.side_locked_until[side] = timestamp_ms + self.cooldown_ms
