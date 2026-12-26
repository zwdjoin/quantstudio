"""Experimental isolation and lifecycle tests using generated Raw observations."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from pfrt.datasets.experimental_real import ExperimentalStore, candidates, ExperimentalImportHandler
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker
from pfrt.indicators import calc

SYMBOL='sh123456'
RAW_VERSION='a'*64
IDENTITIES={SYMBOL:{'name':'Test equity','type':'A_SHARE','evidence':'test fixture'}}

def rows(n=30):
    return [dict(source_row=i,trade_date=20240101+i,open_raw=1000+i,high_raw=1010+i,
                 low_raw=990+i,close_raw=1002+i,amount_raw=float(i+1),
                 volume_raw=i+1,tail_raw=0,quality='UNCHECKED_UNITS') for i in range(n)]

class ExperimentalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.store=ExperimentalStore(self.root/'store',create=True)
        self.manifest=patch('pfrt.datasets.experimental_real.manifest_at',return_value=(None,{'hashes':{SYMBOL:'b'*64}}))
        self.read=patch('pfrt.datasets.experimental_real.read_raw_symbol',return_value=rows())
        self.manifest.start();self.read.start()
    def tearDown(self):
        self.read.stop();self.manifest.stop();self.tmp.cleanup()
    def publish(self,**kw):
        return self.store.import_raw(self.root/'raw',RAW_VERSION,IDENTITIES,**kw)['version']
    def test_versions_idempotency_and_backup(self):
        v=self.publish()
        self.assertEqual(self.publish(),v)
        self.assertEqual(len(self.store.query(v,SYMBOL)),30)
        self.assertEqual(self.store.query(v,SYMBOL)[0]['pit_status'],'UNKNOWN')
        self.assertEqual(self.store.manifest(v)['semantics']['volume'],'UNKNOWN')
        with self.assertRaisesRegex(ValueError,'VERSION_CONFLICT'):
            self.store.import_raw(self.root/'raw','c'*64,IDENTITIES,parent=v)
        w=self.store.import_raw(self.root/'raw','c'*64,IDENTITIES,parent=v,expected=v)['version']
        self.store.select(v,w)
        self.assertEqual(self.store.active(),v)
        backup=self.root/'backup.sqlite'
        self.store.backup(backup)
        restored=ExperimentalStore.restore(backup,self.root/'restored')
        self.assertEqual(restored.query(w,SYMBOL),self.store.query(w,SYMBOL))
        with self.assertRaises(FileExistsError): self.store.backup(backup)
        with self.assertRaises(FileExistsError): ExperimentalStore.restore(backup,self.root/'restored')
    def test_duplicate_invalid_and_unknown_units(self):
        r=rows(3);r[1]['trade_date']=r[0]['trade_date'];r[2]['low_raw']=2000
        accepted,rejected=candidates(r,SYMBOL)
        self.assertFalse(accepted)
        self.assertEqual(sorted(x['reason'] for x in rejected),['DUPLICATE_DATE','DUPLICATE_DATE','OHLC'])
        with self.assertRaisesRegex(ValueError,'IDENTITY_REQUIRED'):
            self.store.import_raw(self.root/'raw',RAW_VERSION,{SYMBOL:{'name':'x'}})
    def test_zero_activity_is_reported_even_when_isolated(self):
        raw=rows(3)
        raw[1].update(volume_raw=0,amount_raw=0.0,quality='ZERO_ACTIVITY')
        with patch('pfrt.datasets.experimental_real.read_raw_symbol',return_value=raw):
            version=self.publish()
        report=self.store.manifest(version)['reports'][SYMBOL]
        self.assertEqual(report['accepted'],2)
        self.assertEqual(report['zero_volume'],1)
        self.assertEqual(report['zero_volume_runs'][0]['isolated'],1)
        self.assertEqual(report['zero_volume_runs'][0]['zero_turnover'],1)
    def test_worker_and_cancel(self):
        queue=TaskQueue(self.root/'tasks.sqlite')
        handler=ExperimentalImportHandler(self.store,self.root/'raw',IDENTITIES)
        payload={'raw_version':RAW_VERSION,'symbols':[SYMBOL],'config_id':handler.config_id}
        task,created=queue.enqueue('EXPERIMENTAL_IMPORT',payload,'test1')
        self.assertTrue(created)
        self.assertFalse(queue.enqueue('EXPERIMENTAL_IMPORT',payload,'test1')[1])
        Worker(queue,{'EXPERIMENTAL_IMPORT':handler}).run_once()
        self.assertEqual(queue.get(task['task_id'])['state'],'succeeded')
        task,_=queue.enqueue('EXPERIMENTAL_IMPORT',payload,'test2')
        queue.cancel(task['task_id'])
        self.assertIsNone(Worker(queue,{'EXPERIMENTAL_IMPORT':handler}).run_once())
    def test_causal_moving_averages(self):
        closes=[float(i) for i in range(1,41)]
        for n in (5,10,20):
            values=calc('MA',closes,n)
            self.assertEqual(values[:n-1],[None]*(n-1))
            self.assertEqual(values[n-1],sum(closes[:n])/n)
            self.assertEqual(values[:25],calc('MA',closes[:25],n))
            self.assertIsNone(calc('MA',[1.0,None,3.0],3)[-1])

if __name__=='__main__':unittest.main()
