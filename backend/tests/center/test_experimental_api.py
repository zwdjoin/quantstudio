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
        self.app=api.create_market_app(root/'data',api.Center(root/'data').publish_request(api.fixture(),'baseline'),
            root/'prefs.sqlite',api.TOKEN,api.CODE,experimental_real_root=root/'experimental')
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
