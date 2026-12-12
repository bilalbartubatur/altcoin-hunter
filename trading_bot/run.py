from __future__ import annotations

import os
import time
import logging

import ccxt

from trading_bot.core import Candle, evaluate
from trading_bot.paper import PaperBroker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("hybrid-paper")


def make_exchange():
    name = os.getenv("EXCHANGE", "okx").lower()
    if name not in {"okx", "binance"}:
        raise ValueError("EXCHANGE must be okx or binance")
    cls = getattr(ccxt, name)
    # Public market-data only. No API keys are read and no orders are sent.
    return cls({"enableRateLimit": True, "options": {"defaultType": "swap"}})


def to_candles(rows):
    return [Candle(int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]))
            for r in rows[:-1]]  # exclude the still-forming candle


def main():
    exchange = make_exchange()
    broker = PaperBroker(
        equity=float(os.getenv("PAPER_EQUITY", "10000")),
        risk_fraction=float(os.getenv("RISK_PER_TRADE", "0.005")),
        max_positions=int(os.getenv("MAX_POSITIONS", "2")),
    )
    universe = ["BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT"]
    interval = int(os.getenv("POLL_SECONDS", "900"))
    markets = exchange.load_markets()
    symbols = [s for s in universe if s in markets and markets[s].get("active", True)]
    log.info("Loaded %d USDT perpetual markets from %s", len(symbols), exchange.id)
    while True:
        for symbol in symbols:
            try:
                one = to_candles(exchange.fetch_ohlcv(symbol, "1h", limit=300))
                four = to_candles(exchange.fetch_ohlcv(symbol, "4h", limit=300))
                if not one or not four:
                    continue
                current_bar = one[-1]
                exit_reason = broker.mark(symbol, current_bar)
                if exit_reason:
                    log.info("PAPER EXIT %s %s equity=%.2f", symbol, exit_reason, broker.equity)
                signal = evaluate(symbol, one, four)
                if signal and broker.open(signal):
                    log.info("PAPER OPEN %s %s score=%.0f entry=%.6f stop=%.6f target=%.6f",
                             symbol, signal.side, signal.score, signal.entry, signal.stop, signal.target)
            except Exception as exc:
                log.warning("%s skipped: %s", symbol, exc)
            time.sleep(exchange.rateLimit / 1000)
        broker.save()
        log.info("Paper cycle complete. Equity %.2f; open positions %d",
                 broker.equity, len(broker.positions))
        time.sleep(interval)


if __name__ == "__main__":
    main()
