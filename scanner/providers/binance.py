from __future__ import annotations
import httpx
from scanner.models import Asset, Market

class BinanceProvider:
    def __init__(self, base_url: str = "https://api.binance.com", timeout: float = 15):
        self.base_url, self.timeout = base_url.rstrip("/"), timeout

    async def fetch_usdt_tickers(self, limit: int = 100, min_quote_volume: float = 100_000) -> list[Asset]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(f"{self.base_url}/api/v3/ticker/24hr")
            response.raise_for_status()
            rows = response.json()
        assets = []
        for row in rows:
            symbol = str(row.get("symbol", ""))
            if not symbol.endswith("USDT") or symbol.endswith(("UPUSDT", "DOWNUSDT", "BULLUSDT", "BEARUSDT")):
                continue
            try:
                quote_volume = float(row.get("quoteVolume", 0))
                price = float(row.get("lastPrice", 0))
                change = float(row.get("priceChangePercent", 0))
            except (TypeError, ValueError):
                continue
            if quote_volume < min_quote_volume or price <= 0:
                continue
            base = symbol[:-4]
            assets.append(Asset(asset_id=f"binance:{symbol}", symbol=base, market=Market.BINANCE_SPOT,
                                quote="USDT", price_usd=price, volume_24h_usd=quote_volume,
                                price_change_24h_pct=change, source="binance"))
        return sorted(assets, key=lambda a: a.volume_24h_usd or 0, reverse=True)[:limit]
