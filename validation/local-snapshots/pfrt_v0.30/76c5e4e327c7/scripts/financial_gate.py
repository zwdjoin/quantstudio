from pathlib import Path
import os,sys,json,uuid,datetime,subprocess,csv,hashlib,argparse
from quality.core import aggregate,CODES,sha
R=Path(__file__).resolve().parents[1]
def main():
 if not __debug__:raise RuntimeError('Optimized execution refused')
 class Parser(argparse.ArgumentParser):
  def error(self,message):raise ValueError(message)
 p=Parser();p.add_argument('--regression-only',action='store_true');p.add_argument('--module',choices=['DATA','IND','BACKTEST','ALL'],default='DATA');a=p.parse_args();run=R/'docs/quality/m11-runs'/('FIN-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);run.mkdir(parents=True)
 env=os.environ.copy();env.update(PYTHONPATH=str(R/'backend/src'),PYTHONPYCACHEPREFIX=str(R/'.m101/pycache'))
 cases=[]
 def execute(name,args):
  with (run/(name+'.log')).open('w') as f:p=subprocess.run(args,cwd=R,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=300)
  cases.append(dict(id=name,status='PASS' if p.returncode==0 else 'FAIL',exit_code=p.returncode));return p.returncode
 code=execute('formal-data',[sys.executable,'scripts/financial_test_driver.py',str(run/'formal.json')]) if a.module in ['DATA','ALL'] else 3
 if a.module in ['DATA','ALL']:
  execute('historical-reproduction',[sys.executable,'scripts/m10_reproduce.py',str(run/'historical.json')]);execute('foundation',[sys.executable,'-m','unittest','discover','-s','backend/tests','-v']);execute('governance',[sys.executable,'scripts/m10_validate_governance.py']);execute('history',[sys.executable,'scripts/quality/history.py'])
 formal=json.loads((run/'formal.json').read_text()) if (run/'formal.json').exists() else {'tests':[]}
 policy=json.loads((R/'FINANCIAL_GATE_POLICY.yaml').read_text());required=policy['modules']['DATA'];all_gates=policy['all_gates']
 assert policy['acceptance_requires_all_critical_defects_closed'] and policy['release_requires_all_applicable_gates']
 if a.module in ['DATA','ALL']:
  matrix=list(csv.DictReader((R/'FINANCIAL_REGRESSION_MATRIX.csv').open()))
  assert {x['defect_id'] for x in matrix}=={'DEF-DAT-%02d'%n for n in range(1,6)}
  assert all(any(x['formal_test_group'].rstrip('*') in t['test_id'] for t in formal['tests']) for x in matrix)
 gates={k:'NOT_RUN' for k in all_gates}
 if a.module in ['DATA','ALL']:
  for k in required:gates[k]='PASS' if code==0 and formal['tests'] and all(t['status']=='PASS' for t in formal['tests']) else 'FAIL'
 if a.module=='ALL':
  historical_current=json.loads((run/'historical.json').read_text())['cases']
  for gate,prefixes in [('FIN-IND',['repro_ma','repro_extrema']),('FIN-INCR',['repro_random']),('FIN-TRADE',['repro_t_plus']),('FIN-BACKTEST',['repro_fill'])]:
   gates[gate]=aggregate([x['status'] for x in historical_current if any(x['id'].startswith(p) for p in prefixes)])
 data_status=aggregate([gates[k] for k in required]+[x['status'] for x in cases]) if a.module in ['DATA','ALL'] else 'NOT_RUN'
 status=data_status if a.module=='DATA' else aggregate(list(gates.values()))
 regression_status=status
 # DATA acceptance is scoped to the current formal synthetic contract and mandatory tests, not product release.
 report=dict(regression_source_hashes={str(p.relative_to(R)):sha(p) for p in list((R/'backend/tests/financial').glob('*.py'))+[R/'fixtures/financial_golden/m11.json',R/'FINANCIAL_CORRECTNESS_SPEC.md']},git_base=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),product_release=False,data_regression_status=data_status,regression_status=regression_status,scope='regression_only' if a.regression_only else 'module_acceptance',run_id=run.name,module=a.module,status=status,exit_code=CODES[status],gates=gates,checks=cases,implementation='formal',implementation_version='datasets-m11.1',code_hashes={str(p.relative_to(R)):sha(p) for p in (R/'backend/src/pfrt/datasets').glob('*.py')},environment=dict(python=sys.version,executable=sys.executable,platform=sys.platform),module_acceptance='PASS_AUTOMATED_SYNTHETIC' if a.module=='DATA' and data_status=='PASS' else 'NOT_ACCEPTED_ALL_MODULES',release='BLOCKED_NO_REAL_DATA_AUTHORIZATION')
 (run/'result.json').write_text(json.dumps(report,indent=2))
 if not os.environ.get('PFRT_GATE_SELFTEST'):(R/'M11_GATE.json').write_text(json.dumps(report,indent=2))
 if a.module in ['DATA','ALL'] and not os.environ.get('PFRT_GATE_SELFTEST'):
  historical=json.loads((run/'historical.json').read_text())['cases'] if (run/'historical.json').exists() else [];base=list(csv.DictReader((R/'DEFECT_REGISTER.csv').open()));old_path=R/'FINANCIAL_DEFECT_REGISTER.csv';previous={r['defect_id']:r for r in csv.DictReader(old_path.open())} if old_path.exists() else {}
  rows=[]
  for r in base:
   old=previous.get(r['defect_id']);matches=[x for x in historical if x['id'].startswith(r['test_reference'])];is_data=r['defect_id'].startswith('DEF-DAT-')
   item=dict(defect_id=r['defect_id'],description=r['description'],historical_reproduction_status=aggregate([x['status'] for x in matches]),fix_status='NOT_IMPLEMENTED',formal_regression_status='NOT_RUN',acceptance_status='NOT_RUN',historical_evidence_id=run.name+':historical.json' if matches else r.get('evidence_id',''),formal_evidence_id='',implementation_version='',severity=r['severity'],affected_module=r['affected_module'])
   if old:item.update({k:old[k] for k in ['fix_status','formal_regression_status','acceptance_status','formal_evidence_id','implementation_version']})
   if is_data:item.update(fix_status='FIXED' if data_status=='PASS' else 'IMPLEMENTED',formal_regression_status='PASS' if data_status=='PASS' else 'FAIL',acceptance_status='PASS' if data_status=='PASS' else 'FAIL',formal_evidence_id=run.name+':formal.json',implementation_version='datasets-m11.1')
   rows.append(item)
  with old_path.open('w') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
 if a.module in ['DATA','ALL'] and data_status=='PASS' and not os.environ.get('PFRT_GATE_SELFTEST'):
  data_proof=dict(status=data_status,implementation='formal',module='DATA',run_id=run.name,code_hashes=report['code_hashes'],implementation_version=report['implementation_version'],formal_tests=sha(run/'formal.json'),gates={k:gates[k] for k in required})
  (run/'data_acceptance.json').write_text(json.dumps(data_proof,indent=2))
  proof={'status':'PASS','implementation':'formal','path':str((run/'data_acceptance.json').relative_to(R)),'sha256':sha(run/'data_acceptance.json')}
  proof_file=R/'docs/quality/formal_acceptance.json';accepted=json.loads(proof_file.read_text()) if proof_file.exists() else {'tasks':{},'requirements':{},'defects':{}}
  for r in rows:
   if r['defect_id'].startswith('DEF-DAT-'):
    accepted['defects'][r['defect_id']]=proof;accepted['tasks'][r['defect_id']]=proof
    legacy=next(x for x in base if x['defect_id']==r['defect_id']);legacy.update(status='CLOSED_TECHNICAL_M11_SYNTHETIC',fix_status='FIXED',regression_status='PASS',acceptance_status='PASS',formal_evidence_id=r['formal_evidence_id'],implementation_version=r['implementation_version'])
  fields=list(base[0])
  for field in ['formal_evidence_id','implementation_version']:
   if field not in fields:fields.append(field)
  with (R/'DEFECT_REGISTER.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(base)
  backlog=R/'M1_BACKLOG.csv';tasks=list(csv.DictReader(backlog.open()))
  for task in tasks:
   if task['task_id'].startswith('DEF-DAT-'):task.update(status='DONE',tests='backend/tests/financial/test_data.py')
  with backlog.open('w') as f:w=csv.DictWriter(f,fieldnames=list(tasks[0]),lineterminator='\n');w.writeheader();w.writerows(tasks)
  proof_file.write_text(json.dumps(accepted,indent=2))
 (run/'MANIFEST.sha256').write_text(''.join(sha(f)+'  '+f.name+'\n' for f in sorted(run.iterdir()) if f.is_file() and f.name!='MANIFEST.sha256'))
 print(json.dumps({'run':str(run),'status':status,'exit_code':CODES[status]}));return CODES[status]
def entry():
 try:return main()
 except Exception as e:
  run=R/'docs/quality/m11-runs'/('FIN-error-'+uuid.uuid4().hex);run.mkdir(parents=True);report=dict(run_id=run.name,status='ERROR',exit_code=5,error=str(e),product_release=False)
  (run/'result.json').write_text(json.dumps(report,indent=2))
  if not os.environ.get('PFRT_GATE_SELFTEST'):(R/'M11_GATE.json').write_text(json.dumps(report,indent=2))
  print(json.dumps(report));return 5
if __name__=='__main__':raise SystemExit(entry())
