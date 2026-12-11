from datetime import datetime, timezone, timedelta
import json
from scanner.paper import update_paper_portfolio

def signal(asset_id="midas:ABC", symbol="ABC", price=10.0, hunter="TREND",
           opportunity=85, confidence=80, risk=20, atr_pct=2.0,
           source="binance_proxy", market="MIDAS_KRIPTO", vetoed=False):
    return {"asset": {"asset_id": asset_id, "symbol": symbol, "price_usd": price,
            "source": source, "market": market}, "hunter": hunter,
            "opportunity_score": opportunity, "confidence_score": confidence,
            "risk_score": risk, "atr_pct": atr_pct, "vetoed": vetoed,
            "security_status": "NOT_ASSESSED", "security_score": None}

def test_paper_engine_opens_position_with_bounded_risk(tmp_path):
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    path = tmp_path / "paper.json"
    result = update_paper_portfolio([signal()], str(path), now)
    state = json.loads(path.read_text())
    assert result["mode"] == "PAPER_ONLY"
    assert result["live_trading_enabled"] is False
    assert result["open_count"] == 1
    position = state["open_positions"][0]
    assert position["notional_usd"] <= 250
    assert position["stop_price"] < position["entry_price"] < position["take_profit_price"]
    assert result["cash_usd"] < 1000

def test_paper_engine_rejects_weak_vetoed_new_and_non_proxy_signals(tmp_path):
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    rows = [signal(asset_id="midas:LOW", opportunity=60),
        signal(asset_id="midas:VETO", vetoed=True), signal(asset_id="midas:NEW", hunter="NEW"),
        signal(asset_id="solana:DEX", source="geckoterminal", market="SOLANA_DEX"),
        signal(asset_id="midas:LOWCONF", confidence=40)]
    result = update_paper_portfolio(rows, str(tmp_path / "paper.json"), now)
    assert result["open_count"] == 0
    assert result["cash_usd"] == 1000

def test_paper_engine_closes_at_stop_and_applies_costs(tmp_path):
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    path = tmp_path / "paper.json"
    update_paper_portfolio([signal()], str(path), now)
    position = json.loads(path.read_text())["open_positions"][0]
    stopped_price = position["stop_price"] * 0.99
    later = update_paper_portfolio([signal(price=stopped_price)], str(path), now + timedelta(minutes=15))
    state = json.loads(path.read_text())
    assert later["open_count"] == 0
    assert state["closed_trades"][-1]["exit_reason"] == "STOP_LOSS"
    assert state["closed_trades"][-1]["pnl_usd"] < 0
    assert later["cash_usd"] < 1000

def test_paper_engine_limits_open_positions_and_prevents_duplicates(tmp_path):
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    rows = [signal("midas:A", "A"), signal("midas:B", "B"), signal("midas:C", "C")]
    result = update_paper_portfolio(rows, str(tmp_path / "paper.json"), now)
    assert result["open_count"] == 2
    assert result["opened_this_scan"] == 2
    assert len({x["asset_id"] for x in result["open_positions"]}) == 2
