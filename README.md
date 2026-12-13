# ALTCOIN HUNTER — Crypto & Macro News Intelligence

ALTCOIN HUNTER is now a **news intelligence and Telegram alert bot**. The old technical scanner and paper-trading code remain as legacy research code; the scheduled scanner is disabled. No exchange connection, wallet, order placement, or automated trading is used.

## What it does

1. Collects public RSS headlines from crypto publications and official macro/regulatory sources.
2. Deduplicates stories using canonical URLs and hashes.
3. Sends new headlines to Google Gemini for Turkish-language analysis.
4. Separates reported facts from interpretation and scores market impact and confidence.
5. Sends Telegram alerts for important developments and a daily digest at 07:00 UTC (10:00 Türkiye time).
6. Stores deduplication and recent-analysis state in `news_bot/state.json`.

Coverage includes Bitcoin, Ethereum, major altcoins, crypto markets, exchange and protocol developments, security incidents, regulation, ETF developments when covered by feeds, Federal Reserve communications, US labor/inflation releases and SEC announcements.

## Required GitHub Actions Secrets

Add these under **Repository → Settings → Secrets and variables → Actions → New repository secret**:

- `GEMINI_API_KEY`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

Do not paste keys into source files, commits, issues, or chat. If a key was previously exposed, revoke it and create a replacement before adding it as a secret.

## Optional Actions variables

- `GEMINI_MODEL` — default: `gemini-3.8-flash`
- `MAX_FEED_ITEMS` — default: `35`
- `MAX_ALERTS_PER_RUN` — default: `5`
- `ALERT_THRESHOLD` — default: `65`
- `DIGEST_HOUR_UTC` — default: `7`

The scheduled workflow runs every 30 minutes. GitHub may delay scheduled jobs. The daily digest runs when a scheduled execution lands in the configured UTC hour.

## Run locally

Python 3.11+:

```bash
pip install -r requirements.txt
pytest -q
GEMINI_API_KEY=... TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... python -m news_bot.main
```

## Important limitations

- RSS availability, publication timestamps and feed coverage depend on each publisher.
- RSS headlines are not a complete market-data feed and do not guarantee that every event is captured.
- Gemini output is an analytical interpretation, not independent verification or a trading signal.
- Impact scores are qualitative model assessments, not statistically calibrated probabilities.
- A positive/negative label does not predict price direction with certainty.
- Telegram alerts are sent only when the model marks a story as an alert and its impact score meets the configured threshold.
- This project does not place trades or provide investment advice.

## Legacy code

The previous scanner, paper portfolio, dashboard and historical backtest code are retained for reference. Their automatic scheduled scanner workflow has been disabled so it does not compete with the news bot.
