from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

from .indicators import safe_float
from .notify import send_telegram
from .polymarket import PolymarketClient
from .signals import analyze

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("poly-ai")


def format_alert(s: dict) -> str:
    lines = [
        f"POLYMARKET AI | {s['action']}",
        s["market"],
        f"Outcome: {s['outcome']} | Current: {s['price']:.3f}",
    ]
    if s["action"].startswith("BUY"):
        lines.extend([
            f"Buy entry (ask): {s['entry']:.3f}",
            f"Invalidation: {s['stop']:.3f}",
            f"Targets: {s['target1']:.3f} / {s['target2']:.3f}",
        ])
    elif s["action"].startswith("EXIT"):
        lines.append(f"Manual exit reference (bid): {s['exit_price']:.3f}")
    lines.extend([
        f"Heuristic score: {s['confidence']:.0f}/100 (not win probability)",
        f"RSI: {s['rsi']} | Spread: {s['spread']:.3f} | Book imbalance: {s['imbalance']:+.2f}",
        f"Why: {'; '.join(s['reasons'])}",
        "Manual decision only; verify live book before acting.",
    ])
    return "\n".join(lines)


def append_signal(signal: dict, journal_path: Path = Path("data/signals.jsonl")) -> None:
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    with journal_path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(signal, ensure_ascii=False) + "\n")


async def scan(client: PolymarketClient) -> None:
    max_markets = max(1, int(os.getenv("MAX_MARKETS_PER_SCAN", "60")))
    min_liquidity = float(os.getenv("MIN_LIQUIDITY_USD", "1000"))
    min_volume = float(os.getenv("MIN_VOLUME_24H_USD", "500"))
    min_confidence = float(os.getenv("MIN_CONFIDENCE", "68"))
    max_spread = float(os.getenv("MAX_SPREAD", "0.06"))
    interval = os.getenv("HISTORY_INTERVAL", "1d")
    fidelity = max(1, int(os.getenv("HISTORY_FIDELITY_MINUTES", "5")))
    tag_ids = [value.strip() for value in os.getenv("MARKET_TAG_IDS", "").split(",") if value.strip()]
    sort_orders = [
        value.strip()
        for value in os.getenv("MARKET_SORT_ORDERS", "volume24hr,liquidity").split(",")
        if value.strip()
    ]

    markets = await client.active_markets(max_markets, tag_ids=tag_ids, sort_orders=sort_orders)
    log.info("Fetched %d active markets across %d configured tag filters", len(markets), len(tag_ids) or 1)
    alerts = []

    for market in markets:
        if (
            safe_float(market.get("liquidity")) < min_liquidity
            or safe_float(market.get("volume24hr", market.get("volume24h"))) < min_volume
        ):
            continue
        tokens = PolymarketClient.token_ids(market)
        outcomes = market.get("outcomes", ["Yes", "No"])
        if isinstance(outcomes, str):
            try:
                outcomes = json.loads(outcomes)
            except json.JSONDecodeError:
                outcomes = ["Yes", "No"]

        for index, token_id in enumerate(tokens[:2]):
            outcome = (
                str(outcomes[index])
                if isinstance(outcomes, list) and index < len(outcomes)
                else ("Yes" if index == 0 else "No")
            )
            try:
                prices, book = await asyncio.gather(
                    client.history(token_id, interval, fidelity),
                    client.book(token_id),
                )
                signal = analyze(
                    market, token_id, outcome, prices, book, min_confidence, max_spread
                )
                if signal and signal["action"] != "WAIT":
                    alerts.append(signal)
            except Exception as exc:
                log.warning("Skipping token %s after data/API error: %s", token_id[:10], exc)
        await asyncio.sleep(0.08)

    alerts.sort(key=lambda item: item["confidence"], reverse=True)
    for signal in alerts[:15]:
        message = format_alert(signal)
        log.info("\n%s", message)
        try:
            await send_telegram(message)
        except Exception as exc:
            log.warning("Telegram notification failed: %s", exc)
        try:
            append_signal(signal)
        except OSError as exc:
            log.error("Could not write signal journal: %s", exc)

    if not alerts:
        log.info("No qualifying directional signals. WAIT is a valid result.")


async def main() -> None:
    client = PolymarketClient(
        min_request_interval=float(os.getenv("API_MIN_REQUEST_INTERVAL_SECONDS", "0.10")),
        max_retries=max(0, int(os.getenv("API_MAX_RETRIES", "3"))),
    )
    delay = max(30, int(os.getenv("SCAN_INTERVAL_SECONDS", "90")))
    try:
        while True:
            try:
                await scan(client)
            except Exception:
                log.exception("Scan failed; will retry next cycle")
            await asyncio.sleep(delay)
    finally:
        await client.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Scanner stopped")
