"""Durable checkpoint fault injection, using real Worker and local CSV."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from pfrt.datasets.local_tabular import CsvProvider
from pfrt.datasets.provider import Authorization
from pfrt.datasets.registry import ProviderRegistry
from pfrt.datasets.provider_access import UsageEvidence,UsagePolicy
from pfrt.datasets.provider_ingestion import ProviderIngestHandler,versions
from pfrt.datasets.provider_checkpoint import checkpoint_report
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.source=self.root/'source.csv'
        self.source.write_text('instrument_id,trade_date,close\nSYN,2024-01-01,1\nSYN,2024-01-02,2\nSYN,2024-01-03,3\n')
        self.dest=self.root/'store'
        self.auth=Authorization('csv','project-test-only',('daily',),verified=True,synthetic=True,raw_retention_allowed=True)
        self.policy=UsagePolicy([UsageEvidence('csv','daily',u,'a'*64,'test','APPROVED') for u in ('read_local','retain_local')])
        self.queue=TaskQueue(self.root/'queue.sqlite')
        self.payload=dict(provider='csv',dataset='daily',frequency='1d',instruments=['SYN'],start='2024-01-01',
                          end='2024-01-03',mode='full',batch_size=1,operation_id='operation')
    def worker(self,provider):
        registry=ProviderRegistry(synthetic=True)
        registry.register(provider,capabilities={('daily','1d')},purposes={'read'})
        catalog=(registry,self.policy,{'csv':('CSV',{('daily','1d')})})
        return Worker(self.queue,{'PROVIDER_INGEST':ProviderIngestHandler(catalog,self.dest,lambda _:True)},max_attempts=1)
    def submit(self):
        task,_=self.queue.enqueue('PROVIDER_INGEST',self.payload,'provider-operation')
        return task['task_id']
    def test_timeout_resumes_from_committed_cursor(self):
        calls=[];fail=[True]
        class Flaky(CsvProvider):
            def fetch_page_cancelled(self,request,cancelled):
                calls.append(request.cursor)
                if request.cursor and fail[0]:raise TimeoutError()
                return super().fetch_page_cancelled(request,cancelled)
        worker=self.worker(Flaky(self.source,self.auth,'daily','1d'))
        ident=self.submit();worker.run_once()
        self.assertEqual(self.queue.get(ident)['state'],'failed')
        checkpoint=checkpoint_report(self.dest,'operation')
        self.assertEqual((checkpoint['sequence'],checkpoint['records']),(1,1))
        self.assertEqual(versions(self.dest)['total'],0)
        child,_=self.queue.retry(ident)
        fail[0]=False;calls.clear();worker.run_once()
        self.assertTrue(calls[0].startswith('b:'))
        self.assertEqual(self.queue.get(child['task_id'])['state'],'succeeded')
        self.assertEqual(checkpoint_report(self.dest,'operation')['state'],'COMPLETE')
        self.assertEqual(versions(self.dest)['total'],1)

    def test_failed_checkpoint_transaction_never_skips_page(self):
        from pfrt.datasets import provider_checkpoint as module
        original=module._save
        def fail_second(db,operation,state):
            if state['sequence']==2:raise OSError('simulated disk failure')
            original(db,operation,state)
        worker=self.worker(CsvProvider(self.source,self.auth,'daily','1d'))
        ident=self.submit()
        with patch.object(module,'_save',side_effect=fail_second):worker.run_once()
        self.assertEqual(self.queue.get(ident)['state'],'failed')
        self.assertEqual(checkpoint_report(self.dest,'operation')['records'],1)
        child,_=self.queue.retry(ident);worker.run_once()
        self.assertEqual(self.queue.get(child['task_id'])['result']['records'],3)
        self.assertEqual(versions(self.dest)['total'],1)

    def test_corrupt_key_index_rejected(self):
        class Flaky(CsvProvider):
            def fetch_page_cancelled(self,request,cancelled):
                if request.cursor:raise TimeoutError()
                return super().fetch_page_cancelled(request,cancelled)
        worker=self.worker(Flaky(self.source,self.auth,'daily','1d'))
        ident=self.submit();worker.run_once()
        with sqlite3.connect(self.dest/'tdx-raw'/'catalog.sqlite') as db:
            db.execute("UPDATE provider_page_keys SET row_key='corrupt'")
        child,_=self.queue.retry(ident)
        worker=self.worker(CsvProvider(self.source,self.auth,'daily','1d'));worker.run_once()
        self.assertEqual(self.queue.get(child['task_id'])['state'],'failed')
        self.assertEqual(checkpoint_report(self.dest,'operation')['sequence'],1)
        self.assertEqual(versions(self.dest)['total'],0)

    def test_cancel_keeps_checkpoint_and_explicit_resume(self):
        queue=self.queue;ident=self.submit();cancel=[True]
        class Cancel(CsvProvider):
            def fetch_page_cancelled(self,request,cancelled):
                if request.cursor and cancel[0]:queue.cancel(ident)
                return super().fetch_page_cancelled(request,cancelled)
        worker=self.worker(Cancel(self.source,self.auth,'daily','1d'))
        worker.run_once()
        self.assertEqual(queue.get(ident)['state'],'cancelled')
        self.assertEqual(checkpoint_report(self.dest,'operation')['records'],1)
        self.assertEqual(versions(self.dest)['total'],0)
        child,_=queue.retry(ident);cancel[0]=False;worker.run_once()
        self.assertEqual(queue.get(child['task_id'])['state'],'succeeded')
        self.assertEqual(queue.get(child['task_id'])['result']['records'],3)

    def test_crash_after_page_commit_before_progress(self):
        from dataclasses import replace
        from pfrt.market.execution import ExecutionContext,CancellationToken
        from pfrt.datasets.provider_ingestion import ingest
        worker=self.worker(CsvProvider(self.source,self.auth,'daily','1d'))
        ident=self.submit();task=self.queue.claim()
        def crash(_):raise SystemExit('simulated crash')
        ctx=ExecutionContext(ident,'execution',task['attempts'],'worker',
            CancellationToken(lambda:False),lambda:self.queue.lease_valid(ident,task['attempts']),crash,
            lambda:self.queue.commit_fence(ident,task['attempts']),
            lambda:self.queue.commit_fence(ident,task['attempts'],final=False))
        with self.assertRaises(SystemExit):
            ingest(self.payload,worker.handlers['PROVIDER_INGEST'].catalog,self.dest,ctx,lambda _:True)
        self.assertEqual(checkpoint_report(self.dest,'operation')['records'],1)
        with sqlite3.connect(self.queue.path) as db:
            db.execute("UPDATE tasks SET lease_until='2000-01-01T00:00:00.000000Z' WHERE task_id=?",(ident,))
        worker.run_once()
        self.assertEqual(self.queue.get(ident)['result']['records'],3)
        self.assertEqual(versions(self.dest)['total'],1)


def competing_worker(root,gate):
    root=Path(root)
    auth=Authorization('csv','project-test-only',('daily',),verified=True,synthetic=True,raw_retention_allowed=True)
    registry=ProviderRegistry(synthetic=True)
    registry.register(CsvProvider(root/'source.csv',auth,'daily','1d'),capabilities={('daily','1d')},purposes={'read'})
    policy=UsagePolicy([UsageEvidence('csv','daily',u,'a'*64,'test','APPROVED') for u in ('read_local','retain_local')])
    catalog=(registry,policy,{'csv':('CSV',{('daily','1d')})})
    worker=Worker(TaskQueue(root/'queue.sqlite'),{'PROVIDER_INGEST':ProviderIngestHandler(catalog,root/'store',lambda _:True)},max_attempts=1)
    gate.wait(timeout=20)
    worker.run_once()


def check_multiprocess(self):
    import subprocess,sys
    first=self.submit()
    second,_=self.queue.enqueue('PROVIDER_INGEST',dict(self.payload,operation_id='second'),'provider-second')
    runner=Path(__file__).with_name('checkpoint_worker_process.py')
    subprocess.run([sys.executable,str(runner),str(self.root)],check=True,timeout=60)
    states=[self.queue.get(i)['state'] for i in (first,second['task_id'])]
    self.assertEqual(states.count('succeeded'),1)
    self.assertEqual(versions(self.dest)['total'],1)


CheckpointTests.test_multiprocess_competing_workers=check_multiprocess
