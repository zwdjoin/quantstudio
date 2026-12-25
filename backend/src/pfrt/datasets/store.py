from pathlib import Path
import sqlite3,json,uuid,os,hashlib,shutil,time
import duckdb
from .catalog import LocalCatalog
from .model import validate,utc
VERSION='datasets-m11.1'
CATALOG_DDL=(
 'create table if not exists snapshots(id text primary key,manifest text not null)',
 'create table if not exists refs(owner text,version text,primary key(owner,version),foreign key(version) references snapshots(id))',
 'create table if not exists visible_versions(version text primary key,kind text not null,created_at text not null default current_timestamp)',
)
def digest(p,check=lambda:None):
 h=hashlib.sha256()
 with os.fdopen(os.open(p,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)),'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):
   check();h.update(b)
 return h.hexdigest()
def fsync_dir(p):
 if os.name=='nt':raise OSError('WINDOWS_DURABILITY_NOT_VERIFIED')
 fd=os.open(p,os.O_RDONLY)
 try:os.fsync(fd)
 finally:os.close(fd)
class Store(LocalCatalog):
 memory_limit="128MB"
 kinds=("facts","actions")
 def validate_payload(self,payload):return validate(payload)
 def metadata(self,data):return {}
 def __init__(self,root):
  self.root=Path(root).absolute()
  if self.root.is_symlink():raise ValueError('ROOT_SYMLINK')
  self.root.mkdir(parents=True,exist_ok=True);self.root=self.root.resolve()
  for folder in ['staging','versions']:
   if (self.root/folder).is_symlink():raise ValueError('DIRECTORY_SYMLINK')
   (self.root/folder).mkdir(exist_ok=True)
  self.cache={};self.hash_reads=0
  with self.db() as c:
   for statement in CATALOG_DDL:c.execute(statement)
 def db(self):
  if (self.root/'catalog.sqlite').is_symlink():raise ValueError('CATALOG_SYMLINK')
  c=sqlite3.connect(self.root/'catalog.sqlite',timeout=10);c.execute('pragma foreign_keys=ON');c.execute('pragma synchronous=FULL');return c
 def path(self,name):
  p=self.root/name
  if Path(name).is_absolute() or '..' in Path(name).parts:raise ValueError('UNSAFE_PATH')
  for part in [p,*p.parents]:
   if part.is_symlink():raise ValueError('SYMLINK')
  if not p.resolve().is_relative_to(self.root.resolve()):raise ValueError('ESCAPE')
  return p
 def publish(self,payload,failpoint=None,*,catalog_commit=True,validated=False):
  data=payload if validated else self.validate_payload(payload)
  # Allow for temporary JSON and Parquet; check again before atomic promotion.
  self.require_space(2*sum(len(json.dumps(row)) for kind in self.kinds for row in data[kind]))
  v=uuid.uuid4().hex;stage=self.path('staging/'+v);dest=self.path('versions/'+v);stage.mkdir()
  def fail(point):
   if failpoint==point:raise RuntimeError('INJECTED_'+point)
  m={'version':v,'schema_version':1,'quality_status':'VALIDATED_SYNTHETIC','implementation_version':VERSION,'source':data['source'],'license':data['license'],'calendar':data['calendar'],'instruments':data['instruments'],'files':{}}
  m.update(self.metadata(data))
  d=duckdb.connect();d.execute("set memory_limit='"+self.memory_limit+"'");d.execute('set threads=1')
  try:
   for kind in self.kinds:
    if not data[kind]:m['files'][kind]=None;continue
    src=stage/(kind+'.json');src.write_text(json.dumps(data[kind]));out=stage/(kind+'.parquet')
    # Preserve decimal strings and ISO timestamps without inferred coercion.
    cols=','.join('"'+k+'":"'+('BIGINT' if k=='revision' else 'VARCHAR')+'"' for k in data[kind][0])
    d.sql('select * from read_json(?,columns={'+cols+'})',params=[str(src)]).write_parquet(str(out));src.unlink()
    with out.open('rb') as f:os.fsync(f.fileno())
    m['files'][kind]={'path':f'versions/{v}/{kind}.parquet','sha256':digest(out),'rows':len(data[kind])}
    fail('after_'+kind)
   (stage/'manifest.json').write_text(json.dumps(m,sort_keys=True))
   with (stage/'manifest.json').open('rb') as f:os.fsync(f.fileno())
   self.require_space((stage/'manifest.json').stat().st_size);fsync_dir(stage);fail('before_rename');os.rename(stage,dest);fsync_dir(self.root/'staging');fsync_dir(self.root/'versions');fail('after_rename')
   if catalog_commit:
    with self.db() as c:
     c.execute('insert into snapshots values(?,?)',(v,json.dumps(m,sort_keys=True)))
     c.execute("insert or ignore into visible_versions(version,kind) values(?,'snapshot')",(v,))
     if c.execute("select 1 from sqlite_master where type='table' and name='center_active_version'").fetchone():
      c.execute("insert into center_active_version(slot,version) values(1,?) on conflict(slot) do update set version=excluded.version",(v,))
     fail('before_commit')
   fail('after_commit');return v
  finally:d.close()
 def manifest(self,v):
  with self.db() as c:row=c.execute('select manifest from snapshots where id=?',(v,)).fetchone()
  if row is None:raise ValueError('UNKNOWN_VERSION')
  return json.loads(row[0])
 def verify(self,v,strict=False):
  m=Store.manifest(self,v)
  for f in m['files'].values():
   if f is None:continue
   p=self.path(f['path']);s=p.stat();signature=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,f['sha256'])
   if strict or self.cache.get(str(p))!=signature:
    self.hash_reads+=1;h=digest(p)
    after=p.stat()
    if h!=f['sha256'] or (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):
     self.cache.pop(str(p),None);raise ValueError('INTEGRITY_FAILURE')
    self.cache[str(p)]=signature
  return m
 def query(self,v,kind='facts',as_of='9999-01-01T00:00:00+00:00',strict=False):
  if kind not in ['facts','actions']:raise ValueError('DATASET')
  cutoff=utc(as_of);m=self.verify(v,strict);f=m['files'][kind]
  if f is None:return []
  p=self.path(f['path']);before=p.stat();d=duckdb.connect();d.execute("set memory_limit='"+self.memory_limit+"'");d.execute('set threads=1')
  try:
   key='instrument_id,period_end,statement,scope,field,source,currency,unit' if kind=='facts' else 'action_id'
   c=d.execute('select * from read_parquet(?) where available_at<=? qualify row_number() over(partition by '+key+' order by '+('revision desc,available_at desc' if kind=='facts' else 'available_at desc')+')=1 order by '+key,[str(p),cutoff]);rows=[dict(zip([x[0] for x in c.description],r)) for r in c.fetchall()]
  finally:d.close()
  after=p.stat()
  if (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)!=(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns):self.cache.pop(str(p),None);raise ValueError('MUTATED_DURING_QUERY')
  return rows
 def append_facts(self,v,rows):
  m=self.verify(v,strict=True);data={k:m[k] for k in ['source','license','calendar','instruments']}
  d=duckdb.connect();d.execute("set memory_limit='"+self.memory_limit+"'");d.execute('set threads=1')
  try:
   for kind in ['facts','actions']:
    f=m['files'][kind]
    if f is None:data[kind]=[];continue
    c=d.execute('select * from read_parquet(?)',[str(self.path(f['path']))]);data[kind]=[dict(zip([x[0] for x in c.description],r)) for r in c.fetchall()]
  finally:d.close()
  # Duplicate revisions are errors; no existing row is silently replaced.
  self.verify(v,strict=True)
  data['facts'].extend(rows);return self.publish(data)
 def reference(self,owner,v):
  self.verify(v,strict=True)
  with self.db() as c:c.execute('insert or ignore into refs values(?,?)',(owner,v))
 def recover(self):
  with self.db() as c:ids=[x[0] for x in c.execute('select id from snapshots')];refs=c.execute('select owner,version from refs').fetchall()
  invalid=[]
  for v in ids:
   try:Store.verify(self,v,strict=True)
   except (ValueError,OSError):invalid.append(v)
  return {'committed':ids,'invalid':invalid,'references':refs,'orphans':[p.name for p in (self.root/'versions').iterdir() if p.name not in ids],'staging':[p.name for p in (self.root/'staging').iterdir()],'deleted':[]}
 def remove_orphan(self,v,grace_seconds=86400):
  # Explicit conservative cleanup only; no automatic deletion of committed/history data.
  if len(v)!=32 or any(c not in '0123456789abcdef' for c in v):raise ValueError('INVALID_VERSION')
  with self.db() as c:
   if c.execute('select 1 from snapshots where id=?',(v,)).fetchone() or c.execute('select 1 from refs where version=?',(v,)).fetchone():raise ValueError('REFERENCED_OR_COMMITTED')
   p=self.path('versions/'+v)
   if grace_seconds<86400 or time.time()-p.stat().st_mtime<grace_seconds:raise ValueError('ORPHAN_GRACE')
   shutil.rmtree(p);fsync_dir(self.root/'versions')
