import unittest,tempfile,sys,time,asyncio
from pathlib import Path
from unittest.mock import patch
from pfrt.datasets.center import Center,Query
from pfrt.market.quotes import aggregate_quotes
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'fixtures/financial_golden'));from center_fixture import fixture
class QuoteAggregation(unittest.TestCase):
 def test_duckdb_summary_matches_independent_pit_reference(self):
  with tempfile.TemporaryDirectory() as td:
   c=Center(td);d=fixture();d['market_bar'].append(dict(d['market_bar'][0],revision=2,close='10.5',available_at='2024-01-09T00:00:00Z'));d['market_bar'][-2].update(status='SUSPENDED',open=None,high=None,low=None,close=None,volume='0',turnover='0');v=c.publish_request(d,'aggregate')
   for as_of in ['2024-01-01T00:00:00Z','2024-01-03T00:00:00Z','2024-01-10T00:00:00Z']:
    rows=c.fetch(Query(version=v,dataset='market_bar',as_of=as_of));reference={}
    for r in rows:
     x=reference.setdefault(r['instrument_id'],{'history_count':0,'latest':None});x['history_count']+=1
     if x['latest'] is None or r['trade_date']>x['latest']['trade_date']:x['latest']=r
    result=aggregate_quotes(c,v,as_of);self.assertEqual(sum(r['history_count'] for r in result),len(rows));self.assertEqual(len(result),len(reference))
    for r in result:
     self.assertEqual(r['history_count'],reference[r['instrument_id']]['history_count'])
     for key in ['close','volume','turnover','trade_date','status']:self.assertEqual(r[key],reference[r['instrument_id']]['latest'][key])
 def test_aggregate_corruption_not_hidden_by_cache(self):
  with tempfile.TemporaryDirectory() as td:
   c=Center(td);v=c.publish_request(fixture(),'integrity');aggregate_quotes(c,v,'2025-01-01T00:00:00Z');p=c.path(c.manifest(v)['files']['market_bar']['path']);p.write_bytes(b'x'*p.stat().st_size)
   with self.assertRaises(ValueError):aggregate_quotes(c,v,'2025-01-01T00:00:00Z')
# Extend the real ASGI request helper while keeping the original seven API tests unchanged.
import test_api as api_tests
TOKEN=api_tests.TOKEN;CODE=api_tests.CODE
class CloseoutAPI(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=api_tests.MarketAPI.asyncSetUp
 asyncTearDown=api_tests.MarketAPI.asyncTearDown
 request=api_tests.MarketAPI.request
 async def test_query_complete_at_exact_limit_and_refuses_overflow(self):
  q=dict(version=self.version,dataset='market_bar',as_of='2025-01-01T00:00:00Z',limit=15)
  status,body,_=await self.request('/api/v1/query',q);self.assertEqual(status,200);self.assertEqual(body['returned_count'],15);self.assertEqual(body['completeness'],'COMPLETE')
  self.assertEqual((await self.request('/api/v1/query',dict(q,limit=14)))[0],422)
 async def test_master_pagination_explicit_completeness(self):
  status,body,_=await self.request('/api/v1/master?on=2024-01-04&limit=2');self.assertEqual(status,200);self.assertEqual(body['total_count'],3);self.assertTrue(body['has_more']);self.assertEqual(body['completeness'],'PARTIAL')
  _,next_page,_=await self.request('/api/v1/master?on=2024-01-04&limit=2&offset=2');self.assertFalse(next_page['has_more']);self.assertEqual(len(next_page['rows']),1);self.assertEqual(next_page['completeness'],'PARTIAL');self.assertNotEqual(next_page['rows'][0]['instrument_id'],body['rows'][0]['instrument_id'])
 async def test_request_total_and_worker_deadlines(self):
  from pfrt.market.api import create_market_app
  import threading
  old=self.app
  for query_budget,request_budget,code in [(.02,.2,None),(5,.02,'REQUEST_DEADLINE')]:
   self.app=create_market_app(self.root/'data',self.version,self.root/('deadline-'+str(query_budget)+'.sqlite'),TOKEN,CODE,query_seconds=query_budget,request_seconds=request_budget)
   release=threading.Event();entered=threading.Event()
   def controlled_query(*args):entered.set();release.wait(2);return []
   try:
    with patch('pfrt.market.api.aggregate_quotes',side_effect=controlled_query):
     task=asyncio.create_task(self.request('/api/v1/bootstrap?as_of=2025-01-01T00:00:00Z'))
     for _ in range(100):
      if entered.is_set():break
      await asyncio.sleep(.001)
     status,body,_=await task;self.assertEqual(status,504)
     if code:self.assertEqual(body['code'],code)
   finally:release.set();await self.app.router.shutdown();self.app=old
