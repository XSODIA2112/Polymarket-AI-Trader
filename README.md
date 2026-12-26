# Polymarket AI Trader

A **read-only** market scanner that discovers active Polymarket markets, reads public Gamma/CLOB data, calculates technical and order-book features, and emits manual-trading alerts. It never places orders and does not need a wallet or private key.

> Research software, not financial advice. Signals are experimental estimates, not guarantees. Prediction-market prices can move quickly and liquidity can disappear.

## Features
- Scans a configurable batch of active markets across categories using Gamma pagination.
- Filters by minimum liquidity and 24h volume.
- Reads YES/NO token price history and public order books from CLOB.
- Calculates EMA, RSI, MACD, momentum, spread and order-book imbalance.
- Emits BUY YES / BUY NO / WAIT with entry zone, invalidation level, targets and reasons.
- Optional Telegram notifications; no trading credentials required.
- Paper-signal journal in JSONL for later evaluation.

## Quick start
Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env             # optional: add Telegram bot token/chat id
python -m app
```

Run the local unit tests with `python -m unittest discover -s tests -v`.

The first run scans a limited batch. Tune thresholds in `.env`. Start with Telegram disabled and review console signals before relying on alerts.

## Configuration
See `.env.example`. Important controls:
- `SCAN_INTERVAL_SECONDS`: delay between scans.
- `MAX_MARKETS_PER_SCAN`: market cap per cycle.
- `MIN_LIQUIDITY_USD`, `MIN_VOLUME_24H_USD`: market-quality filters.
- `MIN_CONFIDENCE`: minimum heuristic score to emit a directional alert.
- `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`: optional notifications.

## Signal interpretation
The score combines trend/momentum (EMA, RSI, MACD) with spread and visible book imbalance. The confidence number is a **heuristic score**, not a calibrated probability of profit. Suggested levels are derived from recent observed prices and are not guaranteed fills. The bot abstains when data is insufficient or the book is too wide.

## API sources
- Gamma: `https://gamma-api.polymarket.com/markets`
- CLOB book/price history: `https://clob.polymarket.com/book`, `/prices-history`
- Market WebSocket docs: https://docs.polymarket.com/

This starter polls public REST endpoints (default every 90 seconds) for broad discovery and book/history snapshots; this is near-real-time polling, not a WebSocket tick stream. Per-token WebSocket streaming and robust historical backtesting are planned follow-up work. Respect API rate limits.

## Safety
- No wallet integration, signing, order placement, or automatic selling.
- Never put private keys, seed phrases, or wallet secrets in this project.
- Validate signals with paper trading and out-of-sample backtests before risking money.
