"""Repeatable M1.2 local gate. Never grants acceptance or substitutes native evidence."""
from pathlib import Path
import os,sys,subprocess,datetime,uuid,json,hashlib
from m12_fingerprint import fingerprint
R=Path(__file__).resolve().parents[1];run=R/'docs/quality/m12-runs'/('M12-CHECK-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);run.mkdir(parents=True);env=os.environ.copy();env['PYTHONPATH']=str(R/'backend/src');checks=[];start_fingerprint=fingerprint()
commands=[('approved-migration',[sys.executable,'scripts/m12_migration_check.py']),('decimal-display-order',['node','--experimental-strip-types','scripts/m12_decimal_test.mjs']),('market-regression',[sys.executable,'scripts/m12_tests.py',str(run/'tests.json')]),('financial-data-v2',[sys.executable,'scripts/financial_gate.py','--module','DATA','--regression-only']),('governance',[sys.executable,'scripts/m10_validate_governance.py']),('base-contract-security',[sys.executable,'scripts/quality/contracts_security.py']),('market-contracts',[sys.executable,'scripts/m12_contracts.py']),('react-build',['npm','run','build','--prefix','apps/web','--','--mode','review'])]
for name,args in commands:
 with (run/(name+'.log')).open('w') as log:p=subprocess.run(args,cwd=R,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=300)
 checks.append(dict(id=name,exit_code=p.returncode,status='PASS' if p.returncode==0 else 'FAIL'))
protected=['round1','round2','round3','round4','docs/requirements','backend/tests/financial','fixtures/financial_golden','docs/quality/m11-center-runs/CENTER-20261128T043102Z-739be36f']
if subprocess.run(['git','cat-file','-e','870acfb^{commit}'],cwd=R,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0:
 diff=subprocess.check_output(['git','diff','--name-only','870acfb','--']+protected,cwd=R,text=True);(run/'history-diff.log').write_text(diff);checks.append(dict(id='history-protection',status='PASS' if not diff.strip() else 'FAIL'))
else:
 reason='BLOCKED: required historical Git commit 870acfb is absent from this recovery checkout; historical diff protection was not run.'
 (run/'history-diff.log').write_text(reason+'\n');checks.append(dict(id='history-protection',status='NOT_RUN',reason=reason))
checks.append(dict(id='source-unchanged',status='PASS' if start_fingerprint==fingerprint() else 'ERROR'))
status='PASS' if all(c['status']=='PASS' for c in checks) else 'FAIL';report=dict(source_fingerprint=start_fingerprint,run_id=run.name,status=status,exit_code=0 if status=='PASS' else 1,scope='local regression; no independent acceptance',checks=checks,git_base=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),real_provider='BLOCKED',product_release='NOT_RUN');(run/'result.json').write_text(json.dumps(report,indent=2));print(json.dumps(report));raise SystemExit(report['exit_code'])
