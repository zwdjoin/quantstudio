from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from pfrt.datasets.day_storage import DayStorageManager
from pfrt.datasets.day_store import DAY, ingest


class DayStorageLifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.source, self.database = base/'source', base/'database'
        self.source.mkdir()
        row = DAY.pack(20240102, 100, 120, 90, 101, 101., 100, 17)
        (self.source/'sh600000.day').write_bytes(row)
        ingest(self.source, self.database)
        self.manager = DayStorageManager(self.database, grace_seconds=86400)

    def orphan_one_registered_partition(self):
        with sqlite3.connect(self.database/'tdx-raw/catalog.sqlite') as db:
            version, manifest_text = db.execute('SELECT version,manifest FROM day_versions ORDER BY rowid DESC LIMIT 1').fetchone()
            manifest = json.loads(manifest_text)
            part = next(iter(manifest['parts'].values()))
            manifest['parts'] = {}
            db.execute('UPDATE day_versions SET manifest=? WHERE version=?', (json.dumps(manifest), version))
        return part

    def test_inventory_distinguishes_referenced_orphan_unregistered_and_capacity(self):
        part = self.orphan_one_registered_partition()
        root = self.database/'tdx-raw'
        unknown = root/'versions'/('f'*64+'.parquet')
        unknown.write_bytes(b'unregistered')
        inventory = self.manager.inventory()
        by_id = {item['partition_id']: item for item in inventory['files']}
        self.assertEqual(by_id[part['id']]['state'], 'orphan')
        self.assertEqual(by_id['f'*64]['state'], 'unregistered')
        self.assertEqual(inventory['bytes'], sum(item['size_bytes'] for item in inventory['files']))
        self.assertFalse(by_id[part['id']]['referenced_versions'])

    def test_preview_does_not_delete_before_grace_then_hash_checked_audit_delete(self):
        part = self.orphan_one_registered_partition()
        path = self.database/'tdx-raw/versions'/f"{part['id']}.parquet"
        observed = datetime.now(timezone.utc)
        self.assertEqual(self.manager.preview_cleanup(now=observed), [])
        self.assertEqual(self.manager.preview_cleanup(now=observed+timedelta(seconds=86399)), [])
        plan = self.manager.preview_cleanup(now=observed+timedelta(seconds=86401))
        self.assertEqual(len(plan), 1)
        self.assertTrue(path.exists())
        result = self.manager.delete_previewed(plan[0]['token'], now=observed+timedelta(seconds=86401))
        self.assertFalse(path.exists())
        self.assertEqual(result['partition_id'] if 'partition_id' in result else result['deleted'], part['id'])
        with sqlite3.connect(self.database/'tdx-raw/catalog.sqlite') as db:
            row = db.execute('SELECT action,sha256 FROM storage_audit WHERE audit_id=?', (result['audit_id'],)).fetchone()
        self.assertEqual(row, ('deleted', part['checksum']))

    def test_old_file_mtime_does_not_skip_new_orphan_wait(self):
        part = self.orphan_one_registered_partition()
        path = self.database/'tdx-raw/versions'/f"{part['id']}.parquet"
        old = datetime.now(timezone.utc)-timedelta(days=100)
        import os
        os.utime(path, (old.timestamp(), old.timestamp()))
        now = datetime.now(timezone.utc)
        self.assertEqual(self.manager.preview_cleanup(now=now), [])
        with sqlite3.connect(self.database/'tdx-raw/catalog.sqlite') as db:
            first_seen, = db.execute('SELECT first_seen FROM orphan_observations WHERE partition_id=?', (part['id'],)).fetchone()
        self.assertGreater(datetime.fromisoformat(first_seen), old)
        self.assertEqual(self.manager.preview_cleanup(now=now+timedelta(seconds=86399)), [])

    def test_hash_change_after_preview_blocks_delete(self):
        part = self.orphan_one_registered_partition()
        path = self.database/'tdx-raw/versions'/f"{part['id']}.parquet"
        later = datetime.now(timezone.utc)
        self.assertEqual(self.manager.preview_cleanup(now=later), [])
        later += timedelta(days=2)
        plan = self.manager.preview_cleanup(now=later)
        self.assertEqual(len(plan), 1)
        with path.open('ab') as stream:
            stream.write(b'changed')
        with self.assertRaisesRegex(ValueError, 'CHANGED'):
            self.manager.delete_previewed(plan[0]['token'], now=later)
        self.assertTrue(path.exists())

    def test_reference_added_after_preview_blocks_delete(self):
        part = self.orphan_one_registered_partition()
        path = self.database/'tdx-raw/versions'/f"{part['id']}.parquet"
        later = datetime.now(timezone.utc)
        self.assertEqual(self.manager.preview_cleanup(now=later), [])
        later += timedelta(days=2)
        plan = self.manager.preview_cleanup(now=later)
        self.assertEqual(len(plan), 1)
        with sqlite3.connect(self.database/'tdx-raw/catalog.sqlite') as db:
            version, manifest_text = db.execute('SELECT version,manifest FROM day_versions LIMIT 1').fetchone()
            manifest = json.loads(manifest_text)
            manifest['parts'] = {'test': part}
            db.execute('UPDATE day_versions SET manifest=? WHERE version=?', (json.dumps(manifest), version))
        with self.assertRaisesRegex(ValueError, 'REFERENCED'):
            self.manager.delete_previewed(plan[0]['token'], now=later)
        self.assertTrue(path.exists())

    def test_referenced_partition_never_appears_in_cleanup_plan(self):
        inventory = self.manager.inventory()
        self.assertEqual(inventory['files'][0]['state'], 'referenced')
        later = datetime.now(timezone.utc)+timedelta(days=10)
        self.assertEqual(self.manager.preview_cleanup(now=later), [])

    def test_missing_versions_directory_is_reported_and_cleanup_is_noop(self):
        versions = self.database/'tdx-raw/versions'
        moved = self.database/'tdx-raw/versions.moved'
        files_before = list(versions.glob('*.parquet'))
        versions.rename(moved)
        inventory = self.manager.inventory()
        self.assertEqual(inventory, {'directory_exists': False, 'file_count': 0, 'bytes': 0, 'files': []})
        now = datetime.now(timezone.utc)+timedelta(days=30)
        self.assertEqual(self.manager.preview_cleanup(now=now), [])
        self.assertTrue(moved.is_dir())
        self.assertEqual(sorted(path.name for path in moved.glob('*.parquet')),
                         sorted(path.name for path in files_before))

    def test_reference_clears_orphan_timer(self):
        part = self.orphan_one_registered_partition()
        now = datetime.now(timezone.utc)
        self.assertEqual(self.manager.preview_cleanup(now=now), [])
        with sqlite3.connect(self.database/'tdx-raw/catalog.sqlite') as db:
            version, text = db.execute('SELECT version,manifest FROM day_versions LIMIT 1').fetchone()
            manifest = json.loads(text); manifest['parts'] = {'again': part}
            db.execute('UPDATE day_versions SET manifest=? WHERE version=?', (json.dumps(manifest), version))
        self.assertEqual(self.manager.preview_cleanup(now=now+timedelta(days=2)), [])
        with sqlite3.connect(self.database/'tdx-raw/catalog.sqlite') as db:
            self.assertEqual(db.execute('SELECT count(*) FROM orphan_observations').fetchone()[0], 0)

    def test_pending_audit_is_committed_before_unlink(self):
        part = self.orphan_one_registered_partition()
        now = datetime.now(timezone.utc)
        self.manager.preview_cleanup(now=now)
        plan = self.manager.preview_cleanup(now=now+timedelta(days=2))
        path = self.database/'tdx-raw/versions'/f"{part['id']}.parquet"
        with patch('pfrt.datasets.day_storage.os.unlink', side_effect=OSError('simulated crash')):
            with self.assertRaises(OSError):
                self.manager.delete_previewed(plan[0]['token'], now=now+timedelta(days=2))
        with sqlite3.connect(self.database/'tdx-raw/catalog.sqlite') as db:
            row = db.execute('SELECT action FROM storage_audit WHERE audit_id=?', (plan[0]['audit_id'],)).fetchone()
        self.assertEqual(row[0], 'delete_pending')
        self.assertTrue(path.exists())


if __name__ == '__main__':
    unittest.main()
