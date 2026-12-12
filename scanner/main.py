from __future__ import annotations
import asyncio,json,os
from datetime import datetime,timezone
from scanner.providers.binance import BinanceProvider
from scanner.providers.midas import MidasUniverseProvider
from scanner.hunters.evaluators import evaluate_technical
from scanner.models import Hunter
from scanner.performance import update_performance
from scanner.paper import update_paper_portfolio
from config.settings import settings


async def _technical(provider,asset,semaphore,benchmark_candles=None):
    async with semaphore:
        try:
            candles=await provider.fetch_klines(asset.symbol+"USDT",interval="1h",limit=220)
            return [evaluate_technical(asset,candles,h,benchmark_candles=benchmark_candles)
                    for h in (Hunter.BREAKOUT,Hunter.TREND,Hunter.RECOVERY)]
        except Exception as exc:
            return {"error":f"{asset.symbol}: {type(exc).__name__}: {exc}"}


async def run_scan():
    binance=BinanceProvider(base_url=settings.binance_base_url,timeout=settings.request_timeout_seconds)
    midas=MidasUniverseProvider(timeout=settings.request_timeout_seconds)
    errors=[]; source_status={}
    try:
        midas_symbols=await midas.fetch_symbols()
        source_status["midas_universe"]="ok"
    except Exception as exc:
        midas_symbols=set()
        source_status["midas_universe"]="error"
        errors.append(f"midas_universe: {type(exc).__name__}: {exc}")

    midas_assets=[]
    if midas_symbols:
        try:
            midas_assets=await binance.fetch_usdt_tickers(
                settings.midas_scan_limit,settings.min_quote_volume_usdt,
                allowed_symbols=midas_symbols)
            source_status["midas_market_data"]="ok" if midas_assets else "partial"
            if not midas_assets:
                errors.append("No Midas-universe assets matched Binance USDT market-data coverage and volume filter.")
        except Exception as exc:
            source_status["midas_market_data"]="error"
            errors.append(f"midas_market_data: {type(exc).__name__}: {exc}")
    else:
        source_status["midas_market_data"]="not_available"

    benchmark_candles=None
    if midas_assets:
        try:
            benchmark_candles=await binance.fetch_klines("BTCUSDT",interval="1h",limit=220)
            if len(benchmark_candles)<60:
                raise RuntimeError("BTC benchmark has fewer than 60 closed candles")
        except Exception as exc:
            errors.append(f"BTC benchmark: {type(exc).__name__}: {exc}")

    semaphore=asyncio.Semaphore(8)
    technical=await asyncio.gather(*[
        _technical(binance,a,semaphore,benchmark_candles) for a in midas_assets])
    signals=[]
    for item in technical:
        if isinstance(item,dict):
            errors.append(item["error"])
        else:
            signals.extend(item)

    signals.sort(key=lambda s:(not s.vetoed,s.opportunity_score,s.confidence_score),reverse=True)
    midas_uncovered=midas_symbols-{a.symbol for a in midas_assets}
    all_signal_dicts=[s.model_dump(mode="json") for s in signals]
    signal_dicts=all_signal_dicts[:250]
    status="ok" if source_status.get("midas_universe")=="ok" and source_status.get("midas_market_data")=="ok" and signals and not errors and not midas_uncovered else "partial"
    top_by_hunter = {}
    for hunter in (Hunter.BREAKOUT,Hunter.TREND,Hunter.RECOVERY):
        ranked = sorted(
            [signal for signal in signals if signal.hunter == hunter],
            key=lambda signal:(not signal.vetoed,signal.opportunity_score,signal.confidence_score),
            reverse=True,
        )
        top_by_hunter[hunter.value] = [signal.model_dump(mode="json") for signal in ranked[:5]]

    return {
        "schema_version":4,"status":status,"generated_at":datetime.now(timezone.utc).isoformat(),
        "asset_count":len(midas_assets),"signal_count":len(signals),"source_status":source_status,
        "security_coverage":{"checked":0,"not_assessed":len(signals),
            "note":"Token contract security is not assessed for this centralized-exchange market-data universe."},
        "midas_universe_count":len(midas_symbols),"midas_market_data_count":len(midas_assets),
        "midas_uncovered_count":len(midas_uncovered),"midas_uncovered_symbols":sorted(midas_uncovered)[:100],
        "errors":errors[:30],"signals":signal_dicts,
        "paper_trading":update_paper_portfolio(all_signal_dicts),
        "top_by_hunter":top_by_hunter,
    }


if __name__=="__main__":
    result=asyncio.run(run_scan())
    os.makedirs("web",exist_ok=True)
    result["performance"]=update_performance(result["signals"])
    with open("web/latest.json","w",encoding="utf-8") as f:
        json.dump(result,f,indent=2,ensure_ascii=False)
    print(json.dumps({k:result[k] for k in (
        "status","asset_count","signal_count","source_status","security_coverage","performance","errors")},
        indent=2,ensure_ascii=False))
