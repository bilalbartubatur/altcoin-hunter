from datetime import datetime,timezone,timedelta
from scanner.hunters.evaluators import evaluate_new,evaluate_technical
from scanner.models import Asset,Hunter,Market

def new_asset():
    return Asset(asset_id="midas:TEST",symbol="TEST",market=Market.MIDAS_KRIPTO,address="test-contract",
        price_usd=1.0,liquidity_usd=50000,volume_24h_usd=100000,
        pair_created_at=datetime.now(timezone.utc)-timedelta(hours=2),source="test")

def binance_asset():
    return Asset(asset_id="binance:TESTUSDT",symbol="TEST",market=Market.BINANCE_SPOT,price_usd=10,source="test")

def candles(n=220):
    rows=[]
    for i in range(n):
        price=10+i*.02
        rows.append({"open":price-.01,"high":price+.05,"low":price-.05,"close":price,
            "volume":100+i%7,"taker_buy_base":60,"taker_buy_quote":600})
    return rows

def test_new_security_report_maps_risk_to_security_score():
    signal=evaluate_new(new_asset(),security_report={"score_normalised":20,"risks":[]})
    assert signal.security_score==80
    assert not signal.vetoed

def test_new_critical_risk_is_vetoed():
    signal=evaluate_new(new_asset(),security_report={"score_normalised":95,"risks":[{"name":"critical flag"}]})
    assert signal.vetoed

def test_new_unknown_security_is_not_approved():
    signal=evaluate_new(new_asset())
    assert signal.security_score is None
    assert signal.confidence_score<=35

def test_all_technical_hunters_return_typed_signals():
    for hunter in (Hunter.BREAKOUT,Hunter.TREND,Hunter.RECOVERY):
        signal=evaluate_technical(binance_asset(),candles(),hunter)
        assert signal.hunter==hunter
        assert 0<=signal.opportunity_score<=100

def test_technical_hunter_uses_btc_relative_strength():
    benchmark=[{"high":10.1,"low":9.9,"close":10,"volume":100,"taker_buy_base":50} for _ in range(220)]
    signal=evaluate_technical(binance_asset(),candles(),Hunter.TREND,benchmark_candles=benchmark)
    assert any("Outperformed BTC" in reason for reason in signal.reasons)
