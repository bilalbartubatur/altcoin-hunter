# Architecture

## Current repository structure

- `scanner/providers/`: public market-data adapters.
- `scanner/hunters/`: signal evaluation logic.
- `scanner/indicators.py`: basic technical indicators.
- `scanner/scoring.py`: bounded scores and confidence safeguards.
- `web/`: installable PWA shell.
- `.github/workflows/scan.yml`: scheduled scanner invocation.

## Data integrity rules

1. Solana assets are keyed by mint address, not ticker symbol.
2. Binance assets are keyed by exchange symbol.
3. Missing security data is represented as unknown and caps confidence.
4. Critical security failures must veto a signal.
5. Scanner outputs are research observations; they never trigger trades.

## Known gaps before production

- Add durable scan history and forward-return tracking (1h/4h/24h/72h).
- Add token security checks with robust provider error handling.
- Add candle retrieval and market-relative strength calculations for each market.
- Add API/service layer and publish a generated `web/latest.json` artifact.
- Add end-to-end tests against recorded fixtures and rate-limit/backoff tests.
- Validate external APIs and GitHub Actions execution; scheduled runs may be delayed.
