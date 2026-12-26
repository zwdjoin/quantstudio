"""Synthetic byte fixtures test the inspector, without asserting vendor semantics."""
import hashlib
import struct
import unittest

from pfrt.datasets.tdx_real import inspect_bytes, verify_original, compare_terminal, compare_terminal_batch


class RealInspectionTests(unittest.TestCase):
    def setUp(self):
        self.raw = struct.pack("<5IfII", 20240102, 1000, 1200, 900, 1100, 12345.5, 200, 7)

    def test_bits_and_truncation(self):
        row = inspect_bytes(self.raw)[0]
        self.assertEqual(row["tail_raw"], 7)
        self.assertEqual(row["amount_bits"], struct.unpack_from("<I", self.raw, 20)[0])
        with self.assertRaisesRegex(ValueError, "TRUNCATED"):
            inspect_bytes(self.raw[:-1])

    def test_invalid_date_order_and_ohlc(self):
        bad = struct.pack("<5IfII", 20241340, 1000, 900, 950, 1100, -1, 0, 0)
        rows = inspect_bytes(bad + bad)
        self.assertIn("INVALID_DATE", rows[0]["flags"])
        self.assertIn("OHLC", rows[0]["flags"])
        self.assertIn("AMOUNT", rows[0]["flags"])
        self.assertIn("DATE_ORDER", rows[1]["flags"])

    def test_verify_original_accepts_raw_ledger_date_string(self):
        row = inspect_bytes(self.raw)[0]
        stored = [dict(source_row=0, trade_date="20240102", open_raw=1000,
                       high_raw=1200, low_raw=900, close_raw=1100,
                       amount_raw=12345.5, volume_raw=200, tail_raw=7)]
        verified = verify_original(self.raw, hashlib.sha256(self.raw).hexdigest(), stored)
        self.assertEqual(len(verified), 1)
        self.assertEqual(verified[0]["date_raw"], 20240102)
        stored[0]["trade_date"] = "20240103"
        with self.assertRaisesRegex(ValueError, "DATE_MISMATCH"):
            verify_original(self.raw, hashlib.sha256(self.raw).hexdigest(), stored)

    def test_fingerprint_required(self):
        with self.assertRaisesRegex(ValueError, "FINGERPRINT"):
            verify_original(self.raw, "0" * 64, [])

    def test_reference_does_not_admit(self):
        reference = dict(symbol="sh600000", trade_date="2024-01-02", open="10.00",
                         high="12.00", low="9.00", close="11.00", volume="200",
                         turnover="12345.50", price_divisor="100",
                         volume_multiplier="1", amount_multiplier="1", reference_id="terminal-test",
                         display_decimals=dict(open=2, high=2, low=2, close=2, volume=0, turnover=2))
        result = compare_terminal(inspect_bytes(self.raw), reference, symbol="sh600000")
        self.assertTrue(result["matches"])
        self.assertFalse(result["standard_publication_allowed"])
        with self.assertRaisesRegex(ValueError, "SYMBOL"):
            compare_terminal(inspect_bytes(self.raw), reference, symbol="sz000001")
        reference["volume"] = "400"
        self.assertFalse(compare_terminal(inspect_bytes(self.raw), reference, symbol="sh600000")["fields_match"]["volume"])


    def test_batch_requires_distinct_raw_dates_and_keeps_differences(self):
        raws = b"".join(struct.pack("<5IfII", 20240100 + n, 1000, 1200, 900, 1100,
                                    12345.5, 200, 7) for n in (2, 3, 4))
        refs = [dict(symbol="sh600000", trade_date=f"2024-01-0{n}", open="10.00",
                     high="12.00", low="9.00", close="11.00", volume="200",
                     turnover="12345.50", price_divisor="100", volume_multiplier="1",
                     amount_multiplier="1", reference_id="synthetic terminal",
                     display_decimals=dict(open=2, high=2, low=2, close=2, volume=0, turnover=2))
                for n in (2, 3, 4)]
        evidence = dict(source="THS", price_view="raw",
                        display_units=dict(price="CNY", volume="shares", turnover="CNY"),
                        references=refs)
        rows = inspect_bytes(raws)
        refs[1]["volume"] = "300"
        result = compare_terminal_batch(rows, evidence, symbol="sh600000")
        self.assertFalse(result["matches"])
        self.assertFalse(result["comparisons"][1]["fields_match"]["volume"])
        self.assertEqual(result["comparisons"][1]["differences"]["volume"]["difference"], "-100")
        self.assertFalse(result["standard_publication_allowed"])
        evidence["price_view"] = "forward"
        with self.assertRaisesRegex(ValueError, "BATCH_SCOPE"):
            compare_terminal_batch(rows, evidence, symbol="sh600000")
        evidence["price_view"] = "raw"
        refs[1]["trade_date"] = refs[0]["trade_date"]
        with self.assertRaisesRegex(ValueError, "BATCH_DATES"):
            compare_terminal_batch(rows, evidence, symbol="sh600000")

    def test_display_quantum_accounts_for_abbreviated_units(self):
        ref = dict(symbol="sh600000", trade_date="2024-01-02", open="10.00",
                   high="12.00", low="9.00", close="11.00", volume="200",
                   turnover="12345", price_divisor="100", volume_multiplier="1",
                   amount_multiplier="1", reference_id="synthetic terminal",
                   display_decimals=dict(open=2, high=2, low=2, close=2, volume=0, turnover=0),
                   display_quantum=dict(open="0.01", high="0.01", low="0.01",
                                        close="0.01", volume="1", turnover="10"))
        result = compare_terminal(inspect_bytes(self.raw), ref, symbol="sh600000")
        self.assertTrue(result["fields_match"]["turnover"])
        self.assertEqual(result["differences"]["turnover"]["difference"], "0.5")
        ref["display_quantum"]["turnover"] = "300"
        with self.assertRaisesRegex(ValueError, "PRECISION"):
            compare_terminal(inspect_bytes(self.raw), ref, symbol="sh600000")
        ref["display_quantum"]["turnover"] = "1000000000"
        with self.assertRaisesRegex(ValueError, "PRECISION"):
            compare_terminal(inspect_bytes(self.raw), ref, symbol="sh600000")

    def test_nonfinite_amount(self):
        raw = struct.pack("<5IfII", 20240102, 1, 2, 1, 2, float("nan"), 1, 0)
        self.assertIn("AMOUNT", inspect_bytes(raw)[0]["flags"])


if __name__ == "__main__":
    unittest.main()
