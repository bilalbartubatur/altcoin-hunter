from __future__ import annotations
import time
import httpx
from scanner.models import Asset, Market

class BinanceProvider:
    """Unauthenticated Binance public market-data client."""
    def __init__(self, base_url: str = "https://data-api.binance.vision", timeout: float = 15):
        self.base_url, self.timeout = base_url.rstrip("/"), timeout

    async def _get(self, path: str, params: dict | None = None):
        async with httpx.AsyncClient(timeout=self.timeout, headers={"User-Agent":"altcoin-hunter/0.3"}) as client:
            response = await client.get(f"{self.base_url}{path}", params=params)
            response.raise_for_status()
            return response.json()

    async def fetch_usdt_tickers(self, limit: int = 100, min_quote_volume: float = 100_000, allowed_symbols: set[str] | None = None, market: Market = Market.BINANCE_SPOT) -> list[Asset]:
        rows = await self._get("/api/v3/ticker/24hr")
        assets=[]
        leveraged_suffixes=("UPUSDT","DOWNUSDT","BULLUSDT","BEARUSDT")
        for row in rows:
            symbol=str(row.get("symbol",""))
            if not symbol.endswith("USDT") or symbol.endswith(leveraged_suffixes):
                continue
            try:
                quote_volume=float(row.get("quoteVolume",0)); price=float(row.get("lastPrice",0)); change=float(row.get("priceChangePercent",0))
            except (TypeError,ValueError):
                continue
            if quote_volume < min_quote_volume or price <= 0: continue
            base=symbol[:-4]
            if allowed_symbols is not None and base not in allowed_symbols: continue
            prefix="midas" if market==Market.MIDAS_KRIPTO else "binance"
            source="binance_proxy" if market==Market.MIDAS_KRIPTO else "binance"
            assets.append(Asset(asset_id=f"{prefix}:{base}",symbol=base,market=market,quote="USDT",
                price_usd=price,volume_24h_usd=quote_volume,price_change_24h_pct=change,source=source))
        return sorted(assets,key=lambda a:a.volume_24h_usd or 0,reverse=True)[:limit]

    async def fetch_klines(self, symbol: str, interval: str = "1h", limit: int = 220) -> list[dict]:
        rows=await self._get("/api/v3/klines",{"symbol":symbol,"interval":interval,"limit":limit})
        candles=[]; now_ms=int(time.time()*1000)
        for row in rows:
            try:
                close_time=int(row[6])
                # Never calculate a signal from Binance's still-forming candle.
                if close_time >= now_ms:
                    continue
                candles.append({"open_time":int(row[0]),"close_time":close_time,"open":float(row[1]),"high":float(row[2]),
                    "low":float(row[3]),"close":float(row[4]),"volume":float(row[5]),
                    "quote_volume":float(row[7]),"trades":int(row[8]),
                    "taker_buy_base":float(row[9]),"taker_buy_quote":float(row[10])})
            except (TypeError,ValueError,IndexError):
                continue
        return candles
