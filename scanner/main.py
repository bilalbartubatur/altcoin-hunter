from __future__ import annotations
import asyncio,json,os
from datetime import datetime,timezone
from scanner.providers.binance import BinanceProvider
from scanner.providers.gecko_terminal import GeckoTerminalProvider
from scanner.providers.rugcheck import RugCheckProvider
from scanner.providers.solana_rpc import SolanaRpcProvider
from scanner.providers.midas import MidasUniverseProvider
from scanner.hunters.evaluators import evaluate_new,evaluate_technical
from scanner.models import Hunter,Market
from scanner.performance import update_performance
from scanner.paper import update_paper_portfolio
from config.settings import settings

async def _technical(provider,asset,semaphore,benchmark_candles=None):
    async with semaphore:
        try:
            candles=await provider.fetch_klines(asset.symbol+"USDT",interval="1h",limit=220)
            return [evaluate_technical(asset,candles,h,benchmark_candles=benchmark_candles) for h in (Hunter.BREAKOUT,Hunter.TREND,Hunter.RECOVERY)]
        except Exception as exc:
            return {"error":f"{asset.symbol}: {type(exc).__name__}: {exc}"}

async def _new_signal(provider,solana_provider,asset,semaphore):
    async with semaphore:
        try:
            report=await provider.fetch_summary(asset.address)
            return evaluate_new(asset,security_report=report)
        except Exception as rug_error:
            try:
                fallback=await solana_provider.fetch_mint_security(asset.address)
                return evaluate_new(asset,fallback_security=fallback,security_note=str(rug_error)[:160])
            except Exception as rpc_error:
                return evaluate_new(asset),f"{asset.symbol}: RugCheck and Solana RPC checks failed ({type(rug_error).__name__}; {type(rpc_error).__name__})."

async def run_scan():
    binance=BinanceProvider(base_url=settings.binance_base_url,timeout=settings.request_timeout_seconds)
    gecko=GeckoTerminalProvider(base_url=settings.gecko_terminal_base_url,timeout=settings.request_timeout_seconds)
    midas=MidasUniverseProvider(timeout=settings.request_timeout_seconds)
    universe_result,dex_result=await asyncio.gather(
        midas.fetch_symbols(),gecko.fetch_solana_new_pools(settings.scan_limit_per_market),return_exceptions=True)
    errors=[]; source_status={}; midas_symbols=set(); midas_assets=[]; dex_assets=[]
    if isinstance(universe_result,Exception):
        errors.append(f"midas_universe: {type(universe_result).__name__}: {universe_result}")
        source_status["midas_universe"]="error"
    else:
        midas_symbols=universe_result; source_status["midas_universe"]="ok"
        try:
            midas_assets=await binance.fetch_usdt_tickers(settings.midas_scan_limit,settings.min_quote_volume_usdt,allowed_symbols=midas_symbols,market=Market.MIDAS_KRIPTO)
            source_status["midas_market_data"]="ok" if midas_assets else "partial"
            if not midas_assets: errors.append("No Midas-universe assets matched Binance USDT market-data coverage and volume filter.")
        except Exception as exc:
            errors.append(f"midas_market_data: {type(exc).__name__}: {exc}")
            source_status["midas_market_data"]="error"
    if isinstance(dex_result,Exception):
        errors.append(f"geckoterminal: {type(dex_result).__name__}: {dex_result}"); source_status["geckoterminal"]="error"
    else:
        source_status["geckoterminal"]="ok"; dex_assets.extend(dex_result)
    assets=midas_assets+dex_assets
    rugcheck=RugCheckProvider(base_url=settings.rugcheck_base_url,timeout=settings.request_timeout_seconds)
    solana_rpc=SolanaRpcProvider(timeout=settings.request_timeout_seconds)
    security_semaphore=asyncio.Semaphore(2)
    new_results=await asyncio.gather(*[_new_signal(rugcheck,solana_rpc,a,security_semaphore) for a in dex_assets])
    signals=[]; security_errors=0
    for item in new_results:
        if isinstance(item,tuple):
            signals.append(item[0]); errors.append(item[1]); security_errors+=1
        else: signals.append(item)
    rugcheck_count=sum(s.security_source=="RUGCHECK" for s in signals if s.hunter==Hunter.NEW)
    mint_check_count=sum(s.security_source=="SOLANA_MINT_CHECK" for s in signals if s.hunter==Hunter.NEW)
    source_status["rugcheck"]="partial" if mint_check_count or security_errors else ("ok" if dex_assets else "not_needed")
    source_status["solana_rpc"]="partial" if security_errors else ("ok" if mint_check_count else "not_needed")
    benchmark_candles=None
    if midas_assets:
        try:
            benchmark_candles=await binance.fetch_klines("BTCUSDT",interval="1h",limit=220)
            if len(benchmark_candles)<60: raise RuntimeError("BTC benchmark has fewer than 60 closed candles")
        except Exception as exc:
            errors.append(f"BTC benchmark: {type(exc).__name__}: {exc}")
    semaphore=asyncio.Semaphore(8)
    technical=await asyncio.gather(*[_technical(binance,a,semaphore,benchmark_candles) for a in midas_assets])
    for item in technical:
        if isinstance(item,dict): errors.append(item["error"])
        else: signals.extend(item)
    signals.sort(key=lambda s:(not s.vetoed,s.opportunity_score,s.confidence_score),reverse=True)
    midas_uncovered=midas_symbols-{a.symbol for a in midas_assets}
    all_signal_dicts=[s.model_dump(mode="json") for s in signals]
    signal_dicts=all_signal_dicts[:250]
    security_checked=sum(s.security_score is not None for s in signals)
    security_unassessed=len(signals)-security_checked
    basic_security_count=sum(s.security_source=="SOLANA_MINT_CHECK" for s in signals)
    rugcheck_security_count=sum(s.security_source=="RUGCHECK" for s in signals)
    status="ok" if source_status and all(v in ("ok","not_needed") for v in source_status.values()) and assets and not errors and not midas_uncovered else "partial"
    return {"schema_version":3,"status":status,"generated_at":datetime.now(timezone.utc).isoformat(),
        "asset_count":len(assets),"signal_count":len(signals),"source_status":source_status,
        "security_coverage":{"checked":security_checked,"rugcheck":rugcheck_security_count,"basic_mint_check":basic_security_count,"not_assessed":security_unassessed},
        "midas_universe_count":len(midas_symbols),"midas_market_data_count":len(midas_assets),
        "midas_uncovered_count":len(midas_uncovered),"midas_uncovered_symbols":sorted(midas_uncovered)[:100],
        "errors":errors[:30],"signals":signal_dicts,
        "top_by_hunter":{h.value:[s.model_dump(mode="json") for s in sorted([x for x in signals if x.hunter==h],key=lambda x:(not x.vetoed,x.opportunity_score,x.confidence_score),reverse=True)[:5]] for h in Hunter}}

if __name__=="__main__":
    result=asyncio.run(run_scan()); os.makedirs("web",exist_ok=True)
    result["performance"]=update_performance(result["signals"])
    result["paper_trading"]=update_paper_portfolio(all_signal_dicts)
    with open("web/latest.json","w",encoding="utf-8") as f: json.dump(result,f,indent=2,ensure_ascii=False)
    print(json.dumps({k:result[k] for k in ("status","asset_count","signal_count","source_status","security_coverage","performance","errors")},indent=2,ensure_ascii=False))
