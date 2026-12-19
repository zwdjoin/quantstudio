import unittest
from redact import redact
class RedactTests(unittest.TestCase):
 def test_headers(self): self.assertNotIn("synthetic-secret",redact("Authorization: Bearer synthetic-secret"))
 def test_keys(self):
  for key in ["api_key", "password", "token"]: self.assertNotIn("synthetic-secret",redact(key+"=synthetic-secret"))
if __name__=="__main__": unittest.main()
