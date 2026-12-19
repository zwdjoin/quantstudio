from pathlib import Path
import os,sys,json,subprocess,uuid,datetime,hashlib,csv
R=Path(__file__).resolve().parents[1];run=R/'docs/quality/m10-runs'/('M10-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);run.mkdir(parents=True);env=os.environ.copy();env['PYTHONPATH']=str(R/'backend/src');env['PYTHONPYCACHEPREFIX']=str(R/'.m1/pycache');cases=[]
def command(id,args):
    with (run/(id+'.log')).open('w') as f:
        p=subprocess.run(args,cwd=R,env=env,stdout=f,stderr=subprocess.STDOUT)
    cases.append(dict(id=id,status='PASS' if p.returncode==0 else 'FAIL',exit_code=p.returncode,command=args,log=str((run/(id+'.log')).relative_to(R))));print(id,cases[-1]['status'],flush=True)
command('formal_backend',[sys.executable,'-m','unittest','discover','-s','backend/tests','-v'])
command('formal_python_wheel',[sys.executable,'-m','pip','wheel','--no-deps','--no-cache-dir','--wheel-dir',str(R/'.m1/wheels'),'.'])
command('formal_web',['npm','run','build','--prefix','apps/web'])
command('historical_defect_probes',[sys.executable,'scripts/m10_reproduce.py',str(run/'defects.json')])
snapshot=json.loads((R/'docs/management/M04_END_SNAPSHOT.json').read_text());changed=[p for p,h in snapshot['files'].items() if not (R/p).exists() or hashlib.sha256((R/p).read_bytes()).hexdigest()!=h]
formal=list((R/'backend/src').rglob('*.py'))+list((R/'apps/web/src').rglob('*.tsx'))
forbidden=[str(p.relative_to(R)) for p in formal if any(t in p.read_text() for t in ['from round','import round','from poc','import poc'])]
counts={p:len(list(csv.DictReader((R/p).open(encoding='utf-8-sig')))) for p in ['REQUIREMENTS.csv','SOURCE_REQUIREMENTS.csv']}
cases.append(dict(id='history_and_scope',status='PASS' if not changed and not forbidden and counts=={'REQUIREMENTS.csv':2606,'SOURCE_REQUIREMENTS.csv':2642} else 'FAIL',changed=changed,forbidden_imports=forbidden,counts=counts))
probes=json.loads((run/'defects.json').read_text())['cases'] if (run/'defects.json').exists() else []
def aggregate(states):
    if 'FAIL' in states:return 'FAIL'
    if 'BLOCKED' in states:return 'BLOCKED'
    if not states or 'NOT_RUN' in states:return 'PARTIAL_PASS' if 'PASS' in states else 'NOT_RUN'
    return 'PASS'
stages={'formal_foundation':aggregate([x['status'] for x in cases]),'historical_financial_defects':aggregate([x['status'] for x in probes]),'formal_desktop_build':'NOT_RUN','module_acceptance':'NOT_RUN','real_supplier':'BLOCKED','mvp_release':'NOT_RUN'}
gate=dict(run_id=run.name,stages=stages,overall=aggregate(list(stages.values())),product_release=False,architecture_frozen=False,cases=cases,defects=probes,python=sys.version)
(run/'result.json').write_text(json.dumps(gate,indent=2));(R/'M10_GATE.json').write_text(json.dumps(gate,indent=2))
print(run);print(stages)
