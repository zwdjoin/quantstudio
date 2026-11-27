"""Human-triggered foreground recovery only. Never claims automatic activation."""
from pathlib import Path
import time,json,datetime,traceback,sys
from common import C,http,start_backend,launch,wait_native,stop,record
import activation as act

def native_state(pid):
 pool=act.id0(act.id0(act.objc.objc_getClass(b'NSAutoreleasePool'),act.sel('alloc')),act.sel('init'))
 try:
  app=act.id_pid(act.objc.objc_getClass(b'NSRunningApplication'),act.sel('runningApplicationWithProcessIdentifier:'),pid)
  act.cf.CFRunLoopRunInMode(act.mode,.05,False)
  return {'pid':pid,'active':bool(act.boolean0(app,act.sel('isActive'))) if app else False,'hidden':bool(act.boolean0(app,act.sel('isHidden'))) if app else None}
 finally:act.id0(pool,act.sel('drain'))

if __name__=='__main__':
 stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ');output=C/'results'/('MANUAL_FOREGROUND_'+stamp+'.json');p=None;n=None;result={'status':'WAITING_FOR_USER','mode':'manual user-triggered foreground; automatic activation not tested','distribution_trust':'SKIPPED_BY_USER'}
 try:
  p=start_backend();n=launch(C/'install/v3/PFRT Round2 POC.app',background=True);initial=wait_native();client=initial['client_id'];result.update(native_pid=n.pid,client_id=client,initial_visibility=initial.get('visibility'),initial_state=native_state(n.pid));record(output,result);record(C/'results/MANUAL_FOREGROUND_LIVE.json',result)
  print('WAITING_FOR_USER: click PFRT window content and keep it visible for20 seconds.',flush=True)
  end=time.monotonic()+300;first=None
  while time.monotonic()<end:
   ev=[x for x in http('/events') if x.get('client_id')==client];visible=[x for x in ev if x.get('kind')=='connected' and x.get('visibility')=='visible']
   if visible:
    state=native_state(n.pid)
    if state['active']:first=visible[-1];break
   time.sleep(.25)
  if first is None:raise TimeoutError('no verified manual foreground within300s')
  ev=[x for x in http('/events') if x.get('client_id')==client];snapshots=[x for x in ev if x.get('kind')=='snapshot' and x.get('visibility')=='visible' and x.get('epoch')==first['epoch'] and x.get('client_time_ms',0)<=first.get('client_time_ms',0)]
  result['manual_focus']={'status':'PASS','state':state,'visible_ws_sequence':first['sequence'],'visible_snapshot_observed':bool(snapshots),'snapshot_to_ws_ms':first['client_time_ms']-snapshots[-1]['client_time_ms'] if snapshots else None,'timing_scope':'snapshot report to WS; physical click timestamp not measured'}
  record(output,result);print('MANUAL_FOREGROUND_PASS; testing backend restart, keep window visible.',flush=True)
  old=p.pid;p.kill();p.wait(timeout=5);time.sleep(3);p=start_backend();new=http();deadline=time.monotonic()+20;restored=None
  while time.monotonic()<deadline:
   matches=[x for x in http('/events') if x.get('client_id')==client and x.get('kind')=='connected' and x.get('visibility')=='visible' and x.get('backend_pid')==p.pid]
   if matches:restored=matches[-1];break
   time.sleep(.2)
  if restored is None:raise AssertionError('no same-client visible recovery after backend restart')
  assert n.is_running() and new['epoch']!=first['epoch'];state=native_state(n.pid);assert state['active']
  result.update(status='PASS',backend_restart={'old_pid':old,'new_pid':p.pid,'same_native_pid':n.pid,'same_client_id':client,'new_epoch':new['epoch'],'visible_ws_sequence':restored['sequence']},automatic_activation='NOT_RUN: human click used; original automation blocker not automatically cleared')
  print('PASS: manual foreground + same native client restart recovery.',flush=True)
 except TimeoutError as ex:result.update(status='BLOCKED',reason=str(ex))
 except Exception as ex:result.update(status='FAIL',error=type(ex).__name__,traceback=traceback.format_exc())
 finally:
  if n:stop(n)
  if p:stop(p)
  record(output,result);record(C/'results/MANUAL_FOREGROUND_LIVE.json',result)
 sys.exit(0 if result['status']=='PASS' else 2 if result['status']=='BLOCKED' else 1)
