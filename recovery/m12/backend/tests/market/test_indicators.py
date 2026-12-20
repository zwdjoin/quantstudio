import unittest
from pfrt.indicators import calc, evaluate

class IndicatorSemantics(unittest.TestCase):
 def test_moving_average_uses_causal_full_windows(self):
  self.assertEqual(calc('MA',[10,11,12,13,14],3),[None,None,11.0,12.0,13.0])
  self.assertEqual(evaluate('MA(C,3)',{'C':[10,11,12,13,14]}),[None,None,11.0,12.0,13.0])
  self.assertEqual(calc('REF',[10,11,12],0),[10,11,12])
 def test_known_future_functions_and_invalid_numeric_values_are_rejected(self):
  with self.assertRaisesRegex(ValueError,'FUTURE_FUNCTION_DETECTED:REFX'):
   evaluate('REFX(C,1)',{'C':[10,11,12]})
  with self.assertRaisesRegex(ValueError,'FUTURE_FUNCTION_DETECTED:BACKSET'):
   evaluate('BACKSET(C,1)',{'C':[10,11,12]})
  with self.assertRaisesRegex(ValueError,'NONFINITE_OR_INVALID_INPUT'):
   calc('MA',[True,2,3],2)
