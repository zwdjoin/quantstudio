import tempfile
import json
import os
import unittest
from pathlib import Path

from pfrt.datasets.day_audit import audit, build_report, save_report
from pfrt.datasets.tdx import DAY


class DayAudit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.raw = DAY.pack(20240229, 100, 120, 90, 105, 105., 100, 123)

    def test_layout_and_quality(self):
        folder = self.root / 'sh' / 'lday'
        folder.mkdir(parents=True)
        (folder/'sh000001.day').write_bytes(self.raw)
        source = self.root / r'bj\lday\bj920001.day'
        broken = DAY.pack(20240230, 0, 0, 1, 2, float('nan'), 0, 0)
        source.write_bytes(self.raw + broken)
        (self.root/'sz000001.day').write_bytes(self.raw[:-1])
        self.assertEqual(audit(self.root), dict(sh_files=1, bj_files=1, sz_files=1,
            records=3, nonzero_tail=2, malformed_files=1, amount_errors=1,
            zero_activity=1, date_errors=1, ohlc_errors=1))
        self.assertEqual(source.read_bytes(), self.raw + broken)

    def test_duplicate_date_is_reported_without_assuming_missing_sessions(self):
        folder = self.root / 'sh' / 'lday'
        folder.mkdir(parents=True)
        duplicate = DAY.pack(20240229, 100, 120, 90, 105, 105., 100, 0)
        (folder/'sh000001.day').write_bytes(duplicate + duplicate)
        report = build_report(self.root)
        counts = report['structural_checks']['counts']
        self.assertEqual(counts['duplicate_dates'], 1)
        self.assertEqual(counts['date_errors'], 1)
        self.assertEqual(report['quality_follow_up']['missing_sessions'], 'UNKNOWN')
        self.assertEqual(report['field_assessment']['volume']['status'], 'UNKNOWN')
        self.assertFalse(report['privacy']['contains_instrument_identifiers'])
        self.assertFalse(report['privacy']['contains_prices_or_raw_records'])
        self.assertTrue(report['privacy']['aggregated_counts_may_fingerprint_source'])

    def test_save_report_is_private_non_overwriting_and_outside_source(self):
        report = build_report(self.root)
        with tempfile.TemporaryDirectory() as parent:
            output = Path(parent) / 'audit.json'
            save_report(report, output, self.root)
            self.assertEqual(json.loads(output.read_text())['scope'], 'local-read-only-aggregate')
            self.assertEqual(os.stat(output).st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                save_report(report, output, self.root)
            with self.assertRaisesRegex(ValueError, 'REPORT_MUST_BE_OUTSIDE_SOURCE'):
                save_report(report, self.root / 'audit.json', self.root)

    def test_duplicate_aliases_and_escape(self):
        source = self.root/'sh000001.day'
        source.write_bytes(self.raw)
        (self.root/r'sh\lday\sh000001.day').write_bytes(self.raw)
        (self.root/r'sz\lday\bj920001.day').write_bytes(self.raw)
        (self.root/'sz000002.day').symlink_to(source)
        self.assertEqual(audit(self.root), dict(duplicate_files=2, rejected_files=2))
