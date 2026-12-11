from __future__ import annotations

import asyncio
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx

BASE_URL = os.getenv("GECKO_TERMINAL_BASE_URL", "https://api.geckoterminal.com/api/v2")
POOL_LIMIT = int(os.getenv("BACKTEST_POOL_LIMIT", "20"))
CANDLE_LIMIT = 1000
INITIAL_EQUITY = 1000.0
RISK_FRACTION = 0.005
MAX_POSITION_FRACTION = 0.20
MAX_POSITIONS = 3
FEE = 0.001
SLIPPAGE = 0.001
MIN_LIQUIDITY_USD = 100_000.0
MIN_VOLUME_24H_USD = 50_000.0


async def fetch_json(client: httpx.AsyncClient, path: str, params: dict | None = None) -> dict:
    response = await client.get(f"{BASE_URL}{path}", params=params)
    response.raise_for_status()
    return response.json()


async def fetch_pool_universe(client: httpx.AsyncClient) -> list[dict]:
    payload = await fetch_json(client, "/networks/solana/pools", {"page": 1, "include": "base_token"})
    included = {x.get("id"): x.get("attributes", {}) for x in payload.get("included", [])}
    pools = []
    for row in payload.get("data", []):
        attrs = row.get("attributes") or {}
        try:
            liquidity = float(attrs.get("reserve_in_usd") or 0)
            volume = float((attrs.get("volume_usd") or {}).get("h24") or 0)
        except (TypeError, ValueError):
            continue
        if liquidity < MIN_LIQUIDITY_USD or volume < MIN_VOLUME_24H_USD:
            continue
        rel = ((row.get("relationships") or {}).get("base_token") or {}).get("data") or {}
        token = included.get(rel.get("id"), {})
        pool_id = row.get("id", "")
        pool_address = attrs.get("address") or pool_id.split("_", 1)[-1]
        pools.append({
            "pool_address": pool_address,
            "pool_name": attrs.get("name") or pool_address[:10],
            "symbol": token.get("symbol") or (attrs.get("name") or "UNKNOWN").split("/")[0].strip(),
            "token_address": token.get("address"),
            "liquidity_usd": liquidity,
            "volume_24h_usd": volume,
            "pool_created_at": attrs.get("pool_created_at"),
        })
    pools.sort(key=lambda x: x["liquidity_usd"], reverse=True)
    return pools[:POOL_LIMIT]


async def fetch_hourly_candles(client: httpx.AsyncClient, pool: dict) -> list[dict]:
    payload = await fetch_json(
        client,
        f"/networks/solana/pools/{pool['pool_address']}/ohlcv/hour",
        {"aggregate": 1, "limit": CANDLE_LIMIT, "currency": "usd", "token": "base"},
    )
    rows = (((payload.get("data") or {}).get("attributes") or {}).get("ohlcv_list") or [])
    candles = []
    for row in reversed(rows):  # GeckoTerminal returns newest first.
        if not isinstance(row, list) or len(row) < 6:
            continue
        try:
            ts, op, hi, lo, close, volume = row[:6]
            candle = {"timestamp": int(ts), "open": float(op), "high": float(hi),
                      "low": float(lo), "close": float(close), "volume": float(volume)}
            if all(math.isfinite(candle[k]) for k in ("open", "high", "low", "close", "volume")) and min(candle[k] for k in ("open", "high", "low", "close")) > 0:
                candles.append(candle)
        except (TypeError, ValueError):
            continue
    # De-duplicate timestamps and require chronological ordering.
    return list({c["timestamp"]: c for c in candles}.values())


def ema(values: list[float], period: int) -> float:
    alpha = 2 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = alpha * value + (1 - alpha) * result
    return result


def atr_pct(candles: list[dict], period: int = 14) -> float:
    ranges = []
    for prev, cur in zip(candles[:-1], candles[1:]):
        ranges.append(max(cur["high"] - cur["low"],
                          abs(cur["high"] - prev["close"]),
                          abs(cur["low"] - prev["close"])))
    return (sum(ranges[-period:]) / period) / candles[-1]["close"]


def backtest_pool(pool: dict, candles: list[dict]) -> dict:
    """Closed-candle breakout test; decisions use data available at candle close."""
    if len(candles) < 80:
        return {"pool": pool, "status": "insufficient_history", "candles": len(candles), "trades": []}
    cash = INITIAL_EQUITY
    position = None
    trades = []
    equity_curve = []
    for i in range(60, len(candles)):
        candle = candles[i]
        window = candles[i-20:i]
        closes = [x["close"] for x in candles[i-50:i+1]]
        ema20 = ema(closes[-20:], 20)
        ema50 = ema(closes[-50:], 50)
        vol_base = sum(x["volume"] for x in candles[i-20:i]) / 20
        current_atr_pct = atr_pct(candles[i-15:i+1])
        if position:
            exit_price = None
            reason = None
            # Conservative intrabar ordering: stop is assumed hit before target if both touch.
            if candle["low"] <= position["stop"]:
                exit_price, reason = position["stop"], "STOP_LOSS"
            elif candle["high"] >= position["target"]:
                exit_price, reason = position["target"], "TAKE_PROFIT"
            elif i - position["entry_index"] >= 168:
                exit_price, reason = candle["close"], "MAX_HOLD"
            if exit_price is not None:
                fill = exit_price * (1 - SLIPPAGE)
                gross = position["qty"] * fill
                exit_fee = gross * FEE
                pnl = gross - exit_fee - position["cost_basis"]
                cash += gross - exit_fee
                trades.append({
                    "entry_time": datetime.fromtimestamp(position["entry_ts"], timezone.utc).isoformat(),
                    "exit_time": datetime.fromtimestamp(candle["timestamp"], timezone.utc).isoformat(),
                    "entry_price": round(position["entry"], 12), "exit_price": round(fill, 12),
                    "pnl_usd": round(pnl, 4), "return_pct": round(pnl / position["cost_basis"] * 100, 3),
                    "exit_reason": reason,
                })
                position = None
        # Breakout confirmed only on a closed candle; enter no earlier than its close.
        breakout = candle["close"] > max(x["high"] for x in window)
        trend_ok = candle["close"] > ema20 > ema50
        volume_ok = vol_base > 0 and candle["volume"] >= vol_base * 1.5
        if position is None and breakout and trend_ok and volume_ok and 0.002 <= current_atr_pct <= 0.15:
            stop_pct = min(0.12, max(0.03, current_atr_pct * 2))
            equity = cash
            risk_budget = equity * RISK_FRACTION
            notional = min(risk_budget / stop_pct, equity * MAX_POSITION_FRACTION)
            entry = candle["close"] * (1 + SLIPPAGE)
            qty = notional / entry
            cost = notional + notional * FEE
            if cost <= cash:
                cash -= cost
                position = {"entry": entry, "qty": qty, "stop": entry * (1-stop_pct),
                            "target": entry * (1+2*stop_pct), "entry_index": i,
                            "entry_ts": candle["timestamp"], "cost_basis": cost}
        marked = cash + (position["qty"] * candle["close"] if position else 0)
        equity_curve.append(marked)
    # Force-close remaining position at final close so the report is fully realized.
    if position:
        candle = candles[-1]
        fill = candle["close"] * (1 - SLIPPAGE)
        gross = position["qty"] * fill
        exit_fee = gross * FEE
        pnl = gross - exit_fee - position["cost_basis"]
        cash += gross - exit_fee
        trades.append({"entry_time": datetime.fromtimestamp(position["entry_ts"], timezone.utc).isoformat(),
                       "exit_time": datetime.fromtimestamp(candle["timestamp"], timezone.utc).isoformat(),
                       "entry_price": round(position["entry"], 12), "exit_price": round(fill, 12),
                       "pnl_usd": round(pnl, 4), "return_pct": round(pnl / position["cost_basis"] * 100, 3),
                       "exit_reason": "END_OF_DATA"})
    wins = sum(t["pnl_usd"] > 0 for t in trades)
    gross_profit = sum(t["pnl_usd"] for t in trades if t["pnl_usd"] > 0)
    gross_loss = -sum(t["pnl_usd"] for t in trades if t["pnl_usd"] < 0)
    peak = INITIAL_EQUITY
    max_drawdown = 0.0
    for value in equity_curve:
        peak = max(peak, value)
        if peak:
            max_drawdown = max(max_drawdown, (peak-value)/peak*100)
    return {
        "pool": pool, "status": "ok", "candles": len(candles),
        "start": datetime.fromtimestamp(candles[0]["timestamp"], timezone.utc).isoformat(),
        "end": datetime.fromtimestamp(candles[-1]["timestamp"], timezone.utc).isoformat(),
        "initial_equity_usd": INITIAL_EQUITY, "final_equity_usd": round(cash, 2),
        "return_pct": round((cash/INITIAL_EQUITY-1)*100, 3),
        "max_drawdown_pct": round(max_drawdown, 3), "trade_count": len(trades),
        "win_rate_pct": round(wins/len(trades)*100, 2) if trades else None,
        "profit_factor": round(gross_profit/gross_loss, 3) if gross_loss else (None if not gross_profit else "infinite"),
        "net_pnl_usd": round(cash-INITIAL_EQUITY, 4), "trades": trades,
    }


async def run() -> dict:
    headers = {"Accept": "application/json;version=20230302", "User-Agent": "altcoin-hunter-backtest/1.0"}
    limits = httpx.Limits(max_connections=3, max_keepalive_connections=2)
    async with httpx.AsyncClient(timeout=25, headers=headers, limits=limits) as client:
        pools = await fetch_pool_universe(client)
        results = []
        for pool in pools:
            try:
                candles = await fetch_hourly_candles(client, pool)
                results.append(backtest_pool(pool, candles))
                await asyncio.sleep(1.2)  # Respect public API rate limits.
            except Exception as exc:
                results.append({"pool": pool, "status": "data_error",
                                "error": f"{type(exc).__name__}: {str(exc)[:180]}", "trades": []})
    valid = [x for x in results if x.get("status") == "ok"]
    all_trades = [t for x in valid for t in x["trades"]]
    return {
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "HISTORICAL_DEX_BACKTEST", "data_source": "GeckoTerminal Solana pool OHLCV",
        "timeframe": "1h", "pool_limit": POOL_LIMIT, "pools_requested": len(pools),
        "pools_backtested": len(valid), "pools_failed_or_insufficient": len(results)-len(valid),
        "strategy": {"name": "closed_candle_breakout", "entry": "close above prior 20h high, close > EMA20 > EMA50, volume >= 1.5x prior 20h average",
                     "stop": "2x ATR% capped 3%-12%", "target": "2R", "max_hold_hours": 168,
                     "risk_per_trade_pct": 0.5, "fee_per_side_pct": 0.1, "slippage_per_side_pct": 0.1,
                     "max_concurrent_positions_per_pool": 1},
        "aggregate": {"completed_trades": len(all_trades),
                      "wins": sum(t["pnl_usd"] > 0 for t in all_trades),
                      "losses": sum(t["pnl_usd"] <= 0 for t in all_trades),
                      "net_pnl_usd_sum_of_independent_pool_accounts": round(sum(t["pnl_usd"] for t in all_trades), 4),
                      "win_rate_pct": round(sum(t["pnl_usd"] > 0 for t in all_trades)/len(all_trades)*100, 2) if all_trades else None},
        "limitations": ["Universe is today's top Solana pools, not a point-in-time historical universe; survivorship and selection bias are present.",
                        "Each pool is simulated with its own $1,000 account; aggregate PnL is not one shared portfolio return.",
                        "Public OHLCV may omit inactive pools and cannot model MEV, failed swaps, route execution, or exact on-chain price impact.",
                        "No DEX token security or rug-pull outcome filter is included in this historical price-only test.",
                        "This is a first baseline test, not proof of future profitability."],
        "results": results,
    }


if __name__ == "__main__":
    output = asyncio.run(run())
    Path("web").mkdir(exist_ok=True)
    Path("web/backtest.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {k: output[k] for k in ("generated_at", "pools_requested", "pools_backtested",
                                      "pools_failed_or_insufficient", "aggregate", "limitations")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
