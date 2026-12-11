from scanner.backtest import backtest_pool


def make_candles(count=100):
    rows = []
    for i in range(count):
        price = 1.0 + i * 0.001
        rows.append({"timestamp": 1_700_000_000 + i * 3600, "open": price,
                     "high": price * 1.002, "low": price * 0.998,
                     "close": price, "volume": 1000.0})
    return rows


def test_backtest_returns_metrics_and_does_not_trade_flat_volume():
    result = backtest_pool({"symbol": "TEST", "pool_address": "pool"}, make_candles())
    assert result["status"] == "ok"
    assert result["candles"] == 100
    assert result["trade_count"] == 0
    assert result["return_pct"] == 0
    assert result["win_rate_pct"] is None


def test_backtest_rejects_short_history():
    result = backtest_pool({"symbol": "SHORT"}, make_candles(50))
    assert result["status"] == "insufficient_history"
    assert result["trades"] == []
