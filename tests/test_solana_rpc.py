import pytest
from scanner.providers.solana_rpc import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM, parse_mint_account

def payload(owner=SPL_TOKEN_PROGRAM,mint_authority=None,freeze_authority=None):
    return {"result":{"value":{"owner":owner,"data":{"program":"spl-token","parsed":{"type":"mint","info":{"isInitialized":True,"mintAuthority":mint_authority,"freezeAuthority":freeze_authority}}}}}}

def test_revoked_mint_and_freeze_authorities_get_basic_clean_score():
    score,critical,warnings=parse_mint_account(payload())
    assert score==100 and critical is False
    assert any("Mint authority is revoked" in x for x in warnings)
    assert any("Freeze authority is revoked" in x for x in warnings)

def test_active_mint_and_freeze_authorities_reduce_score():
    score,critical,warnings=parse_mint_account(payload(mint_authority="authority",freeze_authority="authority"))
    assert score==40 and critical is False
    assert any("may still be minted" in x for x in warnings)
    assert any("may be frozen" in x for x in warnings)

def test_token_2022_score_is_capped_and_warned():
    score,critical,warnings=parse_mint_account(payload(owner=TOKEN_2022_PROGRAM))
    assert score==65
    assert any("extension-specific risks" in x for x in warnings)

def test_non_token_account_is_rejected():
    with pytest.raises(ValueError):
        parse_mint_account(payload(owner="11111111111111111111111111111111"))
