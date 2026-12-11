from __future__ import annotations
import httpx

class RugCheckProvider:
    """Read-only public RugCheck token summary client. Failures must remain UNKNOWN."""
    def __init__(self,base_url:str="https://api.rugcheck.xyz/v1",timeout:float=15,api_key:str|None=None):
        self.base_url=base_url.rstrip("/"); self.timeout=timeout; self.api_key=api_key

    async def fetch_summary(self,mint:str)->dict:
        headers={"Accept":"application/json","User-Agent":"altcoin-hunter/0.2"}
        if self.api_key: headers["X-API-KEY"]=self.api_key
        async with httpx.AsyncClient(timeout=self.timeout,headers=headers) as client:
            response=await client.get(f"{self.base_url}/tokens/{mint}/report/summary")
            response.raise_for_status()
            data=response.json()
        if not isinstance(data,dict): raise ValueError("Unexpected RugCheck response")
        return data
