"""Unified snapshot publication/query coordinator. Trusted single-writer directory only."""
from pathlib import Path
from decimal import Decimal,localcontext,ROUND_HALF_EVEN
import os,json,hashlib,sqlite3,shutil,time,uuid
import duckdb
import threading
import math
from pydantic import BaseModel,ConfigDict,Field
from typing import Literal,Optional
from datetime import datetime,timezone
import re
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
 offset:int=Field(default=0,ge=0,le=10000000,strict=True)
class Center(Store):
 memory_limit='512MB'
 kinds=('facts','actions','market_bar','factors')
 def __init__(self,root,*,group_reservation_lease_seconds=120.0,group_reservation_heartbeat_seconds=30.0):
  lease=float(group_reservation_lease_seconds);heartbeat=float(group_reservation_heartbeat_seconds)
  if not math.isfinite(lease) or lease<=0:raise ValueError('GROUP_RESERVATION_LEASE')
  if not math.isfinite(heartbeat) or heartbeat<=0 or heartbeat>=lease:raise ValueError('GROUP_RESERVATION_HEARTBEAT')
  self._group_reservation_lease_seconds=lease
  self._group_reservation_heartbeat_seconds=min(heartbeat,lease/3)
  super().__init__(root);self.request=None;self.request_hash=None
  self._publication_lock=threading.RLock()
  with self.db() as c:
   c.execute('create table if not exists requests(id text primary key,input_hash text not null,state text not null,version text)')
   c.execute('create table if not exists center_groups(global_version_id text primary key,package_id text not null unique,request_id text not null unique,input_hash text not null,manifest text not null)')
   c.execute('create table if not exists center_group_members(global_version_id text not null references center_groups(global_version_id),sequence integer not null,version_id text not null unique references snapshots(id),primary key(global_version_id,sequence))')
   c.execute('create table if not exists center_group_requests(request_id text primary key,input_hash text not null,global_version_id text not null,state text not null)')
   c.execute('create table if not exists center_group_reservations(package_id text primary key,request_id text not null unique,token integer not null,lease_until real not null)')
   c.execute('create table if not exists center_group_refs(owner text not null,global_version_id text not null references center_groups(global_version_id),primary key(owner,global_version_id))')
   c.execute('create table if not exists center_active_version(slot integer primary key check(slot=1),version text not null,updated_at text not null default current_timestamp)')
   c.execute('create table if not exists center_meta(key text primary key,value text not null)')
   # Migrate existing single snapshots into the unified visibility index. Group
   # members are deliberately excluded on every reopen.
   if c.execute("select 1 from center_meta where key='visible_versions_v1'").fetchone() is None:
    c.execute("insert or ignore into visible_versions(version,kind) select s.id,'snapshot' from snapshots s where not exists(select 1 from center_group_members m where m.version_id=s.id)")
    c.execute("insert into center_meta values('visible_versions_v1','done')")
 def _group_row(self,version):
  with self.db() as c:return c.execute('select manifest from center_groups where global_version_id=?',(version,)).fetchone()
 def _is_group_member(self,version):
  with self.db() as c:return c.execute('select 1 from center_group_members where version_id=?',(version,)).fetchone() is not None
 def active_version_id(self):
  """Read the durable active pointer without hashing partition contents."""
  with self.db() as c:row=c.execute('select version from center_active_version where slot=1').fetchone()
  if row is None:
   with self.db() as c:row=c.execute('select version from visible_versions order by rowid desc limit 1').fetchone()
  if row is None:raise ValueError('NO_PUBLISHED_VERSION')
  return row[0]
 def latest_version(self):
  version=self.active_version_id()
  self.verify(version,strict=True);return version
 def reference(self,owner,version):
  self.verify(version,strict=True)
  if self._group_row(version):
   with self.db() as c:c.execute('insert or ignore into center_group_refs values(?,?)',(owner,version))
  elif self._is_group_member(version):raise ValueError('VERSION_NOT_VISIBLE')
  else:super().reference(owner,version)
 def rollback(self,version):
  self.verify(version,strict=True)
  with self.db() as c:
   if c.execute('select 1 from visible_versions where version=?',(version,)).fetchone() is None:raise ValueError('VERSION_NOT_VISIBLE')
   c.execute("insert into center_active_version(slot,version) values(1,?) on conflict(slot) do update set version=excluded.version,updated_at=current_timestamp",(version,))
  return version
 def catalog_summary(self,limit=50):
  if type(limit) is not int or not 1<=limit<=100:raise ValueError('VERSION_LIST_LIMIT')
  usage=shutil.disk_usage(self.root);versions=[]
  for public in self.list_versions(limit):
   version=public['version'];manifest=self.manifest(version);assets=[]
   for name,item in manifest.get('files',{}).items():
    if item is None:continue
    if isinstance(item,dict) and isinstance(item.get('partitions'),list):
     for part in item['partitions']:assets.append(dict(dataset=name,bytes=part['bytes'],sha256=part['sha256'],rows=part['rows'],partition_id=part['partition_id']))
    elif isinstance(item,dict):
     assets.append(dict(dataset=name,bytes=self.path(item['path']).stat().st_size,sha256=item['sha256'],rows=item.get('rows')))
   versions.append({'version':version,'source':manifest['source'],'license':manifest['license'],'assets':assets,'quality_status':manifest['quality_status']})
  with self.db() as c:count=c.execute('select count(*) from visible_versions').fetchone()[0]
  return dict(free_bytes=usage.free,total_bytes=usage.total,reserve_bytes=self.reserve_bytes,version_count=count,versions=versions)
 def list_versions(self,limit=50):
  if not isinstance(limit,int) or not 1<=limit<=100:raise ValueError('VERSION_LIST_LIMIT')
  with self.db() as c:rows=[(r[0],) for r in c.execute('select version from visible_versions order by rowid desc')]
  result=[]
  for (version,) in rows:
   manifest=self.manifest(version)
   if manifest.get('schema_version')!=2 or manifest.get('source')!='synthetic-m11' or manifest.get('license')!='project-test-only' or manifest.get('quality_status')!='VALIDATED_SYNTHETIC':continue
   result.append({'version':version,'source':manifest['source'],'license':manifest['license'],'quality_status':manifest['quality_status'],'synthetic':True})
   if len(result)>=limit:break
  return result
 def query(self,*args,**kwargs):raise ValueError('USE_EXPLICIT_PIT_QUERY_CONTRACT')
 def publish(self,*args,**kwargs):raise ValueError('USE_PUBLICATION_REQUEST_COORDINATOR')
 def validate_payload(self,payload):return validate(payload)
 def metadata(self,data):return {**{k:data[k] for k in ['master','issuers','sessions']},'action_corrections':data.get('action_corrections',[]),'action_identities':[{k:a[k] for k in ['action_id','instrument_id','type','source','currency']} for a in data['actions']],'schema_version':2,'implementation_version':VERSION,'request_id':self.request,'request_hash':self.request_hash,'quality_status':'QUARANTINED' if any(r['quality']!='VALID' for r in data['market_bar']) else 'VALIDATED_SYNTHETIC'}
 def manifest(self,v,_group_child=False):
  row=self._group_row(v)
  if row:return json.loads(row[0])
  if not _group_child and self._is_group_member(v):raise ValueError('VERSION_NOT_VISIBLE')
  return super().manifest(v)
 def verify(self,v,strict=False,_group_child=False):
  row=self._group_row(v)
  if row:
   manifest=json.loads(row[0]);parts=manifest.get('files',{}).get('market_bar',{}).get('partitions',[])
   if len(parts)!=manifest.get('partition_count'):raise ValueError('GROUP_PARTITION_COUNT')
   total=0
   for part in parts:
    child=part.get('version_id')
    child_manifest=super().verify(child,strict=strict)
    entry=child_manifest.get('files',{}).get('market_bar')
    if entry is None or entry.get('path')!=part.get('path') or entry.get('sha256')!=part.get('sha256') or entry.get('rows')!=part.get('rows'):
     raise ValueError('GROUP_PARTITION_REFERENCE')
    total+=entry['rows']
   if total!=manifest.get('expected_rows'):raise ValueError('GROUP_ROW_COUNT')
   return manifest
  if not _group_child and self._is_group_member(v):raise ValueError('VERSION_NOT_VISIBLE')
  return super().verify(v,strict=strict)
 def publish_request(self,payload,request_id,failpoint=None):
  # `metadata()` reads this instance's request context while Store.publish is
  # writing. Serialize publishers on a Center object so concurrent callers
  # cannot stamp a snapshot with another request's lineage.
  with self._publication_lock:
   return self._publish_request_locked(payload,request_id,failpoint)
 def _publish_request_locked(self,payload,request_id,failpoint=None):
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
 def _reserve_group(self,request_id,package_id):
  now=time.time()
  with self.db() as c:
   c.execute('begin immediate')
   row=c.execute('select package_id,request_id,token,lease_until from center_group_reservations where package_id=? or request_id=?',(package_id,request_id)).fetchone()
   if row and row[3]>now:raise ValueError('GROUP_RESERVATION_BUSY')
   if row:c.execute('delete from center_group_reservations where package_id=?',(row[0],))
   meta=c.execute("select value from center_meta where key='group_fencing_token'").fetchone();token=(int(meta[0]) if meta else 0)+1
   c.execute("insert into center_meta(key,value) values('group_fencing_token',?) on conflict(key) do update set value=excluded.value",(str(token),))
   c.execute('insert into center_group_reservations values(?,?,?,?)',(package_id,request_id,token,now+self._group_reservation_lease_seconds))
   return token
 def _renew_group(self,request_id,package_id,token):
  now=time.time()
  with self.db() as c:
   c.execute('begin immediate')
   changed=c.execute('update center_group_reservations set lease_until=? where package_id=? and request_id=? and token=? and lease_until>?',(now+self._group_reservation_lease_seconds,package_id,request_id,token,now)).rowcount
   if changed:return True
   # The publisher may have committed and removed its reservation just before
   # the heartbeat woke. A committed request is complete, not a lost lease.
   row=c.execute('select state from center_group_requests where request_id=?',(request_id,)).fetchone()
   return bool(row and row[0]=='COMMITTED')
 def _release_group(self,request_id,package_id,token):
  with self.db() as c:c.execute('delete from center_group_reservations where package_id=? and request_id=? and token=?',(package_id,request_id,token))
 def publish_group_request(self,partition_payloads,request_id,package_id,failpoint=None,global_quality=None,metrics=None):
  with self._publication_lock:
   token=self._reserve_group(request_id,package_id)
   stop=threading.Event()
   def keep_lease():
    while not stop.wait(self._group_reservation_heartbeat_seconds):
     try:
      if not self._renew_group(request_id,package_id,token):return
     except Exception:
      # A transient catalog error is retried on the next interval; final
      # publication still checks token and expiry inside its SQLite txn.
      continue
   heartbeat=threading.Thread(target=keep_lease,name='center-group-lease-heartbeat',daemon=True);started=False
   try:
    heartbeat.start();started=True
    return self._publish_group_reserved(partition_payloads,request_id,package_id,failpoint,global_quality,token,metrics)
   except BaseException:
    self._release_group(request_id,package_id,token);raise
   finally:
    stop.set()
    if started:heartbeat.join(timeout=max(1.0,self._group_reservation_heartbeat_seconds*2))
 def _publish_group_reserved(self,partition_payloads,request_id,package_id,failpoint=None,global_quality=None,token=None,metrics=None):
  """Publish every staged Center partition plus one global version atomically.

  Partition files are fsynced before catalog work and remain invisible as
  orphans if publication fails. Snapshot member rows, member references, the
  global manifest, request idempotency record, and one visible global version
  become visible in the same SQLite transaction.
  """
  if not isinstance(request_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,96}',request_id):raise ValueError('REQUEST_ID')
  if not isinstance(package_id,str) or not re.fullmatch(r'[0-9a-f]{24}',package_id):raise ValueError('PACKAGE_ID')
  global_quality=global_quality or {'unit_status':'unknown','pit_available_at_status':'unknown'}
  if not isinstance(global_quality,dict) or global_quality.get('unit_status')!='unknown' or global_quality.get('pit_available_at_status')!='unknown':raise ValueError('UNKNOWN_UNIT_PIT_CANNOT_BE_UPGRADED')
  if failpoint is not None and failpoint not in ('during_commit','before_commit','after_commit') and not callable(failpoint):raise ValueError('FAILPOINT')
  global_version=hashlib.sha256(('center-global-v1:'+package_id).encode()).hexdigest()[:32]
  input_hash=hashlib.sha256(json.dumps({'package_id':package_id,'global_quality':global_quality},sort_keys=True,separators=(',',':')).encode()).hexdigest()
  with self.db() as c:
   prior=c.execute('select input_hash,global_version_id,state from center_group_requests where request_id=?',(request_id,)).fetchone()
   if prior:
    if prior[0]!=input_hash:raise ValueError('IDEMPOTENCY_CONFLICT')
    if prior[2]=='COMMITTED':
      self.verify(prior[1],strict=True)
      c.execute('delete from center_group_reservations where package_id=? and request_id=? and token=?',(package_id,request_id,token))
      return prior[1]
   existing=c.execute('select package_id,manifest from center_groups where global_version_id=?',(global_version,)).fetchone()
   if existing:
    if existing[0]!=package_id or json.loads(existing[1]).get('request_hash')!=input_hash:raise ValueError('GROUP_IDENTITY_CONFLICT')
    manifest=json.loads(existing[1]);self.verify(global_version,strict=True)
    c.execute('insert or replace into center_group_requests values(?,?,?,?)',(request_id,input_hash,global_version,'COMMITTED'))
    c.execute('delete from center_group_reservations where package_id=? and request_id=? and token=?',(package_id,request_id,token))
    return global_version
  staged=[];master_ids={};issuer_map={};calendar=set();source=None;license_name=None
  partition_started=time.perf_counter()
  for sequence,item in enumerate(partition_payloads,1):
   try:partition_id,payload=item
   except (TypeError,ValueError):raise ValueError('PARTITION_INPUT')
   if not isinstance(partition_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',partition_id):raise ValueError('PARTITION_ID')
   data=self.validate_payload(payload)
   if len(data['market_bar'])>1000000 or any(data[k] for k in ('facts','actions','factors')):raise ValueError('GROUP_DATASET_SCOPE')
   if source is None:source=data['source'];license_name=data['license']
   if data['source']!=source or data['license']!=license_name:raise ValueError('GROUP_SOURCE_MISMATCH')
   for entity in data['master']:
    prior=master_ids.get(entity['instrument_id'])
    if prior is not None and prior!=entity:raise ValueError('GROUP_MASTER_CONFLICT')
    master_ids[entity['instrument_id']]=entity
   for entity in data['issuers']:
    prior=issuer_map.get(entity['issuer_id'])
    if prior is not None and prior!=entity:raise ValueError('GROUP_ISSUER_CONFLICT')
    issuer_map[entity['issuer_id']]=entity
   calendar.update(data['calendar'])
   self.request=f'{request_id}_{sequence:05d}'
   self.request_hash=hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()
   try:version=super().publish(data,catalog_commit=False,validated=True)
   finally:self.request=None;self.request_hash=None
   child=json.loads(self.path(f'versions/{version}/manifest.json').read_text(encoding='utf-8'))
   entry=child['files']['market_bar']
   if entry is None:raise ValueError('EMPTY_GROUP_PARTITION')
   staged.append({'partition_id':partition_id,'sequence':sequence,'version_id':version,'rows':entry['rows'],'path':entry['path'],'sha256':entry['sha256'],'bytes':self.path(entry['path']).stat().st_size,'calendar':child['calendar'],'trade_date_min':child['calendar'][0],'trade_date_max':child['calendar'][-1]})
   del data,payload,item
  if metrics is not None:metrics['partition_write_seconds']=time.perf_counter()-partition_started
  if not staged:raise ValueError('EMPTY_GROUP')
  total=sum(part['rows'] for part in staged)
  parts=staged
  dedup_started=time.perf_counter()
  # A spillable global order proves uniqueness across partitions before commit.
  reader=duckdb.connect();reader.execute("set memory_limit='256MB'");reader.execute('set threads=1');reader.execute('set preserve_insertion_order=false')
  try:
   files=[str(self.path(part['path'])) for part in parts]
   cursor=reader.execute('select instrument_id,period,trade_date,source,revision from read_parquet(?) order by instrument_id,period,trade_date,source,revision',[files])
   previous=None
   while True:
    batch=cursor.fetchmany(8192)
    if not batch:break
    for key in batch:
     if key==previous:raise ValueError('GROUP_DUPLICATE_BUSINESS_REVISION')
     previous=key
  finally:reader.close()
  if metrics is not None:metrics['global_dedup_seconds']=time.perf_counter()-dedup_started
  manifest={'version':global_version,'global_version_id':global_version,'package_id':package_id,'request_id':request_id,'request_hash':input_hash,'classification':'synthetic','schema_version':2,'implementation_version':VERSION,'source':source,'license':license_name,'quality_status':'VALIDATED_SYNTHETIC','global_quality':global_quality,'calendar':sorted(calendar),'instruments':sorted(master_ids),'master':[master_ids[k] for k in sorted(master_ids)],'issuers':[issuer_map[k] for k in sorted(issuer_map)],'sessions':{},'partition_count':len(parts),'expected_rows':total,'files':{'facts':None,'actions':None,'factors':None,'market_bar':{'rows':total,'partitions':parts}},'published_at':datetime.now(timezone.utc).isoformat()}
  dates=manifest['calendar']
  for part in staged:
   child=json.loads(self.path(f"versions/{part['version_id']}/manifest.json").read_text(encoding='utf-8'))
   for day,sessions in child['sessions'].items():manifest['sessions'][day]=sessions
  if set(manifest['sessions'])!=set(dates):raise ValueError('GROUP_SESSION_CALENDAR')
  catalog_started=time.perf_counter()
  with self.db() as c:
   c.execute('begin immediate')
   reservation=c.execute('select request_id,token,lease_until from center_group_reservations where package_id=?',(package_id,)).fetchone()
   if reservation is None or reservation[0]!=request_id or reservation[1]!=token or reservation[2]<=time.time():raise ValueError('STALE_FENCING_TOKEN')
   prior=c.execute('select input_hash,global_version_id from center_group_requests where request_id=?',(request_id,)).fetchone()
   if prior and prior[0]!=input_hash:raise ValueError('IDEMPOTENCY_CONFLICT')
   c.execute('insert into center_groups values(?,?,?,?,?)',(global_version,package_id,request_id,input_hash,json.dumps(manifest,sort_keys=True)))
   for part in staged:
    child=json.loads(self.path(f"versions/{part['version_id']}/manifest.json").read_text(encoding='utf-8'))
    c.execute('insert into snapshots values(?,?)',(part['version_id'],json.dumps(child,sort_keys=True)))
    c.execute('insert into center_group_members values(?,?,?)',(global_version,part['sequence'],part['version_id']))
    if failpoint=='during_commit' and part['sequence']==1:raise RuntimeError('INJECTED_DURING_GROUP_COMMIT')
   c.execute("insert into visible_versions(version,kind) values(?,'group')",(global_version,))
   c.execute('insert or replace into center_group_requests values(?,?,?,?)',(request_id,input_hash,global_version,'COMMITTED'))
   c.execute("insert into center_active_version(slot,version) values(1,?) on conflict(slot) do update set version=excluded.version,updated_at=current_timestamp",(global_version,))
   c.execute('delete from center_group_reservations where package_id=? and request_id=? and token=?',(package_id,request_id,token))
   if callable(failpoint):failpoint(self,global_version)
   if failpoint=='before_commit':raise RuntimeError('INJECTED_BEFORE_GROUP_COMMIT')
  if metrics is not None:metrics['catalog_publish_seconds']=time.perf_counter()-catalog_started
  if failpoint=='after_commit':raise RuntimeError('INJECTED_AFTER_GROUP_COMMIT')
  return global_version
 def request_status(self,request_id):
  with self.db() as c:group=c.execute('select input_hash,state,global_version_id from center_group_requests where request_id=?',(request_id,)).fetchone()
  if group:return {'input_hash':group[0],'state':group[1],'version':group[2]}
  with self.db() as c:row=c.execute('select input_hash,state,version from requests where id=?',(request_id,)).fetchone()
  if row is None:return None
  # Scan manifests, never assume a missing response means rollback.
  with self.db() as c:matches=[v for v,m in c.execute('select id,manifest from snapshots') if json.loads(m).get('request_id')==request_id]
  return {'input_hash':row[0],'state':'COMMITTED' if matches else 'NOT_COMMITTED','version':matches[0] if matches else None}
 def recover(self):
  result=super().recover()
  with self.db() as c:
   c.execute('begin immediate')
   expired=c.execute('delete from center_group_reservations where lease_until<=?',(time.time(),)).rowcount
   active_reservations=c.execute('select count(*) from center_group_reservations').fetchone()[0]
  with self.db() as c:
   for rid, in c.execute('select id from requests').fetchall():
    status=self.request_status(rid);c.execute('update requests set state=?,version=? where id=?',(status['state'],status['version'],rid))
   groups=[r[0] for r in c.execute('select global_version_id from center_groups')]
   members={r[0] for r in c.execute('select version_id from center_group_members')}
   group_requests=[r[0] for r in c.execute('select request_id from center_group_requests')]
  invalid_groups=set()
  for version in groups:
   try:self.verify(version,strict=True)
   except (ValueError,OSError):invalid_groups.add(version)
  committed=[v for v in result['committed'] if v not in members]+groups
  invalid=[v for v in result['invalid'] if v not in members]+sorted(invalid_groups)
  with self.db() as c:
   for rid in group_requests:
    status=self.request_status(rid);c.execute('update center_group_requests set state=? where request_id=?',(status['state'],rid))
   active=c.execute('select version from center_active_version where slot=1').fetchone()
   group_refs=c.execute('select owner,global_version_id from center_group_refs').fetchall()
  if active and active[0] not in committed:invalid.append(active[0])
  return {**result,'committed':committed,'invalid':invalid,'group_references':group_refs,'expired_group_reservations':expired,'active_group_reservations':active_reservations}
 def master(self,version):
  m=self.verify(version)
  if m['schema_version']!=2:raise ValueError('SCHEMA_VERSION')
  return Master(m)
 def fetch(self,query:Query,strict=False,_group_child=False):
  group_row=self._group_row(query.version)
  if group_row:
   manifest=self.verify(query.version,strict)
   if manifest.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('QUALITY_REJECTED')
   if any(x not in set(manifest['instruments']) for x in query.instruments):raise ValueError('UNKNOWN_INSTRUMENT')
   kind=query.dataset;group_file=manifest.get('files',{}).get(kind)
   if group_file is None:return []
   if query.start is not None:day(query.start)
   if query.end is not None:day(query.end)
   if query.start and query.end and query.start>query.end:raise ValueError('DATE_RANGE')
   parts=[]
   for part in group_file['partitions']:
    if query.start and part.get('trade_date_max') and part['trade_date_max']<query.start:continue
    if query.end and part.get('trade_date_min') and part['trade_date_min']>query.end:continue
    parts.append(str(self.path(part['path'])))
   if not parts:return []
   cutoff=utc(query.as_of);datefield='trade_date' if kind in ['market_bar','factors'] else 'period_end' if kind=='facts' else 'effective_date'
   where=['available_at<=?'];args=[parts,cutoff]
   if query.instruments:where.append('instrument_id IN ('+','.join('?' for _ in query.instruments)+')');args.extend(query.instruments)
   if query.start:where.append(datefield+'>=?');args.append(query.start)
   if query.end:where.append(datefield+'<=?');args.append(query.end)
   key=','.join(KEYS[kind]);args.extend((query.limit,query.offset))
   db=duckdb.connect();db.execute("set memory_limit='256MB'");db.execute('set threads=2')
   try:
    cursor=db.execute('select * from read_parquet(?) where '+' AND '.join(where)+' qualify row_number() over(partition by '+key+' order by revision desc,available_at desc)=1 order by '+key+' limit ? offset ?',args)
    names=[x[0] for x in cursor.description];rows=[dict(zip(names,row)) for row in cursor.fetchall()]
   finally:db.close()
   return rows
  if not _group_child and self._is_group_member(query.version):raise ValueError('VERSION_NOT_VISIBLE')
  cutoff=utc(query.as_of);m=self.verify(query.version,strict,_group_child=_group_child)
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
  key=','.join(KEYS[kind]);args.extend((query.limit+1,query.offset))
  try:
   c=d.execute('select * from read_parquet(?) where '+' AND '.join(where)+' qualify row_number() over(partition by '+key+' order by revision desc,available_at desc)=1 order by '+key+' limit ? offset ?',args);rows=[dict(zip([x[0] for x in c.description],row)) for row in c.fetchall()]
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
  if self._group_row(version):raise ValueError('GROUP_APPEND_UNSUPPORTED')
  if self._is_group_member(version):raise ValueError('VERSION_NOT_VISIBLE')
  if self._group_row(version):raise ValueError('GROUP_APPEND_UNSUPPORTED')
  if self._is_group_member(version):raise ValueError('VERSION_NOT_VISIBLE')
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
   Store.verify(self,v,strict=True);shutil.copytree(self.path('versions/'+v),dest/'versions'/v)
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
   if other._group_row(v):
    group_manifest=m
    members=[]
    for part in group_manifest['files']['market_bar']['partitions']:
     child_id=part['version_id'];child_manifest=Store.manifest(other,child_id);Store.verify(other,child_id,strict=True)
     with self.db() as c:existing=c.execute('select manifest from snapshots where id=?',(child_id,)).fetchone()
     if existing and json.loads(existing[0])!=child_manifest:raise ValueError('RESTORE_VERSION_CONFLICT')
     target=self.path('versions/'+child_id)
     if not existing:
      if target.exists():
       if json.loads((target/'manifest.json').read_text(encoding='utf-8'))!=child_manifest:raise ValueError('RESTORE_ORPHAN_CONFLICT')
       for item in child_manifest['files'].values():
        if item and digest(self.path(item['path']))!=item['sha256']:raise ValueError('RESTORE_ORPHAN_CORRUPT')
      else:
       stage=self.path('staging/'+uuid.uuid4().hex);shutil.copytree(other.path('versions/'+child_id),stage)
       for file in stage.iterdir():
        with file.open('rb') as stream:os.fsync(stream.fileno())
       fsync_dir(stage);os.rename(stage,target);fsync_dir(self.root/'versions')
     members.append((part,child_manifest))
    if failpoint=='after_files':raise RuntimeError('RESTORE_INTERRUPTED_AFTER_FILES')
    with self.db() as c:
     c.execute('begin immediate')
     old=c.execute('select manifest from center_groups where global_version_id=?',(v,)).fetchone()
     if old and json.loads(old[0])!=group_manifest:raise ValueError('RESTORE_GROUP_CONFLICT')
     if not old:c.execute('insert into center_groups values(?,?,?,?,?)',(v,group_manifest['package_id'],group_manifest['request_id'],group_manifest['request_hash'],json.dumps(group_manifest,sort_keys=True)))
     for part,child_manifest in members:
      child_id=part['version_id']
      c.execute('insert or ignore into snapshots values(?,?)',(child_id,json.dumps(child_manifest,sort_keys=True)))
      c.execute('insert or ignore into center_group_members values(?,?,?)',(v,part['sequence'],child_id))
     c.execute("insert or ignore into visible_versions(version,kind) values(?,'group')",(v,))
     c.execute('insert or replace into center_group_requests values(?,?,?,?)',(group_manifest['request_id'],group_manifest['request_hash'],v,'COMMITTED'))
     if c.execute('select 1 from center_active_version where slot=1').fetchone() is None:c.execute('insert into center_active_version(slot,version) values(1,?)',(v,))
     with other.db() as src:
      for owner,gid in src.execute('select owner,global_version_id from center_group_refs where global_version_id=?',(v,)):
       c.execute('insert or ignore into center_group_refs values(?,?)',(owner,gid))
    copied.append(v)
    continue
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
   with self.db() as c:
    c.execute('insert into snapshots values(?,?)',(v,json.dumps(m,sort_keys=True)))
    c.execute("insert or ignore into visible_versions(version,kind) values(?,'snapshot')",(v,))
    if c.execute('select 1 from center_active_version where slot=1').fetchone() is None:c.execute('insert into center_active_version(slot,version) values(1,?)',(v,))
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
