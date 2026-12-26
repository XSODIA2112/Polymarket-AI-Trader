import unittest
from app.indicators import ema, rsi, macd_histogram


class IndicatorTests(unittest.TestCase):
    def test_ema_trending_series(self):
        self.assertGreater(ema(list(range(1, 40)), 9), ema(list(range(1, 40)), 21))

    def test_rsi_rising_series(self):
        self.assertEqual(rsi(list(range(1, 30))), 100.0)

    def test_rsi_flat_series(self):
        self.assertEqual(rsi([0.5] * 20), 50.0)

    def test_macd_positive_on_rising_series(self):
        self.assertGreater(macd_histogram([float(x) for x in range(1, 60)]), 0)


if __name__ == "__main__":
    unittest.main()
