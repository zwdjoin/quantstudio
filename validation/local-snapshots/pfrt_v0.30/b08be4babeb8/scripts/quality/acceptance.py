"""Small file-based acceptance ledger; regressions cannot grant acceptance."""
from pathlib import Path
import json,hashlib,uuid,datetime
from importlib.metadata import version
R=Path(__file__).resolve().parents[2];BASE=R/'docs/quality/m11-acceptance'
def fingerprint():
 files=list((R/'fixtures/financial_golden').rglob('*.json'))+list((R/'fixtures/financial_golden').rglob('*.py'))+list((R/'backend/src').rglob('*.py'))+list((R/'backend/tests').rglob('*.py'))+[R/'FINANCIAL_ASSERTION_CONTRACTS.json',R/'FINANCIAL_REQUIRED_TESTS.json',R/'FINANCIAL_GATE_POLICY.yaml',R/'scripts/financial_gate.py',R/'scripts/financial_test_driver.py',R/'scripts/quality/acceptance.py']
 files += [R/name for name in ['M12_TEST_CONTRACT_V2.json','pyproject.toml','requirements.lock','requirements-quality.lock'] if (R/name).exists()]
 files += list((R/'docs/quality/contracts/m12-v1').rglob('*.py'))+list((R/'docs/quality/contracts/m12-v1').rglob('*.json'))
 h=hashlib.sha256();h.update(json.dumps({name:version(name) for name in ['duckdb','pydantic']},sort_keys=True).encode())
 for p in sorted(files):h.update(str(p.relative_to(R)).encode());h.update(p.read_bytes())
 return h.hexdigest()
def atomic(path,data):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp');tmp.write_text(json.dumps(data,indent=2));tmp.replace(path)
def latest(scope='DATA'):
 p=BASE/('latest-'+scope+'.json');return json.loads(p.read_text()) if p.exists() else None
def invalidate(scope,reason):
 atomic(BASE/('invalidated-'+scope+'.json'),{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'reason':reason})
def effective(scope='DATA'):
 p=BASE/('current-'+scope+'.json')
 if not p.exists():return {'status':'NOT_RUN','reason':'no explicit acceptance'}
 record=json.loads(p.read_text());reg=latest(scope)
 tombstone=BASE/('invalidated-'+scope+'.json')
 if tombstone.exists() and json.loads(tombstone.read_text())['at']>record['accepted_at']:return dict(record,status='INVALIDATED',reason=json.loads(tombstone.read_text())['reason'])
 evidence=(R/record['evidence']).resolve()
 if not evidence.is_relative_to(R.resolve()) or not evidence.is_file() or hashlib.sha256(evidence.read_bytes()).hexdigest()!=record['evidence_sha256']:
  invalidate(scope,'acceptance evidence changed');return dict(record,status='INVALIDATED',reason='acceptance evidence changed')
 if record['fingerprint']!=fingerprint() or not reg or reg['fingerprint']!=record['fingerprint'] or reg['status']!='PASS':
  invalidate(scope,'code/test/policy changed or latest regression did not pass');return dict(record,status='INVALIDATED',reason='code/test/policy changed or latest regression did not pass')
 return record

def record_regression(report):
 # Latest pointer and invalidation marker only; never overwrite recorded acceptance.
 if report.get('regression_status',report['status'])!='PASS':invalidate(report['module'],'latest regression not PASS: '+report['run_id'])
 atomic(BASE/('latest-'+report['module']+'.json'),dict(run_id=report['run_id'],status=report.get('regression_status',report['status']),fingerprint=report['fingerprint'],report_path=report['report_path']))
def accept(run_id,scope='DATA'):
 reg=latest(scope)
 if not reg or reg['run_id']!=run_id or reg['status']!='PASS' or reg['fingerprint']!=fingerprint():raise ValueError('ACCEPTANCE_REQUIRES_LATEST_CURRENT_PASS')
 report_path=(R/reg['report_path']).resolve()
 if not report_path.is_relative_to((R/'docs/quality/m11-center-runs').resolve()):raise ValueError('EVIDENCE_PATH')
 report=json.loads(report_path.read_text())
 if report['run_id']!=run_id or report['fingerprint']!=fingerprint() or report.get('regression_status')!='PASS' or report.get('scope')!='regression_only':raise ValueError('EVIDENCE_MISMATCH')
 formal_file=report_path.parent/'formal.json'
 if hashlib.sha256(formal_file.read_bytes()).hexdigest()!=report['formal_sha256']:raise ValueError('FORMAL_EVIDENCE_HASH')
 observed={t['test_id']:t for t in json.loads(formal_file.read_text())['tests']}
 required=json.loads((R/'FINANCIAL_REQUIRED_TESTS.json').read_text())
 contracts=json.loads((R/'FINANCIAL_ASSERTION_CONTRACTS.json').read_text())
 if not all(i in observed and observed[i]['status']=='PASS' and observed[i].get('assertions',0)>=contracts[i]['min_assertions'] and observed[i].get('definition_sha256')==contracts[i]['definition_sha256'] for ids in required.values() for i in ids):raise ValueError('REQUIRED_ASSERTIONS_MISSING')
 record={'status':'PASS','scope':scope,'run_id':run_id,'fingerprint':fingerprint(),'evidence':reg['report_path'],'evidence_sha256':hashlib.sha256(report_path.read_bytes()).hexdigest(),'accepted_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope_limit':'synthetic-data-center; real provider and product release excluded'}
 event=BASE/'events'/(uuid.uuid4().hex+'.json');atomic(event,record);atomic(BASE/('current-'+scope+'.json'),record);return record
