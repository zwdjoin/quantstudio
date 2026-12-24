"""Synthetic raw .day store performance benchmark. Never uses production data."""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import resource
import shutil
import struct
import tempfile
import time

from pfrt.datasets.day_store import DAY, ingest, sample


def run(rows, symbols, output=None):
    base = Path(tempfile.mkdtemp(prefix='qs-day-bench-'))
    try:
        source, center = base/'source', base/'center'
        source.mkdir()
        per = (rows + symbols - 1)//symbols
        first = date(2000,1,3)
        for index in range(symbols):
            name = ('sh' if index%2==0 else 'sz')+f'{index:06d}.day'
            path = source/name
            with path.open('wb') as stream:
                day = first
                for j in range(per):
                    day += timedelta(days=1)
                    trade_date=int(day.strftime("%Y%m%d"))
                    stream.write(DAY.pack(trade_date, 1000+j%100, 1100+j%100,
                                          900+j%100, 1050+j%100, 100000.,
                                          1000, 0))
        started=time.perf_counter(); manifest=ingest(source,center); elapsed=time.perf_counter()-started
        usage=shutil.disk_usage(center)
        sample_symbol='sh000000'
        query_started=time.perf_counter()
        sample_rows=sample(center,manifest['version'],sample_symbol)
        query_seconds=time.perf_counter()-query_started
        result={
            'synthetic':True,'target_rows':rows,'symbols':symbols,
            'actual_rows':manifest['records'],'files':manifest['files'],
            'partitions':manifest['partitions'],'import_seconds':elapsed,
            'query_seconds_including_integrity_verification':query_seconds,
            'query_rows':len(sample_rows),'store_bytes':usage.used,
            'max_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if os.uname().sysname=='Darwin' else 1024),
            'quality':manifest['quality'],'captured_at':datetime.now(timezone.utc).isoformat(),
            'note':'Synthetic-only evidence. Does not establish real TDX unit, licensing, or PIT correctness.'}
        payload=json.dumps(result,indent=2,sort_keys=True)
        if output:Path(output).write_text(payload+'\n')
        print(payload)
    finally:
        shutil.rmtree(base)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rows',type=int,default=15_000_000)
    parser.add_argument('--symbols',type=int,default=32)
    parser.add_argument('--output')
    args=parser.parse_args()
    if not 1<=args.rows<=100_000_000 or not 1<=args.symbols<=1000:
        parser.error('rows/symbols outside benchmark bounds')
    run(args.rows,args.symbols,args.output)
