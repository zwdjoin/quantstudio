import unittest,tempfile,sys
from pathlib import Path
from pfrt.datasets.center import Center
from pfrt.datasets.center_model import DataValidationError
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'fixtures/financial_golden'));from center_fixture import fixture
class DataCompletion(unittest.TestCase):
 def test_factor_listing_and_delisting(self):
  for mode in ['before','after']:
   with tempfile.TemporaryDirectory() as td:
    d=fixture();ident=d['instruments'][0]
    if mode=='before':d['master'][0]['listed_on']=d['calendar'][1];d['market_bar']=[r for r in d['market_bar'] if not(r['instrument_id']==ident and r['trade_date']<d['calendar'][1])]
    else:d['master'][0]['delisted_on']=d['calendar'][-1];d['market_bar']=[r for r in d['market_bar'] if not(r['instrument_id']==ident and r['trade_date']>=d['calendar'][-1])]
    with self.assertRaises(DataValidationError):Center(td).publish_request(d,mode)
 def test_action_identity_and_explicit_new_id(self):
  with tempfile.TemporaryDirectory() as td:
   c=Center(td);d=fixture();c.publish_request(d,'one');a=dict(d['actions'][0],revision=2,instrument_id=d['instruments'][1],available_at='2024-01-04T00:00:00Z');d['actions'].append(a)
   with self.assertRaises(DataValidationError):c.publish_request(d,'wrong')
   d['actions']=[dict(a,action_id='EXPLICIT_CORRECTION_NEW_EVENT')];self.assertIsNotNone(c.publish_request(d,'new-identity'))
 def test_volume_and_type_errors(self):
  with tempfile.TemporaryDirectory() as td:
   for k,value in [('volume','1.5'),('instrument_id',[]),('close',{}),('revision','1')]:
    d=fixture();d['market_bar'][0][k]=value
    with self.assertRaises(DataValidationError):Center(td).publish_request(d,'bad')
 def test_explicit_correction_preserves_pit(self):
  from pfrt.datasets.center import Query
  with tempfile.TemporaryDirectory() as td:
   c=Center(td);d=fixture();a=dict(d['actions'][0],action_id='CORRECTED_NEW_ID',instrument_id=d['instruments'][1],available_at='2024-01-04T00:00:00Z');d['actions'].append(a);d['action_corrections']=[dict(old_id='SYN_DIV',new_id=a['action_id'],available_at=a['available_at'])];v=c.publish_request(d,'explicit-correction')
   before=c.fetch(Query(version=v,dataset='actions',as_of='2024-01-03T00:00:00Z'));after=c.fetch(Query(version=v,dataset='actions',as_of='2024-01-05T00:00:00Z'));self.assertEqual([r['action_id'] for r in before],['SYN_DIV']);self.assertEqual([r['action_id'] for r in after],['CORRECTED_NEW_ID'])
 def test_alias_delisting_under_strict_factor_contract(self):
  # New independent fixture; historical M1.1 test remains unchanged and is still executed.
  with tempfile.TemporaryDirectory() as td:
   d=fixture();x=d['master'][0];x['aliases'][0]['valid_to']='2024-01-04';x['aliases'].append(dict(code='NEW_SYN',name='Renamed synthetic',valid_from='2024-01-04',valid_to=None));x['delisted_on']='2024-01-08'
   for kind in ['market_bar','factors']:d[kind]=[r for r in d[kind] if not(r['instrument_id']==x['instrument_id'] and r['trade_date']>=x['delisted_on'])]
   c=Center(td);v=c.publish_request(d,'rename-valid');m=c.master(v);self.assertEqual(m.resolve('XSHG','NEW_SYN','2024-01-04'),x['instrument_id']);self.assertEqual(m.instruments('2024-01-08')[0]['status'],'DELISTED')
   with self.assertRaises(ValueError):m.resolve('XSHG','SYN00000','2024-01-04')
 def test_action_identity_cross_snapshot(self):
  with tempfile.TemporaryDirectory() as td:
   c=Center(td);d=fixture();c.publish_request(d,'before');d['actions'][0]['instrument_id']=d['instruments'][1]
   with self.assertRaises(DataValidationError):c.publish_request(d,'rebind')
 def test_financial_raw_units_and_missing_unchanged(self):
  from pfrt.datasets.center import Query
  with tempfile.TemporaryDirectory() as td:
   c=Center(td);d=fixture();v=c.publish_request(d,'units');rows=c.fetch(Query(version=v,dataset='facts',as_of='2025-01-01T00:00:00Z'))
   self.assertEqual(rows[0]['unit'],'CNY_1000');self.assertEqual(rows[0]['value'],'1234.125');self.assertTrue(any(r['value'] is None for r in rows))
 def test_correction_cycle_and_fork_rejected(self):
  for mode in ['cycle','fork']:
   with tempfile.TemporaryDirectory() as td:
    d=fixture();a=dict(d['actions'][0],action_id='SECOND');d['actions'].append(a);d['action_corrections']=[dict(old_id='SYN_DIV',new_id='SECOND',available_at=a['available_at'])]
    d['action_corrections'].append(dict(old_id='SECOND' if mode=='cycle' else 'SYN_DIV',new_id='SYN_DIV',available_at=a['available_at']))
    with self.assertRaises(DataValidationError):Center(td).publish_request(d,'ambiguous')
