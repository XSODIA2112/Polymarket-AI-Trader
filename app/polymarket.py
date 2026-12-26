from __future__ import annotations

import asyncio
import json
import logging
import math
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Sequence

import httpx

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
log = logging.getLogger(__name__)


class PolymarketClient:
    """Read-only Gamma/CLOB client with bounded retries and shared request pacing."""

    def __init__(
        self,
        timeout: float = 15.0,
        min_request_interval: float = 0.10,
        max_retries: int = 3,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.http = httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": "Polymarket-AI-Trader/0.2"},
            transport=transport,
        )
        self.min_request_interval = max(0.0, min_request_interval)
        self.max_retries = max(0, max_retries)
        self._request_lock = asyncio.Lock()
        self._last_request_at = 0.0

    async def close(self) -> None:
        await self.http.aclose()

    @staticmethod
    def _retry_after(response: httpx.Response, attempt: int) -> float:
        value = response.headers.get("Retry-After")
        if value:
            try:
                return min(30.0, max(0.0, float(value)))
            except ValueError:
                try:
                    retry_at = parsedate_to_datetime(value)
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=timezone.utc)
                    return min(30.0, max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds()))
                except (TypeError, ValueError, OverflowError):
                    pass
        return min(8.0, 0.5 * (2 ** attempt))

    async def _get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        for attempt in range(self.max_retries + 1):
            try:
                async with self._request_lock:
                    elapsed = time.monotonic() - self._last_request_at
                    wait_for = self.min_request_interval - elapsed
                    if wait_for > 0:
                        await asyncio.sleep(wait_for)
                    response = await self.http.get(url, params=params)
                    self._last_request_at = time.monotonic()

                if response.status_code in RETRYABLE_STATUS_CODES:
                    if attempt >= self.max_retries:
                        response.raise_for_status()
                    delay = self._retry_after(response, attempt)
                    log.warning(
                        "Polymarket API returned HTTP %s; retrying in %.2fs (attempt %d/%d)",
                        response.status_code, delay, attempt + 1, self.max_retries,
                    )
                    await asyncio.sleep(delay)
                    continue

                response.raise_for_status()
                try:
                    return response.json()
                except ValueError as exc:
                    raise ValueError(f"Polymarket API returned invalid JSON from {url}") from exc

            except httpx.TransportError:
                if attempt >= self.max_retries:
                    raise
                await asyncio.sleep(min(8.0, 0.5 * (2 ** attempt)))

        raise RuntimeError("Polymarket request exhausted retries")

    async def _market_page(
        self, limit: int, offset: int, sort_order: str, tag_id: str | None
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "active": "true",
            "closed": "false",
            "limit": limit,
            "offset": offset,
            "order": sort_order,
            "ascending": "false",
        }
        if tag_id:
            params["tag_id"] = tag_id
        data = await self._get_json(f"{GAMMA}/markets", params=params)
        if not isinstance(data, list):
            raise ValueError("Gamma markets response must be a JSON array")
        return [item for item in data if isinstance(item, dict)]

    async def active_markets(
        self,
        max_markets: int,
        tag_ids: Sequence[str] | None = None,
        sort_orders: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Discover a capped, deduplicated mix of high-volume and liquid markets."""
        if max_markets <= 0:
            return []

        sorts = list(dict.fromkeys(sort_orders or ("volume24hr", "liquidity")))
        sorts = [sort for sort in sorts if sort in {"volume24hr", "liquidity"}]
        if not sorts:
            sorts = ["volume24hr"]

        tags = list(dict.fromkeys(str(tag).strip() for tag in (tag_ids or []) if str(tag).strip()))
        filters: list[str | None] = tags or [None]
        query_count = len(sorts) * len(filters)
        per_query_target = max(1, math.ceil(max_markets / query_count))
        results: list[dict[str, Any]] = []
        seen: set[str] = set()

        for tag_id in filters:
            for sort_order in sorts:
                offset = 0
                while len(results) < max_markets and offset < per_query_target:
                    limit = min(100, per_query_target - offset)
                    batch = await self._market_page(limit, offset, sort_order, tag_id)
                    if not batch:
                        break
                    for market in batch:
                        market_id = str(market.get("id") or market.get("conditionId") or market.get("slug") or "")
                        if not market_id or market_id in seen:
                            continue
                        seen.add(market_id)
                        results.append(market)
                        if len(results) >= max_markets:
                            break
                    offset += len(batch)
                    if len(batch) < limit:
                        break
        return results[:max_markets]

    @staticmethod
    def token_ids(market: dict[str, Any]) -> list[str]:
        raw = market.get("clobTokenIds", [])
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                return []
        if not isinstance(raw, list):
            return []
        return [str(item).strip() for item in raw if item is not None and str(item).strip()]

    async def book(self, token_id: str) -> dict[str, Any]:
        data = await self._get_json(f"{CLOB}/book", params={"token_id": token_id})
        if not isinstance(data, dict):
            raise ValueError("CLOB order book response must be a JSON object")
        return data

    async def history(
        self, token_id: str, interval: str = "1d", fidelity: int = 5
    ) -> list[float]:
        if not token_id:
            raise ValueError("token_id must not be empty")
        if not interval or fidelity <= 0:
            raise ValueError("history interval and fidelity must be positive")

        data = await self._get_json(
            f"{CLOB}/prices-history",
            params={"market": token_id, "interval": interval, "fidelity": fidelity},
        )
        if not isinstance(data, dict):
            raise ValueError("CLOB price history response must be a JSON object")
        points = data.get("history", [])
        if not isinstance(points, list):
            raise ValueError("CLOB price history 'history' field must be an array")

        parsed: list[tuple[float, int, float]] = []
        for index, point in enumerate(points):
            if not isinstance(point, dict) or point.get("p") is None:
                continue
            try:
                price = float(point["p"])
            except (TypeError, ValueError, OverflowError):
                continue
            if not math.isfinite(price) or not 0.0 <= price <= 1.0:
                continue

            timestamp = point.get("t")
            try:
                ts = float(timestamp)
                if not math.isfinite(ts):
                    ts = float(index)
            except (TypeError, ValueError, OverflowError):
                ts = float(index)
            parsed.append((ts, index, price))

        parsed.sort(key=lambda item: (item[0], item[1]))
        return [price for _, _, price in parsed]
