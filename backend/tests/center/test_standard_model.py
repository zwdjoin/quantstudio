"""M2 vendor-neutral contracts, using only deterministic synthetic values."""
from dataclasses import FrozenInstanceError
from decimal import Decimal
import unittest

from pfrt.datasets.standard_model import (
    Adjudication, AdjustmentFactor, CorporateAction, DailyBar, DataProvenance,
    DataQuality, FinancialStatement, Instrument, InstrumentAlias, InstrumentName, IntradayBar,
    DataSourceCapability, Market, ObservationRevision, TradingCalendarDay,
    TradingSession, Unit, UnitState, compatibility, pit_select,
    schema_fingerprint, validate_instrument_set, RawObservation, pit_select_statements,
    pit_select_actions,
)


def provenance(source="SYN_A", record="REC_1", batch="BATCH_1"):
    return DataProvenance(source, record, batch, "raw-v1", "transform-v1",
                          "2025-01-02T09:01:00+08:00", "raw://batch/REC_1")


def revision(rev, available, value="10", *, unit=None, key="BAR_X", source="SYN_A"):
    return ObservationRevision(
        logical_key=key, revision=rev, event_time="2025-01-02T09:00:00+08:00",
        available_at=available, ingested_at="2025-01-02T09:01:00+08:00",
        revised_at=None, valid_from=None, valid_to=None, value={"close": value},
        provenance=provenance(source=source, record=f"REC_{rev}"),
        units={"close": unit or Unit.verified("CNY/share", precision=2)},
    )


class StandardModelContracts(unittest.TestCase):
    def test_01_stable_instrument_id_is_not_symbol(self):
        a = Instrument("INS_CN_A", "CN", "EQUITY", "CNY", "2020-01-01", aliases=(InstrumentAlias("600000", "CN", "2020-01-01"),))
        self.assertNotEqual(a.instrument_id, a.aliases[0].symbol)

    def test_02_same_symbol_can_exist_in_distinct_markets(self):
        a = Instrument("INS_A", "CN", "EQUITY", "CNY", "2020-01-01", aliases=(InstrumentAlias("000001", "CN", "2020-01-01"),))
        b = Instrument("INS_B", "US", "EQUITY", "USD", "2020-01-01", aliases=(InstrumentAlias("000001", "US", "2020-01-01"),))
        self.assertEqual(a.aliases[0].symbol, b.aliases[0].symbol)
        self.assertNotEqual(a.instrument_id, b.instrument_id)

    def test_03_alias_rename_uses_non_overlapping_validity(self):
        old = InstrumentAlias("000001", "CN", "2020-01-01", "2024-01-01")
        new = InstrumentAlias("000002", "CN", "2024-01-01")
        inst = Instrument("INS_A", "CN", "EQUITY", "CNY", "2020-01-01", aliases=(old, new))
        self.assertEqual(inst.aliases[1].valid_from, "2024-01-01")
        overlap = Instrument("INS_B", "CN", "EQUITY", "CNY", "2020-01-01", aliases=(InstrumentAlias("000001", "CN", "2023-01-01"),))
        with self.assertRaisesRegex(ValueError, "ALIAS_OVERLAP"):
            validate_instrument_set((inst, overlap))

    def test_03a_historical_names_are_validity_dated(self):
        inst = Instrument("INS_A", "CN", "EQUITY", "CNY", "2020-01-01",
                          names=(InstrumentName("Synthetic Old Name", "2020-01-01", "2024-01-01"),
                                 InstrumentName("Synthetic New Name", "2024-01-01")))
        self.assertEqual(inst.name_at("2023-12-31"), "Synthetic Old Name")
        self.assertEqual(inst.name_at("2024-01-01"), "Synthetic New Name")
        with self.assertRaisesRegex(ValueError, "DELISTED_DATE_REQUIRED"):
            Instrument("INS_X", "CN", "EQUITY", "CNY", "2020-01-01", status="DELISTED")
        with self.assertRaisesRegex(ValueError, "NAME_OVERLAP"):
            Instrument("INS_Y", "CN", "EQUITY", "CNY", "2020-01-01", names=(InstrumentName("Old", "2020-01-01"), InstrumentName("New", "2024-01-01")))

    def test_04_delisting_is_exclusive_end(self):
        inst = Instrument("INS_A", "CN", "EQUITY", "CNY", "2020-01-01", "2025-01-02", "DELISTED")
        self.assertEqual(inst.delisting_date, "2025-01-02")
        with self.assertRaisesRegex(ValueError, "LISTING_INTERVAL"):
            Instrument("INS_B", "CN", "EQUITY", "CNY", "2025-01-02", "2025-01-02")

    def test_05_market_timezone_is_explicit(self):
        self.assertEqual(Market("CN", "XSHG", "Asia/Shanghai", "CNY").timezone, "Asia/Shanghai")

    def test_06_calendar_has_explicit_sessions_and_exception_day(self):
        session = TradingSession("2025-01-02T09:30:00+08:00", "2025-01-02T11:30:00+08:00", "Asia/Shanghai", "AM")
        row = TradingCalendarDay("CN_CAL", "CN", "2025-01-02", True, (session,), "SPECIAL_OPEN")
        self.assertTrue(row.is_trading_day)
        with self.assertRaisesRegex(ValueError, "TRADING_DAY_SESSIONS"):
            TradingCalendarDay("CN_CAL", "CN", "2025-01-03", False, (session,))

    def test_07_ohlc_cross_field_relation(self):
        bar = DailyBar("INS_A", "2025-01-02", Decimal("10"), Decimal("12"), Decimal("9"), Decimal("11"), Decimal("100"), Decimal("1050"), "CNY", Unit.verified("CNY/share", precision=2), Unit.verified("share"), Unit.verified("CNY"), provenance())
        self.assertEqual(bar.high, Decimal("12"))
        with self.assertRaisesRegex(ValueError, "OHLC_RELATION"):
            DailyBar("INS_A", "2025-01-02", Decimal("13"), Decimal("12"), Decimal("9"), Decimal("11"), Decimal("100"), Decimal("1050"), "CNY", bar.price_unit, bar.volume_unit, bar.amount_unit, provenance())

    def test_08_price_precision_and_scale_are_explicit(self):
        u = Unit.verified("CNY/share", scale="0.01", precision=2)
        self.assertEqual(u.scale, Decimal("0.01"))

    def test_09_volume_unit_is_independent(self):
        self.assertNotEqual(Unit.verified("share"), Unit.verified("contract"))

    def test_10_amount_unit_is_independent(self):
        self.assertNotEqual(Unit.verified("CNY"), Unit.verified("CNY_10000"))

    def test_11_unknown_units_cannot_claim_scale_or_precision(self):
        self.assertEqual(Unit.unknown().state, UnitState.UNKNOWN)
        with self.assertRaisesRegex(ValueError, "UNKNOWN_UNIT_HAS_CLAIM"):
            Unit(UnitState.UNKNOWN, "share")

    def test_12_intraday_bar_has_aware_interval_frequency_and_completeness(self):
        bar = DailyBar("INS_A", "2025-01-02", Decimal("10"), Decimal("12"), Decimal("9"), Decimal("11"), Decimal("100"), Decimal("1050"), "CNY", Unit.unknown(), Unit.unknown(), Unit.unknown(), provenance())
        intraday = IntradayBar("INS_A", "2025-01-02T09:30:00+08:00", "2025-01-02T09:31:00+08:00", 60, False, "Asia/Shanghai", bar)
        self.assertFalse(intraday.complete)
        with self.assertRaisesRegex(ValueError, "BAR_INTERVAL_FREQUENCY"):
            IntradayBar("INS_A", intraday.interval_start, intraday.interval_end, 300, True, "Asia/Shanghai", bar)
        with self.assertRaisesRegex(ValueError, "BAR_INSTRUMENT_MISMATCH"):
            IntradayBar("INS_B", intraday.interval_start, intraday.interval_end, 60, True, "Asia/Shanghai", bar)

    def test_13_corporate_action_retains_event_and_available_time(self):
        a = CorporateAction("ACT_1", "INS_A", "CASH_DIVIDEND", "2025-01-03T09:00:00+08:00", "2025-01-10", "2025-01-03T10:00:00+08:00", 1, provenance(), Decimal("0.2"), Decimal("1"), "CNY", "2025-01-09", "2025-01-10", "2025-01-20")
        self.assertEqual(a.action_type, "CASH_DIVIDEND")
        revised = CorporateAction("ACT_1", "INS_A", "CASH_DIVIDEND", "2025-01-03T09:00:00+08:00", "2025-01-10", "2025-01-05T10:00:00+08:00", 2, provenance(record="REC_2"), Decimal("0.25"), Decimal("1"), "CNY")
        self.assertEqual(pit_select_actions([a, revised], as_of="2025-01-04T00:00:00Z"), [a])
        self.assertEqual(pit_select_actions([a, revised], as_of="2025-01-06T00:00:00Z"), [revised])
        with self.assertRaisesRegex(ValueError, "PIT_UNKNOWN_AVAILABLE_AT"):
            pit_select_actions([CorporateAction("ACT_U", "INS_A", "SPLIT", "2025-01-03T09:00:00Z", "2025-01-10", None, 1, provenance(), ratio=Decimal("2"), ratio_semantics="POST_EVENT_SHARES_PER_OLD_SHARE")], as_of="2025-01-06T00:00:00Z")
        with self.assertRaisesRegex(ValueError, "ACTION_PIT_ORDER"):
            CorporateAction("ACT_2", "INS_A", "SPLIT", "2025-01-03T09:00:00Z", "2025-01-10", "2025-01-03T08:00:00Z", 1, provenance=provenance())
        with self.assertRaisesRegex(ValueError, "ACTION_RATIO_REQUIRED"):
            CorporateAction("ACT_3", "INS_A", "SPLIT", "2025-01-03T09:00:00Z", "2025-01-10", None, 1, provenance())
        with self.assertRaisesRegex(ValueError, "ACTION_CASH_REQUIRED"):
            CorporateAction("ACT_4", "INS_A", "CASH_DIVIDEND", "2025-01-03T09:00:00Z", "2025-01-10", None, 1, provenance())
        with self.assertRaisesRegex(ValueError, "ACTION_CONTRADICTORY_FIELDS"):
            CorporateAction("ACT_5", "INS_A", "CASH_DIVIDEND", "2025-01-03T09:00:00Z", "2025-01-10", None, 1, provenance(), Decimal("0.2"), Decimal("0.5"), "CNY")

    def test_13a_corporate_action_times_and_ratio_meanings_are_explicit(self):
        rights = CorporateAction("ACT_RIGHTS", "INS_A", "RIGHTS_ISSUE", "2025-01-02T09:00:00Z",
            "2025-02-01", "2025-01-02T09:01:00Z", 1, provenance(), ratio=Decimal("0.25"),
            currency="CNY", event_time="2025-02-01T01:30:00Z", revised_at="2025-01-02T09:00:30Z",
            ratio_semantics="RIGHTS_PER_OLD_SHARE", subscription_price=Decimal("60"))
        self.assertNotEqual(rights.event_time, rights.announced_at)
        self.assertNotEqual(rights.available_at, rights.revised_at)
        for kind, ratio, semantics in (
            ("BONUS", Decimal("0.5"), "ADDITIONAL_SHARES_PER_OLD_SHARE"),
            ("CAPITALIZATION", Decimal("0.2"), "ADDITIONAL_SHARES_PER_OLD_SHARE"),
            ("SPLIT", Decimal("2"), "POST_EVENT_SHARES_PER_OLD_SHARE"),
            ("REVERSE_SPLIT", Decimal("0.5"), "POST_EVENT_SHARES_PER_OLD_SHARE"),
        ):
            with self.subTest(kind=kind):
                action = CorporateAction(f"ACT_{kind}", "INS_A", kind, "2025-01-02T09:00:00Z",
                    "2025-02-01", "2025-01-02T09:01:00Z", 1, provenance(), ratio=ratio,
                    ratio_semantics=semantics)
                self.assertEqual(action.ratio_semantics, semantics)
        ambiguous = CorporateAction("ACT_AMBIG", "INS_A", "SPLIT", "2025-01-02T09:00:00Z", "2025-02-01",
            "2025-01-02T09:01:00Z", 1, provenance(), ratio=Decimal("2"))
        self.assertFalse(ambiguous.calculation_terms_explicit)
        missing_rights_terms = CorporateAction("ACT_NO_PRICE", "INS_A", "RIGHTS_ISSUE", "2025-01-02T09:00:00Z", "2025-02-01",
            "2025-01-02T09:01:00Z", 1, provenance(), ratio=Decimal("0.25"),
            ratio_semantics="RIGHTS_PER_OLD_SHARE")
        self.assertFalse(missing_rights_terms.calculation_terms_explicit)
        with self.assertRaisesRegex(ValueError, "ACTION_RATIO_SEMANTICS_REQUIRED"):
            CorporateAction("ACT_BAD_SEMANTICS", "INS_A", "SPLIT", "2025-01-02T09:00:00Z", "2025-02-01",
                "2025-01-02T09:01:00Z", 1, provenance(), ratio=Decimal("2"),
                ratio_semantics="RIGHTS_PER_OLD_SHARE")
        with self.assertRaisesRegex(ValueError, "ACTION_AVAILABLE_BEFORE_REVISION"):
            CorporateAction("ACT_TIME", "INS_A", "CASH_DIVIDEND", "2025-01-02T09:00:00Z", "2025-02-01",
                "2025-01-02T09:00:30Z", 2, provenance(), cash_per_share=Decimal("1"), currency="CNY",
                revised_at="2025-01-02T09:00:45Z")

    def test_14_adjustment_factor_pins_basis_and_method_version(self):
        f = AdjustmentFactor("INS_A", "2025-01-10", "2025-01-10", "FORWARD", Decimal("1.25"), "factor-v1", "SYN_A", ("REV_1",))
        self.assertEqual(f.basis_date, "2025-01-10")
        self.assertEqual((f.precision, f.rounding_mode), (8, "ROUND_HALF_EVEN"))
        with self.assertRaisesRegex(ValueError, "ADJUSTMENT_PRECISION"):
            AdjustmentFactor("INS_A", "2025-01-10", "2025-01-10", "FORWARD", Decimal("1.25"), "factor-v1", "SYN_A", ("REV_1",), precision=19)
        with self.assertRaisesRegex(ValueError, "ADJUSTMENT_ROUNDING"):
            AdjustmentFactor("INS_A", "2025-01-10", "2025-01-10", "FORWARD", Decimal("1.25"), "factor-v1", "SYN_A", ("REV_1",), rounding_mode="UNKNOWN")

    def test_15_multiple_source_observations_are_retained_separately(self):
        rows = [revision(1, "2025-01-02T10:00:00Z", key="BAR_X", source="SYN_A"), revision(1, "2025-01-02T10:00:00Z", value="11", key="BAR_X", source="SYN_B")]
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0].provenance.source_id, rows[1].provenance.source_id)
        self.assertEqual(len(pit_select(rows, as_of="2025-01-03T00:00:00Z")), 2)

    def test_16_adjudication_conflict_has_no_selected_winner(self):
        conflict = Adjudication("BAR_X", "2025-01-03T00:00:00Z", None, ("SYN_A", "SYN_B"), "CONFLICT", "values disagree", "rule-v1")
        self.assertIsNone(conflict.selected_source_id)
        with self.assertRaisesRegex(ValueError, "CONFLICT_MUST_NOT_SELECT"):
            Adjudication("BAR_X", "2025-01-03T00:00:00Z", "SYN_A", ("SYN_A", "SYN_B"), "CONFLICT", "values disagree", "rule-v1")

    def test_17_revision_is_append_only_and_pit_uses_availability(self):
        r1, r2 = revision(1, "2025-01-02T10:00:00Z"), revision(2, "2025-01-04T10:00:00Z", "12")
        self.assertEqual(pit_select([r1, r2], as_of="2025-01-03T00:00:00Z"), [r1])
        self.assertEqual(pit_select([r1, r2], as_of="2025-01-05T00:00:00Z"), [r2])
        with self.assertRaises(FrozenInstanceError):
            r1.revision = 3
        with self.assertRaises(TypeError):
            r1.value["close"] = "99"
        nested = ObservationRevision("BAR_NESTED", 1, "2025-01-02T09:00:00Z", "2025-01-02T10:00:00Z", "2025-01-02T01:01:00Z", None, None, None, {"meta": {"items": [1]}}, provenance(), {"x": Unit.verified("count")})
        with self.assertRaises(TypeError):
            nested.value["meta"]["items"][0] = 2
        self.assertEqual(pit_select([r1, r2], as_of="2025-01-05T00:00:00Z"), [r2])
        with self.assertRaisesRegex(ValueError, "REVISION_ORDER"):
            pit_select([revision(1, "2025-01-04T10:00:00Z"), revision(2, "2025-01-03T10:00:00Z", "12")], as_of="2025-01-05T00:00:00Z")

    def test_18_unknown_available_time_fails_pit_closed(self):
        unknown = revision(1, None)
        self.assertFalse(unknown.pit_eligible)
        with self.assertRaisesRegex(ValueError, "PIT_UNKNOWN_AVAILABLE_AT"):
            pit_select([unknown], as_of="2025-01-05T00:00:00Z")

    def test_19_unknown_unit_never_becomes_pit_eligible(self):
        unknown = revision(1, "2025-01-02T10:00:00Z", unit=Unit.unknown())
        self.assertFalse(unknown.pit_eligible)
        with self.assertRaisesRegex(ValueError, "PIT_UNKNOWN_UNIT"):
            pit_select([unknown], as_of="2025-01-03T00:00:00Z")
        no_unit = ObservationRevision("BAR_NO_UNIT", 1, "2025-01-02T09:00:00Z", "2025-01-02T10:00:00Z", "2025-01-02T01:01:00Z", None, None, None, {"close": "10"}, provenance(), {})
        self.assertFalse(no_unit.pit_eligible)
        with self.assertRaisesRegex(ValueError, "PIT_UNKNOWN_UNIT"):
            pit_select([no_unit], as_of="2025-01-03T00:00:00Z")

    def test_20_statement_period_is_not_availability_time(self):
        statement = FinancialStatement("INS_A", "2024-01-01", "2024-12-31", "INCOME", "CONSOLIDATED", "GAAP_X", "CNY", Unit.verified("CNY", precision=2), Decimal("50"), "2024-12-31T23:59:59+08:00", "2025-03-10T08:00:00+08:00", "2025-03-10T08:01:00+08:00", 1, provenance())
        self.assertNotEqual(statement.period_end, statement.published_at)
        with self.assertRaisesRegex(ValueError, "STATEMENT_PIT_ORDER"):
            FinancialStatement("INS_A", "2024-01-01", "2024-12-31", "INCOME", "CONSOLIDATED", "GAAP_X", "CNY", Unit.unknown(), Decimal("50"), "2024-12-31T23:59:59+08:00", "2024-12-31T00:00:00+08:00", None, 1, provenance())
        revised = FinancialStatement("INS_A", "2024-01-01", "2024-12-31", "INCOME", "CONSOLIDATED", "GAAP_X", "CNY", Unit.verified("CNY"), Decimal("55"), "2024-12-31T23:59:59+08:00", "2025-04-10T08:00:00+08:00", "2025-04-10T08:01:00+08:00", 2, provenance(record="REC_2"))
        self.assertEqual(pit_select_statements([statement, revised], as_of="2025-03-20T00:00:00Z"), [statement])
        self.assertEqual(pit_select_statements([statement, revised], as_of="2025-04-11T00:00:00Z"), [revised])
        unknown = FinancialStatement("INS_A", "2024-01-01", "2024-12-31", "INCOME", "CONSOLIDATED", "GAAP_X", "CNY", Unit.unknown(), Decimal("50"), "2024-12-31T23:59:59+08:00", "2025-03-10T08:00:00+08:00", "2025-03-10T08:01:00+08:00", 1, provenance())
        with self.assertRaisesRegex(ValueError, "PIT_UNKNOWN_UNIT"):
            pit_select_statements([unknown], as_of="2025-03-20T00:00:00Z")

    def test_21_provenance_has_record_batch_schema_transform_and_time(self):
        p = provenance()
        self.assertEqual((p.source_record_id, p.ingestion_batch_id, p.transformation_version), ("REC_1", "BATCH_1", "transform-v1"))
        with self.assertRaisesRegex(ValueError, "PROVENANCE_INGESTED_AT_MISMATCH"):
            ObservationRevision("BAR_X", 1, "2025-01-02T09:00:00Z", "2025-01-02T10:00:00Z", "2025-01-02T10:01:00Z", None, None, None, {"close": "10"}, p, {"close": Unit.verified("CNY/share")})

    def test_22_raw_observation_is_distinct_immutable_and_hashable(self):
        raw = RawObservation("SYN_A", "REC_1", "BATCH_1", "raw-v1", "2025-01-02T09:00:00Z", {"close": "10", "nested": {"items": [1]}})
        self.assertEqual(len(raw.payload_sha256), 64)
        with self.assertRaises(TypeError):
            raw.payload["nested"]["items"][0] = 2
        for payload in ({"db_path": "/Users/alice/private.db"}, {"api_token": "synthetic-sentinel"}):
            with self.assertRaises(ValueError):
                RawObservation("SYN_A", "REC_1", "BATCH_1", "raw-v1", "2025-01-02T09:00:00Z", payload)

    def test_23_source_capability_is_scoped_without_provider_adapter(self):
        cap = DataSourceCapability("SYN_A", ("CN",), ("EQUITY",), ("daily_bar",), "2020-01-01", None, "daily", ("project-test-only",))
        self.assertEqual(cap.datasets, ("daily_bar",))

    def test_24_raw_locator_rejects_local_absolute_paths(self):
        with self.assertRaisesRegex(ValueError, "RAW_LOCATOR_MUST_BE_OPAQUE_URI"):
            DataProvenance("SYN_A", "REC_1", "BATCH_1", "raw-v1", "transform-v1", "2025-01-02T00:00:00Z", "/Users/synthetic/data")
        with self.assertRaisesRegex(ValueError, "RAW_LOCATOR_MUST_BE_OPAQUE_URI"):
            DataProvenance("SYN_A", "REC_1", "BATCH_1", "raw-v1", "transform-v1", "2025-01-02T00:00:00Z", "raw:///Users/alice/private.db?token=sentinel")
        with self.assertRaisesRegex(ValueError, "RAW_LOCATOR_MUST_BE_OPAQUE_URI"):
            DataProvenance("SYN_A", "REC_1", "BATCH_1", "raw-v1", "transform-v1", "2025-01-02T00:00:00Z", "raw://Users/alice/private.db")
        self.assertNotIn("raw://", repr(provenance()))

    def test_25_schema_fingerprint_and_compatibility(self):
        old = {"schema_version": 1, "fields": {"id": {"type": "string", "required": True}}}
        add_optional = {"schema_version": 2, "fields": {**old["fields"], "note": {"type": "string", "required": False}}}
        self.assertEqual(compatibility(old, add_optional), "BACKWARD_COMPATIBLE")
        self.assertEqual(len(schema_fingerprint(old)), 64)
        breaking = {"schema_version": 2, "fields": {"id": {"type": "integer", "required": True}}}
        self.assertEqual(compatibility(old, breaking), "BREAKING")
        with self.assertRaisesRegex(ValueError, "SCHEMA_VERSION_DOWNGRADE"):
            compatibility(add_optional, old)
        with self.assertRaises(ValueError):
            schema_fingerprint({"value": float("nan")})
        with self.assertRaisesRegex(ValueError, "SCHEMA_FIELD_DEFINITION"):
            compatibility(old, {"schema_version": 2, "fields": {"id": old["fields"]["id"], "broken": 3}})

    def test_26_legacy_version_is_not_promoted_by_implicit_migration(self):
        legacy = {"schema_version": 1, "fields": {"volume": {"type": "decimal", "required": True, "unit": "UNKNOWN"}}}
        extended = {"schema_version": 2, "fields": {"volume": {"type": "decimal", "required": True, "unit": "UNKNOWN"}, "unit_verified": {"type": "boolean", "required": False}}}
        self.assertEqual(compatibility(legacy, extended), "BACKWARD_COMPATIBLE")
        self.assertEqual(legacy["fields"]["volume"]["unit"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
