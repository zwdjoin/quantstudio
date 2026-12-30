"""Synthetic-only research API behavior, isolated from the locked M1.2 test bindings."""
import unittest,tempfile,sys,json
from pathlib import Path
from pfrt.market.api import create_market_app,NATIVE
from pfrt.datasets.center import Center
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'fixtures/financial_golden'));from center_fixture import fixture
TOKEN='test-native-session-'+('n'*32);CODE='test-web-enrollment-'+('w'*32)
class ResearchAPI(unittest.IsolatedAsyncioTestCase):
 async def asyncSetUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.version=Center(self.root/'data').publish_request(fixture(),'fixture');self.app=create_market_app(self.root/'data',self.version,self.root/'prefs.sqlite',TOKEN,CODE)
 async def asyncTearDown(self):await self.app.router.shutdown();self.tmp.cleanup()
 async def request(self,path,body=None,method=None,origin=NATIVE,auth=TOKEN,host='127.0.0.1:8785',cookie='',extra_headers=None):
  from urllib.parse import urlsplit
  url=urlsplit(path);headers=[(b'host',host.encode()),(b'origin',origin.encode()),(b'content-type',next((v for k,v in (extra_headers or {}).items() if k.lower()=='content-type'),'application/json').encode())]
  if auth:headers.append((b'authorization',('Bearer '+auth).encode()))
  if cookie:headers.append((b'cookie',cookie.encode()))
  headers.extend((key.lower().encode(),value.encode()) for key,value in (extra_headers or {}).items() if key.lower()!='content-type')
  raw=body if isinstance(body,bytes) else json.dumps(body).encode() if body is not None else b'';events=[dict(type='http.request',body=raw,more_body=False)];sent=[]
  async def receive():return events.pop(0) if events else dict(type='http.disconnect')
  async def send(event):sent.append(event)
  await self.app(dict(type='http',asgi={'version':'3.0'},http_version='1.1',scheme='http',method=method or ('POST' if body is not None else 'GET'),path=url.path,raw_path=url.path.encode(),query_string=url.query.encode(),headers=headers,client=('127.0.0.1',1234),server=('127.0.0.1',8785)),receive,send)
  start=next(e for e in sent if e['type']=='http.response.start');raw=b''.join(e.get('body',b'') for e in sent if e['type']=='http.response.body');return start['status'],json.loads(raw) if raw else None,dict(start['headers'])
 async def test_versioned_pool_lifecycle_alias_and_independent_screen_reference(self):
  # Hand-authored expected rows are intentionally separate from the production Master API.
  from pfrt.datasets.center import Center
  data=fixture();data['master'][1]['listed_on']='2024-01-03';data['master'][2]['delisted_on']='2024-01-05'
  data['market_bar']=[r for r in data['market_bar'] if not (r['instrument_id']=='INS_SYN_00001' and r['trade_date']<'2024-01-03') and not (r['instrument_id']=='INS_SYN_00002' and r['trade_date']>='2024-01-05')]
  data['factors']=[r for r in data['factors'] if not (r['instrument_id']=='INS_SYN_00001' and r['trade_date']<'2024-01-03') and not (r['instrument_id']=='INS_SYN_00002' and r['trade_date']>='2024-01-05')]
  data['master'][0]['aliases']=[dict(code='OLD00000',name='合成证券0旧名',valid_from='2024-01-02',valid_to='2024-01-05'),dict(code='SYN00000',name='合成证券0',valid_from='2024-01-05',valid_to=None)]
  version=Center(self.root/'data').publish_request(data,'pool-lifecycle')
  status,j2,_=await self.request('/api/v1/pool?on=2024-01-02&version_id='+version)
  self.assertEqual(status,200);self.assertEqual([x['instrument_id'] for x in j2['rows']],['INS_SYN_00000','INS_SYN_00002']);self.assertEqual(j2['coverage'],'VERSIONED_SYNTHETIC_DATASET_ONLY')
  self.assertEqual((await self.request('/api/v1/pool?on=2024-01-03&version_id='+version))[1]['rows'][1]['instrument_id'],'INS_SYN_00001')
  _,j5,_=await self.request('/api/v1/pool?on=2024-01-05&version_id='+version)
  self.assertEqual([x['instrument_id'] for x in j5['rows']],['INS_SYN_00000','INS_SYN_00001'])
  old=await self.request('/api/v1/pool?on=2024-01-04&version_id='+version+'&search=OLD00000')
  new=await self.request('/api/v1/pool?on=2024-01-05&version_id='+version+'&search=SYN00000')
  self.assertEqual(old[1]['total_count'],1);self.assertEqual(new[1]['total_count'],1)
  body={'version':self.version,'as_of':'2025-01-01T00:00:00Z','effective_on':'2024-01-08','combine':'AND','conditions':[{'field':'close','operator':'gt','value':15},{'field':'revenue','operator':'gt','value':0}], 'sort_by':'instrument_id'}
  status,screen,_=await self.request('/api/v1/screen',body)
  # Fixture arithmetic oracle: closes are 10+i+4; revenue is 1234.125 for i=0,2 and null for i=1.
  self.assertEqual(status,200);self.assertEqual([x['instrument_id'] for x in screen['rows']],['INS_SYN_00002']);self.assertEqual(screen['rows'][0]['close'],'16');self.assertEqual(screen['rows'][0]['revenue'],'1234125');self.assertEqual(screen['financial_unit_policy'],'revenue normalized to CNY')
  status,screen,_=await self.request('/api/v1/screen',dict(body,combine='OR'))
  self.assertEqual(status,200);self.assertEqual([x['instrument_id'] for x in screen['rows']],['INS_SYN_00000','INS_SYN_00002']);self.assertEqual(screen['missing_policy'],'UNKNOWN_DOES_NOT_MATCH')
  technical=dict(body,conditions=[{'field':'sma3','operator':'gt','value':14}],sort_by='sma3')
  status,screen,_=await self.request('/api/v1/screen',technical)
  # Independent arithmetic over the last three closes gives SMA(3)=13,14,15.
  self.assertEqual(status,200);self.assertEqual([x['instrument_id'] for x in screen['rows']],['INS_SYN_00002']);self.assertEqual(screen['rows'][0]['sma3'],'15')
  self.assertEqual((await self.request('/api/v1/screen',dict(body,version='0'*32)))[0],422)
  mixed=fixture()
  for row in mixed['facts']:
   if row['instrument_id']=='INS_SYN_00000' and row['scope']=='consolidated' and row['field']=='revenue':row['value']='1234125';row['unit']='CNY'
  mixed_version=Center(self.root/'data').publish_request(mixed,'mixed-revenue-units')
  unit_screen={'version':mixed_version,'as_of':'2025-01-01T00:00:00Z','effective_on':'2024-01-08','conditions':[{'field':'revenue','operator':'gt','value':1000000}]}
  status,screen,_=await self.request('/api/v1/screen',unit_screen)
  self.assertEqual(status,200);self.assertEqual([x['instrument_id'] for x in screen['rows']],['INS_SYN_00000','INS_SYN_00002']);self.assertTrue(all(x['revenue']=='1234125' for x in screen['rows']))

 async def test_formula_assets_validate_persist_revision_and_reuse_after_restart(self):
  status,created,_=await self.request('/api/v1/formulas',{'name':'三日均线','expression':'MA(C,3)'})
  self.assertEqual(status,200);self.assertEqual(created['revision'],1)
  self.assertEqual((await self.request('/api/v1/formulas',{'name':'三日均线','expression':'MA(C,2)'}))[0],422)
  self.assertEqual((await self.request('/api/v1/formulas',{'name':'未来泄漏','expression':'BACKSET(C,3)'}))[0],422)
  status,updated,_=await self.request('/api/v1/formulas/'+created['id'],{'name':'三日均线研究','expression':'EMA(C,3)','expected_revision':1},method='PUT')
  self.assertEqual(status,200);self.assertEqual(updated['revision'],2)
  self.assertEqual((await self.request('/api/v1/formulas/'+created['id'],{'name':'冲突改写','expression':'MA(C,5)','expected_revision':1},method='PUT'))[0],409)
  rows=(await self.request('/api/v1/formulas'))[1]['formulas'];self.assertEqual(rows[0]['expression'],'EMA(C,3)')
  request={'version':self.version,'instrument_id':'INS_SYN_00000','start':'2024-01-02','end':'2024-01-08','as_of':'2025-01-01T00:00:00Z','formula':rows[0]['expression'],'formula_id':created['id'],'formula_revision':2}
  result=(await self.request('/api/v1/indicators/evaluate',request))[1]
  self.assertEqual(result['version'],self.version);self.assertEqual(result['instrument_id'],'INS_SYN_00000');self.assertEqual(result['formula_id'],created['id']);self.assertEqual(result['formula_revision'],2);self.assertEqual(result['as_of'],request['as_of']);self.assertEqual(result['start'],request['start']);self.assertEqual(result['end'],request['end']);self.assertEqual(result['price_view'],'raw');self.assertEqual(result['values'],[10.0,10.5,11.25,12.125,13.0625])
  reused=(await self.request('/api/v1/indicators/evaluate',dict(request,instrument_id='INS_SYN_00001')))[1]
  self.assertEqual(reused['instrument_id'],'INS_SYN_00001');self.assertEqual(reused['formula_id'],created['id']);self.assertEqual(reused['values'],[11.0,11.5,12.25,13.125,14.0625])
  adjusted=(await self.request('/api/v1/indicators/evaluate',dict(request,price_view='adjusted',anchor='2024-01-04')))[1]
  self.assertEqual(adjusted['price_view'],'adjusted');self.assertEqual(adjusted['anchor'],'2024-01-04');self.assertEqual(adjusted['formula_id'],created['id'])
  definition={'version':self.version,'as_of':'2025-01-01T00:00:00Z','effective_on':'2024-01-08','combine':'AND','conditions':[{'field':'close','operator':'gt','value':15},{'field':'revenue','operator':'gt','value':0}]}
  status,screen,_=await self.request('/api/v1/screens',{'name':'合成高收盘与收入','definition':definition})
  self.assertEqual(status,200);self.assertEqual(screen['definition']['conditions'],[dict(definition['conditions'][0],value='15'),dict(definition['conditions'][1],value='0')])
  self.assertEqual((await self.request('/api/v1/screens',{'name':'合成高收盘与收入','definition':definition}))[0],422)
  await self.app.router.shutdown();self.app=create_market_app(self.root/'data',self.version,self.root/'prefs.sqlite',TOKEN,CODE)
  restored=(await self.request('/api/v1/formulas'))[1]['formulas'];self.assertEqual(restored,[updated])
  self.assertEqual((await self.request('/api/v1/screens'))[1]['screens'],[screen])
  self.assertEqual((await self.request('/api/v1/screens/'+screen['id'],{'name':'编辑条件','definition':definition,'expected_revision':1},method='PUT'))[1]['revision'],2)
  self.assertEqual((await self.request('/api/v1/formulas/'+created['id'],{'expected_revision':2},method='DELETE'))[0],200)

 async def test_research_run_snapshot_replay_and_restart(self):
  definition={'version':self.version,'as_of':'2025-01-01T00:00:00Z','effective_on':'2024-01-08','combine':'AND','conditions':[{'field':'close','operator':'gt','value':'15'}],'sort_by':'instrument_id'}
  status,run,_=await self.request('/api/v1/research-runs',{'name':'合成研究快照','definition':definition})
  self.assertEqual(status,200);self.assertEqual(run['status'],'COMPLETED');self.assertLessEqual(run['started_at'],run['completed_at']);self.assertEqual(run['definition']['version'],self.version);self.assertEqual(run['result']['rows'][0]['instrument_id'],'INS_SYN_00002');self.assertEqual(run['result']['synthetic'],True)
  listing=(await self.request('/api/v1/research-runs'))[1]['runs'];self.assertEqual(len(listing),1);self.assertEqual(listing[0]['as_of'],definition['as_of']);self.assertEqual(listing[0]['license'],'project-test-only');self.assertTrue(listing[0]['synthetic'])
  self.assertEqual((await self.request('/api/v1/research-runs/'+run['id']))[1],run)
  status,replayed,_=await self.request('/api/v1/research-runs/'+run['id']+'/replay',method='POST')
  self.assertEqual(status,200);self.assertTrue(replayed['matches_original']);self.assertEqual(replayed['replay']['replay_of'],run['id']);self.assertEqual(replayed['replay']['result'],run['result'])
  first=(await self.request('/api/v1/research-runs?limit=1&offset=0'))[1];second=(await self.request('/api/v1/research-runs?limit=1&offset=1'))[1]
  self.assertEqual(first['count'],1);self.assertTrue(first['has_more']);self.assertEqual(second['count'],1);self.assertFalse(second['has_more']);self.assertNotEqual(first['runs'][0]['id'],second['runs'][0]['id'])
  await self.app.router.shutdown();self.app=create_market_app(self.root/'data',self.version,self.root/'prefs.sqlite',TOKEN,CODE)
  self.assertEqual((await self.request('/api/v1/research-runs/'+run['id']))[1],run)
  restored=(await self.request('/api/v1/research-runs'))[1]['runs'];self.assertEqual(len(restored),2);self.assertEqual({r['id'] for r in restored},{run['id'],replayed['replay']['id']})

 async def test_factor_definitions_persist_as_versions_and_validate_on_restart(self):
  first=(await self.request('/api/v1/factor-research/evaluate',{'operation':'define','arguments':{'name':'收盘偏离','expression':'close / MA(close,3)'}}))[1]
  status,saved,_=await self.request('/api/v1/factor-research/factors',{'definition':first,'expected_version':None})
  self.assertEqual(status,200);self.assertEqual(saved,first)
  changed=(await self.request('/api/v1/factor-research/evaluate',{'operation':'define','arguments':{'name':'收盘偏离','expression':'close / MA(close,5)'}}))[1]
  self.assertEqual((await self.request('/api/v1/factor-research/factors',{'definition':changed,'expected_version':None}))[0],409)
  status,updated,_=await self.request('/api/v1/factor-research/factors',{'definition':changed,'expected_version':first['version']})
  self.assertEqual(status,200);self.assertEqual(updated,changed)
  listing=(await self.request('/api/v1/factor-research/factors'))[1]['factors'];self.assertEqual(listing,[changed])
  self.assertEqual((await self.request('/api/v1/factor-research/factors/'+first['version']))[1],first)
  forged=dict(changed,fields=['volume'])
  self.assertEqual((await self.request('/api/v1/factor-research/factors',{'definition':forged,'expected_version':changed['version']}))[0],422)
  await self.app.router.shutdown();self.app=create_market_app(self.root/'data',self.version,self.root/'prefs.sqlite',TOKEN,CODE)
  self.assertEqual((await self.request('/api/v1/factor-research/factors'))[1]['factors'],[changed])

 async def test_research_run_storage_fails_closed_on_scope_and_size(self):
  from pfrt.market.configuration import ResearchRuns
  runs=ResearchRuns(self.root/'guard.sqlite');definition={'version':self.version,'as_of':'2025-01-01T00:00:00Z','effective_on':'2024-01-08'}
  unlicensed={'synthetic':False,'coverage':'VERSIONED_SYNTHETIC_DATASET_ONLY','license':'project-test-only','quality_status':'VALIDATED_SYNTHETIC'}
  with self.assertRaisesRegex(ValueError,'RESEARCH_RUN_DATA_SCOPE'):runs.create('bad',definition,unlicensed)
  oversized={'synthetic':True,'coverage':'VERSIONED_SYNTHETIC_DATASET_ONLY','license':'project-test-only','quality_status':'VALIDATED_SYNTHETIC','payload':'x'*(5*1024*1024+1)}
  with self.assertRaisesRegex(ValueError,'RESEARCH_RUN_SIZE'):runs.create('too large',definition,oversized)
  self.assertEqual(runs.list()['runs'],[])

 async def test_synthetic_daily_backtest_persists_replays_and_uses_next_open(self):
  definition={'version':self.version,'instrument_id':'INS_SYN_00001','start':'2024-01-02','end':'2024-01-08','as_of':'2025-01-01T00:00:00Z','formula':'MA(C,2)','initial_cash':'1000','quantity':10,'commission_per_fill':'1'}
  status,run,_=await self.request('/api/v1/backtest-runs',{'name':'合成日线 MA2','definition':definition})
  self.assertEqual(status,200);result=run['result']
  self.assertEqual(result['fills'][0]['signal_date'],'2024-01-03');self.assertEqual(result['fills'][0]['fill_date'],'2024-01-04')
  self.assertEqual(result['fills'][0]['price'],'13');self.assertEqual(result['fills'][0]['cash_after'],'869')
  self.assertEqual(result['equity'],'1019');self.assertEqual(result['license'],'project-test-only')
  status,audit,_=await self.request('/api/v1/backtest-runs/'+run['id']+'/ledger-audit')
  self.assertEqual(status,200);self.assertEqual(audit['status'],'PASS');self.assertEqual(audit['fills'],len(result['fills']));self.assertIn('Does not independently regenerate strategy signals',audit['limitations'][1])
  status,missing,_=await self.request('/api/v1/backtest-runs/not-found/ledger-audit')
  self.assertEqual(status,404);self.assertIn('BACKTEST_RUN_NOT_FOUND',str(missing))
  status,replay,_=await self.request('/api/v1/backtest-runs/'+run['id']+'/replay',method='POST')
  self.assertEqual(status,200);self.assertTrue(replay['matches_original']);self.assertEqual(replay['replay']['replay_of'],run['id']);self.assertEqual(replay['replay']['result'],run['result'])
  listing=(await self.request('/api/v1/backtest-runs'))[1];self.assertEqual(listing['count'],2)
  await self.app.router.shutdown();self.app=create_market_app(self.root/'data',self.version,self.root/'prefs.sqlite',TOKEN,CODE)
  restored=(await self.request('/api/v1/backtest-runs/'+run['id']))[1]
  self.assertEqual(restored,run)
  self.assertEqual((await self.request('/api/v1/backtest-runs'))[1]['count'],2)

 async def test_daily_backtest_normalizes_offset_pit_before_query_and_persistence(self):
  definition={'version':self.version,'instrument_id':'INS_SYN_00001','start':'2024-01-02','end':'2024-01-08','as_of':'2024-12-31T19:00:00-05:00','formula':'MA(C,2)','initial_cash':'1000','quantity':10,'commission_per_fill':'1'}
  status,run,_=await self.request('/api/v1/backtest-runs',{'name':'offset PIT','definition':definition})
  self.assertEqual(status,200)
  self.assertEqual(run['definition']['as_of'],definition['as_of'])
  self.assertEqual(run['result']['as_of'],'2025-01-01T00:00:00.000000+00:00')
  self.assertEqual(run['result']['equity'],'1019')

 async def test_synthetic_daily_backtest_endpoint_requires_local_auth(self):
  status,body,_=await self.request('/api/v1/backtest-runs',{'name':'unauthorized','definition':{}},auth=None)
  self.assertEqual(status,401);self.assertEqual(body['code'],'AUTH_REQUIRED')

 async def test_daily_backtest_preserves_unknown_suspension_mark_state(self):
  data=fixture()
  row=next(r for r in data['market_bar'] if r['instrument_id']=='INS_SYN_00001' and r['trade_date']=='2024-01-05')
  row.update(status='SUSPENDED',open=None,high=None,low=None,close=None,volume='0',turnover='0')
  version=Center(self.root/'data').publish_request(data,'backtest-suspended')
  definition={'version':version,'instrument_id':'INS_SYN_00001','start':'2024-01-02','end':'2024-01-08','as_of':'2025-01-01T00:00:00Z','formula':'MA(C,2)','initial_cash':'1000','quantity':10,'commission_per_fill':'1'}
  status,run,_=await self.request('/api/v1/backtest-runs',{'name':'停牌估值状态','definition':definition})
  self.assertEqual(status,200);self.assertEqual(run['status'],'COMPLETED_WITH_UNKNOWN_MARKS')
  self.assertIsNone(run['result']['equity_curve'][3]['equity'])

 async def test_daily_backtest_rejects_unmodeled_corporate_actions(self):
  definition={'version':self.version,'instrument_id':'INS_SYN_00000','start':'2024-01-02','end':'2024-01-08','as_of':'2025-01-01T00:00:00Z','formula':'MA(C,2)','initial_cash':'1000','quantity':10,'commission_per_fill':'1'}
  status,body,_=await self.request('/api/v1/backtest-runs',{'name':'未建模公司行动','definition':definition})
  self.assertEqual(status,422);self.assertEqual(body['code'],'BACKTEST_CORPORATE_ACTION_UNSUPPORTED')

 async def test_daily_backtest_rejects_missing_session_bar_coverage(self):
  data=fixture();data['market_bar']=[r for r in data['market_bar'] if not (r['instrument_id']=='INS_SYN_00001' and r['trade_date']=='2024-01-04')]
  version=Center(self.root/'data').publish_request(data,'backtest-gap')
  definition={'version':version,'instrument_id':'INS_SYN_00001','start':'2024-01-02','end':'2024-01-08','as_of':'2025-01-01T00:00:00Z','formula':'MA(C,2)','initial_cash':'1000','quantity':10,'commission_per_fill':'1'}
  status,body,_=await self.request('/api/v1/backtest-runs',{'name':'缺行情日','definition':definition})
  self.assertEqual(status,422);self.assertEqual(body['code'],'BACKTEST_BAR_COVERAGE')

 async def test_daily_backtest_rejects_instrument_not_listed_for_full_range(self):
  data=fixture();data['master'][1]['listed_on']='2024-01-03';data['market_bar']=[r for r in data['market_bar'] if not (r['instrument_id']=='INS_SYN_00001' and r['trade_date']=='2024-01-02')];data['factors']=[r for r in data['factors'] if not (r['instrument_id']=='INS_SYN_00001' and r['trade_date']=='2024-01-02')]
  version=Center(self.root/'data').publish_request(data,'backtest-not-listed')
  definition={'version':version,'instrument_id':'INS_SYN_00001','start':'2024-01-02','end':'2024-01-08','as_of':'2025-01-01T00:00:00Z','formula':'MA(C,2)','initial_cash':'1000','quantity':10,'commission_per_fill':'1'}
  status,body,_=await self.request('/api/v1/backtest-runs',{'name':'范围外标的','definition':definition})
  self.assertEqual(status,422);self.assertEqual(body['code'],'BACKTEST_INSTRUMENT_SCOPE')
