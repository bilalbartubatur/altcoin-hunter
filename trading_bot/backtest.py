from __future__ import annotations

import csv, io, json, os, time, zipfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from pathlib import Path

from trading_bot.core import Candle, evaluate, position_size
from trading_bot.controls import RiskGuard, TripleBarrierConfig

# Fixed, disclosed universe; this is not survivorship-bias-free.
SYMBOLS = [
    "BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT",
]
DAYS = int(os.getenv("BACKTEST_DAYS", "730"))
START_EQUITY = float(os.getenv("BACKTEST_EQUITY", "10000"))
RISK = float(os.getenv("RISK_PER_TRADE", "0.005"))
MAX_POSITIONS = int(os.getenv("MAX_POSITIONS", "2"))
FEE = float(os.getenv("BACKTEST_FEE", "0.0005"))       # 5 bps per side
SLIPPAGE = float(os.getenv("BACKTEST_SLIPPAGE", "0.0005")) # 5 bps per side
RESEARCH_MODE = os.getenv("BACKTEST_MODE", "research").lower() == "research"
MAX_PAGES = int(os.getenv("BACKTEST_MAX_PAGES", "100"))
BARRIERS = TripleBarrierConfig(max_holding_hours=int(os.getenv("MAX_HOLDING_HOURS", "36")))
MAX_DRAWDOWN_LOCK = float(os.getenv("MAX_DRAWDOWN_LOCK", "0.12"))


def month_keys(start_ms, end_ms):
    current = datetime.fromtimestamp(start_ms / 1000, timezone.utc).replace(day=1)
    last = datetime.fromtimestamp(end_ms / 1000, timezone.utc).replace(day=1)
    while current <= last:
        yield current.strftime("%Y-%m")
        if current.month == 12:
            current = current.replace(year=current.year + 1, month=1)
        else:
            current = current.replace(month=current.month + 1)


def download_archive_rows(url):
    """Download and unpack one official Binance Vision CSV archive."""
    request = Request(url, headers={"User-Agent": "ALTCOIN-HUNTER-backtest/1.0"})
    try:
        with urlopen(request, timeout=45) as response:
            payload = response.read()
    except HTTPError as exc:
        raise RuntimeError(f"Binance Vision archive unavailable ({exc.code}): {url}") from exc
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        csv_names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if not csv_names:
            raise RuntimeError(f"Archive contains no CSV: {url}")
        with archive.open(csv_names[0]) as raw:
            content = raw.read().decode("utf-8-sig")
    return list(csv.reader(io.StringIO(content)))


def fetch_monthly_klines(symbol, timeframe, since, end_ms):
    """Read official Binance USD-M monthly kline ZIPs and clip to the test window."""
    market = symbol.replace("/", "").replace(":USDT", "")
    rows = []
    for year_month in month_keys(since, end_ms):
        url = (
            "https://data.binance.vision/data/futures/um/monthly/klines/"
            f"{market}/{timeframe}/{market}-{timeframe}-{year_month}.zip"
        )
        for row in download_archive_rows(url):
            if len(row) < 6:
                continue
            try:
                timestamp = int(float(row[0]))
                values = [float(value) for value in row[1:6]]
            except (TypeError, ValueError):
                continue  # Skip an optional CSV header.
            if since <= timestamp <= end_ms:
                rows.append([timestamp, *values])
        time.sleep(0.05)
    rows.sort(key=lambda item: item[0])
    deduped = {row[0]: row for row in rows}
    return [deduped[key] for key in sorted(deduped)]


def fetch_monthly_funding(symbol, since, end_ms):
    """Read actual Binance USD-M funding settlements from monthly Vision ZIPs."""
    market = symbol.replace("/", "").replace(":USDT", "")
    events = []
    for year_month in month_keys(since, end_ms):
        url = (
            "https://data.binance.vision/data/futures/um/monthly/fundingRate/"
            f"{market}/{market}-fundingRate-{year_month}.zip"
        )
        rows = download_archive_rows(url)
        if not rows:
            continue
        headers = [value.strip().lower() for value in rows[0]]
        if "calc_time" not in headers or "last_funding_rate" not in headers:
            # Some archive exports may omit the header; the official schema is
            # calc_time, funding_interval_hours, last_funding_rate.
            data_rows = rows
            time_index, rate_index = 0, 2
        else:
            time_index, rate_index = headers.index("calc_time"), headers.index("last_funding_rate")
            data_rows = rows[1:]
        for row in data_rows:
            if len(row) <= max(time_index, rate_index):
                continue
            try:
                timestamp = int(float(row[time_index]))
                rate = float(row[rate_index])
            except (TypeError, ValueError):
                continue
            if since <= timestamp <= end_ms:
                events.append({"timestamp": timestamp, "fundingRate": rate})
        time.sleep(0.05)
    events.sort(key=lambda item: item["timestamp"])
    deduped = {event["timestamp"]: event for event in events}
    events = [deduped[key] for key in sorted(deduped)]
    if not events:
        raise RuntimeError(f"no historical Binance funding archive rows returned for {symbol}")
    if events[0]["timestamp"] > since + 12 * 3600_000:
        raise RuntimeError(f"funding archive starts too late for {symbol}")
    if events[-1]["timestamp"] < end_ms - 12 * 3600_000:
        raise RuntimeError(f"funding archive ends too early for {symbol}")
    return events


def candles(rows):
    return [Candle(int(r[0]), *map(float, r[1:6])) for r in rows]


def funding_cost(events, entry_ts, exit_ts, entry_price, quantity, side):
    """Cash cost of actual funding events; positive means paid, negative means received."""
    direction = 1 if side == "LONG" else -1
    return sum(
        entry_price * quantity * float(event["fundingRate"]) * direction
        for event in events
        if entry_ts < event["timestamp"] <= exit_ts
    )


def candles(rows):
    return [Candle(int(r[0]), *map(float, r[1:6])) for r in rows]


def trade_net_pnl(gross_pnl, entry_fee, exit_fee, funding):
    """Net trade PnL after both entry/exit fees and funding."""
    return gross_pnl - entry_fee - exit_fee - funding




def summarize_trades(trades):
    """Return comparable net-PnL statistics grouped by side and symbol."""
    groups = defaultdict(list)
    for trade in trades:
        groups[trade["symbol"]].append(trade)
        groups[trade["side"]].append(trade)

    def metrics(items):
        winners = [x["net_pnl"] for x in items if x["net_pnl"] > 0]
        losers = [x["net_pnl"] for x in items if x["net_pnl"] <= 0]
        loss_total = abs(sum(losers))
        return {
            "trades": len(items),
            "net_pnl": round(sum(x["net_pnl"] for x in items), 4),
            "win_rate_pct": round(len(winners) / len(items) * 100, 2) if items else 0.0,
            "profit_factor": round(sum(winners) / loss_total, 4) if loss_total else None,
            "average_trade_net": round(sum(x["net_pnl"] for x in items) / len(items), 4) if items else 0.0,
        }

    sides = {key: metrics(value) for key, value in groups.items() if key in ("LONG", "SHORT")}
    symbols = {key: metrics(value) for key, value in groups.items() if key not in ("LONG", "SHORT")}
    return {"overall": metrics(trades), "by_side": sides, "by_symbol": symbols}


def main():
    # Use only complete UTC months so the 730-day window has fully published
    # Binance Vision OHLCV and funding archives (no region-blocked REST dependency).
    now = datetime.now(timezone.utc)
    end_dt = datetime(now.year, now.month, 1, tzinfo=timezone.utc) - timedelta(milliseconds=1)
    since_dt = end_dt - timedelta(days=DAYS) + timedelta(milliseconds=1)
    since, end_ms = int(since_dt.timestamp() * 1000), int(end_dt.timestamp() * 1000)
    print(f"BINANCE VISION WINDOW: {since_dt.isoformat()} -> {end_dt.isoformat()}", flush=True)
    data, skipped = {}, {}
    for symbol_index, symbol in enumerate(SYMBOLS, start=1):
        print(f"START DATA {symbol_index}/{len(SYMBOLS)} {symbol}", flush=True)
        try:
            raw1 = fetch_monthly_klines(symbol, "1h", since, end_ms)
            raw4 = fetch_monthly_klines(symbol, "4h", since, end_ms)
            funding = fetch_monthly_funding(symbol, since, end_ms)
            c1 = [bar for bar in candles(raw1) if bar.timestamp + 3600_000 <= end_ms + 1]
            c4 = [bar for bar in candles(raw4) if bar.timestamp + 4*3600_000 <= end_ms + 1]
            if len(c1) < 24 * 90 or len(c4) < 6 * 90:
                skipped[symbol] = f"insufficient history ({len(c1)} 1h, {len(c4)} 4h)"
                continue
            data[symbol] = (c1, c4, funding)
            print(f"DATA {symbol}: {len(c1)} 1h / {len(c4)} 4h", flush=True)
        except Exception as exc:
            skipped[symbol] = f"{type(exc).__name__}: {exc}"
            print(f"SKIP {symbol}: {skipped[symbol]}", flush=True)

    # Build timestamp-indexed closed candles. Signals use only bars available before
    # the next bar; entries occur at the following bar open.
    events = []
    for symbol, (one, four, _funding) in data.items():
        four_list = []
        j = 0
        for i in range(850, len(one)-1):
            closed_bar = one[i]
            while j < len(four) and four[j].timestamp + 4*3600_000 <= closed_bar.timestamp + 3600_000:
                four_list.append(four[j]); j += 1
            one_window = one[max(0, i - 299):i + 1]
            four_window = four_list[-300:]
            signal = evaluate(symbol, one_window, four_window) if len(four_window) >= 60 else None
            # Keep every hourly bar so positions are checked even without a fresh signal.
            events.append((one[i+1].timestamp, symbol, signal, one[i+1]))

    events.sort(key=lambda x: (x[0], x[1]))
    print(f"SIMULATION START: {len(events)} hourly events across {len(data)} symbols", flush=True)
    equity = START_EQUITY
    peak = equity
    max_dd = 0.0
    peak_mtm = equity
    max_dd_mtm = 0.0
    positions, trades = {}, []
    # Research mode disables only the permanent global DD lock so the full
    # chronological sample remains observable. Daily and per-side protections stay on.
    # The separate risk_capped workflow run applies the real 12% global lock.
    effective_max_drawdown = 0.999 if RESEARCH_MODE else MAX_DRAWDOWN_LOCK
    risk_guard = RiskGuard(START_EQUITY, daily_loss_limit=0.02, max_drawdown=effective_max_drawdown, max_positions=MAX_POSITIONS, max_total_notional_fraction=1.0)
    funding_by_symbol = {symbol: rows for symbol, (_one, _four, rows) in data.items()}
    last_prices = {}
    last_day, day_start = None, equity
    daily_locked = False

    def close_position(symbol, exit_price, timestamp, reason):
        nonlocal equity, peak, max_dd
        p = positions.pop(symbol)
        direction = 1 if p["side"] == "LONG" else -1
        fill = exit_price * (1 - SLIPPAGE if direction == 1 else 1 + SLIPPAGE)
        gross = (fill - p["entry"]) * p["qty"] * direction
        held_hours = max(1, (timestamp-p["entry_ts"]) / 3600_000)
        funding = funding_cost(funding_by_symbol.get(symbol, []), p["entry_ts"], timestamp, p["entry"], p["qty"], p["side"])
        exit_fee = fill * p["qty"] * FEE
        realized_delta = gross - exit_fee - funding
        net = trade_net_pnl(gross, p["entry_fee"], exit_fee, funding)
        # Entry fee was already deducted from equity when the position opened.
        equity += realized_delta
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak-equity)/peak if peak else 0)
        trades.append({"symbol":symbol,"side":p["side"],"entry_time":datetime.fromtimestamp(p["entry_ts"]/1000,timezone.utc).isoformat(),
                       "exit_time":datetime.fromtimestamp(timestamp/1000,timezone.utc).isoformat(),
                       "entry":p["entry"],"exit":fill,"qty":p["qty"],"gross_pnl":gross,
                       "fees":p["entry_fee"]+exit_fee,"funding_estimate":funding,"net_pnl":net,
                       "return_pct":net/(p["entry"]*p["qty"])*100,"reason":reason})
        risk_guard.record_close(p["side"], symbol, timestamp, reason, net)
        risk_guard.observe_equity(equity, timestamp)

    def update_mark_to_market(timestamp):
        nonlocal peak_mtm, max_dd_mtm
        marked_equity = equity
        for position_symbol, position in positions.items():
            mark = last_prices.get(position_symbol, position["entry"])
            direction = 1 if position["side"] == "LONG" else -1
            held_hours = max(0, (timestamp - position["entry_ts"]) / 3600_000)
            accrued_funding = funding_cost(funding_by_symbol.get(position_symbol, []), position["entry_ts"], timestamp, position["entry"], position["qty"], position["side"])
            estimated_exit_fee = mark * position["qty"] * FEE
            unrealized = (mark - position["entry"]) * position["qty"] * direction
            marked_equity += unrealized - accrued_funding - estimated_exit_fee
        peak_mtm = max(peak_mtm, marked_equity)
        max_dd_mtm = max(max_dd_mtm, (peak_mtm - marked_equity) / peak_mtm if peak_mtm else 0)

    def close_if_touched(symbol, bar, bar_open_ts):
        if symbol not in positions:
            return False
        position = positions[symbol]
        if position["side"] == "LONG":
            stop_hit, target_hit = bar.low <= position["stop"], bar.high >= position["target"]
        else:
            stop_hit, target_hit = bar.high >= position["stop"], bar.low <= position["target"]
        if stop_hit or target_hit:
            if stop_hit:
                exit_price = min(position["stop"], bar.open) if position["side"] == "LONG" else max(position["stop"], bar.open)
            else:
                exit_price = position["target"]
            close_position(symbol, exit_price, bar_open_ts + 3600_000,
                           "STOP" if stop_hit else "TARGET")
            return True
        return False

    for event_index, (ts, symbol, signal, nextbar) in enumerate(events, start=1):
        if event_index % 50000 == 0:
            print(f"SIMULATION PROGRESS: {event_index}/{len(events)} events", flush=True)
        last_prices[symbol] = nextbar.close
        day = datetime.fromtimestamp(ts/1000,timezone.utc).date().isoformat()
        if day != last_day:
            last_day, day_start, daily_locked = day, equity, False

        # First manage any open position for this symbol using OHLC; if stop and target
        # both touch in the same bar, assume stop was hit first (conservative).
        closed_this_bar = close_if_touched(symbol, nextbar, ts)
        if not closed_this_bar and symbol in positions:
            held_hours = (ts - positions[symbol]["entry_ts"]) / 3600000
            if held_hours >= BARRIERS.max_holding_hours:
                close_position(symbol, nextbar.open, ts, "TIME")
                closed_this_bar = True
        risk_guard.observe_equity(equity, ts)
        if equity <= day_start * (1 - 0.02):
            daily_locked = True
        if (signal is None or daily_locked or closed_this_bar or symbol in positions
                or not risk_guard.can_open(signal.side, symbol, ts, equity, positions)):
            update_mark_to_market(ts + 3600_000)
            continue
        # Only take next-open entries, not signal-close fills.
        entry = nextbar.open * (1 + SLIPPAGE if signal.side == "LONG" else 1 - SLIPPAGE)
        shift = entry - signal.entry
        stop = signal.stop + shift
        target = signal.target + shift
        qty = position_size(equity, RISK, entry, stop)
        if qty <= 0:
            update_mark_to_market(ts + 3600_000)
            continue
        entry_fee = entry * qty * FEE
        equity -= entry_fee
        positions[symbol] = {"side":signal.side,"entry":entry,"entry_ts":ts,"qty":qty,
                             "stop":stop,"target":target,"entry_fee":entry_fee}
        # The entry occurs at this candle open; its OHLC range can hit the new stop/target.
        close_if_touched(symbol, nextbar, ts)
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak-equity)/peak)
        update_mark_to_market(ts + 3600_000)

    # Close remaining positions at each symbol's last available close.
    for symbol in list(positions):
        last = data[symbol][0][-1]
        close_position(symbol, last.close, last.timestamp + 3600_000, "END_OF_TEST")
    peak = max(peak, equity)
    max_dd = max(max_dd, (peak-equity)/peak if peak else 0)
    final_ts = max((v[0][-1].timestamp + 3600_000 for v in data.values()), default=0)
    update_mark_to_market(final_ts)

    wins = [t for t in trades if t["net_pnl"] > 0]
    losses = [t for t in trades if t["net_pnl"] <= 0]
    gross_profit = sum(t["net_pnl"] for t in wins)
    gross_loss = abs(sum(t["net_pnl"] for t in losses))
    breakdown = summarize_trades(trades)
    oos_cutoff_ms = final_ts - int(DAYS * 0.25 * 86400_000)
    in_sample_trades, out_of_sample_trades = [], []
    for trade in trades:
        exit_ms = int(datetime.fromisoformat(trade["exit_time"]).timestamp() * 1000)
        (out_of_sample_trades if exit_ms >= oos_cutoff_ms else in_sample_trades).append(trade)
    report = {
        "trade_breakdown": breakdown,
        "validation_periods": {
            "in_sample": {"through_utc": datetime.fromtimestamp(oos_cutoff_ms/1000, timezone.utc).isoformat(),
                          "summary": summarize_trades(in_sample_trades)},
            "out_of_sample": {"from_utc": datetime.fromtimestamp(oos_cutoff_ms/1000, timezone.utc).isoformat(),
                              "summary": summarize_trades(out_of_sample_trades)},
            "note": "Chronological final 25% is reported separately; no parameter optimization is performed on it."
        },
        "status":"completed" if data else "no_data",
        "exchange":"Binance USD-M perpetual futures (official Binance Vision archives)",
        "period_days_requested":DAYS,
        "symbols_requested":SYMBOLS,
        "symbols_tested":list(data),
        "symbols_skipped":skipped,
        "candles_1h":sum(len(v[0]) for v in data.values()),
        "candles_4h":sum(len(v[1]) for v in data.values()),
        "start_equity":START_EQUITY,"end_equity":equity,
        "net_return_pct":(equity/START_EQUITY-1)*100,
        "max_drawdown_pct":max_dd*100,
        "max_drawdown_mark_to_market_pct":max_dd_mtm*100,
        "trades":len(trades),"win_rate_pct":(len(wins)/len(trades)*100 if trades else 0),
        "profit_factor":gross_profit/gross_loss if gross_loss else None,
        "average_trade_net":sum(t["net_pnl"] for t in trades)/len(trades) if trades else 0,
        "assumptions":{"risk_per_trade":RISK,"max_positions":MAX_POSITIONS,"daily_loss_lock_pct":2,"global_drawdown_lock_pct":effective_max_drawdown*100,"max_holding_hours":BARRIERS.max_holding_hours,"range_strategy":"single bounded mean reversion; no recursive grid/DCA",
                       "fee_per_side":FEE,"slippage_per_side":SLIPPAGE,
                       "funding_source":"historical Binance USD-M monthly fundingRate ZIP archives",
                       "entry":"next 1h open","intrabar_collision":"stop-first",
                       "funding":"historical Binance settlement rates; positive rates cost longs and benefit shorts; funding notional uses entry price approximation"},
        "drawdown_method":"Both realized-balance drawdown and approximate mark-to-market drawdown are reported. Mark-to-market includes estimated exit fees and historical funding settlements accrued using entry-notional approximation and the latest available close per symbol.",
        "risk_mode":"research_unlocked" if RESEARCH_MODE else "risk_capped",
        "global_drawdown_lock_pct":(effective_max_drawdown*100),
        "funding_events":sum(len(v[2]) for v in data.values()),
        "warning":"Fixed BTC/ETH/SOL universe; survivorship bias remains. Funding uses historical exchange events, but no liquidation model or order-book fill simulation is included. Results are not a live-performance guarantee.",
        "generated_at":datetime.now(timezone.utc).isoformat()
    }
    Path("backtest-results").mkdir(exist_ok=True)
    Path("backtest-results/report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    with open("backtest-results/trades.csv","w",newline="",encoding="utf-8") as f:
        fields=list(trades[0]) if trades else ["symbol","side","entry_time","exit_time","net_pnl"]
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(trades)
    print(json.dumps(report,indent=2), flush=True)


if __name__ == "__main__":
    main()
