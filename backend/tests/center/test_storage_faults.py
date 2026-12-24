"""Destructive fault injection is confined to synthetic temporary stores."""
from contextlib import contextmanager
import errno
import subprocess
import sys
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from pfrt.datasets import day_backup
from pfrt.datasets.day_store import DAY, ingest, sample, summary, storage_inventory


class StorageFaultTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        source=self.root/'source';source.mkdir()
        (source/'sh600000.day').write_bytes(DAY.pack(20240102,100,120,90,110,110.,100,0))
        self.store=self.root/'store';self.version=ingest(source,self.store)['version']
        self.backup=self.root/'backup';self.restore=self.root/'restore'

    def test_space_and_write_failures_leave_source_and_destination_intact(self):
        for failure in (OSError(errno.ENOSPC,'full'),PermissionError(errno.EACCES,'denied')):
            with self.subTest(failure=type(failure).__name__):
                with patch.object(day_backup,'_copy_referenced_parts',side_effect=failure):
                    with self.assertRaises(OSError):day_backup.backup(self.store,self.backup)
                self.assertFalse((self.backup/'tdx-raw').exists())
                self.assertFalse(list(self.backup.glob('.tdx-backup-*')))
                self.assertEqual(summary(self.store)['version'],self.version)
        with patch.object(day_backup.shutil,'disk_usage',return_value=type('Usage',(),{'free':0})()):
            with self.assertRaisesRegex(OSError,'INSUFFICIENT_DISK_SPACE'):day_backup.backup(self.store,self.backup)

    def test_restore_interruption_and_retry(self):
        day_backup.backup(self.store,self.backup)
        @contextmanager
        def interrupted():
            raise OSError(errno.EIO,'interrupted')
            yield
        with self.assertRaises(OSError):day_backup.restore(self.backup,self.restore,before_publish=interrupted)
        self.assertFalse((self.restore/'tdx-raw').exists())
        self.assertFalse(list(self.restore.glob('.tdx-restore-*')))
        day_backup.restore(self.backup,self.restore)
        self.assertEqual(sample(self.restore,self.version,'sh600000'),sample(self.store,self.version,'sh600000'))
        with self.assertRaises(ValueError):day_backup.restore(self.backup,self.restore)

    def test_destination_race_never_replaces_existing_directory(self):
        @contextmanager
        def competitor():
            dest=self.backup/'tdx-raw'
            dest.mkdir()
            (dest/'keep').write_text('existing')
            yield
        with self.assertRaises(OSError):day_backup.backup(self.store,self.backup,before_publish=competitor)
        self.assertEqual((self.backup/'tdx-raw/keep').read_text(),'existing')
        self.assertEqual(summary(self.store)['version'],self.version)

    def test_corrupt_partition_and_invalid_sqlite_reference_are_rejected(self):
        day_backup.backup(self.store,self.backup)
        part=next((self.backup/'tdx-raw/versions').glob('*.parquet'))
        part.write_bytes(b'corrupt')
        with self.assertRaises(ValueError):day_backup.restore(self.backup,self.restore)
        self.assertFalse((self.restore/'tdx-raw').exists())
        self.assertEqual(storage_inventory(self.store)['status'],'CLEAN')
        with sqlite3.connect(self.store/'tdx-raw/catalog.sqlite') as db:
            db.execute('UPDATE day_active_version SET version=? WHERE id=1',('f'*64,))
        with self.assertRaisesRegex(ValueError,'ACTIVE_VERSION_MISSING'):day_backup.preview(self.store,self.root/'other')

    def test_sqlite_failure_during_backup_does_not_publish(self):
        original=day_backup.sqlite3.connect
        def fail_on_stage(path,*args,**kwargs):
            if 'catalog.sqlite' in str(path) and '.tdx-backup-' in str(path):
                raise sqlite3.OperationalError('injected')
            return original(path,*args,**kwargs)
        with patch.object(day_backup.sqlite3,'connect',side_effect=fail_on_stage):
            with self.assertRaises(sqlite3.OperationalError):day_backup.backup(self.store,self.backup)
        self.assertFalse((self.backup/'tdx-raw').exists())
        self.assertFalse(list(self.backup.glob('.tdx-backup-*')))

    def test_process_crash_after_partition_then_reuses_orphan(self):
        source=self.root/'source';store=self.root/'crash-store'
        code="""import os,sys
from pfrt.datasets import day_store
original=day_store.materialize
def crash(*args,**kwargs):
    original(*args,**kwargs)
    os._exit(23)
day_store.materialize=crash
day_store.ingest(sys.argv[1],sys.argv[2])
"""
        child=subprocess.run([sys.executable,'-c',code,str(source),str(store)],timeout=20)
        self.assertEqual(child.returncode,23)
        inventory=storage_inventory(store)
        self.assertEqual((inventory['orphan_parts'],inventory['automatic_deletion']),(1,False))
        recovered=ingest(source,store)
        self.assertEqual(recovered['version'],self.version)
        self.assertEqual(storage_inventory(store)['status'],'CLEAN')
        self.assertEqual(sample(store,self.version,'sh600000'),sample(self.store,self.version,'sh600000'))

    def test_process_crash_keeps_lease_until_expiration(self):
        from pfrt.market.task_queue import TaskQueue
        from pfrt.market.execution import LeaseLost
        path=self.root/'tasks.sqlite'
        queue=TaskQueue(path,lease_seconds=60)
        task,_=queue.enqueue('test',{},'crash')
        code="import os,sys; from pfrt.market.task_queue import TaskQueue; TaskQueue(sys.argv[1]).claim(); os._exit(24)"
        child=subprocess.run([sys.executable,'-c',code,str(path)],timeout=20)
        self.assertEqual(child.returncode,24)
        restarted=TaskQueue(path,lease_seconds=60)
        self.assertIsNone(restarted.claim())
        with sqlite3.connect(path) as db:
            db.execute("UPDATE tasks SET lease_until='2000-01-01T00:00:00.000000Z' WHERE task_id=?",(task['task_id'],))
        claimed=restarted.claim()
        self.assertEqual(claimed['attempts'],2)
        self.assertFalse(restarted.begin_commit(task['task_id'],1))
        with self.assertRaises(LeaseLost):
            with restarted.commit_fence(task['task_id'],1):pass

    def test_health_is_read_only_and_reports_capacity(self):
        from pfrt.datasets.storage_health import diagnose
        report=diagnose(self.store)
        self.assertEqual(report['status'],'CLEAN')
        self.assertGreater(report['capacity']['total_bytes'],0)
        self.assertFalse(report['automatic_deletion'])
        part=next((self.store/'tdx-raw/versions').glob('*.parquet'))
        part.write_bytes(b'corrupt')
        self.assertEqual(diagnose(self.store)['status'],'REVIEW_REQUIRED')

    def test_fsync_failure_and_cancellation_do_not_publish(self):
        with patch.object(day_backup.os,'fsync',side_effect=OSError(errno.EIO,'flush failed')):
            with self.assertRaises(OSError):day_backup.backup(self.store,self.backup)
        self.assertFalse((self.backup/'tdx-raw').exists())
        self.assertFalse(list(self.backup.glob('.tdx-backup-*')))
        calls=[]
        def cancel():
            calls.append(True)
            raise RuntimeError('CANCELLED')
        with self.assertRaisesRegex(RuntimeError,'CANCELLED'):
            day_backup.backup(self.store,self.backup,check=cancel)
        self.assertTrue(calls)
        self.assertFalse((self.backup/'tdx-raw').exists())

    def test_hash_check_can_cancel_before_copy(self):
        calls=[]
        def cancel():
            calls.append(True)
            raise RuntimeError('CANCELLED_DURING_HASH')
        with self.assertRaisesRegex(RuntimeError,'CANCELLED_DURING_HASH'):
            day_backup.backup(self.store,self.backup,check=cancel)
        self.assertTrue(calls)
        self.assertFalse((self.backup/'tdx-raw').exists())

    def test_health_filters_backup_tasks_before_limit(self):
        from pfrt.market.task_queue import TaskQueue
        from pfrt.datasets.storage_health import diagnose
        queue=TaskQueue(self.root/'queue.sqlite',max_pending=200)
        backup,_=queue.enqueue('LOCAL_BACKUP',{},'backup')
        for i in range(101):queue.enqueue('OTHER',{},'other-'+str(i))
        report=diagnose(self.store,queue)
        self.assertEqual([r['task_id'] for r in report['recent_backup_tasks']],[backup['task_id']])

    def test_digest_cancels_after_first_chunk(self):
        from pfrt.datasets.store import digest
        path=self.root/'large-synthetic'
        path.write_bytes(b'x'*(3*1024*1024))
        calls=[]
        def cancel():
            calls.append(True)
            if len(calls)==2:raise RuntimeError('CANCELLED_MID_HASH')
        with self.assertRaisesRegex(RuntimeError,'CANCELLED_MID_HASH'):digest(path,check=cancel)
        self.assertEqual(len(calls),2)
