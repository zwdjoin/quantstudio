from pathlib import Path
import sys,os,json,time,datetime,subprocess,signal,traceback,socket,sqlite3,hashlib,shutil
import psutil
from common import C,D,PY,LIVE,http,start_backend,launch,wait_native,stop,record,session
from mixed_store import publish,query,db,backup_restore
from activation import activate
sys.path.insert(0,str(D));from native_completion_test import coalition

def worker(kind,root,stopfile):
 root=Path(root);stopfile=Path(stopfile);supervisor=os.getppid();status=C/'runtime'/('worker-'+kind+'.json');n=0;last=None
 try:
  while not stopfile.exists():
   if os.getppid()!=supervisor:raise RuntimeError('test supervisor disappeared; stop synthetic worker')
   if kind=='writer':
    c=db(root);v=c.execute('select coalesce(max(v),-1)+1 from versions').fetchone()[0];c.close();publish(root,v);last=v
   else:
    last=query(root)
   n+=1;record(status,{'status':'RUNNING','iterations':n,'last':last});time.sleep(2 if kind=='writer' else .7)
  record(status,{'status':'PASS','iterations':n,'last':last})
 except Exception as ex:
  record(status,{'status':'FAIL','iterations':n,'error':type(ex).__name__,'traceback':traceback.format_exc()});raise

def group_metrics(group):
 rows=[]
 for p in psutil.process_iter(['pid','name']):
  try:
   co=coalition(p.pid)
   if co and co[0]==group:rows.append({'pid':p.pid,'name':p.name(),'rss':p.memory_info().rss,'cpu':sum(p.cpu_times()[:2])})
  except psutil.NoSuchProcess:pass
 return rows

def wait_progress(client_id,old_marker):
 end=time.monotonic()+15
 while time.monotonic()<end:
  items=[x for x in http('/events') if x.get('kind')=='connected' and x.get('client_id')==client_id]
  if items and (items[-1]['epoch'],items[-1]['sequence'])!=old_marker:return items[-1]
  time.sleep(.1)
 raise AssertionError('foreground did not restore native progress')

def pressure_cancel():
 assert psutil.virtual_memory().available>1024**3,'insufficient headroom for bounded64MiB fixture'
 p=subprocess.Popen([str(PY),'-c','import time; a=bytearray(64*1024*1024); print("ready",flush=True); time.sleep(30)'],stdout=subprocess.PIPE,text=True)
 peak=0;t=time.monotonic()
 try:
  while time.monotonic()-t<5:
   peak=max(peak,psutil.Process(p.pid).memory_info().rss)
   if peak>48*1024**2:break
   time.sleep(.01)
  assert peak>48*1024**2;p.terminate();code=p.wait(timeout=5);assert code!=0
  return {'allocation_mib':64,'soft_guard_mib':48,'observed_peak_rss_bytes':peak,'worker_exit':code,'limitation':'soft polling guard can overshoot; not an OS hard memory cap'}
 finally:
  if p.poll() is None:p.kill();p.wait(timeout=5)

if __name__=='__main__':
 if len(sys.argv)>1 and sys.argv[1]=='worker':worker(sys.argv[2],sys.argv[3],sys.argv[4]);raise SystemExit(0)
 duration=int(sys.argv[1]) if len(sys.argv)>1 else 1800;assert duration==1800,'batch authorized for actual30min'
 stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ');root=C/'data'/('soak-'+stamp);root.mkdir();stopfile=C/'runtime'/('stop-'+stamp);workers=[];backend=None;native=None;events=[];metrics=[];heartbeats=[];backups=[];all_cpu={};native_group=None;start=None;wall=None;result={'status':'RUNNING','required_seconds':duration};last_fingerprint=None;rotations=0;exitcode=1;last_marker=None;last_advanced=time.monotonic();foreground_recovery=False;ui_failures=[];ui_disabled=False
 try:
  assert shutil.disk_usage(C).free>24*1024**3
  probe=socket.socket();probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);probe.bind(('127.0.0.1',8766));probe.close()
  backend=start_backend();app=C/'install/v3/PFRT Round2 POC.app';assert app.is_dir();native=launch(app,background=True);native_event=wait_native();client_id=native_event['client_id'];native_group=coalition(native.pid)[0];assert native_group
  publish(root,0)
  for kind in ['writer','reader1','reader2']:
   log=open(C/'results'/f'worker-{kind}.log','a');p=subprocess.Popen([str(PY),'-B',str(Path(__file__).resolve()),'worker',kind,str(root),str(stopfile)],stdout=log,stderr=log);log.close();workers.append((kind,p))
  events.append({'id':'bounded_memory_guard_and_cancel','status':'PASS','actual':pressure_cancel()})
  start=time.monotonic();wall=time.time();next_backup=60;last_status=0;pause_done=False;restart_done=False;audit_before=(LIVE/'window-events.jsonl').read_text().count('\n') if (LIVE/'window-events.jsonl').exists() else 0
  record(C/'results/SOAK_STARTED.json',{'pid':os.getpid(),'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'required_seconds':duration,'native_pid':native.pid,'native_client_id':client_id,'application':str(app),'backend_pid':backend.pid,'data':str(root)})
  while time.monotonic()-start<duration:
   elapsed=time.monotonic()-start
   if not native.is_running() or native.status()==psutil.STATUS_ZOMBIE:
    if not ui_disabled:ui_failures.append({'id':'native_exit','status':'FAIL','elapsed_seconds':elapsed});ui_disabled=True
   for kind,p in workers:
    assert p.poll() is None,kind+' worker exited'
    statusfile=C/'runtime'/('worker-'+kind+'.json')
    if statusfile.exists():assert json.loads(statusfile.read_text())['status']!='FAIL',kind+' failed'
   assert shutil.disk_usage(C).free>20*1024**3
   current=http();ev=http('/events');connected=[x for x in ev if x.get('kind')=='connected' and x.get('client_id')==client_id]
   if not connected and not ui_disabled:ui_failures.append({'id':'native_stream_missing','status':'FAIL','elapsed_seconds':elapsed});ui_disabled=True
   if not ui_disabled:
    marker=(connected[-1]['epoch'],connected[-1]['sequence'])
    if marker!=last_marker:last_advanced=time.monotonic();last_marker=marker
    if time.monotonic()-last_advanced>=15:
     before_visibility=connected[-1].get('visibility');activation=time.monotonic()
     try:
      assert before_visibility=='hidden','visible renderer stalled'
      act=activate(native.pid);assert act['active'],'OS did not activate target PID'
      restored=wait_progress(client_id,last_marker);connected=[x for x in http('/events') if x.get('kind')=='connected' and x.get('client_id')==client_id]
      latency=time.monotonic()-activation;assert latency<=15,'end-to-end foreground recovery exceeded15s';assert connected[-1].get('visibility')=='visible'
      last_marker=(connected[-1]['epoch'],connected[-1]['sequence']);last_advanced=time.monotonic()
      events.append({'id':'background_to_foreground_recovery','status':'PASS','before_visibility':before_visibility,'after_visibility':connected[-1].get('visibility'),'recovery_seconds':latency,'same_native_pid':native.pid,'activation':act})
     except Exception as ex:
      ui_failures.append({'id':'native_foreground_recovery','status':'BLOCKED' if 'OS did not activate' in str(ex) else 'FAIL','elapsed_seconds':elapsed,'error':type(ex).__name__,'detail':str(ex),'activation':locals().get('act'),'last_visibility':before_visibility});ui_disabled=True
   fingerprint=hashlib.sha256(session()['token'].encode()).hexdigest()
   if last_fingerprint and fingerprint!=last_fingerprint:rotations+=1
   last_fingerprint=fingerprint
   heartbeats.append({'elapsed_s':elapsed,'backend_pid':current['pid'],'epoch':current['epoch'],'native_pid':native.pid,'session_rotations':rotations,'native_ws_sequence':connected[-1]['sequence'] if connected else None})
   rows=group_metrics(native_group);metrics.append({'elapsed_s':elapsed,'rows':rows,'sum_rss':sum(x['rss'] for x in rows)})
   for row in rows:all_cpu[row['pid']]=max(all_cpu.get(row['pid'],0),row['cpu'])
   if not pause_done and elapsed>=120:
    writer=workers[0][1];os.kill(writer.pid,signal.SIGSTOP);time.sleep(.1);before=query(root)['version'];time.sleep(3);during=query(root)['version'];assert during==before;os.kill(writer.pid,signal.SIGCONT)
    deadline=time.monotonic()+10
    while query(root)['version']<=before and time.monotonic()<deadline:time.sleep(.2)
    after=query(root)['version'];assert after>before;pause_done=True;events.append({'id':'process_pause_resume','status':'PASS','pause_seconds':3,'before':before,'during':during,'after':after,'scope':'writer SIGSTOP/SIGCONT, not machine sleep'})
   if not restart_done and elapsed>=300:
    old=backend.pid;backend.kill();backend.wait(timeout=5);time.sleep(3);backend=start_backend()
    if not ui_disabled:
     try:
      restored=wait_native(timeout=20,client_id=client_id);assert restored['backend_pid']==backend.pid
     except Exception as ex:ui_failures.append({'id':'native_reconnect_after_backend_restart','status':'FAIL','error':type(ex).__name__});ui_disabled=True
    assert http()['pid']==backend.pid;restart_done=True;events.append({'id':'backend_restart_during_soak','status':'PASS','old':old,'new':backend.pid,'same_native_client_id':client_id,'outage_seconds':3})
   if elapsed>=next_backup:
    dest=root/f'backup-{len(backups)}';backups.append(backup_restore(root,dest));next_backup+=120
   if elapsed-last_status>=5 or last_status==0:
    size=sum(p.stat().st_size for p in root.rglob('*') if p.is_file());assert size<4*1024**3
    progress={'status':'RUNNING','elapsed_seconds':elapsed,'required_seconds':duration,'heartbeat_samples':len(heartbeats),'session_rotations':rotations,'backups_restored':len(backups),'peak_app_group_rss_bytes':max(x['sum_rss'] for x in metrics),'synthetic_disk_bytes':size,'events':events,'ui_failures':ui_failures};record(C/'results/SOAK_PROGRESS.json',progress);last_status=elapsed
   time.sleep(2)
  elapsed=time.monotonic()-start;assert elapsed>=duration and rotations>=3 and pause_done and restart_done and len(backups)>=3
  result.update(status='PASS' if not ui_failures else ('BLOCKED' if all(x['status']=='BLOCKED' for x in ui_failures) else 'FAIL'),backend_continuity_status='PASS',ui_failures=ui_failures,actual_monotonic_seconds=elapsed,actual_wall_seconds=time.time()-wall,wall_minus_monotonic_seconds=(time.time()-wall)-elapsed,session_rotations=rotations,heartbeats=heartbeats,resources=metrics,backups=backups,events=events,peak_app_group_rss_bytes=max(x['sum_rss'] for x in metrics),final_query=query(root),limitations='30min actual,72h NOT_RUN; process pause not OS sleep; sample RSS sums shared pages; intentional3s outages scheduled; not production workload; soft memory guard only')
  if not ui_disabled:
   http('/test/control',{'close':True});deadline=time.monotonic()+10
   while time.monotonic()<deadline:
    audit_after=(LIVE/'window-events.jsonl').read_text().count('\n') if (LIVE/'window-events.jsonl').exists() else 0
    if audit_after>audit_before:break
    time.sleep(.1)
   assert audit_after>audit_before,'no new window destruction event';assert http()['pid']==backend.pid;result['normal_window_close_backend_alive']=True
  else:result['normal_window_close_backend_alive']=False
  exitcode=0 if result['status']=='PASS' else (2 if result['status']=='BLOCKED' else 1)
 except Exception as ex:
  result.update(status='FAIL',error=type(ex).__name__,traceback=traceback.format_exc(),events=events,heartbeats=heartbeats,resources=metrics,backups=backups,elapsed_seconds=time.monotonic()-start if start else 0)
  try:result['native_events_tail']=http('/events')[-80:]
  except Exception:result['native_events_tail_unavailable']=True
 finally:
  stopfile.touch()
  for kind,p in workers:
   if p.poll() is None:
    try:p.wait(timeout=8)
    except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)
  if native:stop(native)
  if backend:stop(backend)
  record(C/'results'/('SOAK_'+stamp+'.json'),result);record(C/'results/SOAK_PROGRESS.json',{'status':result['status'],'elapsed_seconds':result.get('actual_monotonic_seconds',result.get('elapsed_seconds',0)),'required_seconds':duration,'result':'SOAK_'+stamp+'.json'})
  print(result['status'],result.get('actual_monotonic_seconds',result.get('error')),flush=True)
 sys.exit(exitcode)
