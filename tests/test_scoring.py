from scanner.scoring import build_signal
from scanner.models import Asset, Hunter, Market

def asset():
    return Asset(asset_id='binance:ABCUSDT',symbol='ABC',market=Market.BINANCE_SPOT,source='test')

def test_unknown_security_caps_confidence():
    signal=build_signal(asset(),Hunter.NEW,opportunity=80,risk=20,security=None,data_confidence=90)
    assert signal.confidence_score<=35

def test_critical_failure_vetoes_signal():
    signal=build_signal(asset(),Hunter.NEW,opportunity=90,risk=10,security=0,data_confidence=90,critical_security_failure=True)
    assert signal.vetoed is True
