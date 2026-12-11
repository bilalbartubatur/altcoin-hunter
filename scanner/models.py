from __future__ import annotations
from datetime import datetime, timezone
from enum import StrEnum
from pydantic import BaseModel, Field

class Hunter(StrEnum):
    NEW = "NEW"
    BREAKOUT = "BREAKOUT"
    TREND = "TREND"
    RECOVERY = "RECOVERY"

class Market(StrEnum):
    BINANCE_SPOT = "BINANCE_SPOT"
    MIDAS_KRIPTO = "MIDAS_KRIPTO"
    SOLANA_DEX = "SOLANA_DEX"

class Asset(BaseModel):
    asset_id: str
    symbol: str
    name: str | None = None
    market: Market
    address: str | None = None
    quote: str | None = None
    price_usd: float | None = None
    liquidity_usd: float | None = None
    volume_24h_usd: float | None = None
    price_change_24h_pct: float | None = None
    pair_created_at: datetime | None = None
    data_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    source: str

class Signal(BaseModel):
    asset: Asset
    hunter: Hunter
    opportunity_score: int = Field(ge=0, le=100)
    risk_score: int = Field(ge=0, le=100)
    security_score: int | None = Field(default=None, ge=0, le=100)
    security_status: str = "NOT_ASSESSED"
    security_source: str | None = None
    confidence_score: int = Field(ge=0, le=100)
    atr_pct: float | None = Field(default=None, ge=0, le=100)
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    vetoed: bool = False
    scanned_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
