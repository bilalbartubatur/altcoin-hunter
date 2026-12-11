import asyncio
from scanner.providers.binance import BinanceProvider

def test_fetch_klines_excludes_current_forming_candle(monkeypatch):
    provider=BinanceProvider()
    now_ms=1_800_000_000_000
    closed=[now_ms-7_200_000, "1", "2", "0.5", "1.5", "100", now_ms-3_600_001, "150", 10, "60", "90", "0"]
    forming=[now_ms-3_600_000, "1.5", "2", "1", "1.8", "100", now_ms+3_599_999, "160", 12, "70", "110", "0"]
    async def fake_get(path,params=None):
        return [closed,forming]
    monkeypatch.setattr(provider,"_get",fake_get)
    monkeypatch.setattr("scanner.providers.binance.time.time",lambda:now_ms/1000)
    candles=asyncio.run(provider.fetch_klines("BTCUSDT"))
    assert len(candles)==1
    assert candles[0]["close"]==1.5
    assert candles[0]["close_time"]==now_ms-3_600_001
