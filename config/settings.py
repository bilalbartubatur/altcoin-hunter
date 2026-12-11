from pydantic import BaseModel,Field
class Settings(BaseModel):
    request_timeout_seconds:float=Field(default=20,gt=0,le=60)
    scan_limit_per_market:int=Field(default=80,ge=1,le=500)
    midas_scan_limit:int=Field(default=500,ge=1,le=500)
    min_quote_volume_usdt:float=Field(default=100_000,ge=0)
    max_data_age_minutes:int=Field(default=30,ge=1)
    binance_base_url:str="https://data-api.binance.vision"
    gecko_terminal_base_url:str="https://api.geckoterminal.com/api/v2"
    rugcheck_base_url:str="https://api.rugcheck.xyz/v1"
settings=Settings()
