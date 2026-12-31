"""Offline tests for unit normalization, quality checks and source lineage."""
from dataclasses import replace
from decimal import Decimal
import unittest

from pfrt.datasets.provider_quality import (
    FieldUnitMapping, PROVIDER_CONTRACTS, assess_records, compare_sources, lineage_summary, normalize_record,
    provider_unit_metadata,
)


def row(**overrides):
    value = {"source": "demo-provider", "instrument_id": "XSHG:600000",
        "trade_date": "2026-01-05", "open": "10", "high": "12", "low": "9",
        "close": "11", "volume": "100", "turnover": "1100",
        "source_volume_unit": "shares", "source_turnover_unit": "yuan",
        "price_basis": "UNADJUSTED"}
    value.update(overrides)
    return value


class ProviderQualityTests(unittest.TestCase):
    def test_tushare_native_unit_labels_do_not_imply_canonical_conversion(self):
        result = normalize_record("TUSHARE_DAILY", row(volume="3", turnover="5",
            source_volume_unit="hands", source_turnover_unit="thousand_yuan"))
        self.assertIsNone(result.volume)
        self.assertIsNone(result.amount)
        self.assertEqual(result.native_volume, Decimal("3"))
        self.assertEqual(result.native_amount, Decimal("5"))
        self.assertEqual(result.native_volume_unit, "hands")
        self.assertEqual(result.native_amount_unit, "thousand_yuan")
        self.assertEqual(result.volume_unit_status, "UNKNOWN")
        self.assertEqual(result.amount_unit_status, "UNKNOWN")
        self.assertIn("VOLUME_UNIT_UNVERIFIED", result.issues)
        self.assertIn("AMOUNT_UNIT_UNVERIFIED", result.issues)

    def test_canonical_conversion_requires_separate_conversion_evidence(self):
        with self.assertRaisesRegex(ValueError, "VERIFIED_UNIT_EVIDENCE_REQUIRED"):
            FieldUnitMapping("vol", "hands", "shares", Decimal("100"),
                             "M24.TUSHARE.DAILY.DOC")
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_UNIT_CANNOT_CONVERT"):
            FieldUnitMapping("vol", "hands", None, None,
                             "M24.TUSHARE.DAILY.DOC", "M24.TUSHARE.DAILY.DOC")

    def test_unknown_provider_units_are_preserved_but_not_normalized(self):
        result = normalize_record("BAOSTOCK_DAILY", row(volume="100", turnover="1100"))
        self.assertIsNone(result.volume)
        self.assertIsNone(result.amount)
        self.assertEqual(result.native_volume, Decimal("100"))
        self.assertEqual(result.native_amount, Decimal("1100"))
        self.assertEqual(result.reported_volume_unit, "shares")
        self.assertEqual(result.reported_amount_unit, "yuan")
        self.assertIn("VOLUME_UNIT_UNVERIFIED", result.issues)
        self.assertIn("AMOUNT_UNIT_UNVERIFIED", result.issues)

    def test_missing_turnover_remains_none_for_sina(self):
        result = normalize_record("SINA_DAILY", row(turnover=None, amount=None))
        self.assertIsNone(result.amount)
        self.assertIsNone(result.native_amount)
        self.assertEqual(result.native_amount_unit, "UNAVAILABLE")
        self.assertEqual(result.amount_unit_status, "UNAVAILABLE")

    def test_six_provider_contracts_are_registered(self):
        self.assertEqual(set(PROVIDER_CONTRACTS), {
            "TUSHARE_DAILY", "AKSHARE_DAILY", "BAOSTOCK_DAILY", "SINA_DAILY",
            "EASTMONEY_DAILY", "XUEQIU_DAILY"})

    def test_unit_metadata_only_promotes_documented_tushare_units(self):
        tushare = provider_unit_metadata("TUSHARE_DAILY")
        self.assertEqual(tushare["volume"], "hands")
        self.assertEqual(tushare["turnover"], "thousand_yuan")
        self.assertEqual(tushare["volume_evidence"], "M24.TUSHARE.DAILY.DOC")
        self.assertEqual(tushare["turnover_evidence"], "M24.TUSHARE.DAILY.DOC")
        self.assertIsNone(tushare["canonical_volume"])
        self.assertIsNone(tushare["canonical_turnover"])
        for name in ("AKSHARE_DAILY", "BAOSTOCK_DAILY", "SINA_DAILY", "EASTMONEY_DAILY", "XUEQIU_DAILY"):
            metadata = provider_unit_metadata(name)
            self.assertEqual(metadata["volume"], "UNKNOWN")
            self.assertEqual(metadata["canonical_volume"], None)
            self.assertIsNone(metadata["canonical_turnover"])

    def test_akshare_and_sina_share_upstream_and_are_not_independent(self):
        ak = normalize_record("AKSHARE_DAILY", row(source="ak"))
        sina = normalize_record("SINA_DAILY", row(source="sina"))
        self.assertEqual(ak.upstream_source, sina.upstream_source)
        self.assertEqual(ak.independence, "NOT_INDEPENDENT")
        self.assertEqual(sina.independence, "BASELINE")
        summary = lineage_summary(("AKSHARE_DAILY", "SINA_DAILY", "BAOSTOCK_DAILY"))
        self.assertEqual(summary["verified_independent_source_count"], 0)
        self.assertEqual(summary["unique_upstream_groups"]["sina"], ["AKSHARE_DAILY", "SINA_DAILY"])

    def test_row_claim_cannot_promote_upstream_independence(self):
        result = normalize_record("BAOSTOCK_DAILY", row(source_independence="VERIFIED_INDEPENDENT"))
        self.assertEqual(result.independence, "UNVERIFIED")
        self.assertIn("ROW_CANNOT_VERIFY_INDEPENDENCE", result.issues)

    def test_invalid_ohlc_is_retained_and_quarantined(self):
        result = normalize_record("SINA_DAILY", row(high="8"))
        self.assertEqual(result.high, Decimal("8"))
        self.assertEqual(result.quality_status, "QUARANTINED")
        self.assertIn("OHLC_RELATION_INVALID", result.issues)

    def test_invalid_date_is_retained_as_quality_issue(self):
        result = normalize_record("SINA_DAILY", row(trade_date="2026-02-30"))
        self.assertEqual(result.trade_date, "UNKNOWN")
        self.assertIn("TRADE_DATE_INVALID", result.issues)

    def test_invalid_volume_and_amount_are_not_coerced_to_zero(self):
        result = normalize_record("TUSHARE_DAILY", row(volume="bad", turnover="NaN"))
        self.assertIsNone(result.volume)
        self.assertIsNone(result.amount)
        self.assertIn("VOLUME_INVALID", result.issues)
        self.assertIn("AMOUNT_INVALID", result.issues)

    def test_negative_volume_and_amount_are_quarantined(self):
        result = normalize_record("TUSHARE_DAILY", row(volume="-1", turnover="-1"))
        self.assertIn("VOLUME_NEGATIVE", result.issues)
        self.assertIn("AMOUNT_NEGATIVE", result.issues)

    def test_date_coverage_check_reports_duplicates_and_missing_days(self):
        first = normalize_record("TUSHARE_DAILY", row(trade_date="2026-01-05", turnover="1", volume="1"))
        second = normalize_record("TUSHARE_DAILY", row(trade_date="2026-01-07", turnover="1", volume="1"))
        report = assess_records((first, second, second), expected_dates=("2026-01-05", "2026-01-06", "2026-01-07"))
        self.assertEqual(report["record_count"], 3)
        self.assertIn("DUPLICATE_TRADE_DATE", report["issues"])
        self.assertIn("MISSING_TRADING_DATES:2026-01-06", report["issues"])

    def test_price_comparison_requires_same_adjustment_basis(self):
        raw = normalize_record("SINA_DAILY", row(turnover=None, amount=None, price_basis="UNADJUSTED"))
        adjusted = normalize_record("SINA_DAILY", row(turnover=None, amount=None, price_basis="QFQ"))
        report = compare_sources((raw,), (adjusted,))
        self.assertEqual(report["metrics"]["close"]["compared_dates"], 0)
        self.assertEqual(report["metrics"]["volume"]["compared_dates"], 0)
        self.assertEqual(report["metrics"]["amount"]["compared_dates"], 0)
        self.assertIn("PRICE_BASIS_MISMATCH", report["skipped_reasons"])

    def test_different_instruments_are_never_compared_on_matching_dates(self):
        left = normalize_record("SINA_DAILY", row(instrument_id="XSHG:600000", turnover=None, amount=None))
        right = normalize_record("SINA_DAILY", row(instrument_id="XSHE:000001", turnover=None, amount=None))
        report = compare_sources((left,), (right,))
        self.assertEqual(report["overlap_dates"], 1)
        self.assertTrue(all(metric["compared_dates"] == 0 for metric in report["metrics"].values()))
        self.assertIn("INSTRUMENT_MISMATCH", report["skipped_reasons"])

    def test_adjustment_mismatch_blocks_verified_quantity_comparisons(self):
        raw = normalize_record("SINA_DAILY", row(turnover=None, amount=None, price_basis="UNADJUSTED"))
        adjusted = normalize_record("SINA_DAILY", row(turnover=None, amount=None, price_basis="QFQ"))
        raw = replace(raw, volume=Decimal("100"), volume_unit="shares",
                      amount=Decimal("1000"), amount_unit="CNY")
        adjusted = replace(adjusted, volume=Decimal("100"), volume_unit="shares",
                           amount=Decimal("1000"), amount_unit="CNY")
        report = compare_sources((raw,), (adjusted,))
        self.assertTrue(all(metric["compared_dates"] == 0 for metric in report["metrics"].values()))
        self.assertIn("PRICE_BASIS_MISMATCH", report["skipped_reasons"])

    def test_matching_instrument_date_basis_and_canonical_units_are_compared(self):
        left = normalize_record("SINA_DAILY", row(source="left", turnover=None, amount=None))
        right = normalize_record("SINA_DAILY", row(source="right", turnover=None, amount=None))
        left = replace(left, volume=Decimal("100"), volume_unit="shares",
                       amount=Decimal("1000"), amount_unit="CNY")
        right = replace(right, volume=Decimal("105"), volume_unit="shares",
                        amount=Decimal("1100"), amount_unit="CNY")
        report = compare_sources((left,), (right,))
        self.assertEqual(report["metrics"]["volume"]["compared_dates"], 1)
        self.assertEqual(report["metrics"]["volume"]["max_abs_difference"], "5")
        self.assertEqual(report["metrics"]["amount"]["compared_dates"], 1)
        self.assertEqual(report["metrics"]["amount"]["max_abs_difference"], "100")
        self.assertEqual(report["metrics"]["amount"]["max_abs_percent_difference"], "9.0909")

    def test_unknown_volume_and_amount_units_are_not_compared(self):
        left = normalize_record("AKSHARE_DAILY", row(source="ak"))
        right = normalize_record("SINA_DAILY", row(source="sina"))
        report = compare_sources((left,), (right,))
        self.assertEqual(report["metrics"]["close"]["compared_dates"], 1)
        self.assertEqual(report["metrics"]["close"]["max_abs_difference"], "0")
        self.assertEqual(report["metrics"]["close"]["max_abs_percent_difference"], "0.0000")
        self.assertEqual(report["metrics"]["volume"]["compared_dates"], 0)
        self.assertEqual(report["metrics"]["amount"]["compared_dates"], 0)
        self.assertIn("VOLUME_UNIT_NOT_COMPARABLE", report["skipped_reasons"])
        self.assertIn("AMOUNT_UNIT_NOT_COMPARABLE", report["skipped_reasons"])

    def test_tushare_native_labels_are_not_compared_as_canonical_values(self):
        tushare = normalize_record("TUSHARE_DAILY", row(source="tushare", volume="3", turnover="5"))
        baostock = normalize_record("BAOSTOCK_DAILY", row(source="baostock", volume="300", turnover="5000"))
        report = compare_sources((tushare,), (baostock,))
        self.assertEqual(report["metrics"]["close"]["compared_dates"], 1)
        self.assertEqual(report["metrics"]["volume"]["compared_dates"], 0)
        self.assertEqual(report["metrics"]["amount"]["compared_dates"], 0)
        self.assertIn("VOLUME_UNIT_NOT_COMPARABLE", report["skipped_reasons"])
        self.assertIn("AMOUNT_UNIT_NOT_COMPARABLE", report["skipped_reasons"])

    def test_duplicate_dates_block_comparison_instead_of_overwriting(self):
        first = normalize_record("TUSHARE_DAILY", row(source="a", volume="1", turnover="1"))
        other = normalize_record("TUSHARE_DAILY", row(source="b", volume="2", turnover="2"))
        report = compare_sources((first, other), (first,))
        self.assertEqual(report["overlap_dates"], 0)
        self.assertIn("LEFT_DUPLICATE_DATES", report["skipped_reasons"])

    def test_price_quality_failure_blocks_price_difference(self):
        invalid = normalize_record("SINA_DAILY", row(source="bad", high="8", turnover=None, amount=None))
        valid = normalize_record("SINA_DAILY", row(source="good", turnover=None, amount=None))
        report = compare_sources((invalid,), (valid,))
        self.assertEqual(report["metrics"]["close"]["compared_dates"], 0)
        self.assertIn("PRICE_QUALITY_INVALID", report["skipped_reasons"])

    def test_same_source_packaging_does_not_increase_independent_count(self):
        report = lineage_summary(("AKSHARE_DAILY", "SINA_DAILY"))
        self.assertEqual(report["provider_count"], 2)
        self.assertEqual(report["verified_independent_source_count"], 0)


if __name__ == "__main__":
    unittest.main()
