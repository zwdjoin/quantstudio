"""#18 REQ/TASK/TC/AC-QUALITY-0055 synthetic daily bars."""
import unittest

from pfrt.datasets.reconcile import reconcile_daily


BAR = dict(instrument_id="TEST", period="1d", trade_date="2025-01-02", source="A",
           open="10", high="12", low="9", close="11", volume="100", turnover="1050",
           status="TRADING", currency="CNY", quality="VALID", revision=1,
           event_time="2025-01-02T07:00:00Z", available_at="2025-01-02T15:01:00+08:00")
REV = dict(BAR, revision=2, close="10", available_at="2025-01-02T07:02:00Z")


def resolve(*rows, cutoff="2025-01-02T07:02:00Z"):
    return reconcile_daily(rows, as_of=cutoff, priority=["B", "A"])


class DailyResolution(unittest.TestCase):
    def test_pit(self):
        self.assertEqual(resolve(BAR, cutoff=BAR["event_time"])["selected"], [])
        self.assertEqual(resolve(REV, BAR, cutoff=BAR["available_at"])["selected"], [BAR])
        self.assertEqual(resolve(REV, BAR)["selected"], [REV])
        for bad in (None, "", "2025-01-02T07:02:00"):
            with self.assertRaises(ValueError):
                resolve(dict(BAR, available_at=bad))

    def test_conflict_keeps_both(self):
        other = dict(BAR, source="B", close="11.00")
        self.assertEqual(resolve(BAR, other)["selected"], [other])
        result = resolve(BAR, REV, other)
        self.assertEqual(result, resolve(other, REV, BAR))
        self.assertEqual(result["selected"], [])
        self.assertEqual(result["conflicts"], [[other, REV]])
        self.assertEqual(BAR["close"], "11")

    def test_volume_units_and_status(self):
        for other in (dict(BAR, source="B", volume="1"),
                      dict(BAR, source="B", status="SUSPENDED", volume="0", turnover="0",
                           open=None, close=None, low=None, high=None)):
            self.assertEqual(resolve(BAR, other)["conflicts"], [[other, BAR]])
        self.assertEqual(resolve()["selected"], [])

    def test_latest_quarantined_no_stale_fallback(self):
        bad = dict(REV, quality="QUARANTINED")
        result = resolve(BAR, bad)
        self.assertEqual(result["selected"], [])
        self.assertEqual(result["quarantined"], [bad])

    def test_invalid_history_and_source(self):
        for row in (BAR, dict(REV, available_at=BAR["available_at"]), dict(BAR, source="C")):
            with self.assertRaises(ValueError):
                resolve(BAR, row)
