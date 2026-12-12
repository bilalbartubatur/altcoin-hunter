from __future__ import annotations

"""Research-only cointegration pairs engine and OKX post-only order parameter guard."""
from dataclasses import dataclass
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


def _ols(x: list[float], y: list[float]) -> tuple[float, float]:
    if len(x) != len(y) or len(x) < 3:
        raise ValueError("paired series must have equal length >= 3")
    mx, my = mean(x), mean(y)
    var = sum((v-mx)**2 for v in x)
    if var <= 0:
        raise ValueError("constant pair series")
    beta = sum((a-mx)*(b-my) for a,b in zip(x,y))/var
    return my-beta*mx, beta


def pair_spread_signal(symbol_a: str, symbol_b: str, closes_a: list[float],
                       closes_b: list[float], lookback: int = 180,
                       z_window: int = 60, entry_z: float = 2.0,
                       exit_z: float = 0.5) -> PairSignal | None:
    """OLS hedge ratio + rolling residual z-score. Cointegration p-value must be screened separately."""
    if len(closes_a) != len(closes_b) or len(closes_a) < lookback + z_window:
        return None
    a, b = closes_a[-lookback:], closes_b[-lookback:]
    if any(v <= 0 for v in a+b):
        return None
    intercept, beta = _ols([__import__('math').log(v) for v in a],
                           [__import__('math').log(v) for v in b])
    residuals = [__import__('math').log(y)-intercept-beta*__import__('math').log(x)
                 for x,y in zip(closes_a[-lookback-z_window:], closes_b[-lookback-z_window:])]
    recent = residuals[-z_window:]
    sd = pstdev(recent)
    if sd <= 1e-12:
        return None
    z = (recent[-1]-mean(recent))/sd
    if z >= entry_z:
        return PairSignal(symbol_a, symbol_b, "SHORT", "LONG", z, beta, entry_z, exit_z)
    if z <= -entry_z:
        return PairSignal(symbol_a, symbol_b, "LONG", "SHORT", z, beta, entry_z, exit_z)
    return None


def okx_post_only_params() -> dict:
    """CCXT OKX create_order params: enforce post-only; caller must handle unfilled/cancelled orders."""
    return {"postOnly": True, "tdMode": "cross"}


def validate_post_only(params: dict) -> None:
    if params.get("postOnly") is not True:
        raise ValueError("maker-only safety: OKX postOnly=True is mandatory")
