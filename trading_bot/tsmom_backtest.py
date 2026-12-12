from __future__ import annotations

"""Fetch liquid Binance USD-M candidates from Vision archives and run daily TSMOM."""
import csv, io, json, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from trading_bot.portfolio_tsmom import DailyBar, portfolio_backtest

VISION="https://data.binance.vision/data/futures/um/monthly/klines"
FUNDING_VISION="https://data.binance.vision/data/futures/um/monthly/fundingRate"
CANDIDATES=[
 "BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT","XRPUSDT","DOGEUSDT","ADAUSDT",
 "TRXUSDT","LINKUSDT","AVAXUSDT","LTCUSDT","BCHUSDT","DOTUSDT","NEARUSDT",
 "SUIUSDT","APTUSDT","ARBUSDT","OPUSDT","FILUSDT","ETCUSDT","ATOMUSDT",
 "UNIUSDT","INJUSDT","AAVEUSDT","ICPUSDT","XLMUSDT","XMRUSDT","1000PEPEUSDT"
]


def month_keys(start,end):
    current=start.replace(day=1)
    last=end.replace(day=1)
    while current<=last:
        yield current.strftime("%Y-%m")
        if current.month==12: current=current.replace(year=current.year+1,month=1)
        else: current=current.replace(month=current.month+1)


def archive_month(symbol,month):
    url=f"{VISION}/{symbol}/1d/{symbol}-1d-{month}.zip"
    req=Request(url,headers={"User-Agent":"ALTCOIN-HUNTER-research/1.0"})
    try:
        with urlopen(req,timeout=35) as response: payload=response.read()
    except HTTPError as exc:
        if exc.code==404: return []
        raise
    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        name=next((n for n in zf.namelist() if n.endswith(".csv")),None)
        if not name: return []
        raw=zf.read(name).decode("utf-8-sig")
    out=[]
    for row in csv.reader(io.StringIO(raw)):
        if len(row)<6: continue
        try:
            ts=int(float(row[0])); vals=[float(v) for v in row[1:6]]
        except (ValueError,TypeError): continue
        out.append(DailyBar(ts,*vals))
    return out


def load_symbol(symbol,start,end):
    rows=[]
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs=[pool.submit(archive_month,symbol,m) for m in month_keys(start,end)]
        for future in as_completed(jobs): rows.extend(future.result())
    lo,hi=int(start.timestamp()*1000),int(end.timestamp()*1000)
    unique={b.timestamp:b for b in rows if lo<=b.timestamp<=hi}
    return [unique[k] for k in sorted(unique)]


def archive_funding_month(symbol,month):
    url=f"{FUNDING_VISION}/{symbol}/{symbol}-fundingRate-{month}.zip"
    req=Request(url,headers={"User-Agent":"ALTCOIN-HUNTER-research/1.0"})
    try:
        with urlopen(req,timeout=35) as response: payload=response.read()
    except HTTPError as exc:
        if exc.code==404: return []
        raise
    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        name=next((n for n in zf.namelist() if n.endswith(".csv")),None)
        if not name: return []
        raw=zf.read(name).decode("utf-8-sig")
    rows=list(csv.reader(io.StringIO(raw)))
    if not rows: return []
    header=[x.strip().lower() for x in rows[0]]
    if "calc_time" in header and "last_funding_rate" in header:
        ti,ri=header.index("calc_time"),header.index("last_funding_rate")
        body=rows[1:]
    else:
        ti,ri,body=0,2,rows
    out=[]
    for row in body:
        if len(row)<=max(ti,ri): continue
        try: out.append((int(float(row[ti])),float(row[ri])))
        except (ValueError,TypeError): continue
    return out


def rank_universe(data,limit=20):
    ranked=[]
    for symbol,rows in data.items():
        turnover=sum(x.close*x.volume for x in rows[-30:])
        ranked.append((symbol,turnover))
    return sorted(ranked,key=lambda x:x[1],reverse=True)[:limit]


def main():
    now=datetime.now(timezone.utc)
    end=datetime(now.year,now.month,1,tzinfo=timezone.utc)-timedelta(milliseconds=1)
    start=end-timedelta(days=730)+timedelta(milliseconds=1)
    print(f"BINANCE VISION DAILY WINDOW {start.isoformat()} -> {end.isoformat()}",flush=True)
    print(f"Downloading {len(CANDIDATES)} liquid USDT perpetual candidates",flush=True)
    available,skipped={},{}
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs={pool.submit(load_symbol,s,start,end):s for s in CANDIDATES}
        for future in as_completed(jobs):
            symbol=jobs[future]
            try:
                rows=future.result()
                if len(rows)<180:
                    skipped[symbol]=f"only {len(rows)} daily bars"
                else:
                    available[symbol]=rows
                    print(f"LOADED {symbol}: {len(rows)} daily bars",flush=True)
            except Exception as exc:
                skipped[symbol]=f"{type(exc).__name__}: {exc}"
    universe=rank_universe(available,20)
    data={symbol:available[symbol] for symbol,_ in universe}
    turnover=dict(universe)
    if len(data)<15:
        raise SystemExit(f"Only {len(data)} symbols have sufficient history; need >=15. Skipped={skipped}")
    params={"start_equity":10000,"fee":0.0005,"slippage":0.0005,
            "risk_fraction":0.003,"max_positions":8,"max_gross_fraction":1.0}
    # Historical Binance funding settlements; positive rates cost longs and credit shorts.
    funding_tasks={}
    funding_events={symbol:[] for symbol in data}
    with ThreadPoolExecutor(max_workers=10) as pool:
        for symbol in data:
            for month in month_keys(start,end):
                funding_tasks[pool.submit(archive_funding_month,symbol,month)]=(symbol,month)
        for future in as_completed(funding_tasks):
            symbol,_month=funding_tasks[future]
            funding_events[symbol].extend(future.result())
    for symbol in funding_events:
        funding_events[symbol]=sorted(set(funding_events[symbol]))
    funding_coverage=sum(bool(v) for v in funding_events.values())
    print(f"FUNDING SETTLEMENTS: {sum(len(v) for v in funding_events.values())} events across {funding_coverage}/{len(data)} symbols",flush=True)
    params["funding_events"]=funding_events
    report=portfolio_backtest(data,**params)
    all_dates=sorted({bar.timestamp for rows in data.values() for bar in rows})
    cutoff=all_dates[int(len(all_dates)*0.75)]
    warmup_ms=365*86400_000
    ins_data={sym:[bar for bar in rows if bar.timestamp<cutoff] for sym,rows in data.items()}
    oos_data={sym:[bar for bar in rows if bar.timestamp>=cutoff-warmup_ms] for sym,rows in data.items()}
    ins_data={sym:rows for sym,rows in ins_data.items() if len(rows)>=180}
    oos_data={sym:rows for sym,rows in oos_data.items() if len(rows)>=180}
    ins=portfolio_backtest(ins_data,**params)
    oos=portfolio_backtest(oos_data,**params)
    report["validation_periods"]={
      "in_sample":{"cutoff_exclusive":datetime.fromtimestamp(cutoff/1000,timezone.utc).isoformat(),
                   **{k:v for k,v in ins.items() if k!="trade_log"}},
      "out_of_sample":{"entry_window_start":datetime.fromtimestamp(cutoff/1000,timezone.utc).isoformat(),
                       "warmup_start":datetime.fromtimestamp((cutoff-warmup_ms)/1000,timezone.utc).isoformat(),
                       "warmup_days":365,
                       "trades_after_warmup":oos["trades"],
                       **{k:v for k,v in oos.items() if k!="trade_log"}}
    }
    # Cost stress: double both commission and slippage relative to the base case.
    stress_params={**params,"fee":0.0010,"slippage":0.0010}
    stress_full=portfolio_backtest(data,**stress_params)
    stress_ins=portfolio_backtest(ins_data,**stress_params)
    stress_oos=portfolio_backtest(oos_data,**stress_params)
    report["cost_stress_2x"]={
      "fee_per_side":stress_params["fee"],
      "slippage_per_side":stress_params["slippage"],
      "full_window":{k:v for k,v in stress_full.items() if k!="trade_log"},
      "in_sample":{k:v for k,v in stress_ins.items() if k!="trade_log"},
      "out_of_sample":{k:v for k,v in stress_oos.items() if k!="trade_log"}
    }
    report.update({
      "exchange":"Binance USD-M perpetuals","timeframe":"1d",
      "window_start":start.isoformat(),"window_end":end.isoformat(),
      "requested_universe":CANDIDATES,"tested_symbols":sorted(data),
      "trailing_30d_quote_turnover_usdt":turnover,"skipped_symbols":skipped,
      "universe_selection":"top 20 available symbols from fixed USDT perpetual candidate set, ranked by trailing 30-day quote turnover",
      "strategy":"multi-horizon Donchian ensemble (20/55/100/180/360), minimum 3 directional breakout votes",
      "warmup_days":365,
      "data_source":"official Binance Vision monthly daily kline archives",
      "funding_included":funding_coverage>0,
      "funding_events":sum(len(v) for v in funding_events.values()),
      "funding_symbol_coverage":funding_coverage,
      "limitations":[
       "Funding cashflows use entry notional as a proxy for mark notional at each settlement.",
       "Fixed candidate universe and today's liquidity ranking create survivorship/selection bias.",
       "No liquidation, order-book queue, partial-fill or market-impact simulation.",
       "Signals fill at next daily open; fee and slippage are each 5 bps per side."
      ]
    })
    Path("tsmom-results").mkdir(exist_ok=True)
    Path("tsmom-results/report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    with Path("tsmom-results/trades.csv").open("w",newline="",encoding="utf-8") as f:
        fields=["symbol","side","entry","exit","net_pnl","funding_cost","reason"]
        writer=csv.DictWriter(f,fieldnames=fields); writer.writeheader()
        writer.writerows(report["trade_log"])
    print("TSMOM_REPORT",json.dumps({k:v for k,v in report.items() if k!="trade_log"},indent=2),flush=True)


if __name__=="__main__":
    main()
