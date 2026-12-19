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
 async def request(self,path,body=None,method=None,origin=NATIVE,auth=TOKEN,host='127.0.0.1:8785',cookie=''):
  from urllib.parse import urlsplit
  url=urlsplit(path);headers=[(b'host',host.encode()),(b'origin',origin.encode()),(b'content-type',b'application/json')]
  if auth:headers.append((b'authorization',('Bearer '+auth).encode()))
  if cookie:headers.append((b'cookie',cookie.encode()))
  raw=body if isinstance(body,bytes) else json.dumps(body).encode() if body is not None else b'';events=[dict(type='http.request',body=raw,more_body=False)];sent=[]
  async def receive():return events.pop(0) if events else dict(type='http.disconnect')
  async def send(event):sent.append(event)
  await self.app(dict(type='http',asgi={'version':'3.0'},http_version='1.1',scheme='http',method=method or ('POST' if body is not None else 'GET'),path=url.path,raw_path=url.path.encode(),query_string=url.query.encode(),headers=headers,client=('127.0.0.1',1234),server=('127.0.0.1',8785)),receive,send)
  start=next(e for e in sent if e['type']=='http.response.start');raw=b''.join(e.get('body',b'') for e in sent if e['type']=='http.response.body');return start['status'],json.loads(raw) if raw else None,dict(start['headers'])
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
