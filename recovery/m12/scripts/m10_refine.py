from pathlib import Path
import csv
R=Path(__file__).resolve().parents[1]
p=R/'MVP_TRACEABILITY.csv';rows=list(csv.DictReader(p.open()));cols=list(rows[0]);original=list(csv.DictReader((R/'REQUIREMENTS.csv').open(encoding='utf-8-sig')))
if any(x['requirement_id']=='REQ-IND-0079' for x in rows):raise SystemExit('Already refined; preserve reviewed governance assets')
for x in original:
 if x['requirement_id'] in ['REQ-IND-0079','REQ-IND-0097']:
  template=dict(rows[0]);template.update({k:x[k] for k in ['requirement_id','source_ids','confirmation_status','source_types','owner','title']});template.update(m1_task='M1-IND',original_task=x['task_id'],original_test=x['test_id'],original_acceptance=x['acceptance_id'],m1_test='TC-M1-IND');rows.append(template)
criteria={'MASTER':('DEF-DAT-02','Unique stable IDs; sorted unique calendar; list/delist and alias as-of goldens'), 'DATA':('M1-MASTER;DEF-DAT-01;DEF-DAT-03;DEF-DAT-04;DEF-DAT-05','Authorized source/unit/schema; multi-key PIT; revision visibility; immutable publish crash matrix and integrity-cache mutation rejection'), 'IND':('M1-DATA;DEF-IND-01;DEF-IND-02;DEF-IND-03;DEF-IND-04','MA large-small golden=1; extrema finite; independent random tolerances; automatic revision rebuild; no unrestricted eval'), 'BACKTEST':('M1-DATA;M1-IND;DEF-BT-01;DEF-BT-02;DEF-BT-03;DEF-BT-04','Event-time fills unchanged by late revisions; total=sellable+frozen; T+1 rejection; independent cash/fee/action/delist ledger; reproducible versions'), 'TASK':('DEF-JOB-01;DEF-EXP-01','Durable lease contention; stale fencing token rejection; bounded independent workers; interrupted experiment not published'), 'SEC':('M1-FOUNDATION','No credential/log leakage; deny core writes and untrusted scripts; production auth and OS isolation independently accepted'), 'BACKUP':('M1-DATA;DEF-DAT-05','Restore immutable snapshot to independent directory; reject corrupt/missing references; preserve newly added live versions'), 'OPS':('M1-DATA;DEF-DAT-05','Transaction crash tests never publish incomplete manifest; durable audit and recovery evidence'), 'UI':('M1-DATA;M1-IND','Backend versioned quotes and MA; full sorting/filter/linkage/workspace goldens and native CPU/RSS/latency budget review'), 'PRODUCT':('M1-DATA;M1-IND;M1-UI','Read-only authorized daily research loop; shared result semantics; unsupported functions explicit; end-to-end replay')}
for x in rows:x['dependencies'],x['acceptance_criteria']=criteria[x['owner']]
with p.open('w') as f:w=csv.DictWriter(f,fieldnames=cols,lineterminator='\n');w.writeheader();w.writerows(rows)
p=R/'M1_BACKLOG.csv';tasks=list(csv.DictReader(p.open()));cols=list(tasks[0]);tasks.append(dict(task_id='M1-IND',description='Unified indicator contract and reviewed implementation',iteration='next reviewed increment',dependencies=criteria['IND'][0],tests='TC-M1-IND',acceptance=criteria['IND'][1]))
for t in tasks:
 owner=t['task_id'][3:]
 if owner in criteria:t['dependencies']=criteria[owner][0];t['acceptance']=criteria[owner][1]
with p.open('w') as f:w=csv.DictWriter(f,fieldnames=cols,lineterminator='\n');w.writeheader();w.writerows(tasks)
p=R/'MVP_IMPLEMENTATION_SCOPE.md';p.write_text(p.read_text().replace('19','21'))
p=R/'scripts/m10_governance.py';s=p.read_text();s=s.replace("req=read('REQUIREMENTS.csv')", "if (R/'docs/management/M04_END_SNAPSHOT.json').exists():raise SystemExit('One-time baseline bootstrap; do not overwrite reviewed governance assets. Edit governance through review.')\nreq=read('REQUIREMENTS.csv')");p.write_text(s)
