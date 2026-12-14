# EQUITY NEWS INTELLIGENCE — BIST + US Stocks

This repository's active scheduled workflow is a **BIST and US stock-market news intelligence bot**. It collects public headlines, asks Google Gemini to analyze their likely relevance, and sends important developments to Telegram. It does not connect to a broker or place trades.

## Coverage

- **Borsa İstanbul:** broad BIST headlines, KAP-related news search, and Yahoo Finance headlines for a default watchlist including THYAO, ASELS, TUPRS, BIMAS, KCHOL, AKBNK, GARAN, ISCTR, EREGL, SAHOL, SISE, TTKOM, FROTO, TCELL, SASA, ASTOR, PGSUS, ENKAI, MGROS and PETKM.
- **United States:** broad NYSE/Nasdaq market and company headlines, plus Yahoo Finance headlines for AAPL, MSFT, NVDA, AMZN, GOOGL, META, TSLA, AVGO, AMD, PLTR, JPM, LLY, WMT, ORCL and NFLX.
- **Macro and regulation:** Federal Reserve, US Bureau of Labor Statistics and SEC press releases.

The bot labels each analysis as BIST, US, BOTH or MACRO where the model can identify the market, and lists affected tickers only when supported by the headline/description.

## How it works

1. Fetches public RSS headlines published within the recent 48-hour window, including Midas analyst notes and target-price searches.
2. Deduplicate by canonical article URL.
3. Analyze new stories in batches with Gemini in Turkish.
4. Score impact and confidence; do not treat the score as a probability or price forecast.
5. Fetches full public article text for up to 28 new analyst-feed items per scan when accessible.
6. Sends Telegram alerts only when Gemini sets `alert=true` and impact score is at least 65.
7. Each alert includes a Turkish news summary, company-specific impact, a model AL/TUT/SAT view, its rationale and horizon, plus analyst-report details when verifiable. Missing report data is explicitly marked; it is never filled with invented targets or broker ratings.
8. Persists deduplication state in `news_bot/state.json`.

The workflow runs every 30 minutes. GitHub may delay scheduled runs.

## Required GitHub Actions secrets

Under **Repository → Settings → Secrets and variables → Actions → New repository secret**, configure:

- `GEMINI_API_KEY`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

Never place keys in source code, commits, issues, or chat. Revoke and replace any key previously exposed.

## Optional Actions variables

- `GEMINI_MODEL` — default: `gemini-3.8-flash`
- `MAX_FEED_ITEMS` — default: `180`
- `MAX_ALERTS_PER_RUN` — default: `5`
- `ALERT_THRESHOLD` — default: `65`
- `DIGEST_HOUR_UTC` — default: `7`

## Test locally

Python 3.11+:

```bash
pip install -r requirements.txt
pytest -q
GEMINI_API_KEY=... TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... python -m news_bot.main
```

## Limitations

- RSS/search coverage is not a complete feed of every BIST or US-listed company.
- KAP's official real-time data distribution API is a separately contracted service; this project currently discovers KAP-related public headlines through search/RSS, not that licensed API.
- Yahoo Finance symbol feeds are a watchlist, not the entire US or BIST market.
- RSS/search coverage is not a complete analyst database. Midas and broker coverage depends on publicly indexed pages; paywalled or inaccessible PDFs cannot be read.
- The AL/TUT/SAT field is a model assessment of the supplied news and accessible report text, not a broker recommendation or personalized investment advice. Weak evidence defaults to TUT.
- Headlines may omit important context. Gemini's output is an interpretation, not independent verification, a calibrated probability, or a guaranteed trading signal.
- Positive/negative labels do not guarantee price direction.
- No orders are placed and no investment advice is provided.

## Legacy research code

Previous scanner, paper portfolio, dashboard and backtest code remains in the repository for reference. Its scheduled scanner workflow is disabled.
