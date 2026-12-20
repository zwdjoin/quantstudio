import unittest,tempfile,json,copy
from pathlib import Path
from unittest.mock import patch
import acceptance as a
class AcceptanceTests(unittest.TestCase):
 def test_latest_failure_and_code_change_invalidate_without_overwrite(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);base=root/'ledger';folder=root/'docs/quality/m11-center-runs/run';folder.mkdir(parents=True);(root/'backend/src').mkdir(parents=True);(root/'backend/tests').mkdir(parents=True)
   (root/'scripts/quality').mkdir(parents=True)
   for filename in ['financial_gate.py','financial_test_driver.py','quality/acceptance.py']:(root/'scripts'/filename).write_text('# tool fixture')
   (root/'FINANCIAL_ASSERTION_CONTRACTS.json').write_text(json.dumps({'T':{'min_assertions':1,'definition_sha256':'test'}}))
   (root/'FINANCIAL_REQUIRED_TESTS.json').write_text(json.dumps({'G':['T']}));(root/'FINANCIAL_GATE_POLICY.yaml').write_text('{}');code=root/'backend/src/code.py';code.write_text('version=1')
   with patch.object(a,'R',root),patch.object(a,'BASE',base):
    formal=folder/'formal.json';formal.write_text(json.dumps({'tests':[dict(test_id='T',status='PASS',assertions=1,definition_sha256='test')]}));report=dict(module='DATA',scope='regression_only',run_id='run',status='PASS',regression_status='PASS',fingerprint=a.fingerprint(),report_path=str((folder/'result.json').relative_to(root)),formal_sha256=a.hashlib.sha256(formal.read_bytes()).hexdigest());(folder/'result.json').write_text(json.dumps(report));a.record_regression(report)
    with self.assertRaises(ValueError):a.accept('other')
    accepted=a.accept('run');raw=(base/'current-DATA.json').read_bytes();self.assertEqual(a.effective()['status'],'PASS')
    failed=dict(report,run_id='failed',status='FAIL',regression_status='FAIL');a.record_regression(failed);self.assertEqual(a.effective()['status'],'INVALIDATED');self.assertEqual((base/'current-DATA.json').read_bytes(),raw)
    a.record_regression(report);self.assertEqual(a.effective()['status'],'INVALIDATED');a.accept('run');self.assertEqual(a.effective()['status'],'PASS');raw=(base/'current-DATA.json').read_bytes();code.write_text('version=2');self.assertEqual(a.effective()['status'],'INVALIDATED');self.assertEqual((base/'current-DATA.json').read_bytes(),raw)
 def test_acceptance_rejects_missing_assertion_and_evidence_tamper(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);base=root/'ledger';folder=root/'docs/quality/m11-center-runs/run';folder.mkdir(parents=True);(root/'backend/src').mkdir(parents=True);(root/'backend/tests').mkdir(parents=True)
   (root/'scripts/quality').mkdir(parents=True)
   for filename in ['financial_gate.py','financial_test_driver.py','quality/acceptance.py']:(root/'scripts'/filename).write_text('# tool fixture')
   (root/'FINANCIAL_ASSERTION_CONTRACTS.json').write_text(json.dumps({'T':{'min_assertions':1,'definition_sha256':'test'}}))
   (root/'FINANCIAL_REQUIRED_TESTS.json').write_text(json.dumps({'G':['T']}));(root/'FINANCIAL_GATE_POLICY.yaml').write_text('{}')
   with patch.object(a,'R',root),patch.object(a,'BASE',base):
    formal=folder/'formal.json';formal.write_text(json.dumps({'tests':[dict(test_id='T',status='PASS',assertions=0,definition_sha256='test')]}));report=dict(module='DATA',scope='regression_only',run_id='run',status='PASS',regression_status='PASS',fingerprint=a.fingerprint(),report_path=str((folder/'result.json').relative_to(root)),formal_sha256=a.hashlib.sha256(formal.read_bytes()).hexdigest());(folder/'result.json').write_text(json.dumps(report));a.record_regression(report)
    with self.assertRaises(ValueError):a.accept('run')
    body=json.loads(formal.read_text());body['tests'][0]['assertions']=1;formal.write_text(json.dumps(body));report['formal_sha256']=a.hashlib.sha256(formal.read_bytes()).hexdigest();(folder/'result.json').write_text(json.dumps(report));a.record_regression(report);a.accept('run');(folder/'result.json').write_text('{}');self.assertEqual(a.effective()['status'],'INVALIDATED')
