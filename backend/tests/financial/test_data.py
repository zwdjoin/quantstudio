import unittest,tempfile,json,copy,os,subprocess,sys,time,sqlite3
from pathlib import Path
from decimal import Decimal
from pfrt.datasets.store import Store
from pfrt.datasets.model import validate
R=Path(__file__).resolve().parents[3];G=json.loads((R/'fixtures/financial_golden/m11.json').read_text())
def fixture():return copy.deepcopy(G['payload'])
class Data(unittest.TestCase):
 def setUp(self):self.t=tempfile.TemporaryDirectory();self.s=Store(self.t.name)
 def tearDown(self):self.t.cleanup()
 def test_DAT01_cached_strict_restart(self):
  v=self.s.publish(fixture());self.s.query(v);first=self.s.hash_reads;self.s.query(v);self.assertEqual(first,2);self.assertEqual(self.s.hash_reads,first)
  self.s.query(v,strict=True);self.assertEqual(self.s.hash_reads,first+2);fresh=Store(self.t.name);fresh.query(v);self.assertEqual(fresh.hash_reads,2)
 def test_DAT01_corruption_same_size_mtime_and_replacement(self):
  for mode in ['mutation','replacement']:
   with self.subTest(mode=mode):
    s=Store(Path(self.t.name)/mode);v=s.publish(fixture());s.query(v);p=s.path(s.manifest(v)['files']['facts']['path']);st=p.stat();raw=p.read_bytes();changed=bytes([raw[0]^1])+raw[1:]
    if mode=='replacement':p.unlink()
    p.write_bytes(changed);os.utime(p,ns=(st.st_atime_ns,st.st_mtime_ns))
    with self.assertRaises(ValueError):s.query(v)
 def test_DAT01_path_symlink_missing(self):
  with self.assertRaises(ValueError):self.s.path('../outside')
  v=self.s.publish(fixture());p=self.s.path(self.s.manifest(v)['files']['facts']['path']);original=p.with_suffix('.saved');p.rename(original);p.symlink_to(original)
  with self.assertRaises(ValueError):self.s.query(v)
  p.unlink()
  with self.assertRaises(OSError):self.s.query(v)
 def test_DAT01_mutation_during_hash(self):
  from unittest.mock import patch
  import pfrt.datasets.store as module
  v=self.s.publish(fixture());original=module.digest
  def mutate(p):
   h=original(p);p.touch();return h
  with patch.object(module,'digest',side_effect=mutate):
   with self.assertRaises(ValueError):self.s.verify(v,strict=True)
 def test_DAT02_calendar(self):
  for cal in [[],['2024-01-03','2024-01-02'],['2024-01-02']*2,['bad']]:
   data=fixture();data['calendar']=cal
   with self.assertRaises(ValueError):self.s.publish(data)
 def test_DAT03_multikey_pit_golden(self):
  v=self.s.publish(fixture());self.assertEqual(self.s.query(v,as_of='2024-01-01T00:00:00Z'),[])
  for at,key in [('2024-01-02T01:00:00Z','initial_values'),('2024-01-04T00:00:00Z','revised_values')]:
   rows=self.s.query(v,as_of=at);self.assertEqual([r['value'] for r in rows],G['expected'][key])
  # Independent, simple in-memory availability reference, not SQL/window code.
  data=fixture()['facts'];chosen={}
  for r in data:
   if r['available_at']<='2024-01-02T12:00:00Z':chosen[(r['instrument_id'],r['period_end'])]=r['value']
  self.assertEqual([r['value'] for r in self.s.query(v,as_of='2024-01-02T12:00:00Z')],[chosen[k] for k in sorted(chosen)])
 def test_DAT03_sources_fields_units_missing(self):
  for k,value in [('source','FAKE'),('unit','USD'),('currency','USD'),('field','assets'),('revision',True),('value','NaN'),('value','Inf'),('value',1.2),('available_at','2023-01-01T00:00:00Z')]:
   data=fixture();data['facts'][0][k]=value
   with self.assertRaises(ValueError):self.s.publish(data)
  data=fixture();data['facts'][0]['value']=None;v=self.s.publish(data);self.assertIsNone(self.s.query(v,as_of='2024-01-02T02:00:00Z')[0]['value'])
 def test_DAT03_duplicate_revision_timezone(self):
  data=fixture();data['facts'].append(copy.deepcopy(data['facts'][0]))
  with self.assertRaises(ValueError):self.s.publish(data)
  data=fixture();data['facts'][1]['available_at']='2024-01-01T00:00:00Z'
  with self.assertRaises(ValueError):self.s.publish(data)
  v=self.s.publish(fixture());self.assertEqual(self.s.query(v,as_of='2024-01-02T09:00:00+08:00'),self.s.query(v,as_of='2024-01-02T01:00:00Z'))
 def test_DAT04_action_validation(self):
  for key,value in [('split_ratio','0'),('split_ratio','-2'),('split_ratio','Inf'),('cash_per_share','-1'),('effective_date','2024-01-06'),('instrument_id','MISSING'),('source','FAKE')]:
   data=fixture();data['actions'][0][key]=value
   with self.assertRaises(ValueError):self.s.publish(data)
  data=fixture();data['actions'].append(dict(data['actions'][0],action_id='OTHER'))
  with self.assertRaises(ValueError):self.s.publish(data)
 def test_DAT04_golden_available_action(self):
  v=self.s.publish(fixture());self.assertEqual(self.s.query(v,'actions','2024-01-02T23:59:00Z'),[])
  action=self.s.query(v,'actions','2024-01-03T00:00:00Z')[0];self.assertEqual(Decimal(action['split_ratio'])*10,Decimal(20));self.assertEqual(Decimal(action['cash_per_share'])*10,Decimal('2.50'))
 def test_DAT05_publish_failure_matrix(self):
  for point in ['after_facts','after_actions','before_rename','after_rename','before_commit','after_commit']:
   with self.subTest(point=point):
    s=Store(Path(self.t.name)/point)
    with self.assertRaises(RuntimeError):s.publish(fixture(),point)
    state=Store(s.root).recover();self.assertEqual(len(state['committed']),1 if point=='after_commit' else 0);self.assertEqual(state['invalid'],[])
    self.assertEqual(state['deleted'],[])
 def test_DAT05_history_references_and_orphans(self):
  a=self.s.publish(fixture());self.s.reference('experiment-1',a);data=fixture();data['facts'][0]['value']='999.0';b=self.s.publish(data)
  self.assertNotEqual(a,b);self.assertEqual(self.s.query(a,as_of='2024-01-02T01:00:00Z')[0]['value'],'101.125')
  with self.assertRaises(ValueError):self.s.remove_orphan(a,86400)
  with self.assertRaises(RuntimeError):self.s.publish(fixture(),'after_rename')
  orphan=self.s.recover()['orphans'][0]
  with self.assertRaises(ValueError):self.s.remove_orphan(orphan,0)
  p=self.s.path('versions/'+orphan);os.utime(p,(time.time()-90000,)*2);self.s.remove_orphan(orphan);self.assertNotIn(orphan,self.s.recover()['orphans']);self.assertEqual(self.s.recover()['invalid'],[])
 def test_DAT05_real_process_death(self):
  # Hard exit, not Python exception cleanup; SQLite must roll back open transaction.
  script="import os,json,sys;from pfrt.datasets.store import Store;data=json.load(open(sys.argv[2]))['payload'];s=Store(sys.argv[1]);s.publish(data,'before_commit')"
  # Replace injected exception with os._exit in the worker by trace hook at the exact raise line.
  script="import sys,os,json;from pfrt.datasets.store import Store\ndef trace(frame,event,arg):\n if event=='exception' and str(arg[1])=='INJECTED_before_commit':os._exit(77)\n return trace\nsys.settrace(trace);Store(sys.argv[1]).publish(json.load(open(sys.argv[2]))['payload'],'before_commit')"
  root=Path(self.t.name)/'death';p=subprocess.run([sys.executable,'-c',script,str(root),str(R/'fixtures/financial_golden/m11.json')],capture_output=True);self.assertEqual(p.returncode,77,p.stderr)
  state=Store(root).recover();self.assertEqual(state['committed'],[]);self.assertEqual(len(state['orphans']),1)
 def test_DAT05_restore_independent(self):
  import shutil
  a=self.s.publish(fixture());self.s.reference('run',a);dest=Path(self.t.name)/'restore';dest.mkdir()
  with self.s.db() as src,sqlite3.connect(dest/'catalog.sqlite') as out:src.backup(out)
  shutil.copytree(self.s.root/'versions',dest/'versions');fresh=Store(dest);self.assertEqual(fresh.query(a),self.s.query(a));self.assertEqual(fresh.recover()['invalid'],[])
 def test_CROSS_batch_incremental_revision(self):
  batch=self.s.publish(fixture());first=fixture();first['facts']=[r for r in first['facts'] if r['revision']==1];v1=self.s.publish(first)
  # Incremental ingestion explicitly merges retained revisions then publishes a new immutable version.
  v2=self.s.append_facts(v1,[r for r in fixture()['facts'] if r['revision']==2])
  with self.assertRaises(ValueError):self.s.append_facts(v2,[r for r in fixture()['facts'] if r['revision']==2])
  for at in ['2024-01-02T01:00:00Z','2024-01-03T01:00:00Z']:
   self.assertEqual(self.s.query(batch,as_of=at),self.s.query(v2,as_of=at))
  self.assertEqual(self.s.query(v1)[0]['value'],'101.125')
