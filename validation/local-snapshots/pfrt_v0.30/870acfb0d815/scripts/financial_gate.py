"""Regression and explicit acceptance are distinct operations. No legacy evidence rewriting."""
from pathlib import Path
import sys,os,argparse,json,uuid,datetime,subprocess,csv
from quality.core import CODES,aggregate,sha
from quality.acceptance import fingerprint,record_regression,accept,effective
R=Path(__file__).resolve().parents[1]
ACTIVE=None
def main():
 global ACTIVE
 class Parser(argparse.ArgumentParser):
  def error(self,message):raise ValueError(message)
 p=Parser();p.add_argument('--module',choices=['DATA','IND','BACKTEST','ALL'],default='DATA');p.add_argument('--regression-only',action='store_true');p.add_argument('--accept');a=p.parse_args()
 if not __debug__:raise ValueError('OPTIMIZED_EXECUTION_REFUSED')
 if a.accept:
  if a.regression_only or a.module!='DATA' or os.environ.get('PFRT_GATE_SELFTEST'):raise ValueError('INVALID_ACCEPTANCE_SCOPE')
  print(json.dumps(accept(a.accept)));return 0
 run=R/'docs/quality/m11-center-runs'/('CENTER-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);run.mkdir(parents=True);ACTIVE=run;start_fingerprint=fingerprint();env=os.environ.copy();env.update(PYTHONPATH=str(R/'backend/src'),PYTHONPYCACHEPREFIX=str(R/'.m101/pycache'))
 checks=[]
 for name,args in [('formal',[sys.executable,'scripts/financial_test_driver.py',str(run/'formal.json')]),('governance',[sys.executable,'scripts/m10_validate_governance.py']),('history',[sys.executable,'scripts/quality/history.py'])] if a.module in ['DATA','ALL'] else []:
  with (run/(name+'.log')).open('w') as out:p1=subprocess.run(args,cwd=R,env=env,stdout=out,stderr=subprocess.STDOUT,timeout=300)
  checks.append({'id':name,'status':'PASS' if p1.returncode==0 else 'FAIL','exit_code':p1.returncode})
 formal=json.loads((run/'formal.json').read_text()) if (run/'formal.json').exists() else {'tests':[]}
 policy=json.loads((R/'FINANCIAL_GATE_POLICY.yaml').read_text());required=json.loads((R/'FINANCIAL_REQUIRED_TESTS.json').read_text());assertion_contracts=json.loads((R/'FINANCIAL_ASSERTION_CONTRACTS.json').read_text());observed={r['test_id']:r for r in formal['tests']};gates={k:'NOT_RUN' for k in policy['all_gates']}
 if a.module in ['DATA','ALL']:
  for gate,ids in required.items():
   gates[gate]='PASS' if ids and all(i in observed and observed[i]['status']=='PASS' and observed[i].get('assertions',0)>=assertion_contracts[i]['min_assertions'] and observed[i].get('definition_sha256')==assertion_contracts[i]['definition_sha256'] for i in ids) else 'FAIL'
  checks.append({'id':'required-test-ids-and-assertions','status':aggregate([gates[k] for k in policy['modules']['DATA']])})
 status=aggregate([c['status'] for c in checks]) if checks else 'NOT_RUN'
 if a.module=='ALL':status=aggregate([status]+[gates[k] for k in policy['release_required']]+['BLOCKED'])
 if start_fingerprint!=fingerprint():checks.append({'id':'source-changed-during-run','status':'ERROR'});status='ERROR'
 regression_status=status
 report={'scope':'regression_only' if a.regression_only else 'module_check','regression_status':regression_status,'formal_sha256':sha(run/'formal.json') if (run/'formal.json').exists() else None,'run_id':run.name,'module':a.module,'status':status,'exit_code':CODES[status],'fingerprint':fingerprint(),'report_path':str((run/'result.json').relative_to(R)),'gates':gates,'checks':checks,'product_release':False,'real_provider':'BLOCKED','effective_acceptance':effective(),'environment':{'python':sys.version,'executable':sys.executable,'git_base':subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip()}}
 (run/'result.json').write_text(json.dumps(report,indent=2))
 if a.module=='DATA' and not os.environ.get('PFRT_GATE_SELFTEST'):
  record_regression(report);report['effective_acceptance']=effective()
  if not a.regression_only and status=='PASS' and report['effective_acceptance']['status']!='PASS':status='BLOCKED';report.update(status=status,exit_code=CODES[status])
  (run/'result.json').write_text(json.dumps(report,indent=2))
 if not os.environ.get('PFRT_GATE_SELFTEST'):(R/'M11_GATE.json').write_text(json.dumps(report,indent=2))
 (run/'MANIFEST.sha256').write_text(''.join(sha(f)+'  '+f.name+'\n' for f in sorted(run.iterdir()) if f.is_file() and f.name!='MANIFEST.sha256'))
 print(json.dumps({'run':str(run),'status':status,'exit_code':CODES[status]}));return CODES[status]
def entry():
 try:return main()
 except Exception as e:
  run=R/'docs/quality/m11-center-runs'/('CENTER-error-'+uuid.uuid4().hex);run.mkdir(parents=True)
  try:fp=fingerprint()
  except Exception:fp='UNAVAILABLE'
  report=dict(run_id=run.name,module='DATA',status='ERROR',regression_status='ERROR',fingerprint=fp,report_path=str((run/'result.json').relative_to(R)),error=str(e),exit_code=5)
  (run/'result.json').write_text(json.dumps(report,indent=2))
  if ACTIVE is not None and not os.environ.get('PFRT_GATE_SELFTEST'):record_regression(report);(R/'M11_GATE.json').write_text(json.dumps(report,indent=2))
  print(json.dumps({'run':str(run),'status':'ERROR','error':str(e),'exit_code':5}));return 5
if __name__=='__main__':raise SystemExit(entry())
