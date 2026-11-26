"""Synthetic smoke tests; no production implementation or real market data."""
import sqlite3, tempfile, subprocess, sys, pathlib, json, hashlib, os, platform, time, importlib.util
results=[]
def check(name, fn):
 t=time.perf_counter()
 try: detail=fn(); status='PASS'
 except Exception as e: detail=repr(e); status='FAIL'
 results.append(dict(test=name,status=status,detail=detail,elapsed_ms=round((time.perf_counter()-t)*1000,2)))
def db(p):
 c=sqlite3.connect(p); c.execute('pragma journal_mode=WAL'); c.execute('pragma synchronous=FULL'); return c
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d); f=p/'catalog.db'; c=db(f)
 def pit():
  c.execute('create table revisions (available text primary key, amount integer)'); c.executemany('insert into revisions values (?,?)',[('2025-04-20',10),('2025-06-01',9)]) ; c.commit()
  q=lambda t:c.execute('select amount from revisions where available<=? order by available desc limit 1',(t,)).fetchone()
  assert [q(x) for x in ['2025-04-19','2025-04-20','2025-05-01','2025-06-01']]==[None,(10,),(10,),(9,)]
  return '披露前空值；修订前旧值；修订后新值'
 check('POC06-PIT',pit)
 def publish():
  c.execute('create table manifest (id text primary key, path text, sha text)'); c.commit()
  file=p/'unpublished.bin'; file.write_bytes(b'synthetic'); sha=hashlib.sha256(file.read_bytes()).hexdigest()
  # Kill writer after file creation and uncommitted catalog insert.
  code='import sqlite3,sys,os; c=sqlite3.connect(sys.argv[1]); c.execute("insert into manifest values (?,?,?)",("v1",sys.argv[2],sys.argv[3])); os._exit(9)'
  r=subprocess.run([sys.executable,'-c',code,str(f),str(file),sha]); assert r.returncode==9
  assert c.execute('select count(*) from manifest').fetchone()[0]==0 and file.exists()
  c.execute('insert into manifest values (?,?,?)',('v1',str(file),sha)); c.commit()
  assert hashlib.sha256(pathlib.Path(c.execute('select path from manifest').fetchone()[0]).read_bytes()).hexdigest()==sha
  return '未提交目录不可见，孤儿文件可识别；正式提交后校验通过（非断电测试）'
 check('POC03-COMMIT',publish)
 def backup():
  dest=sqlite3.connect(p/'backup.db'); c.backup(dest); assert dest.execute('pragma integrity_check').fetchone()==('ok',); assert dest.execute('select count(*) from revisions').fetchone()==(2,); dest.close(); return 'SQLite在线备份恢复，完整性及记录数一致；未覆盖外部文件'
 check('POC09-SQLITE',backup)
 def jobs():
  c.execute('create table jobs (key text primary key, state text, lease_until integer)'); c.executemany('insert or ignore into jobs values (?,?,?)',[('daily:2025-01-01','running',10)]*2); c.commit(); assert c.execute('select count(*) from jobs').fetchone()==(1,)
  c.execute("update jobs set state='queued' where state='running' and lease_until<20"); c.commit(); assert c.execute('select state from jobs').fetchone()==('queued',); return '唯一任务键去重；过期租约恢复待执行；未证明外部副作用恰好一次'
 check('POC07-JOBS',jobs)
 def ma():
  import pandas as pd
  out=pd.Series([1,2,3,4,5]).rolling(3,min_periods=3).mean(); assert out.iloc[:2].isna().all() and out.iloc[2:].tolist()==[2,3,4]; return 'MA(3)预热为空，参考值2/3/4；未实现通达信解析'
 check('POC05-MA',ma)
 def backtest():
  # signal at day 1 close, execution at day 2 open, fee 1; day 2 close marked to market
  cash=1000; qty=10; open2=11; close2=12; fee=1
  cash-=qty*open2+fee; nav=cash+qty*close2; assert cash==889 and nav==1009
  return '次日开盘成交，费用扣除，期末净值1009；仅手算参考夹具，不是回测引擎'
 check('POC06-REFERENCE',backtest)
 def fts():
  c.execute("create virtual table kb using fts5(body, tokenize='trigram')"); c.execute('insert into kb values (?)',('净资产收益率计算原理',)); assert c.execute('select count(*) from kb where kb match ?',('净资产',)).fetchone()==(1,); return '中文三字检索命中；短词、同义词、语义检索未验证'
 check('EXTRA-FTS',fts)
 c.close()
print(json.dumps({'environment':{'os':platform.platform(),'python':sys.version,'sqlite':sqlite3.sqlite_version,'packages':{x:bool(importlib.util.find_spec(x)) for x in ['duckdb','pyarrow','polars','pandas','fastapi']}},'results':results},ensure_ascii=False,indent=2))
