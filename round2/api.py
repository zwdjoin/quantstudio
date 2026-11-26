"""Synthetic-only loopback API; no accounts or real credentials."""
import asyncio,os,secrets
from fastapi import FastAPI,Request,WebSocket
from fastapi.responses import JSONResponse
app=FastAPI(); TOKEN='synthetic-only'; EVENTS=[]
ALLOWED={'tauri://localhost','http://tauri.localhost','http://127.0.0.1:5173'}
@app.middleware('http')
async def auth(request:Request,next):
 origin=request.headers.get('origin'); host=request.headers.get('host','').split(':')[0]
 if host not in {'127.0.0.1','localhost'} or origin and origin not in ALLOWED: return JSONResponse({'error':'forbidden'},403)
 headers={'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Headers':'Authorization,Content-Type','Access-Control-Allow-Methods':'GET,POST,OPTIONS'} if origin else {}
 if request.method=='OPTIONS': return JSONResponse({},200,headers=headers)
 if not secrets.compare_digest(request.headers.get('authorization',''),'Bearer '+TOKEN): return JSONResponse({'error':'unauthorized'},401,headers=headers)
 response=await next(request)
 for k,v in headers.items(): response.headers[k]=v
 return response
@app.get('/api/v1/health')
async def health(): return {'schema_version':1,'pid':os.getpid(),'synthetic':True}
@app.post('/api/v1/client-event')
async def event(request:Request):
 data=await request.json(); EVENTS.append({k:data.get(k) for k in ['native','user_agent','ws','rest']}); return {'accepted':True}
@app.get('/api/v1/events')
async def events(): return EVENTS
@app.websocket('/api/v1/ws')
async def ws(w:WebSocket):
 protocols=[x.strip() for x in w.headers.get('sec-websocket-protocol','').split(',')]
 if w.headers.get('origin') not in ALLOWED|{None} or w.headers.get('host','').split(':')[0] not in {'127.0.0.1','localhost'} or TOKEN not in protocols:
  await w.close(code=1008); return
 await w.accept(subprotocol='pfrt')
 for i in range(3):
  await w.send_json({'schema_version':1,'sequence':i,'synthetic':True}); await asyncio.sleep(.05)
 await w.close()
