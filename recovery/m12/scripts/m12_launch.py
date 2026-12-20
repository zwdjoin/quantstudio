"""Launch trusted local synthetic service + chosen client; no published or compiled credentials."""
from pathlib import Path
import sys,os,json,secrets,subprocess,argparse,signal
R=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser();p.add_argument('--client',choices=['web','desktop'],default='desktop');p.add_argument('--root',type=Path);p.add_argument('--version');a=p.parse_args();prepared=json.loads((R/'.m12/prepared.json').read_text());root=(a.root or Path(prepared.get('root',R/'.m12/market'))).resolve();version=a.version or prepared['version'];runtime=R/'.m12/runtime';runtime.mkdir(parents=True,exist_ok=True);os.chmod(runtime,0o700)
 native=secrets.token_urlsafe(32);web=secrets.token_urlsafe(32);secret=runtime/'session.json';fd=os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
 with os.fdopen(fd,'w') as f:json.dump(dict(web_enrollment=web),f)
 env=os.environ.copy();env.update(PYTHONPATH=str(R/'backend/src'),PFRT_NATIVE_TOKEN=native,PFRT_WEB_ENROLLMENT=web)
 backend=subprocess.Popen([sys.executable,'-m','pfrt.market.serve','--root',str(root),'--version',version],cwd=R,env=env)
 try:
  if a.client=='desktop':client=subprocess.Popen([str(R/'.m12/PFRT Market.app/Contents/MacOS/pfrt-mvp-shell')],cwd=R,env=env)
  else:
   print('Web pairing is local only. Read the one-use enrollment value from '+str(secret)+'; do not paste it into external sites or logs.',flush=True);client=subprocess.Popen(['npm','run','dev','--','--port','5184','--strictPort'],cwd=R/'apps/web',env=env)
  try:client.wait()
  except KeyboardInterrupt:client.terminate();client.wait()
 finally:backend.terminate();backend.wait();secret.unlink(missing_ok=True)
if __name__=='__main__':main()
