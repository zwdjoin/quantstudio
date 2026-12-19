from pathlib import Path
from round4.core.research import screen, save, runs
from pydantic import BaseModel, ConfigDict, Field
import os,asyncio,json,secrets,time
from fastapi import FastAPI,Request,HTTPException,WebSocket
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from round4.core.data import Store,fixture
from round4.core.indicators import calc,evaluate,VERSION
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
def snapshot():return dict(version=version,synthetic=True,source='synthetic-m04-v1',license='project-test-only',calendar=store.manifest(version)["calendar"],rows=quotes(),schema_version=1)
@app.get('/api/v1/bars/{instrument}')
def bars(instrument:str):
 rows=store.query(version,'bars',instrument=instrument);closes=[r['close'] for r in rows];ma=calc('MA',closes,3)
 return jsonable_encoder(dict(version=version,indicator_version=VERSION,rows=rows,ma=ma))
class FormulaRequest(BaseModel):
 model_config=ConfigDict(strict=True,extra='forbid')
 version:str
 instrument_id:str=Field(min_length=1,max_length=64,pattern=r'^[A-Za-z0-9._-]+$')
 formula:str=Field(min_length=1,max_length=4096)
@app.post('/api/v1/indicators/evaluate')
def evaluate_indicator(body:FormulaRequest):
 if body.version!=version:raise HTTPException(409,'SNAPSHOT_CHANGED')
 rows=store.query(version,'bars',instrument=body.instrument_id)
 if not rows:raise HTTPException(404,'UNKNOWN_INSTRUMENT')
 fields={key:[row[column] for row in rows] for key,column in
         {'O':'open','H':'high','L':'low','C':'close','V':'volume'}.items()}
 values=evaluate(body.formula,fields)
 return jsonable_encoder(dict(version=version,indicator_version=VERSION,
        instrument_id=body.instrument_id,formula=body.formula,
        dates=[row['date'] for row in rows],values=values))
@app.get('/api/v1/facts')
def facts(as_of:str):return jsonable_encoder(dict(version=version,rows=store.query(version,'facts',as_of)))
@app.post('/api/v1/backtests')
async def backtest(req:Request):
 body=await req.json()
 try:
  result=simulate(store,version,body)
 except (KeyError,TypeError,AttributeError,ArithmeticError):
  raise ValueError('INVALID_CONFIG')
 return save(ROOT,jsonable_encoder(result))


class Screen(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    version: str
    date: str
    window: int


class Experiment(Screen):
    instrument_id: str
    quantity: int = Field(gt=0, le=1000000)
    initial_cash: int = Field(gt=0, le=10**12)
    fee_bps: int = Field(ge=0, le=10000)


@app.post('/api/v1/screen')
def select(body: Screen):
    if body.version != version:
        raise HTTPException(409, 'SNAPSHOT_CHANGED')
    return screen(store, version, body.date, body.window)


@app.post('/api/v1/research')
def research(body: Experiment):
    selection = select(body)
    if not any(m['instrument_id'] == body.instrument_id for m in selection['matches']):
        raise ValueError('NOT_SELECTED')
    signal = dict(date=body.date, instrument_id=body.instrument_id, quantity=body.quantity)
    config = dict(initial_cash=body.initial_cash, fee_rate=body.fee_bps / 10000,
                  lot=1, rule_version='synthetic-long-only-v1', signals=[signal])
    result = simulate(store, version, config)
    result['selection'] = selection
    return save(ROOT, jsonable_encoder(result))


@app.get('/api/v1/runs')
def history():
    return [p.stem for p in runs(ROOT)]


@app.get('/api/v1/runs/{run}')
def reopen(run: str):
    for path in runs(ROOT):
        if path.stem == run:
            return dict(run_id=run, result=json.loads(path.read_text()))
    raise HTTPException(404, 'UNKNOWN_RUN')


@app.websocket('/api/v1/ws')
async def ws(socket:WebSocket):
 protocols=socket.headers.get('sec-websocket-protocol','').split(', ')
 if socket.headers.get('origin') not in ORIGINS or TOKEN not in protocols:await socket.close(code=1008);return
 await socket.accept(subprotocol='pfrt');seq=0
 try:
  while True:
   await socket.send_json(dict(version=version,sequence=seq,generated_at=time.time(),rows=quotes(seq)[:1000]));seq+=1;await asyncio.sleep(1)
 except Exception:pass
