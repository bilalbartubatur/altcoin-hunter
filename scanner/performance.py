from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path

HORIZONS = {"1h": 3600, "4h": 14400, "24h": 86400, "72h": 259200}

def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

def update_performance(signals: list[dict], history_path: str = "web/history.json",
                       now: datetime | None = None) -> dict:
    """Track forward returns for selected, non-vetoed signals without look-ahead."""
    now = now or datetime.now(timezone.utc)
    path = Path(history_path)
    try:
        history = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, json.JSONDecodeError):
        history = {}
    active = history.get("active", [])
    completed = history.get("completed", [])
    if not isinstance(active, list): active = []
    if not isinstance(completed, list): completed = []

    prices = {}
    for signal in signals:
        asset = signal.get("asset") or {}
        asset_id = asset.get("asset_id")
        price = asset.get("price_usd")
        try:
            price = float(price)
            if asset_id and price > 0: prices[asset_id] = price
        except (TypeError, ValueError):
            continue

    remaining = []
    for obs in active:
        asset_id = obs.get("asset_id")
        price = prices.get(asset_id)
        if price:
            elapsed = max(0, (now - _parse_time(obs["opened_at"])).total_seconds())
            for label, seconds in HORIZONS.items():
                if label not in obs.setdefault("results", {}) and elapsed >= seconds:
                    entry = float(obs["entry_price"])
                    obs["results"][label] = round((price / entry - 1) * 100, 4)
                    obs.setdefault("observed_at", {})[label] = now.isoformat()
        if len(obs.get("results", {})) == len(HORIZONS):
            completed.append(obs)
        elif (now - _parse_time(obs["opened_at"])).total_seconds() <= 96 * 3600:
            remaining.append(obs)
        else:
            completed.append(obs)

    # Track only the strongest five non-vetoed candidates per hunter per scan.
    current_keys = {f'{x.get("asset",{}).get("asset_id")}:{x.get("hunter")}' for x in remaining}
    chosen = []
    for hunter in ("NEW", "BREAKOUT", "TREND", "RECOVERY"):
        candidates = [x for x in signals if x.get("hunter") == hunter and not x.get("vetoed")]
        candidates.sort(key=lambda x: (int(x.get("opportunity_score", 0)), int(x.get("confidence_score", 0))), reverse=True)
        for signal in candidates[:5]:
            asset = signal.get("asset") or {}
            asset_id, price = asset.get("asset_id"), asset.get("price_usd")
            try: price = float(price)
            except (TypeError, ValueError): continue
            if not asset_id or price <= 0: continue
            key = f"{asset_id}:{hunter}"
            if key in current_keys: continue
            # Do not open a new observation while a recent completed one is still inside 4h.
            recent = any(x.get("key") == key and
                         (now - _parse_time(x["opened_at"])).total_seconds() < 4 * 3600
                         for x in completed[-500:])
            if recent: continue
            chosen.append({"key": key, "asset_id": asset_id, "symbol": asset.get("symbol"),
                "market": asset.get("market"), "hunter": hunter, "opened_at": now.isoformat(),
                "entry_price": price, "entry_opportunity": int(signal.get("opportunity_score", 0)),
                "entry_confidence": int(signal.get("confidence_score", 0)), "results": {}, "observed_at": {}})
            current_keys.add(key)

    # Bound persisted history size.
    completed = completed[-2000:]
    history = {"schema_version": 1, "updated_at": now.isoformat(),
               "active": remaining + chosen, "completed": completed}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {}
    observed = completed + remaining + chosen
    for hunter in ("NEW", "BREAKOUT", "TREND", "RECOVERY"):
        summary[hunter] = {}
        for horizon in HORIZONS:
            values = [float(x["results"][horizon]) for x in observed
                      if x.get("hunter") == hunter and horizon in x.get("results", {})]
            summary[hunter][horizon] = {
                "samples": len(values),
                "win_rate_pct": round(100 * sum(v > 0 for v in values) / len(values), 1) if values else None,
                "avg_return_pct": round(sum(values) / len(values), 3) if values else None,
            }
    return {"tracked_active": len(remaining) + len(chosen), "completed_observations": len(completed),
            "by_hunter": summary}
