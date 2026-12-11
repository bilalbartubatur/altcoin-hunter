from __future__ import annotations
import asyncio
import httpx

SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"

def parse_mint_account(payload: dict | None):
    """Basic on-chain mint-authority assessment; not a full token audit."""
    if not isinstance(payload, dict):
        raise ValueError("Solana RPC returned an invalid response.")
    if payload.get("error"):
        raise ValueError(f"Solana RPC error: {payload['error']}")
    value=(payload.get("result") or {}).get("value")
    if not isinstance(value,dict):
        raise ValueError("Mint account does not exist on Solana.")
    owner=value.get("owner")
    if owner not in (SPL_TOKEN_PROGRAM,TOKEN_2022_PROGRAM):
        raise ValueError("Address is not owned by a recognized Solana token program.")
    data=value.get("data")
    if not isinstance(data,dict) or not isinstance(data.get("parsed"),dict):
        raise ValueError("Solana RPC did not return parsed mint data.")
    parsed=data["parsed"]
    if parsed.get("type")!="mint":
        raise ValueError("Solana account is not a mint account.")
    info=parsed.get("info")
    if not isinstance(info,dict) or info.get("isInitialized") is not True:
        raise ValueError("Mint state is missing or not initialized.")
    mint_authority=info.get("mintAuthority")
    freeze_authority=info.get("freezeAuthority")
    warnings=[]
    score=100
    if mint_authority:
        score-=25
        warnings.append("Mint authority is active; additional tokens may still be minted.")
    else:
        warnings.append("Mint authority is revoked according to the finalized RPC account state.")
    if freeze_authority:
        score-=35
        warnings.append("Freeze authority is active; token accounts may be frozen.")
    else:
        warnings.append("Freeze authority is revoked according to the finalized RPC account state.")
    if owner==TOKEN_2022_PROGRAM:
        score=min(score,65)
        warnings.append("Token-2022 program detected; extension-specific risks were not fully inspected.")
    return max(0,score),False,warnings

class SolanaRpcProvider:
    """Read-only finalized Solana mint-account checks via public JSON-RPC."""
    def __init__(self,endpoint:str="https://api.mainnet-beta.solana.com",timeout:float=15):
        self.endpoint=endpoint; self.timeout=timeout

    async def fetch_mint_security(self,mint:str):
        if not mint or len(mint)<32 or len(mint)>50:
            raise ValueError("Invalid Solana mint address.")
        body={"jsonrpc":"2.0","id":1,"method":"getAccountInfo",
              "params":[mint,{"encoding":"jsonParsed","commitment":"finalized"}]}
        last_error=None
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=self.timeout,headers={"Content-Type":"application/json","User-Agent":"altcoin-hunter/0.3"}) as client:
                    response=await client.post(self.endpoint,json=body)
                if response.status_code in (429,500,502,503,504) and attempt<2:
                    await asyncio.sleep(1.5*(attempt+1)); continue
                response.raise_for_status()
                return parse_mint_account(response.json())
            except (httpx.TimeoutException,httpx.TransportError) as exc:
                last_error=exc
                if attempt<2:
                    await asyncio.sleep(1.5*(attempt+1)); continue
                raise
        if last_error: raise last_error
        raise RuntimeError("Solana RPC request failed.")
