"""Synthetic tests for the local unit and float32 hypothesis matrix."""
import importlib.util
from pathlib import Path
import struct
import unittest

path = Path(__file__).resolve().parents[3] / "scripts/acceptance/tdx_reference_diagnostics.py"
spec = importlib.util.spec_from_file_location("tdx_reference_diagnostics", path)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def reference():
    fields = ("open", "high", "low", "close")
    row = dict(date="2025-01-02", open="10", high="12", low="9", close="11",
               volume="0.10", turnover="1.10")
    return dict(source="test excerpt", evidence_type="SEARCH_INDEX_EXCERPT", symbol="sh600000",
                price_basis="RAW_HYPOTHESIS",
                display_decimals={**{k: 2 for k in fields}, "volume": 2, "turnover": 2},
                rows=[row])


class ReferenceDiagnostics(unittest.TestCase):
    def test_unit_matrix_keeps_all_hypotheses_and_failures(self):
        values = struct.pack("<5If2I", 20250102, 1000, 1200, 900, 1100, 11000.0, 1000, 0)
        rows, _ = audit.decode(values, "sh600000")
        result = audit.analyze(rows, reference())
        self.assertEqual(result["samples"][0]["current_candidate_hypothesis_status"], "PASS")
        self.assertEqual(len(result["hypothesis_summary"]["volume"]), 3)
        self.assertEqual(len(result["hypothesis_summary"]["turnover"]), 3)
        joint = result["internal_volume_amount_consistency"]
        self.assertEqual(sum(x["ohlc_average_within_low_high"] == 1 for x in joint), 2)
        changed = reference()
        changed["rows"][0]["volume"] = "0.09"
        failed = audit.analyze(rows, changed)
        self.assertEqual(failed["samples"][0]["current_candidate_hypothesis_status"], "FAIL")
        self.assertEqual(failed["source_status"],
                         "NOT VERIFIED: indexed excerpt is not a full source data file")

    def test_float32_zero_normal_and_max_boundaries(self):
        for value in (0.0, 11000.0, struct.unpack("<f", bytes.fromhex("ffff7f7f"))[0]):
            report = audit.float32_precision(value)
            self.assertGreaterEqual(float(report["half_ulp_bound"]), 0)
        with self.assertRaises(ValueError):
            audit.float32_precision(float("inf"))

    def test_missing_and_duplicate_reference_rows(self):
        values = struct.pack("<5If2I", 20250102, 1000, 1200, 900, 1100, 11000.0, 1000, 0)
        rows, _ = audit.decode(values, "sh600000")
        missing = reference() | {"rows": []}
        with self.assertRaises(ValueError):
            audit.analyze(rows, missing)
        duplicate = reference()
        duplicate["rows"].append(dict(duplicate["rows"][0]))
        with self.assertRaises(ValueError):
            audit.analyze(rows, duplicate)

    def test_historical_revision_collision_is_not_silently_collapsed(self):
        values = struct.pack("<5If2I", 20250102, 1000, 1200, 900, 1100, 11000.0, 1000, 0)
        rows, _ = audit.decode(values, "sh600000")
        revised = reference()
        prior = dict(revised["rows"][0]) | {"turnover": "1.09", "revision": "prior"}
        current = dict(revised["rows"][0]) | {"revision": "current"}
        revised["rows"] = [prior, current]
        # A single-date comparison cannot adjudicate revisions; reject both records
        # instead of silently keeping whichever version appeared last.
        with self.assertRaisesRegex(ValueError, "REFERENCE_DATE_DUPLICATE"):
            audit.analyze(rows, revised)

    def test_wrong_basis_is_rejected(self):
        values = struct.pack("<5If2I", 20250102, 1000, 1200, 900, 1100, 11000.0, 1000, 0)
        rows, _ = audit.decode(values, "sh600000")
        data = reference() | {"price_basis": "FORWARD_ADJUSTED"}
        with self.assertRaises(ValueError):
            audit.analyze(rows, data)


if __name__ == "__main__":
    unittest.main()
