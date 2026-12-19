from pathlib import Path
import os,sys,json,subprocess,shutil,sqlite3,time,plistlib,traceback
from common import C,LIVE,record,treehash,session,http,stop,app_exe
from install_test import install
import psutil
CASES=[];U=C/'install/upgrade-drill';U.mkdir(exist_ok=True);STATE=C/'runtime/upgrade-state';STATE.mkdir(exist_ok=True);STATE.chmod(0o700);DB=STATE/'state.sqlite';CURRENT=U/'current.app';RUNTIME=C/'runtime/upgrade-native';RUNTIME.mkdir(exist_ok=True);RUNTIME.chmod(0o700)
def add(id,fn):
 try:CASES.append({'id':id,'status':'PASS','actual':fn()})
 except Exception as ex:CASES.append({'id':id,'status':'FAIL','error':type(ex).__name__,'traceback':traceback.format_exc()})
 record(C/'results/UPGRADE.json',{'cases':CASES})
def validate(app,version):
 info=plistlib.loads((app/'Contents/Info.plist').read_bytes());assert info['CFBundleShortVersionString']==version
 p=subprocess.run(['codesign','--verify','--deep','--strict',str(app)],capture_output=True,text=True);assert p.returncode==0,p.stderr
 return info['CFBundleShortVersionString']
def launch_current(expected):
 validate(CURRENT,expected);data=session();p=RUNTIME/'session.json';p.write_text(json.dumps(data));p.chmod(0o600);before={x['client_id'] for x in http('/events')};old=set(psutil.pids());exe=app_exe(CURRENT)
 out=subprocess.run(['open','-n','--env','PFRT_RUNTIME_DIR='+str(RUNTIME),str(CURRENT)],capture_output=True,text=True,timeout=15);assert out.returncode==0,out.stderr;native=None
 try:
  deadline=time.monotonic()+15;new_event=None
  while time.monotonic()<deadline:
   for proc in psutil.process_iter(['pid','exe']):
    try:
     if proc.pid not in old and proc.exe()==str(exe):native=proc
    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
   ev=[x for x in http('/events') if x.get('kind')=='connected' and x['client_id'] not in before]
   if native and ev:new_event=ev[-1];break
   time.sleep(.1)
  assert native and new_event,'upgraded installation did not connect'
  return {'version':expected,'native_pid':native.pid,'client_connected':True,'installed_path':str(CURRENT)}
 finally:
  if native:stop(native)
def snapshot(dest):
 src=sqlite3.connect(DB);out=sqlite3.connect(dest);src.backup(out);out.close();src.close()
def schema():
 c=sqlite3.connect(DB);v=c.execute('pragma user_version').fetchone()[0];columns=[x[1] for x in c.execute('pragma table_info(user_data)')];value=c.execute('select k,v from user_data').fetchall();c.close();return {'version':v,'columns':columns,'rows':value}
def initial():
 assert not CURRENT.exists();shutil.copytree(C/'install/v1-fixed/PFRT Round2 POC.app',CURRENT)
 c=sqlite3.connect(DB);c.execute('create table user_data(k text primary key,v text)');c.execute('insert into user_data values(?,?)',('synthetic_note','preserve-me'));c.execute('pragma user_version=1');c.commit();c.close();snapshot(STATE/'schema1.sqlite');return launch_current('0.0.1')
def upgrade():
 source=C/'install/v2/PFRT Round2 POC.app';stage=U/'v2.staging.app';shutil.copytree(source,stage);validate(stage,'0.0.2');os.replace(CURRENT,U/'previous-v1.app');os.replace(stage,CURRENT)
 c=sqlite3.connect(DB);c.execute('begin immediate');c.execute("alter table user_data add column unit text default 'synthetic'");c.execute('pragma user_version=2');c.commit();c.close();state=schema();assert state['version']==2 and state['rows']==[('synthetic_note','preserve-me')];return {'application':launch_current('0.0.2'),'data':state}
def corrupt_reject():
 baseline=treehash(CURRENT);stage=U/'invalid.staging.app';shutil.copytree(CURRENT,stage);exe=next((stage/'Contents/MacOS').iterdir());exe.write_bytes(b'synthetic deliberately invalid binary')
 try:validate(stage,'0.0.2');raise AssertionError('corrupt package accepted')
 except AssertionError as ex:
  assert str(ex)!='corrupt package accepted'
 assert treehash(CURRENT)==baseline;return {'corrupt_staging_rejected':True,'active_installation_unchanged':True,'schema':schema()}
def failed_migration_rollback():
 # Exercise package + data rollback after swap and DDL, preserving the previous valid v1 snapshot.
 original=schema();assert original['version']==2
 c=sqlite3.connect(DB)
 try:
  c.execute('begin immediate');c.execute('alter table user_data add column injected text');c.execute('pragma user_version=3');raise RuntimeError('synthetic failure after migration DDL')
 except RuntimeError:c.rollback()
 finally:c.close()
 assert schema()==original
 # Roll back successful installation in the isolated drill to the recorded prior package/data pair.
 os.replace(CURRENT,U/'retained-v2.app');os.replace(U/'previous-v1.app',CURRENT);restored=STATE/'restore.sqlite';src=sqlite3.connect(STATE/'schema1.sqlite');dst=sqlite3.connect(restored);src.backup(dst);src.close();dst.close();os.replace(restored,DB)
 state=schema();assert state['version']==1 and state['columns']==['k','v'] and state['rows']==[('synthetic_note','preserve-me')];return {'ddl_transaction_rollback':True,'prior_package_and_schema_restored':True,'application':launch_current('0.0.1'),'data':state,'limitation':'restore to pre-upgrade snapshot; later writes would require a separate compatibility/data-loss policy'}
if __name__=='__main__':
 media=json.loads((C/'results/LATEST_BUILT_MEDIA.json').read_text());assert media['version']=='0.0.2';dest=C/'artifacts/v2.dmg';assert not dest.exists();shutil.copyfile(media['path'],dest)
 installed=install('v2','0.0.2');record(C/'results/INSTALL_V2.json',installed);assert installed['codesign']['exit_code']==0
 add('installed_baseline_launch',initial);add('successful_v1_v2_upgrade',upgrade);add('corrupt_package_rejected',corrupt_reject);add('migration_failure_and_package_data_rollback',failed_migration_rollback)
 print([(x['id'],x['status']) for x in CASES]);raise SystemExit(1 if any(x['status']=='FAIL' for x in CASES) else 0)
