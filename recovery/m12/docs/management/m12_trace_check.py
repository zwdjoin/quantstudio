"""Current M1.2 mapping audit; never changes original requirements or acceptance."""
from pathlib import Path
import csv,json,hashlib,re,datetime,uuid
R=Path(__file__).resolve().parents[2]
def rows(name):return list(csv.DictReader((R/name).open(encoding='utf-8-sig')))
source={r['source_id'] for r in rows('SOURCE_REQUIREMENTS.csv')};original={r['requirement_id']:r for r in rows('REQUIREMENTS.csv')};trace=rows('M12_TRACEABILITY.csv');plan=(R/'M12_PLAN.md').read_text();assert len(source)==2642 and len(original)==2606;assert len(trace)==len({r['requirement_id'] for r in trace})
for row in trace:
 base=original[row['requirement_id']]
 for a,b in [('source_ids','source_ids'),('confirmation_status','confirmation_status'),('original_task','task_id'),('original_test','test_id'),('original_acceptance','acceptance_id')]:assert row[a]==base[b],(row['requirement_id'],a)
 assert all(s in source for s in row['source_ids'].split('|'));assert row['current_task'] in plan and row['current_acceptance'] in plan
 for path in row['current_test'].split(';'):assert (R/path).is_file(),path
 assert row['status'].startswith('PENDING_INDEPENDENT_REVIEW')
inputs=['SOURCE_REQUIREMENTS.csv','REQUIREMENTS.csv','M12_TRACEABILITY.csv','M12_PLAN.md'];report=dict(status='PASS',run_id='M12-TRACE-'+uuid.uuid4().hex,rows=len(trace),sources=2642,requirements=2606,sha256={p:hashlib.sha256((R/p).read_bytes()).hexdigest() for p in inputs},scope='mapping audit only; no requirement acceptance');run=R/'docs/quality/m12-runs'/report['run_id'];run.mkdir();(run/'result.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
