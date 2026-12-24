"""Synthetic-only ingestion benchmark. All generated files live in a fresh temporary directory."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import resource
import sys
import tempfile
import time
import uuid

from pfrt.datasets.provider import Authorization
from pfrt.datasets.registry import ProviderRegistry
from pfrt.datasets.local_tabular import CsvProvider
from pfrt.datasets.provider_access import UsageEvidence, UsagePolicy
from pfrt.datasets.provider_ingestion import ProviderIngestHandler
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--rows',type=int,required=True)
    parser.add_argument('--batch-size',type=int,default=10000)
    parser.add_argument('--mode',choices=('checkpoint','legacy'),default='checkpoint')
    args=parser.parse_args()
    if not 1<=args.rows<=10000000:raise SystemExit('ROW_LIMIT')
    from pfrt.datasets import provider_checkpoint,provider_ingestion
    measured_module=provider_checkpoint if args.mode=='checkpoint' else provider_ingestion
    original=measured_module._store_lock
    locks=[]
    @contextmanager
    def measured(root,*,exclusive=False):
        start=time.perf_counter()
        with original(root,exclusive=exclusive):
            entered=time.perf_counter()
            try:yield
            finally:
                if exclusive:locks.append((entered-start,time.perf_counter()-entered))
    measured_module._store_lock=measured
    with tempfile.TemporaryDirectory(prefix='quantstudio-synthetic-bench-') as tmp:
        root=Path(tmp).resolve()
        path=root/'synthetic.csv'
        with path.open('w') as out:
            out.write('instrument_id,trade_date,value\n')
            for i in range(args.rows):out.write(f'SYN{i:08d},2024-01-02,{i}\n')
        auth=Authorization('synthetic','project-test-only',('daily',),verified=True,synthetic=True,raw_retention_allowed=True)
        registry=ProviderRegistry(synthetic=True)
        registry.register(CsvProvider(path,auth,'daily','1d'),capabilities={('daily','1d')},purposes={'read'})
        policy=UsagePolicy([UsageEvidence('synthetic','daily',u,'a'*64,'test','APPROVED') for u in ('read_local','retain_local')])
        catalog=(registry,policy,{'synthetic':('CSV',{('daily','1d')})})
        queue=TaskQueue(root/'queue.sqlite')
        payload=dict(provider='synthetic',dataset='daily',frequency='1d',instruments=[],start='2024-01-02',
                     end='2024-01-02',mode='full',batch_size=args.batch_size,operation_id=uuid.uuid4().hex)
        task,_=queue.enqueue('PROVIDER_INGEST',payload,'provider-'+payload['operation_id'])
        if args.mode=='legacy':
            from pfrt.market.execution import ExecutionResult
            class Legacy:
                def execute(self,payload,context):
                    return ExecutionResult('succeeded',provider_ingestion._ingest_legacy(payload,catalog,root/'store',context,lambda _:True))
            handler=Legacy()
        else:handler=ProviderIngestHandler(catalog,root/'store',lambda _:True)
        worker=Worker(queue,{'PROVIDER_INGEST':handler},max_attempts=1)
        start=time.perf_counter();worker.run_once();elapsed=time.perf_counter()-start
        result=queue.get(task['task_id'])
        if result['state']!='succeeded' or result['result']['records']!=args.rows:
            raise SystemExit('BENCHMARK_FAILED')
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        report=dict(mode=args.mode,dataset='synthetic CSV',rows=args.rows,batch_size=args.batch_size,
                    elapsed_seconds=round(elapsed,3),records_per_second=round(args.rows/elapsed),
                    peak_rss_bytes=rss if sys.platform=='darwin' else rss*1024,
                    exclusive_lock_seconds=round(sum(x[1] for x in locks),3),
                    max_exclusive_lock_seconds=round(max((x[1] for x in locks),default=0),3),
                    lock_wait_seconds=round(sum(x[0] for x in locks),3),lock_acquisitions=len(locks),
                    result_records=result['result']['records'],pages=result['result']['pages'])
        print(json.dumps(report,sort_keys=True))


if __name__=='__main__':main()
