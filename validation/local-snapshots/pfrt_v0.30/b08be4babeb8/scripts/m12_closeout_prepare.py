"""Create a derived immutable synthetic version; preserve the previous dataset byte for byte."""
from pathlib import Path
import json,sys,duckdb
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'backend/src'))
from pfrt.datasets.center import Center
from m12_fingerprint import digest
old=json.loads((R/'.m12/prepared.json').read_text());source=Center(R/'.m12/market/data');root=R/'.m12/closeout/market';root.mkdir(parents=True,exist_ok=True)
if not (root/'data').exists():source.backup(root/'data')
c=Center(root/'data');m=c.verify(old.get('base_version',old['version']),strict=True);before={v['path']:digest(c.path(v['path'])) for v in m['files'].values() if v};payload={k:m[k] for k in ['calendar','instruments','source','license','master','issuers','sessions']};connection=duckdb.connect()
try:
 for kind in c.kinds:
  file=m['files'][kind]
  if not file:payload[kind]=[];continue
  cur=connection.execute('select * from read_parquet(?)',[str(c.path(file['path']))]);payload[kind]=[dict(zip([x[0] for x in cur.description],r)) for r in cur.fetchall()]
finally:connection.close()
payload['market_bar']=[r for r in payload['market_bar'] if not(r['instrument_id']=='INS_SYN_00002' and r['trade_date']=='2024-01-04')]
for row in payload['market_bar']:
 if row['instrument_id']=='INS_SYN_00002' and row['trade_date']=='2024-01-03':row.update(status='SUSPENDED',open=None,high=None,low=None,close=None,volume='0',turnover='0')
v=c.publish_request(payload,'m12-closeout-fixture-v2');assert before=={name:digest(c.path(name)) for name in before}
metadata=dict(old,base_version=m['version'],version=v,root=str(root),persisted_bars=len(payload['market_bar']),special_states={'INS_SYN_00002':{'suspended':'2024-01-03','missing':'2024-01-04'}},old_files_sha256=before);(R/'.m12/prepared.json').write_text(json.dumps(metadata,indent=2));print(json.dumps(metadata,indent=2))
