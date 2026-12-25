"""Synthetic tests for scoped timing receipts; no market files are accessed."""
from dataclasses import replace
import unittest

from pfrt.datasets.standard_model import DataProvenance, ObservationRevision, Unit
from pfrt.datasets.temporal_evidence import TimingReceipt, receipt_fingerprint, revision_fingerprint, validate_revision_timing


class TemporalEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.scope = dict(provider_id="SYN", dataset_id="daily", field=None,
                          capability="pit_availability", gate="pit_availability",
                          allowed_uses=[], minimum_evidence_level="VERIFIED_PROVIDER_SPECIFIC",
                          effective_from="2025-01-01", effective_until=None)
        self.registry = dict(schema_version=2, evidence=[dict(
            evidence_id="SYN.TIMING", status="VERIFIED_PROVIDER_SPECIFIC",
            evidence_level="VERIFIED_PROVIDER_SPECIFIC", applicability=[self.scope])])
        self.ingest = "2025-01-02T17:00:00+08:00"
        self.available = "2025-01-02T16:00:00+08:00"
        self.row = ObservationRevision(
            "BAR", 1, "2025-01-02T15:00:00+08:00", self.available,
            self.ingest, None, None, None, {"close": "10"},
            DataProvenance("SYN", "REC1", "BATCH", "raw-v1", "map-v1", self.ingest),
            {"close": Unit.verified("CNY/share", precision=2)})
        self.receipt = TimingReceipt("SYN", "daily", "v1", "BAR", 1, "REC1",
                                     "2025-01-02T15:30:00+08:00",
                                     self.available, self.ingest, "SYN.TIMING", revision_fingerprint(self.row))
        self.pin(self.receipt, "UTC")

    def pin(self, receipt, timezone):
        # Synthetic stand-in for an independently reviewed archive registry.
        import copy
        entries = self.registry["evidence"]
        entry = next((e for e in entries if e["evidence_id"] == receipt.evidence_id), None)
        if entry is None:
            entry = copy.deepcopy(entries[0])
            entry["evidence_id"] = receipt.evidence_id
            entries.append(entry)
        entry["source_type"] = "independent_archive_attestation"
        entry["retrieved_sha256"] = receipt_fingerprint(receipt, scope_timezone=timezone)

    def validate(self, rows=None, receipts=None):
        return validate_revision_timing(
            rows if rows is not None else [self.row],
            receipts if receipts is not None else [self.receipt],
            provider_id="SYN", dataset_id="daily", dataset_version="v1",
            evidence_registry=self.registry, evaluation_date="2025-01-03", scope_timezone="UTC")

    def test_scoped_receipt_and_timezone_equivalence(self):
        equivalent = replace(self.receipt, available_time="2025-01-02T08:00:00Z")
        self.pin(equivalent, "UTC")
        self.validate(receipts=[equivalent])

    def test_missing_mismatched_and_future_receipts_fail_closed(self):
        for receipts in ([], [replace(self.receipt, dataset_version="v2")],
                         [replace(self.receipt, source_record_id="OTHER")],
                         [replace(self.receipt, source_publish_time="2025-01-02T17:00:00+08:00")],
                         [replace(self.receipt, available_time=self.ingest)],
                         [replace(self.receipt, evidence_id="PORTAL")],
                         [self.receipt, self.receipt]):
            with self.subTest(receipts=receipts), self.assertRaises(ValueError):
                self.validate(receipts=receipts)

    def test_wrong_provider_and_expired_evidence_are_rejected(self):
        self.scope["provider_id"] = "OTHER"
        with self.assertRaisesRegex(ValueError, "PIT_RECEIPT_EVIDENCE"):
            self.validate()
        self.scope["provider_id"] = "SYN"
        self.scope["effective_until"] = "2025-01-02"
        with self.assertRaisesRegex(ValueError, "PIT_RECEIPT_EVIDENCE"):
            self.validate()

    def test_unknown_available_and_revision_gaps(self):
        unknown = replace(self.row, value=dict(self.row.value), available_at=None)
        with self.assertRaisesRegex(ValueError, "PIT_RECEIPT_TIME"):
            self.validate(rows=[unknown], receipts=[replace(self.receipt, record_sha256=revision_fingerprint(unknown))])
        second = replace(self.row, value=dict(self.row.value), revision=2)
        receipt = replace(self.receipt, revision=2, record_sha256=revision_fingerprint(second),
                          source_revision_time="2025-01-02T15:30:00+08:00")
        with self.assertRaisesRegex(ValueError, "PIT_REVISION_GAP"):
            self.validate(rows=[second], receipts=[receipt])

    def test_revision_order_must_advance(self):
        row2 = replace(self.row, value=dict(self.row.value), revision=2)
        receipt2 = replace(self.receipt, revision=2, record_sha256=revision_fingerprint(row2),
                           source_revision_time="2025-01-02T15:30:00+08:00")
        with self.assertRaisesRegex(ValueError, "PIT_REVISION_ORDER"):
            self.validate(rows=[self.row, row2], receipts=[self.receipt, receipt2])

    def test_evidence_must_cover_observation_time(self):
        self.scope["effective_from"] = "2025-01-03"
        with self.assertRaisesRegex(ValueError, "PIT_RECEIPT_EVIDENCE"):
            self.validate()

    def test_public_calendar_notices_do_not_authorize_pit(self):
        from pathlib import Path
        import json
        from pfrt.datasets.exchange_calendar import HolidaySchedule
        root = Path(__file__).resolve().parents[3]
        registry = json.loads((root / "docs/architecture/data-sources/M2.2/EVIDENCE_REGISTRY.json").read_text())
        notices = {e["evidence_id"]: e for e in registry["evidence"]}
        for market in ("XSHG", "XSHE"):
            schedule = HolidaySchedule(market)
            notice = notices[schedule.notice_evidence_id]
            self.assertEqual(notice["applicability"], [])
            self.assertFalse(schedule.candidate("2026-02-17"))
            self.assertTrue(schedule.candidate("2026-02-24"))
            with self.assertRaises(ValueError):
                schedule.candidate("2027-01-01")
        self.receipt = replace(self.receipt, evidence_id=HolidaySchedule("XSHG").notice_evidence_id)
        with self.assertRaisesRegex(ValueError, "PIT_RECEIPT_EVIDENCE"):
            validate_revision_timing([self.row], [self.receipt], provider_id="SYN",
                dataset_id="daily", dataset_version="v1", evidence_registry=registry,
                evaluation_date="2025-01-03", scope_timezone="UTC")

    def test_empty_history_cannot_validate(self):
        with self.assertRaisesRegex(ValueError, "PIT_HISTORY_EMPTY"):
            self.validate(rows=[], receipts=[])

    def test_modified_value_cannot_reuse_receipt(self):
        altered = replace(self.row, value={"close": "999"})
        with self.assertRaisesRegex(ValueError, "PIT_RECEIPT_CONTENT"):
            self.validate(rows=[altered])

    def test_availability_after_ingest_is_rejected(self):
        later = "2025-01-03T16:00:00+08:00"
        row = replace(self.row, value=dict(self.row.value), available_at=later)
        receipt = replace(self.receipt, available_time=later, record_sha256=revision_fingerprint(row))
        with self.assertRaisesRegex(ValueError, "PIT_RECEIPT_TIME"):
            self.validate(rows=[row], receipts=[receipt])

    def test_revision_requires_source_revision_time(self):
        row = replace(self.row, value=dict(self.row.value), revision=2)
        receipt = replace(self.receipt, revision=2, record_sha256=revision_fingerprint(row))
        with self.assertRaisesRegex(ValueError, "PIT_REVISION_TIME"):
            self.validate(rows=[row], receipts=[receipt])

    def test_scope_dates_use_explicit_exchange_timezone(self):
        ingest = "2025-01-02T01:00:00+08:00"
        provenance = replace(self.row.provenance, ingested_at=ingest)
        row = replace(self.row, value=dict(self.row.value), event_time="2025-01-01T23:00:00+08:00",
                      available_at="2025-01-02T00:30:00+08:00", ingested_at=ingest, provenance=provenance)
        receipt = replace(self.receipt, source_publish_time="2025-01-02T00:15:00+08:00",
                          available_time=row.available_at, ingest_time=ingest,
                          record_sha256=revision_fingerprint(row))
        self.scope["effective_from"] = "2025-01-02"
        args = dict(provider_id="SYN", dataset_id="daily", dataset_version="v1",
                    evidence_registry=self.registry, evaluation_date="2025-01-03")
        self.pin(receipt, "Asia/Shanghai")
        validate_revision_timing([row], [receipt], scope_timezone="Asia/Shanghai", **args)
        with self.assertRaisesRegex(ValueError, "PIT_RECEIPT_EVIDENCE"):
            validate_revision_timing([row], [receipt], scope_timezone="UTC", **args)

    def test_revision_publication_cannot_precede_previous_version(self):
        ingest = "2025-01-02T18:00:00+08:00"
        row = replace(self.row, value=dict(self.row.value), revision=2,
                      available_at="2025-01-02T17:30:00+08:00", ingested_at=ingest,
                      provenance=replace(self.row.provenance, ingested_at=ingest))
        receipt = replace(self.receipt, revision=2, record_sha256=revision_fingerprint(row),
                          source_publish_time="2025-01-02T15:20:00+08:00",
                          source_revision_time="2025-01-02T15:10:00+08:00",
                          available_time=row.available_at, ingest_time=ingest)
        with self.assertRaisesRegex(ValueError, "PIT_REVISION_ORDER"):
            self.validate(rows=[self.row, row], receipts=[self.receipt, receipt])
        valid = replace(receipt, source_publish_time="2025-01-02T17:00:00+08:00",
                        source_revision_time="2025-01-02T16:30:00+08:00")
        valid = replace(valid, evidence_id="SYN.TIMING.2")
        self.pin(valid, "UTC")
        self.validate(rows=[self.row, row], receipts=[self.receipt, valid])

    def test_revision_time_must_be_within_evidence_scope(self):
        row = replace(self.row, value=dict(self.row.value), revision=2)
        receipt = replace(self.receipt, revision=2, record_sha256=revision_fingerprint(row),
                          source_revision_time="2024-12-31T23:00:00+08:00")
        with self.assertRaisesRegex(ValueError, "PIT_RECEIPT_EVIDENCE"):
            self.validate(rows=[row], receipts=[receipt])

    def test_self_generated_receipt_cannot_replace_pinned_archive(self):
        altered = replace(self.row, value={"close": "999"})
        forged = replace(self.receipt, record_sha256=revision_fingerprint(altered))
        with self.assertRaisesRegex(ValueError, "PIT_ARCHIVE_ATTESTATION_REQUIRED"):
            self.validate(rows=[altered], receipts=[forged])

    def test_generic_scoped_evidence_is_not_archive_attestation(self):
        self.registry["evidence"][0]["source_type"] = "vendor_product_portal"
        with self.assertRaisesRegex(ValueError, "PIT_ARCHIVE_ATTESTATION_REQUIRED"):
            self.validate()

    def test_malformed_digest_and_missing_archive_pin_fail_closed(self):
        for digest in ("", "z"*64, "非"*64):
            with self.subTest(digest=digest), self.assertRaisesRegex(ValueError, "PIT_RECEIPT_CONTENT"):
                self.validate(receipts=[replace(self.receipt, record_sha256=digest)])
        del self.registry["evidence"][0]["retrieved_sha256"]
        with self.assertRaisesRegex(ValueError, "PIT_ARCHIVE_ATTESTATION_REQUIRED"):
            self.validate()

    def test_rewritten_time_with_same_record_cannot_reuse_archive_pin(self):
        forged = replace(self.receipt, source_publish_time="2025-01-02T15:45:00+08:00")
        with self.assertRaisesRegex(ValueError, "PIT_ARCHIVE_ATTESTATION_REQUIRED"):
            self.validate(receipts=[forged])
