from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date
import json
from pathlib import Path

from trading_bot.core import Signal, position_size


@dataclass
class Position:
    symbol: str
    side: str
    quantity: float
    entry: float
    stop: float
    target: float
    opened_on: str


class PaperBroker:
    def __init__(self, equity: float = 10_000.0, risk_fraction: float = 0.005,
                 max_positions: int = 2, fee_rate: float = 0.0005,
                 slippage_rate: float = 0.0003, daily_loss_limit: float = 0.02):
        self.equity = equity
        self.start_equity = equity
        self.risk_fraction = risk_fraction
        self.max_positions = max_positions
        self.fee_rate = fee_rate
        self.slippage_rate = slippage_rate
        self.daily_loss_limit = daily_loss_limit
        self.positions: dict[str, Position] = {}
        self.realized_today = 0.0
        self.day = date.today().isoformat()

    def _roll_day(self):
        today = date.today().isoformat()
        if today != self.day:
            self.day, self.realized_today = today, 0.0

    def open(self, signal: Signal) -> bool:
        self._roll_day()
        if (signal.symbol in self.positions or len(self.positions) >= self.max_positions
                or self.realized_today <= -self.start_equity * self.daily_loss_limit
                or signal.score < 65):
            return False
        qty = position_size(self.equity, self.risk_fraction, signal.entry, signal.stop)
        if qty <= 0:
            return False
        fill = signal.entry * (1 + self.slippage_rate if signal.side == "LONG" else 1 - self.slippage_rate)
        shift = fill - signal.entry
        stop = signal.stop + shift
        target = signal.target + shift
        fee = qty * fill * self.fee_rate
        if fee >= self.equity:
            return False
        self.equity -= fee
        self.positions[signal.symbol] = Position(signal.symbol, signal.side, qty, fill,
                                                  stop, target, self.day)
        return True

    def mark(self, symbol: str, price) -> str | None:
        position = self.positions.get(symbol)
        if position is None:
            return None
        # Candle input uses OHLC and conservatively assumes stop-first if both levels trade.
        if hasattr(price, "high") and hasattr(price, "low"):
            hit_stop = price.low <= position.stop if position.side == "LONG" else price.high >= position.stop
            hit_target = price.high >= position.target if position.side == "LONG" else price.low <= position.target
        else:
            hit_stop = price <= position.stop if position.side == "LONG" else price >= position.stop
            hit_target = price >= position.target if position.side == "LONG" else price <= position.target
        if not (hit_stop or hit_target):
            return None
        if hit_stop and hasattr(price, "open"):
            exit_price = min(position.stop, price.open) if position.side == "LONG" else max(position.stop, price.open)
        else:
            exit_price = position.stop if hit_stop else position.target
        exit_price *= (1 - self.slippage_rate if position.side == "LONG" else 1 + self.slippage_rate)
        direction = 1 if position.side == "LONG" else -1
        pnl = (exit_price - position.entry) * position.quantity * direction
        fee = exit_price * position.quantity * self.fee_rate
        net = pnl - fee
        self.equity += net
        self.realized_today += net
        del self.positions[symbol]
        return "STOP" if hit_stop else "TARGET"

    def save(self, path: str = "web/paper_bot.json") -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {"equity": self.equity, "start_equity": self.start_equity,
                   "realized_today": self.realized_today, "day": self.day,
                   "positions": {k: asdict(v) for k, v in self.positions.items()}}
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
