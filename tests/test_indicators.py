from scanner.indicators import ema,rsi,atr,relative_volume,adx

def test_ema_needs_enough_values(): assert ema([1,2],3) is None
def test_ema_flat_series(): assert ema([5.0]*25,20)==5.0
def test_rsi_flat_series_is_neutral(): assert rsi([5.0]*20)==50.0
def test_atr_positive():
    candles=[{"high":x+2,"low":x-2,"close":x} for x in range(1,20)]
    assert atr(candles,14)>0
def test_relative_volume():
    candles=[{"volume":10} for _ in range(21)]+[{"volume":20}]
    assert relative_volume(candles,20)==2
def test_adx_returns_value_for_directional_series():
    candles=[{"high":x+2,"low":x-1,"close":x+1} for x in range(1,50)]
    value=adx(candles,14)
    assert value is not None and 0<=value<=100
