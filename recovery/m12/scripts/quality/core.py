import json,subprocess,hashlib
from pathlib import Path
CODES={'PASS':0,'FAIL':1,'BLOCKED':2,'NOT_RUN':3,'PARTIAL_PASS':4,'ERROR':5}
def aggregate(states):
 if not states:return 'NOT_RUN'
 if any(s not in CODES for s in states):return 'ERROR'
 for s in ['ERROR','FAIL','BLOCKED','PARTIAL_PASS']:
  if s in states:return s
 if all(s=='PASS' for s in states):return 'PASS'
 return 'PARTIAL_PASS' if 'PASS' in states else 'NOT_RUN'
def command(args,log,cwd,env):
 try:
  with Path(log).open('w') as f:p=subprocess.run(args,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=600)
  return {'status':'PASS' if p.returncode==0 else 'FAIL','child_exit_code':p.returncode,'command':args}
 except Exception as e:return {'status':'ERROR','error':str(e),'command':args}
def finish(path,document):
 document['status']=aggregate([r['status'] for r in document['checks']]);document['exit_code']=CODES[document['status']]
 from jsonschema import validate
 schema=json.loads((Path(__file__).resolve().parents[2]/'GATE_STATE_SCHEMA.json').read_text());validate(document,schema)
 Path(path).write_text(json.dumps(document,indent=2));return document['exit_code']
def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
