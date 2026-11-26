import unittest
from gate import REQUIRED,evaluate
class ScopeTests(unittest.TestCase):
 def test_macos_evidence_cannot_pass_all_platforms(self):
  cases=[{"id":x,"status":"PASS"} for x in REQUIRED["POC-01-macOS"]]
  self.assertEqual(evaluate(cases,REQUIRED["POC-01"]),2)
 def test_macos_scope_remains_separate(self):
  cases=[{"id":x,"status":"PASS"} for x in REQUIRED["POC-01-macOS"]]
  self.assertEqual(evaluate(cases,REQUIRED["POC-01-macOS"]),0)
