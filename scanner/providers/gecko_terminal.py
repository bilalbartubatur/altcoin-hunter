from __future__ import annotations
import httpx
from datetime import datetime, timezone
from scanner.models import Asset, Market

class GeckoTerminalProvider:
    def __init__(self, base_url: str = "https://api.geckoterminal.com/api/v2", timeout: float = 15):
        self.base_url,self.timeout=base_url.rstrip("/"),timeout

    async def fetch_solana_new_pools(self, limit: int = 50) -> list[Asset]:
        url=f"{self.base_url}/networks/solana/new_pools"
        async with httpx.AsyncClient(timeout=self.timeout,headers={"Accept":"application/json;version=20230302","User-Agent":"altcoin-hunter/0.2"}) as client:
            response=await client.get(url,params={"page":1,"include":"base_token"})
            response.raise_for_status(); payload=response.json()
        included={x.get("id"):x.get("attributes",{}) for x in payload.get("included",[]) if x.get("type")=="token"}
        assets=[]
        for item in payload.get("data",[])[:limit]:
            attrs=item.get("attributes",{})
            rel=((item.get("relationships") or {}).get("base_token") or {}).get("data") or {}
            token=included.get(rel.get("id"),{})
            token_address=token.get("address") or (rel.get("id","").split("_",1)[-1] if rel.get("id") else None)
            try:
                price=float(attrs["base_token_price_usd"]) if attrs.get("base_token_price_usd") else None
                liquidity=float(attrs.get("reserve_in_usd") or 0)
                volume=float((attrs.get("volume_usd") or {}).get("h24") or 0)
            except (TypeError,ValueError):
                continue
            created=attrs.get("pool_created_at")
            try: created_at=datetime.fromisoformat(created.replace("Z","+00:00")) if created else None
            except (ValueError,AttributeError): created_at=None
            if not token_address: continue
            symbol=token.get("symbol") or (attrs.get("name") or "UNKNOWN").split("/")[0].strip()
            name=token.get("name")
            assets.append(Asset(asset_id=f"solana:{token_address}",symbol=symbol,name=name,market=Market.SOLANA_DEX,
                address=token_address,price_usd=price,liquidity_usd=liquidity,volume_24h_usd=volume,
                pair_created_at=created_at,source="geckoterminal"))
        return assets
