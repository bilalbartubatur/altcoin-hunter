import json
from datetime import datetime, timezone, timedelta
from scanner.performance import update_performance

def test_forward_returns_are_recorded_only_after_horizon(tmp_path):
    path=tmp_path/"history.json"
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    signal={"asset":{"asset_id":"midas:ABC","symbol":"ABC","market":"MIDAS_KRIPTO","price_usd":10},
            "hunter":"TREND","opportunity_score":75,"confidence_score":35,"vetoed":False}
    first=update_performance([signal],str(path),start)
    assert first["tracked_active"]==1
    before=json.loads(path.read_text())
    assert before["active"][0]["results"]=={}
    moved={**signal,"asset":{**signal["asset"],"price_usd":11}}
    summary=update_performance([moved],str(path),start+timedelta(hours=1,minutes=1))
    saved=json.loads(path.read_text())
    assert saved["completed"][0]["results"]["1h"]==10.0
    assert summary["by_hunter"]["TREND"]["1h"]["samples"]==1
    assert summary["by_hunter"]["TREND"]["1h"]["win_rate_pct"]==100.0

def test_vetoed_signals_are_not_started(tmp_path):
    signal={"asset":{"asset_id":"solana:mint","symbol":"X","price_usd":1},
            "hunter":"NEW","opportunity_score":99,"confidence_score":90,"vetoed":True}
    summary=update_performance([signal],str(tmp_path/"history.json"),datetime.now(timezone.utc))
    assert summary["tracked_active"]==0
