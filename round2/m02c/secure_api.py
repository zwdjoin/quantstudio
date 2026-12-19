"""M0.2-C synthetic-only loopback service. No real account or credential store."""
from pathlib import Path
from contextlib import asynccontextmanager
import asyncio,fcntl,json,os,secrets,stat,time,uuid
from fastapi import FastAPI,Request,WebSocket
from fastapi.responses import JSONResponse
RUNTIME=Path(os.environ['PFRT_RUNTIME_DIR']);PORT=int(os.environ.get('PFRT_PORT','8766'));TTL=int(os.environ.get('PFRT_SESSION_TTL_SECONDS','120'));TEST=os.environ.get('PFRT_TEST_MODE')=='1'
SESSION={};PREVIOUS=[];EVENTS=[];CONTROL={'close':False};EPOCH=uuid.uuid4().hex
ORIGINS={'tauri://localhost','http://tauri.localhost'}
def rotate(allow_overlap=False):
 now=time.time();new={'token':secrets.token_urlsafe(32),'expires_at':now+TTL,'epoch':EPOCH}
 tmp=RUNTIME/('session-'+uuid.uuid4().hex+'.tmp');fd=os.open(str(tmp),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w') as f:json.dump(new,f);f.flush();os.fsync(f.fileno())
 # Persist and atomically publish credentials before switching accepted current state.
 os.replace(tmp,RUNTIME/'session.json')
 old=dict(SESSION)
 PREVIOUS[:]=[x for x in PREVIOUS if x['expires_at']>now] if allow_overlap else []
 if allow_overlap and old.get('expires_at',0)>now:
  PREVIOUS.append({'token':old['token'],'expires_at':min(old['expires_at'],now+2)})
 PREVIOUS[:]=PREVIOUS[-64:];SESSION.clear();SESSION.update(new)
def valid(token):
 if not token:return False
 now=time.time()
 return (now<SESSION.get('expires_at',0) and secrets.compare_digest(token,SESSION.get('token',''))) or any(now<x['expires_at'] and secrets.compare_digest(token,x['token']) for x in PREVIOUS)
async def renew():
 while True:
  await asyncio.sleep(.5)
  if SESSION['expires_at']-time.time()<TTL/4:rotate(allow_overlap=True)
@asynccontextmanager
async def lifespan(app):
 if RUNTIME.is_symlink():raise RuntimeError('runtime must be a real directory')
 RUNTIME.mkdir(parents=True,exist_ok=True);os.chmod(RUNTIME,0o700)
 fd=os.open(str(RUNTIME/'backend.lock'),os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
 try:
  fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);rotate();task=asyncio.create_task(renew());yield
 finally:
  if 'task' in locals():task.cancel()
  os.close(fd)
app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
@app.middleware('http')
async def security(req:Request,next):
 origin=req.headers.get('origin');host=req.headers.get('host','');base=host.split(':')[0]
 if base not in {'127.0.0.1','localhost'} or origin and origin not in ORIGINS:return JSONResponse({'error':'forbidden'},403)
 cors={'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Headers':'Authorization,Content-Type','Access-Control-Allow-Methods':'GET,POST,OPTIONS'} if origin else {}
 if req.method=='OPTIONS':return JSONResponse({},200,headers=cors)
 token=req.headers.get('authorization','').removeprefix('Bearer ')
 if not req.headers.get('authorization','').startswith('Bearer ') or not valid(token):return JSONResponse({'error':'unauthorized'},401,headers=cors)
 if req.method in {'POST','PUT','PATCH'}:
  if req.headers.get('content-type','').split(';')[0]!='application/json':return JSONResponse({'error':'json required'},415,headers=cors)
  try:length=int(req.headers.get('content-length','-1'))
  except ValueError:length=-1
  if length<0:return JSONResponse({'error':'length required'},411,headers=cors)
  if length>16384:return JSONResponse({'error':'body limit'},413,headers=cors)
  body=await req.body()
  if len(body)>16384:return JSONResponse({'error':'body limit'},413,headers=cors)
 response=await next(req)
 response.headers['Cache-Control']='no-store'
 for k,v in cors.items():response.headers[k]=v
 return response
@app.get('/api/v1/health')
async def health():return {'schema_version':1,'pid':os.getpid(),'epoch':EPOCH,'synthetic':True}
@app.get('/api/v1/snapshot')
async def snapshot():return {'schema_version':1,'epoch':EPOCH,'sequence':-1}
@app.post('/api/v1/session/rotate')
async def rotate_api():rotate();return {'rotated':True}
@app.post('/api/v1/client-event')
async def event(req:Request):
 data=await req.json();EVENTS.append({k:data.get(k) for k in ['client_id','kind','native','epoch','sequence','backend_pid','delay_ms','visibility','client_time_ms','trigger_kind','trigger_at_ms','recovery_at_ms','recovery_elapsed_ms']});EVENTS[:]=EVENTS[-2000:];return {'accepted':True}
@app.get('/api/v1/events')
async def events():return EVENTS
@app.get('/api/v1/control')
async def control():return {'close':CONTROL['close'] if TEST else False}
@app.post('/api/v1/test/control')
async def test_control(req:Request):
 if not TEST:return JSONResponse({'error':'not found'},404)
 data=await req.json();CONTROL['close']=bool(data.get('close',False))
 if data.get('auto_rotate'):rotate(allow_overlap=True)
 if data.get('expire'):SESSION['expires_at']=time.time()-1
 return {'accepted':True}
@app.get('/api/v1/files/{name:path}')
async def file_read(name:str):
 root=RUNTIME/'files';candidate=root/name
 if '..' in Path(name).parts or Path(name).is_absolute():return JSONResponse({'error':'forbidden'},403)
 try:
  if not candidate.resolve().is_relative_to(root.resolve()):return JSONResponse({'error':'forbidden'},403)
  for part in [candidate,*candidate.parents]:
   if part==root:break
   if part.is_symlink():return JSONResponse({'error':'forbidden'},403)
  fd=os.open(candidate,os.O_RDONLY|os.O_NOFOLLOW)
  with os.fdopen(fd,'r') as f:return {'text':f.read(4096)}
 except FileNotFoundError:return JSONResponse({'error':'not found'},404)
@app.websocket('/api/v1/ws')
async def ws(w:WebSocket):
 protocols=[x.strip() for x in w.headers.get('sec-websocket-protocol','').split(',')];token=protocols[1] if len(protocols)==2 and protocols[0]=='pfrt' else ''
 if w.headers.get('origin') not in ORIGINS|{None} or w.headers.get('host','').split(':')[0] not in {'127.0.0.1','localhost'} or not valid(token):await w.close(code=1008);return
 await w.accept(subprotocol='pfrt');seq=0
 try:
  while valid(token):
   await w.send_json({'schema_version':1,'epoch':EPOCH,'sequence':seq});seq+=1;await asyncio.sleep(.5)
  await w.close(code=1008)
 except Exception:pass
