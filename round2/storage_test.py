"""Synthetic-only storage experiments; not a product acceptance suite."""
from pathlib import Path
import concurrent.futures,hashlib,json,os,resource,shutil,sqlite3,subprocess,sys,time,statistics,tempfile,datetime
import duckdb,psutil
ROOT=Path(__file__).resolve().parent

def tree_rss(parent):
 total=0
 for child in [parent]+parent.children(recursive=True):
  try: total+=child.memory_info().rss
  except psutil.NoSuchProcess: pass
 return total
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def conn(p):
 c=sqlite3.connect(str(p),timeout=5); c.execute('pragma journal_mode=WAL'); c.execute('pragma synchronous=FULL'); return c
def sync(p):
 with p.open('rb') as f: os.fsync(f.fileno())
 fd=os.open(str(p.parent),os.O_RDONLY); os.fsync(fd); os.close(fd)
def generate(p,n):
 d=duckdb.connect(); d.execute("set memory_limit='256MB'"); d.execute('set threads=2'); d.sql("select i as id,100+i%100 as price from range("+str(int(n))+") t(i)").write_parquet(str(p)); d.close(); sync(p)
def child_read(p,n):
 d=duckdb.connect(); d.execute("set memory_limit='128MB'"); d.execute('set threads=1'); timings=[]
 for _ in range(5):
  t=time.perf_counter(); value=d.execute('select count(*),sum(price) from read_parquet(?)',[str(p)]).fetchone(); timings.append((time.perf_counter()-t)*1000); assert value==(n,n*1495//10),value
 d.close(); return {'pid':os.getpid(),'value':value,'query_ms':timings,'peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
def crash(p,stage):
 c=conn(p/'catalog.sqlite'); target=p/(stage+'.parquet'); tmp=p/(stage+'.staging'); generate(tmp,1000)
 if stage=='staging': os._exit(19)
 os.replace(tmp,target); sync(target)
 if stage=='rename': os._exit(19)
 c.execute('begin immediate'); c.execute('insert into manifest values(?,?,?)',(stage,target.name,digest(target)))
 if stage=='transaction': os._exit(19)
 c.commit(); os._exit(19)
def verify(c,p):
 rows=c.execute('select path,hash from manifest').fetchall(); errors=[]
 for name,h in rows:
  f=p/name
  if not f.is_file(): errors.append([name,'MISSING'])
  elif digest(f)!=h: errors.append([name,'CORRUPT'])
 refs={x[0] for x in rows}; return errors,sorted(x.name for x in p.glob('*.parquet') if x.name not in refs)
def experiment(n):
 if shutil.disk_usage(ROOT).free < 24*1024**3: raise RuntimeError('Insufficient reserve: 20GiB + 4GiB budget')
 with tempfile.TemporaryDirectory(prefix='synthetic-',dir=ROOT/'data') as td:
  p=Path(td); c=conn(p/'catalog.sqlite'); c.execute('create table manifest(version text primary key,path text,hash text)'); c.commit()
  f=p/'v1.parquet'; generate(f,n); h=digest(f); c.execute('insert into manifest values(?,?,?)',('v1',f.name,h)); c.commit()
  procs=[subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'read',str(f),str(n)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(4)]
  # Acquisition process produces new immutable version while independent research readers pin v1.
  acq=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'generate',str(p/'v2.parquet'),str(n)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
  readers=[]; sampled_peak=0; parent=psutil.Process()
  while any(x.poll() is None for x in procs+[acq]):
   sampled_peak=max(sampled_peak,tree_rss(parent)); time.sleep(.01)
  for proc in procs:
   out,err=proc.communicate(timeout=10); assert proc.returncode==0,(proc.returncode,err); readers.append(json.loads(out))
  out,err=acq.communicate(timeout=10); assert acq.returncode==0,err
  assert digest(f)==h; f2=p/'v2.parquet'; c.execute('insert into manifest values(?,?,?)',('v2',f2.name,digest(f2))); c.commit()
  assert c.execute('select count(*) from manifest').fetchone()[0]==2
  stages=[]
  for stage in ['staging','rename','transaction','committed']:
   proc=subprocess.run([sys.executable,str(Path(__file__).resolve()),'crash',str(p),stage],capture_output=True,text=True,timeout=30); assert proc.returncode==19,proc.stderr
   visible=c.execute('select count(*) from manifest where version=?',(stage,)).fetchone()[0]; assert visible==(1 if stage=='committed' else 0); stages.append({'stage':stage,'exit':19,'visible':visible})
  errors,orphans=verify(c,p); assert not errors and set(orphans)=={'rename.parquet','transaction.parquet'},(errors,orphans)
  original=f2.read_bytes(); f2.write_bytes(b'corrupt'); errors,_=verify(c,p); assert [f2.name,'CORRUPT'] in errors; f2.write_bytes(original)
  hidden=p/'v2.hidden'; os.replace(f2,hidden); errors,_=verify(c,p); assert [f2.name,'MISSING'] in errors; os.replace(hidden,f2)
  backup=p/'backup'; backup.mkdir(); dst=sqlite3.connect(str(backup/'catalog.sqlite')); c.backup(dst); dst.close()
  for name,hv in c.execute('select path,hash from manifest').fetchall(): shutil.copyfile(p/name,backup/name); assert digest(backup/name)==hv
  restore=p/'restore'; shutil.copytree(backup,restore); restored=conn(restore/'catalog.sqlite'); assert restored.execute('pragma integrity_check').fetchone()[0]=='ok'; assert verify(restored,restore)==([],[]); restored.close()
  timings=sorted(x for reader in readers for x in reader['query_ms']); disk=sum(x.stat().st_size for x in p.rglob('*') if x.is_file()); assert disk<4*1024**3
  c.close(); return {'rows':n,'status':'PASS','expected':{'count':n,'sum':n*1495//10,'readers':4,'versions':2,'crash_visibility':[0,0,0,1]},'actual':{'readers':readers,'crash_stages':stages,'orphans':orphans,'corrupt_and_missing_detected':True,'backup_restore':'hash+integrity PASS','v1_immutable':True},'query_p50_ms':statistics.median(timings),'query_p95_ms':timings[int(len(timings)*.95)-1],'peak_sampled_process_tree_rss_bytes':sampled_peak,'disk_bytes_including_backup_restore':disk,'limitations':'synthetic integer-column workload; no mixed fundamentals/minute schema or power-loss; RSS10ms sampling may miss peaks and counts shared pages; backup uses quiescent publisher'}
if __name__=='__main__':
 if len(sys.argv)>1:
  if sys.argv[1]=='read': print(json.dumps(child_read(Path(sys.argv[2]),int(sys.argv[3]))))
  elif sys.argv[1]=='generate': generate(Path(sys.argv[2]),int(sys.argv[3]))
  elif sys.argv[1]=='crash': crash(Path(sys.argv[2]),sys.argv[3])
 else:
  (ROOT/'data').mkdir(exist_ok=True); results=[]; stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
  for n in [1000000,10000000]:
   try: results.append(experiment(n))
   except Exception as ex:
    import traceback; results.append({'rows':n,'status':'FAIL','error':repr(ex),'traceback':traceback.format_exc()})
   (ROOT/'results'/('STORAGE_'+stamp+'.json')).write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n'); print(n,results[-1]['status'],flush=True)
   if results[-1]['status']!='PASS': sys.exit(1)
