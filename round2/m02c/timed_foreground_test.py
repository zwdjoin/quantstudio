"""Manual focus/click timing, native Tauri only; does not prove automatic activation."""
import datetime,time,traceback,json,sys
from common import C,http,start_backend,launch,wait_native,stop,record
from manual_foreground_test import native_state
stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ');output=C/'results'/f'TIMED_FOREGROUND_{stamp}.json';p=n=None
r={'status':'WAITING_FOR_USER','distribution_trust':'SKIPPED_BY_USER','automatic_foreground':'NOT_RUN','measurement':'WebView trusted click/focus event handler monotonic time to first new ordered WebSocket message; excludes OS click delivery delay','acceptance_ms':15000,'observation_seconds':20}
def save():record(output,r);record(C/'results/TIMED_FOREGROUND_LIVE.json',r)
try:
 p=start_backend();n=launch(C.parent/'desktop/target/release/bundle/macos/PFRT Round2 POC.app',background=False);initial=wait_native();client=initial['client_id'];r.update(native_pid=n.pid,client_id=client,launch_state=native_state(n.pid),launch_mode='foreground_requested');save();print('LAUNCH_STATE: '+json.dumps(r['launch_state']),flush=True);print('WAITING_FOR_USER: activate native app, click timing button, keep foreground 20 seconds.',flush=True)
 deadline=time.monotonic()+300;clicked=None
 while time.monotonic()<deadline:
  if not n.is_running():raise RuntimeError('user closed native window before observation completed')
  events=[e for e in http('/events') if e.get('client_id')==client]
  candidates=[e for e in events if e.get('kind')=='connected' and e.get('visibility')=='visible' and e.get('trigger_kind')=='manual_button' and isinstance(e.get('recovery_elapsed_ms'),(int,float))]
  if candidates:clicked=candidates[0];break
  time.sleep(.1)
 if clicked is None:raise TimeoutError('manual timing button not observed within 300 seconds')
 r['click_recovery']={'elapsed_ms':clicked['recovery_elapsed_ms'],'trigger_at_ms':clicked['trigger_at_ms'],'first_recovery_at_ms':clicked['recovery_at_ms'],'ordered_ws_sequence':clicked['sequence'],'under_15_seconds':clicked['recovery_elapsed_ms']<=15000}
 focus=[e for e in events if e.get('kind')=='connected' and e.get('trigger_kind')=='focus' and e.get('visibility')=='visible']
 r['focus_recovery']={'status':'MEASURED','elapsed_ms':focus[0]['recovery_elapsed_ms'],'under_15_seconds':focus[0]['recovery_elapsed_ms']<=15000} if focus else {'status':'NOT_OBSERVED'}
 print('CLICK_RECOVERED: observing foreground for20 seconds.',flush=True);start=time.monotonic();checks=[]
 while time.monotonic()-start<20:
  if not n.is_running():raise RuntimeError('native window closed during 20 second observation')
  state=native_state(n.pid);checks.append(state['active']);time.sleep(.2)
 r['observation']={'actual_seconds':time.monotonic()-start,'checks':len(checks),'all_active':all(checks),'native_still_running':n.is_running()}
 r['status']='PASS' if r['click_recovery']['under_15_seconds'] and all(checks) and (not focus or r['focus_recovery']['under_15_seconds']) else 'FAIL';r['window_retained']=True;save();print(json.dumps({'status':r['status'],'click_recovery':r['click_recovery'],'focus_recovery':r['focus_recovery'],'observation':r['observation']},ensure_ascii=False),flush=True);print('OBSERVATION_COMPLETE: window retained; close it manually. Safety cleanup after10 minutes.',flush=True)
 end=time.monotonic()+600
 while n.is_running() and time.monotonic()<end:time.sleep(.5)
 r['cleanup_reason']='user_closed_window' if not n.is_running() else '10_minute_post_observation_safety_timeout'
except TimeoutError as ex:r.update(status='BLOCKED',reason=str(ex))
except Exception as ex:r.update(status='FAIL',error=str(ex),traceback=traceback.format_exc())
finally:
 if n:stop(n)
 if p:stop(p)
 r['cleanup_completed']=True;save()
sys.exit(0 if r['status']=='PASS' else 2 if r['status']=='BLOCKED' else 1)
