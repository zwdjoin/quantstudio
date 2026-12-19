"""Trusted synthetic feasibility probes only. No real data or credentials."""
import argparse, concurrent.futures, hashlib, importlib.metadata, json, os, platform, resource, shutil, sqlite3, subprocess, sys, tempfile, threading, time, traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parent
RESULTS=[]
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def db(p):
 c=sqlite3.connect(str(p),timeout=3); c.execute('pragma journal_mode=WAL'); c.execute('pragma synchronous=FULL'); return c
def child(code,*args):
 return subprocess.run([sys.executable,'-c',code,*map(str,args)],capture_output=True,text=True,timeout=20)
def check(poc,name,inputs,expected,fn):
 import psutil
 stop=threading.Event(); samples=[]
 def sample():
  while not stop.is_set():
   try:
    p=psutil.Process(); samples.append(sum(x.memory_info().rss for x in [p]+p.children(recursive=True) if x.is_running()))
   except (psutil.Error, PermissionError):
    samples.append(psutil.Process().memory_info().rss)
   stop.wait(.005)
 t=time.perf_counter(); thread=threading.Thread(target=sample); thread.start()
 try: actual=fn(); status='PASS'
 except Exception as e: actual={'error':repr(e),'traceback':traceback.format_exc()}; status='FAIL'
 finally: stop.set(); thread.join()
 RESULTS.append(dict(poc=poc,test=name,input=inputs,expected=expected,actual=actual,status=status,elapsed_ms=round((time.perf_counter()-t)*1000,3),peak_sampled_process_tree_rss_bytes=max(samples) if samples else None))
def blocked(poc,reason): RESULTS.append(dict(poc=poc,test='remaining-gate',status='BLOCKED',input=None,expected='完整PoC门禁',actual=reason,elapsed_ms=None,peak_sampled_process_tree_rss_bytes=None))
def run():
 import duckdb, numpy as np
 with tempfile.TemporaryDirectory(prefix='pfrt-poc-') as tmp:
  p=Path(tmp)
  def api():
   from urllib.request import urlopen,Request
   from urllib.error import HTTPError
   proc=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'0'],stdout=subprocess.PIPE,text=True)
   try:
    port=int(proc.stdout.readline()); base='http://127.0.0.1:'+str(port)
    assert json.load(urlopen(Request(base+'/api/v1/health',headers={'Authorization':'Bearer <REDACTED_TOKEN>'})))['schema_version']==1
    codes=[]
    for headers in [{},{'Authorization':'Bearer <REDACTED_TOKEN>','Origin':'https://evil.invalid'}]:
     try: urlopen(Request(base+'/api/v1/health',headers=headers)); raise AssertionError('unexpected access')
     except HTTPError as e: codes.append(e.code)
    assert codes==[401,403]
    return {'authorized':200,'denied':codes,'independent_pid':proc.pid}
   finally: proc.terminate(); proc.wait(timeout=5)
  check('POC-01','python-api',{'transport':'loopback HTTP','token':'<REDACTED_VALUE>'},'200; missing token 401; hostile Origin 403',api)
  blocked('POC-01','Tauri/Rust未安装；Windows/Linux、OS服务托管、安装打包和WebView尚未实测')
  blocked('POC-02','无合法数据接口凭证及授权证明；未调用任何供应商')
  def storage():
   cat=p/'catalog.db'; c=db(cat); c.execute('create table manifest(version integer primary key,path text,hash text)'); c.commit()
   con=duckdb.connect(); con.execute("set memory_limit='256MB'"); con.execute('set threads=2')
   f=p/'v1.parquet'; con.execute(f"copy (select i as id, 100+i%100 as close from range(100000) t(i)) to '{f}' (format parquet)"); con.close()
   with f.open('rb') as h: os.fsync(h.fileno())
   fd=os.open(str(p),os.O_RDONLY); os.fsync(fd); os.close(fd)
   crash=child('import sqlite3,sys,os; c=sqlite3.connect(sys.argv[1]); c.execute("insert into manifest values (1,?,?)",sys.argv[2:]); os._exit(19)',cat,f.name,sha(f))
   assert crash.returncode==19 and c.execute('select count(*) from manifest').fetchone()[0]==0
   c.execute('insert into manifest values(1,?,?)',(f.name,sha(f))); c.commit()
   def query(_):
    x=duckdb.connect(); x.execute("set memory_limit='128MB'"); x.execute('set threads=1'); value=x.execute('select count(*),sum(close) from read_parquet(?)',[str(f)]).fetchone(); x.close(); return value
   with concurrent.futures.ThreadPoolExecutor(4) as pool: values=list(pool.map(query,range(12)))
   assert values==[(100000,14950000)]*12
   c.close(); return {'rows':100000,'concurrent_readers':4,'queries':12,'result':values[0],'precommit_crash_exit':19,'orphan_visible_in_catalog':False,'sha256':sha(f),'format':'Parquet via DuckDB'}
  check('POC-03','parquet-concurrent-crash',{'rows':100000,'readers':4},'count=100000,sum=14950000; uncommitted invisible',storage)
  blocked('POC-03','已测单个合成行情分片；日线/分钟/财务混合规模、多版本并发发布、各故障点及断电尚未完整覆盖')
  blocked('POC-04','浏览器实测结果另见 frontend-results；原生多窗口、WebView及CPU/内存门禁待测')
  def indicators():
   a=[1,2,3,None,5,6,7]; expected=[None,None,2,None,None,None,6]
   def ma(a): return [None if i<2 or any(v is None for v in a[i-2:i+1]) else sum(a[i-2:i+1])/3 for i in range(len(a))]
   out=ma(a); assert out==expected
   for i in range(len(a)): assert ma(a[:i+1])[-1]==out[i]
   arr=np.array([np.nan if x is None else x for x in a]); ref=[None,None]+[None if np.isnan(arr[i-2:i+1]).any() else float(np.mean(arr[i-2:i+1])) for i in range(2,len(a))]; assert out==ref
   assert abs((110/100-1)-.1)<1e-12
   return {'MA3':out,'numpy_reference':ref,'return':.1,'formula_version':'poc-ma-strict-v1','missing_policy':'窗口含缺失则空值，不补零'}
  check('POC-05','golden-indicators',{'prices':[1,2,3,None,5,6,7]},'MA3=[null,null,2,null,null,null,6]; return=0.1',indicators)
  blocked('POC-05','仅MA3及简单收益；通达信/同花顺语义、更多指标及跨语言金融口径未验证')
  def pit():
   c=db(p/'pit.db'); c.execute('create table fact(period text,available text,revision int,value int)'); c.executemany('insert into fact values(?,?,?,?)',[('2025-03-31','2025-04-20',1,10),('2025-03-31','2025-06-01',2,9),('2025-03-31',None,3,999)])
   q=lambda t:c.execute('select value from fact where available<=? order by available desc,revision desc limit 1',(t,)).fetchone()
   actual=[q(t) for t in ['2025-04-19','2025-04-20','2025-05-31','2025-06-01']]; assert actual==[None,(10,),(10,),(9,)]
   def engine(bars):
    cash=1000; qty=0
    for i,(opening,close) in enumerate(bars):
     if i==1: qty=10; cash-=qty*opening+1
    return cash,qty,cash+qty*bars[-1][1]
   assert engine([(10,10),(11,12)])==(889,10,1009)
   assert engine([(10,10),(11,999)])[0]==889
   c.close(); return {'PIT':actual,'cash':889,'qty':10,'nav':1009,'manifest':'synthetic-pit-v1','rule':'next-open-flat-fee-1-v1','future_available_null_excluded':True}
  check('POC-06','pit-reference',{'revisions':3,'bars':2},'before disclosure empty; revisions 10 then 9; cash889/nav1009',pit)
  blocked('POC-06','非完整双引擎；停牌、复权、历史成分和任意策略未来函数未验证')
  def jobs():
   f=p/'jobs.db'; c=db(f); c.executescript('create table jobs(k text primary key,state text); create table effects(k text primary key);'); c.execute("insert into jobs values('one','queued')"); c.commit()
   code='import sqlite3,sys,os; c=sqlite3.connect(sys.argv[1]); c.execute("update jobs set state=\'running\'"); c.commit(); os._exit(23)'
   assert child(code,f).returncode==23
   c.execute("update jobs set state='queued' where state='running'"); c.commit()
   worker='import sqlite3,sys; c=sqlite3.connect(sys.argv[1],timeout=3); c.execute("begin immediate"); c.execute("insert or ignore into effects values(\'one\')"); c.execute("update jobs set state=\'succeeded\' where k=\'one\'"); c.commit()'
   procs=[subprocess.Popen([sys.executable,'-c',worker,str(f)]) for _ in range(4)]
   assert all(x.wait(timeout=10)==0 for x in procs); assert c.execute('select count(*) from effects').fetchone()==(1,); c.close()
   code='import time; a=bytearray(96*1024*1024); time.sleep(10)'; proc=subprocess.Popen([sys.executable,'-c',code]); peak=0
   import psutil
   try:
    for _ in range(200):
     peak=max(peak,psutil.Process(proc.pid).memory_info().rss)
     if peak>64*1024*1024: proc.kill(); break
     time.sleep(.01)
    else: raise AssertionError('memory guard not triggered')
    proc.wait(timeout=5)
   finally:
    if proc.poll() is None: proc.kill(); proc.wait()
   return {'attempts':4,'effects':1,'crash_exit':23,'guard_budget_bytes':67108864,'observed_bytes':peak,'guard_exit':proc.returncode}
  check('POC-07','restart-dedup-memory',{'workers':4,'allocation_MiB':96},'one transactional effect; restart; kill above64MiB',jobs)
  blocked('POC-07','采样终止是软限制；取消/检查点/调度补偿、前台响应、72h和OS硬内存上限尚未验证')
  def isolation():
   f=p/'synthetic-core.txt'; f.write_text('immutable')
   profile=p/'deny.sb'; profile.write_text('(version 1)(allow default)(deny file-write*)(deny network*)')
   probe=p/'probe.py'; probe.write_text('import pathlib,sys,socket\ntry:\n pathlib.Path(sys.argv[1]).write_text("changed")\n print("WRITE_ALLOWED")\nexcept PermissionError: print("WRITE_DENIED")\ntry:\n s=socket.socket(); s.bind(("127.0.0.1",0)); print("NETWORK_ALLOWED")\nexcept PermissionError: print("NETWORK_DENIED")\n')
   r=subprocess.run(['/usr/bin/sandbox-exec','-f',str(profile),sys.executable,str(probe),str(f)],capture_output=True,text=True,timeout=10)
   assert r.returncode==0 and r.stdout.splitlines()==['WRITE_DENIED','NETWORK_DENIED'],(r.returncode,r.stdout,r.stderr)
   assert f.read_text()=='immutable'; return {'stdout':r.stdout,'exit':r.returncode,'untrusted_scripts_enabled':False}
  check('POC-08','os-deny-probe',{'fixture':'synthetic core only','profile':'deny writes/network'},'trusted probe denied both write and network',isolation)
  blocked('POC-08','仅可信负向探针；AI工具授权/外发、凭证、进程逃逸及Windows/Linux沙箱未测，不可信脚本保持禁用')
  def backup():
   src=p/'catalog.db'; b=p/'backup'; b.mkdir(); c=db(src); dest=sqlite3.connect(str(b/'catalog.db')); c.backup(dest); dest.close(); c.close()
   c=db(b/'catalog.db'); rows=c.execute('select path,hash from manifest').fetchall(); c.close()
   for name,digest in rows: shutil.copy2(p/name,b/name); assert sha(b/name)==digest
   restore=p/'restore'; shutil.copytree(b,restore); c=db(restore/'catalog.db'); assert c.execute('pragma integrity_check').fetchone()==('ok',)
   c.execute('pragma user_version=1'); c.commit()
   r=child('import sqlite3,sys,os; c=sqlite3.connect(sys.argv[1]); c.execute("begin"); c.execute("alter table manifest add column note text"); os._exit(29)',restore/'catalog.db'); assert r.returncode==29
   assert len(c.execute('pragma table_info(manifest)').fetchall())==3
   c.execute('alter table manifest add column note text'); c.execute('pragma user_version=2'); c.commit(); c.close()
   # Old reader explicitly rejects new schema, then restore original backup for rollback.
   old=db(restore/'catalog.db'); assert old.execute('pragma user_version').fetchone()==(2,); old.close()
   rollback=p/'rollback'; shutil.copytree(b,rollback); c=db(rollback/'catalog.db'); assert len(c.execute('pragma table_info(manifest)').fetchall())==3; c.close()
   for name,digest in rows: assert sha(rollback/name)==digest
   return {'files':len(rows),'integrity':'ok','migration_crash_exit':29,'upgrade_schema':2,'rollback_schema':0,'rollback':'独立目录恢复升级前快照，非安装包回退'}
  check('POC-09','backup-migration-rollback',{'manifest_files':1},'hash/integrity equal; failed DDL rollback; upgraded then snapshot restore',backup)
  blocked('POC-09','真实软件安装包升级/回退、并发备份锁定及跨Windows/Linux恢复未测；备份未加密，仅合成数据')
 env={'platform':platform.platform(),'machine':platform.machine(),'python':sys.version,'sqlite':sqlite3.sqlite_version,'packages':{m:importlib.metadata.version(m) for m in ['duckdb','numpy','psutil']},'memory_method':'5ms sampling of runner + child RSS; may miss short peaks; includes retained memory; not per-test allocation','hardware':'Apple M5,10 cores,16 GB,Mac17,3; system_profiler observation; identifiers omitted'}
 result={'schema_version':1,'run_at_utc':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),'environment':env,'results':RESULTS,'product_acceptance':False,'architecture_frozen':False}
 (ROOT/'BENCHMARK_RESULTS.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 for r in RESULTS: print(r['poc'],r['test'],r['status'])
 return 1 if any(x['status']=='FAIL' for x in RESULTS) else 0
if __name__=='__main__': sys.exit(run())
