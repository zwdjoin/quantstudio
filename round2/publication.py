"""Synthetic single-publisher commit protocol with explicit fault checkpoints."""
from pathlib import Path
import os,sqlite3,hashlib,errno
STAGES=['job_committed','staging_created','data_written','file_fsynced','validated','file_published','directory_fsynced','transaction_started','manifest_inserted','job_updated','before_commit','committed']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def connect(root):
 c=sqlite3.connect(str(root/'catalog.sqlite'),timeout=5);c.execute('pragma journal_mode=WAL');c.execute('pragma synchronous=FULL')
 c.executescript('create table if not exists manifest(version text primary key,path text,hash text);create table if not exists jobs(id text primary key,status text);');c.commit();return c
def publish(root,version,hook=lambda stage:None,invalid=False,fail=None,rows=1000):
 root=Path(root);c=connect(root);tmp=root/(version+'.staging');target=root/(version+'.parquet');committed=False
 def point(stage):
  hook(stage)
  if stage==fail:raise OSError(errno.ENOSPC,'synthetic ENOSPC at '+stage)
 try:
  c.execute('insert into jobs values(?,?)',(version,'running'));c.commit();point('job_committed')
  with tmp.open('xb'):pass
  point('staging_created')
  import duckdb
  if invalid:tmp.write_bytes(b'corrupt')
  else:
   con=duckdb.connect();con.execute("set memory_limit='64MB'");con.execute('set threads=1');con.sql('select i as id,i*2 as value from range('+str(int(rows))+') t(i)').write_parquet(str(tmp));con.close()
  point('data_written')
  with tmp.open('rb') as f:os.fsync(f.fileno())
  point('file_fsynced')
  con=duckdb.connect();con.execute("set memory_limit='64MB'");con.execute('set threads=1')
  try:
   n,total=con.execute('select count(*),sum(value) from read_parquet(?)',[str(tmp)]).fetchone();assert (n,total)==(rows,rows*(rows-1))
  finally:con.close()
  digest=sha(tmp);point('validated')
  # Same-filesystem exclusive link gives no-overwrite publication even on duplicate attempts.
  os.link(tmp,target);tmp.unlink();point('file_published')
  fd=os.open(str(root),os.O_RDONLY)
  try:os.fsync(fd)
  finally:os.close(fd)
  point('directory_fsynced');c.execute('begin immediate');point('transaction_started');c.execute('insert into manifest values(?,?,?)',(version,target.name,digest));point('manifest_inserted');c.execute('update jobs set status=? where id=?',('succeeded',version));point('job_updated');point('before_commit');c.commit();committed=True;point('committed')
 finally:
  if not committed:c.rollback()
  c.close()
def inspect(root):
 c=connect(root);rows=c.execute('select version,path,hash from manifest order by version').fetchall();jobs=c.execute('select id,status from jobs order by id').fetchall();integrity=c.execute('pragma integrity_check').fetchone()[0];c.close();errors=[]
 for v,p,h in rows:
  f=root/p
  if not f.is_file():errors.append([v,'MISSING'])
  elif sha(f)!=h:errors.append([v,'CORRUPT'])
 refs={p for _,p,_ in rows};orphans=sorted(p.name for p in root.glob('*.parquet') if p.name not in refs)
 return {'manifest':rows,'jobs':jobs,'integrity':integrity,'errors':errors,'orphans':orphans,'staging':sorted(p.name for p in root.glob('*.staging'))}
