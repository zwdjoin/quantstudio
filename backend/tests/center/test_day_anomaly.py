import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from pfrt.datasets.day_anomaly import analyze, save_report
from pfrt.datasets.tdx import DAY


class DayAnomaly(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.out = self.root.parent / (self.root.name + '-out')
        self.out.mkdir()
        self.addCleanup(lambda: self.out.rmdir() if self.out.exists() and not any(self.out.iterdir()) else None)

    def file(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path

    def test_multilabel_ohlc_volume_tail_and_date_counts(self):
        good = DAY.pack(20240229, 100, 120, 90, 105, 1.0, 7, 0)
        bad = DAY.pack(20240230, 0, 3, 5, 9, -1.0, 0, 0xffffffff)
        self.file('sh000001.day', good + bad)
        report = analyze(self.root)
        self.assertEqual(report['records'], 2)
        self.assertEqual(report['anomalous_records'], 1)
        hits = report['label_hits']
        for label in ('invalid_date', 'zero_price', 'high_below_low',
                      'open_outside_range', 'close_outside_range', 'invalid_amount',
                      'zero_volume', 'nonzero_opaque_tail'):
            self.assertEqual(hits[label], 1, label)
        self.assertEqual(report['zero_volume_ohlc']['zero_volume_nonzero_ohlc'], 1)
        self.assertEqual(report['field_semantics']['tail_meaning'], 'UNKNOWN')

    def test_empty_misaligned_duplicate_and_symlink(self):
        self.file('sh000001.day', b'')
        self.file('sz000001.day', b'x' * (DAY.size + 1))
        dup = DAY.pack(20240229, 1, 2, 1, 2, 1.0, 1, 0)
        self.file('bj000001.day', dup + dup)
        (self.root / 'sh000002.day').symlink_to(self.root / 'bj000001.day')
        r = analyze(self.root)
        self.assertEqual(r['file_classes']['empty'], 1)
        self.assertEqual(r['file_classes']['unaligned'], 1)
        self.assertEqual(r['label_hits']['duplicate_date'], 1)
        self.assertEqual(r['file_classes']['rejected'], 1)

    def test_report_is_private_redacted_and_non_overwriting(self):
        self.file('sh600000.day', DAY.pack(20240229, 1, 2, 1, 2, 1.0, 1, 0))
        path = self.out / 'report.json'
        report = analyze(self.root)
        save_report(report, path, self.root)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        text = path.read_text()
        self.assertNotIn(str(self.root), text)
        self.assertNotIn('sh600000', text)
        with self.assertRaises(FileExistsError):
            save_report(report, path, self.root)
        self.assertEqual(json.loads(text)['records'], 1)


    def test_file_reconciliation_and_zero_runs(self):
        a = DAY.pack(20240229, 1, 2, 1, 2, 0., 0, 7)
        self.file('sh000001.day', a * 3)
        self.file('sz000001.day', b'')
        r = analyze(self.root)
        totals = r['file_totals']
        self.assertEqual(totals['total'], totals['succeeded'] + totals['failed'] + totals['skipped'])
        self.assertFalse(r['complete'])
        file = next(f for f in r['files'] if f['file_status'] == 'SUCCEEDED')
        self.assertEqual(file['records_seen'], file['records_valid'] + file['records_anomalous'] + file['records_rejected'])
        self.assertEqual(file['zero_activity']['run_summaries']['zero_volume_nonzero_ohlc']['count'], 1)
        self.assertEqual(file['zero_activity']['run_summaries']['zero_volume_nonzero_ohlc']['longest'], 3)
        self.assertEqual(len(file['tail_summary']['histogram_256_uint32_bins']), 256)
        self.assertEqual(sum(file['tail_summary']['histogram_256_uint32_bins']), 3)

    def test_permission_failure_is_partial_and_isolated(self):
        from unittest.mock import patch
        self.file('sh000001.day', DAY.pack(20240229, 1, 2, 1, 2, 1., 1, 7))
        with patch('pfrt.datasets.day_anomaly._open_relative', side_effect=PermissionError):
            r = analyze(self.root)
        self.assertFalse(r['complete'])
        self.assertEqual(r['records'], 0)
        self.assertEqual(r['file_totals']['failed'], 1)
        self.assertEqual(r['files'][0]['parse_errors'], 1)

    def test_midstream_read_failure_quarantines_expected_records(self):
        from unittest.mock import patch
        self.file('sh000001.day', DAY.pack(20200102, 1, 2, 1, 2, 1., 1, 7) * 3)
        with patch('pfrt.datasets.day_anomaly._classify', side_effect=[(set(), 20200102), OSError('READ_FAILED')]):
            report = analyze(self.root)
        item = report['files'][0]
        self.assertEqual(item['file_status'], 'FAILED')
        self.assertEqual(item['records_expected'], 3)
        self.assertEqual(item['records_seen'], 1)
        self.assertEqual(item['records_rejected'], 3)
        self.assertEqual(item['records_unparsed'], 2)
        self.assertEqual(report['records'], 0)
        self.assertFalse(report['complete'])


    def test_tail_quantile_bounds_and_private_ids(self):
        self.file('sh000001.day', DAY.pack(20240229, 1, 2, 1, 2, 1., 1, 7) * 3)
        r = analyze(self.root)
        tail = r['files'][0]['tail_summary']
        self.assertEqual(tail['minimum_bin'], 0)
        self.assertEqual(tail['maximum_bin'], 0)
        self.assertEqual(tail['adjacent_repeats'], 2)
        self.assertLessEqual(tail['quantile_intervals']['0.5']['lower'], 7)
        self.assertGreaterEqual(tail['quantile_intervals']['0.5']['upper'], 7)
        self.assertNotEqual(r['files'][0]['file_id'], analyze(self.root)['files'][0]['file_id'])

    def test_changed_mtime_quarantines_records(self):
        from unittest.mock import patch
        self.file('sh000001.day', DAY.pack(20240229, 1, 2, 1, 2, 1., 1, 7))
        original = os.fstat
        calls = [0]
        def changed(fd):
            st = original(fd)
            calls[0] += 1
            if calls[0] == 2:
                from types import SimpleNamespace
                return SimpleNamespace(st_dev=st.st_dev, st_ino=st.st_ino,
                                       st_size=st.st_size, st_mtime_ns=st.st_mtime_ns + 1)
            return st
        with patch('pfrt.datasets.day_anomaly.os.fstat', side_effect=changed):
            r = analyze(self.root)
        self.assertEqual(r['files'][0]['file_status'], 'CHANGED')
        self.assertEqual(r['files'][0]['records_rejected'], 1)
        self.assertEqual(r['records'], 0)
        self.assertFalse(r['complete'])

    def test_interruption_propagates_without_report(self):
        from unittest.mock import patch
        self.file('sh000001.day', DAY.pack(20240229, 1, 2, 1, 2, 1., 1, 7))
        with patch('pfrt.datasets.day_anomaly._classify', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                analyze(self.root)
        self.assertEqual(list(self.out.iterdir()), [])
        # Recovery is a clean full restart; no partial checkpoint is trusted.
        resumed = analyze(self.root)
        self.assertEqual(resumed['status'], 'COMPLETE')
        self.assertEqual(resumed['records'], 1)

    def test_directory_symlink_marks_partial_without_following(self):
        (self.root / 'sh').symlink_to(self.out, target_is_directory=True)
        report = analyze(self.root)
        self.assertFalse(report['complete'])
        self.assertEqual(report['file_classes']['directory_symlink'], 1)
        self.assertEqual(report['records'], 0)

    def test_directory_replaced_by_symlink_after_discovery_is_not_followed(self):
        import shutil
        from unittest.mock import patch
        market = self.root / 'sh'
        lday = market / 'lday'
        lday.mkdir(parents=True)
        (lday / 'sh000001.day').write_bytes(DAY.pack(20200102, 1, 2, 1, 2, 1., 1, 7))
        external = self.out / 'external'
        external.mkdir()
        (external / 'lday').mkdir()
        (external / 'lday' / 'sh000001.day').write_bytes(DAY.pack(20200102, 8, 9, 8, 9, 1., 1, 9))
        original_open = __import__('pfrt.datasets.day_anomaly', fromlist=['_open_relative'])._open_relative
        swapped = [False]
        def race(root_fd, relative):
            if not swapped[0]:
                shutil.move(str(market), str(self.root / 'sh-saved'))
                market.symlink_to(external, target_is_directory=True)
                swapped[0] = True
            return original_open(root_fd, relative)
        with patch('pfrt.datasets.day_anomaly._open_relative', side_effect=race):
            report = analyze(self.root)
        self.assertEqual(report['files'][0]['file_status'], 'FAILED')
        self.assertEqual(report['records'], 0)
        self.assertFalse(report['complete'])

    def test_report_source_and_repository_paths_rejected(self):
        report = analyze(self.root)
        with self.assertRaises(ValueError):
            save_report(report, self.root / 'report.json', self.root)
        with self.assertRaises(ValueError):
            save_report(report, Path(__file__).resolve().parent / 'report.json', self.root)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_zero_run_file_boundaries_do_not_merge(self):
        zero = DAY.pack(20240229, 0, 0, 0, 0, 0., 0, 0)
        self.file('sh000001.day', zero * 2)
        self.file('sz000001.day', zero * 3)
        r = analyze(self.root)
        self.assertEqual(sorted(f['zero_activity']['run_summaries']['zero_volume_zero_ohlc']['longest'] for f in r['files']), [2, 3])
        self.assertEqual(sum(f['zero_activity']['run_summaries']['zero_volume_zero_ohlc']['count'] for f in r['files']), 2)
        self.assertEqual(r['zero_volume_ohlc']['zero_volume_zero_ohlc'], 5)

    def test_zero_activity_types_and_coarse_years(self):
        rows = [
            DAY.pack(20200102, 1, 2, 1, 2, 1., 0, 0),
            DAY.pack(20200103, 0, 0, 0, 0, 1., 0, 0),
            DAY.pack(20210104, 1, 2, 1, 2, 0., 1, 0),
            DAY.pack(20210105, 1, 2, 1, 2, 1., 1, 0),
        ]
        self.file('sh000001.day', b''.join(rows))
        report = analyze(self.root)
        item = report['files'][0]['zero_activity']
        self.assertEqual(item['records'], 3)
        self.assertEqual(item['run_summaries']['zero_volume_nonzero_ohlc']['longest'], 1)
        self.assertEqual(item['run_summaries']['zero_volume_zero_ohlc']['records'], 1)
        self.assertEqual(item['run_summaries']['zero_amount']['records'], 1)
        self.assertEqual(report['zero_activity_by_year'], {'2020': 2, '2021': 1})
        serialized = json.dumps(report)
        self.assertNotIn('20200102', serialized)

    def test_tail_values_not_emitted_and_frequency_memory_is_bounded(self):
        rows = [DAY.pack(20200102, 1, 2, 1, 2, 1., 1, i % 1000) for i in range(10000)]
        self.file('sh000001.day', b''.join(rows))
        summary = analyze(self.root)['files'][0]['tail_summary']
        self.assertEqual(sum(summary['histogram_256_uint32_bins']), 10000)
        self.assertEqual(summary['negative'], 0)
        self.assertLessEqual(len(summary['heavy_hitter_lower_count_buckets']), 64)
        self.assertTrue(summary['heavy_hitter_lower_count_buckets'])
        self.assertNotIn('raw_value', json.dumps(summary))
        self.assertNotIn('minimum', summary)
        self.assertNotIn('maximum', summary)

    def test_record_counts_and_quarantine_invariant(self):
        valid = DAY.pack(20200102, 1, 2, 1, 2, 1., 1, 0)
        anomaly = DAY.pack(20200103, 0, 2, 1, 2, 1., 1, 0)
        self.file('sh000001.day', valid + anomaly)
        self.file('sz000001.day', b'')
        report = analyze(self.root)
        good = next(row for row in report['files'] if row['file_status'] == 'SUCCEEDED')
        empty = next(row for row in report['files'] if row['file_status'] == 'EMPTY')
        self.assertEqual((good['records_seen'], good['records_valid'], good['records_anomalous'], good['records_rejected']), (2, 1, 1, 0))
        self.assertEqual((empty['records_seen'], empty['records_rejected']), (0, 0))
        self.assertEqual(report['scan_accounting']['files_seen'], 2)
        self.assertEqual(report['records'], report['records_valid'] + report['records_anomalous'])
        self.assertEqual(report['label_hits']['zero_price'], 1)

    def test_truncated_and_header_like_files_are_not_misidentified(self):
        self.file('sh000001.day', b'X' * (DAY.size + 1))
        self.file('sz000001.day', b'TDXHEADER' + b'X' * (DAY.size - len(b'TDXHEADER')))
        report = analyze(self.root)
        self.assertEqual(report['file_classes']['unaligned'], 1)
        self.assertEqual(report['file_classes']['succeeded'], 1)
        self.assertEqual(report['format_candidates'], {'aligned_candidate_layout': 1, 'unaligned_or_truncated_unknown': 1})
        self.assertEqual(report['header_status'], 'NOT_INFERRED_NO_HEADER_CONTRACT')

    def test_inode_replacement_isolated(self):
        from unittest.mock import patch
        import pfrt.datasets.day_anomaly as module
        path = self.file('sh000001.day', DAY.pack(20200102, 1, 2, 1, 2, 1., 1, 7))
        original_fstat = os.fstat
        calls = [0]
        def replace_identity(target, *args, **kwargs):
            st = original_fstat(target, *args, **kwargs)
            calls[0] += 1
            if calls[0] == 2:
                from types import SimpleNamespace
                return SimpleNamespace(st_dev=st.st_dev, st_ino=st.st_ino + 1, st_size=st.st_size, st_mtime_ns=st.st_mtime_ns)
            return st
        with patch.object(module.os, 'fstat', side_effect=replace_identity):
            report = analyze(self.root)
        self.assertEqual(report['files'][0]['file_status'], 'CHANGED')
        self.assertEqual(report['records'], 0)
        self.assertEqual(report['files'][0]['tail_summary']['histogram_256_uint32_bins'], [0] * 256)

    def test_nonregular_fifo_is_rejected_without_blocking(self):
        if not hasattr(os, 'mkfifo'):
            self.skipTest('mkfifo unavailable')
        os.mkfifo(self.root / 'sh000001.day')
        report = analyze(self.root)
        self.assertEqual(report['file_classes']['rejected'], 1)
        self.assertEqual(report['file_totals']['skipped'], 1)

    def test_cli_writes_partial_report_and_returns_nonzero(self):
        from unittest.mock import patch
        self.file('sh000001.day', b'bad')
        output = self.out / 'partial.json'
        with patch.object(sys, 'argv', ['day_anomaly', str(self.root), '--output', str(output), '--format', 'json', '--scope', 'all']):
            from pfrt.datasets.day_anomaly import main
            self.assertEqual(main(), 2)
        payload = json.loads(output.read_text())
        self.assertEqual(payload['status'], 'PARTIAL')
        self.assertEqual(os.stat(output).st_mode & 0o777, 0o600)

    def test_interrupted_report_write_removes_partial_target(self):
        from unittest.mock import patch
        import pfrt.datasets.day_audit as audit
        target = self.out / 'interrupted.json'
        with patch.object(audit.json, 'dumps', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                save_report(analyze(self.root), target, self.root)
        self.assertFalse(target.exists())
        self.assertEqual(list(self.out.iterdir()), [])

    def test_standard_model_rejects_negative_price_without_binary_encoding(self):
        from decimal import Decimal
        from pfrt.datasets.standard_model import DailyBar, DataProvenance, Unit
        provenance = DataProvenance('SYN_A', 'REC_1', 'BATCH_1', 'raw-v1', 'transform-v1',
                                    '2025-01-02T09:01:00+08:00', 'raw://batch/REC_1')
        args = ('INS_A', '2025-01-02', Decimal('-1'), Decimal('2'), Decimal('1'), Decimal('1'),
                Decimal('1'), Decimal('2'), 'CNY', Unit.unknown(), Unit.unknown(), Unit.unknown(), provenance)
        with self.assertRaisesRegex(ValueError, 'BAR_RANGE'):
            DailyBar(*args)



if __name__ == '__main__':
    unittest.main()
