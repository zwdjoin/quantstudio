"""Mixed synthetic minute/fundamental benchmark and fail-closed backup restore."""
from pathlib import Path
import duckdb,sqlite3,sys,subprocess,json,time,statistics,hashlib,shutil,datetime,traceback,tempfile,os
import psutil
from common import C,record

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run_query(root,rows):
 d=duckdb.connect();d.execute("set memory_limit='256MB'");d.execute('set threads=1');timings=[];facts=str(root/'facts.parquet');minute=str(root/'minute.parquet')
 for _ in range(5):
  t=time.perf_counter();v=d.execute('select count(*),sum(price_cents) from read_parquet(?)',[minute]).fetchone();assert v==(rows,rows*100495//10),v
  result=d.execute("select count(*),sum(revenue_cents),count(eps) from (select * from read_parquet(?) where available_at<=TIMESTAMP '2025-03-15' qualify row_number() over(partition by issuer_id order by revision_id desc)=1)",[facts]).fetchone();assert result==(10000,10*10000*9999//2+10000,9500),result
  joined=d.execute("select count(*) from (select instrument_id,avg(price_cents) price from read_parquet(?) group by instrument_id) m join (select * from read_parquet(?) where available_at<=TIMESTAMP '2025-04-15' qualify row_number() over(partition by issuer_id order by revision_id desc)=1) f on m.instrument_id=f.issuer_id",[minute,facts]).fetchone()[0];assert joined==10000
  timings.append((time.perf_counter()-t)*1000)
 d.close();return {'pid':os.getpid(),'query_ms':timings,'minute_count_sum':v,'fundamental_count_sum_nonnull':result,'joined_issuers':joined}
def scale(rows):
 assert shutil.disk_usage(C).free>24*1024**3
 with tempfile.TemporaryDirectory(prefix='mixed-bench-',dir=C/'data') as td:
  root=Path(td);d=duckdb.connect();d.execute("set memory_limit='256MB'");d.execute('set threads=2');d.sql("select i id,i%10000 instrument_id,TIMESTAMP '2025-01-01'+i*INTERVAL 1 MINUTE event_time,(10000+i%100)::BIGINT price_cents,'CNY_cent' unit from range("+str(rows)+") t(i)").write_parquet(str(root/'minute.parquet'));d.sql("select i issuer_id,r revision_id,case when r=1 then TIMESTAMP '2025-03-01' else TIMESTAMP '2025-04-01' end available_at,(i*10+r)::BIGINT revenue_cents,case when i%20=0 then NULL else 1.25 end eps,'CNY_cent' unit from range(10000) t(i) cross join range(1,3) t2(r)").write_parquet(str(root/'facts.parquet'));d.close()
  procs=[subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'read',str(root),str(rows)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(3)];peak=0
  try:
   while any(p.poll() is None for p in procs):
    rss=0
    for p in [psutil.Process()]+psutil.Process().children(recursive=True):
     try:rss+=p.memory_info().rss
     except psutil.NoSuchProcess:pass
    peak=max(peak,rss);time.sleep(.01)
   readers=[]
   for p in procs:
    out,err=p.communicate(timeout=5);assert p.returncode==0,err;readers.append(json.loads(out))
   samples=sorted(x for q in readers for x in q['query_ms']);disk=sum(p.stat().st_size for p in root.iterdir() if p.is_file());assert disk<4*1024**3
   return {'rows':rows,'financial_rows':20000,'readers':readers,'p50_ms':statistics.median(samples),'p95_ms':samples[int(.95*len(samples))-1],'peak_sampled_process_tree_rss_bytes':peak,'disk_bytes':disk,'scope':'15 query chains over minute full scan, PIT financial sum/null preservation and issuer join; real synthetic representative schema; not provider validation'}
  finally:
   for p in procs:
    if p.poll() is None:p.kill();p.wait(timeout=5)
def verify_backup(root):
 marker=root/'COMPLETE.json'
 if not marker.is_file():raise ValueError('incomplete backup')
 m=json.loads(marker.read_text())
 for name,h in m['files'].items():
  p=root/name
  if not p.is_file() or sha(p)!=h:raise ValueError('missing or corrupt backup file')
 c=sqlite3.connect(str(root/'catalog.sqlite'));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';c.close();return True
def backup_faults():
 with tempfile.TemporaryDirectory(prefix='backup-fault-',dir=C/'data') as td:
  root=Path(td);src=root/'source';src.mkdir();c=sqlite3.connect(str(src/'catalog.sqlite'));c.execute('create table manifest(path text,hash text)');payload=src/'payload.bin';payload.write_bytes(b'synthetic immutable payload');c.execute('insert into manifest values(?,?)',(payload.name,sha(payload)));c.commit();c.close();backup=root/'backup';shutil.copytree(src,backup);record(backup/'COMPLETE.json',{'files':{p.name:sha(p) for p in backup.iterdir() if p.is_file()}});assert verify_backup(backup)
  for mode in ['missing','corrupt','incomplete']:
   copy=root/mode;shutil.copytree(backup,copy)
   if mode=='missing':(copy/'payload.bin').unlink()
   elif mode=='corrupt':(copy/'payload.bin').write_bytes(b'bad')
   else:(copy/'COMPLETE.json').unlink()
   try:verify_backup(copy);raise AssertionError('invalid restore accepted')
   except ValueError:pass
  restore=root/'restore';shutil.copytree(backup,restore);assert verify_backup(restore);c=sqlite3.connect(str(restore/'catalog.sqlite'));c.execute('pragma user_version=1');c.commit();old=c.execute('pragma table_info(manifest)').fetchall()
  try:c.execute('begin');c.execute('alter table manifest add column unit text');c.execute('pragma user_version=2');raise RuntimeError('synthetic migration interruption')
  except RuntimeError:c.rollback()
  assert c.execute('pragma user_version').fetchone()[0]==1 and c.execute('pragma table_info(manifest)').fetchall()==old;c.close()
  return {'valid_restore':True,'missing_rejected':True,'corrupt_rejected':True,'incomplete_rejected':True,'migration_ddl_version_rolled_back':True,'scope':'complete-marker backup protocol prototype; no real disk fill or real-data injection'}
if __name__=='__main__':
 if len(sys.argv)>1:print(json.dumps(run_query(Path(sys.argv[2]),int(sys.argv[3]))));raise SystemExit(0)
 cases=[]
 for name,fn in [('mixed_1m',lambda:scale(1000000)),('mixed_10m',lambda:scale(10000000)),('backup_fault_restore',backup_faults)]:
  try:cases.append({'id':name,'status':'PASS','actual':fn()})
  except Exception as ex:cases.append({'id':name,'status':'FAIL','error':type(ex).__name__,'traceback':traceback.format_exc()})
  record(C/'results/STORAGE_EXTENDED.json',{'cases':cases});print(name,cases[-1]['status'],flush=True)
  if cases[-1]['status']=='FAIL':break
 raise SystemExit(1 if any(c['status']=='FAIL' for c in cases) else 0)
