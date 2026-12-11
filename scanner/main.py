from __future__ import annotations
import asyncio, json
from datetime import datetime, timezone
from scanner.providers.binance import BinanceProvider
from scanner.providers.gecko_terminal import GeckoTerminalProvider
from scanner.hunters.evaluators import evaluate_new
from config.settings import settings

async def run_scan():
    binance, gecko = BinanceProvider(timeout=settings.request_timeout_seconds), GeckoTerminalProvider(timeout=settings.request_timeout_seconds)
    results = await asyncio.gather(
        binance.fetch_usdt_tickers(settings.scan_limit_per_market, settings.min_quote_volume_usdt),
        gecko.fetch_solana_new_pools(settings.scan_limit_per_market),
        return_exceptions=True)
    assets=[]; errors=[]
    for result in results:
        if isinstance(result, Exception): errors.append(f'{type(result).__name__}: {result}')
        else: assets.extend(result)
    signals=[evaluate_new(a) for a in assets]
    signals.sort(key=lambda s:(s.vetoed, s.opportunity_score, s.confidence_score), reverse=True)
    return {'status':'partial' if errors else 'ok','generated_at':datetime.now(timezone.utc).isoformat(),'asset_count':len(assets),'signals':[s.model_dump(mode='json') for s in signals[:50]],'errors':errors}

if __name__ == '__main__':
    result=asyncio.run(run_scan())
    import os
    os.makedirs('web',exist_ok=True)
    with open('web/latest.json','w',encoding='utf-8') as output:
        json.dump(result,output,indent=2,ensure_ascii=False)
    print(json.dumps({'status':result['status'],'asset_count':result['asset_count'],'errors':result['errors']},indent=2,ensure_ascii=False))
