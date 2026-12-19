from pathlib import Path
import os,asyncio,json,secrets,time
from fastapi import FastAPI,Request,HTTPException,WebSocket
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from round4.core.data import Store,fixture
from round4.core.indicators import calc,VERSION
from round4.core.backtest import simulate
ROOT=Path(os.environ['PFRT_M04_DATA']);TOKEN=os.environ['PFRT_M04_TOKEN'];store=Store(ROOT);version=store.publish(fixture());app=FastAPI()
ORIGINS={'http://127.0.0.1:5184','tauri://localhost','http://tauri.localhost'}
app.add_middleware(CORSMiddleware,allow_origins=list(ORIGINS),allow_methods=['GET','POST'],allow_headers=['Authorization','Content-Type'])
@app.middleware('http')
async def protect(req:Request,call_next):
 if req.method!='OPTIONS' and (req.headers.get('authorization')!='Bearer '+TOKEN or req.headers.get('origin') not in ORIGINS):return JSONResponse({'code':'AUTH_REQUIRED'},status_code=401)
 if req.headers.get('host') not in {'127.0.0.1:8784'}:return JSONResponse({'code':'HOST_DENIED'},status_code=403)
 try:return await call_next(req)
 except ValueError as e:return JSONResponse({'code':str(e)},status_code=422)
def quotes(seq=0):
 return [dict(instrument_id=f'SYN{i:05}',price=round(10+(i*17)%10000/100+(seq%10)/100,2),change=seq%10,volume=1000+i,**{f'synthetic_{j}':(i*13+j)%1000 for j in range(27)}) for i in range(10000)]
@app.get('/api/v1/snapshot')
def snapshot():return dict(version=version,synthetic=True,source='synthetic-m04-v1',license='project-test-only',rows=quotes(),schema_version=1)
@app.get('/api/v1/bars/{instrument}')
def bars(instrument:str):
 rows=store.query(version,'bars',instrument=instrument);closes=[r['close'] for r in rows];ma=calc('MA',closes,3)
 return jsonable_encoder(dict(version=version,indicator_version=VERSION,rows=rows,ma=ma))
@app.get('/api/v1/facts')
def facts(as_of:str):return jsonable_encoder(dict(version=version,rows=store.query(version,'facts',as_of)))
@app.post('/api/v1/backtests')
async def backtest(req:Request):
 body=await req.json();result=simulate(store,version,body);run=secrets.token_hex(12);(ROOT/(run+'.json')).write_text(json.dumps(jsonable_encoder(result),indent=2));return jsonable_encoder(dict(run_id=run,result=result))
@app.websocket('/api/v1/ws')
async def ws(socket:WebSocket):
 protocols=socket.headers.get('sec-websocket-protocol','').split(', ')
 if socket.headers.get('origin') not in ORIGINS or TOKEN not in protocols:await socket.close(code=1008);return
 await socket.accept(subprotocol='pfrt');seq=0
 try:
  while True:
   await socket.send_json(dict(version=version,sequence=seq,generated_at=time.time(),rows=quotes(seq)[:1000]));seq+=1;await asyncio.sleep(1)
 except Exception:pass
