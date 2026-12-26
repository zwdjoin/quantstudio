"""Generated DayStore input exercises the actual Raw adapter and experimental transactions."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from pfrt.datasets.day_store import DAY, ingest
from pfrt.datasets.experimental_real import ExperimentalStore, ExperimentalImportHandler
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker

class ExperimentalIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.src=self.root/'source';self.src.mkdir()
        self.raw=self.root/'raw'
        self.identities={'sh600001':{'name':'Fixture','type':'A_SHARE','evidence':'generated test identity'}}
        self.file=self.src/'sh600001.day'
        self.file.write_bytes(b''.join(DAY.pack(20240100+i,1000,1200,900,1100,12345.5,200,7) for i in (2,3,4)))
        self.version=ingest(self.src,self.raw)['version']
        self.store=ExperimentalStore(self.root/'experimental',create=True)
    def tearDown(self): self.tmp.cleanup()
    def test_raw_reference_and_incremental(self):
        refs=[dict(symbol='sh600001',trade_date=f'2024-01-0{i}',open='10.00',high='12.00',
                   low='9.00',close='11.00',volume='200',turnover='12345.50',
                   price_divisor='100',volume_multiplier='1',amount_multiplier='1',reference_id='fixture',
                   display_decimals=dict(open=2,high=2,low=2,close=2,volume=0,turnover=2)) for i in (2,3,4)]
        evidence={'sh600001':dict(source='THS',price_view='raw',
            display_units=dict(price='CNY',volume='shares',turnover='CNY'),references=refs)}
        v=self.store.import_raw(self.raw,self.version,self.identities,evidence=evidence)['version']
        self.assertEqual(len(self.store.query(v,'sh600001')),3)
        report=self.store.manifest(v)['reports']['sh600001']['terminal_evidence']
        self.assertTrue(report['matches'])
        self.assertIn('tolerance',report['comparisons'][0]['differences']['turnover'])
        refs[0]['volume_multiplier']='100'
        with self.assertRaisesRegex(ValueError,'EVIDENCE_SCALE'):
            self.store.import_raw(self.raw,self.version,self.identities,evidence=evidence)
        with self.file.open('ab') as f:f.write(DAY.pack(20240105,1000,1200,900,1100,12345.5,200,7))
        raw2=ingest(self.src,self.raw)['version']
        w=self.store.import_raw(self.raw,raw2,self.identities,parent=v,expected=v)['version']
        self.assertEqual(len(self.store.query(v,'sh600001')),3)
        self.assertEqual(len(self.store.query(w,'sh600001')),4)
    def test_concurrent_guard_and_worker_binding(self):
        def publish(end):
            try:return self.store.import_raw(self.raw,self.version,self.identities,end=end)['version']
            except ValueError as e:return str(e)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(publish,['2024-01-03','2024-01-04']))
        self.assertEqual(results.count('VERSION_CONFLICT'),1)
        queue=TaskQueue(self.root/'tasks.sqlite')
        handler=ExperimentalImportHandler(self.store,self.raw,self.identities)
        task,_=queue.enqueue('EXPERIMENTAL_IMPORT',
            dict(raw_version=self.version,symbols=['sh600001'],config_id='wrong'),'wrong-config')
        Worker(queue,{'EXPERIMENTAL_IMPORT':handler}).run_once()
        self.assertEqual(queue.get(task['task_id'])['state'],'failed')
