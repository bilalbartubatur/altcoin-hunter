from scanner.providers.midas import MidasUniverseProvider

def test_parse_symbols_from_asset_directory():
    html='<table><tr><td><a href="/coin/bitcoin/">Bitcoin 1 · BTC</a></td></tr><tr><td><a href="/coin/sol/">Solana 2 · SOL</a></td></tr></table>'
    assert MidasUniverseProvider.parse_symbols(html)=={"BTC","SOL"}

def test_latest_listing_status_wins_for_each_symbol():
    html='<ul><li>ABC (Example) 05.11.2026 tarihinde Midas Kripto\'da listeden çıkarıldı.</li><li>XYZ (Example) 04.11.2026 tarihinde Midas Kripto\'da işleme açıldı.</li></ul>'
    assert MidasUniverseProvider.parse_statuses(html)=={"ABC":False,"XYZ":True}
