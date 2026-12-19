from pathlib import Path
import sys,os,json,uuid,datetime,unittest,time,traceback,threading
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'round2/m02c'))
run=ROOT/'round4/runs'/('A-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);run.mkdir();os.environ['PYTHONPYCACHEPREFIX']=str(run/'pycache')
cases=[]
def case(name,fn):
 start=time.monotonic()
 try:actual=fn();row=dict(id=name,status='PASS',actual=actual)
 except Exception:row=dict(id=name,status='FAIL',traceback=traceback.format_exc())
 row['seconds']=time.monotonic()-start;cases.append(row);print(name,row['status'],flush=True)
def tests(path):
 suite=unittest.TestLoader().discover(str(ROOT/path),pattern='test*.py')
 with (run/(path.replace('/','_')+'.log')).open('w') as out:result=unittest.TextTestRunner(stream=out,verbosity=2).run(suite)
 if not result.wasSuccessful():raise AssertionError('tests failed; inspect log')
 return {'tests':result.testsRun}
case('indicator_boundaries',lambda:tests('round4/tests'))
case('m03_golden_regression',lambda:tests('round3/core'))
case('m02_gate_regression',lambda:tests('round2/m02c'))
def storage():
 import mixed_store as m
 from real_backup_validation import validate,fixture
 from file_hash import sha256_file
 root=run/'store';m.publish(root,1);a=validate(root);errors=[]
 def writer():
  try:time.sleep(.5);m.publish(root,2)
  except Exception:errors.append(traceback.format_exc())
 t=threading.Thread(target=writer);t.start();b=m.backup_restore(root,run/'backup');t.join();assert not errors,errors
 assert validate(run/'backup')['versions']==1;assert validate(root)['versions']==2
 for mode in ['missing','corrupt','schema','path']:
  dest=run/mode;fixture(run/'backup',dest,mode)
  try:validate(dest)
  except ValueError:continue
  raise AssertionError(mode+' accepted')
 before=sha256_file(root/'minute-1.parquet')
 try:m.publish(root,1)
 except FileExistsError:pass
 else:raise AssertionError('immutable overwrite accepted')
 assert before==sha256_file(root/'minute-1.parquet')
 return {'initial':a,'backup':b,'faults_rejected':['missing','corrupt','schema','path'],'new_version_preserved':True,'duplicate_rejected':True}
case('stream_hash_storage_restore',storage)
status='PASS' if cases and all(c['status']=='PASS' for c in cases) else 'FAIL'
(run/'result.json').write_text(json.dumps({'run_id':run.name,'status':status,'cases':cases},indent=2));print(run,status)
raise SystemExit(0 if status=='PASS' else 1)
