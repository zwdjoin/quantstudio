import os,json,urllib.request,urllib.error,time
from pathlib import Path
base='http://127.0.0.1:8784/api/v1';headers={'Authorization':'Bearer '+os.environ['PFRT_M04_TOKEN'],'Origin':'http://127.0.0.1:5184','Content-Type':'application/json'}
def get(path,body=None,auth=True):
 req=urllib.request.Request(base+path,headers=headers if auth else {},data=json.dumps(body).encode() if body else None)
 with urllib.request.urlopen(req,timeout=10) as r:return json.load(r)
for attempt in range(100):
 try:s=get('/snapshot');break
 except urllib.error.URLError:
  if attempt==99:raise
  time.sleep(.1)
assert len(s['rows'])==10000 and len(s['rows'][0])==31
b=get('/bars/SYN00000');assert b['ma']==[None,None,11,12,13,14]
f=get('/facts?as_of=2024-01-05T00:00:00Z');assert len(f['rows'])==6 and all(r['revision']==1 for r in f['rows'])
config=dict(initial_cash=1000,fee_rate=.01,lot=1,rule_version='synthetic-long-only-v1',signals=[dict(date='2024-01-02',instrument_id='SYN00000',quantity=10),dict(date='2024-01-08',instrument_id='SYN00000',quantity=-20)])
a=get('/backtests',config);c=get('/backtests',config);assert a['result']==c['result'];assert a['result']['final_nav']=='1185.90'
try:get('/snapshot',auth=False)
except urllib.error.HTTPError as e:assert e.code==401
else:raise AssertionError('unauth accepted')
Path(os.environ['PFRT_M04_RUN'],'api_assertions.json').write_text(json.dumps({'version':s['version'],'rows':10000,'fields':31,'ma':b['ma'],'final_nav':a['result']['final_nav'],'experiments':[a['run_id'],c['run_id']],'auth_rejected':True},indent=2))
