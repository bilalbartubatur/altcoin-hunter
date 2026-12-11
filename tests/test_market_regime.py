from scanner.hunters.evaluators import evaluate_technical
from scanner.models import Asset, Hunter, Market

def test_bearish_btc_regime_is_explicitly_flagged():
    asset=Asset(asset_id="midas:ABC",symbol="ABC",market=Market.MIDAS_KRIPTO,source="test",price_usd=150)
    candles=[]
    benchmark=[]
    for i in range(220):
        close=100+i*0.2
        candles.append({"open":close-0.1,"high":close+1,"low":close-1,"close":close,"volume":100,"taker_buy_base":60})
        btc=300-i
        benchmark.append({"open":btc+0.2,"high":btc+1,"low":btc-1,"close":btc,"volume":100,"taker_buy_base":40})
    signal=evaluate_technical(asset,candles,Hunter.TREND,benchmark_candles=benchmark)
    assert any("BTC regime is bearish" in warning for warning in signal.warnings)
