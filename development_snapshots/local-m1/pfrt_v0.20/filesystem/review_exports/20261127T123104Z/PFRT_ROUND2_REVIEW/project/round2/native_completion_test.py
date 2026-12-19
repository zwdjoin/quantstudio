"""Actual packaged WKWebView reconnect and coalition resource measurements."""
from pathlib import Path
import ctypes,json,os,subprocess,sys,time,datetime,socket,urllib.request,threading,traceback,statistics
import psutil
R=Path(__file__).resolve().parent; auth={'Authorization':'Bearer <REDACTED_TOKEN>'}; RECORD=[]; SAMPLES=[]; STOP=threading.Event(); BACKEND=None; NATIVE=None
lib=ctypes.CDLL('/usr/lib/libproc.dylib',use_errno=True); lib.proc_pidinfo.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_uint64,ctypes.c_void_p,ctypes.c_int];lib.proc_pidinfo.restype=ctypes.c_int
class Coalition(ctypes.Structure):_fields_=[('ids',ctypes.c_uint64*2),('reserved',ctypes.c_uint64*3)]
def coalition(pid):
 info=Coalition(); n=lib.proc_pidinfo(pid,20,0,ctypes.byref(info),ctypes.sizeof(info))
 if n!=ctypes.sizeof(info):return None
 return list(info.ids)
def http(path='/health',payload=None):
 data=None if payload is None else json.dumps(payload).encode();headers={**auth,'Content-Type':'application/json'}
 with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8765/api/v1'+path,headers=headers,data=data),timeout=2) as f:return json.load(f)
def backend():
 f=open(R/'results/native-completion-runtime.log','a');p=subprocess.Popen([sys.executable,'-B','-m','uvicorn','api:app','--host','127.0.0.1','--port','8765','--no-access-log'],cwd=R,stdout=f,stderr=f);f.close()
 for _ in range(100):
  if p.poll() is not None:raise RuntimeError('backend startup failed')
  try:
   if http()['pid']==p.pid:return p
  except OSError:pass
  time.sleep(.05)
 p.terminate();p.wait(timeout=5);raise RuntimeError('backend startup timeout')
def wait_event(predicate,timeout=15):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  try:
   ev=http('/events')
   if predicate(ev):return ev
  except OSError:pass
  time.sleep(.1)
 raise AssertionError('native event expectation timed out')
def sample(group):
 while not STOP.is_set():
  now=time.monotonic();rows=[]
  for p in psutil.process_iter(['pid','name','ppid','create_time']):
   try:
    co=coalition(p.pid)
    if co and co[0]==group:
     rows.append({'pid':p.pid,'ppid':p.ppid(),'name':p.name(),'coalition':co,'created':p.create_time(),'rss':p.memory_info().rss,'cpu_seconds':sum(p.cpu_times()[:2])})
   except psutil.NoSuchProcess:pass
   except psutil.AccessDenied as ex: RECORD.append({'kind':'resource_access_denied','pid':p.pid,'error':str(ex)})
  SAMPLES.append({'t':now,'processes':rows,'rss':sum(p['rss'] for p in rows)})
  STOP.wait(.1)
def add(id,expected,fn):
 t=time.monotonic()
 try:actual=fn();RECORD.append({'id':id,'status':'PASS','expected':expected,'actual':actual,'elapsed_ms':(time.monotonic()-t)*1000})
 except Exception as ex:RECORD.append({'id':id,'status':'FAIL','expected':expected,'error':repr(ex),'traceback':traceback.format_exc()})
if __name__=='__main__':
 stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ'); thread=None; exitcode=1
 try:
  probe=socket.socket();probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);probe.bind(('127.0.0.1',8765));probe.close()
  BACKEND=backend();app=next((R/'desktop/target/release/bundle/macos').glob('*.app'));exe=next((app/'Contents/MacOS').iterdir()).resolve()
  existing={p.pid for p in psutil.process_iter()};start=time.monotonic()
  subprocess.run(['/usr/bin/open','-n',str(app)],check=True,timeout=10)
  for _ in range(150):
   matches=[]
   for p in psutil.process_iter(['pid','exe']):
    try:
     if p.pid not in existing and p.exe()==str(exe):matches.append(p)
    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
   if matches:NATIVE=matches[0];break
   time.sleep(.1)
  assert NATIVE is not None,'native process not found';native_pid=NATIVE.pid;group=coalition(native_pid);assert group and group[0]>0,'coalition API unavailable'
  thread=threading.Thread(target=sample,args=(group[0],));thread.start()
  ev=wait_event(lambda xs:any(x.get('kind')=='connected' and x.get('native') for x in xs));client=next(x['client_id'] for x in ev if x.get('kind')=='connected' and x.get('native'))
  RECORD.append({'id':'native_initial','status':'PASS','actual':{'pid':native_pid,'coalition':group,'startup_ms':(time.monotonic()-start)*1000,'client_id':client}})
  def fault(mode):
   before=http('/events');count=len([x for x in before if x.get('kind')=='snapshot' and x.get('client_id')==client]);http('/test-fault',{'mode':mode})
   ev=wait_event(lambda xs:len([x for x in xs if x.get('kind')=='snapshot' and x.get('client_id')==client])>count and xs[-1].get('kind')=='connected')
   if mode=='gap':assert any(x.get('kind')=='gap' and x.get('client_id')==client for x in ev)
   assert NATIVE.is_running();return {'same_native_pid':native_pid,'same_client_id':client,'new_snapshot':True,'mode':mode,'events':ev}
  add('native_ws_drop','same running native client retries and re-snapshots after WS1012',lambda:fault('drop'))
  add('native_sequence_gap','same native client detects sequence gap and re-snapshots',lambda:fault('gap'))
  def restart():
   global BACKEND
   old=http();BACKEND.kill();code=BACKEND.wait(timeout=5);time.sleep(3);BACKEND=backend();new=http()
   ev=wait_event(lambda xs:any(x.get('kind')=='connected' and x.get('client_id')==client and x.get('backend_pid')==new['pid'] for x in xs),20)
   retries=[x for x in ev if x.get('kind')=='retry'];assert retries and all(0<x['delay_ms']<=2000 for x in retries)
   delays=[x['delay_ms'] for x in retries];assert delays==sorted(set(delays)),delays
   assert new['epoch']!=old['epoch'];assert NATIVE.is_running()
   snapshots=[x for x in ev if x.get('kind')=='snapshot' and x.get('client_id')==client and x.get('epoch')==new['epoch']];assert snapshots
   return {'kill_exit':code,'old_backend':old['pid'],'new_backend':new['pid'],'same_native_pid':native_pid,'same_client_id':client,'retries':retries,'new_epoch':new['epoch'],'events':ev}
  add('native_backend_restart','same native process survives 3s outage, bounded backoff, new epoch snapshot, restores WS',restart)
  def duplicate_native():
   subprocess.run(['/usr/bin/open',str(app)],check=True,timeout=10);time.sleep(.5)
   matches=[]
   for p in psutil.process_iter(['pid','exe']):
    try:
     if p.exe()==str(exe):matches.append(p.pid)
    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
   assert matches==[native_pid],matches
   return {'open_mode':'LaunchServices default open (without -n)','running_pids':matches,'scope':'default reopening reuses existing instance; does not claim forced -n singleton protection'}
  add('native_duplicate_open','default app reopen reuses running instance',duplicate_native)
  # Continue observing a stable live native stream for 15 seconds, not only startup.
  time.sleep(15);STOP.set();thread.join(timeout=5);assert not thread.is_alive()
  def resources():
   identities={p['pid']:p for s in SAMPLES for p in s['processes']};webkit=[p for p in identities.values() if 'WebKit' in p['name']]
   assert any('WebContent' in p['name'] for p in webkit),'WebContent not attributed'
   assert any('Networking' in p['name'] for p in webkit),'Networking not attributed'
   assert not any(p['pid'] in existing for p in identities.values()),'inherited/shared coalition; cannot claim app-only measurements'
   cpu={};rates=[];prev_t=SAMPLES[0]['t']; prev_cpu=0
   for s in SAMPLES:
    for p in s['processes']:cpu[p['pid']]=max(cpu.get(p['pid'],0),p['cpu_seconds'])
    total=sum(cpu.values());dt=s['t']-prev_t
    if dt>0:rates.append(max(0,total-prev_cpu)/dt*100)
    prev_cpu=total;prev_t=s['t']
   duration=SAMPLES[-1]['t']-SAMPLES[0]['t'];total=sum(cpu.values());baseline_cpu=sum(p['cpu_seconds'] for p in SAMPLES[0]['processes']);delta=total-baseline_cpu;rate=delta/duration*100
   return {'coalition_resource_id':group[0],'processes':list(identities.values()),'samples':len(SAMPLES),'duration_s':duration,'peak_sum_rss_bytes':max(s['rss'] for s in SAMPLES),'cpu_seconds_observed':total,'cpu_delta_seconds':delta,'cpu_baseline_seconds':baseline_cpu,'cpu_avg_percent_one_core':rate,'cpu_avg_percent_machine':rate/os.cpu_count(),'interval_cpu_p95_percent_one_core':sorted(rates)[int(len(rates)*.95)-1],'method':'kernel proc_pidinfo flavor20 resource coalition; enumerated app and helpers including WebContent/Networking/GPU when present; sum RSS shared pages counted; ~100ms sampling may miss short peaks; exited processes retain last CPU sample; excludes Python backend and OS global shared services','raw_samples_file':'same JSON resource_samples'}
  add('webkit_whole_app_resources','kernel-owned isolated app coalition incl WebContent/Networking; RSS and CPU sampled >=15s',resources)
  def close():
   p=subprocess.run(['/usr/bin/osascript','-e','tell application id "local.pfrt.round2" to quit'],capture_output=True,text=True,timeout=15)
   assert p.returncode==0,p.stderr
   NATIVE.wait(timeout=10);assert http()['pid']==BACKEND.pid
   return {'quit_method':'Apple Event app quit','native_exited':True,'backend_alive':True}
  add('normal_app_quit_lifecycle','normal application quit leaves independent backend alive',close)
  exitcode=1 if any(x.get('status')=='FAIL' for x in RECORD) else 0
 except Exception as ex:RECORD.append({'id':'runner','status':'FAIL','error':repr(ex),'traceback':traceback.format_exc()})
 finally:
  STOP.set()
  if thread:thread.join(timeout=5)
  if NATIVE:
   try:
    if NATIVE.is_running():NATIVE.terminate();NATIVE.wait(timeout=5)
   except psutil.NoSuchProcess:pass
  if BACKEND and BACKEND.poll() is None:BACKEND.terminate();BACKEND.wait(timeout=5)
  result={'exit_code':exitcode,'cases':RECORD,'resource_samples':SAMPLES,'resource_method_source':'https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/proc_info_private.h'}
  (R/'results'/('NATIVE_COMPLETION_'+stamp+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
  for x in RECORD:print(x.get('id'),x.get('status'),x.get('error',''),flush=True)
 sys.exit(exitcode)
