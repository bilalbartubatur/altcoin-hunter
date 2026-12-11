# ALTCOIN HUNTER

Scanner-only crypto market research dashboard. No exchange credentials, wallet access, trade execution, or swap functionality.

## Current implementation

- Binance Spot USDT market discovery through the public market-data-only REST host.
- Solana new-pool discovery through GeckoTerminal.
- NEW evaluation for newly discovered DEX assets.
- BREAKOUT, TREND, and RECOVERY technical evaluations for Binance Spot assets using 1-hour candles.
- Opportunity, risk, security, and confidence fields with explicit warnings when security checks are unavailable.
- GitHub Actions scan and GitHub Pages publication every 15 minutes (schedule timing is controlled by GitHub).
- Mobile-first dashboard with data-source diagnostics.

## Important limitations

- RugCheck is queried for Solana NEW candidates. A missing, malformed, or unavailable report remains UNKNOWN; confidence is capped. A third-party risk score is not a guarantee that a token is safe.
- No persistent database or forward-return measurement is implemented yet.
- Solana DEX assets are not currently evaluated by the technical candle hunters.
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
