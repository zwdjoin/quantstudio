from pathlib import Path
import asyncio,json,os,subprocess,sys,time,socket,datetime,urllib.request,urllib.error
import websockets
R=Path(__file__).resolve().parent; P=None; cases=[]; auth={'Authorization':'Bearer <REDACTED_TOKEN>'}
def request(path='/api/v1/health',headers=auth):
 return urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8765'+path,headers=headers),timeout=2)
def start():
 log=open(R/'results/api-runtime.log','a'); p=subprocess.Popen([sys.executable,'-B','-m','uvicorn','api:app','--host','127.0.0.1','--port','8765','--no-access-log'],cwd=R,stdout=log,stderr=log); log.close()
 for _ in range(100):
  if p.poll() is not None: raise RuntimeError('backend startup failed')
  try:
   with request() as f: value=json.load(f)
   if value['pid']==p.pid: return p
  except (OSError,ValueError): pass
  time.sleep(.05)
 p.terminate(); p.wait(timeout=5); raise RuntimeError('backend timeout')
async def stream(protocols):
 async with websockets.connect('ws://127.0.0.1:8765/api/v1/ws',subprotocols=protocols,open_timeout=3) as w:
  return [json.loads(await w.recv())['sequence'] for _ in range(3)]
def case(id,expected,fn):
 try: actual=fn(); cases.append({'id':id,'status':'PASS','expected':expected,'actual':actual})
 except Exception as ex: cases.append({'id':id,'status':'FAIL','expected':expected,'actual':repr(ex)})
def deny():
 values=[]
 for headers in [{},{'Authorization':'Bearer wrong'},{**auth,'Origin':'https://evil.invalid'},{**auth,'Host':'evil.invalid'}]:
  try: request(headers=headers); raise AssertionError('unauthorized access')
  except urllib.error.HTTPError as ex: values.append(ex.code)
 assert values==[401,401,403,403],values
 try: asyncio.run(stream(['pfrt','wrong'])); raise AssertionError('WS unauthorized')
 except websockets.exceptions.InvalidStatus as ex: assert ex.response.status_code==403
 return {'rest_denials':values,'ws_unauthorized':403}
if __name__=='__main__':
 stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ'); probe=socket.socket();probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
 try: probe.bind(('127.0.0.1',8765))
 except OSError: raise SystemExit('BLOCKED: port8765 already occupied; will not terminate existing service')
 finally: probe.close()
 try:
  t=time.perf_counter(); P=start(); elapsed=(time.perf_counter()-t)*1000
  case('rest','authorized schema1',lambda: json.load(request()))
  case('auth','401/403 for bad credentials,Host,Origin; WS403',deny)
  def ws():
   value=asyncio.run(stream(['pfrt','synthetic-only'])); assert value==[0,1,2]; return value
  case('websocket','ordered schema1 sequences0,1,2',ws)
  case('reconnect','new WebSocket reconnect returns complete snapshot stream',ws)
  def duplicate():
   q=subprocess.Popen([sys.executable,'-B','-m','uvicorn','api:app','--host','127.0.0.1','--port','8765','--no-access-log'],cwd=R,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   code=q.wait(timeout=10); assert code!=0; assert json.load(request())['pid']==P.pid; return {'second_exit':code,'original_alive':True}
  case('duplicate','second backend fails, original healthy',duplicate)
  def crash():
   global P
   old=P.pid; P.kill(); code=P.wait(timeout=5); P=start(); assert json.load(request())['pid']!=old; ws(); return {'crash_exit':code,'restart_pid':P.pid}
  case('crash','kill/restart and WS restored',crash)
  # Native launch only if an actual packaged app exists.
  apps=list((R/'desktop/target/release/bundle/macos').glob('*.app'))
  if apps:
   import psutil
   exe=next((apps[0]/'Contents/MacOS').iterdir()); t=time.perf_counter(); native=subprocess.Popen([str(exe)],cwd=R,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); metrics=[]; observed=[]
   try:
    for _ in range(300):
     if native.poll() is not None: break
     pr=psutil.Process(native.pid); metrics.append({'rss':pr.memory_info().rss,'cpu_seconds':sum(pr.cpu_times()[:2])})
     observed=json.load(request('/api/v1/events'))
     if any(x.get('native') and x.get('rest') and x.get('ws') for x in observed): break
     time.sleep(.05)
    startup=(time.perf_counter()-t)*1000
    ok=any(x.get('native') and x.get('rest') and x.get('ws') for x in observed)
    cases.append({'id':'native_launch','status':'PASS' if ok else 'FAIL','expected':'packaged native Tauri window sends REST/WS event with native runtime marker','actual':{'startup_ms':startup,'events':observed,'peak_sampled_main_process_rss_bytes':max([m['rss'] for m in metrics],default=None),'main_process_cpu_seconds':metrics[-1]['cpu_seconds'] if metrics else None,'limitations':'excludes WebKit helper process memory;50ms sampling; no sustained CPU%'}})
   finally:
    if native.poll() is None: native.terminate()
    native.wait(timeout=10)
   case('lifecycle','backend remains after native process exits',lambda:json.load(request()))
  else:
   cases.extend([{'id':k,'status':'BLOCKED','actual':'native app not built yet'} for k in ['native_launch','lifecycle']])
  cases.extend([{'id':'package','status':'PASS' if apps else 'BLOCKED','actual':[str(x) for x in apps]},{'id':'resources','status':'NOT_RUN','actual':'this regression samples main process only; whole-app resource test executed separately by native_completion_test.py'}])
 finally:
  if P and P.poll() is None: P.terminate(); P.wait(timeout=5)
  (R/'results'/('API_NATIVE_'+stamp+'.json')).write_text(json.dumps({'backend_start_ms':elapsed if 'elapsed' in locals() else None,'cases':cases},ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(cases,ensure_ascii=False,indent=2)); sys.exit(1 if any(c['status']=='FAIL' for c in cases) else 2 if any(c['status'] in {'BLOCKED','NOT_RUN'} for c in cases) else 0)
