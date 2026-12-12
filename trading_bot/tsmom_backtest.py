from __future__ import annotations

"""Fetch current liquid Binance USD-M universe and run daily Donchian TSMOM research."""
import csv, io, json, time, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from trading_bot.portfolio_tsmom import DailyBar, portfolio_backtest

BASE="https://fapi.binance.com"
VISION="https://data.binance.vision/data/futures/um/monthly/klines"
EXCLUDE={"USDCUSDT","BUSDUSDT","TUSDUSDT","FDUSDUSDT","USDPUSDT","USTCUSDT"}
LEVERAGED=("UPUSDT","DOWNUSDT","BULLUSDT","BEARUSDT")


def get_json(url):
    req=Request(url,headers={"User-Agent":"ALTCOIN-HUNTER-research/1.0"})
    with urlopen(req,timeout=25) as response:
        return json.loads(response.read())


def liquid_universe(limit=20):
    info=get_json(BASE+"/fapi/v1/exchangeInfo")
    tickers=get_json(BASE+"/fapi/v1/ticker/24hr")
    active={x["symbol"] for x in info["symbols"]
            if x.get("status")=="TRADING" and x.get("contractType")=="PERPETUAL"
            and x.get("quoteAsset")=="USDT" and x.get("symbol") not in EXCLUDE
            and not x.get("symbol","").endswith(LEVERAGED)}
    ranked=sorted((x for x in tickers if x.get("symbol") in active),
                  key=lambda x:float(x.get("quoteVolume",0)),reverse=True)
    return [(x["symbol"],float(x.get("quoteVolume",0))) for x in ranked[:limit]]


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
            ts=int(float(row[0]))
            vals=[float(v) for v in row[1:6]]
        except (ValueError,TypeError): continue
        out.append(DailyBar(ts,*vals))
    return out


def load_symbol(symbol,start,end):
    rows=[]
    months=list(month_keys(start,end))
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures=[pool.submit(archive_month,symbol,m) for m in months]
        for future in as_completed(futures): rows.extend(future.result())
    unique={b.timestamp:b for b in rows if int(start.timestamp()*1000)<=b.timestamp<=int(end.timestamp()*1000)}
    return [unique[k] for k in sorted(unique)]


def main():
    now=datetime.now(timezone.utc)
    end=datetime(now.year,now.month,1,tzinfo=timezone.utc)-timedelta(milliseconds=1)
    start=end-timedelta(days=730)+timedelta(milliseconds=1)
    universe=liquid_universe(20)
    print("BINANCE USD-M TOP-20 BY CURRENT 24H QUOTE VOLUME")
    data,volume,skipped={}, {}, {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs={pool.submit(load_symbol,s,start,end):s for s,_ in universe}
        for future in as_completed(jobs):
            symbol=jobs[future]
            try:
                rows=future.result()
                if len(rows)<180: skipped[symbol]=f"only {len(rows)} daily bars"; continue
                data[symbol]=rows
                volume[symbol]=dict(universe)[symbol]
                print(f"LOADED {symbol}: {len(rows)} daily bars")
            except Exception as exc:
                skipped[symbol]=f"{type(exc).__name__}: {exc}"
    if len(data)<15:
        raise SystemExit(f"Only {len(data)} symbols have sufficient history; need >=15. Skipped={skipped}")
    report=portfolio_backtest(data,start_equity=10000,fee=0.0005,slippage=0.0005,
                              risk_fraction=0.003,max_positions=8,max_gross_fraction=1.0)
    report.update({"exchange":"Binance USD-M perpetuals","timeframe":"1d",
                   "window_start":start.isoformat(),"window_end":end.isoformat(),
                   "requested_universe":[s for s,_ in universe],
                   "tested_symbols":sorted(data),"symbol_24h_quote_volume_usdt":volume,
                   "skipped_symbols":skipped,
                   "universe_selection":"current top 20 active USDT perpetuals by 24h quote volume; survivorship bias applies",
                   "data_source":"official Binance Vision monthly daily kline archives",
                   "funding_included":False,
                   "limitations":["Historical funding is not yet included in this TSMOM report.",
                                  "Today's top-20 universe applied retrospectively creates survivorship bias.",
                                  "No liquidation, queue-position, partial-fill or order-book simulation.",
                                  "Signals fill at next daily open; 5 bps fee and 5 bps slippage per side."]})
    Path("tsmom-results").mkdir(exist_ok=True)
    Path("tsmom-results/report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    with Path("tsmom-results/trades.csv").open("w",newline="",encoding="utf-8") as f:
        fields=["symbol","side","entry","exit","net_pnl","reason"]
        writer=csv.DictWriter(f,fieldnames=fields); writer.writeheader()
        writer.writerows(report["trade_log"])
    print("TSMOM_REPORT",json.dumps({k:v for k,v in report.items() if k!="trade_log"},indent=2))


if __name__=="__main__":
    main()
