import pytest

from trading_bot.portfolio_tsmom import DailyBar, atr, donchian, direction_signal, size_position, funding_cost
from trading_bot.relative_value import pair_spread_signal, okx_post_only_params, validate_post_only


def bars(closes):
    return [DailyBar(i*86400000, c, c*1.01, c*0.99, c, 1000) for i,c in enumerate(closes)]


def test_donchian_excludes_current_candle():
    data = bars([100+i for i in range(60)])
    hi, lo = donchian(data, 20)
    assert hi == max(x.high for x in data[-21:-1])
    assert lo == min(x.low for x in data[-21:-1])


def test_tsmom_requires_both_breakout_lookbacks():
    data = bars([100.0]*361)
    data[-1] = DailyBar(data[-1].timestamp, 100, 130, 99, 125, 1000)
    assert direction_signal(data) == 1


def test_atr_and_position_sizing_are_positive_and_capped():
    data = bars([100+i for i in range(30)])
    value = atr(data, 14)
    qty = size_position(10_000, 100, value)
    assert value > 0 and qty > 0
    assert qty*100 <= 1_500


def test_pair_signal_emits_mean_reversion_legs():
    import numpy as np
    rng = np.random.default_rng(42)
    n = 240
    walk = np.cumsum(rng.normal(0, 0.01, n))
    residual = np.zeros(n)
    for i in range(1, n):
        residual[i] = 0.6*residual[i-1] + rng.normal(0, 0.004)
    a = (np.exp(4+walk)).tolist()
    b = (np.exp(2+1.2*walk+residual)).tolist()
    b[-1] *= np.exp(0.04)
    sig = pair_spread_signal("A/USDT", "B/USDT", a, b, lookback=180, z_window=60)
    assert sig is not None
    assert sig.side_a == "SHORT" and sig.side_b == "LONG"


def test_okx_order_is_post_only_and_guard_rejects_taker():
    params = okx_post_only_params()
    assert params["postOnly"] is True
    validate_post_only(params)
    with pytest.raises(ValueError):
        validate_post_only({"postOnly": False})


def test_funding_cashflow_sign_is_correct_for_long_and_short():
    events = [(100, 0.001), (200, -0.0005)]
    long_cost = funding_cost(events, 50, 150, 100, 2, 1)
    short_cost = funding_cost(events, 50, 150, 100, 2, -1)
    assert long_cost == pytest.approx(0.2)
    assert short_cost == pytest.approx(-0.2)



def test_multihorizon_donchian_requires_minimum_vote_count():
    data = bars([100.0]*361)
    data[-1] = DailyBar(data[-1].timestamp, 100, 130, 99, 125, 1000)
    assert direction_signal(data, lookbacks=(20, 55, 100, 180, 360), min_votes=3) == 1
    with pytest.raises(ValueError):
        direction_signal(data, lookbacks=(20, 55, 100, 180, 360), min_votes=6)
