from pathlib import Path
import csv,json
R=Path(__file__).resolve().parents[1]
def read(p):return list(csv.DictReader((R/p).open(encoding='utf-8-sig')))
original={r['requirement_id']:r for r in read('REQUIREMENTS.csv')};trace=read('MVP_TRACEABILITY.csv');tasks={r['task_id'] for r in read('M1_BACKLOG.csv')}
assert len(original)==2606 and len(read('SOURCE_REQUIREMENTS.csv'))==2642
assert len(trace)==21 and len({r['requirement_id'] for r in trace})==21
for r in trace:
 o=original[r['requirement_id']]
 for field in ['source_ids','confirmation_status','source_types','owner','title']:assert r[field]==o[field],(r['requirement_id'],field)
 for left,right in [('original_task','task_id'),('original_test','test_id'),('original_acceptance','acceptance_id')]:assert r[left]==o[right]
 assert r['m1_task'] in tasks
for d in read('DEFECT_REGISTER.csv'):assert d['defect_id'] in tasks
print('PASS: 21 reviewed candidates retain exact source/status/REQ/TASK/TC/AC; all defect tasks mapped; baseline counts unchanged')
