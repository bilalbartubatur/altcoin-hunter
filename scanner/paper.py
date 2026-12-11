from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

DEFAULTS = {
    "initial_cash_usd": 1000.0, "risk_per_trade": 0.005,
    "max_positions": 2, "max_position_pct": 0.25,
    "max_daily_loss_pct": 0.03, "min_opportunity_score": 75,
    "min_confidence_score": 65, "max_risk_score": 35,
    "min_atr_pct": 0.10, "max_atr_pct": 8.0,
    "slippage_pct": 0.001, "fee_pct": 0.001,
    "max_holding_hours": 168, "cooldown_hours": 6,
}

def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

def _equity(state: dict) -> float:
    cash = float(state.get("cash_usd", 0.0))
    return cash + sum(float(p.get("quantity", 0.0)) * float(p.get("mark_price", p.get("entry_price", 0.0))) for p in state.get("open_positions", []))

def _empty_state(config: dict, now: datetime) -> dict:
    initial = float(config["initial_cash_usd"])
    return {"schema_version": 1, "mode": "PAPER_ONLY", "created_at": now.isoformat(),
        "updated_at": now.isoformat(), "initial_cash_usd": initial, "cash_usd": initial,
        "daily_date": now.date().isoformat(), "daily_start_equity_usd": initial,
        "open_positions": [], "closed_trades": [], "cooldowns": {}}

def update_paper_portfolio(signals: list[dict], path: str = "web/paper.json",
                           now: datetime | None = None, overrides: dict | None = None) -> dict:
    """Update a long-only paper portfolio using reference prices; never sends live orders."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    config = {**DEFAULTS, **(overrides or {})}
    file_path = Path(path)
    try:
        state = json.loads(file_path.read_text(encoding="utf-8")) if file_path.exists() else {}
    except (OSError, json.JSONDecodeError):
        state = {}
    if not isinstance(state, dict) or state.get("schema_version") != 1:
        state = _empty_state(config, now)
    state.setdefault("cash_usd", float(config["initial_cash_usd"]))
    state.setdefault("open_positions", [])
    state.setdefault("closed_trades", [])
    state.setdefault("cooldowns", {})
    state.setdefault("initial_cash_usd", float(config["initial_cash_usd"]))

    prices: dict[str, float] = {}
    best_signal: dict[str, dict] = {}
    for signal in signals:
        asset = signal.get("asset") or {}
        asset_id = asset.get("asset_id")
        try:
            price = float(asset.get("price_usd"))
        except (TypeError, ValueError):
            continue
        if not asset_id or price <= 0:
            continue
        prices[asset_id] = price
        if signal.get("market", asset.get("market")) == "MIDAS_KRIPTO":
            previous = best_signal.get(asset_id)
            rank = (int(signal.get("opportunity_score", 0)), int(signal.get("confidence_score", 0)))
            old_rank = (int(previous.get("opportunity_score", 0)), int(previous.get("confidence_score", 0))) if previous else (-1, -1)
            if rank > old_rank:
                best_signal[asset_id] = signal

    still_open = []
    for position in state["open_positions"]:
        current = prices.get(position.get("asset_id"))
        if current is None:
            still_open.append(position)
            continue
        position["mark_price"] = current
        position["high_watermark"] = max(float(position.get("high_watermark", current)), current)
        age_hours = max(0.0, (now - _parse_time(position["opened_at"])).total_seconds() / 3600)
        exit_reason = None
        if current <= float(position["stop_price"]):
            exit_reason = "STOP_LOSS"
        elif current >= float(position["take_profit_price"]):
            exit_reason = "TAKE_PROFIT"
        elif age_hours >= float(config["max_holding_hours"]):
            exit_reason = "MAX_HOLD"
        if not exit_reason:
            still_open.append(position)
            continue
        fill = current * (1 - float(config["slippage_pct"]))
        quantity = float(position["quantity"])
        proceeds = quantity * fill
        exit_fee = proceeds * float(config["fee_pct"])
        entry_fee = float(position.get("entry_fee_usd", 0.0))
        pnl = quantity * (fill - float(position["entry_price"])) - entry_fee - exit_fee
        state["cash_usd"] = float(state["cash_usd"]) + proceeds - exit_fee
        state["closed_trades"].append({
            "asset_id": position.get("asset_id"), "symbol": position.get("symbol"),
            "hunter": position.get("hunter"), "opened_at": position.get("opened_at"),
            "closed_at": now.isoformat(), "entry_price": round(float(position["entry_price"]), 10),
            "exit_price": round(fill, 10), "quantity": round(quantity, 10),
            "pnl_usd": round(pnl, 4),
            "return_pct": round(pnl / max(float(position.get("notional_usd", 0.0)), 1e-12) * 100, 3),
            "exit_reason": exit_reason,
        })
        state["cooldowns"][position.get("asset_id")] = now.isoformat()
    state["open_positions"] = still_open

    today = now.date().isoformat()
    if state.get("daily_date") != today:
        state["daily_date"] = today
        state["daily_start_equity_usd"] = _equity(state)
    daily_start = max(float(state.get("daily_start_equity_usd", state["initial_cash_usd"])), 1e-12)
    daily_pnl_pct = (_equity(state) / daily_start - 1) * 100
    daily_loss_locked = daily_pnl_pct <= -float(config["max_daily_loss_pct"]) * 100

    candidates = []
    for asset_id, signal in best_signal.items():
        asset = signal.get("asset") or {}
        if signal.get("hunter") not in ("BREAKOUT", "TREND", "RECOVERY"):
            continue
        if asset.get("source") != "binance_proxy" or signal.get("vetoed"):
            continue
        if int(signal.get("opportunity_score", 0)) < int(config["min_opportunity_score"]):
            continue
        if int(signal.get("confidence_score", 0)) < int(config["min_confidence_score"]):
            continue
        if int(signal.get("risk_score", 100)) > int(config["max_risk_score"]):
            continue
        try:
            atr_pct = float(signal.get("atr_pct"))
        except (TypeError, ValueError):
            continue
        if not float(config["min_atr_pct"]) <= atr_pct <= float(config["max_atr_pct"]):
            continue
        if any(p.get("asset_id") == asset_id for p in state["open_positions"]):
            continue
        closed_at = state["cooldowns"].get(asset_id)
        if closed_at:
            try:
                if (now - _parse_time(closed_at)).total_seconds() < float(config["cooldown_hours"]) * 3600:
                    continue
            except (TypeError, ValueError):
                pass
        candidates.append(signal)

    candidates.sort(key=lambda s: (int(s.get("opportunity_score", 0)),
        int(s.get("confidence_score", 0)), -int(s.get("risk_score", 100))), reverse=True)
    opened = 0
    if not daily_loss_locked:
        for signal in candidates:
            if len(state["open_positions"]) >= int(config["max_positions"]):
                break
            asset = signal.get("asset") or {}
            asset_id = asset["asset_id"]
            price = prices.get(asset_id)
            if not price or price <= 0:
                continue
            atr_pct = float(signal["atr_pct"])
            stop_pct = max(0.03, min(0.08, atr_pct * 2 / 100))
            equity = _equity(state)
            risk_budget = equity * float(config["risk_per_trade"])
            notional = min(risk_budget / stop_pct, equity * float(config["max_position_pct"]))
            entry_fill = price * (1 + float(config["slippage_pct"]))
            quantity = notional / entry_fill
            actual_notional = quantity * entry_fill
            entry_fee = actual_notional * float(config["fee_pct"])
            if actual_notional + entry_fee > float(state["cash_usd"]) or actual_notional < 10:
                continue
            state["cash_usd"] = float(state["cash_usd"]) - actual_notional - entry_fee
            state["open_positions"].append({
                "asset_id": asset_id, "symbol": asset.get("symbol"), "market": asset.get("market"),
                "source": asset.get("source"), "hunter": signal.get("hunter"), "opened_at": now.isoformat(),
                "entry_price": entry_fill, "mark_price": price, "quantity": quantity,
                "notional_usd": actual_notional, "entry_fee_usd": entry_fee,
                "stop_price": entry_fill * (1 - stop_pct),
                "take_profit_price": entry_fill * (1 + 2 * stop_pct),
                "atr_pct_at_entry": atr_pct, "opportunity_score": int(signal.get("opportunity_score", 0)),
                "confidence_score": int(signal.get("confidence_score", 0)),
                "risk_score": int(signal.get("risk_score", 100)),
                "security_status": signal.get("security_status", "NOT_ASSESSED"),
                "security_score": signal.get("security_score"), "live_eligible": False,
            })
            opened += 1

    state["closed_trades"] = state["closed_trades"][-500:]
    state["cooldowns"] = {key: value for key, value in state["cooldowns"].items()
        if (now - _parse_time(value)).total_seconds() < 7 * 24 * 3600}
    state["updated_at"] = now.isoformat()
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    equity = _equity(state)
    open_positions = []
    unrealized = 0.0
    for position in state["open_positions"]:
        mark = float(position.get("mark_price", position["entry_price"]))
        qty = float(position["quantity"])
        pnl = qty * (mark - float(position["entry_price"])) - float(position.get("entry_fee_usd", 0.0))
        unrealized += pnl
        open_positions.append({**position, "entry_price": round(float(position["entry_price"]), 10),
            "mark_price": round(mark, 10), "quantity": round(qty, 10),
            "notional_usd": round(float(position["notional_usd"]), 2),
            "stop_price": round(float(position["stop_price"]), 10),
            "take_profit_price": round(float(position["take_profit_price"]), 10),
            "unrealized_pnl_usd": round(pnl, 4)})
    closed = state["closed_trades"]
    realized = sum(float(x.get("pnl_usd", 0)) for x in closed)
    wins = sum(float(x.get("pnl_usd", 0)) > 0 for x in closed)
    daily_pnl_pct = (equity / daily_start - 1) * 100
    return {
        "mode": "PAPER_ONLY", "live_trading_enabled": False,
        "price_source": "Binance public market-data proxy for Midas-listed symbols; not Midas execution prices or fills.",
        "updated_at": now.isoformat(), "initial_cash_usd": round(float(state["initial_cash_usd"]), 2),
        "cash_usd": round(float(state["cash_usd"]), 2), "equity_usd": round(equity, 2),
        "total_return_pct": round((equity / max(float(state["initial_cash_usd"]), 1e-12) - 1) * 100, 3),
        "realized_pnl_usd": round(realized, 4), "unrealized_pnl_usd": round(unrealized, 4),
        "daily_pnl_pct": round(daily_pnl_pct, 3),
        "daily_loss_locked": daily_pnl_pct <= -float(config["max_daily_loss_pct"]) * 100,
        "open_count": len(open_positions), "closed_count": len(closed),
        "win_rate_pct": round(wins / len(closed) * 100, 1) if closed else None,
        "opened_this_scan": opened, "open_positions": open_positions,
        "recent_closed": list(reversed(closed[-10:])),
        "rules": {"risk_per_trade_pct": round(float(config["risk_per_trade"]) * 100, 2),
            "max_positions": int(config["max_positions"]),
            "max_daily_loss_pct": round(float(config["max_daily_loss_pct"]) * 100, 2),
            "min_opportunity": int(config["min_opportunity_score"]),
            "min_confidence": int(config["min_confidence_score"]),
            "max_risk_score": int(config["max_risk_score"]),
            "stop": "2x ATR, clamped to 3%-8%", "take_profit": "2R",
            "fees_per_side_pct": round(float(config["fee_pct"]) * 100, 3),
            "slippage_per_side_pct": round(float(config["slippage_pct"]) * 100, 3)},
    }
