import csv,unittest,tempfile,shutil,subprocess,sys,json
from pathlib import Path
R=Path(__file__).resolve().parents[2]
class GovernanceNegativeTests(unittest.TestCase):
 def check_mutation(self,file,field,value):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td)
   for name in ['REQUIREMENTS.csv','SOURCE_REQUIREMENTS.csv','MVP_TRACEABILITY.csv','M1_BACKLOG.csv','TEST_ACCEPTANCE.csv','TASK_BACKLOG.csv','DEFECT_REGISTER.csv']:shutil.copyfile(R/name,root/name)
   evidence=R/'docs/quality/formal_acceptance.json'
   if evidence.exists():
    records=json.loads(evidence.read_text());target=root/'docs/quality/formal_acceptance.json';target.parent.mkdir(parents=True);shutil.copyfile(evidence,target)
    for group in records.values():
     for record in group.values():
      if 'path' in record:
       p=root/record['path'];p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(R/record['path'],p)
   baseline=subprocess.run([sys.executable,str(R/'scripts/m10_validate_governance.py'),'--root',str(root)],capture_output=True);self.assertEqual(baseline.returncode,0,baseline.stderr)
   p=root/file;rows=list(csv.DictReader(p.open(encoding='utf-8-sig')));rows[0][field]=value
   with p.open('w') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
   p=subprocess.run([sys.executable,str(R/'scripts/m10_validate_governance.py'),'--root',str(root)],capture_output=True)
   self.assertNotEqual(p.returncode,0)
 def test_invalid_dependency(self):self.check_mutation('M1_BACKLOG.csv','dependencies','M1-MISSING')
 def test_completed_without_evidence(self):self.check_mutation('M1_BACKLOG.csv','status','DONE')
 def test_source_status_forgery(self):self.check_mutation('MVP_TRACEABILITY.csv','confirmation_status','CONFIRMED')
 def test_unproven_defect_closure(self):self.check_mutation('DEFECT_REGISTER.csv','acceptance_status','PASS')
 def test_wrong_acceptance(self):self.check_mutation('MVP_TRACEABILITY.csv','original_acceptance','AC-FAKE')
