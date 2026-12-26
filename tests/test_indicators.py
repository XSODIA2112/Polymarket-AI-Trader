import unittest

from app.indicators import ema, rsi, macd_histogram


class IndicatorTests(unittest.TestCase):
    def test_ema_trending_series(self):
        values = list(range(1, 40))
        self.assertGreater(ema(values, 9), ema(values, 21))

    def test_ema_rejects_non_positive_period(self):
        self.assertIsNone(ema([1.0, 2.0], 0))

    def test_rsi_rising_series(self):
        self.assertEqual(rsi(list(range(1, 30))), 100.0)

    def test_rsi_flat_series(self):
        self.assertEqual(rsi([0.5] * 20), 50.0)

    def test_macd_linear_series_is_neutral(self):
        self.assertEqual(macd_histogram([float(x) for x in range(1, 60)]), 0.0)

    def test_macd_positive_on_accelerating_series(self):
        prices = [0.1 + i * i * 0.0001 for i in range(1, 60)]
        self.assertGreater(macd_histogram(prices), 0.0)


if __name__ == "__main__":
    unittest.main()
