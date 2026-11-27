import unittest,tempfile,copy
from round4.core.data import Store,fixture
from round4.core.backtest import simulate
class Pipeline(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.s=Store(self.tmp.name);self.v=self.s.publish(fixture())
 def tearDown(self):self.tmp.cleanup()
 def test_multikey_pit(self):
  self.assertEqual(self.s.query(self.v,'facts','2024-01-02T00:00:00Z'),[])
  old=self.s.query(self.v,'facts','2024-01-05T00:00:00Z');new=self.s.query(self.v,'facts','2024-01-09T00:00:00Z')
  self.assertEqual(len(old),6);self.assertTrue(all(r['revision']==1 for r in old));self.assertTrue(all(r['revision']==2 for r in new))
 def test_quality_and_immutable(self):
  bad=fixture();bad['bars'][0]['high']=0
  with self.assertRaises(ValueError):self.s.publish(bad)
  newer=fixture();newer['facts'][0]['value']=99;v2=self.s.publish(newer)
  self.assertNotEqual(self.v,v2);self.assertEqual(self.s.query(self.v,'facts','2024-01-04')[0]['value'],101)
 def test_manual_ledger(self):
  # Jan2 signal buy10; Jan3 open11 cost110 +1.10 =>888.90.
  # Jan8 split doubles to20; Jan9 sell20 at15, fee3 =>1185.90.
  cfg=dict(initial_cash=1000,fee_rate=.01,lot=1,rule_version='synthetic-long-only-v1',signals=[dict(date='2024-01-02',instrument_id='SYN00000',quantity=10),dict(date='2024-01-08',instrument_id='SYN00000',quantity=-20)])
  a=simulate(self.s,self.v,cfg);self.assertEqual(a['final_nav'],'1185.90');self.assertEqual(a['max_drawdown'],'0.0011');self.assertEqual(a,simulate(self.s,self.v,cfg));self.assertEqual(a['fills'][0]['cash'],'888.90');self.assertEqual(a['fills'][0]['date'],'2024-01-03')
 def test_constraints(self):
  signals=[dict(date='2024-01-03',instrument_id=k,quantity=10) for k in ['SYN00000','SYN00001']]+[dict(date='2024-01-02',instrument_id='SYN00002',quantity=1,required_period='2023-12-31')]
  a=simulate(self.s,self.v,dict(initial_cash=1000,fee_rate=0,lot=1,rule_version='synthetic-long-only-v1',signals=signals));self.assertEqual({r['reason'] for r in a['rejects']},{'SUSPENDED','MISSING_BAR','PIT_FACT_UNAVAILABLE'})
