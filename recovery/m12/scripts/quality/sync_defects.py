from pathlib import Path
import csv,json,sys,subprocess,io
R=Path(__file__).resolve().parents[2];data=json.loads(Path(sys.argv[1]).read_text());byid={x['id']:x for x in data['cases']};run=sys.argv[2]
p=R/'DEFECT_REGISTER.csv';rows=list(csv.DictReader(p.open()));cols=list(rows[0]);extra=['reproduction_status','fix_status','regression_status','acceptance_status','severity','affected_module','blocking_gate','evidence_id']
for c in extra:
 if c not in cols:cols.append(c)
baseline={x['defect_id']:x for x in csv.DictReader(io.StringIO(subprocess.check_output(['git','show','f8df71f:DEFECT_REGISTER.csv'],cwd=R,text=True)))}
delta=[]
for r in rows:
 r.setdefault('fix_status','NOT_IMPLEMENTED');r.setdefault('regression_status','NOT_RUN');r.setdefault('acceptance_status','NOT_RUN')
 old=baseline[r['defect_id']]['executed_status']
 if r['defect_id']=='DEF-DAT-01':r['test_reference']='repro_integrity_cache'
 matches=[x for key,x in byid.items() if key.startswith(r['test_reference'])]
 state='FAIL' if any(x['status']=='FAIL' for x in matches) else 'PASS' if matches else 'NOT_RUN'
 module='IND' if '-IND-' in r['defect_id'] else 'BACKTEST' if '-BT-' in r['defect_id'] else 'DATA' if '-DAT-' in r['defect_id'] else 'API' if '-API-' in r['defect_id'] else 'JOBS'
 r.update(reproduction_status=state,severity='CRITICAL' if module in ['IND','BACKTEST','DATA'] else 'HIGH',affected_module=module,blocking_gate='L3' if module in ['IND','BACKTEST','DATA'] else 'L2',evidence_id=run+':'+','.join(x['id'] for x in matches) if matches else '',evidence=str(Path(sys.argv[1]).relative_to(R)) if matches else r['evidence'],executed_status=state if matches else r['executed_status'])
 delta.append(dict(defect_id=r['defect_id'],previous=old,reproduction_status=state,fix_status=r['fix_status'],regression_status=r['regression_status'],acceptance_status=r['acceptance_status'],evidence_id=r['evidence_id']))
with p.open('w') as f:w=csv.DictWriter(f,fieldnames=cols,lineterminator='\n');w.writeheader();w.writerows(rows)
with (R/'DEFECT_STATUS_DELTA.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=list(delta[0]),lineterminator='\n');w.writeheader();w.writerows(delta)
