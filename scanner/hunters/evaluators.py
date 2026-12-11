from __future__ import annotations
from scanner.indicators import ema, rsi, atr, relative_volume
from scanner.models import Asset, Hunter
from scanner.scoring import build_signal

def evaluate_new(asset: Asset, now=None):
    age_hours = None
    if asset.pair_created_at:
        from datetime import datetime, timezone
        age_hours = max(0, (datetime.now(timezone.utc)-asset.pair_created_at).total_seconds()/3600)
    reasons=[]; warnings=[]
    liq=asset.liquidity_usd or 0; vol=asset.volume_24h_usd or 0
    opportunity=min(100, (min(liq/100_000,1)*30)+(min(vol/max(liq,1),3)/3*25)+(25 if age_hours is not None and age_hours < 24 else 0)+(20 if asset.price_usd else 0))
    if age_hours is not None and age_hours < 24: reasons.append('Pool age is under 24 hours.')
    if liq < 20_000: warnings.append('Low pool liquidity; slippage and exit risk may be high.')
    if liq <= 0: warnings.append('Liquidity is missing or zero.')
    if not asset.address: warnings.append('Token contract/mint address is missing.')
    confidence=65 if asset.pair_created_at and asset.address and liq > 0 else 30
    return build_signal(asset,Hunter.NEW,opportunity=opportunity,risk=100-min(100,liq/2000),security=None,data_confidence=confidence,reasons=reasons,warnings=warnings)

def evaluate_technical(asset: Asset, candles: list[dict], hunter: Hunter):
    closes=[float(c['close']) for c in candles]
    if len(closes)<60:
        return build_signal(asset,hunter,opportunity=0,risk=70,security=None,data_confidence=0,warnings=['At least 60 candles are required; insufficient data.'])
    last=closes[-1]; e20=ema(closes,20); e50=ema(closes,50); e100=ema(closes,100)
    rv=relative_volume(candles); vol_score=min(100,(rv or 0)*35)
    rs=rsi(closes) or 50; volatility=atr(candles) or 0
    risk=min(100,(volatility/last*100*8) if last else 100)
    reasons=[]; warnings=[]; opportunity=0
    if hunter == Hunter.BREAKOUT:
        resistance=max(c['high'] for c in candles[-21:-1])
        broken=last>resistance
        opportunity=(35 if broken else 0)+(vol_score*.35)+(max(0,min(30,(rs-50)*1.5)))
        if broken: reasons.append('Close is above the prior 20-candle high.')
        else: warnings.append('No confirmed 20-candle resistance break.')
        if (rv or 0)<1.5: warnings.append('Breakout volume is below 1.5x baseline.')
    elif hunter == Hunter.TREND:
        aligned=last>e20>e50 and e50>e100
        opportunity=(45 if aligned else 0)+(vol_score*.25)+(max(0,min(30,(rs-50)*1.2)))
        if aligned: reasons.append('Price and moving averages show bullish alignment.')
        else: warnings.append('Bullish EMA alignment is absent.')
    else:
        recovered=last>e20 and rs>40
        opportunity=(35 if recovered else 0)+(vol_score*.2)+(max(0,30-abs(rs-50))*.8)
        if recovered: reasons.append('Price reclaimed EMA20 with RSI above 40.')
        else: warnings.append('Recovery confirmation is not present.')
        if rs<30: warnings.append('RSI remains oversold; reversal is unconfirmed.')
    if (rv or 0)<1: warnings.append('Volume is below its recent average.')
    return build_signal(asset,hunter,opportunity=opportunity,risk=risk,security=None,data_confidence=55,reasons=reasons,warnings=warnings)
