from pathlib import Path
import secrets,json,os,subprocess,time
r=Path('/Users/zwd/work/project/qc/qc技术验证/pfrt_v0.30');rt=r/'.m12';native=secrets.token_urlsafe(32);web=secrets.token_urlsafe(32)
(rt/'session.json').write_text(json.dumps(dict(native=native,web=web)));os.chmod(rt/'session.json',0o600)
env=os.environ.copy();env.update(PYTHONPATH=str(r/'backend/src'),PFRT_NATIVE_TOKEN=native,PFRT_WEB_ENROLLMENT=web)
v=json.loads((rt/'prepared.json').read_text())['version'];p=subprocess.Popen([str(r/'.m101/venv/bin/python'),'-m','pfrt.market.serve','--root',str(rt/'market'),'--version',v],cwd=r,env=env,stdout=(rt/'api.log').open('w'),stderr=subprocess.STDOUT,start_new_session=True)
f=type('Existing',(),{'pid':51868})()
(rt/'pids.json').write_text(json.dumps(dict(api=p.pid,vite=f.pid)))
print(json.dumps(dict(api_pid=p.pid,vite_pid=f.pid,version=v)))
