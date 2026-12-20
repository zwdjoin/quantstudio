"""Real ASGI requests against formal service; no network or historical PoC dependencies."""
import unittest,tempfile,sys,json,asyncio
from pathlib import Path
from pfrt.market.api import create_market_app,WEB,NATIVE
from pfrt.datasets.center import Center
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'fixtures/financial_golden'));from center_fixture import fixture
TOKEN='test-native-session-'+('n'*32);CODE='test-web-enrollment-'+('w'*32)
class MarketAPI(unittest.IsolatedAsyncioTestCase):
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
 async def test_import_publish_failure_does_not_activate_partial_version(self):
  from unittest.mock import patch
  from pfrt.datasets.center import Center
  data=fixture();data['facts']=[];data['actions']=[];data['factors']=[]
  data['market_bar']=[dict(data['market_bar'][0],close='11',high='12',revision=2,available_at='2024-01-04T08:00:00Z')]
  raw=json.dumps(data,separators=(',',':')).encode();before=Center(self.root/'data').recover()
  original=Center.publish_request
  def fail_before_commit(center,payload,request_id,failpoint=None):
   if request_id.startswith('web_'):return original(center,payload,request_id,failpoint='before_rename')
   return original(center,payload,request_id,failpoint=failpoint)
  with patch.object(Center,'publish_request',fail_before_commit):
   with self.assertRaisesRegex(RuntimeError,'INJECTED_before_rename'):
    await self.request('/api/v1/imports',raw,extra_headers={'X-As-Of':'2025-01-01T00:00:00Z'})
  after=Center(self.root/'data').recover()
  self.assertEqual(set(after['committed']),set(before['committed']));self.assertEqual(self.app.state.active_version,self.version)
  request_id='web_'+__import__('hashlib').sha256(raw).hexdigest()
  self.assertEqual(Center(self.root/'data').request_status(request_id)['state'],'NOT_COMMITTED')

 async def test_native_web_authentication_boundaries(self):
  for kwargs,status in [({'auth':''},401),({'origin':WEB},401),({'origin':'http://evil.invalid'},403),({'host':'evil.invalid:8785'},403),({'origin':'null'},403)]:
   self.assertEqual((await self.request('/api/v1/preferences',**kwargs))[0],status)
  self.assertEqual((await self.request('/api/v1/preferences'))[0],200)
 async def test_one_use_cookie_pairing_and_no_credential_echo(self):
  status,body,h=await self.request('/session',{'enrollment_code':CODE},origin=WEB,auth='');self.assertEqual(status,200);cookie=h[b'set-cookie'].decode();self.assertIn('HttpOnly',cookie);self.assertIn('SameSite=strict',cookie);self.assertNotIn(CODE,json.dumps(body));self.assertEqual((await self.request('/api/v1/preferences',origin=WEB,auth='',cookie=cookie.split(';')[0]))[0],200);self.assertEqual((await self.request('/session',{'enrollment_code':CODE},origin=WEB,auth=''))[0],401)
 async def test_schema_limits_and_explicit_historical_time(self):
  self.assertEqual((await self.request('/api/v1/bootstrap'))[0],422)
  self.assertEqual((await self.request('/api/v1/bars',{}))[0],422)
  self.assertEqual((await self.request('/api/v1/preferences',b'x'*65537,method='PUT'))[0],413)
  q=dict(version=self.version,dataset='market_bar',as_of='2025-01-01T00:00:00Z',limit=10001)
  self.assertEqual((await self.request('/api/v1/query',q))[0],422)
  self.assertEqual((await self.request('/api/v1/master?on=2024-01-04&search='+('x'*81)))[0],422)
 async def test_persisted_directory_and_bar_metadata(self):
  status,body,_=await self.request('/api/v1/bootstrap?as_of=2025-01-01T00:00:00Z');self.assertEqual(status,200);self.assertEqual(len(body['instruments']),3);self.assertEqual(body['history_rows'],15);self.assertTrue(all(x['history_count']==5 for x in body['instruments']));self.assertTrue(body['synthetic'])
  q=dict(instrument_id='INS_SYN_00000',start='2024-01-02',end='2024-01-08',as_of='2025-01-01T00:00:00Z');status,raw,_=await self.request('/api/v1/bars',q);self.assertEqual(status,200);self.assertEqual(len(raw['rows']),5);status,adj,_=await self.request('/api/v1/bars',dict(q,price_view='adjusted',anchor='2024-01-04'));self.assertEqual(status,200);self.assertEqual(adj['rows'][0]['close'],'5.00000000');self.assertEqual(raw['rows'][0]['close'],'10');self.assertEqual(raw['version'],self.version)
 async def test_search_status_calendar_and_financial_queries(self):
  status,body,_=await self.request('/api/v1/master?on=2023-01-01&search=SYN00000');self.assertEqual(status,200);self.assertEqual(len(body['rows']),1);self.assertEqual(body['rows'][0]['status'],'NOT_LISTED')
  status,body,_=await self.request('/api/v1/calendar?on=2024-01-05');self.assertEqual(status,200);self.assertEqual(body['previous'],'2024-01-04');self.assertEqual(body['next'],'2024-01-08')
  for kind in ['facts','actions','factors']:
   status,body,_=await self.request('/api/v1/query',dict(version=self.version,dataset=kind,as_of='2025-01-01T00:00:00Z'));self.assertEqual(status,200);self.assertTrue(body['rows'])
 async def test_transactional_workspace_restore_and_conflict(self):
  w=dict(instrument_id='INS_SYN_00001',start='2024-01-02',end='2024-01-08',as_of='2025-01-01T00:00:00Z',groups={'长期':['INS_SYN_00001','INS_SYN_00000']})
  status,body,_=await self.request('/api/v1/preferences',dict(expected_revision=0,workspace=w),method='PUT');self.assertEqual(status,200);self.assertEqual(body['revision'],1)
  self.assertEqual((await self.request('/api/v1/preferences',dict(expected_revision=0,workspace=w),method='PUT'))[0],409)
  from pfrt.market.configuration import Preferences
  restored=Preferences(self.root/'prefs.sqlite',['INS_SYN_00000','INS_SYN_00001','INS_SYN_00002']).load();self.assertEqual(restored['workspace']['groups'],w['groups']);self.assertEqual(restored['workspace']['instrument_id'],'INS_SYN_00001')
  for extra in [dict(instrument_id='SYN00001'),dict(fields=['unknown']),dict(groups={'bad':['INS_SYN_00000']*2}),dict(as_of='2025-01-01'),dict(start='2026-01-01')]:
   self.assertEqual((await self.request('/api/v1/preferences',dict(expected_revision=1,workspace=dict(w,**extra)),method='PUT'))[0],422)
 async def test_preflight_exact_origin_no_wildcards(self):
  status,_,h=await self.request('/api/v1/preferences',method='OPTIONS',origin=WEB,auth='');self.assertIn(status,[200,405]);self.assertEqual(h[b'access-control-allow-origin'].decode(),WEB);self.assertNotEqual(h.get(b'access-control-allow-origin'),b'*')

 async def test_authenticated_synthetic_preview_pit_quarantine_and_no_write(self):
  from pfrt.datasets.center import Center
  from pfrt.market.configuration import Preferences
  data=fixture();data['facts']=[];data['actions']=[];data['factors']=[]
  revision=dict(data['market_bar'][0],close='11',high='12',revision=2,available_at='2024-01-04T08:00:00Z')
  data['market_bar'].append(revision)
  raw=json.dumps(data,separators=(',',':')).encode()
  before=Center(self.root/'data').recover()
  status,early,_=await self.request('/api/v1/preview',raw,extra_headers={'X-As-Of':'2024-01-03T00:00:00Z'})
  self.assertEqual(status,200);self.assertEqual(early['source'],'synthetic-m11');self.assertEqual(early['license'],'project-test-only');self.assertEqual(early['price_mode'],'raw');self.assertEqual(early['input_sha256'],__import__('hashlib').sha256(raw).hexdigest())
  early_row=next(x for x in early['rows'] if x['instrument_id']=='INS_SYN_00000' and x['trade_date']=='2024-01-02');self.assertEqual(early_row['close'],'10');self.assertEqual(early_row['revision'],1)
  status,late,_=await self.request('/api/v1/preview',raw,extra_headers={'X-As-Of':'2024-01-05T00:00:00Z'})
  self.assertEqual(status,200);late_row=next(x for x in late['rows'] if x['instrument_id']=='INS_SYN_00000' and x['trade_date']=='2024-01-02');self.assertEqual(late_row['close'],'11');self.assertEqual(late_row['revision'],2)
  data['market_bar'][-1]['quality']='QUARANTINED';quarantined=json.dumps(data,separators=(',',':')).encode()
  status,body,_=await self.request('/api/v1/preview',quarantined,extra_headers={'X-As-Of':'2024-01-05T00:00:00Z'})
  self.assertEqual(status,200);self.assertNotIn(('INS_SYN_00000','2024-01-02'),[(x['instrument_id'],x['trade_date']) for x in body['rows']]);self.assertEqual(body['quarantined'],[{'instrument_id':'INS_SYN_00000','trade_date':'2024-01-02','revision':2}])
  self.assertEqual(Center(self.root/'data').recover(),before);self.assertEqual(Preferences(self.root/'prefs.sqlite',data['instruments']).load()['revision'],0)

 async def test_confirmed_import_persists_new_version_and_replays_idempotently(self):
  from pfrt.datasets.center import Query
  from pfrt.datasets.center import Center
  data=fixture();data['facts']=[];data['actions']=[];data['factors']=[]
  revised=dict(data['market_bar'][0],close='11',high='12',revision=2,available_at='2024-01-04T08:00:00Z')
  data['market_bar']=[revised];raw=json.dumps(data,separators=(',',':')).encode()
  before=Center(self.root/'data').recover()
  status,preview,_=await self.request('/api/v1/preview',raw,extra_headers={'X-As-Of':'2025-01-01T00:00:00Z'})
  self.assertEqual(status,200);self.assertEqual(preview['rows'][0]['close'],'11')
  self.assertEqual(Center(self.root/'data').recover(),before)
  status,receipt,_=await self.request('/api/v1/imports',raw,extra_headers={'X-As-Of':'2025-01-01T00:00:00Z'})
  self.assertEqual(status,200);self.assertNotEqual(receipt['version'],self.version)
  self.assertEqual(receipt['active_version'],receipt['version']);self.assertEqual(receipt['source'],'synthetic-m11')
  self.assertEqual(receipt['license'],'project-test-only');self.assertEqual(receipt['quality_status'],'VALIDATED_SYNTHETIC')
  self.assertEqual(receipt['imported_rows'],1);self.assertFalse(receipt['idempotent_replay']);self.assertTrue(receipt['synthetic'])
  status,again,_=await self.request('/api/v1/imports',raw,extra_headers={'X-As-Of':'2025-01-01T00:00:00Z'})
  self.assertEqual(status,200);self.assertEqual(again['version'],receipt['version']);self.assertTrue(again['idempotent_replay'])
  self.assertEqual(set(Center(self.root/'data').recover()['committed']),set(before['committed']+[receipt['version']]));self.assertEqual(len(Center(self.root/'data').recover()['committed']),len(before['committed'])+1)
  status,bootstrap,_=await self.request('/api/v1/bootstrap?as_of=2025-01-01T00:00:00Z')
  self.assertEqual(status,200);self.assertEqual(bootstrap['version'],receipt['version'])
  self.assertEqual(next(x for x in bootstrap['instruments'] if x['instrument_id']=='INS_SYN_00000')['close'],'14')
  status,bars,_=await self.request('/api/v1/bars',dict(instrument_id='INS_SYN_00000',start='2024-01-02',end='2024-01-02',as_of='2025-01-01T00:00:00Z'))
  self.assertEqual(status,200);self.assertEqual(bars['version'],receipt['version']);self.assertEqual(bars['rows'][0]['close'],'11');self.assertEqual(bars['rows'][0]['revision'],2)
  status,versions,_=await self.request('/api/v1/versions?limit=10')
  self.assertEqual(status,200);self.assertEqual(versions['versions'][0]['version'],receipt['version']);self.assertTrue(versions['versions'][0]['synthetic'])
  status,old_bars,_=await self.request('/api/v1/bars',dict(instrument_id='INS_SYN_00000',start='2024-01-02',end='2024-01-02',as_of='2025-01-01T00:00:00Z',version=self.version))
  self.assertEqual(status,200);self.assertEqual(old_bars['version'],self.version);self.assertEqual(old_bars['rows'][0]['close'],'10');self.assertEqual(old_bars['rows'][0]['revision'],1)
  status,historical_facts,_=await self.request('/api/v1/query',dict(version=self.version,dataset='facts',as_of='2025-01-01T00:00:00Z',instruments=['INS_SYN_00000'],start='2023-12-31',end='2023-12-31',limit=100))
  self.assertEqual(status,200);self.assertEqual(historical_facts['version'],self.version);self.assertEqual(len(historical_facts['rows']),2);self.assertTrue(all(row['value']=='1234.125' for row in historical_facts['rows']))
  original=Center(self.root/'data').fetch(Query(version=self.version,dataset='market_bar',as_of='2025-01-01T00:00:00Z',instruments=['INS_SYN_00000'],start='2024-01-02',end='2024-01-02'))
  self.assertEqual(original[0]['close'],'10');self.assertEqual(original[0]['revision'],1)

 async def test_historical_api_rejects_non_authorized_snapshot(self):
  import sqlite3
  center=Center(self.root/'data');payload=fixture();payload['market_bar'].append(dict(payload['market_bar'][0],close='11',high='12',revision=2,available_at='2024-01-04T08:00:00+00:00'))
  unauthorized=center.publish_request(payload,'non-authorized-fixture')
  with sqlite3.connect(self.root/'data'/'catalog.sqlite') as catalog:
   manifest=json.loads(catalog.execute('select manifest from snapshots where id=?',(unauthorized,)).fetchone()[0]);manifest['source']='licensed-provider';manifest['license']='restricted';catalog.execute('update snapshots set manifest=? where id=?',(json.dumps(manifest,sort_keys=True),unauthorized))
  status,versions,_=await self.request('/api/v1/versions?limit=10')
  self.assertEqual(status,200);self.assertNotIn(unauthorized,[row['version'] for row in versions['versions']])
  status,body,_=await self.request('/api/v1/bars',dict(instrument_id='INS_SYN_00000',start='2024-01-02',end='2024-01-02',as_of='2025-01-01T00:00:00Z',version=unauthorized))
  self.assertEqual(status,422);self.assertEqual(body['code'],'VERSION_DATA_SCOPE');self.assertEqual(self.app.state.active_version,self.version)
  status,body,_=await self.request('/api/v1/query',dict(version=unauthorized,dataset='facts',as_of='2025-01-01T00:00:00Z'))
  self.assertEqual(status,422);self.assertEqual(body['code'],'VERSION_DATA_SCOPE')

 async def test_snapshot_locked_formula_api_returns_pit_daily_values(self):
  request=dict(version=self.version,instrument_id='INS_SYN_00000',start='2024-01-02',end='2024-01-08',as_of='2025-01-01T00:00:00Z',formula='MA(C,3)')
  status,body,_=await self.request('/api/v1/indicators/evaluate',request)
  self.assertEqual(status,200);self.assertEqual(body['version'],self.version);self.assertEqual(body['indicator_version'],'m04.2');self.assertEqual(body['numeric_mode'],'binary64-approximate')
  self.assertEqual(body['dates'],['2024-01-02','2024-01-03','2024-01-04','2024-01-05','2024-01-08'])
  self.assertEqual(body['values'],[None,None,11.0,12.0,13.0]);self.assertEqual(body['returned_count'],5);self.assertTrue(body['synthetic'])
  status,adjusted,_=await self.request('/api/v1/indicators/evaluate',dict(request,price_view='adjusted',anchor='2024-01-04'))
  self.assertEqual(status,200);self.assertEqual(adjusted['price_view'],'adjusted');self.assertEqual(adjusted['anchor'],'2024-01-04');self.assertEqual(adjusted['values'][2],7.5)
  status,error,_=await self.request('/api/v1/indicators/evaluate',dict(request,formula='REFX(C,1)'))
  self.assertEqual(status,422);self.assertEqual(error['code'],'FUTURE_FUNCTION_DETECTED:REFX')
  status,error,_=await self.request('/api/v1/indicators/evaluate',dict(request,version='0'*32))
  self.assertEqual(status,422);self.assertEqual(error['code'],'UNKNOWN_VERSION')

 async def test_import_rejects_duplicate_payload_conflict_and_quarantine(self):
  from pfrt.datasets.center import Center
  data=fixture();data['facts']=[];data['actions']=[];data['factors']=[]
  row=dict(data['market_bar'][0],close='11',high='12',revision=2,available_at='2024-01-04T08:00:00Z')
  data['market_bar']=[row];raw=json.dumps(data,separators=(',',':')).encode()
  self.assertEqual((await self.request('/api/v1/imports',raw,auth=''))[0],401)
  conflict=json.loads(raw);conflict['market_bar'][0]['close']='10.5';conflict['market_bar'][0]['high']='12.5'
  status,body,_=await self.request('/api/v1/imports',json.dumps(conflict,separators=(',',':')).encode(),extra_headers={'X-As-Of':'2025-01-01T00:00:00Z'})
  self.assertEqual(status,200)
  first_version=body['version']
  status,body,_=await self.request('/api/v1/imports',raw,extra_headers={'X-As-Of':'2025-01-01T00:00:00Z'})
  self.assertEqual(status,409);self.assertEqual(body['code'],'IMPORT_DATA_CONFLICT');self.assertEqual(self.app.state.active_version,first_version)
  quarantined=json.loads(raw);quarantined['market_bar'][0]['quality']='QUARANTINED'
  before=Center(self.root/'data').recover()
  status,body,_=await self.request('/api/v1/imports',json.dumps(quarantined,separators=(',',':')).encode(),extra_headers={'X-As-Of':'2025-01-01T00:00:00Z'})
  self.assertEqual(status,422);self.assertEqual(body['code'],'QUARANTINED_IMPORT');self.assertEqual(Center(self.root/'data').recover(),before)
  self.assertEqual((await self.request('/api/v1/imports',b'{"source":"synthetic-m11","source":"x"}',extra_headers={'X-As-Of':'2025-01-01T00:00:00Z'}))[0],422)
  self.assertEqual((await self.request('/api/v1/imports',b'x'*65537))[0],413)

 async def test_preview_bounds_format_and_authentication(self):
  data=fixture();data['facts']=[];data['actions']=[];data['factors']=[];raw=json.dumps(data).encode()
  self.assertEqual((await self.request('/api/v1/preview',raw,auth=''))[0],401)
  self.assertEqual((await self.request('/api/v1/preview',raw,origin='http://evil.invalid'))[0],403)
  self.assertEqual((await self.request('/api/v1/preview',raw,extra_headers={'X-As-Of':'2024-01-03T00:00:00Z'}))[0],200)
  self.assertEqual((await self.request('/api/v1/preview',raw,extra_headers={'X-As-Of':'bad'}))[0],422)
  self.assertEqual((await self.request('/api/v1/preview',raw,extra_headers={'X-As-Of':'2024-01-03T00:00:00Z','Content-Type':'text/plain'}))[0],415)
  self.assertEqual((await self.request('/api/v1/preview',b'x'*65537))[0],413)
  invalid=json.dumps(dict(data,facts=[{'private':'input'}])).encode()
  status,body,_=await self.request('/api/v1/preview',invalid,extra_headers={'X-As-Of':'2024-01-03T00:00:00Z'})
  self.assertEqual(status,422);self.assertEqual(body['code'],'DAILY_BARS_ONLY');self.assertNotIn('private',json.dumps(body))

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
  self.assertEqual(status,200);self.assertEqual([x['instrument_id'] for x in screen['rows']],['INS_SYN_00002']);self.assertEqual(screen['rows'][0]['close'],16.0);self.assertEqual(screen['rows'][0]['revenue'],1234.125)
  status,screen,_=await self.request('/api/v1/screen',dict(body,combine='OR'))
  self.assertEqual(status,200);self.assertEqual([x['instrument_id'] for x in screen['rows']],['INS_SYN_00000','INS_SYN_00002']);self.assertEqual(screen['missing_policy'],'UNKNOWN_DOES_NOT_MATCH')
  self.assertEqual((await self.request('/api/v1/screen',dict(body,version='0'*32)))[0],422)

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
  self.assertEqual(status,200);self.assertEqual(screen['definition']['conditions'],definition['conditions'])
  self.assertEqual((await self.request('/api/v1/screens',{'name':'合成高收盘与收入','definition':definition}))[0],422)
  await self.app.router.shutdown();self.app=create_market_app(self.root/'data',self.version,self.root/'prefs.sqlite',TOKEN,CODE)
  restored=(await self.request('/api/v1/formulas'))[1]['formulas'];self.assertEqual(restored,[updated])
  self.assertEqual((await self.request('/api/v1/screens'))[1]['screens'],[screen])
  self.assertEqual((await self.request('/api/v1/screens/'+screen['id'],{'name':'编辑条件','definition':definition,'expected_revision':1},method='PUT'))[1]['revision'],2)
  self.assertEqual((await self.request('/api/v1/formulas/'+created['id'],{'expected_revision':2},method='DELETE'))[0],200)
