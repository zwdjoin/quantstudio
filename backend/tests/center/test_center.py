import unittest,tempfile,copy,json,sys,os
from pathlib import Path
from decimal import Decimal
from pydantic import ValidationError
from pfrt.datasets.center import Center,Query
from pfrt.datasets.provider import UnlicensedProvider
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'fixtures/financial_golden'))
from center_fixture import fixture
class CenterTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.c=Center(self.tmp.name);self.data=fixture();self.v=self.c.publish_request(self.data,'initial')
 def tearDown(self):self.tmp.cleanup()
 def q(self,kind='market_bar',**kw):return Query(version=self.v,dataset=kind,as_of='2025-01-01T00:00:00Z',**kw)
 def test_master_alias_listing_sessions_calendar(self):
  m=self.c.master(self.v);self.assertEqual(m.resolve('XSHG','SYN00000','2024-01-02'),'INS_SYN_00000');self.assertEqual(m.adjacent('2024-01-08','previous'),'2024-01-05');self.assertEqual(m.adjacent('2024-01-05','next'),'2024-01-08');self.assertIsNone(m.adjacent('2024-01-02','previous'));self.assertEqual(m.instruments('2023-01-01')[0]['status'],'NOT_LISTED')
 def test_synthetic_calendar_revision_keeps_historical_center_version(self):
  old_master=self.c.master(self.v)
  data=fixture();closed='2024-01-05'
  data['calendar'].remove(closed);data['sessions'].pop(closed)
  data['market_bar']=[r for r in data['market_bar'] if r['trade_date']!=closed]
  data['factors']=[r for r in data['factors'] if r['trade_date']!=closed]
  revised=self.c.publish_request(data,'synthetic-calendar-revision')
  new_master=self.c.master(revised)
  self.assertEqual(old_master.adjacent('2024-01-04','next'),closed)
  self.assertEqual(new_master.adjacent('2024-01-04','next'),'2024-01-08')
  self.assertIn(closed,self.c.manifest(self.v)['calendar'])
  self.assertNotIn(closed,self.c.manifest(revised)['calendar'])
  old_rows=self.c.fetch(Query(version=self.v,dataset='market_bar',as_of='2025-01-01T00:00:00Z',start=closed,end=closed))
  new_rows=self.c.fetch(Query(version=revised,dataset='market_bar',as_of='2025-01-01T00:00:00Z',start=closed,end=closed))
  self.assertEqual(len(old_rows),3)
  self.assertEqual(new_rows,[])
 def test_alias_history_and_delisting(self):
  d=fixture();x=d['master'][0];x['aliases'][0]['valid_to']='2024-01-04';x['aliases'].append(dict(code='NEW_SYN',name='Renamed synthetic',valid_from='2024-01-04',valid_to=None));x['delisted_on']='2024-01-08';d['market_bar']=[r for r in d['market_bar'] if not(r['instrument_id']==x['instrument_id'] and r['trade_date']>='2024-01-08')];d['factors']=[r for r in d['factors'] if not(r['instrument_id']==x['instrument_id'] and r['trade_date']>='2024-01-08')];v=self.c.publish_request(d,'rename');m=self.c.master(v);self.assertEqual(m.resolve('XSHG','NEW_SYN','2024-01-04'),x['instrument_id']);self.assertEqual(m.instruments('2024-01-08')[0]['status'],'DELISTED')
  with self.assertRaises(ValueError):m.resolve('XSHG','SYN00000','2024-01-04')
 def test_master_invalid_overlap_issuer_session(self):
  for kind in ['issuer','alias','session','vendorid','issuer-name','alias-code']:
   d=fixture()
   if kind=='issuer':d['master'][0]['issuer_id']='MISSING'
   if kind=='alias':d['master'][0]['aliases'].append(copy.deepcopy(d['master'][0]['aliases'][0]))
   if kind=='session':d['sessions'][d['calendar'][0]]=[['15:00','09:00']]
   if kind=='vendorid':d['master'][0]['instrument_id']='600000.SH'
   if kind=='issuer-name':d['issuers'][0]['name']=123
   if kind=='alias-code':d['master'][0]['aliases'][0]['code']=123
   with self.assertRaises(ValueError):self.c.publish_request(d,'bad-'+kind)
 def test_bars_schema_ohlc_duplicates_unknown_calendar(self):
  for field,value in [('high','1'),('volume','-1'),('open','NaN'),('currency','USD'),('instrument_id','UNKNOWN'),('trade_date','2024-01-06'),('available_at',None)]:
   d=fixture();d['market_bar'][0][field]=value
   with self.assertRaises((ValueError,TypeError)):self.c.publish_request(d,'invalid')
  d=fixture();d['market_bar'].append(copy.deepcopy(d['market_bar'][0]))
  with self.assertRaises(ValueError):self.c.publish_request(d,'duplicate')
 def test_bar_listing_bounds(self):
  d=fixture();d['master'][0]['listed_on']='2024-01-03'
  with self.assertRaises(ValueError):self.c.publish_request(d,'pre-list')
  d=fixture();d['master'][0]['delisted_on']='2024-01-05'
  with self.assertRaises(ValueError):self.c.publish_request(d,'post-delist')
 def test_suspension_distinct_from_missing(self):
  d=fixture();r=d['market_bar'][0];r.update(status='SUSPENDED',open=None,high=None,low=None,close=None,volume='0',turnover='0');d['market_bar'].pop(1);v=self.c.publish_request(d,'halt');rows=self.c.fetch(Query(version=v,dataset='market_bar',as_of='2025-01-01T00:00:00Z'));self.assertEqual(len(rows),14);self.assertEqual(rows[0]['status'],'SUSPENDED');self.assertIsNone(rows[0]['close']);self.assertNotIn(('INS_SYN_00000','2024-01-03'),[(r['instrument_id'],r['trade_date']) for r in rows])
 def test_query_multi_range_and_resource(self):
  rows=self.c.fetch(self.q(instruments=['INS_SYN_00000','INS_SYN_00001'],start='2024-01-03',end='2024-01-04'));self.assertEqual(len(rows),4)
  with self.assertRaises(ValueError):self.c.fetch(self.q(limit=2))
  with self.assertRaises(ValueError):self.c.fetch(self.q(instruments=['MISSING']))
  with self.assertRaises(ValidationError):Query(version=self.v,dataset='market_bar')
 def test_time_boundary_and_pit_revision_raw_unchanged(self):
  rows=self.c.fetch(Query(version=self.v,dataset='market_bar',as_of='2024-01-02T15:00:30+08:00'));self.assertEqual(rows,[])
  self.assertEqual(len(self.c.fetch(Query(version=self.v,dataset='market_bar',as_of='2024-01-02T15:01:00+08:00'))),3)
  revision=dict(self.data['market_bar'][0],close='11',high='12',revision=2,available_at='2024-01-04T00:00:00Z');v=self.c.append(self.v,'market_bar',[revision],'bar-revision')
  before=self.c.fetch(Query(version=v,dataset='market_bar',as_of='2024-01-03T12:00:00Z'));after=self.c.fetch(Query(version=v,dataset='market_bar',as_of='2024-01-05T00:00:00Z'));self.assertEqual(before[0]['close'],'10');self.assertEqual(after[0]['close'],'11');self.assertEqual(self.c.fetch(self.q())[0]['close'],'10')
 def test_factors_adjusted_view_not_execution_price(self):
  q=self.q(instruments=['INS_SYN_00000']);a=self.c.adjusted_bars(q,'2024-01-04');raw=self.c.fetch(q);self.assertEqual(Decimal(a[0]['close']),Decimal('5'));self.assertEqual(raw[0]['close'],'10');self.assertEqual(a[0]['price_view'],'adjusted_research_only')
  with self.assertRaises(ValueError):self.c.adjusted_bars(q,'2024-01-03T00:00:00Z')
 def test_financial_dimensions_timezone_null(self):
  rows=self.c.fetch(self.q('facts'));self.assertEqual(len(rows),6);self.assertTrue(any(r['value'] is None for r in rows));self.assertEqual({r['scope'] for r in rows},{'parent','consolidated'})
  d=fixture();r=d['facts'][0];r.update(period_end='2024-01-01',event_time='2023-12-31T15:59:00Z',published_at='2023-12-31T16:00:00Z',available_at='2023-12-31T16:01:00Z');v=self.c.publish_request(d,'tz-boundary');self.assertEqual(len(self.c.fetch(Query(version=v,dataset='facts',as_of='2024-01-01T00:01:00+08:00'))),1)
  d=fixture();d['facts'][0]['accounting']='UNKNOWN'
  with self.assertRaises(ValueError):self.c.publish_request(d,'bad-accounting')
 def test_actions_complex_revision_times(self):
  for field,value in [('action_id',''),('type','RIGHTS_ISSUE'),('record_date','2024-02-01'),('split_ratio','2'),('cash_per_share','-1')]:
   d=fixture();d['actions'][0][field]=value
   with self.assertRaises(ValueError):self.c.publish_request(d,'unsupported')
  self.assertEqual(self.c.fetch(self.q('actions'))[0]['type'],'CASH_DIVIDEND')
 def test_quality_query_rejection(self):
  d=fixture();d['market_bar'][0]['quality']='QUARANTINED';v=self.c.publish_request(d,'quarantine')
  with self.assertRaises(ValueError):self.c.fetch(Query(version=v,dataset='market_bar',as_of='2025-01-01T00:00:00Z'))
 def test_request_idempotency_crash_confirmation(self):
  self.assertEqual(self.v,self.c.publish_request(self.data,'initial'));d=fixture();d['market_bar'][0]['close']='11'
  with self.assertRaises(ValueError):self.c.publish_request(d,'initial')
  with self.assertRaises(RuntimeError):self.c.publish_request(self.data,'lost-response','after_commit')
  s=self.c.request_status('lost-response');self.assertEqual(s['state'],'COMMITTED');self.assertEqual(self.c.publish_request(self.data,'lost-response'),s['version'])
  with self.assertRaises(RuntimeError):self.c.publish_request(self.data,'before-publish','before_commit')
  self.assertEqual(self.c.request_status('before-publish')['state'],'NOT_COMMITTED');self.c.recover();self.assertIsNotNone(self.c.publish_request(self.data,'before-publish'))
 def test_backup_restore_preserves_new_assets(self):
  backup=Path(self.tmp.name)/'backup';self.c.reference('research-1',self.v);self.c.backup(backup);d=fixture();d['market_bar'][0]['close']='11';new=self.c.publish_request(d,'new');self.c.restore_missing(backup);self.assertEqual(self.c.fetch(Query(version=new,dataset='market_bar',as_of='2025-01-01T00:00:00Z'))[0]['close'],'11');self.assertIn(self.v,self.c.recover()['committed'])
  target=Center(Path(self.tmp.name)/'restored');self.assertEqual(target.restore_missing(backup),[self.v]);self.assertEqual(target.fetch(self.q()),self.c.fetch(self.q()));self.assertTrue(target.recover()['references'])
 def test_providers_blocked(self):
  with self.assertRaises(PermissionError):UnlicensedProvider('real-unverified').fetch('market_bar','2024-01-01','2024-01-02')
 def test_stable_id_and_coordinator_only(self):
  with self.assertRaises(ValueError):self.c.publish(self.data)
  d=fixture();d['master'][0]['issuer_id']=d['issuers'][1]['issuer_id']
  with self.assertRaises(ValueError):self.c.publish_request(d,'rebind')
 def test_online_backup_is_frozen_and_restored_request_conflict(self):
  from unittest.mock import patch
  import shutil
  original=shutil.copytree;changed=[False]
  def copying(*args,**kwargs):
   if not changed[0]:changed[0]=True;self.c.publish_request(fixture(),'during-online-backup')
   return original(*args,**kwargs)
  backup=Path(self.tmp.name)/'online'
  with patch('pfrt.datasets.center.shutil.copytree',side_effect=copying):self.c.backup(backup)
  self.assertEqual(len(Center(backup).recover()['committed']),1);self.assertEqual(len(self.c.recover()['committed']),2)
  restored=Center(Path(self.tmp.name)/'request-restore');restored.restore_missing(backup)
  self.assertEqual(restored.publish_request(fixture(),'initial'),self.v)
  d=fixture();d['market_bar'][0]['close']='11'
  with self.assertRaises(ValueError):restored.publish_request(d,'initial')
 def test_staging_grace_and_recovery(self):
  import time
  with self.assertRaises(RuntimeError):self.c.publish_request(fixture(),'incomplete','after_facts')
  stage=self.c.recover()['staging'][0]
  with self.assertRaises(ValueError):self.c.clean_staging(stage)
  os.utime(self.c.path('staging/'+stage),(time.time()-90000,)*2);self.c.clean_staging(stage);self.assertNotIn(stage,self.c.recover()['staging'])
 def test_legacy_local_period_boundary(self):
  from pfrt.datasets.model import validate
  d=json.loads((R/'fixtures/financial_golden/m11.json').read_text())['payload'];r=d['facts'][0];r.update(period_end='2024-01-01',published_at='2023-12-31T16:00:00Z',available_at='2023-12-31T16:01:00Z');self.assertEqual(validate(d)['facts'][0]['period_end'],'2024-01-01')
 def test_restore_interrupted_then_idempotent(self):
  backup=Path(self.tmp.name)/'interrupted-backup';self.c.backup(backup);target=Center(Path(self.tmp.name)/'interrupted-restore')
  with self.assertRaises(RuntimeError):target.restore_missing(backup,failpoint='after_files')
  self.assertEqual(target.recover()['committed'],[]);self.assertEqual(target.restore_missing(backup),[self.v]);self.assertEqual(target.restore_missing(backup),[]);self.assertEqual(target.fetch(self.q()),self.c.fetch(self.q()))
 def test_missing_and_unknown_dataset_fields_rejected(self):
  for kind in ['facts','actions','market_bar','factors']:
   for mode in ['missing','extra']:
    d=fixture()
    if mode=='missing':del d[kind][0]['source']
    else:d[kind][0]['unknown_field']='forbidden'
    with self.assertRaises(ValueError):self.c.publish_request(d,'schema-'+kind+'-'+mode)
 def test_legacy_default_latest_is_not_a_research_entrypoint(self):
  with self.assertRaises(ValueError):self.c.query(self.v)
 def test_financial_periods_revision_and_unknown_availability(self):
  previous=dict(self.data['facts'][0],period_end='2022-12-31',value='99.125')
  revised=dict(self.data['facts'][0],revision=2,available_at='2024-01-04T08:00:00Z',value='2000.125')
  v=self.c.append(self.v,'facts',[previous,revised],'financial-revision')
  before=self.c.fetch(Query(version=v,dataset='facts',as_of='2024-01-03T00:00:00Z'));after=self.c.fetch(Query(version=v,dataset='facts',as_of='2024-01-04T08:00:00Z'))
  def target(rows):return next(r['value'] for r in rows if r['instrument_id']=='INS_SYN_00000' and r['period_end']=='2023-12-31' and r['scope']=='consolidated')
  self.assertEqual(target(before),'1234.125');self.assertEqual(target(after),'2000.125');self.assertEqual(len(after),7);self.assertEqual(target(self.c.fetch(self.q('facts'))),'1234.125')
  bad=fixture();bad['facts'][0]['available_at']=None
  with self.assertRaises(ValueError):self.c.publish_request(bad,'unknown-availability')
 def test_adjustment_rounding_is_explicit_and_context_independent(self):
  from decimal import localcontext
  d=fixture();next(r for r in d['factors'] if r['instrument_id']=='INS_SYN_00000' and r['trade_date']=='2024-01-04')['value']='3';v=self.c.publish_request(d,'rounding');q=Query(version=v,dataset='market_bar',as_of='2025-01-01T00:00:00Z',instruments=['INS_SYN_00000'])
  with localcontext() as context:
   context.prec=6;value=self.c.adjusted_bars(q,'2024-01-04')[0]['close']
  self.assertEqual(value,'3.33333333');self.assertEqual(value,self.c.adjusted_bars(q,'2024-01-04')[0]['close']);self.assertEqual(self.c.fetch(q)[0]['close'],'10')
