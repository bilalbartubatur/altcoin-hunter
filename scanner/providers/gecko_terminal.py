from __future__ import annotations
import httpx
from datetime import datetime, timezone
from scanner.models import Asset, Market

class GeckoTerminalProvider:
    def __init__(self, base_url: str = "https://api.geckoterminal.com/api/v2", timeout: float = 15):
        self.base_url, self.timeout = base_url.rstrip("/"), timeout

    async def fetch_solana_new_pools(self, limit: int = 50) -> list[Asset]:
        url = f"{self.base_url}/networks/solana/new_pools"
        async with httpx.AsyncClient(timeout=self.timeout, headers={"Accept": "application/json;version=20230302"}) as client:
            response = await client.get(url, params={"page": 1})
            response.raise_for_status()
            payload = response.json()
        assets = []
        for item in payload.get("data", [])[:limit]:
            attrs = item.get("attributes", {})
            base = attrs.get("base_token_price_usd")
            try:
                price = float(base) if base is not None else None
                liquidity = float(attrs.get("reserve_in_usd") or 0)
                volume = float((attrs.get("volume_usd") or {}).get("h24") or 0)
            except (TypeError, ValueError):
                continue
            created = attrs.get("pool_created_at")
            try:
                created_at = datetime.fromisoformat(created.replace("Z", "+00:00")) if created else None
            except (ValueError, AttributeError):
                created_at = None
            pool_address = attrs.get("address") or item.get("id", "").split("_")[-1]
            token_address = attrs.get("base_token_address")
            if not token_address or not pool_address:
                continue
            assets.append(Asset(asset_id=f"solana:{token_address}", symbol=(attrs.get("name") or "UNKNOWN").split("/")[0].strip(),
                                market=Market.SOLANA_DEX, address=token_address, price_usd=price,
                                liquidity_usd=liquidity, volume_24h_usd=volume,
                                pair_created_at=created_at, source="geckoterminal"))
        return assets
