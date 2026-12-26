from __future__ import annotations

import json
from typing import Any
import httpx

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"


class PolymarketClient:
    def __init__(self, timeout: float = 15.0):
        self.http = httpx.AsyncClient(timeout=timeout, headers={"User-Agent": "Polymarket-AI-Trader/0.1"})

    async def close(self) -> None:
        await self.http.aclose()

    async def active_markets(self, max_markets: int) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        offset = 0
        while len(results) < max_markets:
            limit = min(100, max_markets - len(results))
            response = await self.http.get(f"{GAMMA}/markets", params={"active": "true", "closed": "false", "limit": limit, "offset": offset})
            response.raise_for_status()
            batch = response.json()
            if not isinstance(batch, list) or not batch:
                break
            results.extend(x for x in batch if isinstance(x, dict))
            offset += len(batch)
            if len(batch) < limit:
                break
        return results

    @staticmethod
    def token_ids(market: dict[str, Any]) -> list[str]:
        raw = market.get("clobTokenIds", [])
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                return []
        return [str(x) for x in raw] if isinstance(raw, list) else []

    async def book(self, token_id: str) -> dict[str, Any]:
        response = await self.http.get(f"{CLOB}/book", params={"token_id": token_id})
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else {}

    async def history(self, token_id: str, interval: str = "1d", fidelity: int = 5) -> list[float]:
        response = await self.http.get(f"{CLOB}/prices-history", params={"market": token_id, "interval": interval, "fidelity": fidelity})
        response.raise_for_status()
        data = response.json()
        points = data.get("history", []) if isinstance(data, dict) else []
        return [float(p["p"]) for p in points if isinstance(p, dict) and p.get("p") is not None]
