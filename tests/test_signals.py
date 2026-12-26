import unittest

from app.signals import analyze


class SignalTests(unittest.TestCase):
    def setUp(self):
        self.prices = [0.1 + i * i * 0.0001 for i in range(1, 60)]
        self.market = {"question": "Test market", "slug": "test-market"}
        self.book = {
            "bids": [{"price": "0.44", "size": "100"}],
            "asks": [{"price": "0.45", "size": "10"}],
        }

    def test_strong_bid_imbalance_supports_buy_direction(self):
        signal = analyze(
            self.market, "token", "Yes", self.prices, self.book, 68, 0.06
        )
        self.assertIsNotNone(signal)
        self.assertEqual(signal["action"], "BUY YES")

    def test_strong_ask_imbalance_does_not_boost_buy_score(self):
        bearish_book = {
            "bids": [{"price": "0.44", "size": "10"}],
            "asks": [{"price": "0.45", "size": "100"}],
        }
        signal = analyze(
            self.market, "token", "Yes", self.prices, bearish_book, 68, 0.06
        )
        self.assertIsNotNone(signal)
        self.assertEqual(signal["action"], "WAIT")

    def test_rejects_missing_or_crossed_book(self):
        self.assertIsNone(
            analyze(self.market, "token", "Yes", self.prices, {}, 68, 0.06)
        )
        crossed = {
            "bids": [{"price": "0.46", "size": "10"}],
            "asks": [{"price": "0.45", "size": "10"}],
        }
        self.assertIsNone(
            analyze(self.market, "token", "Yes", self.prices, crossed, 68, 0.06)
        )


if __name__ == "__main__":
    unittest.main()
