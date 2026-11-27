import unittest
from round4.core.gate import aggregate
class GateTests(unittest.TestCase):
 def test_statuses(self):
  self.assertEqual(aggregate([]),'NOT_RUN')
  self.assertEqual(aggregate(['PASS','FAIL']),'FAIL')
  self.assertEqual(aggregate(['PASS','BLOCKED']),'BLOCKED')
  self.assertEqual(aggregate(['PASS','NOT_RUN']),'PARTIAL_PASS')
  self.assertEqual(aggregate(['PASS','PARTIAL_PASS']),'PARTIAL_PASS')
  self.assertEqual(aggregate(['PASS','PASS']),'PASS')
