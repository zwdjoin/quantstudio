"""Offline checks for the opt-in public connectivity probe."""
import unittest
import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "probe_public_market_providers.py"
_SPEC = importlib.util.spec_from_file_location("probe_public_market_providers", _SCRIPT)
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
normalize, pairwise = _MODULE.normalize, _MODULE.pairwise


class PublicProbeTests(unittest.TestCase):
    def test_unknown_units_remain_native_and_are_not_compared(self):
        raw = [{"date": "2026-01-05", "open": "10", "high": "12", "low": "9",
                "close": "11", "volume": "100", "amount": "1100"}]
        left = normalize(raw)
        right = normalize(raw)
        self.assertEqual(left[0]["source_volume"], 100)
        self.assertEqual(left[0]["source_amount"], 1100)
        self.assertIsNone(left[0]["volume"])
        self.assertIsNone(left[0]["amount"])
        comparison = pairwise({"AKShare": left, "Sina": right})[0]
        self.assertIsNone(comparison["volume_abs_pct_max"])
        self.assertIsNone(comparison["amount_abs_pct_max"])
        self.assertEqual(comparison["close_abs_pct_max"], "0.0000")


if __name__ == "__main__":
    unittest.main()
