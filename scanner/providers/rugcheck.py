from __future__ import annotations
import asyncio
import httpx

class RugCheckProvider:
    """Read-only cached RugCheck summary client for Solana mint addresses."""
    def __init__(self,base_url:str="https://api.rugcheck.xyz/v1",timeout:float=20,api_key:str|None=None):
        self.base_url=base_url.rstrip("/"); self.timeout=timeout; self.api_key=api_key

    async def fetch_summary(self,mint:str)->dict:
        if not mint or len(mint)<32 or len(mint)>50:
            raise ValueError("Invalid Solana mint address")
        headers={"Accept":"application/json","User-Agent":"altcoin-hunter/0.3"}
        if self.api_key: headers["X-API-KEY"]=self.api_key
        last_error=None
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=self.timeout,headers=headers,follow_redirects=True) as client:
                    response=await client.get(f"{self.base_url}/tokens/{mint}/report/summary",params={"cacheOnly":"true"})
                    # A cache miss is not a security failure. Retry once without cacheOnly
                    # so RugCheck can return/regenerate a normal report when available.
                    if response.status_code == 404:
                        response=await client.get(f"{self.base_url}/tokens/{mint}/report/summary")
                if response.status_code in (429,500,502,503,504) and attempt<2:
                    await asyncio.sleep(1.5*(attempt+1)); continue
                response.raise_for_status()
                data=response.json()
                if not isinstance(data,dict): raise ValueError("Unexpected RugCheck response type")
                score=data.get("score_normalised")
                if not isinstance(score,(int,float)) or isinstance(score,bool) or not 0<=score<=100:
                    raise ValueError("RugCheck response missing valid score_normalised (0-100)")
                if not isinstance(data.get("risks",[]),list):
                    raise ValueError("RugCheck risks field is not a list")
                return data
            except (httpx.TimeoutException,httpx.TransportError) as exc:
                last_error=exc
                if attempt<2:
                    await asyncio.sleep(1.5*(attempt+1)); continue
                raise
        if last_error: raise last_error
        raise RuntimeError("RugCheck request failed")
