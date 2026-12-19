from pathlib import Path
import duckdb,sqlite3,hashlib,os,shutil,time

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def db(root):
 c=sqlite3.connect(str(root/'catalog.sqlite'),timeout=5);c.execute('pragma journal_mode=WAL');c.execute('pragma synchronous=FULL');c.execute('create table if not exists versions(v integer primary key,minute text,facts text,mhash text,fhash text)');c.execute('pragma user_version=1');c.commit();return c
def publish(root,v):
 root=Path(root);root.mkdir(exist_ok=True);c=db(root);d=duckdb.connect();d.execute("set memory_limit='128MB'");d.execute('set threads=1');temps=[]
 try:
  minute=root/f'minute-{v}.parquet';facts=root/f'facts-{v}.parquet'
  for dest,query in [(minute,"select i id,i%1000 instrument_id,TIMESTAMP '2025-01-01 00:00:00'+i*INTERVAL 1 MINUTE event_time,(10000+i%100)::BIGINT price_cents from range(20000) t(i)"),(facts,"select i issuer_id, r revision_id, DATE '2024-12-31' period_end, case when r=1 then TIMESTAMP '2025-03-01' else TIMESTAMP '2025-04-01' end available_at,(1000+i*10+r+"+str(v)+")::BIGINT revenue_cents,'CNY_cent' unit,'synthetic' AS source_id from range(1000) t(i) cross join range(1,3) t2(r)")]:
   stage=Path(str(dest)+'.staging');temps.append(stage);d.sql(query).write_parquet(str(stage))
   with stage.open('rb') as f:os.fsync(f.fileno())
  assert d.execute('select count(*),sum(price_cents) from read_parquet(?)',[str(temps[0])]).fetchone()==(20000,200990000)
  assert d.execute('select count(*) from read_parquet(?)',[str(temps[1])]).fetchone()[0]==2000
  for stage,dest in zip(temps,[minute,facts]):os.link(stage,dest);stage.unlink()
  fd=os.open(root,os.O_RDONLY)
  try:os.fsync(fd)
  finally:os.close(fd)
  c.execute('insert into versions values(?,?,?,?,?)',(v,minute.name,facts.name,sha(minute),sha(facts)));c.commit()
 finally:d.close();c.close()
def query(root):
 c=sqlite3.connect(str(root/'catalog.sqlite'),timeout=5);row=c.execute('select * from versions order by v desc limit 1').fetchone();c.close();assert row
 v,m,f,mh,fh=row;d=duckdb.connect();d.execute("set memory_limit='128MB'");d.execute('set threads=1')
 try:
  result=d.execute('select count(*),sum(price_cents) from read_parquet(?)',[str(root/m)]).fetchone();assert result==(20000,200990000)
  observed=[]
  for when,rev in [('2025-02-28',0),('2025-03-15',1),('2025-04-15',2)]:
   values=d.execute('select count(*),sum(revenue_cents) from (select * from read_parquet(?) where available_at<=?::timestamp qualify row_number() over(partition by issuer_id order by revision_id desc)=1)',[str(root/f),when]).fetchone();expected=(0,None) if rev==0 else (1000,1000*1000+10*1000*999//2+1000*(rev+v));assert values==expected,(values,expected);observed.append(values)
  return {'version':v,'minute':result,'pit_revisions':observed}
 finally:d.close()
def backup_restore(root,dest):
 dest.mkdir();src=sqlite3.connect(str(root/'catalog.sqlite'));out=sqlite3.connect(str(dest/'catalog.sqlite'));src.backup(out);src.close();rows=out.execute('select * from versions').fetchall();out.close();before=rows[-1][0]
 # Intentionally allow the independent publisher to commit beyond the captured snapshot.
 time.sleep(3.2)
 for v,m,f,mh,fh in rows:
  for name,h in [(m,mh),(f,fh)]:shutil.copyfile(root/name,dest/name);assert sha(dest/name)==h
 check=sqlite3.connect(str(dest/'catalog.sqlite'));assert check.execute('pragma integrity_check').fetchone()[0]=='ok';check.close();result=query(dest);assert result['version']==before
 live=sqlite3.connect(str(root/'catalog.sqlite'));after=live.execute('select max(v) from versions').fetchone()[0];live.close();assert after>before,(before,after)
 return {'snapshot_max_version':before,'live_max_after_copy':after,'files':2*len(rows),'restored_query':result,'schema_version':1}
