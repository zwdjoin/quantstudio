"""Evidence-scoped M2.1 semantic contracts using synthetic values only."""
from datetime import timezone
from decimal import Decimal
from pathlib import Path
import unittest

from pfrt.datasets.m21_semantics import (
    EvidenceRule, EvidenceStatus, ResolvedSession, UnitDefinition, convert_unit,
    SyntheticSplitEvent, adjust_split_bar_to_basis, load_evidence_registry, split_adjusted,
)
from pfrt.datasets.standard_model import CorporateAction, DataProvenance, pit_select_actions

ROOT = Path(__file__).resolve().parents[3]
REGISTRY = ROOT / "docs/architecture/data-model/evidence/REGISTRY.json"


class M21SemanticsContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = load_evidence_registry(REGISTRY)

    def test_registry_scopes_official_facts_and_does_not_promote_pending_policy(self):
        sse = self.evidence["SESSION.SSE.EQUITY.MAINBOARD.PUBLIC_SCHEDULE"]
        self.assertEqual(sse.verification_status, EvidenceStatus.VERIFIED_OFFICIAL)
        pending = self.evidence["ADJUSTMENT.GENERIC.CASH_DIVIDEND_FORMULA"]
        internal = self.evidence["ADJUSTMENT.SPLIT.SYNTHETIC_POLICY"]
        self.assertFalse(pending.verified)
        self.assertFalse(internal.verified)
        with self.assertRaisesRegex(ValueError, "VERIFIED_EVIDENCE_SOURCE_REQUIRED"):
            EvidenceRule("BAD", "unit", "CN", "EQUITY", EvidenceStatus.VERIFIED_OFFICIAL,
                         None, "impl", "test")
        with self.assertRaisesRegex(ValueError, "INTERNAL_POLICY_CANNOT_CLAIM_EXTERNAL_SOURCE"):
            EvidenceRule("BAD2", "adjustment", "NONE", "SYNTHETIC", EvidenceStatus.INTERNAL_POLICY,
                         "https://example.invalid", "impl", "test")

    def test_nyse_uses_iana_dst_rules_not_fixed_offset(self):
        winter = ResolvedSession.from_local(market_id="XNYS", trading_date="2025-01-15", session_id="CORE",
                    session_type="CONTINUOUS", timezone_name="America/New_York", local_start="09:30",
                    local_end="16:00")
        summer = ResolvedSession.from_local(market_id="XNYS", trading_date="2025-07-15", session_id="CORE",
                    session_type="CONTINUOUS", timezone_name="America/New_York", local_start="09:30",
                    local_end="16:00")
        self.assertEqual(winter.utc_start.isoformat(), "2025-01-15T14:30:00+00:00")
        self.assertEqual(summer.utc_start.isoformat(), "2025-07-15T13:30:00+00:00")
        self.assertEqual(winter.utc_end - winter.utc_start, summer.utc_end - summer.utc_start)
        self.assertEqual(winter.to_m2_session().start, "2025-01-15T09:30:00-05:00")

    def test_nonexistent_dst_wall_time_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "NONEXISTENT_LOCAL_TIME"):
            ResolvedSession.from_local(market_id="XNYS", trading_date="2025-03-09", session_id="X",
                    session_type="CONTINUOUS", timezone_name="America/New_York", local_start="02:30",
                    local_end="03:30")

    def test_ambiguous_dst_wall_time_requires_explicit_fold(self):
        args = dict(market_id="XNYS", trading_date="2025-11-02", session_id="X", session_type="SYNTHETIC",
                    timezone_name="America/New_York", local_start="01:30", local_end="02:30")
        with self.assertRaisesRegex(ValueError, "AMBIGUOUS_LOCAL_TIME_REQUIRES_FOLD"):
            ResolvedSession.from_local(**args)
        first = ResolvedSession.from_local(**args, start_fold=0)
        second = ResolvedSession.from_local(**args, start_fold=1)
        self.assertEqual((second.utc_start - first.utc_start).total_seconds(), 3600)

    def test_overnight_session_is_explicit_and_keeps_trading_date(self):
        with self.assertRaisesRegex(ValueError, "OVERNIGHT_FLAG_REQUIRED"):
            ResolvedSession.from_local(market_id="SYNTH", trading_date="2025-01-02", session_id="N",
                session_type="SYNTHETIC", timezone_name="Asia/Shanghai", local_start="21:00", local_end="02:00")
        session = ResolvedSession.from_local(market_id="SYNTH", trading_date="2025-01-02", session_id="N",
                session_type="SYNTHETIC", timezone_name="Asia/Shanghai", local_start="21:00", local_end="02:00",
                is_overnight=True)
        self.assertEqual(session.trading_date, "2025-01-02")
        self.assertEqual(session.utc_end.date().isoformat(), "2025-01-02")  # Shanghai is UTC+8

    def test_unit_conversion_requires_verified_scoped_evidence(self):
        evidence_id = "UNIT.ISO4217.CURRENCY_CODES"
        yuan = UnitDefinition("CNY", "money", "CNY", "money", Decimal("1"), 2, "ROUND_HALF_UP", "CN", "CURRENCY", "currency", evidence_id, currency="CNY")
        fen = UnitDefinition("FEN", "money", "fen", "money", Decimal("0.01"), 0, "ROUND_HALF_UP", "CN", "CURRENCY", "currency", evidence_id, currency="CNY")
        self.assertEqual(convert_unit(Decimal("125"), fen, yuan, self.evidence, as_of="2025-01-01"), Decimal("1.25"))
        shares = UnitDefinition("SHARE", "quantity", "share", "share", Decimal("1"), 0, "ROUND_HALF_UP", "CN", "EQUITY", "volume", evidence_id)
        with self.assertRaisesRegex(ValueError, "UNIT_DIMENSION_MISMATCH"):
            convert_unit(Decimal("1"), fen, shares, self.evidence, as_of="2025-01-01")
        pending = UnitDefinition("CASH_ADJ", "money", "CNY/share", "CNY/share", Decimal("1"), 2,
                                 "ROUND_HALF_UP", "CN", "EQUITY", "price", "ADJUSTMENT.GENERIC.CASH_DIVIDEND_FORMULA", currency="CNY")
        with self.assertRaisesRegex(ValueError, "UNIT_EVIDENCE_NOT_VERIFIED"):
            convert_unit(Decimal("1"), pending, pending, self.evidence, as_of="2025-01-01")
        wrong_field = UnitDefinition("CNY_PRICE", "money", "CNY/share", "CNY/share", Decimal("1"), 2,
                                     "ROUND_HALF_UP", "CN", "CURRENCY", "price", evidence_id, currency="CNY")
        with self.assertRaisesRegex(ValueError, "UNIT_EVIDENCE_SCOPE_MISMATCH"):
            convert_unit(Decimal("1"), wrong_field, wrong_field, self.evidence, as_of="2025-01-01")
        future_unit = UnitDefinition("FUTURE", "money", "CNY", "money", Decimal("1"), 2,
                                     "ROUND_HALF_UP", "CN", "CURRENCY", "currency", evidence_id,
                                     effective_from="2030-01-01", currency="CNY")
        with self.assertRaisesRegex(ValueError, "UNIT_NOT_EFFECTIVE"):
            convert_unit(Decimal("1"), future_unit, future_unit, self.evidence, as_of="2025-01-01")
        with self.assertRaisesRegex(ValueError, "UNIT_VALUE"):
            convert_unit(Decimal("NaN"), yuan, yuan, self.evidence, as_of="2025-01-01")
        usd = UnitDefinition("USD", "money", "USD", "money", Decimal("1"), 2,
                             "ROUND_HALF_UP", "US", "CURRENCY", "currency", evidence_id, currency="USD")
        with self.assertRaisesRegex(ValueError, "UNIT_CURRENCY_MISMATCH"):
            convert_unit(Decimal("1"), yuan, usd, self.evidence, as_of="2025-01-01")

    def test_split_only_synthetic_policy_preserves_notional_and_is_deterministic(self):
        adjusted_price, adjusted_volume = split_adjusted(Decimal("100"), Decimal("10"), Decimal("2"))
        self.assertEqual(adjusted_price, Decimal("50"))
        self.assertEqual(adjusted_volume, Decimal("20"))
        self.assertEqual(adjusted_price * adjusted_volume, Decimal("1000"))
        self.assertEqual(split_adjusted(Decimal("100"), Decimal("10"), Decimal("2")),
                         (Decimal("50"), Decimal("20")))

    def test_multiple_split_events_are_basis_versioned_and_pit_gated(self):
        actions = (
            SyntheticSplitEvent("ACT_1", "2025-01-03", "2025-01-02T10:00:00Z", Decimal("2"), "REV_1"),
            SyntheticSplitEvent("ACT_2", "2025-01-05", "2025-01-04T10:00:00Z", Decimal("3"), "REV_2"),
        )
        early = adjust_split_bar_to_basis(row_date="2025-01-02", basis_date="2025-01-06",
                    as_of="2025-01-03T00:00:00Z", price=Decimal("120"), volume=Decimal("10"), events=actions)
        self.assertEqual(early, (Decimal("60"), Decimal("20"), ("REV_1",)))
        later = adjust_split_bar_to_basis(row_date="2025-01-02", basis_date="2025-01-06",
                    as_of="2025-01-06T00:00:00Z", price=Decimal("120"), volume=Decimal("10"), events=actions)
        self.assertEqual(later, (Decimal("20"), Decimal("60"), ("REV_1", "REV_2")))
        self.assertEqual(later[0] * later[1], Decimal("1200"))

    def test_split_revisions_select_only_latest_visible_revision_per_event(self):
        revisions = (
            SyntheticSplitEvent("ACT_1", "2025-01-03", "2025-01-02T10:00:00Z", Decimal("2"), "REV_1"),
            SyntheticSplitEvent("ACT_1", "2025-01-03", "2025-01-04T10:00:00Z", Decimal("3"), "REV_2"),
        )
        selected = adjust_split_bar_to_basis(row_date="2025-01-02", basis_date="2025-01-05",
                    as_of="2025-01-05T00:00:00Z", price=Decimal("120"), volume=Decimal("10"), events=revisions)
        self.assertEqual(selected, (Decimal("40"), Decimal("30"), ("REV_2",)))
        historical = adjust_split_bar_to_basis(row_date="2025-01-02", basis_date="2025-01-05",
                    as_of="2025-01-03T00:00:00Z", price=Decimal("120"), volume=Decimal("10"), events=revisions)
        self.assertEqual(historical, (Decimal("60"), Decimal("20"), ("REV_1",)))

    def test_adjustment_unknown_availability_and_bad_as_of_fail_closed(self):
        event = SyntheticSplitEvent("ACT_U", "2025-01-03", None, Decimal("2"), "REV_U")
        with self.assertRaisesRegex(ValueError, "PIT_UNKNOWN_AVAILABLE_AT"):
            adjust_split_bar_to_basis(row_date="2025-01-02", basis_date="2025-01-04", as_of="2025-01-05T00:00:00Z",
                price=Decimal("10"), volume=Decimal("2"), events=(event,))
        with self.assertRaisesRegex(ValueError, "AS_OF_TIMEZONE_REQUIRED"):
            adjust_split_bar_to_basis(row_date="2025-01-02", basis_date="2025-01-04", as_of="2025-01-05",
                price=Decimal("10"), volume=Decimal("2"), events=())

    def test_action_business_dates_remain_distinct_and_revisions_are_pit_selected(self):
        provenance = DataProvenance("SYN_A", "REC_1", "BATCH_1", "raw-v1", "transform-v1",
                                    "2025-01-02T00:00:00Z")
        first = CorporateAction("ACT_1", "INS_SYN", "CASH_DIVIDEND", "2025-01-02T09:00:00Z",
                    "2025-01-08", "2025-01-02T10:00:00Z", 1, provenance, Decimal("1"),
                    Decimal("1"), "CNY", "2025-01-07", "2025-01-06", "2025-01-20")
        revised = CorporateAction("ACT_1", "INS_SYN", "CASH_DIVIDEND", "2025-01-02T09:00:00Z",
                    "2025-01-09", "2025-01-05T10:00:00Z", 2, provenance, Decimal("1.1"),
                    Decimal("1"), "CNY", "2025-01-08", "2025-01-07", "2025-01-21")
        self.assertEqual((first.record_date, first.ex_date, first.pay_date, first.effective_date),
                         ("2025-01-07", "2025-01-06", "2025-01-20", "2025-01-08"))
        self.assertEqual(pit_select_actions((first, revised), as_of="2025-01-04T00:00:00Z"), [first])
        self.assertEqual(pit_select_actions((first, revised), as_of="2025-01-06T00:00:00Z"), [revised])
        # No universal date ordering is asserted without a scoped rule in the evidence registry.

    def test_unknown_timezones_and_nonpositive_factor_rejected(self):
        with self.assertRaises(Exception):
            ResolvedSession.from_local(market_id="X", trading_date="2025-01-02", session_id="X",
                session_type="SYNTHETIC", timezone_name="Invalid/Zone", local_start="09:00", local_end="10:00")
        with self.assertRaisesRegex(ValueError, "SPLIT_INPUT"):
            split_adjusted(Decimal("100"), Decimal("10"), Decimal("0"))


if __name__ == "__main__":
    unittest.main()
