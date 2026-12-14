from news_bot.main import FEEDS, article_id, canonical_url, deduplicate_articles, extract_json, parse_feed, same_story, title_fingerprint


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


def test_duplicate_headlines_from_different_feeds_are_removed():
    items = [
        {"title": "Company X announces record quarterly earnings", "source": "Google", "published_at": "2026-12-13T10:00:00+00:00"},
        {"title": "Company X announces record quarterly earnings!", "source": "Yahoo", "published_at": "2026-12-13T09:00:00+00:00"},
    ]
    assert len(deduplicate_articles(items)) == 1


def test_near_duplicate_headlines_are_detected():
    assert same_story(
        "Acme Corp reports strong fourth quarter earnings and raises outlook",
        "Acme Corp reports strong fourth-quarter earnings and raises its outlook"
    )


def test_previously_seen_headline_is_not_reprocessed():
    items = [{"title": "Company X announces record quarterly earnings", "published_at": "2026-12-13T10:00:00+00:00"}]
    assert deduplicate_articles(items, ["Company X announces record quarterly earnings"]) == []


def test_title_fingerprint_is_stable_for_punctuation():
    assert title_fingerprint("Company X: Earnings rise!") == title_fingerprint("Company X Earnings rise")


def test_gemini_batch_failure_is_reported_without_crashing(monkeypatch):
    import httpx
    from news_bot.main import analyze_in_batches

    def fail_batch(*args, **kwargs):
        request = httpx.Request("POST", "https://example.test")
        response = httpx.Response(429, request=request)
        raise httpx.HTTPStatusError("rate limited", request=request, response=response)

    monkeypatch.setattr("news_bot.main.analyze_with_gemini", fail_batch)
    analyzed, errors = analyze_in_batches([{"id": "one"}], "key", None)
    assert analyzed == []
    assert len(errors) == 1
    assert "429" in errors[0]


def test_status_and_digest_messages_are_removed():
    from news_bot import main
    assert not hasattr(main, "format_status")
    assert not hasattr(main, "build_digest")


def test_analyst_feeds_cover_both_markets():
    categories = {category for _, category, _ in FEEDS}
    assert {"analyst_bist", "analyst_us"}.issubset(categories)



def test_free_public_analyst_sources_are_configured():
    names = {name for name, _, _ in FEEDS}
    assert "BIST Broker Research Reports" in names
    assert "BIST Public Target Price Updates" in names
    assert "US Free Analyst Rating Pages" in names
    assert "US Analyst Estimate Revisions" in names


def test_analyst_data_is_only_numeric_when_source_value_is_valid():
    from news_bot.main import normalize_analyst_data

    parsed = normalize_analyst_data({
        "firm": "Example Securities",
        "action": "target raised",
        "rating": "Buy",
        "target_price": "125.50",
        "previous_target_price": "110",
        "currency": "USD",
        "horizon": "12 months",
        "analyst_count": "17",
    })
    assert parsed["firm"] == "Example Securities"
    assert parsed["target_price"] == 125.5
    assert parsed["previous_target_price"] == 110
    assert parsed["analyst_count"] == 17


def test_analyst_data_rejects_invalid_or_missing_numbers():
    from news_bot.main import normalize_analyst_data

    parsed = normalize_analyst_data({
        "target_price": "unknown",
        "previous_target_price": -10,
        "analyst_count": "many",
    })
    assert parsed["target_price"] is None
    assert parsed["previous_target_price"] is None
    assert parsed["analyst_count"] is None


def test_analyst_fields_appear_in_alert_only_when_present():
    from news_bot.main import format_alert

    item = {
        "source": "Analyst RSS",
        "url": "https://example.com/report",
        "analysis": {
            "title": "Example target price raised",
            "impact": "positive",
            "impact_score": 70,
            "confidence": 80,
            "market": "BIST",
            "timeframe": "short_term",
            "category": "analyst_report",
            "affected_assets": ["THYAO"],
            "summary": "Summary",
            "why_it_matters": "Why",
            "action_note": "Track next update",
            "analyst_data": {
                "firm": "Example Yatırım",
                "action": "Hedef fiyat artırıldı",
                "rating": "Al",
                "target_price": 400,
                "previous_target_price": 350,
                "currency": "TRY",
                "horizon": "12 ay",
                "analyst_count": None,
            },
        },
    }
    message = format_alert(item)
    assert "KARAR:" in message
    assert "Hedef fiyat: 400.00 TRY" in message



def test_alert_format_includes_original_headline_and_actionable_sections():
    from news_bot.main import format_alert

    item = {
        "source": "Example Feed",
        "title": "Original source headline",
        "url": "https://example.com/story",
        "analysis": {
            "title": "Company raises full-year guidance",
            "impact": "positive",
            "impact_score": 78,
            "confidence": 88,
            "market": "US",
            "timeframe": "short_term",
            "category": "guidance",
            "affected_assets": ["ABC"],
            "summary": "The company raised its full-year revenue guidance.",
            "why_it_matters": "Higher guidance directly changes the company's expected revenue outlook.",
            "action_note": "Check the next earnings release for whether the raised outlook is maintained.",
            "analyst_data": {},
        },
    }
    message = format_alert(item)
    assert "HABER ÖZETİ" in message
    assert "KARAR: TUT" in message
    assert "Company raises full-year guidance" in message


def test_midas_analyst_sources_are_configured():
    names = {name for name, _, _ in FEEDS}
    assert "Midas Analist Notları" in names
    assert "Midas Analist Tavsiyeleri ve Hedef Fiyatlar" in names


def test_article_parser_extracts_article_paragraphs_and_ignores_scripts():
    from news_bot.main import ArticleTextParser

    parser = ArticleTextParser()
    parser.feed("<html><script>fake stock advice</script><main><h1>THYAO report</h1><p>Revenue increased.</p></main></html>")
    text = " ".join(parser.parts)
    assert "THYAO report" in text
    assert "Revenue increased." in text
    assert "fake stock advice" not in text


def test_analyst_enrichment_uses_bounded_full_text_fetch():
    from news_bot.main import enrich_analyst_articles

    class Response:
        text = "<main><article><h1>Company research</h1><p>" + ("Detailed report content. " * 30) + "</p></article></main>"
        def raise_for_status(self):
            return None

    class Client:
        def get(self, *args, **kwargs):
            return Response()

    article = {"url": "https://example.com/report", "feed_category": "analyst_bist", "description": "RSS snippet"}
    result = enrich_analyst_articles([article], Client())
    assert result[0]["full_text_fetched"] is True
    assert "RAPOR/HABER METNİ" in result[0]["description"]


def test_alert_format_includes_action_view_and_analyst_summary():
    from news_bot.main import format_alert

    item = {
        "source": "Midas Analist Notları",
        "title": "Original report headline",
        "url": "https://example.com/report",
        "analysis": {
            "title": "THYAO için görünüm",
            "impact": "positive",
            "impact_score": 76,
            "confidence": 88,
            "market": "BIST",
            "timeframe": "short_term",
            "category": "analyst_report",
            "affected_assets": ["THYAO"],
            "summary": "Petrol fiyatları geriledi.",
            "why_it_matters": "Yakıt maliyeti düşüşü havayolunun giderlerini azaltabilir.",
            "action_note": "Petrol fiyatlarının seyrini ve sonraki trafik verisini izle.",
            "recommendation": "AL",
            "recommendation_reason": "Maliyet görünümü olumlu; ancak talep ve kur riski izlenmeli.",
            "recommendation_horizon": "orta vade",
            "recommendation_confidence": 72,
            "analyst_summary": "Midas notunda petrol fiyatlarının THYAO üzerindeki etkisi incelenmiş.",
            "analyst_data": {"firm": "Örnek Yatırım", "action": "Hedef fiyat artırıldı", "rating": "AL", "target_price": 450},
        },
    }
    message = format_alert(item)
    assert "KARAR: AL" in message
    assert "Hedef fiyat: 450.00 TRY" in message
    assert "Petrol fiyatları geriledi." in message


def test_same_stock_analyst_report_is_attached_to_news_alert():
    from news_bot.main import attach_matching_analyst_reports

    news = {
        "id": "news-1",
        "feed_category": "bist",
        "analysis": {
            "affected_assets": ["THYAO"],
            "analyst_summary": "Rapor bulunamadı.",
            "analyst_data": {},
        },
    }
    report = {
        "id": "report-1",
        "feed_category": "analyst_bist",
        "published_at": "2026-12-14T09:00:00+00:00",
        "title": "THYAO hedef fiyat raporu",
        "url": "https://example.com/thy-report",
        "analysis": {
            "affected_assets": ["THYAO"],
            "title": "THYAO için hedef fiyat güncellendi",
            "summary": "Kurum hedef fiyatını yükseltti.",
            "analyst_summary": "12 aylık hedef fiyat yukarı çekildi.",
            "analyst_data": {"firm": "Örnek Yatırım", "target_price": 450},
        },
    }
    result = attach_matching_analyst_reports([news], [report])
    assert "THYAO için hedef fiyat güncellendi" in result[0]["analysis"]["analyst_summary"]
    assert "https://example.com/thy-report" in result[0]["analysis"]["analyst_summary"]
    assert result[0]["analysis"]["analyst_data"]["firm"] == "Örnek Yatırım"


def test_google_news_feed_retries_rate_limit(monkeypatch):
    import httpx
    from news_bot.main import get_feed_response

    responses = [
        httpx.Response(429, request=httpx.Request("GET", "https://news.google.com/rss")),
        httpx.Response(200, text="<rss/>", request=httpx.Request("GET", "https://news.google.com/rss")),
    ]

    class Client:
        def get(self, *args, **kwargs):
            return responses.pop(0)

    monkeypatch.setattr("time.sleep", lambda *_: None)
    response = get_feed_response(Client(), "https://news.google.com/rss")
    assert response.status_code == 200
    assert responses == []


def test_bist_analyst_profile_reads_public_consensus_and_broker_rating():
    from news_bot.analyst_data import fetch_analyst_profile

    class Response:
        def __init__(self, text):
            self.text = text
        def raise_for_status(self):
            return None

    class Client:
        def get(self, url, **kwargs):
            if "borsahedef.app" in url:
                return Response("""
                    <main><h1>THYAO hedef fiyat</h1>
                    Konsensüs hedef ₺450,61
                    Kurum sayısı 48
                    En yüksek hedef ₺585,00
                    En düşük hedef ₺300,00
                    39 tanesi Al, 7 tanesi Tut, 0 tanesi Sat
                    Son güncelleme 10.12.2026
                    </main>
                """)
            if "isyatirim.com.tr" in url:
                return Response("""
                    <table><tr><td>THYAO</td><td>AL</td><td>420,00</td>
                    <td>25,0</td><td>11.12.2026</td></tr></table>
                """)
            if "getmidas.com" in url:
                return Response("<html><main>THYAO araştırma notu</main></html>")
            raise AssertionError(url)

    profile = fetch_analyst_profile(Client(), "THYAO", "BIST")
    assert profile is not None
    consensus = next(x for x in profile["providers"] if x["provider"] == "Borsa Hedef")
    assert consensus["target_price"] == 450.61
    assert consensus["analyst_count"] == 48
    assert consensus["buy_count"] == 39
    broker = next(x for x in profile["providers"] if x["provider"] == "İş Yatırım")
    assert broker["rating"] == "AL"
    assert broker["target_price"] == 420.0


def test_us_analyst_profile_reads_marketbeat_consensus():
    from news_bot.analyst_data import fetch_analyst_profile

    class Response:
        text = """
            <h1>Tesla Forecast</h1>
            Consensus Rating Hold
            Based on 41 Analyst Ratings
            Sell 3 Hold 17 Buy 21
            Consensus Price Target $423.54
        """
        def raise_for_status(self):
            return None

    class Client:
        def get(self, url, **kwargs):
            if "marketbeat.com" not in url:
                raise AssertionError(url)
            return Response()

    profile = fetch_analyst_profile(Client(), "TSLA", "US")
    assert profile is not None
    consensus = profile["providers"][0]
    assert consensus["consensus_rating"] == "Hold"
    assert consensus["target_price"] == 423.54
    assert consensus["analyst_count"] == 41
    assert consensus["buy_count"] == 21
    assert consensus["hold_count"] == 17
    assert consensus["sell_count"] == 3


def test_analyst_profile_formatter_shows_source_and_consensus():
    from news_bot.analyst_data import format_analyst_profile

    rendered = format_analyst_profile({
        "symbol": "TSLA",
        "providers": [{
            "provider": "MarketBeat",
            "consensus_rating": "Hold",
            "target_price": 423.54,
            "currency": "USD",
            "analyst_count": 41,
            "buy_count": 21,
            "hold_count": 17,
            "sell_count": 3,
            "url": "https://example.com/tsla",
        }],
        "reports": [],
    })
    assert "Hold" in rendered
    assert "423.54 USD" in rendered
    assert "AL/TUT/SAT 21/17/3" in rendered
    assert "https://example.com/tsla" in rendered


def test_gemini_batch_failure_does_not_block_later_batches(monkeypatch):
    from news_bot.main import analyze_in_batches

    calls = []

    def fake_analyze(batch, api_key, client):
        calls.append([item["id"] for item in batch])
        if batch[0]["id"] == "one":
            raise TimeoutError("simulated Gemini timeout")
        return [{"id": item["id"]} for item in batch]

    monkeypatch.setattr("news_bot.main.analyze_with_gemini", fake_analyze)
    articles = [{"id": str(i)} for i in ["one", "two", "three", "four", "five", "six"]]
    analyzed, errors = analyze_in_batches(articles, "key", None)

    assert calls == [["one", "two", "three", "four", "five"], ["six"]]
    assert [item["id"] for item in analyzed] == ["six"]
    assert len(errors) == 1 and "TimeoutError" in errors[0]


def test_alert_uses_profile_consensus_target_when_article_has_no_target():
    from news_bot.main import format_alert

    item = {
        "source": "Example Feed",
        "url": "https://example.com/story",
        "analysis": {
            "title": "Company outlook improves",
            "summary": "The company improved its outlook.",
            "recommendation": "AL",
            "recommendation_reason": "Outlook improved and earnings visibility increased.",
            "recommendation_horizon": "orta vade",
            "recommendation_confidence": 75,
            "market": "US",
            "affected_assets": ["ABC"],
            "analyst_data": {},
            "analyst_profile": {
                "providers": [{
                    "provider": "MarketBeat",
                    "target_price": 125.5,
                    "currency": "USD",
                }]
            },
        },
    }
    message = format_alert(item)
    assert "KARAR: AL" in message
    assert "Hedef fiyat: 125.50 USD (MarketBeat)" in message
    assert "HABER ÖZETİ" in message
    assert "AYRI ANALİST" not in message
