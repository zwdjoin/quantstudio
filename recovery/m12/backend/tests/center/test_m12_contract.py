"""Factor listing contract v2: negative boundaries, migration assertions, immutable history."""
import unittest,tempfile,sys,ast,json,hashlib
from pathlib import Path
from pfrt.datasets.center import Center,Query
from pfrt.datasets.center_model import DataValidationError
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'fixtures/financial_golden'));from center_fixture import fixture
class FactorContractV2(unittest.TestCase):
 def test_factor_pre_on_and_after_delisting_rejected(self):
  for boundary in ['pre_listing','on_delisting','post_delisting']:
   with self.subTest(boundary=boundary),tempfile.TemporaryDirectory() as td:
    d=fixture();x=d['master'][0];ident=x['instrument_id']
    if boundary=='pre_listing':x['listed_on']='2024-01-03';bad='2024-01-02'
    else:x['delisted_on']='2024-01-05';bad='2024-01-05' if boundary=='on_delisting' else '2024-01-08'
    good=lambda date:date>=x['listed_on'] and (not x['delisted_on'] or date<x['delisted_on'])
    d['market_bar']=[r for r in d['market_bar'] if r['instrument_id']!=ident or good(r['trade_date'])]
    d['factors']=[r for r in d['factors'] if r['instrument_id']!=ident or good(r['trade_date']) or r['trade_date']==bad]
    with self.assertRaisesRegex(DataValidationError,'FACTOR_LISTING_PERIOD'):Center(td).publish_request(d,boundary)
 def test_old_immutable_version_not_changed_by_new_listing_contract(self):
  with tempfile.TemporaryDirectory() as td:
   c=Center(td);d=fixture();old=c.publish_request(d,'old');files=list((Path(td)/'versions'/old).iterdir());before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files};q=Query(version=old,dataset='factors',as_of='2025-01-01T00:00:00Z');original=c.fetch(q)
   x=d['master'][0];x['delisted_on']='2024-01-05'
   with self.assertRaisesRegex(DataValidationError,'BAR_LISTING_CALENDAR'):c.publish_request(d,'invalid')
   for kind in ['market_bar','factors']:d[kind]=[r for r in d[kind] if r['instrument_id']!=x['instrument_id'] or r['trade_date']<x['delisted_on']]
   new=c.publish_request(d,'legal-delisting');self.assertNotEqual(old,new);self.assertEqual(original,c.fetch(q));self.assertEqual(before,{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files});self.assertEqual(len(c.fetch(Query(version=new,dataset='factors',as_of=q.as_of))),13)
 def test_migrated_original_financial_assertions_unchanged(self):
  def method(path):
   cls=next(n for n in ast.parse(path.read_text()).body if isinstance(n,ast.ClassDef) and n.name=='CenterTests');return next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='test_alias_history_and_delisting')
  old=method(R/'docs/quality/contracts/m12-v1/backend/tests/center/test_center.py');new=method(R/'backend/tests/center/test_center.py')
  assertions=lambda n:[ast.dump(x,include_attributes=False) for x in ast.walk(n) if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr.startswith('assert')]
  self.assertEqual(assertions(old),assertions(new));self.assertEqual(len(assertions(new)),3)
 def test_action_query_limit_applies_after_pit_corrections(self):
  with tempfile.TemporaryDirectory() as td:
   d=fixture();a=dict(d['actions'][0],action_id='A_OLD');b=dict(a,action_id='B_OLD');y=dict(a,action_id='Y_NEW',available_at='2024-01-04T00:00:00Z');z=dict(b,action_id='Z_NEW',available_at='2024-01-04T00:00:00Z');d['actions']=[a,b,y,z];d['action_corrections']=[dict(old_id='A_OLD',new_id='Y_NEW',available_at=y['available_at']),dict(old_id='B_OLD',new_id='Z_NEW',available_at=z['available_at'])];c=Center(td);v=c.publish_request(d,'action-query-limit')
   rows=c.fetch(Query(version=v,dataset='actions',as_of='2024-01-05T00:00:00Z',limit=2));self.assertEqual([r['action_id'] for r in rows],['Y_NEW','Z_NEW'])
   with self.assertRaisesRegex(ValueError,'QUERY_LIMIT_EXCEEDED'):c.fetch(Query(version=v,dataset='actions',as_of='2024-01-05T00:00:00Z',limit=1))
   before=c.fetch(Query(version=v,dataset='actions',as_of='2024-01-03T00:00:00Z',limit=2));self.assertEqual([r['action_id'] for r in before],['A_OLD','B_OLD'])
