"""Synthetic test runtime coordinator. Only controls its own recorded loopback service."""
from pathlib import Path
import os,json,signal,subprocess,sys,secrets,argparse
R=Path(__file__).resolve().parents[1];rt=R/'.m12'
def main():
 p=argparse.ArgumentParser();p.add_argument('action',choices=['start','restart','stop']);p.add_argument('--preview',action='store_true');p.add_argument('--production',action='store_true');a=p.parse_args();pids=json.loads((rt/'pids.json').read_text()) if (rt/'pids.json').exists() else {}
 if a.action in ['restart','stop'] and pids.get('api'):
  try:os.kill(pids['api'],signal.SIGTERM)
  except ProcessLookupError:pass
 if a.preview and pids.get('vite'):
  try:os.killpg(pids['vite'],signal.SIGTERM)
  except ProcessLookupError:pass
 if a.action=='stop':return
 if a.action=='start':
  secret=dict(native=secrets.token_urlsafe(32),web=secrets.token_urlsafe(32));(rt/'session.json').write_text(json.dumps(secret));os.chmod(rt/'session.json',0o600)
 else:secret=json.loads((rt/'session.json').read_text())
 env=os.environ.copy();env.update(PYTHONPATH=str(R/'backend/src'),PFRT_NATIVE_TOKEN=secret['native'],PFRT_WEB_ENROLLMENT=secret['web']);prepared=json.loads((rt/'prepared.json').read_text());v=prepared['version'];data_root=Path(prepared.get('root',rt/'market'));run=Path(os.environ['PFRT_M12_RUN']);log=run/('api-'+str(__import__('time').time_ns())+'.log');backend=subprocess.Popen([sys.executable,'-m','pfrt.market.serve','--root',str(data_root),'--version',v],cwd=R,env=env,stdout=log.open('w'),stderr=subprocess.STDOUT,start_new_session=True);pids['api']=backend.pid
 if a.preview:
  preview=subprocess.Popen([sys.executable,'-m','http.server','5184','--bind','127.0.0.1','--directory',str(R/'.m12/production-dist' if a.production else R/'apps/web/dist')],cwd=R,stdout=(run/'preview.log').open('w'),stderr=subprocess.STDOUT,start_new_session=True);pids['vite']=preview.pid
 (rt/'pids.json').write_text(json.dumps(pids));print(json.dumps(dict(pid=backend.pid,log=str(log))))
if __name__=='__main__':main()
