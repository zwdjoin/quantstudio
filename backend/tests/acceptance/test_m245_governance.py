"""Synthetic investigation, independent comparison and review boundaries."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
import sqlite3

import pytest

from pfrt.datasets import anomaly_governance as gov, quality_engine as quality
from pfrt.datasets.day_store import ingest
from pfrt.datasets.evidence_registry import Scope
from pfrt.datasets.tdx import DAY


@pytest.fixture
def data(tmp_path):
    source = tmp_path/'source'
    source.mkdir()
    file = source/'sh600000.day'
    file.write_bytes(b''.join(DAY.pack(*row) for row in (
        (20240102, 100, 120, 90, 110, 1000., 100, 0),
        (20240103, 100, 90, 80, 110, 1000., 100, 0),
        (20240103, 200, 220, 190, 210, 1000., 100, 0),
    )))
    root = tmp_path/'raw'
    version = ingest(source, root)['version']
    q = tmp_path/'quality.sqlite'
    run = quality.run(dict(raw_root=root, queue=q), version)
    return dict(raw=root, q=q, run=run, file=file, store=tmp_path/'governance.sqlite')


def test_investigation_replay_scope_and_immutable(data, monkeypatch):
    d = data
    result = gov.analyze(d['raw'],d['q'],d['run']['run_id'],d['store'])
    assert result['counts'] == {'OHLC':1,'ORDER':1,'PRICE_JUMP':1}
    rows = gov.records(d['store'],result['id'])
    assert rows['total'] == 3
    assert all(r['cause']=='UNKNOWN' for r in rows['records'])
    assert gov.records(d['store'],result['id'],rule='OHLC')['total'] == 1
    def fail(*args):
        raise AssertionError('cached partitions must be reused')
    monkeypatch.setattr(gov,'_rows',fail)
    assert gov.analyze(d['raw'],d['q'],d['run']['run_id'],d['store'])['id'] == result['id']
    with closing(sqlite3.connect(d['store'])) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute('DELETE FROM investigated_records')
    with pytest.raises(ValueError,match='OUTPUT_OVERLAP'):
        gov.analyze(d['raw'],d['q'],d['run']['run_id'],d['q'])


def test_review_transitions_and_repair(data):
    d = data
    result = gov.analyze(d['raw'],d['q'],d['run']['run_id'],d['store'])
    record = gov.records(d['store'],result['id'],rule='OHLC')['records'][0]
    with pytest.raises(ValueError,match='TRANSITION'):
        gov.record_event(d['store'],record['id'],state='RESOLVED',actor='operator',reason='test')
    gov.record_event(d['store'],record['id'],state='INVESTIGATING',actor='operator',reason='inspect')
    with pytest.raises(PermissionError,match='EVIDENCE_REQUIRED'):
        gov.record_event(d['store'],record['id'],state='CONFIRMED_ERROR',actor='operator',reason='test')
    with pytest.raises(ValueError,match='EXPIRY'):
        gov.record_event(d['store'],record['id'],state='WAIVED',actor='operator',reason='test')
    expiry = (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    gov.record_event(d['store'],record['id'],state='WAIVED',actor='operator',reason='temporary',expires_at=expiry)
    assert gov.records(d['store'],result['id'],rule='OHLC')['records'][0]['current_state']=='WAIVED'
    assert quality.get_report(d['q'],d['run']['run_id'])['standard_gate']=='BLOCKED'


class Registry:
    def __init__(self):
        self.proofs = {}
    def verified(self, scope, kind, subject):
        return self.proofs.get((scope,kind,subject))


class Sources:
    def __init__(self, registry):
        self.evidence = registry
        self.declarations = {}
        self.allowed = True
    def describe(self, scope, source):
        d = self.declarations.get((scope,source))
        return dict(d,verification_status='VERIFIED') if d else None
    def authorized_sources(self, scope, use):
        return {s:scope.version for (sc,s) in self.declarations if sc==scope} if self.allowed else {}


def comparison(data):
    registry = Registry()
    sources = Sources(registry)
    raw = Scope('TDX_LOCAL','raw',data['run']['version'])
    ref = Scope('independent','bars','v1')
    body = json.dumps(dict(symbol='sh600000',source_id='ref',price_basis='RAW',
        rows=[dict(date='2024-01-02',open='1.00',high='1.20',low='0.90',close='1.10',
                   volume='100',turnover='1000')])).encode()
    sources.declarations[(raw,'TDX_LOCAL')] = dict(content_hash=raw.version,upstream_ids=['tdx-origin'])
    sources.declarations[(ref,'ref')] = dict(content_hash=hashlib.sha256(body).hexdigest(),upstream_ids=['other-origin'])
    fields = gov.FIELDS
    units = dict(zip(fields,['CNY','CNY','CNY','CNY','SHARES','CNY']))
    base = dict(symbol='sh600000',instrument_id='test-instrument',exchange='XSHG',
                price_basis='RAW',start='2024-01-01',end='2024-01-31',units=units)
    registry.proofs[(raw,'SEMANTICS','DAY:sh600000')] = dict(evidence_id='raw-proof',details=dict(
        **base,source_version=raw.version,scales=dict(zip(fields,['0.01']*4+['1','1']))))
    registry.proofs[(ref,'SEMANTICS','BAR:sh600000')] = dict(evidence_id='ref-proof',details=dict(
        **base,source_version=ref.version,scales=dict.fromkeys(fields,'1')))
    return registry,sources,raw,ref,body


def test_independent_comparison_requires_scope_rights_and_lineage(data):
    registry,sources,raw,ref,body = comparison(data)
    def compare(payload=body):
        return gov.compare_reference(data['raw'],raw.version,'sh600000',payload,ref,'ref',registry,sources)
    result = compare()
    assert result['results'][0]['status']=='MATCH'
    assert gov.save_comparison(data['store'],result)==result['id']
    sources.declarations[(ref,'ref')]['upstream_ids'] = ['tdx-origin']
    with pytest.raises(PermissionError,match='NOT_INDEPENDENT'):
        compare()
    sources.declarations[(ref,'ref')]['upstream_ids'] = ['other-origin']
    sources.allowed = False
    with pytest.raises(PermissionError,match='NOT_AUTHORIZED'):
        compare()
    sources.allowed = True
    with pytest.raises(PermissionError,match='NOT_AUTHORIZED'):
        compare(body+b' ')
    registry.proofs[(ref,'SEMANTICS','BAR:sh600000')]['details']['price_basis']='FORWARD'
    with pytest.raises(PermissionError,match='SEMANTICS_UNKNOWN'):
        compare()


def test_versioned_threshold_requires_identity(data):
    registry,sources,raw,ref,body = comparison(data)
    record = dict(rule='PRICE_JUMP',version=raw.version,symbol='sh600000',date=20240103,
                  raw_prices=[100,120,90,210],previous_close=100)
    policy = dict(version='research-v1',thresholds={'XSHG':{'EQUITY':'0.3'}})
    assert gov.jump_assessment(record,policy,registry=registry,scope=raw)['status']=='UNKNOWN'
    registry.proofs[(raw,'SOURCE','IDENTITY:sh600000')] = dict(evidence_id='identity',
        details=dict(market='XSHG',security_type='EQUITY',start='2024-01-01',end='2024-12-31'))
    assert gov.jump_assessment(record,policy,registry=registry,scope=raw)['status']=='WARNING'


def test_actions_require_independence_coverage_and_explicit_terms(data):
    registry = Registry()
    sources = Sources(registry)
    a,b = Scope('a','actions','v1'),Scope('b','actions','v2')
    event = dict(ex_date='2024-01-03',type='CASH_DIVIDEND',cash_per_share='0.2',
                 bonus_ratio='0',transfer_ratio='0',rights_ratio='0',rights_price='0',revision='1')
    payloads = []
    for scope,source,origin in ((a,'a','origin-a'),(b,'b','origin-b')):
        payload = json.dumps(dict(symbol='sh600000',source_id=source,events=[event])).encode()
        sha = hashlib.sha256(payload).hexdigest()
        sources.declarations[(scope,source)] = dict(content_hash=sha,upstream_ids=[origin])
        registry.proofs[(scope,'ACTION','EVENTS:sh600000')] = dict(evidence_id=source,details=dict(
            content_hash=sha,source_version=scope.version,symbol='sh600000',instrument_id='test',
            terms_basis='PER_OLD_SHARE',currency='CNY',start='2024-01-01',end='2024-12-31',complete=True))
        payloads.append(payload)
    result = gov.compare_actions(payloads[0],a,'a',payloads[1],b,'b',registry,sources,'sh600000')
    assert result['results'][0]['status']=='MATCH'
    sources.declarations[(b,'b')]['upstream_ids']=['origin-a']
    with pytest.raises(PermissionError,match='NOT_INDEPENDENT'):
        gov.compare_actions(payloads[0],a,'a',payloads[1],b,'b',registry,sources,'sh600000')


def test_signed_review_and_versioned_reassessment(data):
    d = data
    investigation = gov.analyze(d['raw'],d['q'],d['run']['run_id'],d['store'])
    record = gov.records(d['store'],investigation['id'],rule='OHLC')['records'][0]
    scope = Scope('TDX_LOCAL','raw',record['version'])
    registry = Registry()
    gov.record_event(d['store'],record['id'],state='INVESTIGATING',actor='operator',reason='inspect')
    details = dict(record_id=record['id'],state='CONFIRMED_ERROR',cause='PARSER_ERROR',
                   actor='reviewer',reason='verified',recheck=None,
                   support=[dict(kind='FORMAT',subject='format',evidence_id='format-proof')])
    registry.proofs[(scope,'RAW','ANOMALY:'+record['id'])] = dict(evidence_id='decision',details=details)
    registry.proofs[(scope,'FORMAT','format')] = dict(evidence_id='format-proof',
        details=dict(symbol=record['symbol'],date='2024-01-03'))
    gov.record_event(d['store'],record['id'],state='CONFIRMED_ERROR',actor='reviewer',reason='verified',
                     cause='PARSER_ERROR',registry=registry,scope=scope)
    d['file'].write_bytes(b''.join(DAY.pack(day,100,120,90,110,1000.,100,0)
                                  for day in (20240102,20240103,20240104)))
    version = ingest(d['file'].parent,d['raw'])['version']
    new = quality.run(dict(raw_root=d['raw'],queue=d['q']),version)
    details.update(state='RESOLVED',reason='new version',recheck=new['run_id'])
    gov.record_event(d['store'],record['id'],state='RESOLVED',actor='reviewer',reason='new version',
                     cause='PARSER_ERROR',registry=registry,scope=scope,recheck=new['run_id'],
                     raw_root=d['raw'],quality_path=d['q'])
    result = gov.reassess(d['store'],investigation['id'],d['q'],new['run_id'])
    assert result['states']['RESOLVED']==1
    assert result['standard']==result['research']=='BLOCKED'
    assert quality.get_report(d['q'],d['run']['run_id'])['technical']=='FAIL'


def test_worker_investigation_uses_existing_queue_and_authorization(data,tmp_path):
    from pfrt.datasets.data_operations import Operations, make_worker
    d = data
    grant = tmp_path/'grant.json'
    grant.write_text(json.dumps(dict(source_root=str(d['file'].parent),authorization=dict(
        provider_id='tdx-local',license_id='fixture',datasets=['tdx-raw-day'],verified=True,
        synthetic=False,evidence_sha256='a'*64,approved_by='test',raw_retention_allowed=True))))
    grant.chmod(0o600)
    config = dict(source=d['file'].parent,raw_root=d['raw'],queue=tmp_path/'queue.sqlite',
                  raw_grant=grant,governance_store=d['store'])
    ops=Operations(config)
    run=quality.run(config)
    task,_=ops.enqueue('LOCAL_INVESTIGATE',dict(run_id=run['run_id'],rules=['OHLC']),'investigate')
    worker=make_worker(config,ops.queue)
    worker.isolate_handlers=False
    worker.run_once()
    result=ops.queue.get(task['task_id'])
    assert result['state']=='succeeded',result
    assert result['result']['counts']=={'OHLC':1}
    with pytest.raises(ValueError):
        ops.enqueue('LOCAL_INVESTIGATE',dict(run_id=run['run_id'],rules=[{}]),'invalid')


def test_research_thresholds_and_display_rounding(data):
    from decimal import Decimal
    d=data
    registry=Registry()
    d['file'].write_bytes(DAY.pack(20240102,100,120,90,110,1000.,100,0)
                          +DAY.pack(20240103,200,220,190,210,1000.,100,0))
    version=ingest(d['file'].parent,d['raw'])['version']
    scope=Scope('TDX_LOCAL','raw',version)
    policy=dict(version='test-v1',thresholds={'XSHG':{'EQUITY':'0.1'}})
    unknown=gov.scan_jump_policy(d['raw'],version,['sh600000'],'2024-01-02','2024-01-03',policy,registry)
    assert unknown['results'][0]['status']=='UNKNOWN'
    registry.proofs[(scope,'SOURCE','IDENTITY:sh600000')]=dict(evidence_id='identity',
        details=dict(market='XSHG',security_type='EQUITY',start='2024-01-01',end='2024-12-31'))
    result=gov.scan_jump_policy(d['raw'],version,['sh600000'],'2024-01-02','2024-01-03',policy,registry)
    assert result['results'][0]['flags'] and result['publication']=='BLOCKED'
    assert gov.save_jump_research(d['store'],result)==result['id']
    match=gov._decimal_compare(Decimal('1.234'),Decimal(1),Decimal('1.23'),Decimal(1),2,'HALF_EVEN')
    assert match['status']=='DISPLAY_MATCH'
    assert gov._decimal_compare(Decimal('1.234'),Decimal(1),Decimal('1.23'),Decimal(1))['status']=='DIFFERENT'


def test_revision_comparison_is_not_independent(data):
    d=data
    before=d['run']['version']
    d['file'].write_bytes(DAY.pack(20240102,100,120,90,111,1000.,100,0))
    after=ingest(d['file'].parent,d['raw'])['version']
    result=gov.compare_versions(d['raw'],before,after,'sh600000','2024-01-01','2024-01-31')
    assert not result['independent_lineage']
    assert result['changes'][0]['status']=='CHANGED'
    assert result['changes'][1]['status']=='AMBIGUOUS'
    assert gov.save_comparison(d['store'],result)==result['id']


def test_provider_comparison_binds_complete_snapshot(data):
    from types import SimpleNamespace
    from pfrt.datasets.registry import DataRequest
    registry,sources,raw,ref,body=comparison(data)
    payload=gov.quality.canonical(json.loads(body)).encode()
    sources.declarations[(ref,'ref')]['content_hash']=hashlib.sha256(payload).hexdigest()
    class ProviderCatalog:
        calls=0
        changed=False
        def source_fingerprint(self,*args):
            self.calls+=1
            return ('b' if self.changed and self.calls>1 else 'a')*64
        def confirm_complete(self,source,request,count,cancelled):
            assert count==1
    class Access:
        registry=ProviderCatalog()
        def batches(self,source,request):
            yield SimpleNamespace(records=[dict(instrument_id='test-instrument',trade_date='2024-01-02',
                open='1.00',high='1.20',low='0.90',close='1.10',volume='100',turnover='1000')])
    request=DataRequest('bars',('test-instrument',),'2024-01-01','2024-01-31')
    result=gov.compare_provider(data['raw'],raw.version,'sh600000',ref,'ref',request,Access(),registry,sources)
    assert result['results'][0]['status']=='MATCH' and result['provider_snapshot_fingerprint']=='a'*64
    access=Access()
    access.registry=ProviderCatalog()
    access.registry.changed=True
    with pytest.raises(ValueError,match='PROVIDER_CHANGED'):
        gov.compare_provider(data['raw'],raw.version,'sh600000',ref,'ref',request,access,registry,sources)
