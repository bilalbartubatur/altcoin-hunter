from __future__ import annotations

"""Cointegration-screened pairs research and OKX post-only parameter guard."""
from dataclasses import dataclass
from itertools import combinations
from math import log
from statistics import mean, pstdev


@dataclass(frozen=True)
class PairSignal:
    leg_a: str
    leg_b: str
    side_a: str
    side_b: str
    zscore: float
    hedge_ratio: float
    entry_threshold: float
    exit_threshold: float
    cointegration_pvalue: float


def _ols(x: list[float], y: list[float]) -> tuple[float, float]:
    if len(x)!=len(y) or len(x)<3:
        raise ValueError("paired series must have equal length >= 3")
    mx,my=mean(x),mean(y)
    var=sum((v-mx)**2 for v in x)
    if var<=0: raise ValueError("constant pair series")
    beta=sum((a-mx)*(b-my) for a,b in zip(x,y))/var
    return my-beta*mx,beta


def cointegration_pvalue(closes_a: list[float], closes_b: list[float]) -> float:
    """Engle-Granger two-step test on log prices; lower p-value is stronger evidence."""
    if len(closes_a)!=len(closes_b) or len(closes_a)<80:
        raise ValueError("cointegration test requires equal series with >=80 observations")
    if any(v<=0 for v in closes_a+closes_b):
        raise ValueError("prices must be positive")
    from statsmodels.tsa.stattools import coint
    _stat,pvalue,_critical=coint([log(v) for v in closes_a],
                                  [log(v) for v in closes_b],trend="c",autolag="aic")
    return float(pvalue)


def screen_pairs(price_series: dict[str,list[float]], lookback: int=180,
                 max_pvalue: float=0.05) -> list[dict]:
    """Rank all eligible pairs by Engle-Granger p-value on the same trailing window."""
    if lookback<80 or not 0<max_pvalue<1:
        raise ValueError("invalid cointegration screen configuration")
    found=[]
    for a,b in combinations(sorted(price_series),2):
        x,y=price_series[a][-lookback:],price_series[b][-lookback:]
        if len(x)!=lookback or len(y)!=lookback:
            continue
        try: p=cointegration_pvalue(x,y)
        except (ValueError,ZeroDivisionError): continue
        if p<=max_pvalue:
            found.append({"leg_a":a,"leg_b":b,"pvalue":p})
    return sorted(found,key=lambda row:row["pvalue"])


def pair_spread_signal(symbol_a: str, symbol_b: str, closes_a: list[float],
                       closes_b: list[float], lookback: int=180,
                       z_window: int=60, entry_z: float=2.0,
                       exit_z: float=0.5, max_pvalue: float=0.05) -> PairSignal | None:
    """Trade residual extremes only after a fresh Engle-Granger cointegration screen."""
    if len(closes_a)!=len(closes_b) or len(closes_a)<lookback+z_window:
        return None
    a,b=closes_a[-lookback:],closes_b[-lookback:]
    if any(v<=0 for v in a+b): return None
    pvalue=cointegration_pvalue(a,b)
    if pvalue>max_pvalue: return None
    intercept,beta=_ols([log(v) for v in a],[log(v) for v in b])
    residuals=[log(y)-intercept-beta*log(x)
               for x,y in zip(closes_a[-lookback-z_window:],closes_b[-lookback-z_window:])]
    recent=residuals[-z_window:]
    sd=pstdev(recent)
    if sd<=1e-12: return None
    z=(recent[-1]-mean(recent))/sd
    if z>=entry_z:
        return PairSignal(symbol_a,symbol_b,"SHORT","LONG",z,beta,entry_z,exit_z,pvalue)
    if z<=-entry_z:
        return PairSignal(symbol_a,symbol_b,"LONG","SHORT",z,beta,entry_z,exit_z,pvalue)
    return None


def okx_post_only_params() -> dict:
    """CCXT OKX create_order params: maker-only; unfilled orders must be cancelled/repriced."""
    return {"postOnly":True,"tdMode":"cross"}


def validate_post_only(params: dict) -> None:
    if params.get("postOnly") is not True:
        raise ValueError("maker-only safety: OKX postOnly=True is mandatory")
