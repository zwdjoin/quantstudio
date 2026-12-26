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

    def test_multiple_sources_isolation_and_inheritance(self):
        second=self.root/'second';second.mkdir()
        (second/'sz000001.day').write_bytes(DAY.pack(20240102,2000,2200,1900,2100,23456.5,300,8))
        raw2=self.root/'raw2'
        v2=ingest(second,raw2)['version']
        identity2={'name':'Second','type':'A_SHARE','evidence':'generated test identity'}
        ids={**self.identities,'sz000001':identity2,'sz000002':identity2}
        sources={'sh600001':(self.raw,self.version),'sz000001':(raw2,v2),'sz000002':(raw2,v2)}
        v=self.store.import_raw(None,None,ids,sources=sources)['version']
        m=self.store.manifest(v)
        self.assertEqual(set(m['import_failures']),{'sz000002'})
        self.assertEqual(len(m['raw_versions']),2)
        self.assertEqual(len(self.store.query(v,'sh600001')),3)
        self.assertEqual(self.store.query(v,'sz000001')[0]['close'],'21')
        w=self.store.import_raw(None,None,self.identities,parent=v,expected=v,
                                sources={'sh600001':(self.raw,self.version)})['version']
        self.assertEqual(len(self.store.manifest(w)['raw_versions']),2)
        failed=self.store.import_raw(None,None,{'sh600001':identity2,'sz000001':identity2},
                 parent=w,expected=w,sources={'sh600001':(raw2,v2),'sz000001':(raw2,v2)})['version']
        self.assertIn('sh600001',self.store.manifest(failed)['import_failures'])
        self.assertEqual(len(self.store.query(failed,'sh600001')),3)
        self.store.select(v,failed)
        self.assertEqual(self.store.active(),v)

    def test_evidence_and_admission_are_fail_closed(self):
        from pfrt.datasets.validation_evidence import matrix,assess
        from pfrt.datasets.real_validation import validate_symbol
        v=self.store.import_raw(self.raw,self.version,self.identities)['version']
        m=self.store.manifest(v)
        self.assertEqual(matrix(m)['sh600001']['open']['status'],'UNKNOWN')
        result=assess(m)
        self.assertFalse(result['standard_allowed'])
        self.assertFalse(result['strict_pit_allowed'])
        self.assertFalse(result['eligible_for_review'])
        m['reports']['sh600001']['terminal_evidence']={'comparisons':[
            {'trade_date':'2024-01-02','fields_match':{'open':True,'volume':False}}]}
        fields=matrix(m)['sh600001']
        self.assertEqual(fields['open']['status'],'PARTIALLY_VERIFIED')
        self.assertEqual(fields['volume']['status'],'CONFLICTED')
        m['imported_at']='2026-12-26T12:00:00+00:00'
        m['reports']['sh600001']['terminal_evidence']['comparisons']=[
            {'trade_date':'2024-01-02','fields_match':{'open':True}},
            {'trade_date':'2024-01-03','fields_match':{'volume':True}}]
        scoped=matrix(m)['sh600001']
        self.assertEqual(scoped['open']['sample_dates'],['2024-01-02'])
        self.assertEqual(scoped['volume']['sample_dates'],['2024-01-03'])
        self.assertIsNone(scoped['open']['evidence_date'])
        self.assertEqual(scoped['open']['recorded_at'],m['imported_at'])
        checked=validate_symbol('sh600001',{'raw_root':self.raw,'raw_version':self.version,
                                            'original_path':self.file},self.store,v)
        self.assertEqual(checked['status'],'PASS')
        class EmptyStore:
            def query(self,*args): return []
            def manifest(self,*args): return {}
        missing=validate_symbol('sh600001',{'raw_root':self.raw,'raw_version':self.version,
                                            'original_path':self.file},EmptyStore(),v)
        self.assertEqual(missing['status'],'REVIEW')

        class WrongIdentity:
            def query(inner,*args):
                rows=self.store.query(*args)
                return [dict(rows[0],symbol='wrong',trade_date='2000-01-01'),*rows[1:]]
            def manifest(inner,*args): return self.store.manifest(*args)
        wrong=validate_symbol('sh600001',{'raw_root':self.raw,'raw_version':self.version,
                                          'original_path':self.file},WrongIdentity(),v)
        self.assertIn('CANDIDATE_IDENTITY_DATE',[x['reason'] for x in wrong['mismatches']])
