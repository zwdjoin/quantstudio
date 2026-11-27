"""Single publication owner. Synthetic only. Immutable versions, multi-key PIT."""
from pathlib import Path
import json,sqlite3,os,datetime,uuid,math
import duckdb
from round3.core.hashing import sha256_file
SOURCE='synthetic-m04-v1';LICENSE='project-test-only'
def connection():
 d=duckdb.connect();d.execute("set memory_limit='256MB'");d.execute('set threads=2');return d
def fixture():
 dates=['2024-01-02','2024-01-03','2024-01-04','2024-01-05','2024-01-08','2024-01-09'];rows=[]
 for j in range(3):
  for i,date in enumerate(dates):
   if j==1 and i==2:continue # explicitly missing, not zero
   price=10+j+i
   rows.append(dict(instrument_id=f'SYN{j:05}',date=date,open=float(price),high=float(price+1),low=float(price-1),close=float(price),volume=1000,suspended=j==0 and i==2,listed=not(j==2 and i==0),delisted=j==2 and i==5,available_at=date+'T16:00:00Z',revision=1,factor=2. if j==0 and i>=4 else 1.,source=SOURCE,license=LICENSE,unit='CNY/share',currency='CNY',quality='VALID'))
 facts=[]
 for j in range(3):
  for period in ['2022-12-31','2023-12-31']:
   for rev,at in [(1,'2024-01-03T00:00:00Z'),(2,'2024-01-08T00:00:00Z')]:facts.append(dict(instrument_id=f'SYN{j:05}',period_end=period,field='revenue',value=float(100+j+rev),available_at=at,revision=rev,source=SOURCE,license=LICENSE,unit='CNY',currency='CNY',quality='VALID'))
 return dict(bars=rows,facts=facts,calendar=dates,corporate_actions=[dict(instrument_id='SYN00000',date='2024-01-08',split_ratio=2,dividend_per_share=0.)])
class Store:
 def __init__(self,root):
  self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
  with self.db() as c:c.execute('create table if not exists versions(version text primary key,manifest text not null)')
 def db(self):return sqlite3.connect(self.root/'catalog.sqlite')
 def publish(self,data):
  normalized=json.loads(json.dumps(data,allow_nan=False))
  seen=set()
  for row in normalized['bars']:
   key=(row['instrument_id'],row['date'],row['revision'])
   if key in seen:raise ValueError('DUPLICATE_BAR_KEY')
   seen.add(key)
   for k in ['open','high','low','close']:
    if type(row[k]) not in (int,float) or not math.isfinite(row[k]) or row[k]<=0:raise ValueError('INVALID_PRICE')
   if not row['low']<=min(row['open'],row['close'])<=max(row['open'],row['close'])<=row['high']:raise ValueError('OHLC_INCONSISTENT')
   if row['date'] not in normalized['calendar'] or row['source']!=SOURCE or row['license']!=LICENSE:raise ValueError('INVALID_PROVENANCE_CALENDAR')
  seen=set()
  for row in normalized['facts']:
   key=(row['instrument_id'],row['period_end'],row['field'],row['available_at'],row['revision'])
   if key in seen:raise ValueError('DUPLICATE_FACT_KEY')
   seen.add(key)
   if row['available_at'] is None:raise ValueError('UNKNOWN_PIT')
  version=uuid.uuid4().hex;folder=self.root/version;folder.mkdir();manifest={'version':version,'source':SOURCE,'license':LICENSE,'schema':1,'files':{},'calendar':normalized['calendar'],'corporate_actions':normalized['corporate_actions']}
  d=connection()
  try:
   for kind in ['bars','facts']:
    src=folder/(kind+'.json');src.write_text(json.dumps(normalized[kind],allow_nan=False));dest=folder/(kind+'.parquet');d.sql('SELECT * FROM read_json_auto(?)',params=[str(src)]).write_parquet(str(dest));src.unlink()
    with dest.open('rb') as f:os.fsync(f.fileno())
    manifest['files'][kind]={'path':str(dest.relative_to(self.root)),'sha256':sha256_file(dest)}
   fd=os.open(folder,os.O_RDONLY)
   try:os.fsync(fd)
   finally:os.close(fd)
   with self.db() as c:c.execute('insert into versions values(?,?)',(version,json.dumps(manifest)))
  finally:d.close()
  return version
 def manifest(self,version):
  with self.db() as c:row=c.execute('select manifest from versions where version=?',(version,)).fetchone()
  if row is None:raise ValueError('UNKNOWN_VERSION')
  m=json.loads(row[0])
  for f in m['files'].values():
   p=self.root/f['path']
   if not p.resolve().is_relative_to(self.root.resolve()) or p.is_symlink() or sha256_file(p)!=f['sha256']:raise ValueError('CORRUPT_SNAPSHOT')
  return m
 def query(self,version,kind,as_of='9999-01-01T00:00:00Z',instrument=None):
  if kind not in ['bars','facts']:raise ValueError('INVALID_DATASET')
  m=self.manifest(version);d=connection();key='instrument_id,date' if kind=='bars' else 'instrument_id,period_end,field'
  try:
   sql=f'SELECT * FROM read_parquet(?) WHERE available_at<=? AND (? IS NULL OR instrument_id=?) QUALIFY row_number() over(partition by {key} order by available_at desc,revision desc)=1 ORDER BY '+key
   c=d.execute(sql,[str(self.root/m['files'][kind]['path']),as_of,instrument,instrument]);names=[x[0] for x in c.description];return [dict(zip(names,row)) for row in c.fetchall()]
  finally:d.close()
