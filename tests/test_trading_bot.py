from trading_bot.core import Candle, adx, atr, ema, position_size, rsi, evaluate
from trading_bot.paper import PaperBroker
from trading_bot.backtest import trade_net_pnl
from trading_bot.core import Signal


def test_ema_and_wilder_atr():
    assert ema([1, 2, 3, 4, 5], 3) > 3
    bars = [Candle(i, 10, 12, 9, 11, 100) for i in range(40)]
    assert atr(bars, 14) == 3


def test_wilder_rsi_and_adx_are_bounded():
    bars = [Candle(i, 100+i, 102+i, 99+i, 101+i, 100+i) for i in range(80)]
    value = rsi([c.close for c in bars])
    strength = adx(bars)
    assert 0 <= value <= 100
    assert 0 <= strength <= 100
    assert value > 90
    assert strength > 90


def test_position_size_respects_risk_and_notional_cap():
    qty = position_size(10_000, 0.005, 100, 98)
    assert qty > 0
    assert qty * 100 <= 5_000
    assert position_size(10_000, 0.03, 100, 98) == 0
    assert position_size(10_000, 0.005, 100, 98, 1.5) == 0


def test_paper_long_stop_and_short_target():
    broker = PaperBroker()
    long = Signal("BTC/USDT:USDT", "LONG", 80, 100, 98, 106, 1, ("test",))
    short = Signal("ETH/USDT:USDT", "SHORT", 80, 100, 102, 94, 1, ("test",))
    assert broker.open(long)
    assert broker.mark(long.symbol, 97) == "STOP"
    assert broker.open(short)
    assert broker.mark(short.symbol, 93) == "TARGET"
    assert not broker.positions


def test_paper_ohlc_stop_first_when_both_levels_touched():
    broker = PaperBroker()
    long = Signal("BTC/USDT:USDT", "LONG", 80, 100, 98, 106, 1, ())
    assert broker.open(long)
    bar = Candle(1, 100, 107, 97, 102, 1000)
    assert broker.mark(long.symbol, bar) == "STOP"


def test_paper_gap_through_stop_fills_at_open_before_slippage():
    broker = PaperBroker(slippage_rate=0.0)
    long = Signal("BTC/USDT:USDT", "LONG", 80, 100, 98, 106, 1, ())
    assert broker.open(long)
    gap_bar = Candle(1, 95, 97, 94, 96, 1000)
    assert broker.mark(long.symbol, gap_bar) == "STOP"
    assert broker.equity < 10_000


def test_position_limit_and_duplicate_protection():
    broker = PaperBroker(max_positions=1)
    a = Signal("A/USDT:USDT", "LONG", 80, 100, 98, 106, 1, ())
    b = Signal("B/USDT:USDT", "SHORT", 80, 100, 102, 94, 1, ())
    assert broker.open(a)
    assert not broker.open(a)
    assert not broker.open(b)


def test_insufficient_candles_produce_no_signal():
    bars = [Candle(i, 10, 11, 9, 10, 100) for i in range(30)]
    assert evaluate("BTC/USDT:USDT", bars, bars) is None


def test_backtest_trade_net_pnl_deducts_both_entry_and_exit_fees():
    assert trade_net_pnl(100, 2, 3, 1) == 94


def test_trade_summary_groups_by_side_and_symbol():
    from trading_bot.backtest import summarize_trades
    trades = [
        {"symbol": "BTC/USDT", "side": "LONG", "net_pnl": 10.0},
        {"symbol": "BTC/USDT", "side": "LONG", "net_pnl": -5.0},
        {"symbol": "ETH/USDT", "side": "SHORT", "net_pnl": 4.0},
    ]
    result = summarize_trades(trades)
    assert result["overall"]["trades"] == 3
    assert result["overall"]["net_pnl"] == 9.0
    assert result["by_side"]["LONG"]["net_pnl"] == 5.0
    assert result["by_side"]["SHORT"]["trades"] == 1
    assert result["by_symbol"]["BTC/USDT"]["trades"] == 2

def test_risk_guard_daily_lock_and_triple_barrier():
    from trading_bot.controls import RiskGuard, TripleBarrierConfig
    guard = RiskGuard(1000, daily_loss_limit=0.02)
    now = 1700000000000
    assert guard.can_open("LONG", "BTC", now, 1000, {})
    guard.observe_equity(979, now + 1)
    assert not guard.can_open("SHORT", "ETH", now + 2, 979, {})
    config = TripleBarrierConfig(take_profit_r=2, stop_loss_atr=1.5, max_holding_hours=24)
    assert config.max_holding_hours == 24


def test_risk_guard_locks_only_repeatedly_stopped_side():
    from trading_bot.controls import RiskGuard
    guard = RiskGuard(1000, stop_limit=3, cooldown_hours=2)
    now = 1700000000000
    for i in range(3):
        guard.record_close("SHORT", f"S{i}", now + i, "STOP", -5)
    assert not guard.can_open("SHORT", "NEW", now + 4, 985, {})
    assert guard.can_open("LONG", "NEW", now + 4, 985, {})



def test_historical_funding_is_directional_and_applied_only_while_open():
    from trading_bot.backtest import funding_cost
    events = [
        {"timestamp": 100, "fundingRate": 0.001},
        {"timestamp": 200, "fundingRate": -0.0005},
        {"timestamp": 300, "fundingRate": 0.002},
    ]
    # Long pays positive funding and receives negative funding.
    assert round(funding_cost(events, 100, 200, 100, 2, "LONG"), 8) == -0.1
    # Short receives positive funding and pays when the rate is negative.
    assert round(funding_cost(events, 100, 200, 100, 2, "SHORT"), 8) == 0.1
    # Event at entry time is excluded; event after exit is excluded.
    assert round(funding_cost(events, 200, 300, 100, 2, "LONG"), 8) == 0.4
