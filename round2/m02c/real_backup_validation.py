"""Validate real backups produced by the30min writer/research soak; inject only copies."""
from pathlib import Path
import sqlite3,hashlib,json,shutil,tempfile,traceback
from common import C,record
from mixed_store import query

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def validate(root):
 root=Path(root);catalog=root/'catalog.sqlite'
 if not catalog.is_file():raise ValueError('missing catalog')
 c=sqlite3.connect(catalog.as_uri()+'?mode=ro',uri=True)
 try:
  if c.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('invalid sqlite')
  if c.execute('pragma user_version').fetchone()[0]!=1:raise ValueError('unsupported schema')
  rows=c.execute('select * from versions order by v').fetchall()
 finally:c.close()
 if not rows:raise ValueError('empty snapshot')
 for v,m,f,mh,fh in rows:
  for name,h in [(m,mh),(f,fh)]:
   p=root/name
   if Path(name).name!=name or p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):raise ValueError('unsafe manifest path')
   if not p.is_file() or sha(p)!=h:raise ValueError('referenced file missing or corrupt')
 return {'versions':len(rows),'files':len(rows)*2,'query':query(root)}
def fixture(source,dest,mode):
 dest.mkdir();src=sqlite3.connect((source/'catalog.sqlite').as_uri()+'?mode=ro',uri=True);out=sqlite3.connect(str(dest/'catalog.sqlite'));src.backup(out);src.close();out.execute('pragma journal_mode=DELETE');out.close();files=sorted(source.glob('*.parquet'));target=files[0]
 for p in files:
  if p==target and mode=='missing':continue
  if p==target and mode=='corrupt':(dest/p.name).write_bytes(b'synthetic corrupt copy');continue
  # Immutable read-only test inputs are linked; injected writes never touch these links.
  __import__('os').link(p,dest/p.name)
 if mode=='schema':
  c=sqlite3.connect(str(dest/'catalog.sqlite'));c.execute('pragma user_version=999');c.commit();c.close()
 if mode=='path':
  c=sqlite3.connect(str(dest/'catalog.sqlite'));c.execute("update versions set minute='../forbidden-synthetic' where v=(select min(v) from versions)");c.commit();c.close()
if __name__=='__main__':
 try:
  soakfile=sorted((C/'results').glob('SOAK_20*.json'))[-1];soak=json.loads(soakfile.read_text());assert soak.get('backups'),'no completed real backups to validate'
  root=Path(json.loads((C/'results/SOAK_STARTED.json').read_text())['data']);backups=sorted(root.glob('backup-*'),key=lambda p:int(p.name.split('-')[-1]));source=backups[-1];cases=[];before={p.name:sha(p) for p in source.glob('*.parquet')}
  with tempfile.TemporaryDirectory(prefix='actual-backup-restore-',dir=C/'data') as td:
   td=Path(td);cases.append({'id':'actual_soak_backup_valid','status':'PASS','actual':validate(source)})
   for mode in ['missing','corrupt','schema','path']:
    dest=td/mode;fixture(source,dest,mode)
    try:validate(dest);raise AssertionError('bad restore accepted')
    except ValueError:cases.append({'id':'actual_backup_'+mode+'_rejected','status':'PASS'})
   restored=td/'restore';fixture(source,restored,'valid');actual=validate(restored);assert actual['query']==cases[0]['actual']['query'];cases.append({'id':'actual_independent_restore_query','status':'PASS','actual':actual})
   assert before=={p.name:sha(p) for p in source.glob('*.parquet')}
  record(C/'results/ACTUAL_BACKUP_RESTORE.json',{'source_backup':str(source),'cases':cases,'source_immutable':True,'scope':'same catalog/minute/facts backups as actual30min run; all referenced versions hash-checked before queries; failures on isolated copies only'})
  print('Actual soak backup verification',len(cases),'PASS')
 except Exception as ex:
  record(C/'results/ACTUAL_BACKUP_RESTORE.json',{'status':'FAIL','cases':globals().get('cases',[]),'error':type(ex).__name__,'traceback':traceback.format_exc()});raise
