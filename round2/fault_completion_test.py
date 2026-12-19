"""Deterministic real SIGKILL checkpoints; no power-cut or real-data injection."""
from pathlib import Path
import json,sys,os,signal,subprocess,select,tempfile,datetime,shutil,sqlite3,time,traceback
from publication import publish,inspect,STAGES,connect,sha
R=Path(__file__).resolve().parent

def child(root,stage):
 def checkpoint(name):
  if name==stage:
   print(json.dumps({'checkpoint':name}),flush=True);sys.stdin.readline()
 publish(root,'new',checkpoint)
def test_kill(stage):
 with tempfile.TemporaryDirectory(dir=R/'data',prefix='fault-') as td:
  root=Path(td);publish(root,'baseline');base=inspect(root);initial=sha(root/'baseline.parquet')
  proc=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'child',td,stage],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
  try:
   ready=select.select([proc.stdout],[],[],15)[0];assert ready,'checkpoint timeout'
   line=proc.stdout.readline();assert json.loads(line)['checkpoint']==stage,line;proc.kill();assert proc.wait(timeout=5)==-signal.SIGKILL
   actual=inspect(root);visible=[x[0] for x in actual['manifest']];expected=['baseline','new'] if stage=='committed' else ['baseline'];assert visible==expected,(stage,actual)
   assert actual['integrity']=='ok' and not actual['errors'];assert sha(root/'baseline.parquet')==initial
   job=dict(actual['jobs']);assert job['new']==('succeeded' if stage=='committed' else 'running'),job
   expected_orphan=['new.parquet'] if STAGES.index(stage)>=STAGES.index('file_published') and stage!='committed' else [];assert actual['orphans']==expected_orphan,actual
   return {'checkpoint':stage,'signal':9,'expected_visible':expected,'actual':actual,'baseline_unchanged':True}
  finally:
   if proc.poll() is None:proc.kill();proc.wait(timeout=5)

def failure(stage):
 with tempfile.TemporaryDirectory(dir=R/'data',prefix='error-') as td:
  root=Path(td);publish(root,'baseline');h=sha(root/'baseline.parquet')
  try:publish(root,'new',fail=stage);raise AssertionError('expected injected ENOSPC')
  except OSError as ex:assert ex.errno==28
  actual=inspect(root);assert [x[0] for x in actual['manifest']]==['baseline'] and not actual['errors'];assert sha(root/'baseline.parquet')==h
  return {'injected_at':stage,'errno':28,'actual':actual}

def validation_and_duplicate():
 with tempfile.TemporaryDirectory(dir=R/'data',prefix='validate-') as td:
  root=Path(td);publish(root,'baseline');h=sha(root/'baseline.parquet')
  try:publish(root,'bad',invalid=True);raise AssertionError('corrupt Parquet accepted')
  except Exception as ex:
   assert not isinstance(ex,AssertionError);rejection=type(ex).__name__
  actual=inspect(root);assert [x[0] for x in actual['manifest']]==['baseline'];assert 'bad.parquet' not in actual['orphans']
  try:publish(root,'baseline');raise AssertionError('duplicate accepted')
  except sqlite3.IntegrityError:pass
  assert sha(root/'baseline.parquet')==h
  # Independently prove exclusive publication cannot replace an existing immutable target.
  extra=root/'duplicate.staging';extra.write_bytes(b'modified')
  try:os.link(extra,root/'baseline.parquet');raise AssertionError('immutable file overwritten')
  except FileExistsError:pass
  assert sha(root/'baseline.parquet')==h
  return {'validation_rejected':rejection,'duplicate_job_rejected':True,'exclusive_file_publish_rejected':True,'actual':inspect(root)}

def concurrent_backup():
 with tempfile.TemporaryDirectory(dir=R/'data',prefix='backup-') as td:
  root=Path(td);publish(root,'v1');b=root/'backup';b.mkdir();source=connect(root);dest=sqlite3.connect(str(b/'catalog.sqlite'));source.backup(dest);dest.close();source.close()
  snapshot=inspect(b);assert [x[0] for x in snapshot['manifest']]==['v1']
  # Publish v2 on a distinct process after metadata snapshot and before copying referenced files.
  proc=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'publish',td,'v2'],capture_output=True,text=True,timeout=15);assert proc.returncode==0,proc.stderr
  for version,name,digest in snapshot['manifest']:shutil.copyfile(root/name,b/name);assert sha(b/name)==digest
  restore=root/'restore';shutil.copytree(b,restore);actual=inspect(restore);assert actual['manifest']==snapshot['manifest'] and not actual['errors'] and actual['integrity']=='ok';assert [x[0] for x in inspect(root)['manifest']]==['v1','v2']
  return {'publisher_pid':None,'publisher_process_exit':proc.returncode,'snapshot_versions':['v1'],'live_versions':['v1','v2'],'restore':actual,'interleaving':'metadata backup -> independent writer commits v2 -> copy immutable v1 -> restore'}

def mixed_schema():
 import duckdb
 with tempfile.TemporaryDirectory(dir=R/'data',prefix='mixed-') as td:
  root=Path(td);con=duckdb.connect();con.execute("set memory_limit='64MB'");con.execute('set threads=1')
  con.sql("select i instrument_id, TIMESTAMP '2025-01-01 00:00:00'+i*INTERVAL 1 MINUTE event_time, (10000+i%100)::BIGINT price_cents from range(10000) t(i)").write_parquet(str(root/'minute.parquet'))
  con.sql("select i issuer_id, DATE '2024-12-31' period_end, TIMESTAMP '2025-03-01 00:00:00' available_at, 1 revision_id, (i*10)::BIGINT revenue_cents from range(1000) t(i)").write_parquet(str(root/'fundamental.parquet'))
  minute=con.execute('select count(*),sum(price_cents) from read_parquet(?)',[str(root/'minute.parquet')]).fetchone();facts=con.execute('select count(*),sum(revenue_cents) from read_parquet(?)',[str(root/'fundamental.parquet')]).fetchone();assert minute==(10000,100495000);assert facts==(1000,4995000)
  before=con.execute("select count(*) from read_parquet(?) where available_at<=TIMESTAMP '2025-02-28'",[str(root/'fundamental.parquet')]).fetchone()[0];assert before==0;con.close()
  return {'minute':minute,'fundamental':facts,'pit_before_available':before,'scope':'schema and exact arithmetic fixture, not provider data validation or million-row mixed benchmark'}

if __name__=='__main__':
 if len(sys.argv)>1:
  if sys.argv[1]=='child':child(Path(sys.argv[2]),sys.argv[3])
  elif sys.argv[1]=='publish':publish(Path(sys.argv[2]),sys.argv[3])
 else:
  assert shutil.disk_usage(R).free>24*1024**3;(R/'data').mkdir(exist_ok=True);cases=[];stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
  planned=[('kill_'+stage,lambda stage=stage:test_kill(stage)) for stage in STAGES]+[('enospc_'+stage,lambda stage=stage:failure(stage)) for stage in ['staging_created','data_written','file_fsynced','validated','file_published','directory_fsynced','manifest_inserted','before_commit']]+[('validation_duplicate',validation_and_duplicate),('concurrent_backup',concurrent_backup),('mixed_schema',mixed_schema)]
  for id,fn in planned:
   try:cases.append({'id':id,'status':'PASS','actual':fn()})
   except Exception as ex:cases.append({'id':id,'status':'FAIL','error':repr(ex),'traceback':traceback.format_exc()})
   (R/'results'/('FAULT_COMPLETION_'+stamp+'.json')).write_text(json.dumps({'cases':cases,'limitations':'real SIGKILL at deterministic software boundaries, synthetic ENOSPC exception injection; no real disk fill or hardware power cut'},ensure_ascii=False,indent=2)+'\n');print(id,cases[-1]['status'],flush=True)
  sys.exit(1 if any(x['status']=='FAIL' for x in cases) else 0)
