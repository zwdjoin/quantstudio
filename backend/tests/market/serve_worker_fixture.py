"""Synthetic-only HTTP fixture. Never used by the application launcher."""
import argparse
import os
from pathlib import Path

import uvicorn
from pfrt.datasets.local_source_policy import registry_for
from pfrt.datasets.provider import Authorization
from pfrt.market.api import create_market_app

parser=argparse.ArgumentParser()
for name in ('root','local-day-root','local-day-source','local-backup-root','local-restore-root'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--port',type=int,required=True)
parser.add_argument('--web-port',type=int,required=True)
a=parser.parse_args()
grant=Authorization('tdx-local','project-test-only',('tdx-raw-day',),verified=True,synthetic=True,raw_retention_allowed=True)
app=create_market_app(a.root/'data',None,a.root/'preferences.sqlite',os.environ['PFRT_NATIVE_TOKEN'],
    os.environ['PFRT_WEB_ENROLLMENT'],a.port,local_day_root=a.local_day_root,local_day_source=a.local_day_source,
    local_worker_enabled=True,local_source_registry=registry_for(grant),local_backup_root=a.local_backup_root,
    local_restore_root=a.local_restore_root,web_origin='http://127.0.0.1:'+str(a.web_port))
uvicorn.run(app,host='127.0.0.1',port=a.port,access_log=False)
