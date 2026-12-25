"""Synthetic disclosures with different source, delivery and processing clocks."""
from dataclasses import replace
import unittest

from pfrt.datasets.disclosure import DisclosureReceipt, replay_disclosures
from pfrt.datasets.standard_model import DataProvenance, ObservationRevision, Unit, DataQuality


def at(minute):
    return f"2026-07-06T10:{minute:02}:00+08:00"


def receipt(n=1, *, source="SYN", local=None, unit=None, quality=DataQuality.VALID):
    m = 10 * n
    provenance = DataProvenance(source, f"D{n}", "B", "v1", "v1", at(m+3))
    row = ObservationRevision("SYN_FACT", n, "2025-12-31T00:00:00Z", at(m+1),
                              at(m+3), local, None, None, {"x": str(n)}, provenance,
                              {"x": unit or Unit.verified("CNY", precision=2)}, quality)
    return DisclosureReceipt(row, at(10), at(m+1), at(m+2), at(m) if n > 1 else None)


class DisclosureTest(unittest.TestCase):
    def test_delayed_release_backfill_and_tie(self):
        r = receipt()
        self.assertEqual(r.event_time, r.observation.event_time)
        for cutoff in ("2026-01-01T00:00:00Z", at(9), at(10), at(11), at(12), at(13)):
            self.assertEqual(replay_disclosures([r], as_of=cutoff), [])
        self.assertEqual(replay_disclosures([r], as_of="2026-07-06T02:14:00Z"), [r.observation])
        old = replace(r, published_at="2026-01-05T00:00:00Z", vendor_available_at="2026-01-06T00:00:00Z")
        self.assertEqual(replay_disclosures([old], as_of="2026-06-30T00:00:00Z"), [])

    def test_same_day_revisions_and_late_processing(self):
        a, b, c = receipt(), receipt(2), receipt(3, local=at(39))
        for minute, expected in [(19, a), (22, a), (24, b), (38, b), (40, c)]:
            self.assertEqual(replay_disclosures([c, a, b], as_of=at(minute)), [expected.observation])
        self.assertEqual(replay_disclosures([a, receipt(2, quality=DataQuality.QUARANTINED)],
                                            as_of=at(40)), [])
        self.assertEqual(len(replay_disclosures([a, receipt(source="OTHER")], as_of=at(40))), 2)

    def test_unseen_invalid_revision_cannot_break_earlier_snapshot(self):
        original = receipt()
        invalid = replace(receipt(2), vendor_available_at=None)
        for cutoff in (at(15), at(23)):
            self.assertEqual(replay_disclosures([invalid, original], as_of=cutoff),
                             [original.observation])
        with self.assertRaisesRegex(ValueError, "VENDOR_AVAILABLE_AT_REQUIRED"):
            replay_disclosures([original, invalid], as_of=at(24))

    def test_invalid_evidence(self):
        r = receipt(2)
        for change in (dict(published_at=None), dict(revision_time=None), dict(revision_time=at(9)),
                       dict(vendor_available_at=None), dict(system_received_at=None),
                       dict(system_received_at=at(20)), dict(system_received_at=at(24)),
                       dict(vendor_available_at=at(19)), dict(published_at="2026-07-06")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replay_disclosures([replace(r, **change)], as_of=at(40))
        with self.assertRaises(ValueError):
            replay_disclosures([receipt(unit=Unit.unknown())], as_of=at(40))
        with self.assertRaises(ValueError):
            replay_disclosures([r, r], as_of=at(40))
