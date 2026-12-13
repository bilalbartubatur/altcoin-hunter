from news_bot.main import FEEDS, article_id, canonical_url, extract_json, parse_feed


def test_parse_rss_item():
    xml = """<?xml version="1.0"?>
    <rss><channel><item>
      <title>Bitcoin market update</title>
      <link>https://example.com/story?utm_source=rss</link>
      <description>BTC moves after macro data</description>
      <pubDate>Sat, 12 Dec 2026 10:00:00 GMT</pubDate>
    </item></channel></rss>"""
    items = parse_feed(xml, "Example", "crypto")
    assert len(items) == 1
    assert items[0]["title"] == "Bitcoin market update"
    assert items[0]["source"] == "Example"


def test_parse_atom_link():
    xml = """<feed xmlns="http://www.w3.org/2005/Atom"><entry>
    <title>Ethereum upgrade</title><link href="https://example.com/eth"/>
    <summary>Upgrade details</summary><updated>2026-12-12T10:00:00Z</updated>
    </entry></feed>"""
    items = parse_feed(xml, "Atom", "crypto")
    assert len(items) == 1
    assert items[0]["url"] == "https://example.com/eth"


def test_url_canonicalization_and_id_stability():
    a = {"source": "X", "title": "News", "url": "https://EXAMPLE.com/path/?utm=1"}
    b = {"source": "Y", "title": "Other", "url": "https://example.com/path"}
    assert canonical_url(a["url"]) == canonical_url(b["url"])
    assert article_id(a) == article_id(b)


def test_extract_json():
    parsed = extract_json('prefix {"items":[{"title":"test"}]} suffix')
    assert len(parsed["items"]) == 1



def test_news_feeds_cover_bist_and_us_without_crypto_feeds():
    categories = {category for _, category, _ in FEEDS}
    assert "bist" in categories
    assert "us" in categories
    assert "macro" in categories
    assert "crypto" not in categories



def test_expanded_watchlists_have_broad_equity_coverage():
    bist_feed = next(url for name, category, url in FEEDS if "BIST Watchlist" in name)
    us_feed = next(url for name, category, url in FEEDS if "US Watchlist" in name)
    assert len(bist_feed.split("s=")[1].split("&")[0].split(",")) >= 60
    assert len(us_feed.split("s=")[1].split("&")[0].split(",")) >= 70


def test_source_diagnostics_are_configured_for_both_markets():
    categories = {category for _, category, _ in FEEDS}
    assert {"bist", "us", "macro", "us_regulation"}.issubset(categories)
