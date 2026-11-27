from file_hash import sha256_file
from pathlib import Path
import os,sys,subprocess,json,time,urllib.request,urllib.error,hashlib,psutil
C=Path(__file__).resolve().parent;D=C.parent;PY=D/'.venv/bin/python';LIVE=C/'runtime/live';PORT=8766

def session():return json.loads((LIVE/'session.json').read_text())
def http(path='/health',payload=None,token=None,headers=None,timeout=2):
 implicit_token=token is None
 if token is None:token=session()['token']
 hdr={'Authorization':'Bearer '+token}
 if payload is not None:hdr['Content-Type']='application/json'
 if headers:hdr.update(headers)
 data=None if payload is None else json.dumps(payload).encode()
 try:
  with urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{PORT}/api/v1'+path,headers=hdr,data=data),timeout=timeout) as f:return json.load(f)
 except urllib.error.HTTPError as ex:
  if implicit_token and ex.code==401:return http(path,payload,token=session()['token'],headers=headers,timeout=timeout)
  raise
def start_backend():
 LIVE.mkdir(parents=True,exist_ok=True);LIVE.chmod(0o700);env=os.environ.copy();env.update(PFRT_RUNTIME_DIR=str(LIVE),PFRT_PORT=str(PORT),PFRT_TEST_MODE='1',PFRT_SESSION_TTL_SECONDS='120');f=open(C/'results/secure-runtime.log','a');p=subprocess.Popen([str(PY),'-B','-m','uvicorn','secure_api:app','--host','127.0.0.1','--port',str(PORT),'--no-access-log'],cwd=C,env=env,stdout=f,stderr=f);f.close()
 for _ in range(100):
  if p.poll() is not None:raise RuntimeError('secure backend startup failed')
  try:
   if http()['pid']==p.pid:return p
  except (OSError,ValueError):pass
  time.sleep(.05)
 p.terminate();p.wait(timeout=5);raise RuntimeError('secure backend startup timeout')
def app_exe(app):return next((app/'Contents/MacOS').iterdir()).resolve()
def launch(app,background=False):
 exe=app_exe(app);old=set(psutil.pids());cmd=['open','-n',*(['-g'] if background else []),'--env','PFRT_RUNTIME_DIR='+str(LIVE),str(app)];p=subprocess.run(cmd,capture_output=True,text=True,timeout=15)
 if p.returncode:raise RuntimeError('normal open rejected '+p.stderr)
 for _ in range(120):
  for proc in psutil.process_iter(['pid','exe']):
   try:
    if proc.pid not in old and proc.exe()==str(exe):return proc
   except (psutil.NoSuchProcess,psutil.AccessDenied):pass
  time.sleep(.1)
 raise RuntimeError('normal open did not produce native process')
def wait_native(timeout=15,client_id=None,after_count=0):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  try:
   ev=http('/events');connected=[x for x in ev if x.get('kind')=='connected' and x.get('native') and (not client_id or x.get('client_id')==client_id)]
   if len(connected)>after_count:return connected[-1]
  except OSError:pass
  time.sleep(.1)
 raise AssertionError('native secure event timeout')
def stop(p):
 try:
  if isinstance(p,subprocess.Popen):
   if p.poll() is None:p.terminate();p.wait(timeout=8)
  elif p and p.is_running():p.terminate();p.wait(timeout=8)
 except psutil.NoSuchProcess:pass

def treehash(root):return {str(p.relative_to(root)):sha256_file(p) for p in root.rglob('*') if p.is_file()}
def record(p,x):
 tmp=p.with_name(p.name+'.tmp-'+str(os.getpid()));tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');os.replace(tmp,p)
