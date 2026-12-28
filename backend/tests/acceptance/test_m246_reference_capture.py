"""Isolated synthetic responses. No network or real credentials."""
from contextlib import contextmanager, closing
from dataclasses import replace
import json
import sqlite3

import pytest

from pfrt.datasets.provider import Authorization
from pfrt.datasets.provider_access import UsageEvidence, UsagePolicy
from pfrt.datasets.provider_management import ProviderManagement, CredentialReferences
from pfrt.datasets.registry import ProviderRegistry, DataRequest
from pfrt.datasets.tushare_daily import TushareDailyProvider, RemoteRateLimited, FIELDS
from pfrt.datasets.reference_capture import capture, validate_capture, export_reference, ReferenceCaptureHandler
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker


class FakeTransport:
    def __init__(self):
        self.calls=[]
        self.fail_at=None
    def __call__(self,body):
        request=json.loads(body)
        self.calls.append(request['params'])
        assert request['api_name']=='daily'
        if self.fail_at==len(self.calls):raise RuntimeError('synthetic interruption')
        p=request['params']
        day=p['start_date']
        return json.dumps(dict(code=0,data=dict(fields=list(FIELDS),
            items=[['600000.SH',day,10,12,9,11,123.45,678.9]]))).encode()


@pytest.fixture
def setup(tmp_path):
    auth=Authorization('test-ts','test-license',('daily',),verified=True,
        evidence_sha256='a'*64,approved_by='test-operator',raw_retention_allowed=True)
    transport=FakeTransport()
    adapter=TushareDailyProvider(auth,'TEST',{'XSHG:600000':'600000.SH'},
        credentials=CredentialReferences({'QUANTSTUDIO_CREDENTIAL_TEST':'synthetic-token'}),transport=transport)
    adapter.interval=0
    registry=ProviderRegistry(synthetic=False)
    registry.register(adapter,capabilities={('daily','1d')},purposes={'read'})
    policy=UsagePolicy(UsageEvidence('test-ts','daily',use,'b'*64,'test-operator','APPROVED')
                       for use in ('read_local','retain_local','derive'))
    catalog=registry,policy,{'test-ts':('TUSHARE_DAILY',{('daily','1d')})}
    manager=ProviderManagement(tmp_path/'management.sqlite',catalog,credentials=adapter.credentials)
    manager.register('test-ts',dict(max_batch_size=300,update_policy='manual',credential_ref='TEST'))
    manager.set_enabled('test-ts',True)
    registry.management_guard=manager.require_batch
    payload=dict(provider='test-ts',instrument='XSHG:600000',start='2024-01-01',
                 end='2024-01-05',batch_size=2,operation_id='sample')
    return catalog,manager,adapter,transport,payload


def test_pages_scope_and_no_secret(setup):
    _,_,adapter,transport,payload=setup
    request=DataRequest('daily',('XSHG:600000',),payload['start'],payload['end'],batch_size=2)
    rows,cursor=adapter.fetch_page(request)
    assert rows[0]['volume']=='123.45' and rows[0]['turnover']=='678.9'
    assert 'synthetic-token' not in str(rows)
    assert cursor
    with pytest.raises(ValueError,match='CURSOR'):
        adapter.fetch_page(replace(request,end='2024-01-06',cursor=cursor))
    assert len(transport.calls)==1


@pytest.mark.parametrize('response,exception',[
    ({'code':40203},RemoteRateLimited),
    ({'code':40101},PermissionError),
    ({'code':0,'data':{'fields':list(FIELDS),'items':[]},'has_more':True},ValueError),
    ({'code':0,'data':{'fields':list(FIELDS),'items':[['000001.SZ','20240101',1,1,1,1,1,1]]}},ValueError),
    ({'code':0,'data':{'fields':list(FIELDS),'items':[['600000.SH','20240101',1,1,1,1,None,1]]}},ValueError),
])
def test_invalid_response(setup,response,exception):
    _,_,adapter,_,_=setup
    adapter._transport=lambda body:json.dumps(response).encode()
    request=DataRequest('daily',('XSHG:600000',),'2024-01-01','2024-01-05',batch_size=2)
    with pytest.raises(exception):adapter.fetch_page(request)


def test_authorization_before_network_and_revocation(setup,tmp_path):
    catalog,manager,_,transport,payload=setup
    denied=(catalog[0],UsagePolicy(),catalog[2])
    with pytest.raises(PermissionError):validate_capture(payload,denied,manager)
    manager.set_enabled('test-ts',False)
    with pytest.raises(PermissionError):validate_capture(payload,catalog,manager)
    assert not transport.calls


def test_worker_resume_and_export(setup,tmp_path):
    catalog,manager,_,transport,payload=setup
    root=tmp_path/'private'
    root.mkdir(mode=0o700)
    queue=TaskQueue(root/'queue.sqlite')
    task,_=queue.enqueue('REFERENCE_CAPTURE',payload,'capture-sample')
    worker=Worker(queue,{'REFERENCE_CAPTURE':ReferenceCaptureHandler(catalog,manager,root/'captures')})
    transport.fail_at=2
    worker.run_once()
    assert queue.get(task['task_id'])['state'] in ('failed','queued')
    partial=list((root/'captures').glob('*.partial.sqlite'))
    assert len(partial)==1
    with closing(sqlite3.connect(partial[0])) as db:
        assert db.execute('SELECT count(*) FROM bars').fetchone()[0]==1
    # A fresh task with the same operation resumes from its committed checkpoint.
    transport.fail_at=None
    task2,_=queue.enqueue('REFERENCE_CAPTURE',payload,'resume-sample')
    for _ in range(5):
        worker.run_once()
        if queue.get(task2['task_id'])['state']=='succeeded':break
    assert queue.get(task2['task_id'])['state']=='succeeded'
    final=list((root/'captures').glob('*.sqlite'))
    final=[p for p in final if not p.name.endswith('.partial.sqlite')]
    assert len(final)==1 and final[0].stat().st_mode&0o077==0
    count=len(transport.calls)
    task3,_=queue.enqueue('REFERENCE_CAPTURE',payload,'repeat-sample')
    worker.run_once()
    assert queue.get(task3['task_id'])['state']=='succeeded'
    assert len(transport.calls)==count
    result=json.loads(export_reference(catalog,manager,root,'test-ts','sample','sh600000','test-source'))
    assert len(result['rows'])==3
    assert result['price_basis']=='RAW'
    assert result['rows'][0]['source_volume_unit']=='hands'
    assert result['rows'][0]['source_turnover_unit']=='thousand_yuan'
    assert result['rows'][0]['source_price_basis']=='UNADJUSTED'
    assert result['rows'][0]['response_hash_kind']=='RAW_HTTP_RESPONSE'


def test_capture_binding_and_export_permissions(setup,tmp_path):
    catalog,manager,_,_,payload=setup
    root=tmp_path/'private';root.mkdir(mode=0o700)
    queue=TaskQueue(root/'queue.sqlite')
    task,_=queue.enqueue('REFERENCE_CAPTURE',payload,'one')
    Worker(queue,{'REFERENCE_CAPTURE':ReferenceCaptureHandler(catalog,manager,root/'captures')}).run_once()
    assert queue.get(task['task_id'])['state']=='succeeded'
    denied=(catalog[0],UsagePolicy(e for e in catalog[1]._entries if e.use!='derive'),catalog[2])
    with pytest.raises(PermissionError):
        export_reference(denied,manager,root,'test-ts','sample','sh600000','test-source')


def test_operator_provider_config_default_closed(tmp_path):
    from pfrt.datasets.provider_access import load_local_providers,check_provider
    conf=tmp_path/'providers.json'
    config={'providers':[{'type':'TUSHARE_DAILY','authorization':{
        'provider_id':'test-ts','license_id':'test-license','datasets':['daily'],'verified':True,
        'synthetic':False,'evidence_sha256':'a'*64,'approved_by':'test-operator',
        'raw_retention_allowed':True},'capabilities':[['daily','1d']],
        'credential_ref':'TEST','instruments':{'XSHG:600000':'600000.SH'},
        'requests_per_minute':30}],
        'usage_evidence':[{'provider':'test-ts','dataset':'daily','use':use,
          'evidence_sha256':'b'*64,'approved_by':'test-operator','status':'APPROVED'}
          for use in ('read_local','retain_local')]}
    conf.write_text(json.dumps(config));conf.chmod(0o600)
    catalog=load_local_providers(conf)
    provider=catalog[0]._entries['test-ts'].provider
    provider.credentials=CredentialReferences({'QUANTSTUDIO_CREDENTIAL_TEST':'token'})
    assert check_provider(catalog,'test-ts')['status']=='CONFIGURED'
    assert provider.stable_cursor is False
    assert catalog[0].require('test-ts','daily','1d','read').raw_retention_allowed
    config['providers'][0]['endpoint']='https://other.invalid'
    conf.write_text(json.dumps(config));conf.chmod(0o600)
    with pytest.raises(ValueError):load_local_providers(conf)


def test_scheduled_capture_idempotent_and_revocation(setup,tmp_path):
    from datetime import datetime, timezone, timedelta
    from pfrt.datasets.reference_capture import ReferenceScheduler
    catalog,manager,_,_,_=setup
    queue=TaskQueue(tmp_path/'queue.sqlite')
    scheduler=ReferenceScheduler(queue,catalog,manager)
    scheduler.set_daily('test-ts','XSHG:600000','16:00','Asia/Shanghai',7)
    now=datetime.now(timezone.utc)+timedelta(days=2)
    scheduler.tick(now)
    scheduler.tick(now)
    with closing(queue._db()) as db:
        assert db.execute("SELECT count(*) FROM tasks WHERE kind='REFERENCE_CAPTURE'").fetchone()[0]==1
    manager.set_enabled('test-ts',False)
    scheduler.tick(now+timedelta(days=2))
    with closing(queue._db()) as db:
        assert db.execute('SELECT count(*) FROM tasks').fetchone()[0]==2


def test_health_probe_is_explicit_and_does_not_store_values(setup,tmp_path):
    from pfrt.datasets.reference_capture import ReferenceHealthHandler
    catalog,manager,_,transport,_=setup
    queue=TaskQueue(tmp_path/'health.sqlite')
    task,_=queue.enqueue('REFERENCE_HEALTH',dict(provider='test-ts',instrument='XSHG:600000',date='2024-01-02'),'health')
    Worker(queue,{'REFERENCE_HEALTH':ReferenceHealthHandler(catalog,manager)}).run_once()
    result=queue.get(task['task_id'])['result']
    assert result['status']=='REACHABLE' and result['records']==1
    assert len(transport.calls)==1 and 'open' not in result


def test_new_capture_preserves_old_snapshot_and_mapping_binding(setup,tmp_path):
    catalog,manager,adapter,transport,payload=setup
    root=tmp_path/'private';root.mkdir(mode=0o700)
    queue=TaskQueue(root/'queue.sqlite')
    worker=Worker(queue,{'REFERENCE_CAPTURE':ReferenceCaptureHandler(catalog,manager,root/'captures')})
    first,_=queue.enqueue('REFERENCE_CAPTURE',payload,'first')
    worker.run_once()
    old=queue.get(first['task_id'])['result']['snapshot_sha256']
    original=adapter._transport
    def revised(body):
        result=json.loads(original(body))
        result['data']['items'][0][2]=11
        return json.dumps(result).encode()
    adapter._transport=revised
    second,_=queue.enqueue('REFERENCE_CAPTURE',dict(payload,operation_id='revision'),'second')
    worker.run_once()
    assert queue.get(second['task_id'])['result']['snapshot_sha256']!=old
    assert json.loads(export_reference(catalog,manager,root,'test-ts','sample','sh600000','test-source'))['rows'][0]['open']=='10'
    adapter.instruments['XSHG:600000']='600001.SH'
    with pytest.raises(ValueError,match='BINDING_CHANGED'):
        export_reference(catalog,manager,root,'test-ts','sample','sh600000','test-source')


def test_comparison_rejects_changed_configuration(setup,tmp_path):
    from pfrt.datasets.reference_capture import ReferenceComparisonHandler
    catalog,manager,_,_,_=setup
    queue=TaskQueue(tmp_path/'queue.sqlite')
    task,_=queue.enqueue('REFERENCE_COMPARE',dict(provider='test-ts',operation_id='sample',
        symbol='sh600000',source_id='test-source',binding='wrong'),'compare')
    Worker(queue,{'REFERENCE_COMPARE':ReferenceComparisonHandler(catalog,manager,tmp_path,{})}).run_once()
    assert queue.get(task['task_id'])['error_code']=='COMPARISON_INVALID'
