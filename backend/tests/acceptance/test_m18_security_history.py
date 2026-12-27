"""Synthetic evidence only. These signatures do not attest real market data."""
import hashlib
from copy import deepcopy

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from pfrt.datasets.evidence_registry import Scope, EvidenceRegistry, evidence_message
from pfrt.datasets.trust_registry import Principal, TrustPolicy, digest
from pfrt.datasets.security_history import evaluate_security_history, PROOFS
from pfrt.datasets.bse_code_mapping import parse_mapping, mapping_summary


@pytest.fixture
def fixture(tmp_path):
    key=Ed25519PrivateKey.generate()
    public=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
    scope=Scope('TDX_LOCAL','experimental','v1')
    policy=TrustPolicy('test',{'reviewer':Principal('ARCHIVE_VERIFIER',public,((scope.provider,scope.dataset),))})
    artifact=b'synthetic evidence only'
    (tmp_path/'artifact').write_bytes(artifact)
    events=[]; coverages=[]; envelopes=[]
    def sign(kind,subject,details):
        statement=dict(evidence_id='proof-'+str(len(envelopes)),evidence_type=kind,subject=subject,
            source='synthetic',provider=scope.provider,dataset=scope.dataset,version=scope.version,
            observed_at='2025-01-01T00:00:00Z',recorded_at='2025-01-01T00:00:00Z',
            effective_at='2025-01-01T00:00:00Z',expires_at=None,verification_method='synthetic-test',
            verification_result='VERIFIED',evidence_reference='artifact',reviewer='reviewer',
            confidence='test',unresolved_items=[],content_sha256=hashlib.sha256(artifact).hexdigest(),details=details)
        envelopes.append(dict(statement=statement,signature=key.sign(evidence_message(statement)).hex()))
    def add(domain,payload=None,start='2025-01-01',end='2025-01-04',suffix='1'):
        common=dict(domain=domain,instrument='sh600000',exchange='XSHG',version='v1',
                    start=start,end=end,source='test',source_version='s1')
        hashes=[]
        if payload is not None:
            e=common|dict(event_id=domain+suffix,evidence_subject='event-'+domain+suffix,payload=payload)
            events.append(e);hashes.append(digest(e))
            sign(PROOFS[domain],e['evidence_subject'],dict(event_sha256=digest(e)))
        c=common|dict(evidence_subject='coverage-'+domain+suffix,complete=True,event_hashes=hashes)
        coverages.append(c)
        sign(PROOFS[domain],c['evidence_subject'],dict(coverage_sha256=digest(c)))
    add('IDENTITY',dict(instrument_id='i',symbol='600000',name='synthetic',security_type='EQUITY',currency='CNY',listing_date='2020-01-01'))
    add('CALENDAR',dict(state='OPEN'))
    add('ACTION')
    add('SUSPENSION')
    add('BAR',dict(fields=['open','close'],price_basis='RAW',data_fingerprint='f'*64,
        quality_status='VERIFIED',quarantined_dates=[],
        semantics={'open':dict(unit='CNY',scale='100',precision=2),
                   'close':dict(unit='CNY',scale='100',precision=2),
                   'trade_date':dict(representation='YYYYMMDD'),'price_basis':dict(price_basis='RAW')}))
    def run(**kw):
        args=dict(instrument='sh600000',exchange='XSHG',version='v1',start='2025-01-01',end='2025-01-03',
                  fields=['open','close'],price_basis='RAW',events=events,coverages=coverages,
                  scope=scope,registry=EvidenceRegistry(policy,tmp_path,envelopes),sources={'test':'s1','TDX_LOCAL':'v1'})
        return evaluate_security_history(**(args|kw))
    return events,coverages,envelopes,add,run


def test_scoped_pass_does_not_grant_execution(fixture):
    _,_,_,_,run=fixture
    result=run()
    assert result['status']=='PASS'
    assert result['research_assessment']['status']=='ELIGIBLE_FOR_REVIEW'
    assert not any(result[k] for k in ('backtest_execution_allowed','strict_pit_allowed','standard_allowed'))
    assert run(require_pit=True)['status']=='BLOCKED'
    assert run(price_basis='FORWARD')['status']!='PASS'
    assert run(end='2025-01-04')['status']=='BLOCKED'


def test_tampering_and_unauthorized_sources(fixture):
    events,coverages,proofs,_,run=fixture
    assert run(sources={})['status']=='BLOCKED'
    events[0]['payload']['name']='changed'
    assert run()['status']!='PASS'
    proofs[0]['signature']='00'*64
    assert run()['status']!='PASS'


def test_incomplete_or_missing_coverage(fixture):
    _,c,_,_,run=fixture
    c.pop()
    assert run()['dimensions']['BAR']['status']=='NOT VERIFIED'
    with pytest.raises(ValueError):
        run(fields=['unknown'])
    with pytest.raises(ValueError):
        run(end='9999-12-31')


def test_identity_overlap_and_scope(fixture):
    _,_,_,add,run=fixture
    add('IDENTITY',dict(instrument_id='other',symbol='600000',name='other',security_type='EQUITY',
                       listing_date='2020-01-01'),suffix='2')
    assert run()['dimensions']['IDENTITY']['status']=='FAIL'
    assert run(instrument='sh600001')['status']=='BLOCKED'


def test_suspension_overlap_and_invalid_action(fixture):
    _,_,_,add,run=fixture
    # Replace the empty complete assertion with two independently signed events.
    add('SUSPENSION',dict(state='SUSPENDED',reason='one'),suffix='2')
    add('SUSPENSION',dict(state='SUSPENDED',reason='two'),suffix='3')
    assert run()['dimensions']['SUSPENSION']['status']=='FAIL'
    add('ACTION',dict(type='CASH_DIVIDEND',ex_date='2025-01-05',record_date='2025-01-02',
                      terms={'cash':'1'}),suffix='2')
    assert run()['dimensions']['ACTION']['status']=='FAIL'


def test_pit_time_inversion(fixture):
    _,_,_,add,run=fixture
    add('AVAILABILITY',dict(published_at='2025-01-03T00:00:00Z',received_at='2025-01-02T00:00:00Z',
        available_at='2025-01-03T00:00:00Z',ingested_at='2025-01-04T00:00:00Z'))
    assert run(require_pit=True)['dimensions']['AVAILABILITY']['status']=='FAIL'


def test_daily_availability_is_not_strict_pit_permission(fixture):
    _,_,_,add,run=fixture
    for day in range(1,4):
        d=f'2025-01-0{day}'
        end=f'2025-01-0{day+1}'
        add('AVAILABILITY',dict(published_at=d+'T08:00:00+08:00',
            received_at=d+'T08:01:00+08:00',ingested_at=d+'T08:02:00+08:00',
            available_at=d+'T08:03:00+08:00',decision_at=d+'T09:00:00+08:00'),
            start=d,end=end,suffix=str(day))
    result=run(require_pit=True)
    assert result['status']=='PASS'
    assert not result['strict_pit_allowed']


def test_quarantine_blocks_research(fixture):
    events,_,_,_,run=fixture
    # Mutation invalidates the signature, so even a proposed quarantine cannot be ignored.
    next(e for e in events if e['domain']=='BAR')['payload']['quarantined_dates']=['2025-01-02']
    assert run()['research_assessment']['status']=='BLOCKED'


def test_bse_mapping_and_conflict():
    body='<table><tr><th>序号</th><th>证券简称</th><th>上市日期</th><th>旧代码</th><th>新代码</th></tr><tr><td>1</td><td>测试</td><td>2022/01/01</td><td>830001</td><td>920001</td></tr></table>'.encode()
    rows=parse_mapping(body)
    assert rows[0]['code_effective_date'] is None
    assert mapping_summary(rows)['unique_new']==1
    assert mapping_summary(rows+[rows[0]|{'new_code':'920002'}])['conflicting_old']==1
    with pytest.raises(ValueError):
        parse_mapping(b'<html>not a table</html>')
