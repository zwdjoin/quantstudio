"""Generated data only, for HTTP browser regression."""
import argparse
import os
from pathlib import Path
import sys
import uvicorn
from pfrt.datasets.center import Center
from pfrt.datasets.day_store import DAY, ingest
from pfrt.datasets.experimental_real import ExperimentalStore
from pfrt.market.api import create_market_app

p=argparse.ArgumentParser()
p.add_argument('--root',type=Path,required=True)
p.add_argument('--port',type=int,required=True)
p.add_argument('--web-port',type=int,required=True)
a=p.parse_args()
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'fixtures/financial_golden'))
from center_fixture import fixture
a.root.mkdir(parents=True,exist_ok=True)
v=Center(a.root/'center').publish_request(fixture(),'baseline')
src=a.root/'generated';src.mkdir()
(src/'sh600001.day').write_bytes(b''.join(DAY.pack(20240100+i,1000+i,1200+i,900+i,1100+i,12345.5,200,7) for i in range(2,32)))
raw=ingest(src,a.root/'raw')['version']
store=ExperimentalStore(a.root/'experimental',create=True)
identities={'sh600001':{'name':'Generated fixture','type':'A_SHARE','evidence':'generated test'}}
first=store.import_raw(a.root/'raw',raw,identities)['version']
store.import_raw(a.root/'raw',raw,identities,expected=first,end='2024-01-25')
app=create_market_app(a.root/'center',v,a.root/'prefs.sqlite',os.environ['PFRT_NATIVE_TOKEN'],
    os.environ['PFRT_WEB_ENROLLMENT'],a.port,web_origin='http://127.0.0.1:'+str(a.web_port),
    experimental_real_root=a.root/'experimental')
uvicorn.run(app,host='127.0.0.1',port=a.port,access_log=False,log_level='warning')
