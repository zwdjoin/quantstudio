from pathlib import Path
import sys,os,json,csv,uuid,datetime,argparse
from quality.core import CODES,aggregate,command,finish,sha
R=Path(__file__).resolve().parents[1]
def main():
 class Parser(argparse.ArgumentParser):
  def error(self,message):raise ValueError(message)
 p=Parser();p.add_argument('--gate',choices=['L1','L2','L3','L4','L5'],default='L5');p.add_argument('--module',choices=['ALL','IND','DATA','BACKTEST'],default='ALL');p.add_argument('--self-test-status',choices=list(CODES));p.add_argument('--self-test-command-error',action='store_true');a=p.parse_args()
 run=R/'docs/quality/m101-runs'/('M101-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);run.mkdir(parents=True)
 if not __debug__:raise RuntimeError('Optimized execution refused')
 policy=json.loads((R/'GATE_POLICY.yaml').read_text());assert policy['policy_version']==1 and policy['formal_regression_required_to_close'] is True and policy['exit_codes']==CODES and policy['required_release_gates']==['L1','L2','L3','L4','L5']
 (run/'SOURCE_MANIFEST.sha256').write_text(''.join(sha(f)+'  '+str(f.relative_to(R))+'\n' for f in sorted(list((R/'scripts').glob('*.py'))+list((R/'scripts/quality').glob('*.py'))+list((R/'backend/src').rglob('*.py'))+[R/'GATE_POLICY.yaml',R/'GATE_STATE_SCHEMA.json'])))
 env=os.environ.copy();env.update(PYTHONPATH=str(R/'backend/src'),PYTHONPYCACHEPREFIX=str(R/'.m101/pycache'));checks=[]
 def execute(id,args):
  row=command(args,run/(id+'.log'),R,env);checks.append(dict(id=id,log=id+'.log',**row));return row
 if a.self_test_status:checks.append(dict(id='explicit-test-fixture',status=a.self_test_status))
 elif a.self_test_command_error:execute('invalid-command',['/nonexistent/pfrt-test-command'])
 else:
  if a.gate=='L5' and a.module!='ALL':checks.append(dict(id='invalid-release-scope',status='ERROR'))
  else:
   gates=['L1','L2','L3','L4'] if a.gate=='L5' else [a.gate]
   for gate in gates:
    if gate=='L1':
     for id,args in [('history',[sys.executable,'scripts/quality/history.py']),('governance',[sys.executable,'scripts/m10_validate_governance.py']),('unit',[sys.executable,'-m','unittest','discover','-s','backend/tests','-v']),('gate-tests',[sys.executable,'-m','unittest','discover','-s','scripts/quality','-p','test*.py','-v']),('contracts-security',[sys.executable,'scripts/quality/contracts_security.py']),('wheel',[sys.executable,'-m','pip','wheel','--no-deps','--no-build-isolation','--no-cache-dir','--wheel-dir',str(R/'.m101/wheels'),'.']),('web',['npm','run','build','--prefix','apps/web'])]:execute(id,args)
    if gate=='L2':
     if a.module=='DATA':
      execute('module-DATA',[sys.executable,'scripts/financial_gate.py','--module','DATA','--regression-only'])
      from quality.acceptance import effective
      if os.environ.get('PFRT_GATE_SELFTEST') or effective()['status']!='PASS':checks.append(dict(id='module-DATA-acceptance',status='BLOCKED',reason='explicit current acceptance required'))
     else:checks.append(dict(id='module-'+a.module,status='NOT_RUN',reason='other formal financial modules not implemented; unrelated DATA remains independent'))
    if gate=='L3':
     if a.module in ['DATA','ALL']:
      execute('formal-data-regression',[sys.executable,'scripts/financial_gate.py','--module','DATA','--regression-only'])
      records=list(csv.DictReader((R/'FINANCIAL_DEFECT_REGISTER.csv').open()))
      from quality.acceptance import effective
      if os.environ.get('PFRT_GATE_SELFTEST') or effective()['status']!='PASS':checks.append(dict(id='data-acceptance-review',status='BLOCKED',reason='critical data fixes require independent acceptance; historical failures do not overwrite formal fixes'))
     outcome=execute('historical-probes',[sys.executable,'scripts/m10_reproduce.py',str(run/'defects.json')])
     if outcome['status']=='PASS':
      try:
       probes=json.loads((run/'defects.json').read_text())['cases'];matrix=list(csv.DictReader((R/'REGRESSION_MATRIX.csv').open()));assert len(probes)==10 and len(matrix)==10
       execute('sync-defects',[sys.executable,'scripts/quality/sync_defects.py',str(run/'defects.json'),run.name]);byid={x['id']:x for x in probes};assert {r['test_id'] for r in matrix}==set(byid)
       for row in matrix:
        if row['affected_module']=='DATA' and a.module in ['DATA','ALL']:continue
        if a.module!='ALL' and row['affected_module']!=a.module:continue
        observed=byid[row['test_id']]['status'];checks.append(dict(id=row['test_id'],defect_id=row['defect_id'],status='FAIL' if observed=='FAIL' else 'NOT_RUN',reproduction_status=observed,reason='Only new formal-module regression and acceptance evidence can close defect'))
      except Exception as e:checks.append(dict(id='regression-matrix',status='ERROR',error=str(e)))
    if gate=='L4':execute('native',[sys.executable,'scripts/quality/native.py',str(run)])
   if a.gate=='L5':checks.extend([dict(id='real-provider',status='BLOCKED',reason='no verified authorization'),dict(id='production-auth-and-isolation',status='NOT_RUN')])
 foundation_ids={'history','governance','unit','gate-tests','contracts-security','wheel','web'}
 levels={}
 if not a.self_test_status and not a.self_test_command_error:
  if a.gate in ['L1','L5']:levels['L1']=aggregate([r['status'] for r in checks if r['id'] in foundation_ids])
  if a.gate in ['L2','L5']:levels['L2']=aggregate([r['status'] for r in checks if r['id'].startswith('module-')])
  if a.gate in ['L3','L5']:levels['L3']=aggregate([r['status'] for r in checks if r.get('defect_id') or r['id'] in ['historical-probes','sync-defects','regression-matrix','formal-data-regression','data-acceptance-review']])
  if a.gate in ['L4','L5']:levels['L4']=aggregate([r['status'] for r in checks if r['id']=='native'])
 doc=dict(run_id=run.name,gate=a.gate,module=a.module,checks=checks,levels=levels,product_release=False)
 code=finish(run/'result.json',doc)
 (run/'MANIFEST.sha256').write_text(''.join(sha(f)+'  '+f.name+'\n' for f in sorted(run.iterdir()) if f.is_file() and f.name!='MANIFEST.sha256'))
 if a.gate=='L5' and not os.environ.get('PFRT_GATE_SELFTEST') and not a.self_test_status and not a.self_test_command_error:(R/'M101_GATE.json').write_text((run/'result.json').read_text())
 print(json.dumps({'run':str(run),'status':doc['status'],'exit_code':code}),flush=True);return code
def entry():
 try:return main()
 except Exception as e:
  run=R/'docs/quality/m101-runs'/('M101-error-'+uuid.uuid4().hex);run.mkdir(parents=True)
  doc=dict(run_id=run.name,gate='L5',module='ALL',product_release=False,checks=[dict(id='runner',status='ERROR',error=str(e))])
  doc.update(status='ERROR',exit_code=5);(run/'result.json').write_text(json.dumps(doc,indent=2))
  if not os.environ.get('PFRT_GATE_SELFTEST') and ('--gate' not in sys.argv or '--gate' in sys.argv and sys.argv[sys.argv.index('--gate')+1:sys.argv.index('--gate')+2]==['L5']):(R/'M101_GATE.json').write_text(json.dumps(doc,indent=2))
  print(json.dumps({'run':str(run),'status':'ERROR','exit_code':5}));return 5
if __name__=='__main__':raise SystemExit(entry())
