from pathlib import Path
import sqlite3
import tempfile
import unittest
import threading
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

    def test_second_writer_is_rejected_while_lock_held(self):
        import fcntl
        from pfrt.datasets.day_store import ingest
        path=self.dest/'tdx-raw/writer.lock'
        with path.open('a+b') as stream:
            fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaisesRegex(RuntimeError,'BUSY'):
                ingest(self.src,self.dest)

    def test_copied_partition_tampering_is_rejected(self):
        catalog = self.dest/'tdx-raw/catalog.sqlite'
        with sqlite3.connect(catalog) as db:
            version, manifest = db.execute('SELECT version,manifest FROM day_versions').fetchone()
        import json
        item = json.loads(manifest)
        partition = next(iter(item['parts'].values()))
        path = self.dest/'tdx-raw/versions'/f"{partition['id']}.parquet"
        with path.open('ab') as stream:
            stream.write(b'bad')
        with self.assertRaisesRegex(ValueError, 'INTEGRITY'):
            sample(self.dest, version, 'sh600000')
        self.assertTrue(self.file.exists())
