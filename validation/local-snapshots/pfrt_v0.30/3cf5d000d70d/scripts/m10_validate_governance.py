from pathlib import Path
import csv,json,argparse,hashlib,ast
R=Path(__file__).resolve().parents[1]
if not __debug__:raise RuntimeError('Optimized execution disables governance assertions; refused')
def validate(root):
 def read(p):return list(csv.DictReader((root/p).open(encoding='utf-8-sig')))
 original={r['requirement_id']:r for r in read('REQUIREMENTS.csv')};sources={r['source_id']:r for r in read('SOURCE_REQUIREMENTS.csv')};trace=read('MVP_TRACEABILITY.csv');tasks_list=read('M1_BACKLOG.csv');tasks={r['task_id']:r for r in tasks_list};tests={r['test_id']:r for r in read('TEST_ACCEPTANCE.csv')};legacy={r['task_id']:r for r in read('TASK_BACKLOG.csv')}
 assert len(original)==2606 and len(sources)==2642 and len(tasks)==len(tasks_list)
 assert len(trace)==len({r['requirement_id'] for r in trace})
 for r in trace:
  o=original[r['requirement_id']]
  for field in ['source_ids','confirmation_status','source_types','owner','title']:assert r[field]==o[field],(r['requirement_id'],field)
  assert all(x in sources for x in r['source_ids'].split('|'))
  for left,right in [('original_task','task_id'),('original_test','test_id'),('original_acceptance','acceptance_id')]:assert r[left]==o[right]
  assert legacy[r['original_task']]['requirement_id']==r['requirement_id']
  t=tests[r['original_test']];assert t['requirement_id']==r['requirement_id'] and t['acceptance_id']==r['original_acceptance']
  assert r['m1_task'] in tasks
 graph={k:[d for d in r['dependencies'].split(';') if d not in ['无','授权','']] for k,r in tasks.items()}
 visited=set()
 def visit(k,path):
  assert k not in path,('dependency cycle',k)
  if k in visited:return
  for d in graph[k]:assert d in tasks,('unknown dependency',d);visit(d,path|{k})
  visited.add(k)
 for k in tasks:visit(k,set())
 acceptance=root/'docs/quality/formal_acceptance.json';accepted=json.loads(acceptance.read_text()) if acceptance.exists() else {'tasks':{},'requirements':{}}
 for k,t in tasks.items():
  if t['status'] in ['DONE','COMPLETED','ACCEPTED']:
   ev=accepted['tasks'].get(k);assert ev and ev['status']=='PASS' and ev['implementation']=='formal'
   path=(root/ev['path']).resolve();assert path.is_relative_to(root.resolve()) and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==ev['sha256']
 for r in read('REQUIREMENTS.csv'):
  if r['acceptance_status'] in ['ACCEPTED','已验收','验收通过']:assert accepted['requirements'].get(r['requirement_id'],{}).get('status')=='PASS'
 for d in read('DEFECT_REGISTER.csv'):
  assert d['defect_id'] in tasks
  if d.get('acceptance_status')=='PASS' or d.get('fix_status')=='FIXED':
   ev=accepted.get('defects',{}).get(d['defect_id']);assert ev and ev['implementation']=='formal' and ev['status']=='PASS' and d['regression_status']=='PASS'
   path=(root/ev['path']).resolve();assert path.is_relative_to(root.resolve()) and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==ev['sha256']
 print('PASS: source/REQ/TASK/TC/AC relations, dependency DAG, completed-task evidence and formal acceptance checked; baseline counts 2642/2606')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=R);a=p.parse_args();validate(a.root)
