import unittest, tempfile, hashlib
from pathlib import Path
from indicators import calc,evaluate
from providers import BlockedProvider,pit
from hashing import sha256_file
class Golden(unittest.TestCase):
 def test_windows(self):
  for name,want in [('MA',[None,1.5,2.5,3.5]),('SUM',[None,3,5,7]),('HHV',[None,2,3,4]),('LLV',[None,1,2,3]),('REF',[None,None,1,2])]:self.assertEqual(calc(name,[1,2,3,4],2),want)
 def test_ema(self):self.assertEqual(calc('EMA',[1,2,3],3),[1,1.5,2.25])
 def test_boll(self):self.assertEqual(calc('BOLL',[1,3],2),{'MID':[None,2.0],'UPPER':[None,4.0],'LOWER':[None,0.0]})
 def test_rsi(self):self.assertEqual(calc('RSI',[1,2,1,2],2),[None,None,50,50])
 def test_macd(self):
  m=calc('MACD',[1,2]);self.assertAlmostEqual(m['DIF'][1],2/13-2/27);self.assertAlmostEqual(m['HIST'][1],1.6*(2/13-2/27))
 def test_missing(self):
  self.assertEqual(calc('MA',[1,None,3,4],2),[None,None,None,3.5]);self.assertEqual(calc('EMA',[1,None,3],2),[1,None,3])
 def test_flat_rsi(self):self.assertEqual(calc('RSI',[1,1,1],2),[None,None,None])
 def test_invalid(self):
  for n in [0,-1,1.5,True]:
   with self.assertRaises(ValueError):calc('MA',[1],n)
 def test_parser(self):self.assertEqual(evaluate('MA(C, 2)+REF(C, 1)',{'C':[1,2,3]}),[None,2.5,4.5])
 def test_zero(self):self.assertEqual(evaluate('C/Z',{'C':[1,2],'Z':[0,None]}),[None,None])
 def test_reject(self):
  for s in ["__import__('os').system('id')",'C[0]','REF(C,-1)','MA(C,True)','open(C,2)','[x for x in C]']:
   with self.assertRaises(ValueError):evaluate(s,{'C':[1,2]})
 def test_prefix(self):
  x=[1,2,None,4,5,3,8]*5
  for name in ['MA','EMA','REF','SUM','HHV','LLV','MACD','RSI','BOLL']:
   full=calc(name,x,3)
   for i in range(1,len(x)+1):
    prefix=calc(name,x[:i],3)
    if isinstance(full,dict):self.assertEqual(prefix,{k:v[:i] for k,v in full.items()})
    else:self.assertEqual(prefix,full[:i])
 def test_permission(self):
  with self.assertRaises(PermissionError):BlockedProvider().fetch(None)
 def test_pit(self):
  rows=[{'available_at':'2020-01-01','revision':1},{'available_at':'2020-03-01','revision':2},{'available_at':None,'revision':3}]
  self.assertIsNone(pit(rows,'2019'));self.assertEqual(pit(rows,'2020-02-01')['revision'],1)
 def test_chunk_hash(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'large';p.write_bytes(b'x'*3000000);self.assertEqual(sha256_file(p),hashlib.sha256(b'x'*3000000).hexdigest())
if __name__=='__main__':unittest.main(verbosity=2)
