"""Generated data only, for HTTP browser regression."""
import argparse
import json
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
symbols=['sh600001','sh600002','sz000001','sz000002','sz300001']
for j,symbol in enumerate(symbols):
    (src/(symbol+'.day')).write_bytes(b''.join(
        DAY.pack(20240100+i,1000+i+j,1200+i+j,900+i+j,1100+i+j,12345.5+j,200+j,7)
        for i in range(2,32)))
raw=ingest(src,a.root/'raw')['version']
grant=a.root/'generated-grant.json'
grant.write_text(json.dumps(dict(source_root=str(src.resolve()),authorization=dict(
    provider_id='tdx-local',license_id='synthetic-browser-fixture',datasets=['tdx-raw-day'],
    verified=True,synthetic=False,evidence_sha256='a'*64,approved_by='test-operator',
    raw_retention_allowed=True))))
grant.chmod(0o600)
ops_config=a.root/'generated-operations.json'
ops_config.write_text(json.dumps(dict(source=str(src.resolve()),raw_root=str((a.root/'raw').resolve()),
    queue=str((a.root/'ops.sqlite').resolve()),raw_grant=str(grant.resolve()))))
ops_config.chmod(0o600)
store=ExperimentalStore(a.root/'experimental',create=True)
identities={s:{'name':'Generated '+str(i),'type':'A_SHARE','evidence':'generated test'}
            for i,s in enumerate(symbols)}
first=store.import_raw(a.root/'raw',raw,identities)['version']
second=store.import_raw(a.root/'raw',raw,identities,expected=first,end='2024-01-25')['version']
from evidence_fixture import test_rights
evidence,sources=test_rights(a.root/'test-evidence',[first,second],
    operations=('personal_local','research_backtest','persistence'))
snapshots=a.root/'scope-snapshots'
snapshots.mkdir(mode=0o700)
app=create_market_app(a.root/'center',v,a.root/'prefs.sqlite',os.environ['PFRT_NATIVE_TOKEN'],
    os.environ['PFRT_WEB_ENROLLMENT'],a.port,web_origin='http://127.0.0.1:'+str(a.web_port),
    experimental_real_root=a.root/'experimental',evidence_registry=evidence,source_registry=sources,
    research_snapshot_dir=snapshots,operations_config=ops_config)
uvicorn.run(app,host='127.0.0.1',port=a.port,access_log=False,log_level='warning')
