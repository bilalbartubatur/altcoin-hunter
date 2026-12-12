from __future__ import annotations

"""Daily multi-lookback Donchian time-series momentum portfolio research engine.

Signals use completed daily candles and are filled at the next session open.
This module never submits exchange orders.
"""
from dataclasses import dataclass
from statistics import mean


@dataclass(frozen=True)
class DailyBar:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass
class Position:
    side: int
    entry: float
    qty: float
    stop: float
    highest: float
    lowest: float
    entry_fee: float
    entry_ts: int


def true_range(prev_close: float, bar: DailyBar) -> float:
    return max(bar.high-bar.low, abs(bar.high-prev_close), abs(bar.low-prev_close))


def atr(bars: list[DailyBar], period: int = 20) -> float:
    if period < 2 or len(bars) < period+1:
        raise ValueError("not enough daily bars for ATR")
    ranges = [true_range(bars[i-1].close, bars[i]) for i in range(1,len(bars))]
    value = mean(ranges[:period])
    for item in ranges[period:]:
        value = (value*(period-1)+item)/period
    return value


def donchian(bars: list[DailyBar], lookback: int) -> tuple[float,float]:
    """Previous-bar high/low channel; current candle is excluded."""
    if lookback < 2 or len(bars) < lookback+1:
        raise ValueError("not enough bars for Donchian channel")
    window = bars[-lookback-1:-1]
    return max(x.high for x in window), min(x.low for x in window)


def direction_signal(
    bars: list[DailyBar],
    lookbacks: tuple[int, ...] = (20, 55, 100, 180, 360),
    min_votes: int = 3,
) -> int:
    """Multi-horizon Donchian ensemble; only prior completed candles form channels.

    Each horizon casts +1 on an upside breakout, -1 on a downside breakout,
    otherwise 0. Require a configurable majority to avoid one-window dependence.
    """
    if not lookbacks or min_votes < 1 or min_votes > len(lookbacks):
        raise ValueError("invalid Donchian ensemble configuration")
    if len(bars) < max(lookbacks) + 1:
        return 0
    votes = []
    for window in lookbacks:
        upper, lower = donchian(bars, window)
        close = bars[-1].close
        votes.append(1 if close > upper else (-1 if close < lower else 0))
    bullish = sum(vote == 1 for vote in votes)
    bearish = sum(vote == -1 for vote in votes)
    if bullish >= min_votes and bullish > bearish:
        return 1
    if bearish >= min_votes and bearish > bullish:
        return -1
    return 0


def exit_signal(bars: list[DailyBar], side: int, fast: int=10, slow: int=20) -> bool:
    if len(bars) < slow+1:
        return False
    hi_fast,lo_fast=donchian(bars,fast)
    hi_slow,lo_slow=donchian(bars,slow)
    close=bars[-1].close
    return close < max(lo_fast,lo_slow) if side==1 else close > min(hi_fast,hi_slow)


def funding_cost(events: list[tuple[int,float]], entry_ts: int, exit_ts: int,
                  entry_price: float, qty: float, side: int) -> float:
    """Positive is paid; positive funding costs longs and credits shorts."""
    return sum(entry_price*qty*rate*side for event_ts,rate in events if entry_ts<event_ts<=exit_ts)


def size_position(equity: float, price: float, atr_value: float,
                  risk_fraction: float=0.003, stop_atr: float=3.0,
                  max_notional_fraction: float=0.15) -> float:
    if min(equity,price,atr_value,risk_fraction,stop_atr,max_notional_fraction)<=0:
        return 0.0
    risk_qty=equity*risk_fraction/(stop_atr*atr_value)
    cap_qty=equity*max_notional_fraction/price
    return min(risk_qty,cap_qty)


def portfolio_backtest(data: dict[str,list[DailyBar]], start_equity: float=10_000.0,
                       fee: float=0.0005, slippage: float=0.0005,
                       risk_fraction: float=0.003, max_positions: int=8,
                       max_gross_fraction: float=1.0,
                       funding_events: dict[str,list[tuple[int,float]]] | None = None) -> dict:
    """Conservative next-open simulation with prior-day 3 ATR trailing stops."""
    if not data or start_equity<=0:
        raise ValueError("data and positive starting equity are required")
    timestamps=sorted({b.timestamp for rows in data.values() for b in rows})
    indexed={s:{b.timestamp:b for b in rows} for s,rows in data.items()}
    row_index={s:{b.timestamp:i for i,b in enumerate(rows)} for s,rows in data.items()}
    equity=peak=start_equity
    max_dd=0.0
    positions:dict[str,Position]={}
    funding_events=funding_events or {}
    trades=[]
    last_close={}
    warmup=365

    for ts in timestamps:
        todays={s:indexed[s][ts] for s in data if ts in indexed[s]}
        closed_today=set()
        # First evaluate today's range against the stop known before today's session.
        for symbol in list(positions):
            if symbol not in todays:
                continue
            p,bar=positions[symbol],todays[symbol]
            idx=row_index[symbol][ts]
            prior=data[symbol][:idx]
            stop_hit=bar.low<=p.stop if p.side==1 else bar.high>=p.stop
            channel_hit=len(prior)>=21 and exit_signal(prior,p.side)
            if stop_hit or channel_hit:
                raw_exit=(min(bar.open,p.stop) if p.side==1 else max(bar.open,p.stop)) if stop_hit else bar.open
                fill=raw_exit*(1-slippage if p.side==1 else 1+slippage)
                gross=(fill-p.entry)*p.qty*p.side
                exit_fee=abs(fill*p.qty)*fee
                funding=funding_cost(funding_events.get(symbol,[]),p.entry_ts,ts,p.entry,p.qty,p.side)
                net=gross-exit_fee-p.entry_fee-funding
                equity+=gross-exit_fee-funding
                trades.append({"symbol":symbol,"side":"LONG" if p.side==1 else "SHORT",
                               "entry":p.entry,"exit":fill,"net_pnl":net,"funding_cost":funding,
                               "reason":"ATR_STOP" if stop_hit else "DONCHIAN_EXIT"})
                del positions[symbol]
                closed_today.add(symbol)
            else:
                # Today's high/low only tightens the stop for the next session.
                p.highest=max(p.highest,bar.high)
                p.lowest=min(p.lowest,bar.low)
                hist=data[symbol][:idx+1]
                if len(hist)>=21:
                    trail_atr=atr(hist)
                    trail=p.highest-3*trail_atr if p.side==1 else p.lowest+3*trail_atr
                    p.stop=max(p.stop,trail) if p.side==1 else min(p.stop,trail)

        # Completed prior close triggers entry at today's open.
        candidates=[]
        for symbol,bar in todays.items():
            idx=row_index[symbol][ts]
            if idx<warmup or symbol in positions or symbol in closed_today:
                continue
            prior=data[symbol][:idx]
            side=direction_signal(prior)
            if side:
                candidates.append((symbol,side,bar,atr(prior)))
        for symbol,side,bar,atr_value in sorted(candidates):
            if len(positions)>=max_positions:
                break
            gross_notional=sum(p.entry*p.qty for p in positions.values())
            remaining=max(0.0,equity*max_gross_fraction-gross_notional)
            if remaining<=0:
                break
            fill=bar.open*(1+slippage if side==1 else 1-slippage)
            qty=size_position(equity,fill,atr_value,risk_fraction=risk_fraction)
            qty=min(qty,remaining/fill)
            if qty<=0:
                continue
            entry_fee=fill*qty*fee
            equity-=entry_fee
            stop=fill-3*atr_value if side==1 else fill+3*atr_value
            positions[symbol]=Position(side,fill,qty,stop,fill,fill,entry_fee,ts)

        for symbol,bar in todays.items():
            last_close[symbol]=bar.close
        marked=equity+sum((last_close.get(s,p.entry)-p.entry)*p.qty*p.side
                           -funding_cost(funding_events.get(s,[]),p.entry_ts,ts,p.entry,p.qty,p.side)
                           for s,p in positions.items())
        peak=max(peak,marked)
        max_dd=max(max_dd,(peak-marked)/peak if peak else 0.0)

    for symbol,p in list(positions.items()):
        px=last_close.get(symbol,p.entry)
        fill=px*(1-slippage if p.side==1 else 1+slippage)
        gross=(fill-p.entry)*p.qty*p.side
        exit_fee=abs(fill*p.qty)*fee
        final_ts=timestamps[-1]
        funding=funding_cost(funding_events.get(symbol,[]),p.entry_ts,final_ts,p.entry,p.qty,p.side)
        equity+=gross-exit_fee-funding
        trades.append({"symbol":symbol,"side":"LONG" if p.side==1 else "SHORT",
                       "entry":p.entry,"exit":fill,"net_pnl":gross-exit_fee-p.entry_fee-funding,
                       "funding_cost":funding,"reason":"END_OF_TEST"})
        peak=max(peak,equity)
        max_dd=max(max_dd,(peak-equity)/peak if peak else 0.0)

    wins=[t["net_pnl"] for t in trades if t["net_pnl"]>0]
    losses=[t["net_pnl"] for t in trades if t["net_pnl"]<=0]
    loss_sum=abs(sum(losses))
    def side_summary(side_name: str) -> dict:
        subset=[trade for trade in trades if trade["side"]==side_name]
        side_wins=[trade["net_pnl"] for trade in subset if trade["net_pnl"]>0]
        side_losses=[trade["net_pnl"] for trade in subset if trade["net_pnl"]<=0]
        denominator=abs(sum(side_losses))
        return {
            "trades":len(subset),
            "net_pnl":round(sum(t["net_pnl"] for t in subset),2),
            "win_rate_pct":round(len(side_wins)/len(subset)*100,2) if subset else 0.0,
            "profit_factor":round(sum(side_wins)/denominator,4) if denominator else None
        }
    side_breakdown={"LONG":side_summary("LONG"),"SHORT":side_summary("SHORT")}
    return {"start_equity":start_equity,"end_equity":round(equity,2),
            "net_return_pct":round((equity/start_equity-1)*100,3),
            "max_drawdown_pct":round(max_dd*100,3),"trades":len(trades),
            "win_rate_pct":round(len(wins)/len(trades)*100,2) if trades else 0.0,
            "profit_factor":round(sum(wins)/loss_sum,4) if loss_sum else None,
            "net_pnl":round(equity-start_equity,2),"trade_log":trades,
            "symbols":len(data),"entry_lookbacks":[20,55,100,180,360],"entry_min_votes":3,"exit_lookbacks":[10,20],
            "risk_fraction_per_position":risk_fraction,"atr_stop_multiple":3.0,
            "fee_per_side":fee,"slippage_per_side":slippage,
            "funding_included":any(funding_events.values()),"side_breakdown":side_breakdown}
