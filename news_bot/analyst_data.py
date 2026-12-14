from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin

BIST_CONSENSUS_URL = "https://borsahedef.app/hisse/{symbol}"
BIST_BROKER_URL = "https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/takip-listesi.aspx?hl=tr-TR"
MIDAS_NOTES_URL = "https://www.getmidas.com/midas-kulaklari/analist-notlari/"
USER_AGENT = "EquityNewsIntelligenceBot/1.0"


class PageText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self._anchor_depth = 0
        self._anchor_href = ""
        self._anchor_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_map = dict(attrs)
        if tag == "a":
            self._anchor_depth += 1
            if self._anchor_depth == 1:
                self._anchor_href = attrs_map.get("href") or ""
                self._anchor_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._anchor_depth:
            self._anchor_depth -= 1
            if self._anchor_depth == 0:
                label = " ".join(self._anchor_text)
                if self._anchor_href:
                    self.links.append((label, self._anchor_href))
                self._anchor_href = ""
                self._anchor_text = []

    def handle_data(self, data: str) -> None:
        value = re.sub(r"\s+", " ", data).strip()
        if value:
            self.parts.append(value)
            if self._anchor_depth:
                self._anchor_text.append(value)


def _page(client: Any, url: str) -> tuple[str, list[tuple[str, str]]]:
    response = client.get(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        timeout=12.0,
    )
    response.raise_for_status()
    parser = PageText()
    parser.feed(response.text[:2_000_000])
    return re.sub(r"\s+", " ", " ".join(parser.parts)), parser.links


def _number(value: str) -> float | None:
    value = value.strip().replace("₺", "").replace("$", "").replace("€", "").replace("%", "")
    if not value:
        return None
    if "," in value and "." in value:
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    elif "," in value:
        value = value.replace(".", "").replace(",", ".")
    try:
        return float(value)
    except ValueError:
        return None


def _bist_consensus(client: Any, symbol: str) -> dict[str, Any] | None:
    url = BIST_CONSENSUS_URL.format(symbol=symbol.upper())
    text, _ = _page(client, url)
    if "Konsensüs hedef" not in text and "Kurum sayısı" not in text:
        return None

    def capture(pattern: str) -> str | None:
        match = re.search(pattern, text, re.IGNORECASE)
        return match.group(1).strip() if match else None

    target_raw = capture(r"Konsensüs hedef\s*₺?\s*([\d.,]+)")
    analyst_count_raw = capture(r"Kurum sayısı\s*(\d+)")
    high_raw = capture(r"En yüksek hedef\s*₺?\s*([\d.,]+)")
    low_raw = capture(r"En düşük hedef\s*₺?\s*([\d.,]+)")
    counts = re.search(r"(\d+)\s+tanesi Al,\s*(\d+)\s+tanesi Tut,\s*(\d+)\s+tanesi Sat", text, re.IGNORECASE)
    summary = capture(r"([^.!?]{0,220}aracı kurum hedef fiyat yayınlamış[^.!?]*\.)")
    if not target_raw and not analyst_count_raw and not counts:
        return None
    return {
        "provider": "Borsa Hedef",
        "consensus_rating": "AL ağırlıklı" if counts and int(counts.group(1)) > int(counts.group(2)) + int(counts.group(3)) else "TUT ağırlıklı" if counts else None,
        "target_price": _number(target_raw or ""),
        "currency": "TRY",
        "analyst_count": int(analyst_count_raw) if analyst_count_raw else None,
        "buy_count": int(counts.group(1)) if counts else None,
        "hold_count": int(counts.group(2)) if counts else None,
        "sell_count": int(counts.group(3)) if counts else None,
        "high_target": _number(high_raw or ""),
        "low_target": _number(low_raw or ""),
        "summary": summary or f"{symbol.upper()} için Borsa Hedef analist konsensüsü.",
        "url": url,
        "as_of": capture(r"Son güncelleme\s*(\d{2}\.\d{2}\.\d{4})"),
    }


def _isyatirim_recommendation(client: Any, symbol: str) -> dict[str, Any] | None:
    text, _ = _page(client, BIST_BROKER_URL)
    # Match the official public table row: ticker, recommendation, target, upside and date.
    pattern = (
        rf"\b{re.escape(symbol.upper())}\b\s+"
        rf"(AL|TUT|SAT|G\.G\.|Ö\.Y\.)\s+"
        rf"([\d.,]+)?\s*"
        rf"(-?[\d.,]+)?\s*"
        rf"(\d{{2}}\.\d{{2}}\.\d{{4}})"
    )
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return None
    return {
        "provider": "İş Yatırım",
        "rating": match.group(1).upper(),
        "target_price": _number(match.group(2) or ""),
        "currency": "TRY",
        "as_of": match.group(4),
        "url": BIST_BROKER_URL,
    }


def _midas_reports(client: Any, symbol: str, limit: int = 2) -> list[dict[str, str]]:
    _, links = _page(client, MIDAS_NOTES_URL)
    candidates: list[dict[str, str]] = []
    seen: set[str] = set()
    for label, href in links:
        normalized = re.sub(r"\s+", " ", label).strip()
        if not normalized or symbol.upper() not in normalized.upper():
            continue
        url = urljoin(MIDAS_NOTES_URL, href)
        if url in seen or "/midas-kulaklari/" not in url:
            continue
        seen.add(url)
        try:
            body, _ = _page(client, url)
        except Exception:
            continue
        if symbol.upper() not in body.upper():
            continue
        candidates.append({"title": normalized[:180], "url": url, "summary": body[:800]})
        if len(candidates) >= limit:
            break
    return candidates


def _us_consensus(client: Any, symbol: str) -> dict[str, Any] | None:
    url = f"https://www.marketbeat.com/stocks/NASDAQ/{symbol.upper()}/Forecast/"
    try:
        text, _ = _page(client, url)
    except Exception:
        url = f"https://www.marketbeat.com/stocks/NYSE/{symbol.upper()}/Forecast/"
        try:
            text, _ = _page(client, url)
        except Exception:
            # StockAnalysis is a second public source for recent individual analyst actions.
            url = f"https://stockanalysis.com/stocks/{symbol.lower()}/ratings/"
            try:
                text, _ = _page(client, url)
            except Exception:
                return None

    target_match = re.search(r"Consensus Price Target\s*\$?\s*([\d,.]+)", text, re.IGNORECASE)
    count_match = re.search(r"Based on\s+(\d+)\s+Analyst Ratings", text, re.IGNORECASE)
    rating_match = re.search(r"Consensus Rating\s+(Strong Buy|Moderate Buy|Buy|Hold|Moderate Sell|Sell)", text, re.IGNORECASE)
    buy_match = re.search(r"Buy\s+(\d+)", text, re.IGNORECASE)
    hold_match = re.search(r"Hold\s+(\d+)", text, re.IGNORECASE)
    sell_match = re.search(r"Sell\s+(\d+)", text, re.IGNORECASE)
    if not any((target_match, count_match, rating_match)):
        return None
    return {
        "provider": "MarketBeat",
        "consensus_rating": rating_match.group(1) if rating_match else None,
        "target_price": _number(target_match.group(1)) if target_match else None,
        "currency": "USD",
        "analyst_count": int(count_match.group(1)) if count_match else None,
        "buy_count": int(buy_match.group(1)) if buy_match else None,
        "hold_count": int(hold_match.group(1)) if hold_match else None,
        "sell_count": int(sell_match.group(1)) if sell_match else None,
        "summary": f"{symbol.upper()} ABD analist konsensüsü.",
        "url": url,
    }


def fetch_analyst_profile(client: Any, symbol: str, market: str) -> dict[str, Any] | None:
    """Fetch a symbol-specific public analyst snapshot, independent of news RSS."""
    symbol = re.sub(r"[^A-Z0-9.^=-]", "", symbol.upper())
    if not symbol or len(symbol) > 12:
        return None
    providers: list[dict[str, Any]] = []
    reports: list[dict[str, str]] = []
    if market.upper() == "BIST":
        for fetcher in (_bist_consensus, _isyatirim_recommendation):
            try:
                result = fetcher(client, symbol)
                if result:
                    providers.append(result)
            except Exception:
                continue
        try:
            reports = _midas_reports(client, symbol)
        except Exception:
            reports = []
    else:
        try:
            result = _us_consensus(client, symbol)
            if result:
                providers.append(result)
        except Exception:
            pass
    if not providers and not reports:
        return None
    return {
        "symbol": symbol,
        "market": market.upper(),
        "fetched_at": None,
        "providers": providers,
        "reports": reports,
    }


def format_analyst_profile(profile: dict[str, Any]) -> str:
    symbol = profile.get("symbol", "Bilinmiyor")
    lines = []
    for source in profile.get("providers", []):
        provider = source.get("provider", "Kaynak")
        details = []
        if source.get("consensus_rating"):
            details.append(f"konsensüs {source['consensus_rating']}")
        if source.get("rating"):
            details.append(f"kurum görüşü {source['rating']}")
        if source.get("target_price") is not None:
            currency = source.get("currency") or ""
            details.append(f"hedef fiyat {source['target_price']:,.2f} {currency}".strip())
        if source.get("analyst_count") is not None:
            details.append(f"{source['analyst_count']} analist/kurum")
        counts = [source.get("buy_count"), source.get("hold_count"), source.get("sell_count")]
        if all(value is not None for value in counts):
            details.append(f"AL/TUT/SAT {counts[0]}/{counts[1]}/{counts[2]}")
        if source.get("as_of"):
            details.append(f"tarih {source['as_of']}")
        lines.append(f"• {provider}: " + "; ".join(details or [source.get("summary", "veri alındı")]))
        lines.append(f"  Kaynak: {source.get('url', '')}")
    for report in profile.get("reports", []):
        lines.append(f"• Midas araştırması: {report.get('title', '')}")
        lines.append(f"  {report.get('summary', '')[:450]}")
        lines.append(f"  Kaynak: {report.get('url', '')}")
    return "\n".join(lines) if lines else f"{symbol} için erişilebilir analist verisi bulunamadı."
