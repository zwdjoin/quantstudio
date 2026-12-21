"""Explicit local service launcher. Secrets arrive at runtime, never compiled into the UI."""
from pathlib import Path
import os,argparse
import uvicorn
from .api import create_market_app

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--version',default=None,help='optional dataset version; omit to open the latest committed version');p.add_argument('--port',type=int,default=8785)
 p.add_argument('--local-day-root',type=Path,help='Authorize read-only display of the selected external daily store')
 p.add_argument('--local-day-source',type=Path,help='Explicit source directory for local TDX updates')
 p.add_argument('--run-local-worker',action='store_true',help='Explicitly enable the bounded local update worker')
 a=p.parse_args()
 token=os.environ.get('PFRT_NATIVE_TOKEN','');code=os.environ.get('PFRT_WEB_ENROLLMENT','')
 if len(token)<32 or len(code)<32:raise SystemExit('Runtime session credentials required; do not place them in source or logs')
 app=create_market_app(a.root/'data',a.version,a.root/'preferences.sqlite',token,code,a.port,local_day_root=a.local_day_root,local_day_source=a.local_day_source,run_local_worker=a.run_local_worker);uvicorn.run(app,host='127.0.0.1',port=a.port,access_log=False)
if __name__=='__main__':main()
