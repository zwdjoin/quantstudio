import unittest,subprocess,sys,json,os
from pathlib import Path
from core import CODES,aggregate
R=Path(__file__).resolve().parents[2]
class GateExitTests(unittest.TestCase):
 def invoke(self,*args):
  p=subprocess.run([sys.executable,str(R/'scripts/quality_gate.py'),*args],cwd=R,env={**os.environ,"PFRT_GATE_SELFTEST":"1"},text=True,capture_output=True);row=json.loads(p.stdout.splitlines()[-1]);report=json.loads((Path(row['run'])/'result.json').read_text());self.assertEqual(p.returncode,report['exit_code']);return p.returncode,report
 def test_all_real_exit_codes(self):
  for state,code in CODES.items():
   with self.subTest(state=state):actual,r=self.invoke('--self-test-status',state);self.assertEqual(actual,code);self.assertEqual(r['status'],state)
 def test_legacy_entry_exit(self):
  p=subprocess.run([sys.executable,str(R/'scripts/m10_check.py'),'--gate','L2','--module','IND'],cwd=R,env={**os.environ,"PFRT_GATE_SELFTEST":"1"},capture_output=True);self.assertEqual(p.returncode,3)
 def test_formal_data_module_exit(self):self.assertEqual(self.invoke('--gate','L2','--module','DATA')[0],2)
 def test_financial_invalid_cli(self):
  p=subprocess.run([sys.executable,str(R/'scripts/financial_gate.py'),'--module','INVALID'],cwd=R,env={**os.environ,'PFRT_GATE_SELFTEST':'1'},capture_output=True);self.assertEqual(p.returncode,5)
 def test_invalid_cli(self):self.assertEqual(self.invoke('--gate','invalid')[0],5)
 def test_launch_error(self):self.assertEqual(self.invoke('--self-test-command-error')[0],5)
 def test_module_not_implemented(self):self.assertEqual(self.invoke('--gate','L2','--module','IND')[0],3)
 def test_release_cannot_skip_modules(self):self.assertEqual(self.invoke('--gate','L5','--module','IND')[0],5)
 def test_incomplete_aggregate(self):
  self.assertEqual(aggregate(['PASS','NOT_RUN']),'PARTIAL_PASS');self.assertEqual(aggregate(['PASS','BLOCKED']),'BLOCKED');self.assertEqual(aggregate(['FAIL','ERROR']),'ERROR')
