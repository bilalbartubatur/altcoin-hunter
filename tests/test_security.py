from scanner.hunters.evaluators import parse_rugcheck_report

def test_rugcheck_normalized_score_is_inverted_to_higher_is_better():
    score,critical,warnings=parse_rugcheck_report({"score_normalised":24,"risks":[{"name":"Low Liquidity","level":"warn"}]})
    assert score==76
    assert critical is False
    assert any("Low Liquidity" in x for x in warnings)

def test_rugcheck_danger_level_triggers_veto():
    score,critical,warnings=parse_rugcheck_report({"score_normalised":45,"risks":[{"name":"Mint authority","level":"danger"}]})
    assert score==55
    assert critical is True

def test_missing_security_report_is_explicit_not_assessed():
    score,critical,warnings=parse_rugcheck_report({"risks":[]})
    assert score is None and critical is False
    assert any("not completed" in x for x in warnings)

from scanner.hunters.evaluators import evaluate_new
from scanner.models import Asset, Market

def test_sol_rpc_fallback_is_labeled_as_basic_not_full_rugcheck():
    asset=Asset(asset_id="solana:mint",symbol="TEST",market=Market.SOLANA_DEX,address="A"*32,
                price_usd=0.01,liquidity_usd=50000,volume_24h_usd=10000,source="test")
    signal=evaluate_new(asset,fallback_security=(80,False,["Mint authority is revoked."]))
    assert signal.security_score==80
    assert signal.security_source=="SOLANA_MINT_CHECK"
    assert signal.security_status=="BASIC_CHECKED"
    assert any("not fully assessed" in x for x in signal.warnings)
