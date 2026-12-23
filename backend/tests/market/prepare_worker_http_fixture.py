"""Seed a synthetic three-market Raw Day Store for local Worker HTTP E2E."""
import sys
from pathlib import Path

from pfrt.datasets.day_store import DAY, ingest

root=Path(sys.argv[1])
source=root/'source';destination=root/'store'
source.mkdir(parents=True,exist_ok=True)
for symbol,base in (('sh600000',100),('sz000001',200),('bj920001',300)):
    rows=[]
    for offset in range(20):
        date=20240101+offset
        rows.append(DAY.pack(date,base+offset,base+offset+2,base+offset-2,base+offset+1,
                             float(base+offset+1),1000+offset,0))
    (source/(symbol+'.day')).write_bytes(b''.join(rows))
ingest(source,destination)
print('synthetic worker HTTP fixture ready')
