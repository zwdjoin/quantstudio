from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pfrt.datasets.day_store import DAY, ingest, sample, summary


class RawDayStore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.src, self.dest = root/'src', root/'db'
        self.src.mkdir()
        self.row = DAY.pack(20240102, 100, 120, 90, 101, 101., 100, 812)
        self.file = self.src/'sh600000.day'
        self.file.write_bytes(self.row)
        (self.src/'bj920001.day').write_bytes(self.row)
        self.initial = ingest(self.src, self.dest)

    def test_reuse_and_isolate(self):
        with patch('pfrt.datasets.day_store.materialize', side_effect=AssertionError):
            self.assertEqual(ingest(self.src, self.dest), self.initial)
        self.file.write_bytes(self.row*2)
        second = ingest(self.src, self.dest)
        self.assertEqual(second['quarantined'], 1)
        self.assertEqual(second, summary(self.dest))
        self.assertEqual(len(list((self.dest/'tdx-raw/versions').glob('*.parquet'))), 3)
        for version in [self.initial['version'], second['version']]:
            row, = sample(self.dest, version, 'sh600000')
            self.assertEqual(row['close_raw'], 101)

    def test_failure_preserves_old(self):
        self.file.write_bytes(self.row*2)
        with patch('pfrt.datasets.day_store.fsync_dir', side_effect=OSError):
            with self.assertRaises(OSError):
                ingest(self.src, self.dest)
        self.assertEqual(summary(self.dest), self.initial)
        self.assertEqual(ingest(self.src, self.dest)['records'], 3)
        self.file.unlink()
        with self.assertRaisesRegex(ValueError, 'REMOVAL'):
            ingest(self.src, self.dest)
