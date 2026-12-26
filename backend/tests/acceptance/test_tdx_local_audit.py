"""Synthetic tests for the independent local audit."""
import importlib.util
from pathlib import Path
import struct
import unittest

path = Path(__file__).resolve().parents[3] / "scripts/acceptance/tdx_local_audit.py"
spec = importlib.util.spec_from_file_location("tdx_local_audit", path)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def sample():
    return struct.pack("<5If2I", 20250102, 1000, 1200, 900, 1100, 11000.0, 1000, 7)


class LocalAudit(unittest.TestCase):
    def test_raw_identity_fields_and_duplicates(self):
        rows, issues = audit.decode(sample(), "sh600000")
        self.assertFalse(issues)
        self.assertFalse(audit.compare_raw(rows, rows, "abc", "abc"))
        wrong = rows[0] | {"close_raw": 1101}
        self.assertEqual(audit.compare_raw(rows, [wrong], "abc", "abc")[0]["field"], "close_raw")
        self.assertTrue(audit.compare_raw(rows, rows + rows, "abc", "abc"))
        self.assertTrue(audit.compare_raw(rows, [], "abc", "different"))

    def test_truncation_and_order(self):
        with self.assertRaises(ValueError):
            audit.decode(sample()[:-1], "sh600000")
        _, issues = audit.decode(sample() * 2, "sh600000")
        self.assertEqual(issues[0]["reason"], "DATE_ORDER_OR_DUPLICATE")

    def test_experimental_mapping_and_lineage(self):
        from decimal import Decimal
        rows, _ = audit.decode(sample(), "sh600000")
        raw = {k: v for k, v in rows[0].items() if k != "symbol"}
        bar = dict(symbol="600000", exchange="SH", trade_date="2025-01-02", open="10",
                   high="12", low="9", close="11", volume="1000",
                   turnover=str(Decimal.from_float(raw["amount_raw"])), raw=raw)
        self.assertFalse(audit.compare_experimental(rows, [("2025-01-02", bar)], "sh600000"))
        bar["close"] = "12"
        self.assertTrue(audit.compare_experimental(rows, [("2025-01-02", bar)], "sh600000"))
        self.assertTrue(audit.compare_experimental(rows, [], "sh600000"))

    def test_continuity_does_not_infer_actions(self):
        rows, _ = audit.decode(sample(), "sh600000")
        result = audit.continuity_diagnostics(rows, None, "sh600000")
        self.assertEqual(result["status"], "NOT VERIFIED")
        result = audit.continuity_diagnostics(rows, dict(symbol="sh600000", source="synthetic",
            events=[dict(date="2025-01-02", type="CASH")]), "sh600000")
        self.assertEqual(result["coverage"], "UNKNOWN")
        self.assertEqual(len(result["event_observations"]), 1)

    def test_reference_rounding_and_identity(self):
        rows, _ = audit.decode(sample(), "sh600000")
        fields = ("open", "high", "low", "close", "volume", "turnover")
        reference = dict(symbol="sh600000", source="synthetic", price_basis="RAW_HYPOTHESIS",
                         display_to_candidate={k: "1" for k in fields},
                         display_decimals={k: 2 for k in fields},
                         rows=[dict(date="2025-01-02", open="10", high="12", low="9",
                                    close="11", volume="1000", turnover="11000")])
        self.assertEqual(audit.compare_reference(rows, reference)[0]["status"], "PASS")
        reference["rows"][0]["volume"] = "999"
        self.assertEqual(audit.compare_reference(rows, reference)[0]["status"], "FAIL")
        reference["symbol"] = "sz000001"
        with self.assertRaises(ValueError):
            audit.compare_reference(rows, reference)


if __name__ == "__main__":
    unittest.main()
