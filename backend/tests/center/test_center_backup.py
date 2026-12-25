import tempfile
import unittest
import json
from pathlib import Path

from pfrt.datasets.center_backup import LocalBackupHandler
from pfrt.datasets.day_store import DAY, ingest, summary
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker


class BackupRecoveryTests(unittest.TestCase):
    def test_activation_switches_reference_without_rewriting_versions(self):
        from pfrt.datasets.update_handler import LocalActivationHandler
        from pfrt.datasets.day_store import manifest_at
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source';source.mkdir();file=source/'sh600000.day'
            file.write_bytes(DAY.pack(20240102,100,120,90,110,110.,100,0))
            store=root/'store';first=ingest(source,store)['version']
            file.write_bytes(DAY.pack(20240103,110,130,100,120,120.,200,0))
            second=ingest(source,store)['version']
            queue=TaskQueue(root/'tasks.sqlite');task,_=queue.enqueue('LOCAL_ACTIVATE',{'version':first,'expected_active_version':second},'activate')
            Worker(queue,{'LOCAL_ACTIVATE':LocalActivationHandler(store,lambda:None)}).run_once()
            self.assertEqual(queue.get(task['task_id'])['state'],'succeeded')
            self.assertEqual(summary(store)['version'],first)
            self.assertEqual(manifest_at(store,second)[1]['summary']['version'],second)
            stale,_=queue.enqueue('LOCAL_ACTIVATE',{'version':second,'expected_active_version':second},'stale')
            Worker(queue,{'LOCAL_ACTIVATE':LocalActivationHandler(store,lambda:None)}).run_once()
            failed=queue.get(stale['task_id'])
            self.assertEqual((failed['state'],failed['error_code'],failed['attempts']),('failed','ACTIVE_VERSION_CONFLICT',1))
            self.assertIsNone(queue.claim())
            self.assertEqual(summary(store)['version'],first)

    def test_raw_grant_requires_boolean_true(self):
        from pfrt.datasets.local_source_policy import registry_for, require_raw
        from pfrt.datasets.provider import Authorization
        for value in ('false', 'true', None, 1):
            with self.subTest(value=value):
                grant=Authorization('tdx-local','project-test-only',('tdx-raw-day',),verified=True,
                                    synthetic=True,raw_retention_allowed=value)
                with self.assertRaises(PermissionError):require_raw(registry_for(grant))

    def test_cli_rejects_synthetic_authorization(self):
        from pfrt.datasets.local_source_policy import load_registry
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'grant.json'
            path.write_text(json.dumps(dict(provider_id='tdx-local',license_id='project-test-only',
                datasets=['tdx-raw-day'],verified=True,synthetic=True,raw_retention_allowed=True)))
            with self.assertRaisesRegex(PermissionError,'SYNTHETIC_GRANT_NOT_ALLOWED'):
                load_registry(path)

    def test_retry_after_empty_destination_and_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source';source.mkdir()
            (source/'sh600000.day').write_bytes(DAY.pack(20240102,100,120,90,110,110.,100,0))
            store=root/'store';version=ingest(source,store)['version']
            queue=TaskQueue(root/'tasks.sqlite')
            task,_=queue.enqueue('LOCAL_BACKUP',{},'backup')
            destination=root/'backups'/task['task_id'];destination.mkdir(parents=True)
            (destination/'.tdx-backup-interrupted').mkdir()
            Worker(queue,{'LOCAL_BACKUP':LocalBackupHandler(store,root/'backups')}).run_once()
            self.assertEqual(queue.get(task['task_id'])['state'],'succeeded')
            self.assertEqual(summary(destination)['version'],version)

    def test_unexpected_destination_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);queue=TaskQueue(root/'tasks.sqlite')
            task,_=queue.enqueue('LOCAL_BACKUP',{},'conflict')
            destination=root/'backups'/task['task_id'];destination.mkdir(parents=True)
            (destination/'unexpected').write_text('keep')
            Worker(queue,{'LOCAL_BACKUP':LocalBackupHandler(root/'store',root/'backups')}).run_once()
            self.assertNotEqual(queue.get(task['task_id'])['state'],'succeeded')
            self.assertEqual((destination/'unexpected').read_text(),'keep')
