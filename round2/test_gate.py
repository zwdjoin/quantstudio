import unittest
from gate import evaluate
class GateTests(unittest.TestCase):
 def test_complete(self): self.assertEqual(evaluate([{"id":"a","status":"PASS"}],{"a"}),0)
 def test_blocked(self): self.assertEqual(evaluate([{"id":"a","status":"BLOCKED"}],{"a"}),2)
 def test_partial(self): self.assertEqual(evaluate([{"id":"a","status":"PASS"}],{"a","b"}),2)
 def test_failure(self): self.assertEqual(evaluate([{"id":"a","status":"FAIL"}],{"a"}),1)
 def test_unknown(self): self.assertEqual(evaluate([{"id":"a","status":"SKIP"}],{"a"}),3)
 def test_duplicate(self): self.assertEqual(evaluate([{"id":"a","status":"PASS"}]*2,{"a"}),3)
if __name__=="__main__": unittest.main()
