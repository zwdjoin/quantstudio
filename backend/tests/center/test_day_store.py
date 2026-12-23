import json
import os
from pathlib import Path
import sqlite3
from contextlib import nullcontext
import subprocess
import sys
import tempfile
import unittest
import threading
from unittest.mock import patch

from pfrt.datasets.day_store import DAY, _create_private_store, _record_state, import_history, ingest, sample, storage_inventory, summary
from pfrt.datasets.day_backup import backup, preview, restore


class RawDayStore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.root = root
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

    def test_import_lifecycle_is_durable_ordered_and_path_free(self):
        events = import_history(self.dest)['runs']
        self.assertEqual(len(events), 1)
        self.assertEqual([event['state'] for event in events[0]['events']],
                         ['RECEIVED', 'RECEIVED', 'PARSED', 'QUARANTINED', 'VALIDATED', 'PUBLISHED'])
        self.assertEqual(events[0]['state'], 'PUBLISHED')
        self.assertFalse(events[0]['details']['standard_dataset_published'])
        serialized = json.dumps(events)
        self.assertNotIn(str(self.src), serialized)
        self.assertEqual(storage_inventory(self.dest)['status'], 'CLEAN')

    def test_raw_store_and_parquet_permissions_are_private(self):
        root = self.dest/'tdx-raw'
        mode = lambda path: os.stat(path, follow_symlinks=False).st_mode & 0o777
        self.assertEqual(mode(root), 0o700)
        self.assertEqual(mode(root/'staging'), 0o700)
        self.assertEqual(mode(root/'versions'), 0o700)
        self.assertEqual(mode(root/'catalog.sqlite'), 0o600)
        for part in (root/'versions').glob('*.parquet'):
            self.assertEqual(mode(part), 0o600)

    def test_raw_store_skeleton_is_private_before_sqlite_creation(self):
        root = self.root/'private-skeleton'
        _create_private_store(root)
        mode = lambda path: os.stat(path, follow_symlinks=False).st_mode & 0o777
        self.assertEqual(mode(root), 0o700)
        self.assertEqual(mode(root/'staging'), 0o700)
        self.assertEqual(mode(root/'versions'), 0o700)
        self.assertEqual(mode(root/'catalog.sqlite'), 0o600)
        source = self.root/'private-source'; source.mkdir()
        (source/'sh600300.day').write_bytes(self.row)
        ingest(source, self.root/'private-dest')
        self.assertEqual(mode(self.root/'private-dest/tdx-raw/catalog.sqlite'), 0o600)

    def test_task_publication_is_idempotent(self):
        source = self.root/'single-source'; source.mkdir()
        (source/'sh600100.day').write_bytes(self.row)
        dest = self.root/'single-dest'
        first = ingest(source, dest, task_id='worker-task-1', execution_id='exec-1', generation=1, worker_id='worker-1', commit_guard=nullcontext)
        repeated = ingest(source, dest, task_id='worker-task-1', execution_id='exec-2', generation=2, worker_id='worker-2', commit_guard=nullcontext)
        self.assertEqual(first, repeated)
        history = import_history(dest)['runs']
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['execution_id'], 'exec-1')
        with sqlite3.connect(dest/'tdx-raw/catalog.sqlite') as db:
            self.assertEqual(db.execute('SELECT count(*) FROM day_versions').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT count(*) FROM task_publications').fetchone()[0], 1)

    def test_task_publish_requires_guard_and_rejects_stale_generation(self):
        source = self.root/'fenced-source'; source.mkdir()
        (source/'sh600400.day').write_bytes(self.row)
        dest = self.root/'fenced-dest'
        with self.assertRaisesRegex(ValueError, 'COMMIT_GUARD_REQUIRED'):
            ingest(source, dest, task_id='fenced-task')
        from contextlib import contextmanager
        @contextmanager
        def reject():
            raise RuntimeError('TASK_COMMIT_REJECTED')
            yield
        with self.assertRaisesRegex(RuntimeError, 'TASK_COMMIT_REJECTED'):
            ingest(source, dest, task_id='fenced-task', execution_id='stale-exec', generation=1,
                   commit_guard=reject)
        self.assertEqual(storage_inventory(dest)['versions'], 0)
        self.assertEqual(import_history(dest)['runs'][0]['state'], 'FAILED')

    def test_restart_marks_unfinished_run_recovered(self):
        source = self.root/'recover-source'; source.mkdir()
        (source/'sh600500.day').write_bytes(self.row)
        dest = self.root/'recover-dest'
        _create_private_store(dest/'tdx-raw')
        from pfrt.datasets.store import Store
        store = Store(dest/'tdx-raw')
        _record_state(store, 'dead-execution', 'dead-task', 'dead-execution', 1, 'dead-worker',
                      'RECEIVED', {'source_scan_started':True})
        result = ingest(source, dest, execution_id='restart-execution')
        self.assertEqual(result['records'], 1)
        history = {run['execution_id']:run for run in import_history(dest)['runs']}
        self.assertEqual(history['dead-execution']['state'], 'FAILED')
        self.assertEqual(history['dead-execution']['events'][-1]['details']['error_code'],
                         'WORKER_RESTART_RECOVERED')

    def test_process_death_before_publish_is_recovered_on_next_ingest(self):
        source = self.root/'crash-source'; source.mkdir()
        (source/'sh600600.day').write_bytes(self.row)
        dest = self.root/'crash-dest'
        code = ("import os,sys; from pfrt.datasets.day_store import ingest; "
                "ingest(sys.argv[1],sys.argv[2],task_id='crash-task',execution_id='crash-execution',"
                "commit_guard=lambda:os._exit(71))")
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[2]/'src'))
        child = subprocess.run([sys.executable,'-c',code,str(source),str(dest)], env=env,
                               cwd=self.root, timeout=20, check=False)
        self.assertEqual(child.returncode, 71)
        result = ingest(source, dest, execution_id='recovered-execution')
        self.assertEqual(result['records'], 1)
        runs = {run['execution_id']:run for run in import_history(dest)['runs']}
        self.assertEqual(runs['crash-execution']['state'], 'FAILED')
        self.assertEqual(runs['crash-execution']['events'][-1]['details']['error_code'],
                         'WORKER_RESTART_RECOVERED')
        self.assertEqual(storage_inventory(dest)['orphan_parts'], 0)

    def test_symlink_lock_is_rejected_by_read_paths(self):
        lock = self.dest/'tdx-raw/writer.lock'
        lock.unlink()
        target = self.root/'foreign-lock'
        target.touch()
        lock.symlink_to(target)
        with self.assertRaises(OSError):
            storage_inventory(self.dest)

    def test_unreferenced_registered_metadata_requires_review(self):
        with sqlite3.connect(self.dest/'tdx-raw/catalog.sqlite') as db:
            db.execute('INSERT INTO day_parts VALUES (?,?)', ('f'*64, '{}'))
        result = storage_inventory(self.dest)
        self.assertEqual(result['metadata_parts_without_version_reference'], 1)
        self.assertEqual(result['status'], 'REVIEW_REQUIRED')

    def test_legacy_store_without_lock_refuses_writer_migration(self):
        legacy = self.root/'legacy-dest'; legacy.mkdir()
        from pfrt.datasets.store import Store
        Store(legacy/'tdx-raw')
        with self.assertRaisesRegex(ValueError, 'LEGACY_STORE_LOCK_MIGRATION_REQUIRED'):
            ingest(self.src, legacy)

    def test_cancel_before_publish_is_recorded_and_not_published(self):
        source = self.root/'cancel-source'; source.mkdir()
        (source/'sh600200.day').write_bytes(self.row)
        dest = self.root/'cancel-dest'
        calls = {'count':0}
        def cancel_after_validation():
            calls['count'] += 1
            return calls['count'] == 3
        with self.assertRaisesRegex(RuntimeError, 'TASK_CANCELLED'):
            ingest(source, dest, execution_id='exec-cancel', cancelled=cancel_after_validation)
        history = import_history(dest)['runs']
        self.assertEqual([event['state'] for event in history[0]['events']],
                         ['RECEIVED', 'RECEIVED', 'PARSED', 'QUARANTINED', 'VALIDATED', 'CANCELLED'])
        self.assertEqual(storage_inventory(dest)['versions'], 0)

    def test_orphans_are_reported_and_excluded_from_backup_without_deletion(self):
        self.file.write_bytes(self.row*2)
        with patch('pfrt.datasets.day_store.fsync_dir', side_effect=OSError('forced partition fsync failure')):
            with self.assertRaises(OSError): ingest(self.src, self.dest)
        inventory = storage_inventory(self.dest)
        self.assertEqual(inventory['status'], 'REVIEW_REQUIRED')
        self.assertEqual(inventory['orphan_parts'], 1)
        self.assertGreater(inventory['orphan_bytes'], 0)
        self.assertFalse(inventory['automatic_deletion'])
        source_orphan_files = set((self.dest/'tdx-raw/versions').glob('*.parquet'))
        backup_root = self.root/'orphan-backup'
        preview_result = preview(self.dest, backup_root)
        self.assertFalse(backup_root.exists())
        self.assertEqual(preview_result['versions'], 1)
        backup(self.dest, backup_root)
        self.assertEqual(len(list((backup_root/'tdx-raw/versions').glob('*.parquet'))),
                         inventory['referenced_parts'])
        restored_root = self.root/'orphan-restored'
        restore(backup_root, restored_root)
        self.assertEqual(storage_inventory(restored_root)['orphan_parts'], 0)
        self.assertTrue(source_orphan_files.issubset(set((self.dest/'tdx-raw/versions').glob('*.parquet'))))
        self.assertEqual(storage_inventory(self.dest)['orphan_parts'], 1)
