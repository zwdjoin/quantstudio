"""Synthetic contracts for private TDX inventory and resumable Raw batches."""
from contextlib import closing
import os
from pathlib import Path
import tempfile
import unittest

from pfrt.datasets import tdx_bulk as bulk
from pfrt.datasets.tdx import DAY


class BulkTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.source=self.root/'input';self.source.mkdir()
        self.output=self.root/'private';self.output.mkdir(mode=0o700)
        import json
        self.grant=self.root/'operator-grant.json'
        self.grant.write_text(json.dumps(dict(source_root=str(self.source),authorization=dict(
            provider_id='tdx-local',license_id='synthetic-fixture-license',datasets=['tdx-raw-day'],
            verified=True,synthetic=False,evidence_sha256='a'*64,approved_by='test-operator',
            raw_retention_allowed=True))))
        self.grant.chmod(0o600)
        self.row=DAY.pack(20240102,100,120,90,110,10.0,20,0)

    def test_inventory_resume_and_restore(self):
        for i in range(6):
            (self.source/('sh%06d.day'%(600000+i))).write_bytes(self.row)
        (self.source/'sz000001.day').write_bytes(b'bad')
        (self.source/'sz000002.day').symlink_to(self.source/'sh600000.day')
        run=bulk.inventory(self.source,self.output)
        result=bulk.summary(run)
        self.assertEqual(result['files'],{'READY':6,'UNALIGNED':1,'SYMLINK':1})
        self.assertEqual(result['records'],6)
        bulk.plan(run,2)
        with self.assertRaises(PermissionError):bulk.execute(run)
        first=bulk.execute(run,acknowledge=True,grant_path=self.grant,batch_limit=1)
        self.assertEqual(first['batches'],{'SUCCEEDED':1,'PLANNED':1})
        with self.assertRaisesRegex(ValueError,'FIRST_BATCH_VERIFICATION_REQUIRED'):
            bulk.execute(run,acknowledge=True,grant_path=self.grant)
        bulk.verify(run,grant_path=self.grant)
        final=bulk.execute(run,acknowledge=True,grant_path=self.grant)
        self.assertEqual(final['files'],{'IMPORTED':6,'UNALIGNED':1,'SYMLINK':1})
        self.assertEqual(final['versions'],2)
        self.assertEqual(bulk.execute(run,acknowledge=True,grant_path=self.grant),final)
        bulk.verify(run,grant_path=self.grant)
        bulk.verify(run,grant_path=self.grant)
        with closing(bulk.db_open(run)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM verifications WHERE state='PASS'").fetchone()[0],2)
            self.assertEqual(db.execute("SELECT count(*) FROM files WHERE status='IMPORTED' AND task_id IS NOT NULL AND version IS NOT NULL").fetchone()[0],6)
        self.assertEqual((run/'ledger.sqlite').stat().st_mode & 0o777,0o600)
        self.assertEqual((self.source/'sh600000.day').read_bytes(),self.row)

    def test_changed_source_and_lock_fail_closed(self):
        source=self.source/'sh600000.day';source.write_bytes(self.row)
        run=bulk.inventory(self.source,self.output);bulk.plan(run)
        with bulk.run_lock(run):
            with self.assertRaisesRegex(RuntimeError,'RUN_BUSY'):bulk.plan(run)
        source.write_bytes(self.row+b'x')
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):
            bulk.execute(run,acknowledge=True,grant_path=self.grant)
        self.assertEqual(bulk.summary(run)['batches'],{'FAILED':1})
        self.assertEqual(bulk.summary(run)['versions'],0)

    def test_duplicate_aliases_and_content_are_reported(self):
        (self.source/'sh600000.day').write_bytes(self.row)
        (self.source/'sh600001.day').write_bytes(self.row)
        alias=self.source/'sh'/'lday';alias.mkdir(parents=True)
        (alias/'sh600000.day').write_bytes(self.row)
        run=bulk.inventory(self.source,self.output)
        self.assertEqual(bulk.summary(run)['files'],{'DUPLICATE_ALIAS':2,'READY':1})
        self.assertEqual(bulk.summary(run)['duplicate_content_groups'],1)
        bulk.plan(run)
        with closing(bulk.db_open(run)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM files WHERE batch IS NOT NULL').fetchone()[0],1)

    def test_private_output_and_overlapping_roots(self):
        with self.assertRaisesRegex(ValueError,'OVERLAPPING_ROOTS'):
            bulk.inventory(self.source,self.source/'out')
        os.chmod(self.output,0o755)
        with self.assertRaisesRegex(ValueError,'PRIVATE_DIRECTORY_REQUIRED'):
            bulk.inventory(self.source,self.output)

    def test_linked_output_and_source_snapshot_change(self):
        (self.source/'sh600000.day').write_bytes(self.row)
        run=bulk.inventory(self.source,self.output);bulk.plan(run)
        bulk.execute(run,acknowledge=True,grant_path=self.grant)
        bulk.verify(run,grant_path=self.grant)
        (self.source/'sz000001.day').write_bytes(self.row)
        with self.assertRaisesRegex(ValueError,'SOURCE_INVENTORY_CHANGED'):bulk.verify(run,grant_path=self.grant)
        self.assertFalse(bulk.summary(run)['complete'])
        (run/'linked').symlink_to(self.source,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'UNSAFE_OUTPUT_ENTRY'):bulk.plan(run)
        with self.assertRaisesRegex(ValueError,'UNSAFE_RELATIVE_PATH'):
            with bulk.opened(self.source,Path('/outside')):pass

    def test_nonadjacent_duplicate_dates_and_rejected_name_fingerprint(self):
        later=DAY.pack(20240103,100,120,90,110,10.0,20,0)
        (self.source/'sh600000.day').write_bytes(self.row+later+self.row)
        (self.source/'unknown.day').write_bytes(b'abc')
        run=bulk.inventory(self.source,self.output)
        with closing(bulk.db_open(run)) as db:
            import json
            row=db.execute("SELECT labels FROM files WHERE status='READY'").fetchone()
            self.assertEqual(json.loads(row[0])['duplicate_date'],1)
            rejected=db.execute("SELECT sha256,records FROM files WHERE status='REJECTED_NAME'").fetchone()
            self.assertEqual(len(rejected[0]),64)
            self.assertIsNone(rejected[1])

    def test_opaque_tail_is_not_a_financial_anomaly(self):
        import json
        (self.source/'sh600000.day').write_bytes(DAY.pack(20240102,100,120,90,110,10.0,20,123))
        run=bulk.inventory(self.source,self.output)
        with closing(bulk.db_open(run)) as db:
            row=db.execute('SELECT anomalous,labels,tail FROM files').fetchone()
            self.assertEqual(row['anomalous'],0)
            self.assertNotIn('nonzero_opaque_tail',json.loads(row['labels']))
            self.assertEqual(json.loads(row['tail'])['counts']['nonzero'],1)

    def test_quality_review_is_append_only_and_requires_consent(self):
        zero=DAY.pack(20240103,100,120,90,110,0.0,0,0)
        (self.source/'sh600000.day').write_bytes(self.row+zero)
        run=bulk.inventory(self.source,self.output)
        with self.assertRaises(PermissionError):bulk.quality_review(run)
        first=bulk.quality_review(run,acknowledge=True)
        second=bulk.quality_review(run,acknowledge=True)
        self.assertNotEqual(first,second)
        result=bulk.quality_summary(run)
        self.assertEqual(result['counts']['zero_volume_nonzero_ohlc'],1)
        self.assertEqual(result['counts']['zero_amount_records'],1)
        self.assertEqual(result['zero_volume_by_year']['2024'],1)
        with closing(bulk.db_open(run)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM quality_reviews WHERE state='COMPLETE'").fetchone()[0],2)
        (self.source/'sh600000.day').write_bytes(self.row)
        with self.assertRaises(ValueError):bulk.quality_review(run,acknowledge=True)
        self.assertEqual(bulk.quality_summary(run)['state'],'FAILED')
        self.assertFalse(bulk.summary(run)['complete'])

    def test_staging_rejects_injected_file_and_link(self):
        import hashlib
        staged=self.root/'staged';staged.mkdir()
        target=staged/'sh600000.day';target.write_bytes(self.row)
        rows=[dict(symbol='sh600000',size=len(self.row),sha256=hashlib.sha256(self.row).hexdigest())]
        bulk.check_staged(staged,rows)
        extra=staged/'sz000001.day';extra.write_bytes(self.row)
        with self.assertRaisesRegex(ValueError,'STAGED_SCOPE'):bulk.check_staged(staged,rows)
        extra.unlink();target.unlink();target.symlink_to(self.root/'outside')
        with self.assertRaises(OSError):bulk.check_staged(staged,rows)

    def test_source_root_link_invalidates_previous_quality(self):
        (self.source/'sh600000.day').write_bytes(self.row)
        run=bulk.inventory(self.source,self.output)
        bulk.plan(run);bulk.execute(run,acknowledge=True,grant_path=self.grant)
        bulk.quality_review(run,acknowledge=True)
        self.assertTrue(bulk.verify(run,grant_path=self.grant)['complete'])
        moved=self.root/'moved';self.source.rename(moved)
        self.source.symlink_to(moved,target_is_directory=True)
        with self.assertRaises(ValueError):bulk.quality_review(run,acknowledge=True)
        self.assertEqual(bulk.quality_summary(run)['state'],'FAILED')
        self.assertFalse(bulk.summary(run)['complete'])

    def test_flat_windows_archive_names_preserve_source_identity(self):
        name=chr(92).join(('sh','lday','sh600000.day'))
        original=self.source/name;original.write_bytes(self.row)
        run=bulk.inventory(self.source,self.output)
        self.assertEqual(bulk.summary(run)['files'],{'READY':1})
        with closing(bulk.db_open(run)) as db:
            self.assertEqual(db.execute('SELECT relative FROM files').fetchone()[0],name)
        bulk.plan(run)
        result=bulk.execute(run,acknowledge=True,grant_path=self.grant)
        self.assertEqual(result['files'],{'IMPORTED':1})
        bulk.quality_review(run,acknowledge=True)
        self.assertTrue(bulk.verify(run,grant_path=self.grant)['complete'])
        self.assertEqual(original.read_bytes(),self.row)

    def test_execution_requires_private_scoped_operator_grant(self):
        import json
        (self.source/'sh600000.day').write_bytes(self.row)
        run=bulk.inventory(self.source,self.output);bulk.plan(run)
        with self.assertRaises(PermissionError):
            bulk.execute(run,acknowledge=True)
        self.grant.chmod(0o644)
        with self.assertRaises(PermissionError):
            bulk.execute(run,acknowledge=True,grant_path=self.grant)
        self.grant.chmod(0o600)
        config=json.loads(self.grant.read_text())
        config['source_root']=str(self.root/'other')
        self.grant.write_text(json.dumps(config))
        with self.assertRaisesRegex(PermissionError,'LOCAL_SOURCE_SCOPE'):
            bulk.execute(run,acknowledge=True,grant_path=self.grant)
        config['source_root']=str(self.source)
        config['authorization']['raw_retention_allowed']=False
        self.grant.write_text(json.dumps(config))
        with self.assertRaises(PermissionError):
            bulk.execute(run,acknowledge=True,grant_path=self.grant)
        self.assertEqual(bulk.summary(run)['versions'],0)

    def test_failed_source_recheck_cannot_unlock_later_batches(self):
        for i in range(6):
            (self.source/('sh%06d.day'%(600000+i))).write_bytes(self.row)
        run=bulk.inventory(self.source,self.output);bulk.plan(run,2)
        bulk.execute(run,acknowledge=True,grant_path=self.grant,batch_limit=1)
        (self.source/'sz000001.day').write_bytes(self.row)
        with self.assertRaisesRegex(ValueError,'SOURCE_INVENTORY_CHANGED'):
            bulk.verify(run,grant_path=self.grant)
        with self.assertRaisesRegex(ValueError,'FIRST_BATCH_VERIFICATION_REQUIRED'):
            bulk.execute(run,acknowledge=True,grant_path=self.grant)

    def test_backup_requires_current_scoped_grant(self):
        import json
        (self.source/'sh600000.day').write_bytes(self.row)
        run=bulk.inventory(self.source,self.output);bulk.plan(run)
        bulk.execute(run,acknowledge=True,grant_path=self.grant)
        with self.assertRaises(PermissionError):bulk.verify(run)
        config=json.loads(self.grant.read_text())
        config['authorization']['expires_at']='2000-01-01T00:00:00+00:00'
        self.grant.write_text(json.dumps(config))
        with self.assertRaises(PermissionError):bulk.verify(run,grant_path=self.grant)
        self.assertFalse((run/'batch-000000'/'backup').exists())

    def test_failed_staging_removes_only_its_temporary_copy(self):
        from unittest.mock import patch
        (self.source/'sh600000.day').write_bytes(self.row)
        run=bulk.inventory(self.source,self.output);bulk.plan(run)
        def interrupted(source,relative,target,*args):
            target.write_bytes(b'partial')
            raise OSError('interrupted')
        with patch.object(bulk,'copy_checked',side_effect=interrupted):
            with self.assertRaises(OSError):
                bulk.execute(run,acknowledge=True,grant_path=self.grant)
        self.assertEqual(list((run/'batch-000000').glob('.copy-*')),[])
        self.assertEqual((self.source/'sh600000.day').read_bytes(),self.row)
        self.assertEqual(bulk.summary(run)['versions'],0)
