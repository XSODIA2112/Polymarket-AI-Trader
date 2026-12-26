import json
import tempfile
import unittest
from pathlib import Path

from app.__main__ import append_signal, format_alert


class AlertTests(unittest.TestCase):
    def setUp(self):
        self.signal = {
            "action": "BUY YES",
            "market": "Test market",
            "outcome": "Yes",
            "price": 0.45,
            "entry": 0.46,
            "stop": 0.40,
            "target1": 0.55,
            "target2": 0.58,
            "confidence": 75,
            "rsi": 60,
            "spread": 0.01,
            "imbalance": 0.3,
            "reasons": ["positive trend", "positive momentum"],
        }

    def test_alert_uses_real_line_breaks(self):
        message = format_alert(self.signal)
        self.assertIn("\n", message)
        self.assertNotIn("\\n", message)

    def test_journal_writes_one_valid_json_object_per_line(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "signals.jsonl"
            append_signal(self.signal, path)
            content = path.read_text(encoding="utf-8")
            self.assertTrue(content.endswith("\n"))
            self.assertEqual(json.loads(content.splitlines()[0]), self.signal)


if __name__ == "__main__":
    unittest.main()
