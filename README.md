# ALTCOIN HUNTER

Scanner-only crypto market research dashboard. No exchange credentials, wallet access, trade execution, or swap functionality.

## Current implementation

- Midas Kripto's public asset directory is the primary eligibility universe; recently delisted assets are removed using official notices.
- Technical candles and 24h liquidity are currently sourced from Binance public USDT market data as a proxy, not from Midas execution prices. Only Midas symbols with a matching Binance USDT pair and the configured volume threshold receive technical signals.
- Solana new-pool discovery through GeckoTerminal, kept separate from Midas-tradable candidates.
- NEW evaluation for newly discovered DEX assets.
- BREAKOUT, TREND, and RECOVERY technical evaluations for Midas-listed assets covered by Binance USDT 1-hour candles.
- Opportunity, risk, security, and confidence fields with explicit warnings when security checks are unavailable.
- GitHub Actions scan and GitHub Pages publication every 15 minutes (schedule timing is controlled by GitHub).
- Mobile-first dashboard with data-source diagnostics.

## Important limitations

- RugCheck is queried for Solana NEW candidates. A missing, malformed, or unavailable report remains UNKNOWN; confidence is capped. A third-party risk score is not a guarantee that a token is safe.
- No persistent database or forward-return measurement is implemented yet.
- Midas-listed assets without a matching Binance USDT pair or above-threshold volume are not yet technically evaluated; the dashboard reports coverage counts.
- Midas's public directory is used for eligibility discovery, but actual order availability and execution prices must always be checked in the Midas app.
- Signals are research candidates, not buy/sell instructions or guarantees.
- A successful workflow deployment does not prove the upstream data is complete. Check the dashboard's source status and scan count.

## Run locally

Python 3.11+
```bash
pip install -r requirements.txt
pytest -q
python -m scanner.main
```

The scanner writes `web/latest.json`. Never add API secrets or wallet private keys to the repository.
