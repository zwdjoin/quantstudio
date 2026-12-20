"""Authenticated read-only financial API. Only separate user preferences are writable."""
import secrets,hmac,time,threading,asyncio,re,hashlib
from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI,Request,HTTPException,Query as Parameter
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel,ConfigDict,Field
from pfrt.datasets.center import Center,Query
from pfrt.datasets.model import utc,day
from pfrt.datasets.preview import MAX_BYTES as PREVIEW_MAX_BYTES,parse_selected,preview_snapshot
from pfrt.indicators import evaluate as evaluate_formula,VERSION as INDICATOR_VERSION
from .quotes import aggregate_quotes
from .configuration import Preferences,Workspace
from .contracts import BootstrapResponse,BarsResponse,QueryResponse,MasterResponse,CalendarResponse,PreferenceResponse
WEB='http://127.0.0.1:5184';NATIVE='tauri://localhost'
class Login(BaseModel):
 model_config=ConfigDict(extra='forbid')
 enrollment_code:str=Field(min_length=32,max_length=128)
class Bars(BaseModel):
 model_config=ConfigDict(extra='forbid')
 instrument_id:str=Field(min_length=1,max_length=80)
 start:str=Field(min_length=10,max_length=10)
 end:str=Field(min_length=10,max_length=10)
 as_of:str=Field(min_length=20,max_length=40)
 price_view:str=Field(default='raw',max_length=16)
 anchor:str=''
 version:str=Field(default='',max_length=32)
class IndicatorRequest(BaseModel):
 model_config=ConfigDict(extra='forbid')
 version:str=Field(min_length=32,max_length=32,pattern=r'^[a-f0-9]{32}$')
 instrument_id:str=Field(min_length=1,max_length=80)
 start:str=Field(min_length=10,max_length=10)
 end:str=Field(min_length=10,max_length=10)
 as_of:str=Field(min_length=20,max_length=40)
 formula:str=Field(min_length=1,max_length=4096)
 price_view:str=Field(default='raw',max_length=16)
 anchor:str=Field(default='',max_length=10)
class MarketQuery(Query):
 limit:int=Field(default=10000,ge=1,le=10000,strict=True)
 instruments:list[str]=Field(default_factory=list,max_length=100)
class Save(BaseModel):
 model_config=ConfigDict(extra='forbid')
 expected_revision:int=Field(ge=0,strict=True)
 workspace:Workspace
class APIBoundary:
 def __init__(self,app,native_token,web_code,port,request_seconds=15):self.request_seconds=request_seconds;self.app=app;self.native_token=native_token;self.web_code=web_code;self.port=port;self.sessions={};self.login_used=False
 async def __call__(self,scope,receive,send):
  if scope['type']!='http':await self.app(scope,receive,send);return
  headers=dict(scope['headers']);origin=headers.get(b'origin',b'').decode();host=headers.get(b'host',b'').decode();path=scope['path']
  async def reject(code,status):await JSONResponse({'code':code},status)(scope,receive,send)
  if host!='127.0.0.1:'+str(self.port):await reject('HOST_DENIED',403);return
  if origin not in [WEB,NATIVE]:await reject('ORIGIN_DENIED',403);return
  if scope['method']=='OPTIONS':await self.app(scope,receive,send);return
  deadline=time.monotonic()+self.request_seconds
  messages=[];size=0
  while True:
   try:m=await asyncio.wait_for(receive(),timeout=max(.001,min(5,deadline-time.monotonic())))
   except asyncio.TimeoutError:await reject("BODY_TIMEOUT",408);return
   if m['type']=='http.disconnect':return
   size+=len(m.get('body',b''))
   if size>65536 or len(messages)>=128:await reject('BODY_LIMIT',413);return
   messages.append(m)
   if not m.get('more_body'):break
  async def replay():return messages.pop(0) if messages else {'type':'http.disconnect'}
  if path=='/session' and scope['method']=='POST' and origin==WEB:
   import json
   try:body=Login.model_validate_json(b''.join(m.get('body',b'') for m in messages))
   except Exception:await reject('LOGIN_SCHEMA',422);return
   if self.login_used or not hmac.compare_digest(body.enrollment_code,self.web_code):await reject('AUTH_REQUIRED',401);return
   self.login_used=True;token=secrets.token_urlsafe(32);self.sessions[token]=time.monotonic()+3600;response=JSONResponse({'authenticated':True,'expires_seconds':3600});response.set_cookie('pfrt_session',token,httponly=True,samesite='strict',max_age=3600);await response(scope,replay,send);return
  valid=False
  if origin==NATIVE:valid=hmac.compare_digest(headers.get(b'authorization',b'').decode(),'Bearer '+self.native_token)
  if origin==WEB:
   from http.cookies import SimpleCookie
   cookie=SimpleCookie();cookie.load(headers.get(b'cookie',b'').decode());session=cookie.get('pfrt_session');valid=bool(session and self.sessions.get(session.value,0)>time.monotonic())
  if not valid:await reject('AUTH_REQUIRED',401);return
  started=False
  async def timed_send(message):
   nonlocal started
   if message['type']=='http.response.start':
    if time.monotonic()>deadline:raise asyncio.TimeoutError()
    started=True
   await send(message)
  try:await asyncio.wait_for(self.app(scope,replay,timed_send),timeout=max(.001,deadline-time.monotonic()))
  except asyncio.TimeoutError:
   if not started:await reject('REQUEST_DEADLINE',504)
   else:raise
def create_market_app(root,version,preferences,native_token,web_code,port=8785,request_seconds=15,query_seconds=5):
 if len(native_token)<32 or len(web_code)<32:raise ValueError('EPHEMERAL_SECRET_LENGTH')
 center=Center(root)
 version=version or center.latest_version()
 manifest=center.verify(version,strict=True)
 master=center.master(version)
 prefs=Preferences(preferences,manifest['instruments'])
 app=FastAPI(title='PFRT local market',docs_url=None,redoc_url=None,openapi_url=None)
 pool=ThreadPoolExecutor(max_workers=2)
 semaphore=asyncio.Semaphore(2)
 state_lock=threading.RLock()
 publication_lock=threading.Lock()
 active={'version':version,'manifest':manifest,'master':master}
 app.state.center=center
 app.state.active_version=version
 app.add_middleware(APIBoundary,native_token=native_token,web_code=web_code,port=port,request_seconds=request_seconds)
 app.add_middleware(CORSMiddleware,allow_origins=[WEB,NATIVE],allow_credentials=True,allow_methods=['GET','POST','PUT'],allow_headers=['Authorization','Content-Type','X-As-Of'])
 def snapshot():
  with state_lock:return active['version'],active['manifest'],active['master']
 async def work(fn,timeout=None):
  try:await asyncio.wait_for(semaphore.acquire(),timeout=.2)
  except asyncio.TimeoutError:raise HTTPException(503,'CAPACITY_LIMIT')
  try:future=asyncio.get_running_loop().run_in_executor(pool,fn)
  except BaseException:semaphore.release();raise
  future.add_done_callback(lambda _:semaphore.release())
  try:return await asyncio.wait_for(asyncio.shield(future),timeout=timeout or query_seconds)
  except (asyncio.TimeoutError,TimeoutError):raise HTTPException(504,'QUERY_DEADLINE')
 @app.exception_handler(ValueError)
 async def bad(req,exc):
  code=str(exc)
  if code=='DUPLICATE_BUSINESS_REVISION':code='IMPORT_DATA_CONFLICT'
  return JSONResponse({'code':code},409 if code in ['PREFERENCE_CONFLICT','IDEMPOTENCY_CONFLICT','IMPORT_DATA_CONFLICT'] else 422)
 @app.get('/api/v1/bootstrap',response_model=BootstrapResponse)
 async def bootstrap(as_of:str):
  utc(as_of)
  current,manifest,master=snapshot()
  def load():
   # Every listed instrument must have actual persisted history; latest quote is historical, not simulated live.
   summaries=aggregate_quotes(center,current,as_of,query_seconds);quotes={r['instrument_id']:r for r in summaries};counts={r['instrument_id']:r['history_count'] for r in summaries}
   directory=[]
   for x in manifest['master']:
    q=quotes.get(x['instrument_id']);on=__import__('datetime').datetime.fromisoformat(utc(as_of)).astimezone(__import__('zoneinfo').ZoneInfo(x['timezone'])).date().isoformat();a=next((a for a in x['aliases'] if a['valid_from']<=on and (a['valid_to'] is None or on<a['valid_to'])),{'code':'未上市/无历史代码','name':x['instrument_id']});directory.append(dict(instrument_id=x['instrument_id'],code=a['code'],name=a['name'],exchange=x['exchange'],issuer_id=x['issuer_id'],history_available=q is not None,history_count=counts.get(x['instrument_id'],0),close=q['close'] if q else None,volume=q['volume'] if q else None,turnover=q['turnover'] if q else None,trade_date=q['trade_date'] if q else None,status=q['status'] if q else 'MISSING'))
   return {'version':current,'source':manifest['source'],'quality':manifest['quality_status'],'synthetic':True,'calendar':manifest['calendar'],'instruments':directory,'preferences':prefs.load(),'history_rows':sum(counts.values()),'completeness':'COMPLETE'}
  return await work(load)
 @app.get('/api/v1/versions')
 async def versions(limit:int=Parameter(default=50,ge=1,le=100)):
  rows=await work(lambda:center.list_versions(limit))
  return {'versions':rows,'returned_count':len(rows),'completeness':'PARTIAL' if len(rows)==limit else 'COMPLETE'}
 @app.post('/api/v1/bars',response_model=BarsResponse)
 async def bars(body:Bars):
  utc(body.as_of);day(body.start);day(body.end)
  if body.price_view not in ['raw','adjusted']:raise ValueError('PRICE_VIEW')
  active_version,active_manifest,_=snapshot()
  current=body.version or active_version
  if not re.fullmatch(r'[a-f0-9]{32}',current):raise ValueError('VERSION_ID')
  manifest=active_manifest if current==active_version else center.verify(current)
  if manifest.get('schema_version')!=2 or manifest.get('source')!='synthetic-m11' or manifest.get('license')!='project-test-only' or manifest.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('VERSION_DATA_SCOPE')
  q=Query(version=current,dataset='market_bar',as_of=body.as_of,instruments=[body.instrument_id],start=body.start,end=body.end,limit=10001)
  rows=await work(lambda:center.fetch(q) if body.price_view=='raw' else center.adjusted_bars(q,body.anchor))
  return {'version':current,'source':manifest['source'],'quality':manifest['quality_status'],'synthetic':True,'as_of':body.as_of,'price_view':body.price_view,'rows':rows,'returned_count':len(rows),'completeness':'COMPLETE'}
 @app.post('/api/v1/indicators/evaluate')
 async def indicator(body:IndicatorRequest):
  utc(body.as_of);day(body.start);day(body.end)
  if body.start>body.end:raise ValueError('DATE_RANGE')
  if body.price_view not in ['raw','adjusted']:raise ValueError('PRICE_VIEW')
  def calculate():
   manifest=center.verify(body.version)
   if manifest.get('schema_version')!=2 or manifest.get('source')!='synthetic-m11' or manifest.get('license')!='project-test-only' or manifest.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('VERSION_DATA_SCOPE')
   query=Query(version=body.version,dataset='market_bar',as_of=body.as_of,instruments=[body.instrument_id],start=body.start,end=body.end,limit=100000)
   rows=center.fetch(query) if body.price_view=='raw' else center.adjusted_bars(query,body.anchor)
   if not rows:raise ValueError('NO_HISTORY')
   fields={key:[None if row[column] is None else float(row[column]) for row in rows] for key,column in {'O':'open','H':'high','L':'low','C':'close','V':'volume'}.items()}
   values=evaluate_formula(body.formula,fields)
   return {'version':body.version,'indicator_version':INDICATOR_VERSION,'numeric_mode':'binary64-approximate','instrument_id':body.instrument_id,'formula':body.formula,'price_view':body.price_view,'anchor':body.anchor if body.price_view=='adjusted' else None,'dates':[row['trade_date'] for row in rows],'values':values,'returned_count':len(rows),'completeness':'COMPLETE','synthetic':True}
  return await work(calculate)
 def json_upload_headers(request):
  content_type=request.headers.get('content-type','')
  if not re.fullmatch(r'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?',content_type,re.I):
   raise HTTPException(415,'JSON_REQUIRED')
  as_of=request.headers.get('x-as-of','')
  if not as_of:raise HTTPException(422,'TIME_REQUIRED')
  try:utc(as_of)
  except ValueError as error:raise HTTPException(422,'INVALID_TIME') from error
  return as_of
 @app.post('/api/v1/preview')
 async def preview_file(request:Request):
  as_of=json_upload_headers(request)
  raw=await request.body()
  if len(raw)>PREVIEW_MAX_BYTES:raise HTTPException(413,'REQUEST_TOO_LARGE')
  return await work(lambda:preview_snapshot(parse_selected(raw),raw,as_of))
 @app.post('/api/v1/imports')
 async def import_file(request:Request):
  as_of=json_upload_headers(request)
  raw=await request.body()
  if len(raw)>PREVIEW_MAX_BYTES:raise HTTPException(413,'REQUEST_TOO_LARGE')
  def publish():
   payload=parse_selected(raw)
   bars=payload['market_bar']
   if not bars:raise ValueError('EMPTY_DAILY_BARS')
   if any(row['quality']!='VALID' for row in bars):raise ValueError('QUARANTINED_IMPORT')
   checked=preview_snapshot(payload,raw,as_of)
   if checked['quarantined']:raise ValueError('QUARANTINED_IMPORT')
   input_hash=hashlib.sha256(raw).hexdigest()
   request_id='web_'+input_hash
   with publication_lock:
    prior=center.request_status(request_id)
    if prior and prior['state']=='COMMITTED':
     imported=center.verify(prior['version'],strict=True)
     current,_,_=snapshot()
     return {'request_id':request_id,'input_sha256':input_hash,'version':prior['version'],'active_version':current,'source':imported['source'],'license':imported['license'],'quality_status':imported['quality_status'],'imported_rows':len(bars),'idempotent_replay':True,'synthetic':True}
    current,_,_=snapshot()
    version=center.append(current,'market_bar',bars,request_id)
    imported=center.verify(version,strict=True)
    imported_master=center.master(version)
    with state_lock:
     active.update(version=version,manifest=imported,master=imported_master)
     app.state.active_version=version
    return {'request_id':request_id,'input_sha256':input_hash,'version':version,'active_version':version,'source':imported['source'],'license':imported['license'],'quality_status':imported['quality_status'],'imported_rows':len(bars),'idempotent_replay':False,'synthetic':True}
  return await work(publish,timeout=request_seconds)
 @app.post('/api/v1/query',response_model=QueryResponse)
 async def query(body:MarketQuery):
  if body.limit>10000 or len(body.instruments)>100:raise ValueError('QUERY_SCOPE_LIMIT')
  def load():
   manifest=center.verify(body.version,strict=True)
   if manifest.get('schema_version')!=2 or manifest.get('source')!='synthetic-m11' or manifest.get('license')!='project-test-only' or manifest.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('VERSION_DATA_SCOPE')
   rows=center.fetch(body)
   return {'version':body.version,'rows':rows,'returned_count':len(rows),'completeness':'COMPLETE'}
  result=await work(load);return result
 @app.get('/api/v1/master',response_model=MasterResponse)
 async def instruments(on:str,search:str='',offset:int=Parameter(default=0,ge=0,le=10000),limit:int=Parameter(default=1000,ge=1,le=1000)):
  if len(search)>80:raise ValueError('SEARCH_LIMIT')
  current,_,master=snapshot()
  def load():
   rows=[r for r in master.instruments(on) if not search or any(search.lower() in (a['name']+' '+a['code']).lower() for a in r['aliases'])];selected=rows[offset:offset+limit];more=offset+len(selected)<len(rows)
   return {'version':current,'rows':selected,'offset':offset,'limit':limit,'total_count':len(rows),'returned_count':len(selected),'has_more':more,'completeness':'PARTIAL' if more or offset>0 else 'COMPLETE'}
  return await work(load)
 @app.get('/api/v1/calendar',response_model=CalendarResponse)
 async def calendar(on:str):
  current,manifest,master=snapshot()
  return {'version':current,'sessions':manifest['sessions'],'previous':master.adjacent(on,'previous'),'next':master.adjacent(on,'next')}
 @app.get('/api/v1/preferences',response_model=PreferenceResponse)
 async def preference():return await work(prefs.load)
 @app.put('/api/v1/preferences',response_model=PreferenceResponse)
 async def save(body:Save):return await work(lambda:prefs.save(body.workspace,body.expected_revision))
 @app.on_event('shutdown')
 async def close():pool.shutdown(wait=True)
 return app
