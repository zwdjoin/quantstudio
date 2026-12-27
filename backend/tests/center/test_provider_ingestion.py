"""Synthetic integration tests using the actual queue, worker and Parquet store."""
from contextlib import closing
from pathlib import Path
import json
import sqlite3
import uuid
import duckdb
import unittest
import tempfile
from pfrt.datasets.provider import Authorization
from pfrt.datasets.registry import ProviderRegistry
from pfrt.datasets.local_tabular import CsvProvider
from pfrt.datasets.provider_access import UsageEvidence,UsagePolicy
from pfrt.datasets.provider_ingestion import ProviderIngestHandler,validate,versions
from pfrt.datasets.day_backup import backup,restore
from pfrt.datasets.day_store import storage_inventory
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker


def setup(tmp):
    path=tmp/'source.csv'
    path.write_text('instrument_id,trade_date,close\nSYN,2024-01-02,10\nSYN,2024-01-03,11\nSYN,2024-01-04,12\n')
    auth=Authorization('csv','project-test-only',('daily',),verified=True,synthetic=True,raw_retention_allowed=True)
    reg=ProviderRegistry(synthetic=True)
    reg.register(CsvProvider(path,auth,'daily','1d'),capabilities={('daily','1d')},purposes={'read'})
    policy=UsagePolicy([UsageEvidence('csv','daily',use,'a'*64,'test','APPROVED') for use in ('read_local','retain_local')])
    return reg,policy,{'csv':('CSV',{('daily','1d')})}


def request(**kw):
    return dict(provider='csv',dataset='daily',frequency='1d',instruments=['SYN'],start='2024-01-02',
                end='2024-01-03',mode='full',batch_size=1,operation_id=uuid.uuid4().hex,**kw)


def run(queue,worker,payload):
    task,_=queue.enqueue('PROVIDER_INGEST',payload,'provider-'+payload['operation_id'])
    worker.run_once()
    return queue.get(task['task_id'])


def check_worker_incremental_backup_and_replay(tmp_path):
    catalog=setup(tmp_path);dest=tmp_path/'store'
    q=TaskQueue(tmp_path/'tasks.sqlite')
    worker=Worker(q,{'PROVIDER_INGEST':ProviderIngestHandler(catalog,dest,lambda _:True)})
    first=request();task=run(q,worker,first)
    assert task['state']=='succeeded' and task['result']['records']==2
    assert q.enqueue('PROVIDER_INGEST',first,'provider-'+first['operation_id'])[0]['task_id']==task['task_id']
    second=dict(first,start='2024-01-04',end='2024-01-04',mode='incremental',operation_id=uuid.uuid4().hex)
    next_task=run(q,worker,second)
    assert next_task['state']=='succeeded' and next_task['result']['records']==3
    assert next_task['result']['watermark']=='2024-01-04'
    assert versions(dest)['total']==2
    assert storage_inventory(dest)['orphan_parts']==0
    gap=dict(second,start='2024-01-06',end='2024-01-06',operation_id=uuid.uuid4().hex)
    assert run(q,worker,gap)['state']=='failed'
    assert versions(dest)['total']==2
    backup(dest,tmp_path/'backup');restore(tmp_path/'backup',tmp_path/'restored')
    assert versions(tmp_path/'restored')['total']==2
    root=tmp_path/'restored'/'tdx-raw'
    with closing(sqlite3.connect(root/'catalog.sqlite')) as db:
        manifest=json.loads(db.execute('SELECT manifest FROM provider_raw_versions WHERE version=?',(next_task['result']['version'],)).fetchone()[0])
    with duckdb.connect() as db:
        assert sum(db.execute('SELECT count(*) FROM read_parquet(?)',[str(root/'versions'/(p['id']+'.parquet'))]).fetchone()[0] for p in manifest['parts'])==3
    assert manifest['standard_published'] is False


def check_authorization_and_disabled_source(tmp_path):
    catalog=setup(tmp_path)
    with unittest.TestCase().assertRaises(PermissionError):validate(request(),catalog,lambda _:False)
    denied=(catalog[0],UsagePolicy([UsageEvidence('csv','daily','read_local','a'*64,'test','APPROVED')]),catalog[2])
    with unittest.TestCase().assertRaises(PermissionError):validate(request(),denied,lambda _:True)


def check_duplicate_conflict_does_not_advance(tmp_path):
    catalog=setup(tmp_path)
    # Change the fixture before registering a new stable source.
    path=tmp_path/'source.csv'
    path.write_text('instrument_id,trade_date,close\nSYN,2024-01-02,10\nSYN,2024-01-02,11\n')
    catalog=setup_provider_for(path,catalog)
    q=TaskQueue(tmp_path/'q.sqlite');dest=tmp_path/'store'
    worker=Worker(q,{'PROVIDER_INGEST':ProviderIngestHandler(catalog,dest,lambda _:True)})
    assert run(q,worker,request())['state']=='failed'
    assert versions(dest)['total']==0


def setup_provider_for(path,catalog):
    auth=catalog[0]._entries['csv'].authorization
    reg=ProviderRegistry(synthetic=True)
    reg.register(CsvProvider(path,auth,'daily','1d'),capabilities={('daily','1d')},purposes={'read'})
    return reg,catalog[1],catalog[2]


class ProviderIngestionTests(unittest.TestCase):
    def run_case(self,fn):
        with tempfile.TemporaryDirectory() as tmp:fn(Path(tmp).resolve())
    def test_worker_incremental_backup_and_replay(self):self.run_case(check_worker_incremental_backup_and_replay)
    def test_authorization_and_disabled_source(self):self.run_case(check_authorization_and_disabled_source)
    def test_duplicate_conflict_does_not_advance(self):self.run_case(check_duplicate_conflict_does_not_advance)


def context_for(queue,task,guard=None):
    from pfrt.market.execution import ExecutionContext,CancellationToken
    ident=task['task_id'];attempt=task['attempts']
    return ExecutionContext(ident,uuid.uuid4().hex,attempt,'test-worker',
        CancellationToken(lambda:bool(queue.get(ident)['cancel_requested'])),
        lambda:queue.lease_valid(ident,attempt),
        lambda p:queue.set_progress(ident,p,attempt),
        guard or (lambda:queue.commit_fence(ident,attempt)),
        guard or (lambda:queue.commit_fence(ident,attempt,final=False)))


def check_crash_replay(tmp):
    from pfrt.datasets.provider_ingestion import ingest,lineage
    catalog=setup(tmp);dest=tmp/'store'
    q=TaskQueue(tmp/'q.sqlite')
    payload=request()
    q.enqueue('PROVIDER_INGEST',payload,'provider-'+payload['operation_id'])
    task=q.claim()
    result=ingest(payload,catalog,dest,context_for(q,task),lambda _:True)
    # Simulate death after durable publication but before queue completion.
    (tmp/'source.csv').write_text('source changed after publication\n')
    with closing(sqlite3.connect(q.path)) as db,db:
        db.execute("UPDATE tasks SET lease_until='2000-01-01T00:00:00.000000Z' WHERE task_id=?",(task['task_id'],))
    Worker(q,{'PROVIDER_INGEST':ProviderIngestHandler(catalog,dest,lambda _:True)}).run_once()
    recovered=q.get(task['task_id'])
    assert recovered['state']=='succeeded' and recovered['result']['version']==result['version']
    assert versions(dest)['total']==1
    detail=lineage(dest,result['version'])
    assert detail['tasks'][0]['task_id']==task['task_id']
    assert detail['request']['provider']=='csv' and detail['standard_published'] is False
    assert detail['authorization']['usage_evidence_sha256']


def check_fence(tmp):
    from contextlib import contextmanager
    from pfrt.datasets.provider_ingestion import ingest
    from pfrt.market.execution import LeaseLost
    catalog=setup(tmp);dest=tmp/'store'
    q=TaskQueue(tmp/'q.sqlite');payload=request()
    q.enqueue('PROVIDER_INGEST',payload,'provider-'+payload['operation_id'])
    task=q.claim()
    @contextmanager
    def lost_fence():
        # Another generation claims just before publication.
        q.abandon(task['task_id'],task['attempts'])
        q.claim()
        with q.commit_fence(task['task_id'],task['attempts']):yield
    with unittest.TestCase().assertRaises(LeaseLost):
        ingest(payload,catalog,dest,context_for(q,task,lost_fence),lambda _:True)
    assert versions(dest)['total']==0


def check_cancel(tmp):
    catalog=setup(tmp);dest=tmp/'store'
    q=TaskQueue(tmp/'q.sqlite')
    original=catalog[0]._entries['csv'].provider
    class CancellingCsv(CsvProvider):
        def fetch_page_cancelled(self,request,cancelled):
            if request.cursor is not None:q.cancel(task_id[0])
            return super().fetch_page_cancelled(request,cancelled)
    reg=ProviderRegistry(synthetic=True)
    reg.register(CancellingCsv(original.path,original.authorization,'daily','1d'),
                 capabilities={('daily','1d')},purposes={'read'})
    catalog=(reg,catalog[1],catalog[2]);payload=request();task_id=[]
    task,_=q.enqueue('PROVIDER_INGEST',payload,'provider-'+payload['operation_id'])
    task_id.append(task['task_id'])
    Worker(q,{'PROVIDER_INGEST':ProviderIngestHandler(catalog,dest,lambda _:True)}).run_once()
    assert q.get(task_id[0])['state']=='cancelled'
    assert versions(dest)['total']==0


def check_cursor(tmp):
    catalog=setup(tmp);dest=tmp/'store'
    original=catalog[0]._entries['csv'].provider
    class RepeatingCsv(CsvProvider):
        def fetch_page(self,request):
            return ([{'instrument_id':'SYN','trade_date':'2024-01-02','close':'10'}],'same')
        def fetch_page_cancelled(self,request,cancelled):return self.fetch_page(request)
    reg=ProviderRegistry(synthetic=True)
    reg.register(RepeatingCsv(original.path,original.authorization,'daily','1d'),
                 capabilities={('daily','1d')},purposes={'read'})
    q=TaskQueue(tmp/'q.sqlite')
    worker=Worker(q,{'PROVIDER_INGEST':ProviderIngestHandler((reg,catalog[1],catalog[2]),dest,lambda _:True)})
    assert run(q,worker,request())['state']=='failed'
    assert versions(dest)['total']==0


ProviderIngestionTests.test_crash_replay=lambda self:self.run_case(check_crash_replay)
ProviderIngestionTests.test_fence=lambda self:self.run_case(check_fence)
ProviderIngestionTests.test_cancel=lambda self:self.run_case(check_cancel)
ProviderIngestionTests.test_cursor=lambda self:self.run_case(check_cursor)


def check_provider_only_api(tmp):
    import asyncio
    import sys
    from pfrt.datasets.center import Center
    from pfrt.market.api import create_market_app,NATIVE
    fixture_dir=Path(__file__).resolve().parents[3]/'fixtures/financial_golden'
    sys.path.insert(0,str(fixture_dir))
    try:
        from center_fixture import fixture
        version=Center(tmp/'center').publish_request(fixture(),'fixture')
    finally:sys.path.remove(str(fixture_dir))
    catalog=setup(tmp)
    app=create_market_app(tmp/'center',version,tmp/'prefs.sqlite','n'*32,'w'*32,
                          local_day_root=tmp/'store',local_worker_enabled=True,provider_catalog=catalog)
    async def call(path,body=None):
        events=[]
        async def receive():return dict(type='http.request',body=json.dumps(body).encode() if body else b'',more_body=False)
        async def send(event):events.append(event)
        await app(dict(type='http',method='POST' if body else 'GET',path=path,query_string=b'',
                       headers=[(b'host',b'127.0.0.1:8785'),(b'origin',NATIVE.encode()),
                                (b'authorization',b'Bearer '+b'n'*32),(b'content-type',b'application/json')]),receive,send)
        return events[0]['status'],json.loads(events[1]['body'])
    async def scenario():
        await app.router.startup()
        try:
            status,probe=await call('/api/v1/data-center/providers/csv/check',{'probe':True})
            assert status==200 and probe['status']=='AVAILABLE'
            assert probe['capabilities'][0]['raw_ingest_ready'] is True
            assert probe['completeness_verified'] is False
            payload=request()
            status,result=await call('/api/v1/data-center/provider-imports',payload)
            assert status==200
            status,again=await call('/api/v1/data-center/provider-imports',payload)
            assert status==200 and not again['created'] and again['task']['task_id']==result['task']['task_id']
            for _ in range(200):
                _,task=await call('/api/v1/local-day/tasks/'+result['task']['task_id'])
                if task['task']['state']=='succeeded':break
                await asyncio.sleep(.02)
            assert task['task']['state']=='succeeded'
            v=task['task']['result']['version']
            status,detail=await call('/api/v1/data-center/provider-versions/'+v+'/lineage')
            assert status==200 and detail['tasks'][0]['task_id']==result['task']['task_id']
            status,_=await call('/api/v1/local-day/tasks',dict(kind='LOCAL_FULL',payload={'mode':'full'},idempotency_key='bad'))
            assert status==409
        finally:await app.router.shutdown()
    asyncio.run(scenario())


ProviderIngestionTests.test_provider_only_api=lambda self:self.run_case(check_provider_only_api)


def check_early_end(tmp):
    catalog=setup(tmp)
    original=catalog[0]._entries['csv'].provider
    class EarlyEnd(CsvProvider):
        def fetch_page_cancelled(self,request,cancelled):
            rows,_=super().fetch_page_cancelled(request,cancelled)
            return rows,None
    reg=ProviderRegistry(synthetic=True)
    reg.register(EarlyEnd(original.path,original.authorization,'daily','1d'),
                 capabilities={('daily','1d')},purposes={'read'})
    q=TaskQueue(tmp/'q.sqlite');dest=tmp/'store'
    worker=Worker(q,{'PROVIDER_INGEST':ProviderIngestHandler((reg,catalog[1],catalog[2]),dest,lambda _:True)})
    assert run(q,worker,request())['state']=='failed'
    assert versions(dest)['total']==0


def check_disk_full(tmp):
    from unittest.mock import patch
    from collections import namedtuple
    catalog=setup(tmp);q=TaskQueue(tmp/'q.sqlite');dest=tmp/'store'
    worker=Worker(q,{'PROVIDER_INGEST':ProviderIngestHandler(catalog,dest,lambda _:True)},
                  max_attempts=1)
    usage=namedtuple('usage','total used free')(100,100,0)
    with patch('pfrt.datasets.provider_checkpoint.shutil.disk_usage',return_value=usage):
        assert run(q,worker,request())['state']=='failed'
    assert versions(dest)['total']==0


ProviderIngestionTests.test_early_end=lambda self:self.run_case(check_early_end)
ProviderIngestionTests.test_disk_full=lambda self:self.run_case(check_disk_full)


def check_duplicate_equal(tmp):
    catalog=setup(tmp)
    path=tmp/'source.csv'
    path.write_text('instrument_id,trade_date,close\nSYN,2024-01-02,10\nSYN,2024-01-02,10\n')
    catalog=setup_provider_for(path,catalog)
    q=TaskQueue(tmp/'q.sqlite');dest=tmp/'store'
    worker=Worker(q,{'PROVIDER_INGEST':ProviderIngestHandler(catalog,dest,lambda _:True)})
    assert run(q,worker,request())['state']=='failed'
    assert versions(dest)['total']==0


ProviderIngestionTests.test_duplicate_equal= lambda self:self.run_case(check_duplicate_equal)


def check_sqlite_backfill(tmp):
    from pfrt.datasets.local_tabular import SqliteProvider
    catalog=setup(tmp)
    path=tmp/'source.sqlite'
    with closing(sqlite3.connect(path)) as db,db:
        db.execute('CREATE TABLE bars(id INTEGER PRIMARY KEY,instrument_id TEXT,trade_date TEXT,close TEXT)')
        db.executemany('INSERT INTO bars VALUES(?,?,?,?)',[(1,'SYN','2024-01-01','9'),(2,'SYN','2024-01-02','10')])
    auth=catalog[0]._entries['csv'].authorization
    reg=ProviderRegistry(synthetic=True)
    reg.register(SqliteProvider(path,auth,'daily','1d'),capabilities={('daily','1d')},purposes={'read'})
    catalog=(reg,catalog[1],{'csv':('SQLITE',{('daily','1d')})})
    q=TaskQueue(tmp/'q.sqlite');dest=tmp/'store'
    worker=Worker(q,{'PROVIDER_INGEST':ProviderIngestHandler(catalog,dest,lambda _:True)})
    first=dict(request(),end='2024-01-02')
    assert run(q,worker,first)['state']=='succeeded'
    backfill=dict(first,start='2024-01-01',end='2024-01-01',mode='backfill',operation_id=uuid.uuid4().hex)
    result=run(q,worker,backfill)
    assert result['state']=='succeeded' and result['result']['records']==2
    assert result['result']['watermark']=='2024-01-02'


ProviderIngestionTests.test_sqlite_backfill=lambda self:self.run_case(check_sqlite_backfill)
