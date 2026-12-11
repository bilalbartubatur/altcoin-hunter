from __future__ import annotations

def ema(values: list[float], period: int) -> float | None:
    if period<=0 or len(values)<period: return None
    alpha=2/(period+1); result=sum(values[:period])/period
    for value in values[period:]: result=alpha*value+(1-alpha)*result
    return result

def rsi(values: list[float], period: int=14) -> float | None:
    if period<=0 or len(values)<=period: return None
    changes=[b-a for a,b in zip(values[:-1],values[1:])]
    gains=[max(x,0) for x in changes[-period:]]; losses=[max(-x,0) for x in changes[-period:]]
    avg_gain=sum(gains)/period; avg_loss=sum(losses)/period
    if avg_loss==0: return 100.0 if avg_gain else 50.0
    return 100-100/(1+avg_gain/avg_loss)

def atr(candles: list[dict],period: int=14) -> float | None:
    if period<=0 or len(candles)<=period: return None
    trs=[]
    for prev,cur in zip(candles[:-1],candles[1:]):
        trs.append(max(cur["high"]-cur["low"],abs(cur["high"]-prev["close"]),abs(cur["low"]-prev["close"])))
    return sum(trs[-period:])/period

def relative_volume(candles: list[dict],period: int=20) -> float | None:
    if period<=0 or len(candles)<=period: return None
    baseline=sum(c["volume"] for c in candles[-period-1:-1])/period
    return candles[-1]["volume"]/baseline if baseline>0 else None

def adx(candles: list[dict],period: int=14) -> float | None:
    if period<=0 or len(candles)<period*2+1: return None
    plus=[]; minus=[]; tr=[]
    for prev,cur in zip(candles[:-1],candles[1:]):
        up=cur["high"]-prev["high"]; down=prev["low"]-cur["low"]
        plus.append(up if up>down and up>0 else 0.0); minus.append(down if down>up and down>0 else 0.0)
        tr.append(max(cur["high"]-cur["low"],abs(cur["high"]-prev["close"]),abs(cur["low"]-prev["close"])))
    dx=[]
    for i in range(len(tr)-period+1):
        trn=sum(tr[i:i+period])
        if trn<=0: continue
        p=100*sum(plus[i:i+period])/trn; m=100*sum(minus[i:i+period])/trn
        dx.append(100*abs(p-m)/(p+m) if p+m else 0.0)
    return sum(dx[-period:])/len(dx[-period:]) if dx else None
