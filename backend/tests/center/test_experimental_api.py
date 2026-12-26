"""ASGI tests of the experimental read boundary, with generated observations."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import importlib.util
spec=importlib.util.spec_from_file_location('qs_market_test_helpers',Path(__file__).resolve().parents[1]/'market'/'test_api.py')
api=importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)
from pfrt.datasets.experimental_real import ExperimentalStore
spec2=importlib.util.spec_from_file_location('qs_experimental_test_helpers',Path(__file__).with_name('test_experimental_real.py'))
helpers=importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(helpers)
rows, SYMBOL, RAW_VERSION, IDENTITIES=helpers.rows, helpers.SYMBOL, helpers.RAW_VERSION, helpers.IDENTITIES

spec3=importlib.util.spec_from_file_location('qs_evidence_fixture',Path(__file__).with_name('evidence_fixture.py'))
evidence_fixture=importlib.util.module_from_spec(spec3)
spec3.loader.exec_module(evidence_fixture)

class ExperimentalAPI(unittest.IsolatedAsyncioTestCase):
    request=api.MarketAPI.request
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name)
        store=ExperimentalStore(root/'experimental',create=True)
        with patch('pfrt.datasets.experimental_real.manifest_at',return_value=(None,{'hashes':{SYMBOL:'b'*64}})), \
             patch('pfrt.datasets.experimental_real.read_raw_symbol',return_value=rows()):
            self.version=store.import_raw(root/'raw',RAW_VERSION,IDENTITIES)['version']
        self.store=store
        evidence,sources=evidence_fixture.test_rights(root/'evidence',[self.version])
        self.app=api.create_market_app(root/'data',api.Center(root/'data').publish_request(api.fixture(),'baseline'),
            root/'prefs.sqlite',api.TOKEN,api.CODE,experimental_real_root=root/'experimental',evidence_registry=evidence,source_registry=sources)
    async def asyncTearDown(self):
        await self.app.router.shutdown()
        self.tmp.cleanup()
    async def test_read_scope_and_causal_warmup(self):
        path=f'/api/v1/experimental/bars?version={self.version}&symbol={SYMBOL}&start=2024-01-20&end=2024-01-25'
        status,result,_=await self.request(path)
        self.assertEqual(status,200)
        self.assertEqual(result['scope'],'LOCAL_REAL_NON_PIT')
        self.assertEqual(len(result['rows']),6)
        self.assertAlmostEqual(result['rows'][0]['ma5'],sum((1002+i)/100 for i in range(15,20))/5)
        self.assertEqual(result['rows'][0]['source_row'],19)
        self.assertEqual(result['rows'][0]['pit_status'],'UNKNOWN')
        status,trace,_=await self.request(f'/api/v1/experimental/trace?version={self.version}&symbol={SYMBOL}&trade_date=2024-01-20')
        self.assertEqual(status,200)
        self.assertEqual(trace['raw']['source_row'],19)
        status,latest,_=await self.request(f'/api/v1/experimental/latest?version={self.version}&symbol={SYMBOL}')
        self.assertEqual(status,200)
        self.assertEqual(len(latest['rows']),1)
    async def test_auth_and_invalid(self):
        path=f'/api/v1/experimental/bars?version={self.version}&symbol={SYMBOL}'
        status,_,_=await self.request(path,auth='')
        self.assertEqual(status,401)
        status,_,_=await self.request(path+'&start=2025-01-01&end=2024-01-01')
        self.assertEqual(status,422)
        status,_,_=await self.request(path.replace(self.version,'f'*64))
        self.assertEqual(status,422)
        status,_,_=await self.request('/api/v1/experimental/versions',body={})
        self.assertIn(status,(404,405))

    async def test_evidence_center_boundary(self):
        path=f'/api/v1/experimental/evidence-center?version={self.version}&symbol={SYMBOL}'
        status,report,_=await self.request(path)
        self.assertEqual(status,200)
        self.assertFalse(report['standard_allowed'])
        self.assertFalse(report['strict_pit_allowed'])
        self.assertEqual(report['rows'][0]['levels']['LEVEL 5'],'UNKNOWN')
        self.assertEqual((await self.request(path,auth=''))[0],401)
        self.assertEqual((await self.request(path+'&market=INVALID'))[0],422)
        self.assertIn((await self.request(path,body={}))[0],(404,405))

    async def test_replay_and_preview_require_evidence(self):
        path=f'/api/v1/experimental/pit-replay?version={self.version}&as_of=2025-01-03T00:00:00Z&business_date=2025-01-02&pool_id=pool'
        self.assertEqual((await self.request(path))[0],403)
        self.assertEqual((await self.request(path,auth=''))[0],401)
        preview=f'/api/v1/experimental/standard-preview?version={self.version}&record_id=test'
        self.assertEqual((await self.request(preview))[0],403)
        self.assertEqual((await self.request(preview,auth=''))[0],401)
        compare=path.replace('/pit-replay?','/pit-replay/compare?')+'&previous_version='+self.version
        self.assertEqual((await self.request(compare))[0],403)

    async def test_unlicensed_real_data_is_denied(self):
        original=self.app
        root=Path(self.tmp.name)
        self.app=api.create_market_app(root/'data',original.state.active_version,root/'prefs.sqlite',
            api.TOKEN,api.CODE,experimental_real_root=root/'experimental')
        try:
            for endpoint in ('bars?version='+self.version+'&symbol='+SYMBOL,
                             'securities?version='+self.version,
                             'quality?version='+self.version,
                             'overview?version='+self.version):
                self.assertEqual((await self.request('/api/v1/experimental/'+endpoint))[0],403)
            status,report,_=await self.request('/api/v1/experimental/evidence-center?version='+self.version)
            self.assertEqual(status,200)
            self.assertEqual(report['license_uses']['personal_local'],'UNKNOWN')
        finally:
            await self.app.router.shutdown()
            self.app=original

    async def test_signed_research_replay_over_http(self):
        from pfrt.datasets.evidence_research import ResearchCatalog
        from pfrt.datasets.evidence_registry import Scope
        root=Path(self.tmp.name)
        base=dict(source_id='TDX_LOCAL',source_version='test-v1',revision=1,
            published_at='2025-01-01T00:00:00Z',first_available_at='2025-01-01T00:01:00Z',
            received_at='2025-01-01T00:02:00Z',ingested_at='2025-01-01T00:03:00Z',
            revised_at=None,effective_from='2025-01-01',effective_until=None,quality='VALID')
        records=[
            base|dict(record_id='identity:i',domain='IDENTITY',logical_key='i',
                payload=dict(instrument_id='i',market_id='SSE',security_type='EQUITY',
                    currency='CNY',listing_date='2020-01-01',status='ACTIVE')),
            base|dict(record_id='pool:p',domain='POOL',logical_key='p',payload=dict(pool_id='p',members=['i'])),
            base|dict(record_id='bar:i',domain='BAR',logical_key='i:2025-01-02',
                effective_from='2025-01-02',payload=dict(instrument_id='i',trade_date='2025-01-02',
                    open='10',high='12',low='9',close='11',volume='100',turnover='1100',
                    price_basis='RAW',price_unit='CNY',volume_unit='SHARES',turnover_unit='CNY'))]
        evidence,sources=evidence_fixture.test_rights(root/'replay-evidence',[self.version],
                                     operations=('personal_local','research_backtest'),records=records)
        scope=Scope('TDX_LOCAL','experimental',self.version)
        catalog=ResearchCatalog(evidence,[dict(scope=vars(scope),kind='PIT',subject=r['record_id'],
            payload=dict(replay_record=r)) for r in records])
        original=self.app
        self.app=api.create_market_app(root/'data',original.state.active_version,root/'prefs.sqlite',
            api.TOKEN,api.CODE,experimental_real_root=root/'experimental',evidence_registry=evidence,
            source_registry=sources,research_catalog=catalog)
        try:
            path=(f'/api/v1/experimental/pit-replay?version={self.version}'
                  '&as_of=2025-01-02T15:00:00Z&business_date=2025-01-02&pool_id=p')
            status,report,_=await self.request(path)
            self.assertEqual(status,200)
            self.assertEqual(report['status'],'RESEARCH_ONLY')
            self.assertEqual(report['members'],['i'])
            self.assertFalse(report['strict_pit_allowed'])
            status,comparison,_=await self.request(path.replace('/pit-replay?','/pit-replay/compare?')+
                                                   '&previous_version='+self.version)
            self.assertEqual(status,200)
            self.assertEqual(comparison['changes'],[])
        finally:
            await self.app.router.shutdown()
            self.app=original
