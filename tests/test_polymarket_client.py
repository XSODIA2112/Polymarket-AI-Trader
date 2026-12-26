import json
import unittest

import httpx

from app.polymarket import CLOB, GAMMA, PolymarketClient


class PolymarketClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_filters_invalid_prices_and_sorts_by_timestamp(self):
        payload = {
            "history": [
                {"t": 30, "p": "0.7"},
                {"t": 10, "p": "0.2"},
                {"t": 20, "p": "NaN"},
                {"t": 40, "p": "1.2"},
                {"t": 50, "p": None},
                {"t": 60, "p": "0.4"},
                {"t": 70, "p": "bad"},
            ]
        }

        async def handler(request):
            self.assertEqual(request.url.path, "/prices-history")
            return httpx.Response(200, json=payload)

        client = PolymarketClient(transport=httpx.MockTransport(handler), min_request_interval=0)
        try:
            self.assertEqual(await client.history("token"), [0.2, 0.7, 0.4])
        finally:
            await client.close()

    async def test_history_rejects_malformed_response(self):
        async def handler(request):
            return httpx.Response(200, json={"history": {}})

        client = PolymarketClient(transport=httpx.MockTransport(handler), min_request_interval=0)
        try:
            with self.assertRaises(ValueError):
                await client.history("token")
        finally:
            await client.close()

    async def test_book_rejects_non_object_response(self):
        async def handler(request):
            return httpx.Response(200, json=[])

        client = PolymarketClient(transport=httpx.MockTransport(handler), min_request_interval=0)
        try:
            with self.assertRaises(ValueError):
                await client.book("token")
        finally:
            await client.close()

    async def test_retries_rate_limit_response(self):
        calls = 0

        async def handler(request):
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(429, headers={"Retry-After": "0"}, json={"error": "slow down"})
            return httpx.Response(200, json={"history": [{"t": 1, "p": "0.5"}]})

        client = PolymarketClient(
            transport=httpx.MockTransport(handler),
            min_request_interval=0,
            max_retries=1,
        )
        try:
            self.assertEqual(await client.history("token"), [0.5])
            self.assertEqual(calls, 2)
        finally:
            await client.close()

    async def test_active_markets_merges_sort_orders_and_deduplicates(self):
        calls = []

        async def handler(request):
            self.assertEqual(request.url.path, "/markets")
            calls.append(request.url.params.get("order"))
            if request.url.params.get("order") == "volume24hr":
                data = [{"id": "a"}, {"id": "b"}]
            else:
                data = [{"id": "b"}, {"id": "c"}]
            return httpx.Response(200, json=data)

        client = PolymarketClient(transport=httpx.MockTransport(handler), min_request_interval=0)
        try:
            markets = await client.active_markets(4, sort_orders=("volume24hr", "liquidity"))
            self.assertEqual([market["id"] for market in markets], ["a", "b", "c"])
            self.assertEqual(calls, ["volume24hr", "liquidity"])
        finally:
            await client.close()

    async def test_active_markets_can_filter_by_tag(self):
        requests = []

        async def handler(request):
            requests.append(request)
            return httpx.Response(200, json=[{"id": "market-1"}])

        client = PolymarketClient(transport=httpx.MockTransport(handler), min_request_interval=0)
        try:
            await client.active_markets(1, tag_ids=("123",), sort_orders=("liquidity",))
            self.assertEqual(requests[0].url.params.get("tag_id"), "123")
        finally:
            await client.close()

    async def test_token_ids_handles_json_and_malformed_values(self):
        self.assertEqual(
            PolymarketClient.token_ids({"clobTokenIds": '["yes", "no"]'}),
            ["yes", "no"],
        )
        self.assertEqual(PolymarketClient.token_ids({"clobTokenIds": "not-json"}), [])
        self.assertEqual(PolymarketClient.token_ids({"clobTokenIds": None}), [])


if __name__ == "__main__":
    unittest.main()
