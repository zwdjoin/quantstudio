import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

from pfrt.datasets.day_backup import backup, preview, restore
from pfrt.datasets.day_store import DAY, ingest, sample, summary


class BackupRestore(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.source, self.db = root/'source', root/'database'
        self.source.mkdir()
        (self.source/'sh600000.day').write_bytes(DAY.pack(20240102, 100, 120, 90, 101, 101., 100, 812))
        ingest(self.source, self.db)
        self.target = root/'backup'

    def test_preview_is_read_only_then_restore_and_query(self):
        before = summary(self.db)
        result = preview(self.db, self.target)
        self.assertEqual(result['latest'], before)
        self.assertFalse(self.target.exists())
        backup(self.db, self.target)
        self.assertEqual(summary(self.db), before)
        restored = self.target.parent/'restored'
        restore(self.target, restored)
        self.assertEqual(summary(restored), before)
        self.assertEqual(sample(restored, before['version'], 'sh600000'),
                         sample(self.db, before['version'], 'sh600000'))
        mode = lambda path: os.stat(path, follow_symlinks=False).st_mode & 0o777
        self.assertEqual(mode(self.target/'tdx-raw'), 0o700)
        self.assertEqual(mode(self.target/'tdx-raw/catalog.sqlite'), 0o600)
        self.assertEqual(mode(restored/'tdx-raw'), 0o700)
        self.assertEqual(mode(restored/'tdx-raw/catalog.sqlite'), 0o600)
        for path in (self.target/'tdx-raw/versions').glob('*.parquet'):
            self.assertEqual(mode(path), 0o600)
        with self.assertRaisesRegex(ValueError, 'MUST_BE_NEW'):
            restore(self.target, restored)

    def test_preview_detects_damaged_partition(self):
        with sqlite3.connect(self.db/'tdx-raw/catalog.sqlite') as db:
            manifest = json.loads(db.execute('SELECT manifest FROM day_versions').fetchone()[0])
        part = next(iter(manifest['parts'].values()))
        path = self.db/'tdx-raw/versions'/f"{part['id']}.parquet"
        path.write_bytes(b'damaged')
        with self.assertRaisesRegex(ValueError, 'INTEGRITY'):
            preview(self.db, self.target)
        self.assertFalse(self.target.exists())
