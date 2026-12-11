from __future__ import annotations
from scanner.indicators import ema,rsi,atr,relative_volume,adx
from scanner.models import Asset,Hunter
from scanner.scoring import build_signal

def parse_rugcheck_report(report: dict | None):
    """Return provider-derived security score (higher is better), veto and evidence."""
    if not isinstance(report,dict):
        return None,False,["RugCheck report unavailable; security checks not completed."]
    raw=report.get("score_normalised")
    if not isinstance(raw,(int,float)) or isinstance(raw,bool) or not 0<=raw<=100:
        return None,False,["RugCheck response has no valid normalized score; security checks not completed."]
    risk=float(raw)
    warnings=[]
    risks=report.get("risks") or []
    if not isinstance(risks,list):
        risks=[]
        warnings.append("RugCheck risk details were malformed.")
    for item in risks[:8]:
        if not isinstance(item,dict): continue
        label=item.get("name") or item.get("description")
        level=str(item.get("level") or "").lower()
        if label: warnings.append(f"RugCheck ({level or 'finding'}): {label}")
    critical=risk>=60 or any(str(x.get("level","")).lower() in ("danger","critical") for x in risks if isinstance(x,dict))
    if risk>=40: warnings.append(f"RugCheck normalized risk is high ({risk:.0f}/100).")
    elif risk>=21: warnings.append(f"RugCheck normalized risk is elevated ({risk:.0f}/100).")
    return round(100-risk),critical,warnings

def evaluate_new(asset: Asset,now=None,security_report: dict | None = None, fallback_security=None, security_note: str | None = None):
    age_hours=None
    if asset.pair_created_at:
        from datetime import datetime,timezone
        age_hours=max(0,((now or datetime.now(timezone.utc))-asset.pair_created_at).total_seconds()/3600)
    liq=asset.liquidity_usd or 0; vol=asset.volume_24h_usd or 0
    turnover=vol/max(liq,1)
    opportunity=min(100,min(liq/100_000,1)*30+min(turnover,3)/3*25+(25 if age_hours is not None and age_hours<24 else 0)+(20 if asset.price_usd else 0))
    reasons=[]; warnings=[]
    if age_hours is not None and age_hours<24: reasons.append("Pool age is under 24 hours.")
    if liq<20_000: warnings.append("Low pool liquidity; slippage and exit risk may be high.")
    if liq<=0: warnings.append("Liquidity is missing or zero.")
    if not asset.address: warnings.append("Token contract/mint address is missing.")
    security_score,critical,security_warnings=parse_rugcheck_report(security_report)
    security_source="RUGCHECK" if security_score is not None else None
    warnings.extend(security_warnings)
    if security_score is None and fallback_security is not None:
        security_score,critical,fallback_warnings=fallback_security
        security_source="SOLANA_MINT_CHECK"
        warnings.append("Basic on-chain mint-authority check only; holder concentration, liquidity locks, honeypot and token extensions are not fully assessed.")
        if security_note: warnings.append("RugCheck unavailable; used Solana RPC fallback.")
        warnings.extend(fallback_warnings)
    confidence=65 if asset.pair_created_at and asset.address and liq>0 else 25
    if security_source=="SOLANA_MINT_CHECK": confidence=min(confidence,55)
    return build_signal(asset,Hunter.NEW,opportunity=opportunity,risk=100-min(100,liq/2000),security=security_score,
        data_confidence=confidence,reasons=reasons,warnings=warnings,critical_security_failure=critical,security_source=security_source)

def evaluate_technical(asset: Asset,candles: list[dict],hunter: Hunter,benchmark_candles: list[dict] | None = None):
    if len(candles)<60:
        return build_signal(asset,hunter,opportunity=0,risk=80,security=None,data_confidence=0,warnings=["At least 60 valid candles are required."])
    closes=[float(c["close"]) for c in candles]; last=closes[-1]
    e20=ema(closes,20); e50=ema(closes,50); e100=ema(closes,100)
    rv=relative_volume(candles); strength=rsi(closes) or 50; volatility=atr(candles) or 0; trend=adx(candles) or 0
    if not last or e20 is None or e50 is None:
        return build_signal(asset,hunter,opportunity=0,risk=100,security=None,data_confidence=0,warnings=["Indicator calculation unavailable."])
    vol_score=min(100,(rv or 0)*30); risk=min(100,volatility/last*800 if last else 100)
    relative_strength=None; btc_regime="unknown"
    if benchmark_candles and len(benchmark_candles)>=201 and len(candles)>=21:
        benchmark_closes=[float(x["close"]) for x in benchmark_candles]
        asset_return=(closes[-1]/closes[-21]-1)*100
        benchmark_return=(benchmark_closes[-1]/benchmark_closes[-21]-1)*100
        relative_strength=asset_return-benchmark_return
        btc_e50=ema(benchmark_closes,50); btc_e200=ema(benchmark_closes,200)
        if btc_e50 is not None and btc_e200 is not None:
            if benchmark_closes[-1]<btc_e50<btc_e200: btc_regime="bearish"
            elif benchmark_closes[-1]>btc_e50>btc_e200: btc_regime="bullish"
            else: btc_regime="mixed"
    reasons=[]; warnings=["On-chain token security is not assessed: no verified chain/contract mapping exists for this Midas asset."]; opportunity=0
    if hunter==Hunter.BREAKOUT:
        resistance=max(float(c["high"]) for c in candles[-21:-1])
        breakout=last>resistance
        pressure=candles[-1].get("taker_buy_base",0)/max(candles[-1].get("volume",0),1e-12)
        opportunity=(38 if breakout else 0)+vol_score*.25+max(0,min(20,(strength-50)*1.2))+(10 if trend>=20 else 0)+(7 if pressure>=.55 else 0)
        if breakout: reasons.append("Close broke above the previous 20-candle high.")
        else: warnings.append("No confirmed 20-candle breakout.")
        if (rv or 0)<1.5: warnings.append("Breakout volume is below 1.5x its 20-candle baseline.")
        if breakout and (rv or 0)<1: warnings.append("Possible low-volume false breakout.")
        if pressure<.45: warnings.append("Taker-buy pressure is weak.")
    elif hunter==Hunter.TREND:
        aligned=last>e20>e50 and (e100 is None or e50>e100)
        lows=[float(c["low"]) for c in candles]; highs=[float(c["high"]) for c in candles]
        higher_lows=min(lows[-5:])>min(lows[-10:-5])
        higher_highs=max(highs[-5:])>max(highs[-10:-5])
        structure=higher_lows and higher_highs
        opportunity=(42 if aligned else 0)+(12 if structure else 0)+vol_score*.18+min(20,max(0,(trend-15)*.7))+max(0,min(14,(strength-48)*.7))
        if aligned: reasons.append("Bullish EMA20/50/100 alignment.")
        else: warnings.append("Bullish EMA alignment is incomplete.")
        if structure: reasons.append("Recent swing structure confirms higher highs and higher lows.")
        else: warnings.append("Higher-high / higher-low structure is not confirmed.")
        if trend<18: warnings.append("Trend strength (ADX) is weak.")
    elif hunter==Hunter.RECOVERY:
        prior_low=min(float(c['low']) for c in candles[-15:-3])
        reclaimed=last>e20 and closes[-2]<=e20 and last>closes[-2]
        momentum=closes[-1]>closes[-3] and strength>42
        opportunity=(38 if reclaimed else 0)+(22 if momentum else 0)+vol_score*.18+max(0,20-abs(strength-52)*.7)
        if reclaimed: reasons.append("Price reclaimed EMA20 after trading below it.")
        else: warnings.append("EMA20 reclaim is not confirmed.")
        if momentum: reasons.append("Short-term momentum has turned upward.")
        if last<prior_low*1.02: warnings.append("Price remains close to the recent swing low; reversal may fail.")
        if strength<35: warnings.append("RSI remains deeply oversold.")
    else:
        return build_signal(asset,hunter,opportunity=0,risk=100,security=None,data_confidence=0,warnings=["Unsupported technical hunter."])
    if btc_regime=="bearish":
        opportunity -= 10
        warnings.append("BTC regime is bearish (price below EMA50 below EMA200); altcoin setups face elevated market-wide risk.")
    elif btc_regime=="bullish":
        opportunity += 3
        reasons.append("BTC regime is bullish (price above EMA50 above EMA200).")
    elif benchmark_candles:
        warnings.append("BTC regime is mixed; broad-market trend confirmation is absent.")
    if relative_strength is not None:
        opportunity += max(-8,min(8,relative_strength*.8))
        if relative_strength>=2: reasons.append(f"Outperformed BTC by {relative_strength:.1f}% over 20 candles.")
        elif relative_strength<=-2: warnings.append(f"Underperformed BTC by {abs(relative_strength):.1f}% over 20 candles.")
    else:
        warnings.append("BTC-relative strength unavailable.")
    if (rv or 0)<1: warnings.append("Volume is below its recent average.")

    # Confidence measures evidence quality and confirmation, not token security.
    confidence = 42.0
    confidence += min(10.0, len(candles) / 240 * 10)
    confidence += min(10.0, max(0.0, trend - 15) * 0.5)
    confidence += min(10.0, max(0.0, (rv or 0) - 0.8) * 5)
    if relative_strength is not None:
        confidence += max(-5.0, min(5.0, relative_strength * 0.25))
    if btc_regime == "bullish":
        confidence += 4
    elif btc_regime == "bearish":
        confidence -= 4
    elif btc_regime == "mixed":
        confidence -= 1
    confidence += min(10.0, len(reasons) * 2.5)
    technical_warnings = [w for w in warnings if not w.startswith("On-chain token security")
                          and not w.startswith("BTC regime is")
                          and not w.startswith("BTC-relative strength")]
    confidence -= min(12.0, len(technical_warnings) * 2.0)
    confidence = max(25, min(90, round(confidence)))
    signal=build_signal(asset,hunter,opportunity=opportunity,risk=risk,security=None,
        data_confidence=confidence,reasons=reasons,warnings=warnings,security_required=False)
    signal.atr_pct=round(volatility/last*100,4) if volatility>0 and last>0 else None
    return signal
