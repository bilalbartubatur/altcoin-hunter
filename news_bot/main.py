from __future__ import annotations

import hashlib
import difflib
import unicodedata
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import httpx

from .analyst_data import fetch_analyst_profile, format_analyst_profile

STATE_PATH = Path(__file__).with_name("state.json")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
MAX_FEED_ITEMS = int(os.getenv("MAX_FEED_ITEMS", "80"))
MAX_ALERTS_PER_RUN = int(os.getenv("MAX_ALERTS_PER_RUN", "5"))
ALERT_THRESHOLD = int(os.getenv("ALERT_THRESHOLD", "65"))

FEEDS = [
    ("Google News BIST", "bist", "https://news.google.com/rss/search?q=BIST%20OR%20%22Borsa%20%C4%B0stanbul%22%20OR%20BIST100%20hisse&hl=tr&gl=TR&ceid=TR:tr"),
    ("Google News KAP", "bist", "https://news.google.com/rss/search?q=site%3Akap.org.tr%20bildirim%20OR%20bilan%C3%A7o%20OR%20temett%C3%BC&hl=tr&gl=TR&ceid=TR:tr"),
    ("Yahoo Finance BIST Watchlist", "bist", "https://feeds.finance.yahoo.com/rss/2.0/headline?s=THYAO.IS,ASELS.IS,TUPRS.IS,BIMAS.IS,KCHOL.IS,AKBNK.IS,GARAN.IS,ISCTR.IS,EREGL.IS,SAHOL.IS,SISE.IS,TTKOM.IS,FROTO.IS,TCELL.IS,SASA.IS,ASTOR.IS,PGSUS.IS,ENKAI.IS,MGROS.IS,PETKM.IS,TOASO.IS,ARCLK.IS,KOZAL.IS,KOZAA.IS,DOAS.IS,OYAKC.IS,HEKTS.IS,ALARK.IS,CCOLA.IS,ULKER.IS,ENJSA.IS,AEFES.IS,HALKB.IS,VAKBN.IS,TSKB.IS,TURSG.IS,ANSGR.IS,MPARK.IS,GENIL.IS,MIATK.IS,KONTR.IS,CWENE.IS,EUPWR.IS,YEOTK.IS,GESAN.IS,KLSER.IS,QUAGR.IS,CIMSA.IS,AKSEN.IS,ZOREN.IS,KRDMD.IS,BRISA.IS,TAVHL.IS,LOGO.IS,DOHOL.IS,GUBRF.IS,OTKAR.IS,VESTL.IS,VESBE.IS,PENTA.IS,TRGYO.IS,ISGYO.IS,EKGYO.IS,AGHOL.IS,SOKM.IS,TABGD.IS&region=TR&lang=tr-TR"),
    ("Google News BIST Analyst Reports", "analyst_bist", "https://news.google.com/rss/search?q=BIST%20hisse%20hedef%20fiyat%20analist%20raporu%20arac%C4%B1%20kurum&hl=tr&gl=TR&ceid=TR:tr"),
    ("BIST Broker Research Reports", "analyst_bist", "https://news.google.com/rss/search?q=(site%3Aisyatirim.com.tr%20OR%20site%3Aakyatirim.com.tr%20OR%20site%3Agarantibbvayatirim.com.tr%20OR%20site%3Agedik.com)%20(hisse%20raporu%20OR%20hedef%20fiyat%20OR%20model%20portf%C3%B6y)&hl=tr&gl=TR&ceid=TR:tr"),
    ("BIST Public Target Price Updates", "analyst_bist", "https://news.google.com/rss/search?q=BIST%20hedef%20fiyat%20g%C3%BCncelleme%20OR%20arac%C4%B1%20kurum%20%C5%9Firket%20raporu%20OR%20model%20portf%C3%B6y&hl=tr&gl=TR&ceid=TR:tr"),
    ("Midas Analist Notları", "analyst_bist", "https://news.google.com/rss/search?q=site%3Agetmidas.com%2Fmidas-kulaklari%2Fanalist-notlari%20hisse%20OR%20sektor%20OR%20hedef%20fiyat&hl=tr&gl=TR&ceid=TR:tr"),
    ("Midas Analist Tavsiyeleri ve Hedef Fiyatlar", "analyst_bist", "https://news.google.com/rss/search?q=site%3Agetmidas.com%2Fmidas-kulaklari%2Fbultenler%2Fanalist-tavsiyeleri-hedef-fiyat-tahminleri%20hedef%20fiyat%20analist&hl=tr&gl=TR&ceid=TR:tr"),
    ("Google News US Analyst Actions", "analyst_us", "https://news.google.com/rss/search?q=US%20stocks%20analyst%20price%20target%20upgrade%20downgrade%20rating&hl=en-US&gl=US&ceid=US:en"),
    ("US Free Analyst Rating Pages", "analyst_us", "https://news.google.com/rss/search?q=(site%3Astockanalysis.com%20OR%20site%3Amarketbeat.com%20OR%20site%3Ayahoo.com%2Ffinance)%20analyst%20rating%20price%20target%20upgrade%20downgrade&hl=en-US&gl=US&ceid=US:en"),
    ("US Analyst Estimate Revisions", "analyst_us", "https://news.google.com/rss/search?q=US%20stocks%20analyst%20EPS%20estimate%20revision%20revenue%20forecast%20consensus&hl=en-US&gl=US&ceid=US:en"),
    ("Google News US Markets", "us", "https://news.google.com/rss/search?q=US%20stocks%20market%20earnings%20NYSE%20Nasdaq&hl=en-US&gl=US&ceid=US:en"),
    ("Google News US Companies", "us", "https://news.google.com/rss/search?q=US%20company%20earnings%20guidance%20merger%20acquisition%20stocks&hl=en-US&gl=US&ceid=US:en"),
    ("Yahoo Finance US Watchlist", "us", "https://feeds.finance.yahoo.com/rss/2.0/headline?s=AAPL,MSFT,NVDA,AMZN,GOOGL,META,TSLA,AVGO,AMD,PLTR,JPM,LLY,WMT,ORCL,NFLX,BRK-B,COST,XOM,CVX,ABBV,UNH,PG,KO,PEP,CRM,ADBE,CSCO,IBM,QCOM,TXN,INTC,MU,AMAT,LRCX,KLAC,NOW,INTU,PANW,CRWD,SNPS,CDNS,CAT,GE,BA,HON,RTX,LMT,GS,BAC,MS,C,V,MA,AXP,DIS,HD,LOW,MCD,NKE,TMO,ISRG,MRK,PFE,AMGN,COIN,HOOD,SOFI,RBLX,UBER,ABNB,SHOP,ARM,SMCI,MSTR,TGT,UPS,FDX&region=US&lang=en-US"),
    ("Federal Reserve", "macro", "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("BLS", "macro", "https://www.bls.gov/feed/bls_latest.rss"),
    ("SEC", "us_regulation", "https://www.sec.gov/news/pressreleases.rss"),
]
USER_AGENT = "EquityNewsIntelligenceBot/1.0"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", value)).strip()


def parse_datetime(value: str | None) -> str:
    if not value:
        return utc_now().isoformat()
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return utc_now().isoformat()
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def child_text(element: ET.Element, names: set[str]) -> str:
    for child in list(element):
        if local_name(child.tag) in names:
            return clean_text(" ".join(child.itertext()))
    return ""


def canonical_url(url: str) -> str:
    try:
        parts = urlsplit(url.strip())
        if not parts.scheme or not parts.netloc:
            return url.strip()
        return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), "", ""))
    except ValueError:
        return url.strip()


def normalize_title(value: str) -> str:
    value = unicodedata.normalize("NFKD", clean_text(value).lower())
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = re.sub(r"\b(son dakika|breaking|guncelleme|update|watch)\b", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def title_fingerprint(title: str) -> str:
    normalized = normalize_title(title)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest() if normalized else ""


def same_story(left: str, right: str) -> bool:
    a, b = normalize_title(left), normalize_title(right)
    if not a or not b:
        return False
    if a == b:
        return True
    if min(len(a), len(b)) < 28:
        return False
    similarity = difflib.SequenceMatcher(None, a, b).ratio()
    words_a, words_b = set(a.split()), set(b.split())
    overlap = len(words_a & words_b) / max(1, len(words_a | words_b))
    return similarity >= 0.90 or (similarity >= 0.84 and overlap >= 0.78)


def deduplicate_articles(articles: list[dict[str, Any]], known_titles: list[str] | None = None) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    titles = list(known_titles or [])
    for article in sorted(articles, key=lambda x: x.get("published_at", ""), reverse=True):
        title = article.get("title", "")
        if any(same_story(title, old) for old in titles[-3000:]):
            continue
        kept.append(article)
        titles.append(title)
    return kept


def article_id(article: dict[str, Any]) -> str:
    basis = canonical_url(article.get("url", "")) or (article.get("source", "") + "|" + article.get("title", ""))
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def parse_feed(xml_text: str, source: str, category: str) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    entries = [node for node in root.iter() if local_name(node.tag) in {"item", "entry"}]
    output = []
    for entry in entries:
        title = child_text(entry, {"title"})
        link = ""
        for child in list(entry):
            if local_name(child.tag) == "link":
                link = child.attrib.get("href", "") or clean_text(" ".join(child.itertext()))
                if link:
                    break
        summary = child_text(entry, {"description", "summary", "content", "encoded"})
        published = child_text(entry, {"pubdate", "published", "updated", "date"})
        if not title or not link:
            continue
        item = {
            "source": source,
            "feed_category": category,
            "title": title[:350],
            "description": summary[:1200],
            "url": canonical_url(link),
            "published_at": parse_datetime(published),
        }
        item["id"] = article_id(item)
        output.append(item)
    return output


class ArticleTextParser(HTMLParser):
    """Extract readable article headings and paragraphs without external dependencies."""
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.capture_depth = 0
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self.skip_depth += 1
        elif not self.skip_depth and tag in {"article", "main", "p", "h1", "h2", "h3", "li"}:
            self.capture_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self.skip_depth:
            self.skip_depth -= 1
        elif not self.skip_depth and tag in {"article", "main", "p", "h1", "h2", "h3", "li"} and self.capture_depth:
            self.capture_depth -= 1
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self.capture_depth and not self.skip_depth:
            value = clean_text(data)
            if value:
                self.parts.append(value)


def enrich_analyst_articles(articles: list[dict[str, Any]], client: httpx.Client, limit: int = 10) -> list[dict[str, Any]]:
    """Fetch full public report/article text for a bounded number of analyst items."""
    candidates = [a for a in articles if a.get("feed_category") in {"analyst_bist", "analyst_us"}][:limit]
    for article in candidates:
        try:
            response = client.get(
                article["url"],
                headers={"User-Agent": USER_AGENT},
                timeout=httpx.Timeout(9.0, connect=5.0),
            )
            response.raise_for_status()
            parser = ArticleTextParser()
            parser.feed(response.text[:1_500_000])
            body = clean_text(" ".join(parser.parts))
            if len(body) >= 250:
                article["description"] = (article.get("description", "") + "\n\nRAPOR/HABER METNİ: " + body[:6500])[:7800]
                article["full_text_fetched"] = True
            else:
                article["full_text_fetched"] = False
        except Exception:
            article["full_text_fetched"] = False
    return articles


def get_feed_response(client: httpx.Client, url: str) -> httpx.Response:
    """Fetch a feed with bounded backoff for Google News rate limits."""
    import time

    is_google_news = "news.google.com" in url
    for attempt in range(2 if is_google_news else 1):
        response = client.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"},
            timeout=httpx.Timeout(12.0, connect=5.0),
        )
        if response.status_code == 429 and is_google_news and attempt < 1:
            time.sleep(4)
            continue
        response.raise_for_status()
        return response
    raise RuntimeError("Feed request exhausted retry attempts")


def fetch_news(client: httpx.Client) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    gathered = []
    errors = []
    diagnostics = {"sources": [], "category_counts": {}}
    for source, category, url in FEEDS:
        try:
            response = get_feed_response(client, url)
            response.raise_for_status()
            parsed = parse_feed(response.text, source, category)
            gathered.extend(parsed)
            diagnostics["sources"].append({"source": source, "category": category, "fetched": len(parsed), "status": "ok"})
        except Exception as exc:
            errors.append(f"{source}: {type(exc).__name__}: {exc}")
            diagnostics["sources"].append({"source": source, "category": category, "fetched": 0, "status": "error", "error": str(exc)[:240]})
    unique = {item["id"]: item for item in gathered}
    cutoff = utc_now() - timedelta(hours=48)
    fresh = []
    for item in unique.values():
        try:
            if datetime.fromisoformat(item["published_at"]) >= cutoff:
                fresh.append(item)
        except ValueError:
            fresh.append(item)
    fresh.sort(key=lambda item: item["published_at"], reverse=True)
    limits = {"bist": 55, "us": 55, "analyst_bist": 30, "analyst_us": 30, "macro": 8, "us_regulation": 2}
    selected = []
    for category, limit in limits.items():
        bucket = [x for x in fresh if x["feed_category"] == category]
        diagnostics["category_counts"][category] = {"fresh": len(bucket), "selected": min(len(bucket), limit)}
        selected.extend(bucket[:limit])
    selected.sort(key=lambda item: item["published_at"], reverse=True)
    # Reserve feed capacity for analyst reports so market-news volume cannot crowd them out.
    analyst_items = [x for x in selected if x["feed_category"] in {"analyst_bist", "analyst_us"}]
    other_items = [x for x in selected if x["feed_category"] not in {"analyst_bist", "analyst_us"}]
    prioritized = analyst_items + other_items
    return prioritized[:MAX_FEED_ITEMS], errors, diagnostics


def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"seen_ids": [], "seen_titles": [], "recent_analysis": [], "last_digest_date": ""}
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("state root is not an object")
        data.setdefault("seen_ids", [])
        data.setdefault("seen_titles", [])
        data.setdefault("recent_analysis", [])
        data.setdefault("last_digest_date", "")
        return data
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError("news_bot/state.json is unreadable; inspect it before resetting state") from exc


def save_state(state: dict[str, Any]) -> None:
    temporary = STATE_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(STATE_PATH)


def extract_json(response_text: str) -> dict[str, Any]:
    start, end = response_text.find("{"), response_text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Gemini response did not contain JSON")
    result = json.loads(response_text[start:end + 1])
    if not isinstance(result, dict) or not isinstance(result.get("items"), list):
        raise ValueError("Gemini JSON must contain an items array")
    return result


def normalize_analyst_data(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        value = {}
    def clean_optional(name: str, limit: int = 100) -> str | None:
        raw = value.get(name)
        if raw is None:
            return None
        result = clean_text(str(raw))[:limit]
        return result or None
    def number_optional(name: str) -> float | None:
        raw = value.get(name)
        if raw is None or raw == "":
            return None
        try:
            number = float(str(raw).replace(",", "."))
            return number if 0 < number < 1e12 else None
        except (TypeError, ValueError):
            return None
    count = number_optional("analyst_count")
    return {
        "firm": clean_optional("firm"),
        "action": clean_optional("action"),
        "rating": clean_optional("rating"),
        "target_price": number_optional("target_price"),
        "previous_target_price": number_optional("previous_target_price"),
        "currency": clean_optional("currency", 12),
        "horizon": clean_optional("horizon"),
        "analyst_count": int(count) if count is not None and count.is_integer() else None,
    }


def analyze_with_gemini(articles: list[dict[str, Any]], api_key: str, client: httpx.Client) -> list[dict[str, Any]]:
    if not articles:
        return []
    prompt = (
        "Sen BIST ve ABD hisse senedi piyasalarında uzman bir finansal haber analistisin. Haberleri TÜRKÇE analiz et. Kripto varlıkları analiz etme; Borsa İstanbul, NYSE/Nasdaq hisseleri ve bu piyasaları etkileyen makro gelişmelere odaklan. "
        "Yalnızca verilen başlık/açıklamaya dayan; kaynakta olmayan ayrıntı, gerekçe, kurum, hedef fiyat veya ticker uydurma. Her haber için id alanını aynen geri ver. "
        "ÖNEMLİ KALİTE KURALI: Birden fazla şirketi topluca anan haftalık özet/roundup haberini, tek tek şirketlerde doğrulanmış olay gibi sunma. "
        "Aracı kurumun resmi rating/target-price aksiyonlarında alert=true için şirket + kurum + açık aksiyon bulunmalı. Midas Analist Notları gibi şirket araştırmalarında kurum tavsiyesi şart değildir; tek hisseye özgü, somut ve yatırım açısından önemli analiz varsa alert=true olabilir. "
        "Birden fazla şirketi genel biçimde ele alan Midas yazılarını tek hisse olayı gibi gösterme. affected_symbols yalnızca kaynakta açıkça geçen hisseyi/hisseleri içermeli. "
        "Bir haberde 3 veya daha fazla ticker geçiyorsa ve her biri için ayrı, doğrulanabilir olay yoksa alert=false. "
        "Kurum, aksiyon, öneri, hedef fiyat, önceki hedef fiyat, para birimi, vade ve analist sayısını SADECE kaynak metinde açıkça varsa çıkar; yoksa null bırak. "
        "Özet, haberde gerçekten ne olduğunu söylemeli; neden önemli kısmı şirketin işi/finansalları/sektörüyle somut bağlantı kurmalı. "
        "Genel ve her habere uyabilecek kalıp cümleler yazma (ör. 'satış baskısı yaratabilir'). Somut bağlantı kurulamıyorsa neden önemli alanında bunu açıkça belirt ve alert=false yap. "
        "Takip notu ölçülebilir bir sonraki gelişmeyi belirtmeli; kaynakta olmayan beklenti üretmemeli. "
        "Her item alanları: id, title (olayın özünü anlatan kısa Türkçe başlık), summary (1-2 somut tarafsız cümle), "
        "why_it_matters (bu şirket/hisse için özel ve gerekçeli), market (BIST/US/BOTH/MACRO), affected_symbols (kanıt varsa hisse kodları, yoksa []), "
        "impact (positive/negative/mixed/neutral/unclear), impact_score (0-100; etkinin büyüklüğü, yön değil), "
        "confidence (0-100; kaynak açıklığının güveni, tahmin kesinliği değil), timeframe (immediate/short_term/medium_term/long_term), "
        "category (company/earnings/guidance/merger/regulation/macro/sector/market/analyst_report/rating_change/target_price/other), "
        "action_note (somut takip maddesi), recommendation (AL/TUT/SAT; haber ve erişilebilir analist raporlarının sentezine dayalı model görüşü; veri yetersizse TUT), recommendation_reason (iki somut cümle), recommendation_horizon (kısa/orta/uzun vade), recommendation_confidence (0-100), analyst_summary (erişilen analist raporlarının özeti; rapor bulunamadıysa açıkça belirt), alert (true/false), analyst_data (object: firm, action, rating, target_price, previous_target_price, currency, horizon, analyst_count; bilinmeyen alanlar null). "
        "Analist raporunu haberden ayrı değerlendir: kaynakta kurum/tavsiye/hedef fiyat varsa yaz, yoksa uydurma. Midas Analist Notları şirket/sektör araştırması olabilir; bunu otomatik olarak aracı kurum AL/SAT tavsiyesi gibi gösterme. Hisse için erişilebilir rapor yoksa analyst_summary alanında Bu hisse için doğrulanabilir güncel analist raporu bulunamadı de. recommendation yalnızca modelin haber+rapor sentezidir; analist tavsiyesiyle karıştırma. Kripto haberlerini bildirim adayı yapma. BIST şirketlerini BIST koduyla, ABD şirketlerini ticker ile yaz. "
        "Söylentiyi gerçek gibi sunma; yön belirsizse unclear kullan. "
        "Yalnızca JSON döndür: {\"items\":[...]}. Haberler: "
        + json.dumps(articles, ensure_ascii=False)
    )
    # Try alternate Flash endpoints when the configured model is overloaded or rate-limited.
    # 429/503 on one model must not silently prevent all news analysis.
    models = list(dict.fromkeys([MODEL, "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]))
    response = None
    last_error = None
    import time
    for model in models:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(2):
            try:
                candidate = client.post(
                    endpoint,
                    headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
                    },
                    timeout=httpx.Timeout(55.0, connect=12.0),
                )
                candidate.raise_for_status()
                response = candidate
                break
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_error = exc
                if isinstance(exc, httpx.HTTPStatusError):
                    code = exc.response.status_code
                    if code < 500 and code != 429:
                        raise
                    # Quota/rate-limit is model-specific in many projects: switch model immediately.
                    if code == 429:
                        break
                if attempt == 0 and not (isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429):
                    time.sleep(2)
        if response is not None:
            break
    if response is None:
        if last_error:
            raise last_error
        raise RuntimeError("Gemini primary and fallback models failed")
    payload = response.json()
    response_text = payload["candidates"][0]["content"]["parts"][0]["text"]
    parsed = extract_json(response_text)
    originals = {article["id"]: article for article in articles}
    output = []
    for item in parsed["items"]:
        if not isinstance(item, dict) or str(item.get("id", "")) not in originals:
            continue
        original = originals[str(item["id"])]
        try:
            score = max(0, min(100, int(item.get("impact_score", 0))))
            confidence = max(0, min(100, int(item.get("confidence", 0))))
        except (TypeError, ValueError):
            score, confidence = 0, 0
        assets = item.get("affected_symbols", item.get("affected_assets", []))
        if not isinstance(assets, list):
            assets = []
        analyst_data = normalize_analyst_data(item.get("analyst_data"))
        category = str(item.get("category", original["feed_category"]))
        recommendation_confidence_raw = item.get("recommendation_confidence", confidence)
        recommendation_confidence = (
            max(0, min(100, int(recommendation_confidence_raw)))
            if str(recommendation_confidence_raw).lstrip("-").isdigit() else confidence
        )
        recommendation = str(item.get("recommendation", "TUT")).upper()
        if recommendation not in {"AL", "TUT", "SAT"}:
            recommendation = "TUT"
        if len(assets) != 1 or recommendation_confidence < 60:
            recommendation = "TUT"
        alert = bool(item.get("alert", False))
        # Analyst-action alerts require a named brokerage, a named action and one clearly identified stock.
        # This blocks vague multi-stock weekly roundups from being presented as verified downgrades.
        if category in {"analyst_report", "rating_change", "target_price"}:
            is_midas_research = str(original.get("source", "")).startswith("Midas ")
            if len(assets) != 1 or (
                not is_midas_research and (not analyst_data.get("firm") or not analyst_data.get("action"))
            ):
                alert = False
        output.append({
            **original,
            "analysis": {
                "title": clean_text(str(item.get("title", original["title"])))[:220],
                "summary": clean_text(str(item.get("summary", "")))[:650],
                "why_it_matters": clean_text(str(item.get("why_it_matters", "")))[:650],
                "impact": str(item.get("impact", "unclear")).lower(),
                "impact_score": score,
                "confidence": confidence,
                "timeframe": str(item.get("timeframe", "unclear")),
                "affected_assets": [str(x).upper()[:20] for x in assets[:8]],
                "category": category,
                "market": str(item.get("market", "BIST" if original["feed_category"] in {"bist", "analyst_bist"} else "US" if original["feed_category"] in {"us", "analyst_us", "us_regulation"} else "MACRO" if original["feed_category"] == "macro" else "US")).upper(),
                "action_note": clean_text(str(item.get("action_note", "")))[:400],
                "recommendation": recommendation,
                "recommendation_reason": clean_text(str(item.get("recommendation_reason", "")))[:500],
                "recommendation_horizon": clean_text(str(item.get("recommendation_horizon", item.get("timeframe", "belirsiz"))))[:50],
                "recommendation_confidence": recommendation_confidence,
                "analyst_summary": clean_text(str(item.get("analyst_summary", "Bu hisse için doğrulanabilir güncel analist raporu bulunamadı.")))[:700],
                "alert": alert,
                "analyst_data": analyst_data,
            },
        })
    return output


def analyze_in_batches(
    articles: list[dict[str, Any]], api_key: str, client: httpx.Client
) -> tuple[list[dict[str, Any]], list[str]]:
    analyzed: list[dict[str, Any]] = []
    errors: list[str] = []
    # Small requests avoid Gemini read timeouts on large mixed-market prompts.
    batch_size = 5
    # Avoid exhausting free-tier daily quotas in a single scheduled run.
    articles = articles[:15]
    for offset in range(0, len(articles), batch_size):
        batch = articles[offset:offset + batch_size]
        try:
            analyzed.extend(analyze_with_gemini(batch, api_key, client))
        except Exception as exc:
            status = f" HTTP {exc.response.status_code}" if isinstance(exc, httpx.HTTPStatusError) else ""
            errors.append(f"Gemini batch {offset // batch_size + 1}:{status} {type(exc).__name__}: {exc}")
            # Keep processing later batches; failed stories remain unseen and retry next scan.
            continue
    return analyzed, errors


def attach_matching_analyst_reports(
    items: list[dict[str, Any]], context_items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Attach the freshest same-ticker analyst item to each company-news alert."""
    reports = [
        x for x in context_items
        if x.get("feed_category") in {"analyst_bist", "analyst_us"}
        and x.get("analysis", {}).get("affected_assets")
    ]
    reports.sort(key=lambda x: x.get("published_at", ""), reverse=True)
    for item in items:
        if item.get("feed_category") in {"analyst_bist", "analyst_us"}:
            continue
        analysis = item.get("analysis", {})
        symbols = set(analysis.get("affected_assets", []))
        if len(symbols) != 1:
            continue
        matches = [
            report for report in reports
            if report.get("id") != item.get("id")
            and symbols.intersection(report.get("analysis", {}).get("affected_assets", []))
        ]
        if not matches:
            continue
        report = matches[0]
        report_analysis = report.get("analysis", {})
        report_data = report_analysis.get("analyst_data", {})
        report_summary = report_analysis.get("analyst_summary") or report_analysis.get("summary", "")
        analysis["analyst_summary"] = (
            f"{report_analysis.get('title', report.get('title', 'Analist raporu'))}: "
            f"{report_summary} Kaynak: {report.get('url', '')}"
        )[:700]
        if not analysis.get("analyst_data") or not any(analysis["analyst_data"].values()):
            analysis["analyst_data"] = report_data
    return items



def collect_analyst_profiles(
    client: httpx.Client, items: list[dict[str, Any]], state: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """Independent symbol-level analyst scan with a six-hour cache."""
    now = utc_now()
    cache = state.setdefault("analyst_profiles", {})
    profiles: dict[str, dict[str, Any]] = {}
    requested: dict[str, str] = {}
    for item in items:
        analysis = item.get("analysis", {})
        symbols = analysis.get("affected_assets", [])
        market = str(analysis.get("market", "")).upper()
        if len(symbols) != 1 or market not in {"BIST", "US"}:
            continue
        symbol = str(symbols[0]).upper()
        if symbol.startswith("^") or symbol in {"XU100", "SPX", "NDX", "DJI"}:
            continue
        requested[symbol] = market

    for symbol, market in requested.items():
        cached = cache.get(symbol)
        if isinstance(cached, dict) and cached.get("market") == market and is_recent(
            cached.get("fetched_at", ""), now - timedelta(hours=6)
        ):
            profiles[symbol] = cached
            continue
        try:
            profile = fetch_analyst_profile(client, symbol, market)
        except Exception as exc:
            profile = None
            print(f"ANALYST_PROFILE_ERROR {symbol}: {type(exc).__name__}: {exc}")
        if profile is None:
            profile = {
                "symbol": symbol, "market": market, "providers": [], "reports": [],
                "status": "unavailable",
            }
        profile["fetched_at"] = now.isoformat()
        cache[symbol] = profile
        profiles[symbol] = profile

    # Keep a bounded 30-day history/cache; latest snapshot per symbol wins.
    cutoff = now - timedelta(days=30)
    state["analyst_profiles"] = {
        symbol: profile for symbol, profile in cache.items()
        if isinstance(profile, dict) and is_recent(profile.get("fetched_at", ""), cutoff)
    }
    return profiles


def format_analyst_report_alert(item: dict[str, Any]) -> str:
    """Format a source-backed analyst report without requiring Gemini analysis."""
    market = "BIST" if item.get("feed_category") == "analyst_bist" else "ABD"
    summary = clean_text(item.get("description", ""))[:2200]
    if not summary:
        summary = "Kaynak akışında rapor başlığı ve bağlantısı bulundu; yayın sayfasından ayrıntıları inceleyin."
    return (
        f"ANALİST RAPORU | {market}\\n"
        f"{item.get('title', 'Analist raporu')}\\n\\n"
        f"KAYNAK: {item.get('source', 'Belirtilmedi')}\\n"
        f"YAYIN: {item.get('published_at', 'Tarih belirtilmedi')}\\n\\n"
        f"RAPOR ÖZETİ / KAYNAK AÇIKLAMASI\\n{summary}\\n\\n"
        f"RAPOR LİNKİ: {item.get('url', '')}\\n"
        "Not: Bu bildirim kaynak akışındaki rapor duyurusudur. İçerikte açıkça yazmayan AL/TUT/SAT veya hedef fiyat bilgisi eklenmemiştir."
    )


def send_independent_analyst_reports(
    articles: list[dict[str, Any]], state: dict[str, Any],
    token: str, chat_id: str, client: httpx.Client,
) -> int:
    """Send analyst-report RSS items independently of news analysis and Gemini."""
    seen = set(state.get("seen_analyst_report_ids", []))
    candidates = [
        item for item in articles
        if item.get("feed_category") in {"analyst_bist", "analyst_us"}
        and item.get("id") not in seen
    ]
    candidates.sort(key=lambda item: item.get("published_at", ""), reverse=True)
    sent_ids = []
    for item in candidates[:5]:
        send_telegram(format_analyst_report_alert(item), token, chat_id, client)
        sent_ids.append(item["id"])
    if sent_ids:
        state["seen_analyst_report_ids"] = list(dict.fromkeys(
            list(state.get("seen_analyst_report_ids", [])) + sent_ids
        ))[-2000:]
    return len(sent_ids)


def format_alert(item: dict[str, Any]) -> str:
    analysis = item["analysis"]
    assets = ", ".join(analysis["affected_assets"]) or "Belirtilmedi"
    analyst = analysis.get("analyst_data") or {}
    labels = [
        ("firm", "Kurum"), ("action", "Aksiyon"), ("rating", "Tavsiye"),
        ("target_price", "Yeni hedef fiyat"), ("previous_target_price", "Önceki hedef fiyat"),
        ("currency", "Para birimi"), ("horizon", "Hedef vade"), ("analyst_count", "Analist sayısı"),
    ]
    analyst_lines = [f"• {label}: {analyst[key]}" for key, label in labels if analyst.get(key) is not None]
    analyst_section = "\n".join(analyst_lines) if analyst_lines else "Bu haberde doğrulanabilir kurum/hedef fiyat verisi çıkarılamadı."
    market = analysis.get("market", "BIST/ABD")
    impact = analysis["impact"].upper()
    category = analysis["category"].replace("_", " ").upper()
    recommendation = analysis.get("recommendation", "TUT")
    return (
        f"📌 {market} | {category}\n"
        f"{analysis['title']}\n\n"
        f"HİSSE: {assets}\n"
        f"ETKİ: {impact} | ETKİ SKORU: {analysis['impact_score']}/100 | KAYNAK GÜVENİ: {analysis['confidence']}/100\n\n"
        f"NE OLDU?\n{analysis['summary']}\n\n"
        f"HİSSEYE ETKİSİ\n{analysis['why_it_matters']}\n\n"
        f"MODEL GÖRÜŞÜ: {recommendation}\n"
        f"Gerekçe: {analysis.get('recommendation_reason', '')}\n"
        f"Vade: {analysis.get('recommendation_horizon', analysis.get('timeframe', 'belirsiz'))} | Güven: {analysis.get('recommendation_confidence', analysis['confidence'])}/100\n\n"
        f"ANALİST RAPORU / TAVSİYESİ — HABERDEN AYRI TARAMA (ANALİST DETAYI)\n{analysis.get('analyst_summary', 'Haber metninde kurum raporu tespit edilmedi.')}\n"
        f"{analyst_section}\n\n"
        f"AYRI ANALİST VERİSİ / KONSENSÜS\n{format_analyst_profile(analysis.get('analyst_profile', {'symbol': assets, 'providers': [], 'reports': []}))}\n\n"
        f"İZLENECEK NOKTA\n{analysis['action_note']}\n\n"
        f"KAYNAK: {item['source']}\n"
        f"Orijinal başlık: {item.get('title', analysis['title'])}\n"
        f"Haber/rapor: {item['url']}\n"
        f"Not: AL/TUT/SAT model değerlendirmesidir; aracı kurum tavsiyesi veya kesin getiri vaadi değildir."
    )


def send_telegram(message: str, token: str, chat_id: str, client: httpx.Client) -> None:
    endpoint = f"https://api.telegram.org/bot{token}/sendMessage"
    import time

    for offset in range(0, len(message), 3800):
        payload = {
            "chat_id": chat_id, "text": message[offset:offset + 3800],
            "disable_web_page_preview": True,
        }
        for attempt in range(4):
            try:
                response = client.post(endpoint, json=payload, timeout=httpx.Timeout(30.0, connect=15.0))
                response.raise_for_status()
                result = response.json()
                if not result.get("ok"):
                    raise RuntimeError(f"Telegram API rejected the message: {result}")
                break
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                retryable = not isinstance(exc, httpx.HTTPStatusError) or (
                    exc.response.status_code == 429 or exc.response.status_code >= 500
                )
                if not retryable or attempt == 3:
                    raise
                retry_after = 0
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
                    try:
                        retry_after = int(exc.response.json().get("parameters", {}).get("retry_after", 0))
                    except (ValueError, TypeError):
                        retry_after = 0
                time.sleep(max(retry_after, 2 ** attempt))


def is_recent(value: str, cutoff: datetime) -> bool:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed >= cutoff
    except (TypeError, ValueError):
        return False


def run() -> None:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    telegram_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not gemini_key or not telegram_token or not telegram_chat_id:
        raise RuntimeError("GEMINI_API_KEY, TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are required")
    state = load_state()
    seen = set(state["seen_ids"])
    with httpx.Client(timeout=httpx.Timeout(20.0, connect=8.0), follow_redirects=True) as client:
        articles, feed_errors, feed_diagnostics = fetch_news(client)
        # Analyst reports are delivered directly from their source feeds; this path
        # does not call Gemini and does not wait for a qualifying news alert.
        analyst_reports_sent = send_independent_analyst_reports(
            articles, state, telegram_token, telegram_chat_id, client
        )
        known_titles = [str(x) for x in state.get("seen_titles", [])]
        deduped_articles = deduplicate_articles(articles, known_titles)
        unseen = [article for article in deduped_articles if article["id"] not in seen]
        feed_diagnostics["duplicate_headlines_removed"] = len(articles) - len(deduped_articles)
        analyst_enriched = enrich_analyst_articles(unseen, client)
        analyses, analysis_errors = analyze_in_batches(analyst_enriched, gemini_key, client) if unseen else ([], [])
        analyst_context = list(state.get("recent_analysis", [])) + analyses
        analyses = attach_matching_analyst_reports(analyses, analyst_context)
        profile_candidates = [
            item for item in analyses
            if item.get("analysis", {}).get("alert")
            and item.get("analysis", {}).get("impact_score", 0) >= ALERT_THRESHOLD
        ]
        analyst_profiles = collect_analyst_profiles(client, profile_candidates, state)
        for item in analyses:
            symbols = item.get("analysis", {}).get("affected_assets", [])
            if len(symbols) == 1:
                profile = analyst_profiles.get(str(symbols[0]).upper())
                if profile:
                    item["analysis"]["analyst_profile"] = profile
        alerts = sorted(
            [item for item in analyses if item["analysis"]["alert"] and item["analysis"]["impact_score"] >= ALERT_THRESHOLD],
            key=lambda item: item["analysis"]["impact_score"],
            reverse=True,
        )[:MAX_ALERTS_PER_RUN]
        for item in alerts:
            send_telegram(format_alert(item), telegram_token, telegram_chat_id, client)

        now = utc_now()
        # If the AI provider blocks every model, notify instead of failing silently.
        if unseen and not analyses and analysis_errors:
            last_notice = state.get("last_ai_error_notice", "")
            notice_due = not is_recent(last_notice, now - timedelta(hours=6))
            if notice_due:
                send_telegram(
                    "BOT DURUM UYARISI\nHaber kaynakları çalışıyor ancak Gemini analiz servisleri yanıt vermedi. "
                    "Bu taramada haberler AL/TUT/SAT değerlendirmesinden geçirilemedi. "
                    "Haberler kayıp olarak işaretlenmedi; sonraki taramada yeniden denenecek.\n"
                    + "\n".join(analysis_errors[:3]),
                    telegram_token, telegram_chat_id, client,
                )
                state["last_ai_error_notice"] = now.isoformat()
        run_count = int(state.get("run_count", 0)) + 1
        recent = [
            item for item in state.get("recent_analysis", [])
            if item.get("feed_category") in {"bist", "us", "analyst_bist", "analyst_us", "macro", "us_regulation"}
            and is_recent(item.get("published_at", ""), now - timedelta(hours=24))
        ]
        recent.extend(analyses)
        recent = recent[-100:]
        # Only successfully analyzed stories are marked seen. Failed batches retry next scan.
        successful_ids = {item["id"] for item in analyses}
        state["seen_ids"] = list(dict.fromkeys(state["seen_ids"] + list(successful_ids)))[-3000:]
        state["seen_titles"] = list(dict.fromkeys(
            state.get("seen_titles", []) + [item.get("title", "") for item in analyses]
        ))[-3000:]

        state["recent_analysis"] = recent
        state["updated_at"] = now.isoformat()
        state["run_count"] = run_count
        last_run = {
            "fetched": len(articles), "new": len(unseen), "analyzed": len(analyses),
            "alerts_sent": len(alerts), "analyst_reports_sent": analyst_reports_sent,
            "feed_errors": feed_errors[:12],
            "analysis_errors": analysis_errors[:12],
            "feed_diagnostics": feed_diagnostics,
            "analyst_profile_stats": {
                "symbols_checked": len(analyst_profiles),
                "profiles_found": sum(1 for profile in analyst_profiles.values() if profile.get("providers") or profile.get("reports")),
                "provider_records": sum(len(profile.get("providers", [])) for profile in analyst_profiles.values()),
                "midas_reports": sum(len(profile.get("reports", [])) for profile in analyst_profiles.values()),
            },
        }
        state["last_run"] = last_run
        save_state(state)
        print("NEWS_BOT_RUN=" + json.dumps(state["last_run"], ensure_ascii=False))
        print("SOURCE_DIAGNOSTICS=" + json.dumps(feed_diagnostics, ensure_ascii=False))
        if feed_errors:
            print("FEED_WARNINGS=" + json.dumps(feed_errors, ensure_ascii=False))


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        print(f"NEWS_BOT_FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
