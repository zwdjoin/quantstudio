import json
import unittest
from pathlib import Path

from pfrt.preview import preview, MAX_BYTES

FIRST = "2024-01-02T15:00:00+08:00"
LAST = "2024-01-03T07:00:00Z"


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path(__file__).with_name("synthetic.json").read_bytes())
        self.bars = self.data["market_bar"]

    def read(self, at=LAST):
        return preview(json.dumps(self.data).encode(), at)

    def test_visibility(self):
        self.bars.reverse()
        self.assertEqual(self.read("2024-01-02T06:59:59Z")["rows"], [])
        self.assertEqual(self.read(FIRST)["rows"][0]["close"], "10.20")
        self.assertEqual(self.read()["rows"][0]["close"], "10.30")

    def test_quarantine(self):
        self.bars[1]["quality"] = "QUARANTINED"
        self.assertEqual(self.read()["rows"], [])
        self.assertEqual(self.read()["quarantined"][0]["revision"], 2)

    def test_suspended(self):
        self.bars[1].update(status="SUSPENDED", volume="0", turnover="0",
                            open=None, high=None, low=None, close=None)
        self.assertIsNone(self.read()["rows"][0]["close"])

    def test_invalid_bar(self):
        for key, value in [("high", "9"), ("low", "NaN"), ("volume", "1.1"),
                           ("close", "1_0"), ("revision", 1), ("source", "unknown"),
                           ("trade_date", "2024-01-01"), ("available_at", FIRST)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.bars[1] = dict(self.bars[1], **{key: value})
                try:
                    self.read()
                finally:
                    self.setUp()

    def test_invalid_time(self):
        for at in ["2024-01-02", LAST[:-1], LAST[:-1]+".0000009Z"]:
            with self.assertRaises(ValueError):
                self.read(at)

    def test_session_precision(self):
        parts = self.data["sessions"]["2024-01-02"]
        for pair in [["13:00", "15:00:00.0000009"], ["13:00", "1500"],
                     ["13:00"], {"13:00": 1, "15:00": 2}]:
            parts[-1] = pair
            with self.subTest(pair=pair), self.assertRaisesRegex(ValueError, "SESSION_FORMAT"):
                self.read(FIRST)
        parts[-1] = ["13:00", "15:00:00.000000"]
        self.assertEqual(self.read(FIRST)["rows"][0]["close"], "10.20")

    def test_license(self):
        self.data["license"] = "other"
        with self.assertRaisesRegex(ValueError, "UNAUTHORIZED_SOURCE"):
            self.read()

    def test_input(self):
        for raw in [b'{"x":1,"x":2}', b' ' * (MAX_BYTES + 1), b'[]', b'{}']:
            with self.assertRaises(ValueError):
                preview(raw, FIRST)
