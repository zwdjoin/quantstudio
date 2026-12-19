import unittest,math,random
from round4.core.indicators import *
class Boundaries(unittest.TestCase):
 def test_all_empty(self):
  for name in NAMES:
   x=calc(name,[]);self.assertTrue(all(not a for a in x.values()) if isinstance(x,dict) else x==[])
 def test_input(self):
  for name in NAMES:
   for bad in [float('nan'),float('inf'),True,'1']:
    with self.assertRaises(ValueError):calc(name,[bad])
   for n in [-1,True,1.5,100001]:
    with self.assertRaises(ValueError):calc(name,[1],n)
 def test_overflow(self):
  for name in ['SUM','MA','BOLL']:
   with self.assertRaises(ValueError):calc(name,[1e308,1e308],2)
  with self.assertRaises(ValueError):evaluate('C*C',{'C':[1e308]})
 def test_rsi_missing(self):self.assertEqual(calc('RSI',[1,None,3,4,3],2),[None,None,None,None,50])
 def test_zero(self):self.assertEqual(evaluate('C/C',{'C':[0,None,2]}),[None,None,1])
 def test_future_functions_are_explicitly_rejected(self):
  for text,name in [('REFX(C,1)','REFX'),('MA(BACKSET(C,2),3)','BACKSET'),('zig(C,3)','ZIG')]:
   with self.subTest(text=text),self.assertRaisesRegex(ValueError,'^FUTURE_FUNCTION_DETECTED:'+name+r'$'):
    evaluate(text,{'C':[1,2,3,4]})
  with self.assertRaisesRegex(ValueError,'^UNSUPPORTED_FORMULA_OUTPUT$'):
   evaluate('UNKNOWN(C,2)',{'C':[1,2,3]})
 def test_incremental(self):
  random.seed(10);x=[None if i%17==0 else random.uniform(1,100) for i in range(500)]
  for name in NAMES:
   stream=Stream(name,7);actual=[stream.update(v) for v in x];expected=calc(name,x,7)
   if isinstance(expected,dict):self.assertEqual(expected,{k:[r[k] for r in actual] for k in expected})
   else:self.assertEqual(expected,actual)
   stream.invalidate('new')
   with self.assertRaises(ValueError):stream.update(1)
 def test_independent_rolling(self):
  x=[3,1,8,None,5,6,7,3,9]
  for n in [1,2,3]:
   for name,fn in [('MA',lambda a:sum(a)/len(a)),('SUM',sum),('HHV',max),('LLV',min)]:
    expected=[None if i+1<n or None in x[i+1-n:i+1] else fn(x[i+1-n:i+1]) for i in range(len(x))]
    self.assertEqual(calc(name,x,n),expected)
 def test_rsi_denominator_overflow(self):
  with self.assertRaises(ValueError):calc('RSI',[0.,1e308,0.],2)
 def test_large_integer(self):
  with self.assertRaises(ValueError):calc('MA',[10**1000],1)
  self.assertEqual(calc('MA',[1e16,1],1),[1e16,1])
 def test_boll_golden(self):self.assertEqual(calc('BOLL',[1,3],2),{'MID':[None,2],'UPPER':[None,4],'LOWER':[None,0]})
