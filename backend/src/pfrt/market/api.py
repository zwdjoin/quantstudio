"""Authenticated read-only financial API. Only separate user preferences are writable."""
from typing import Optional
import secrets,hmac,time,threading,asyncio,re,hashlib
from pathlib import Path
from decimal import Decimal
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
from .configuration import Preferences,Workspace,FormulaAssets,ScreeningAssets,ResearchRuns,BacktestRuns
from pfrt.backtest import simulate_single_asset
from .contracts import BootstrapResponse,BarsResponse,QueryResponse,MasterResponse,CalendarResponse,PreferenceResponse
WEB='http://127.0.0.1:5184';NATIVE='tauri://localhost'
class ProviderSetting(BaseModel):
 model_config=ConfigDict(extra='forbid')
 enabled:bool=Field(strict=True)
class ProviderPreviewRequest(BaseModel):
 model_config=ConfigDict(extra='forbid')
 dataset:str=Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
 frequency:str=Field(min_length=1,max_length=16,pattern=r'^[A-Za-z0-9_-]+$')
 start:str
 end:str
 instruments:list[str]=Field(default_factory=list,max_length=100)
 cursor:str|None=Field(default=None,max_length=80)
class QualityRequest(BaseModel):
 model_config=ConfigDict(extra='forbid')
 version:str=Field(pattern=r'^[a-f0-9]{32}$')
 calendar_id:str=Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
 calendar_version:str=Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
 instrument_id:str=Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
 start:str
 end:str
 as_of:str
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
class LocalTdxResearchBacktest(BaseModel):
 model_config=ConfigDict(extra='forbid')
 symbol:str=Field(pattern=r'^(sh|sz|bj)[0-9]{6}$')
 source_version:str=Field(pattern=r'^[a-f0-9]{64}$')
 start:str=Field(min_length=10,max_length=10)
 end:str=Field(min_length=10,max_length=10)
 formula:str=Field(min_length=1,max_length=512)
 initial_cash:str=Field(min_length=1,max_length=32)
 quantity:int=Field(ge=1,le=1000000,strict=True)
 commission_per_fill:str=Field(min_length=1,max_length=32)
 slippage_bps:str=Field(min_length=1,max_length=32)
 buy_fee_bps:str=Field(min_length=1,max_length=32)
 sell_fee_bps:str=Field(min_length=1,max_length=32)
 price_divisor:str=Field(min_length=1,max_length=32)
 volume_multiplier:str=Field(min_length=1,max_length=32)
 turnover_multiplier:str=Field(min_length=1,max_length=32)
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
 formula_id:Optional[str]=Field(default=None,max_length=32,pattern=r'^[a-f0-9]{32}$')
 formula_revision:Optional[int]=Field(default=None,ge=1,strict=True)
class MarketQuery(Query):
 limit:int=Field(default=10000,ge=1,le=10000,strict=True)
 instruments:list[str]=Field(default_factory=list,max_length=100)
class Save(BaseModel):
 model_config=ConfigDict(extra='forbid')
 expected_revision:int=Field(ge=0,strict=True)
 workspace:Workspace
class FormulaSave(BaseModel):
 model_config=ConfigDict(extra='forbid')
 name:str=Field(min_length=1,max_length=80)
 expression:str=Field(min_length=1,max_length=4096)
 expected_revision:Optional[int]=Field(default=None,ge=1,strict=True)
class FormulaDelete(BaseModel):
 model_config=ConfigDict(extra='forbid')
 expected_revision:int=Field(ge=1,strict=True)
class ScreenCondition(BaseModel):
 model_config=ConfigDict(extra='forbid')
 field:str
 operator:str
 value:Decimal=Field(allow_inf_nan=False)
class ScreenRequest(BaseModel):
 model_config=ConfigDict(extra='forbid')
 version:str=Field(min_length=32,max_length=32,pattern=r'^[a-f0-9]{32}$')
 as_of:str=Field(min_length=20,max_length=40)
 effective_on:str=Field(min_length=10,max_length=10)
 price_view:str=Field(default='raw',pattern='^(raw|adjusted)$')
 anchor:str=Field(default='',max_length=10)
 instrument_ids:list[str]=Field(default_factory=list,max_length=100)
 combine:str=Field(default='AND',pattern='^(AND|OR)$')
 conditions:list[ScreenCondition]=Field(min_length=1,max_length=8)
 sort_by:str=Field(default='instrument_id',pattern='^(instrument_id|code|close|sma3|revenue)$')
 descending:bool=False
class ScreenSave(BaseModel):
 model_config=ConfigDict(extra='forbid')
 name:str=Field(min_length=1,max_length=80)
 definition:ScreenRequest
 expected_revision:Optional[int]=Field(default=None,ge=1,strict=True)
class ResearchRunCreate(BaseModel):
 model_config=ConfigDict(extra='forbid')
 name:str=Field(min_length=1,max_length=80)
 definition:ScreenRequest
class BacktestDefinition(BaseModel):
 model_config=ConfigDict(extra='forbid')
 version:str=Field(min_length=32,max_length=32,pattern=r'^[a-f0-9]{32}$')
 instrument_id:str=Field(min_length=1,max_length=80)
 start:str=Field(min_length=10,max_length=10)
 end:str=Field(min_length=10,max_length=10)
 as_of:str=Field(min_length=20,max_length=40)
 formula:str=Field(min_length=1,max_length=512)
 initial_cash:Decimal=Field(gt=0,allow_inf_nan=False)
 quantity:int=Field(ge=1,le=1000000,strict=True)
 commission_per_fill:Decimal=Field(ge=0,allow_inf_nan=False)
class BacktestRunCreate(BaseModel):
 model_config=ConfigDict(extra='forbid')
 name:str=Field(min_length=1,max_length=80)
 definition:BacktestDefinition
class APIBoundary:
 def __init__(self,app,native_token,web_code,port,request_seconds=15,web_origin=WEB):self.request_seconds=request_seconds;self.app=app;self.native_token=native_token;self.web_code=web_code;self.port=port;self.web_origin=web_origin;self.sessions={};self.login_used=False
 async def __call__(self,scope,receive,send):
  if scope['type']!='http':await self.app(scope,receive,send);return
  headers=dict(scope['headers']);origin=headers.get(b'origin',b'').decode();host=headers.get(b'host',b'').decode();path=scope['path']
  async def reject(code,status):await JSONResponse({'code':code},status)(scope,receive,send)
  if host!='127.0.0.1:'+str(self.port):await reject('HOST_DENIED',403);return
  if origin not in [self.web_origin,NATIVE]:await reject('ORIGIN_DENIED',403);return
  if scope['method']=='OPTIONS':await self.app(scope,receive,send);return
  if path=='/runtime/health' and scope['method']=='GET':
   await self.app(scope,receive,send);return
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
  if path=='/session' and scope['method']=='POST' and origin==self.web_origin:
   import json
   try:body=Login.model_validate_json(b''.join(m.get('body',b'') for m in messages))
   except Exception:await reject('LOGIN_SCHEMA',422);return
   if self.login_used or not hmac.compare_digest(body.enrollment_code.encode(),self.web_code.encode()):await reject('AUTH_REQUIRED',401);return
   self.login_used=True;token=secrets.token_urlsafe(32);self.sessions[token]=time.monotonic()+3600;response=JSONResponse({'authenticated':True,'expires_seconds':3600});response.set_cookie('pfrt_session',token,httponly=True,samesite='strict',max_age=3600);await response(scope,replay,send);return
  valid=False
  if origin==NATIVE:valid=hmac.compare_digest(headers.get(b'authorization',b'').decode(),'Bearer '+self.native_token)
  if origin==self.web_origin:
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
def create_market_app(root,version,preferences,native_token,web_code,port=8785,request_seconds=15,query_seconds=5,*,local_day_root=None,local_day_source=None,local_worker_enabled=False,web_origin=WEB,local_backup_root=None,local_restore_root=None,local_source_registry=None,provider_catalog=None,calendar_catalog=None,quality_evidence=None,quality_synthetic=False,experimental_real_root=None,evidence_registry=None,source_registry=None,research_catalog=None,historical_identity_store=None,historical_event_dir=None,research_snapshot_dir=None,operations_config=None,provider_descriptors=None,provider_management_db=None,provider_credential_dir=None):
 if len(native_token)<32 or len(web_code)<32:raise ValueError('EPHEMERAL_SECRET_LENGTH')
 if local_restore_root is not None and local_backup_root is None:raise ValueError('BACKUP_ROOT_REQUIRED')
 if local_backup_root is not None:
  from pfrt.datasets.center_backup import separate_roots
  if local_day_root is None:raise ValueError('LOCAL_DAY_ROOT_REQUIRED')
  separate_roots(local_day_root,local_day_source,local_backup_root,local_restore_root)
 if research_snapshot_dir is not None:
  destination=Path(research_snapshot_dir).resolve()
  for protected in (root,preferences,experimental_real_root,local_day_root,local_day_source,local_backup_root,
                    local_restore_root,historical_event_dir,getattr(evidence_registry,'root',None)):
   if protected is None:continue
   protected=Path(protected).resolve()
   if destination==protected or destination.is_relative_to(protected) or protected.is_relative_to(destination):
    raise ValueError('RESEARCH_STORE_OVERLAP')
 if not isinstance(web_origin,str) or not re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}',web_origin):raise ValueError('WEB_ORIGIN')
 center=Center(root)
 version=version or center.latest_version()
 manifest=center.verify(version,strict=True)
 master=center.master(version)
 prefs=Preferences(preferences,manifest['instruments'])
 formulas=FormulaAssets(preferences)
 screens=ScreeningAssets(preferences)
 research_runs=ResearchRuns(preferences)
 backtest_runs=BacktestRuns(preferences)
 app=FastAPI(title='PFRT local market',docs_url=None,redoc_url=None,openapi_url=None)
 pool=ThreadPoolExecutor(max_workers=2)
 semaphore=asyncio.Semaphore(2)
 state_lock=threading.RLock()
 publication_lock=threading.Lock()
 active={'version':version,'manifest':manifest,'master':master}
 app.state.center=center
 app.state.active_version=version
 app.add_middleware(APIBoundary,native_token=native_token,web_code=web_code,port=port,request_seconds=request_seconds,web_origin=web_origin)
 app.add_middleware(CORSMiddleware,allow_origins=[web_origin,NATIVE],allow_credentials=True,allow_methods=['GET','POST','PUT','DELETE'],allow_headers=['Authorization','Content-Type','X-As-Of'])
 def snapshot():
  # Another Center instance may publish or roll back while this app is alive.
  # Resolve the durable active pointer for each request; refresh the cached
  # verified snapshot atomically when that pointer changes.
  with state_lock:
   current=center.active_version_id()
   if current!=active['version']:
    manifest=center.verify(current,strict=True)
    # Keep the last authorized market snapshot active if another Center client
    # publishes an out-of-scope version. Explicit requests still validate and
    # reject that version in the route handler.
    if manifest.get('schema_version')==2 and manifest.get('source')=='synthetic-m11' and manifest.get('license')=='project-test-only' and manifest.get('quality_status')=='VALIDATED_SYNTHETIC':
     master=center.master(current)
     active.update(version=current,manifest=manifest,master=master)
     app.state.active_version=current
   return active['version'],active['manifest'],active['master']
 @app.get('/runtime/health')
 async def runtime_health():
  version,manifest,_=snapshot()
  return {'service':'quantstudio-market','status':'ok','center':'verified','version':version,
          'data_mode':'API_SYNTHETIC','source':manifest['source'],
          'experimental_enabled':experimental_real_root is not None,
          'local_tdx':('available' if Path(local_day_source).is_dir() else 'unavailable') if local_day_source is not None else 'disabled',
          'local_worker':'enabled' if local_worker_enabled else 'disabled'}
 async def work(fn,timeout=None):
  try:await asyncio.wait_for(semaphore.acquire(),timeout=.2)
  except asyncio.TimeoutError:raise HTTPException(503,'CAPACITY_LIMIT')
  try:future=asyncio.get_running_loop().run_in_executor(pool,fn)
  except BaseException:semaphore.release();raise
  future.add_done_callback(lambda _:semaphore.release())
  try:return await asyncio.wait_for(asyncio.shield(future),timeout=timeout or query_seconds)
  except (asyncio.TimeoutError,TimeoutError):raise HTTPException(504,'QUERY_DEADLINE')
 from .experimental import install as install_experimental
 install_experimental(app,experimental_real_root,work,evidence_registry,source_registry,research_catalog,historical_event_dir,research_snapshot_dir)
 from .data_operations import install as install_data_operations
 install_data_operations(app,work,operations_config)
 from pfrt.datasets.provider_management import ProviderManagement, CredentialReferences
 from .provider_management_api import install as install_provider_management
 provider_manager=ProviderManagement(provider_management_db or Path(root)/'provider-audit.sqlite',provider_catalog,
     tdx_source=local_day_source,tdx_registry=local_source_registry,remote_descriptors=provider_descriptors,
     credentials=CredentialReferences(directory=provider_credential_dir))
 if provider_catalog is not None:
  provider_catalog[0].management_guard=provider_manager.require_batch
 install_provider_management(app,provider_manager,work)
 def provider_allowed(source):
  return provider_manager.allowed(source)
 def require_managed_tdx():
  from pfrt.datasets.local_source_policy import require_raw
  if not provider_allowed('tdx-local'):raise PermissionError('PROVIDER_DISABLED')
  return require_raw(local_source_registry)

 from .factor_research import install as install_factor_research
 install_factor_research(app,work,preferences)
 @app.exception_handler(ValueError)
 async def bad(req,exc):
  code=str(exc)
  if code=='DUPLICATE_BUSINESS_REVISION':code='IMPORT_DATA_CONFLICT'
  return JSONResponse({'code':code},409 if code in ['PREFERENCE_CONFLICT','IDEMPOTENCY_CONFLICT','IMPORT_DATA_CONFLICT','FORMULA_CONFLICT','SCREEN_CONFLICT','FACTOR_HEAD_CONFLICT','STRATEGY_HEAD_CONFLICT'] else 422)
 async def local_day_read(*args):
  if local_day_root is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  def read():
   from pfrt.datasets import day_store
   try:
    if len(args)==2:return {'rows':day_store.sample(local_day_root,*args)}
    if len(args)==1:
     from pfrt.datasets.day_quality import report
     return report(local_day_root,args[0])
    return day_store.summary(local_day_root)
   except Exception:
    # Filesystem, SQLite and DuckDB exceptions can contain private paths.
    raise HTTPException(503,'LOCAL_DAY_UNAVAILABLE') from None
  return JSONResponse(await work(read),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/local-tdx/assets')
 async def local_tdx_assets(q:str=Parameter(default='',max_length=100),offset:int=Parameter(default=0,ge=0,le=1000000),limit:int=Parameter(default=50,ge=1,le=100)):
  if local_day_source is None:raise HTTPException(403,'LOCAL_TDX_SOURCE_DISABLED')
  from pfrt.datasets.tdx_local_source import list_assets
  try:result=await work(lambda:list_assets(local_day_source,query=q,offset=offset,limit=limit))
  except ValueError:raise HTTPException(422,'LOCAL_TDX_QUERY_INVALID') from None
  except Exception:raise HTTPException(503,'LOCAL_TDX_SOURCE_UNAVAILABLE') from None
  return JSONResponse(result,headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/local-tdx/bars')
 async def local_tdx_bars(symbol:str,start:str='0001-01-01',end:str='9999-12-31'):
  if local_day_source is None:raise HTTPException(403,'LOCAL_TDX_SOURCE_DISABLED')
  from pfrt.datasets.tdx_local_source import query_bars
  if not re.fullmatch(r'(sh|sz|bj)[0-9]{6}',symbol):raise HTTPException(422,'LOCAL_TDX_QUERY_INVALID')
  try:
   from pfrt.datasets.experimental_real import day as valid_day
   start,end=valid_day(start),valid_day(end)
   if start>end:raise ValueError('LOCAL_TDX_QUERY_INVALID')
  except (TypeError,ValueError):raise HTTPException(422,'LOCAL_TDX_QUERY_INVALID') from None
  try:result=await work(lambda:query_bars(local_day_source,symbol,start='0001-01-01',end=end))
  except KeyError:raise HTTPException(404,'LOCAL_TDX_SYMBOL_NOT_FOUND') from None
  except ValueError:raise HTTPException(422,'LOCAL_TDX_QUERY_INVALID') from None
  except Exception:raise HTTPException(503,'LOCAL_TDX_SOURCE_UNAVAILABLE') from None
  from pfrt.indicators import calc
  closes=[float(row['close']) for row in result['rows']]
  averages={f'ma{n}':calc('MA',closes,n) for n in (5,10,20)}
  for index,row in enumerate(result['rows']):
   for name,values in averages.items():row[name]=values[index]
  result['rows']=[row for row in result['rows'] if row['trade_date']>=start]
  result['requested_range']={'start':start,'end':end,'indicator_warmup':'all observed rows through end'}
  return JSONResponse(result,headers={'Cache-Control':'no-store'})
 @app.post('/api/v1/local-tdx/research-backtest')
 async def local_tdx_research_backtest(body:LocalTdxResearchBacktest):
  if local_day_source is None:raise HTTPException(403,'LOCAL_TDX_SOURCE_DISABLED')
  from pfrt.datasets.tdx_candidate_backtest import run_candidate_backtest
  def run():
   try:return run_candidate_backtest(source_root=local_day_source,**body.model_dump())
   except KeyError:raise HTTPException(404,'LOCAL_TDX_SYMBOL_NOT_FOUND') from None
   except ValueError as exc:
    code=str(exc)
    if code=='LOCAL_TDX_SOURCE_VERSION_CHANGED':raise HTTPException(409,code) from None
    if re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}',code):raise HTTPException(422,code) from None
    raise HTTPException(422,'LOCAL_TDX_BACKTEST_INVALID') from None
   except Exception:raise HTTPException(503,'LOCAL_TDX_BACKTEST_UNAVAILABLE') from None
  return JSONResponse(await work(run,timeout=request_seconds),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/local-day')
 async def local_day_summary():
  return await local_day_read()
 @app.get('/api/v1/local-day/quality')
 async def local_day_quality(version:Optional[str]=None):
  if version is not None and not re.fullmatch(r'[a-f0-9]{64}',version):
   raise HTTPException(422,'LOCAL_DAY_QUERY_INVALID')
  return await local_day_read(version)
 @app.get('/api/v1/local-day/sample')
 async def local_day_sample(symbol:str,version:str):
  if not re.fullmatch(r'(sh|sz|bj)[0-9]{6}',symbol) or not re.fullmatch(r'[a-f0-9]{64}',version):
   raise HTTPException(422,'LOCAL_DAY_QUERY_INVALID')
  return await local_day_read(version,symbol)
 @app.get('/api/v1/local-day/history')
 async def local_day_history(symbol:str,version:str,start:Optional[str]=None,end:Optional[str]=None,
                             limit:int=Parameter(default=500,ge=1,le=500),offset:int=Parameter(default=0,ge=0,le=5000000)):
  if local_day_root is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  from pfrt.datasets.day_store import query_history
  try:
   result=await work(lambda:query_history(local_day_root,version,symbol,start=start,end=end,limit=limit,offset=offset))
  except KeyError:raise HTTPException(404,'LOCAL_DAY_SYMBOL_NOT_FOUND') from None
  except ValueError:raise HTTPException(422,'LOCAL_DAY_QUERY_INVALID') from None
  except Exception:raise HTTPException(503,'LOCAL_DAY_UNAVAILABLE') from None
  return JSONResponse(result,headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/local-day/imports')
 async def local_day_imports(limit:int=Parameter(default=50,ge=1,le=200)):
  if local_day_root is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  def read():
   from pfrt.datasets.day_store import import_history
   try:return import_history(local_day_root,limit)
   except Exception:raise HTTPException(503,'LOCAL_DAY_UNAVAILABLE') from None
  return JSONResponse(await work(read),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/storage/health')
 async def data_center_storage_health():
  if local_day_root is None:return {'status':'DISABLED','automatic_deletion':False}
  from pfrt.datasets.storage_health import diagnose
  return JSONResponse(await work(lambda:diagnose(local_day_root,task_queue),timeout=request_seconds),
                      headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/local-day/storage')
 async def local_day_storage():
  if local_day_root is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  def read():
   from pfrt.datasets.day_store import storage_inventory
   try:return storage_inventory(local_day_root)
   except Exception:raise HTTPException(503,'LOCAL_DAY_UNAVAILABLE') from None
  return JSONResponse(await work(read),headers={'Cache-Control':'no-store'})
 @app.post('/api/v1/data-center/quality/reports')
 async def create_quality_report(body:QualityRequest):
  from pfrt.datasets.quality_reports import QualityReports,run_synthetic_report
  def run():
   try:return run_synthetic_report(center,QualityReports(Path(root)/'quality-reports.sqlite'),
     calendar_catalog,quality_evidence,body.model_dump(),allow_synthetic=quality_synthetic)
   except (ValueError,TypeError,KeyError):raise HTTPException(422,'QUALITY_REQUEST_INVALID') from None
   except Exception:raise HTTPException(503,'QUALITY_UNAVAILABLE') from None
  return JSONResponse(await work(run),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/quality/reports')
 async def list_quality_reports(version:str,limit:int=Parameter(default=25,ge=1,le=100)):
  if not re.fullmatch('[a-f0-9]{32}',version):raise HTTPException(422,'QUALITY_QUERY_INVALID')
  from pfrt.datasets.quality_reports import QualityReports
  def read():
   try:return QualityReports(Path(root)/'quality-reports.sqlite').list(version,limit)
   except Exception:raise HTTPException(503,'QUALITY_UNAVAILABLE') from None
  return JSONResponse({'items':await work(read)},headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/quality/reports/{ident}')
 async def get_quality_report(ident:str):
  if not re.fullmatch('[a-f0-9]{64}',ident):raise HTTPException(422,'QUALITY_QUERY_INVALID')
  from pfrt.datasets.quality_reports import QualityReports
  def read():
   try:return QualityReports(Path(root)/'quality-reports.sqlite').get(ident)
   except Exception:raise HTTPException(503,'QUALITY_UNAVAILABLE') from None
  result=await work(read)
  if result is None:raise HTTPException(404,'QUALITY_REPORT_NOT_FOUND')
  return JSONResponse(result,headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/historical-identity')
 async def historical_identity(exchange:str,code:str,on:str):
  from pfrt.datasets.historical_identity import query_observations
  if historical_identity_store is None:raise HTTPException(404,'IDENTITY_STORE_NOT_CONFIGURED')
  try:result=await work(lambda:query_observations(historical_identity_store,exchange,code,on))
  except (ValueError,TypeError):raise HTTPException(422,'IDENTITY_QUERY_INVALID') from None
  except Exception:raise HTTPException(503,'IDENTITY_STORE_UNAVAILABLE') from None
  return JSONResponse(result,headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/calendar-plans')
 async def data_center_calendar_plans():
  from pfrt.datasets.official_calendar import NOTICES
  return JSONResponse({'items':[n.summary() for n in NOTICES]},headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/calendar-plans/{exchange}/{year}')
 async def data_center_calendar_plan(exchange:str,year:int,start:str,end:str):
  from pfrt.datasets.official_calendar import get_notice
  notice=get_notice(exchange,year)
  if notice is None:raise HTTPException(404,'CALENDAR_PLAN_NOT_FOUND')
  try:rows=notice.query(start,end)
  except (ValueError,TypeError):raise HTTPException(422,'CALENDAR_QUERY_INVALID') from None
  from collections import Counter
  return JSONResponse({'notice':notice.summary(),'items':rows,'coverage':dict(Counter(r['state'] for r in rows)),
                       'actual_sessions_verified':False,'security_suspensions_verified':False},headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/calendars')
 async def data_center_calendars():
  return JSONResponse({'items':calendar_catalog.summaries() if calendar_catalog else []},headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/calendars/{calendar_id}/{version}')
 async def data_center_calendar_days(calendar_id:str,version:str,start:str,end:str):
  if calendar_catalog is None:raise HTTPException(404,'CALENDAR_NOT_FOUND')
  try:rows=calendar_catalog.query(calendar_id,version,start,end)
  except (ValueError,TypeError):raise HTTPException(422,'CALENDAR_QUERY_INVALID') from None
  if rows is None:raise HTTPException(404,'CALENDAR_NOT_FOUND')
  return JSONResponse({'items':rows},headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/providers')
 async def data_center_providers():
  if provider_catalog is None:return {'items':[]}
  from pfrt.datasets.provider_access import describe_providers,provider_enabled
  def read():
   items=describe_providers(*provider_catalog)
   for item in items:item['enabled']=provider_allowed(item['id'])
   return items
  return JSONResponse({'items':await work(read)},headers={'Cache-Control':'no-store'})
 @app.put('/api/v1/data-center/providers/{source}/settings')
 async def data_center_provider_settings(source:str,body:ProviderSetting):
  if provider_catalog is None or source not in provider_catalog[2]:raise HTTPException(404,'PROVIDER_NOT_FOUND')
  from pfrt.datasets.provider_access import set_provider_enabled
  def update():
   if provider_manager.detail(source)['registered']:
    try:provider_manager.set_enabled(source,body.enabled)
    except PermissionError:raise HTTPException(403,'PROVIDER_NOT_READY') from None
   else:set_provider_enabled(provider_manager.path,source,body.enabled)
   return {'id':source,'enabled':body.enabled}
  return JSONResponse(await work(update),headers={'Cache-Control':'no-store'})
 @app.post('/api/v1/data-center/providers/{source}/preview')
 async def data_center_provider_preview(source:str,body:ProviderPreviewRequest):
  if provider_catalog is None:raise HTTPException(404,'PROVIDER_NOT_FOUND')
  from pfrt.datasets.provider_access import preview_page,audit_preview,provider_enabled
  from pfrt.datasets.registry import DataRequest
  def read():
   safe_source=source if source in provider_catalog[2] else 'UNKNOWN'
   try:
    if not provider_allowed(source):raise PermissionError('PROVIDER_DISABLED')
    request=DataRequest(body.dataset,tuple(body.instruments),body.start,body.end,body.frequency,body.cursor,100)
    result=preview_page(provider_catalog,source,request,enabled=provider_allowed)
    if not provider_allowed(source):raise PermissionError('PROVIDER_DISABLED')
   except KeyError:
    audit_preview(provider_manager.path,safe_source,body.dataset,'NOT_FOUND')
    raise HTTPException(404,'PROVIDER_NOT_FOUND') from None
   except PermissionError:
    audit_preview(provider_manager.path,safe_source,body.dataset,'DENIED')
    raise HTTPException(403,'PROVIDER_NOT_AUTHORIZED') from None
   except (ValueError,TypeError):
    audit_preview(provider_manager.path,safe_source,body.dataset,'INVALID')
    raise HTTPException(422,'PROVIDER_QUERY_INVALID') from None
   except Exception:
    audit_preview(provider_manager.path,safe_source,body.dataset,'FAILED')
    raise HTTPException(503,'PROVIDER_UNAVAILABLE') from None
   audit_preview(provider_manager.path,safe_source,body.dataset,'SUCCESS',len(result['records']))
   return result
  return JSONResponse(await work(read),headers={'Cache-Control':'no-store'})
 @app.post('/api/v1/data-center/providers/{source}/check')
 async def data_center_provider_check(source:str):
  if provider_catalog is None:raise HTTPException(404,'PROVIDER_NOT_FOUND')
  from pfrt.datasets.provider_access import provider_diagnostics,provider_enabled,audit_preview
  def check():
   safe_source=source if source in provider_catalog[2] else 'UNKNOWN'
   path=provider_manager.path
   try:
    result=provider_diagnostics(provider_catalog,source,enabled=provider_allowed)
   except KeyError:
    audit_preview(path,safe_source,'CONNECTION','NOT_FOUND',operation='CHECK_CONNECTION')
    raise HTTPException(404,'PROVIDER_NOT_FOUND') from None
   except PermissionError:
    audit_preview(path,safe_source,'CONNECTION','DENIED',operation='CHECK_CONNECTION')
    raise HTTPException(403,'PROVIDER_NOT_AUTHORIZED') from None
   audit_preview(path,safe_source,'CONNECTION',result['status'],operation='CHECK_CONNECTION')
   return result
  return JSONResponse(await work(check),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/sources')
 async def data_center_sources():
  # Only server-configured local sources are visible. Configuration never
  # grants provider licenses or accepts paths from the browser.
  if local_day_root is None:return {'items':[]}
  source=Path(local_day_source) if local_day_source is not None else None
  settings=await work(task_queue.source_settings)
  from pfrt.datasets.local_source_policy import require_raw
  try:grant=require_raw(local_source_registry);authorized=True
  except PermissionError:grant=None;authorized=False
  return {'items':[{'id':'tdx-local','name':settings['display_name'],'type':'LOCAL_TDX_DAY',
   'configured':source is not None,'available':bool(source and not source.is_symlink() and source.is_dir()),
   'accept_new_tasks':settings['accept_new_tasks'],'updated_at':settings['updated_at'],
   'worker_enabled':app.state.local_worker_enabled,'authorization':('SYNTHETIC_RAW_SCOPE' if grant.synthetic else 'VERIFIED_RAW_SCOPE') if authorized else 'UNVERIFIED',
   'capabilities':(['RAW_IMPORT'] if source and authorized else [])+['RAW_QUALITY'],'standard_publication':False}]}
 @app.put('/api/v1/data-center/sources/tdx-local')
 async def update_data_center_source(request:Request):
  if task_queue is None or local_day_source is None:raise HTTPException(403,'LOCAL_SOURCE_DISABLED')
  try:
   body=await request.json()
   if not isinstance(body,dict) or set(body)!={'name','accept_new_tasks'}:raise ValueError()
   return await work(lambda:task_queue.update_source_settings(body['name'],body['accept_new_tasks']))
  except (ValueError,TypeError):raise HTTPException(422,'SOURCE_SETTINGS_INVALID') from None
 @app.get('/api/v1/data-center/versions')
 async def data_center_versions(offset:int=Parameter(default=0,ge=0),limit:int=Parameter(default=25,ge=1,le=100)):
  if local_day_root is None:return {'items':[],'total':0,'offset':offset,'limit':limit,'active_version':None}
  def read():
   from pfrt.datasets.center_catalog import versions
   try:return versions(local_day_root,offset=offset,limit=limit)
   except ValueError as exc:
    if str(exc)=='NO_CATALOG':return {'items':[],'total':0,'offset':offset,'limit':limit}
    raise HTTPException(503,'CATALOG_UNAVAILABLE') from None
   except Exception:raise HTTPException(503,'CATALOG_UNAVAILABLE') from None
  return JSONResponse(await work(read),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/overview')
 async def data_center_overview():
  if local_day_root is None:return {'enabled':False,'dataset_count':0,'raw_dataset_count':0,'version_count':0,'latest':None,'recent_failed_runs':0,'source_count':0}
  def read():
   from pfrt.datasets.center_catalog import versions
   from pfrt.datasets.day_store import import_history
   try:
    page=versions(local_day_root,limit=1)
    history=import_history(local_day_root,limit=50)
   except ValueError as exc:
    if str(exc)=='NO_CATALOG':return {'enabled':True,'dataset_count':0,'raw_dataset_count':0,'version_count':0,'latest':None,'recent_failed_runs':0,'source_count':int(local_day_source is not None)}
    raise HTTPException(503,'CATALOG_UNAVAILABLE') from None
   except Exception:raise HTTPException(503,'CATALOG_UNAVAILABLE') from None
   return {'enabled':True,'dataset_count':int(bool(page['total'])),'raw_dataset_count':int(bool(page['total'])),
    'active_version':page['active_version'],
    'version_count':page['total'],'latest':page['items'][0] if page['items'] else None,
    'recent_failed_runs':sum(r['state']=='FAILED' for r in history['runs']),
    'source_count':int(local_day_source is not None)}
  return JSONResponse(await work(read),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/versions/{version}/lineage')
 async def data_center_lineage(version:str):
  if not re.fullmatch('[a-f0-9]{64}',version):raise HTTPException(422,'CATALOG_QUERY_INVALID')
  if local_day_root is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  def read():
   from pfrt.datasets.center_catalog import lineage
   try:return lineage(local_day_root,version)
   except ValueError as exc:
    if str(exc)=='NO_VERSION':raise HTTPException(404,'CATALOG_VERSION_NOT_FOUND') from None
    raise HTTPException(503,'CATALOG_UNAVAILABLE') from None
   except Exception:raise HTTPException(503,'CATALOG_UNAVAILABLE') from None
  return JSONResponse(await work(read),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/compare')
 async def data_center_compare(before:str,after:str):
  if local_day_root is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  if not all(re.fullmatch('[a-f0-9]{64}',v) for v in (before,after)):
   raise HTTPException(422,'CATALOG_QUERY_INVALID')
  def read():
   from pfrt.datasets.center_catalog import compare
   try:return compare(local_day_root,before,after)
   except ValueError as exc:
    if str(exc)=='NO_VERSION':raise HTTPException(404,'CATALOG_VERSION_NOT_FOUND') from None
    raise HTTPException(503,'CATALOG_UNAVAILABLE') from None
   except Exception:raise HTTPException(503,'CATALOG_UNAVAILABLE') from None
  return JSONResponse(await work(read),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/backups')
 async def data_center_backups():
  from pfrt.datasets.center_backup import inventory
  try:result=await work(lambda:inventory(local_backup_root))
  except Exception:raise HTTPException(503,'BACKUP_INVENTORY_UNAVAILABLE') from None
  return dict(result,backup_enabled=local_backup_root is not None,restore_enabled=local_restore_root is not None,
              worker_enabled=app.state.local_worker_enabled)
 if local_day_root is not None:
  from pfrt.market.task_queue import TaskQueue
  task_queue=TaskQueue(Path(preferences).with_name('local-day-tasks.sqlite'))
 else: task_queue=None
 if local_worker_enabled and (task_queue is None or (local_day_source is None and provider_catalog is None)):raise ValueError('LOCAL_WORKER_REQUIRES_SOURCE_AND_STORE')
 app.state.local_worker_enabled=bool(local_worker_enabled)
 app.state.local_worker=None
 app.state.local_worker_thread=None
 if local_worker_enabled:
  from pfrt.market.worker import Worker
  from pfrt.datasets.update_handler import LocalDayUpdateHandler,LocalQualityHandler,LocalActivationHandler
  from pfrt.datasets.local_source_policy import require_raw
  authorize=require_managed_tdx
  handlers={}
  if local_day_source is not None:
   handlers.update({'LOCAL_FULL':LocalDayUpdateHandler(local_day_source,local_day_root,authorize=authorize),
    'LOCAL_INCREMENTAL':LocalDayUpdateHandler(local_day_source,local_day_root,authorize=authorize),
    'LOCAL_QUALITY':LocalQualityHandler(local_day_root),'LOCAL_ACTIVATE':LocalActivationHandler(local_day_root,authorize)})
  if provider_catalog is not None:
   from pfrt.datasets.provider_ingestion import ProviderIngestHandler
   from pfrt.datasets.provider_access import provider_enabled
   handlers['PROVIDER_INGEST']=ProviderIngestHandler(provider_catalog,local_day_root,provider_allowed)
  app.state.local_worker=Worker(task_queue,handlers)
  if provider_catalog is not None:
   from pfrt.datasets.provider_ingestion import ProviderIngestHandler
   from pfrt.datasets.provider_access import provider_enabled
   app.state.local_worker.handlers['PROVIDER_INGEST']=ProviderIngestHandler(provider_catalog,local_day_root,provider_allowed)
  if local_backup_root is not None:
   from pfrt.datasets.center_backup import LocalBackupHandler
   app.state.local_worker.handlers['LOCAL_BACKUP']=LocalBackupHandler(local_day_root,local_backup_root,local_restore_root)
   if local_restore_root is not None:
    app.state.local_worker.handlers['LOCAL_RESTORE']=LocalBackupHandler(local_day_root,local_backup_root,local_restore_root,restore=True)
 @app.on_event('startup')
 async def start_local_worker():
  worker=app.state.local_worker
  if worker is not None and app.state.local_worker_thread is None:
   thread=threading.Thread(target=worker.run,name='pfrt-local-day-worker',daemon=False)
   app.state.local_worker_thread=thread;thread.start()
 @app.get('/api/v1/local-day/tasks')
 async def local_day_tasks(limit:int=Parameter(default=50,ge=1,le=200),offset:int=Parameter(default=0,ge=0,le=1000000)):
  if task_queue is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  return {'tasks':await work(lambda:task_queue.list(limit,offset)),
          'worker':{'enabled':app.state.local_worker_enabled,
                    'running':bool(app.state.local_worker_thread and app.state.local_worker_thread.is_alive()),
                    'worker_id':app.state.local_worker.worker_id if app.state.local_worker else None}}
 @app.post('/api/v1/data-center/provider-imports')
 async def provider_import(request:Request):
  if task_queue is None or not app.state.local_worker_enabled or provider_catalog is None:
   raise HTTPException(409,'PROVIDER_IMPORT_DISABLED')
  from pfrt.datasets.provider_ingestion import validate,hashed
  from pfrt.datasets.provider_access import provider_enabled
  try:
   body=await request.json()
   normalized,_=await work(lambda:validate(body,provider_catalog,provider_allowed))
   task,created=await work(lambda:task_queue.enqueue('PROVIDER_INGEST',normalized,'provider-'+normalized['operation_id']))
  except PermissionError:raise HTTPException(403,'PROVIDER_NOT_AUTHORIZED') from None
  except (ValueError,TypeError,KeyError,OverflowError):raise HTTPException(422,'PROVIDER_IMPORT_INVALID') from None
  return {'task':task,'created':created}
 @app.get('/api/v1/data-center/provider-checkpoints/{operation}')
 async def provider_checkpoint(operation:str):
  if local_day_root is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  from pfrt.datasets.provider_checkpoint import checkpoint_report
  def read():
   try:return checkpoint_report(local_day_root,operation)
   except ValueError:raise HTTPException(422,'CHECKPOINT_INVALID') from None
   except Exception:raise HTTPException(503,'CHECKPOINT_UNAVAILABLE') from None
  return JSONResponse(await work(read),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/provider-versions')
 async def provider_versions(limit:int=Parameter(default=50,ge=1,le=200),offset:int=Parameter(default=0,ge=0,le=1000000)):
  if local_day_root is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  from pfrt.datasets.provider_ingestion import versions
  def read():
   try:return versions(local_day_root,limit,offset)
   except Exception:raise HTTPException(503,'LOCAL_DAY_UNAVAILABLE') from None
  return JSONResponse(await work(read),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/provider-versions/{version}/lineage')
 async def provider_lineage(version:str):
  if local_day_root is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  from pfrt.datasets.provider_ingestion import lineage
  if not re.fullmatch('[a-f0-9]{64}',version):raise HTTPException(422,'VERSION_INVALID')
  def read():
   try:return lineage(local_day_root,version)
   except ValueError:raise HTTPException(404,'VERSION_NOT_FOUND') from None
   except Exception:raise HTTPException(503,'LOCAL_DAY_UNAVAILABLE') from None
  return JSONResponse(await work(read),headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/data-center/worker')
 async def data_center_worker():
  if task_queue is None:return {'configured':False,'enabled':False,'running':False,'worker':None,'queue':{'states':{},'total':0,'expired_leases':0}}
  worker=app.state.local_worker;thread=app.state.local_worker_thread
  return JSONResponse({'configured':True,'enabled':app.state.local_worker_enabled,'running':bool(thread and thread.is_alive()),
   'worker':worker.status() if worker else None,'queue':await work(task_queue.statistics)},headers={'Cache-Control':'no-store'})
 @app.get('/api/v1/local-day/tasks/{task_id}')
 async def local_day_task(task_id:str):
  if task_queue is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  task=await work(lambda:task_queue.get(task_id))
  if task is None:raise HTTPException(404,'TASK_NOT_FOUND')
  queue_events=await work(lambda:task_queue.events(task_id))
  def dataset_events():
   if task['state'] in ('queued','running'):return []
   from pfrt.datasets.day_store import import_history
   try:history=import_history(local_day_root,limit=200)
   except ValueError as exc:
    if str(exc)=='NO_CATALOG':return []
    raise HTTPException(503,'LOCAL_DAY_UNAVAILABLE') from None
   except Exception:
    raise HTTPException(503,'LOCAL_DAY_UNAVAILABLE') from None
   return [{'run_id':run['run_id'],'execution_id':run['execution_id'],'generation':run['generation'],
            'worker_id':run['worker_id'],'state':event['state'],'occurred_at':event['occurred_at'],
            'details':event['details']} for run in history['runs'] if run['task_id']==task_id for event in run['events']]
  return {'task':task,'events':queue_events,'dataset_events':await work(dataset_events)}
 @app.post('/api/v1/local-day/tasks')
 async def local_day_enqueue(request:Request):
  if task_queue is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  if not app.state.local_worker_enabled:raise HTTPException(409,'LOCAL_WORKER_DISABLED')
  try:payload=await request.json()
  except Exception:raise HTTPException(422,'TASK_REQUEST_INVALID') from None
  if not isinstance(payload,dict) or set(payload)!={'kind','payload','idempotency_key'}:
   raise HTTPException(422,'TASK_REQUEST_INVALID')
  kind,body=payload.get('kind'),payload.get('payload')
  if kind in ('LOCAL_FULL','LOCAL_INCREMENTAL','LOCAL_ACTIVATE','LOCAL_QUALITY') and local_day_source is None:raise HTTPException(409,'LOCAL_SOURCE_DISABLED')
  if kind in ('LOCAL_FULL','LOCAL_INCREMENTAL','LOCAL_ACTIVATE'):
   from pfrt.datasets.local_source_policy import require_raw
   try:require_managed_tdx()
   except PermissionError:raise HTTPException(403,'SOURCE_NOT_AUTHORIZED') from None
  allowed={'LOCAL_FULL':{'mode':'full'},'LOCAL_INCREMENTAL':{'mode':'incremental'},'LOCAL_QUALITY':{}}
  if local_backup_root is not None:allowed['LOCAL_BACKUP']={}
  if not isinstance(kind,str) or kind not in allowed or not isinstance(body,dict) or (kind!='LOCAL_QUALITY' and body!=allowed[kind]) or (kind=='LOCAL_QUALITY' and (set(body)-{'version'} or (body.get('version') is not None and (not isinstance(body['version'],str) or not re.fullmatch(r'[a-f0-9]{64}',body['version']))))):
   if not ((kind=='LOCAL_RESTORE' and local_restore_root is not None and isinstance(body,dict) and set(body)=={'backup_id'} and isinstance(body['backup_id'],str) and re.fullmatch('[a-f0-9]{32}',body['backup_id'])) or
           (kind=='LOCAL_ACTIVATE' and isinstance(body,dict) and set(body)=={'version','expected_active_version'} and all(isinstance(v,str) and re.fullmatch('[a-f0-9]{64}',v) for v in body.values()))):
    raise HTTPException(422,'TASK_REQUEST_INVALID')
  try:task,created=await work(lambda:task_queue.enqueue(payload['kind'],payload['payload'],payload['idempotency_key']))
  except PermissionError:raise HTTPException(409,'SOURCE_DISABLED') from None
  except (ValueError,OverflowError):raise HTTPException(422,'TASK_REQUEST_INVALID') from None
  return {'task':task,'created':created}
 @app.post('/api/v1/local-day/tasks/{task_id}/pause')
 async def pause_task(task_id:str):
  if task_queue is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  return {'paused':await work(lambda:task_queue.pause(task_id))}
 @app.post('/api/v1/local-day/tasks/{task_id}/resume')
 async def resume_task(task_id:str):
  if task_queue is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  return {'resumed':await work(lambda:task_queue.resume(task_id))}
 @app.post('/api/v1/local-day/tasks/{task_id}/cancel')
 async def local_day_cancel(task_id:str):
  if task_queue is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  return {'cancelled':await work(lambda:task_queue.cancel(task_id))}
 @app.post('/api/v1/local-day/tasks/{task_id}/retry')
 async def local_day_retry(task_id:str):
  if task_queue is None:raise HTTPException(403,'LOCAL_DAY_DISABLED')
  if not app.state.local_worker_enabled:raise HTTPException(409,'LOCAL_WORKER_DISABLED')
  previous=await work(lambda:task_queue.get(task_id))
  if previous and previous['kind'] in ('LOCAL_FULL','LOCAL_INCREMENTAL','LOCAL_ACTIVATE'):
   from pfrt.datasets.local_source_policy import require_raw
   try:require_managed_tdx()
   except PermissionError:raise HTTPException(403,'SOURCE_NOT_AUTHORIZED') from None
  if previous and previous['kind']=='PROVIDER_INGEST':
   from pfrt.datasets.provider_ingestion import validate
   from pfrt.datasets.provider_access import provider_enabled
   try:await work(lambda:validate(previous['payload'],provider_catalog,provider_allowed))
   except PermissionError:raise HTTPException(403,'PROVIDER_NOT_AUTHORIZED') from None
   except (ValueError,TypeError,KeyError):raise HTTPException(422,'PROVIDER_IMPORT_INVALID') from None
  try:task,created=await work(lambda:task_queue.retry(task_id))
  except PermissionError:raise HTTPException(409,'SOURCE_DISABLED') from None
  except ValueError:raise HTTPException(409,'TASK_NOT_RETRYABLE') from None
  except OverflowError:raise HTTPException(429,'QUEUE_FULL') from None
  return {'task':task,'created':created}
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
 @app.get('/api/v1/catalog')
 async def catalog():
  summary=await work(center.catalog_summary)
  versions=[]
  sources=set()
  for item in summary['versions']:
   if (item['source'],item['license'])!=('synthetic-m11','project-test-only'):continue
   sources.add((item['source'],item['license']))
   rows=sum(asset['rows'] for asset in item['assets'] if asset['dataset']=='market_bar')
   versions.append(dict(version=item['version'],quality=item['quality_status'],rows=rows))
  return dict(free_bytes=summary['free_bytes'],versions=versions,
              sources=[dict(source=s,license=l) for s,l in sorted(sources)])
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
  if (body.formula_id is None)!=(body.formula_revision is None):raise ValueError('FORMULA_CONTEXT')
  def calculate():
   manifest=center.verify(body.version)
   if manifest.get('schema_version')!=2 or manifest.get('source')!='synthetic-m11' or manifest.get('license')!='project-test-only' or manifest.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('VERSION_DATA_SCOPE')
   if body.formula_id is not None:
    formula_asset=formulas.get(body.formula_id)
    if formula_asset['revision']!=body.formula_revision or formula_asset['expression']!=body.formula:raise ValueError('FORMULA_CONTEXT')
   query=Query(version=body.version,dataset='market_bar',as_of=body.as_of,instruments=[body.instrument_id],start=body.start,end=body.end,limit=100000)
   rows=center.fetch(query) if body.price_view=='raw' else center.adjusted_bars(query,body.anchor)
   if not rows:raise ValueError('NO_HISTORY')
   fields={key:[None if row[column] is None else float(row[column]) for row in rows] for key,column in {'O':'open','H':'high','L':'low','C':'close','V':'volume'}.items()}
   values=evaluate_formula(body.formula,fields)
   return {'version':body.version,'indicator_version':INDICATOR_VERSION,'numeric_mode':'binary64-approximate','instrument_id':body.instrument_id,'formula':body.formula,'formula_id':body.formula_id,'formula_revision':body.formula_revision,'start':body.start,'end':body.end,'as_of':body.as_of,'price_view':body.price_view,'anchor':body.anchor if body.price_view=='adjusted' else None,'dates':[row['trade_date'] for row in rows],'values':values,'returned_count':len(rows),'completeness':'COMPLETE','synthetic':True}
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
  return await work(lambda:preview_snapshot(parse_selected(raw,snapshot(),as_of),raw,as_of))
 @app.post('/api/v1/imports')
 async def import_file(request:Request):
  as_of=json_upload_headers(request)
  raw=await request.body()
  if len(raw)>PREVIEW_MAX_BYTES:raise HTTPException(413,'REQUEST_TOO_LARGE')
  def publish():
   payload=parse_selected(raw,snapshot(),as_of)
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
 async def instruments(on:str,search:str='',version_id:str='',offset:int=Parameter(default=0,ge=0,le=10000),limit:int=Parameter(default=1000,ge=1,le=1000)):
  if len(search)>80:raise ValueError('SEARCH_LIMIT')
  current,active_manifest,_=snapshot();current=version_id or current
  if not re.fullmatch(r'[a-f0-9]{32}',current):raise ValueError('VERSION_ID')
  def load():
   manifest=active_manifest if current==active_manifest.get('version') else center.verify(current,strict=True)
   if manifest.get('schema_version')!=2 or manifest.get('source')!='synthetic-m11' or manifest.get('license')!='project-test-only' or manifest.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('VERSION_DATA_SCOPE')
   master=center.master(current)
   rows=[r for r in master.instruments(on) if not search or any(search.lower() in (a['name']+' '+a['code']).lower() for a in r['aliases'])];selected=rows[offset:offset+limit];more=offset+len(selected)<len(rows)
   return {'version':current,'rows':selected,'offset':offset,'limit':limit,'total_count':len(rows),'returned_count':len(selected),'has_more':more,'completeness':'PARTIAL' if more or offset>0 else 'COMPLETE'}
  return await work(load)
 @app.get('/api/v1/pool')
 async def instrument_pool(on:str,version_id:str='',search:str='',exchange:str='',asset_type:str='',status:str='LISTED',offset:int=Parameter(default=0,ge=0,le=10000),limit:int=Parameter(default=100,ge=1,le=1000)):
  day(on)
  if status not in ['LISTED','NOT_LISTED','DELISTED','ALL']:raise ValueError('POOL_STATUS')
  if len(search)>80:raise ValueError('SEARCH_LIMIT')
  current,active_manifest,_=snapshot();current=version_id or current
  def load():
   manifest=center.verify(current,strict=True)
   if manifest.get('schema_version')!=2 or manifest.get('source')!='synthetic-m11' or manifest.get('license')!='project-test-only' or manifest.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('VERSION_DATA_SCOPE')
   master=center.master(current);rows=[]
   for r in master.instruments(on):
    if status!='ALL' and r['status']!=status:continue
    if exchange and r['exchange']!=exchange:continue
    if asset_type and r['asset_type']!=asset_type:continue
    alias=next((a for a in r['aliases'] if a['valid_from']<=on and (a['valid_to'] is None or on<a['valid_to'])),None)
    # Search only an alias effective on the requested security-master date.
    if search and (alias is None or search.casefold() not in (alias['code']+' '+alias['name']).casefold()):continue
    rows.append({'instrument_id':r['instrument_id'],'issuer_id':r['issuer_id'],'exchange':r['exchange'],'market':r['market'],'asset_type':r['asset_type'],'status':r['status'],'listed_on':r['listed_on'],'delisted_on':r['delisted_on'],'code':alias['code'] if alias else None,'name':alias['name'] if alias else None,'alias_available':alias is not None})
   page=rows[offset:offset+limit]
   return {'version':current,'source':manifest['source'],'license':manifest['license'],'quality_status':manifest['quality_status'],'synthetic':True,'coverage':'VERSIONED_SYNTHETIC_DATASET_ONLY','effective_on':on,'total_count':len(rows),'returned_count':len(page),'offset':offset,'limit':limit,'has_more':offset+len(page)<len(rows),'completeness':'PARTIAL' if offset or offset+len(page)<len(rows) else 'COMPLETE','rows':page}
  return await work(load)
 @app.post('/api/v1/screen')
 async def screen(body:ScreenRequest):
  utc(body.as_of);day(body.effective_on)
  if body.price_view=='adjusted':day(body.anchor)
  if any(c.field not in ['close','revenue','sma3'] or c.operator not in ['eq','gt','gte','lt','lte'] for c in body.conditions):raise ValueError('SCREEN_CONDITION')
  def load():
   manifest=center.verify(body.version,strict=True)
   if manifest.get('schema_version')!=2 or manifest.get('source')!='synthetic-m11' or manifest.get('license')!='project-test-only' or manifest.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('VERSION_DATA_SCOPE')
   master=center.master(body.version)
   candidates=[r for r in master.instruments(body.effective_on) if r['status']=='LISTED']
   if body.instrument_ids:
    requested=set(body.instrument_ids);candidates=[r for r in candidates if r['instrument_id'] in requested]
    if len(candidates)!=len(requested):raise ValueError('SCREEN_POOL_INSTRUMENT')
   ids=[r['instrument_id'] for r in candidates]
   q=Query(version=body.version,dataset='market_bar',as_of=body.as_of,instruments=ids,end=body.effective_on,limit=10000)
   bars=center.fetch(q) if body.price_view=='raw' else center.adjusted_bars(q,body.anchor);latest={}
   for row in bars:
    if row['instrument_id'] not in latest or row['trade_date']>latest[row['instrument_id']]['trade_date']:latest[row['instrument_id']]=row
   close_series={}
   for row in bars:close_series.setdefault(row['instrument_id'],[]).append(None if row['status']!='TRADING' or row.get('close') is None else float(row['close']))
   sma3={}
   for instrument in ids:
    values=evaluate_formula('MA(C,3)',{'C':close_series.get(instrument,[])})
    sma3[instrument]=values[-1] if values else None
   factrows=center.fetch(Query(version=body.version,dataset='facts',as_of=body.as_of,instruments=ids,limit=10000));revenue={}
   for row in factrows:
    if row.get('field')=='revenue' and row.get('scope')=='consolidated' and row.get('statement')=='income':
     key=(row['instrument_id'],row['period_end'])
     if key not in revenue or (row['revision'],row['available_at'])>(revenue[key]['revision'],revenue[key]['available_at']):revenue[key]=row
   latest_rev={}
   for (instrument,period),row in revenue.items():
    if instrument not in latest_rev or period>latest_rev[instrument]['period_end']:latest_rev[instrument]=dict(row,period_end=period)
   def value_for(i,field):
    if field=='sma3':return None if sma3.get(i) is None else Decimal(str(sma3[i]))
    row=latest.get(i) if field=='close' else latest_rev.get(i)
    if field=='close' and row and row['status']=='TRADING' and row.get('close') is not None:return Decimal(str(row['close']))
    if field=='revenue' and row and row.get('value') is not None:
     if row.get('currency')!='CNY' or row.get('unit') not in ['CNY','CNY_1000']:raise ValueError('SCREEN_REVENUE_UNIT')
     amount=Decimal(str(row['value']))
     return amount*Decimal(1000) if row['unit']=='CNY_1000' else amount
    return None
   def passes(v,c):
    if v is None:return False
    return {'eq':v==c.value,'gt':v>c.value,'gte':v>=c.value,'lt':v<c.value,'lte':v<=c.value}[c.operator]
   result=[]
   for r in candidates:
    i=r['instrument_id'];vals={c.field:value_for(i,c.field) for c in body.conditions};matches=[passes(vals[c.field],c) for c in body.conditions]
    ok=all(matches) if body.combine=='AND' else any(matches)
    if ok:
     a=next((a for a in r['aliases'] if a['valid_from']<=body.effective_on and (a['valid_to'] is None or body.effective_on<a['valid_to'])),None)
     result.append({'instrument_id':i,'issuer_id':r['issuer_id'],'exchange':r['exchange'],'asset_type':r['asset_type'],'code':a['code'] if a else None,'name':a['name'] if a else None,'close':value_for(i,'close'),'sma3':value_for(i,'sma3'),'revenue':value_for(i,'revenue'),'revenue_unit':'CNY','history_date':latest.get(i,{}).get('trade_date'),'revenue_period':latest_rev.get(i,{}).get('period_end')})
   result.sort(key=lambda r:(r.get(body.sort_by) is None,r.get(body.sort_by) if r.get(body.sort_by) is not None else '',r['instrument_id']),reverse=body.descending)
   for row in result:
    for key in ['close','sma3','revenue']:
     if row[key] is not None:row[key]=format(row[key].normalize(),'f')
   return {'version':body.version,'source':manifest['source'],'license':manifest['license'],'quality_status':manifest['quality_status'],'synthetic':True,'coverage':'VERSIONED_SYNTHETIC_DATASET_ONLY','as_of':body.as_of,'effective_on':body.effective_on,'price_view':body.price_view,'anchor':body.anchor if body.price_view=='adjusted' else None,'combine':body.combine,'conditions':[c.model_dump(mode='json') for c in body.conditions],'financial_unit_policy':'revenue normalized to CNY','returned_count':len(result),'completeness':'COMPLETE','missing_policy':'UNKNOWN_DOES_NOT_MATCH','rows':result}
  return await work(load)
 @app.get('/api/v1/formulas')
 async def formula_list():
  rows=await work(formulas.list);return {'formulas':rows,'count':len(rows)}
 @app.post('/api/v1/formulas')
 async def formula_create(body:FormulaSave):
  if body.expected_revision is not None:raise ValueError('FORMULA_CREATE_REVISION')
  evaluate_formula(body.expression,{'C':[1.0,2.0,3.0]})
  return await work(lambda:formulas.save(None,body.name,body.expression,INDICATOR_VERSION))
 @app.put('/api/v1/formulas/{formula_id}')
 async def formula_update(formula_id:str,body:FormulaSave):
  if body.expected_revision is None:raise ValueError('FORMULA_EXPECTED_REVISION')
  evaluate_formula(body.expression,{'C':[1.0,2.0,3.0]})
  return await work(lambda:formulas.save(formula_id,body.name,body.expression,INDICATOR_VERSION,body.expected_revision))
 @app.delete('/api/v1/formulas/{formula_id}')
 async def formula_delete(formula_id:str,body:FormulaDelete):
  await work(lambda:formulas.delete(formula_id,body.expected_revision));return {'deleted':True,'id':formula_id}
 @app.get('/api/v1/screens')
 async def screen_list():
  rows=await work(screens.list);return {'screens':rows,'count':len(rows)}
 @app.post('/api/v1/screens')
 async def screen_create(body:ScreenSave):
  if body.expected_revision is not None:raise ValueError('SCREEN_CREATE_REVISION')
  return await work(lambda:screens.save(None,body.name,body.definition.model_dump(mode='json')))
 @app.put('/api/v1/screens/{screen_id}')
 async def screen_update(screen_id:str,body:ScreenSave):
  if body.expected_revision is None:raise ValueError('SCREEN_EXPECTED_REVISION')
  return await work(lambda:screens.save(screen_id,body.name,body.definition.model_dump(mode='json'),body.expected_revision))
 @app.delete('/api/v1/screens/{screen_id}')
 async def screen_delete(screen_id:str,body:FormulaDelete):
  await work(lambda:screens.delete(screen_id,body.expected_revision));return {'deleted':True,'id':screen_id}
 @app.get('/api/v1/research-runs')
 async def research_run_list(limit:int=Parameter(default=50,ge=1,le=100),offset:int=Parameter(default=0,ge=0,le=10000)):
  result=await work(lambda:research_runs.list(limit,offset));return {**result,'count':len(result['runs'])}
 @app.get('/api/v1/research-runs/{run_id}')
 async def research_run_get(run_id:str):return await work(lambda:research_runs.get(run_id))
 @app.post('/api/v1/research-runs')
 async def research_run_create(body:ResearchRunCreate):
  import datetime
  started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
  result=await screen(body.definition)
  return await work(lambda:research_runs.create(body.name,body.definition.model_dump(mode='json'),result,started_at=started_at))
 @app.post('/api/v1/research-runs/{run_id}/replay')
 async def research_run_replay(run_id:str):
  import datetime
  original=await work(lambda:research_runs.get(run_id));definition=ScreenRequest.model_validate(original['definition']);started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z');result=await screen(definition)
  name=original['name'][:70]+'（复现）';replay=await work(lambda:research_runs.create(name,original['definition'],result,run_id,started_at))
  return {'original_run_id':run_id,'replay':replay,'matches_original':replay['result']==original['result']}
 async def execute_backtest(body:BacktestDefinition):
  day(body.start);day(body.end);as_of=utc(body.as_of)
  if body.start>body.end:raise ValueError('BACKTEST_DATE_RANGE')
  def load():
   manifest=center.verify(body.version,strict=True)
   if manifest.get('schema_version')!=2 or manifest.get('source')!='synthetic-m11' or manifest.get('license')!='project-test-only' or manifest.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('VERSION_DATA_SCOPE')
   master=center.master(body.version)
   start_item=next((row for row in master.instruments(body.start) if row['instrument_id']==body.instrument_id),None)
   end_item=next((row for row in master.instruments(body.end) if row['instrument_id']==body.instrument_id),None)
   listed_start=bool(start_item and start_item['status']=='LISTED' and start_item['asset_type']=='equity')
   listed_end=bool(end_item and end_item['status']=='LISTED' and end_item['asset_type']=='equity')
   if not listed_start or not listed_end:raise ValueError('BACKTEST_INSTRUMENT_SCOPE')
   actions=center.fetch(Query(version=body.version,dataset='actions',as_of=as_of,instruments=[body.instrument_id],start=body.start,end=body.end,limit=10000))
   if actions:raise ValueError('BACKTEST_CORPORATE_ACTION_UNSUPPORTED')
   bars=center.fetch(Query(version=body.version,dataset='market_bar',as_of=as_of,instruments=[body.instrument_id],start=body.start,end=body.end,limit=10000))
   expected=[on for on in manifest.get('calendar',[]) if body.start<=on<=body.end]
   if not expected or [row['trade_date'] for row in bars]!=expected:raise ValueError('BACKTEST_BAR_COVERAGE')
   result=simulate_single_asset(instrument_id=body.instrument_id,bars=bars,formula=body.formula,initial_cash=body.initial_cash,quantity=body.quantity,commission_per_fill=body.commission_per_fill,version=body.version,as_of=as_of)
   return {**result,'source':manifest['source'],'license':manifest['license'],'quality_status':manifest['quality_status'],'synthetic':True,'coverage':'VERSIONED_SYNTHETIC_DATASET_ONLY'}
  return await work(load)
 @app.get('/api/v1/backtest-runs')
 async def backtest_run_list(limit:int=Parameter(default=50,ge=1,le=100),offset:int=Parameter(default=0,ge=0,le=10000)):
  result=await work(lambda:backtest_runs.list(limit,offset));return {**result,'count':len(result['runs'])}
 @app.get('/api/v1/backtest-runs/{run_id}')
 async def backtest_run_get(run_id:str):return await work(lambda:backtest_runs.get(run_id))
 @app.get('/api/v1/backtest-runs/{run_id}/ledger-audit')
 async def backtest_run_ledger_audit(run_id:str):
  from pfrt.datasets.backtest_ledger_audit import audit_backtest_run
  def audit():
   try:run=backtest_runs.get(run_id)
   except ValueError as exc:
    if str(exc)=='BACKTEST_RUN_NOT_FOUND':raise HTTPException(404,'BACKTEST_RUN_NOT_FOUND') from None
    raise
   try:return audit_backtest_run(run)
   except ValueError as exc:raise HTTPException(422,str(exc)) from None
  return await work(audit)
 @app.post('/api/v1/backtest-runs')
 async def backtest_run_create(body:BacktestRunCreate):
  import datetime
  started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
  result=await execute_backtest(body.definition)
  return await work(lambda:backtest_runs.create(body.name,body.definition.model_dump(mode='json'),result,started_at=started_at))
 @app.post('/api/v1/backtest-runs/{run_id}/replay')
 async def backtest_run_replay(run_id:str):
  import datetime
  original=await work(lambda:backtest_runs.get(run_id));definition=BacktestDefinition.model_validate(original['definition']);started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z');result=await execute_backtest(definition)
  name=original['name'][:70]+'（复现）';replay=await work(lambda:backtest_runs.create(name,original['definition'],result,run_id,started_at))
  return {'original_run_id':run_id,'replay':replay,'matches_original':replay['result']==original['result']}
 @app.get('/api/v1/calendar',response_model=CalendarResponse)
 async def calendar(on:str):
  current,manifest,master=snapshot()
  return {'version':current,'sessions':manifest['sessions'],'previous':master.adjacent(on,'previous'),'next':master.adjacent(on,'next')}
 @app.get('/api/v1/preferences',response_model=PreferenceResponse)
 async def preference():return await work(prefs.load)
 @app.put('/api/v1/preferences',response_model=PreferenceResponse)
 async def save(body:Save):return await work(lambda:prefs.save(body.workspace,body.expected_revision))
 @app.on_event('shutdown')
 async def close():
  worker=app.state.local_worker;thread=app.state.local_worker_thread
  if worker is not None and thread is not None:
   worker.stop();thread.join();app.state.local_worker_thread=None
  pool.shutdown(wait=True)
 return app
