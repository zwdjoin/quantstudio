"""Explicit local service launcher. Secrets arrive at runtime, never compiled into the UI."""
from pathlib import Path
import os,argparse
import uvicorn
from .api import create_market_app

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--version',default=None,help='optional dataset version; omit to open the latest committed version');p.add_argument('--port',type=int,default=8785);p.add_argument('--web-port',type=int,default=5184,help='Authorized loopback Web origin port')
 p.add_argument('--local-day-root',type=Path,help='External Raw Day Store directory; read-only UI unless local Worker is explicitly enabled')
 p.add_argument('--local-day-source',type=Path,help='Explicitly authorize local Raw Day source directory for Worker imports')
 p.add_argument('--enable-local-worker',action='store_true',help='Start the local DayStore Worker; off by default')
 a=p.parse_args()
 token=os.environ.get('PFRT_NATIVE_TOKEN','');code=os.environ.get('PFRT_WEB_ENROLLMENT','')
 if len(token)<32 or len(code)<32:raise SystemExit('Runtime session credentials required; do not place them in source or logs')
 if a.enable_local_worker and (a.local_day_source is None or a.local_day_root is None):raise SystemExit('--enable-local-worker requires --local-day-source and --local-day-root')
 app=create_market_app(a.root/'data',a.version,a.root/'preferences.sqlite',token,code,a.port,local_day_root=a.local_day_root,local_day_source=a.local_day_source,local_worker_enabled=a.enable_local_worker,web_origin='http://127.0.0.1:'+str(a.web_port));uvicorn.run(app,host='127.0.0.1',port=a.port,access_log=False)
if __name__=='__main__':main()
