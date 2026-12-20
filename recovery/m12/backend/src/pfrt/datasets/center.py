"""Unified snapshot publication/query coordinator. Trusted single-writer directory only."""
from pathlib import Path
from decimal import Decimal,localcontext,ROUND_HALF_EVEN
import os,json,hashlib,sqlite3,shutil,time,uuid
import duckdb
from pydantic import BaseModel,ConfigDict,Field
from typing import Literal,Optional
from datetime import datetime
from zoneinfo import ZoneInfo
from .store import Store,fsync_dir,digest
from .center_model import validate,KEYS,DataValidationError
from .model import utc,day
from pfrt.master import Master
VERSION='datasets-m12.1'
class Query(BaseModel):
 model_config=ConfigDict(extra='forbid')
 version:str=Field(pattern=r'^[a-f0-9]{32}$')
 dataset:Literal['facts','actions','market_bar','factors']
 as_of:str
 instruments:list[str]=Field(default_factory=list,max_length=1000)
 start:Optional[str]=None
 end:Optional[str]=None
 limit:int=Field(default=100000,ge=1,le=1000000,strict=True)
class Center(Store):
 memory_limit='512MB'
 kinds=('facts','actions','market_bar','factors')
 def __init__(self,root):
  super().__init__(root);self.request=None;self.request_hash=None
  with self.db() as c:c.execute('create table if not exists requests(id text primary key,input_hash text not null,state text not null,version text)')
 def latest_version(self):
  with self.db() as c:row=c.execute('select id from snapshots order by rowid desc limit 1').fetchone()
  if row is None:raise ValueError('NO_PUBLISHED_VERSION')
  self.verify(row[0],strict=True);return row[0]
 def list_versions(self,limit=50):
  if not isinstance(limit,int) or not 1<=limit<=100:raise ValueError('VERSION_LIST_LIMIT')
  with self.db() as c:rows=c.execute("select id,manifest from snapshots where json_extract(manifest,'$.schema_version')=2 and json_extract(manifest,'$.source')='synthetic-m11' and json_extract(manifest,'$.license')='project-test-only' and json_extract(manifest,'$.quality_status')='VALIDATED_SYNTHETIC' order by rowid desc limit ?",(limit,)).fetchall()
  result=[]
  for version,text in rows:
   manifest=json.loads(text)
   result.append({'version':version,'source':manifest['source'],'license':manifest['license'],'quality_status':manifest['quality_status'],'synthetic':True})
  return result
 def query(self,*args,**kwargs):raise ValueError('USE_EXPLICIT_PIT_QUERY_CONTRACT')
 def publish(self,*args,**kwargs):raise ValueError('USE_PUBLICATION_REQUEST_COORDINATOR')
 def validate_payload(self,payload):return validate(payload)
 def metadata(self,data):return {**{k:data[k] for k in ['master','issuers','sessions']},'action_corrections':data.get('action_corrections',[]),'action_identities':[{k:a[k] for k in ['action_id','instrument_id','type','source','currency']} for a in data['actions']],'schema_version':2,'implementation_version':VERSION,'request_id':self.request,'request_hash':self.request_hash,'quality_status':'QUARANTINED' if any(r['quality']!='VALID' for r in data['market_bar']) else 'VALIDATED_SYNTHETIC'}
 def publish_request(self,payload,request_id,failpoint=None):
  if not request_id or len(request_id)>128 or not all(c.isalnum() or c in '_-' for c in request_id):raise ValueError('REQUEST_ID')
  data=self.validate_payload(payload)
  with self.db() as c:
   old_master={};old_actions={}
   for old_version,text in c.execute('select id,manifest from snapshots'):
    old_snapshot=json.loads(text)
    identities=old_snapshot.get('action_identities')
    if identities is None and old_snapshot.get('schema_version')==2:
     self.verify(old_version,strict=True);file=old_snapshot['files'].get('actions');identities=[]
     if file:
      reader=duckdb.connect()
      try:
       rows=reader.execute('select action_id,instrument_id,type,source,currency from read_parquet(?)',[str(self.path(file['path']))]).fetchall();identities=[dict(zip(['action_id','instrument_id','type','source','currency'],row)) for row in rows]
      finally:reader.close()
    for x in identities or []:old_actions[x['action_id']]=(x['instrument_id'],x['type'],x['source'],x['currency'])
    for x in old_snapshot.get('master',[]):old_master[x['instrument_id']]=(x['issuer_id'],x['exchange'],x['asset_type'])
  for x in data['master']:
   if x['instrument_id'] in old_master and old_master[x['instrument_id']]!=(x['issuer_id'],x['exchange'],x['asset_type']):raise ValueError('STABLE_ID_REBINDING')
  for action in data['actions']:
   if action['action_id'] in old_actions and old_actions[action['action_id']]!=(action['instrument_id'],action['type'],action['source'],action['currency']):raise DataValidationError('ACTION_IDENTITY_IMMUTABLE_USE_NEW_ID_CORRECTION')
  h=hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()
  with self.db() as c:
   row=c.execute('select input_hash,state,version from requests where id=?',(request_id,)).fetchone()
   if row and row[0]!=h:raise ValueError('IDEMPOTENCY_CONFLICT')
   # Confirm durable catalog state even if a prior attempt died before acknowledging it.
   committed=[v for v,m in c.execute('select id,manifest from snapshots') if json.loads(m).get('request_id')==request_id]
   if committed:
    m=self.verify(committed[0],strict=True)
    if m.get('request_hash')!=h:raise ValueError('IDEMPOTENCY_CONFLICT')
    c.execute('insert or replace into requests values(?,?,?,?)',(request_id,h,'COMMITTED',committed[0]));return committed[0]
   c.execute('insert or replace into requests values(?,?,?,NULL)',(request_id,h,'PREPARING'))
  self.request=request_id;self.request_hash=h
  try:
   v=super().publish(data,failpoint)
   with self.db() as c:c.execute('update requests set state=?,version=? where id=?',('COMMITTED',v,request_id))
   return v
  finally:self.request=None;self.request_hash=None
 def request_status(self,request_id):
  with self.db() as c:row=c.execute('select input_hash,state,version from requests where id=?',(request_id,)).fetchone()
  if row is None:return None
  # Scan manifests, never assume a missing response means rollback.
  with self.db() as c:matches=[v for v,m in c.execute('select id,manifest from snapshots') if json.loads(m).get('request_id')==request_id]
  return {'input_hash':row[0],'state':'COMMITTED' if matches else 'NOT_COMMITTED','version':matches[0] if matches else None}
 def recover(self):
  result=super().recover()
  with self.db() as c:
   for rid, in c.execute('select id from requests').fetchall():
    status=self.request_status(rid);c.execute('update requests set state=?,version=? where id=?',(status['state'],status['version'],rid))
  return result
 def master(self,version):
  m=self.verify(version)
  if m['schema_version']!=2:raise ValueError('SCHEMA_VERSION')
  return Master(m)
 def fetch(self,query:Query,strict=False):
  cutoff=utc(query.as_of);m=self.verify(query.version,strict)
  if m.get('schema_version')!=2:raise ValueError('SCHEMA_VERSION')
  if m.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('QUALITY_REJECTED')
  kind=query.dataset;f=m['files'].get(kind)
  if f is None:return []
  known=set(m['instruments'])
  if any(k not in known for k in query.instruments):raise ValueError('UNKNOWN_INSTRUMENT')
  if query.start is not None:day(query.start)
  if query.end is not None:day(query.end)
  if query.start and query.end and query.start>query.end:raise ValueError('DATE_RANGE')
  p=self.path(f['path']);before=p.stat();d=duckdb.connect();d.execute("set memory_limit='256MB'");d.execute('set threads=2')
  where=['available_at<=?'];args=[str(p),cutoff];datefield='trade_date' if kind in ['market_bar','factors'] else 'period_end' if kind=='facts' else 'effective_date'
  if query.instruments:where.append('instrument_id IN ('+','.join('?' for _ in query.instruments)+')');args.extend(query.instruments)
  if query.start:where.append(datefield+'>=?');args.append(query.start)
  if query.end:where.append(datefield+'<=?');args.append(query.end)
  if kind=='actions':
   hidden=sorted(c['old_id'] for c in m.get('action_corrections',[]) if c['available_at']<=cutoff)
   if hidden:where.append('action_id NOT IN ('+','.join('?' for _ in hidden)+')');args.extend(hidden)
  key=','.join(KEYS[kind]);args.append(query.limit+1)
  try:
   c=d.execute('select * from read_parquet(?) where '+' AND '.join(where)+' qualify row_number() over(partition by '+key+' order by revision desc,available_at desc)=1 order by '+key+' limit ?',args);rows=[dict(zip([x[0] for x in c.description],row)) for row in c.fetchall()]
  finally:d.close()
  after=p.stat()
  if (before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):self.cache.pop(str(p),None);raise ValueError('MUTATED_DURING_QUERY')
  if kind=='actions':
   hidden={c['old_id'] for c in m.get('action_corrections',[]) if c['available_at']<=cutoff};rows=[r for r in rows if r['action_id'] not in hidden]
  if len(rows)>query.limit:raise ValueError('QUERY_LIMIT_EXCEEDED')
  return rows
 def adjusted_bars(self,query:Query,anchor_date):
  if query.dataset!='market_bar':raise ValueError('BAR_QUERY_REQUIRED')
  day(anchor_date)
  if anchor_date>datetime.fromisoformat(utc(query.as_of)).astimezone(ZoneInfo('Asia/Shanghai')).date().isoformat():raise ValueError('FUTURE_ADJUSTMENT_ANCHOR')
  bars=self.fetch(query);factors=self.fetch(Query(version=query.version,dataset='factors',as_of=query.as_of,instruments=query.instruments,limit=query.limit))
  by={(r['instrument_id'],r['trade_date']):Decimal(r['value']) for r in factors};out=[]
  for r in bars:
   if r['status']=='SUSPENDED':out.append(dict(r,price_view='adjusted_research_only'));continue
   factor=by.get((r['instrument_id'],r['trade_date']));anchor=by.get((r['instrument_id'],anchor_date))
   if factor is None or anchor is None:raise ValueError('MISSING_ADJUSTMENT_FACTOR')
   adjusted={}
   with localcontext() as context:
    context.prec=80
    for field in ['open','high','low','close']:
     value=(Decimal(r[field])*factor/anchor).quantize(Decimal('0.00000001'),rounding=ROUND_HALF_EVEN)
     if value<=0 or value.adjusted()>19:raise ValueError('ADJUSTED_PRICE_RANGE')
     adjusted[field]=str(value)
   out.append(dict(r,**adjusted,price_view='adjusted_research_only'))
  return out
 def append(self,version,kind,rows,request_id):
  if kind not in self.kinds:raise ValueError('DATASET')
  m=self.verify(version,strict=True);data={k:m[k] for k in ['calendar','instruments','source','license','master','issuers','sessions']};data['action_corrections']=m.get('action_corrections',[]);d=duckdb.connect();d.execute("set memory_limit='512MB'");d.execute('set threads=2')
  try:
   for dataset in self.kinds:
    f=m['files'][dataset]
    if f is None:data[dataset]=[];continue
    c=d.execute('select * from read_parquet(?)',[str(self.path(f['path']))]);data[dataset]=[dict(zip([x[0] for x in c.description],r)) for r in c.fetchall()]
  finally:d.close()
  self.verify(version,strict=True);data[kind].extend(rows);return self.publish_request(data,request_id)
 def backup(self,destination):
  dest=Path(destination)
  if dest.exists():raise ValueError('BACKUP_DEST_EXISTS')
  dest.mkdir(parents=True)
  with self.db() as src,sqlite3.connect(dest/'catalog.sqlite') as out:src.backup(out)
  with sqlite3.connect(dest/'catalog.sqlite') as c:versions=[(v,json.loads(m)) for v,m in c.execute('select id,manifest from snapshots')]
  # Catalog is frozen; subsequent commits remain online and outside this backup.
  for v,m in versions:
   self.verify(v,strict=True);shutil.copytree(self.path('versions/'+v),dest/'versions'/v)
  restored=Center(dest);state=restored.recover()
  if state['invalid']:raise ValueError('INVALID_BACKUP')
  return {'versions':len(versions),'destination':str(dest)}
 def restore_missing(self,backup,failpoint=None):
  other=Center(backup);state=other.recover()
  if state['invalid']:raise ValueError('INVALID_RESTORE')
  copied=[]
  for v in state['committed']:
   m=other.manifest(v)
   if m.get('schema_version')!=2 or m.get('source')!='synthetic-m11' or m.get('license')!='project-test-only':raise ValueError('RESTORE_SCHEMA_SOURCE')
   with self.db() as c:
    for old_text, in c.execute('select manifest from snapshots'):
     old=json.loads(old_text)
     if old.get('request_id')==m.get('request_id') and old['version']!=v:raise ValueError('RESTORE_REQUEST_LINEAGE_CONFLICT')
     identities={x['instrument_id']:(x['issuer_id'],x['exchange'],x['asset_type']) for x in old.get('master',[])}
     for x in m['master']:
      if x['instrument_id'] in identities and identities[x['instrument_id']]!=(x['issuer_id'],x['exchange'],x['asset_type']):raise ValueError('RESTORE_ID_REBINDING')
   with self.db() as c:existing=c.execute('select manifest from snapshots where id=?',(v,)).fetchone()
   if existing:
    if json.loads(existing[0])!=m:raise ValueError('RESTORE_VERSION_CONFLICT')
    self.verify(v,strict=True);continue
   dest=self.path('versions/'+v)
   if dest.exists():
    if json.loads((dest/'manifest.json').read_text())!=m:raise ValueError('RESTORE_ORPHAN_CONFLICT')
    for file in m['files'].values():
     if file and digest(self.path(file['path']))!=file['sha256']:raise ValueError('RESTORE_ORPHAN_CORRUPT')
   else:
    stage=self.path('staging/'+uuid.uuid4().hex);shutil.copytree(other.path('versions/'+v),stage)
    for p in stage.iterdir():
     with p.open('rb') as f:os.fsync(f.fileno())
    fsync_dir(stage);os.rename(stage,dest);fsync_dir(self.root/'versions')
   if failpoint=='after_files':raise RuntimeError('RESTORE_INTERRUPTED_AFTER_FILES')
   with self.db() as c:c.execute('insert into snapshots values(?,?)',(v,json.dumps(m,sort_keys=True)))
   copied.append(v)
  with other.db() as src,self.db() as c:
   for owner,v in src.execute('select owner,version from refs'):c.execute('insert or ignore into refs values(?,?)',(owner,v))
  return copied
 def clean_staging(self,version,grace_seconds=86400):
  if len(version)!=32 or any(c not in '0123456789abcdef' for c in version):raise ValueError('VERSION')
  with self.db() as c:
   if c.execute("select 1 from requests where state='PREPARING'").fetchone():raise ValueError('UNCONFIRMED_PUBLICATION')
  p=self.path('staging/'+version)
  if grace_seconds<86400 or time.time()-p.stat().st_mtime<grace_seconds:raise ValueError('STAGING_GRACE')
  shutil.rmtree(p);fsync_dir(self.root/'staging')
