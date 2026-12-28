"""Isolated synthetic DAY quality and evidence regression."""
import sqlite3
from contextlib import closing

import pytest

from pfrt.datasets import quality_engine as quality
from pfrt.datasets.day_store import ingest, manifest_at
from pfrt.datasets.tdx import DAY


@pytest.fixture
def raw(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    file = source / 'sh600000.day'
    file.write_bytes(b''.join(DAY.pack(*row) for row in (
        (20240102, 100, 120, 90, 110, 1000., 100, 0),
        (20240103, 100, 90, 80, 110, 0., 0, 0),
        (20240102, 100, 120, 90, 110, 1000., 100, 0),
    )))
    root = tmp_path / 'raw'
    version = ingest(source, root)['version']
    return dict(raw_root=root, queue=tmp_path/'quality.sqlite'), version, file


def test_partition_evidence_replay_scope_and_issues(raw):
    config, version, _ = raw
    first = quality.run(config, version)
    assert first['technical'] == 'FAIL'
    assert first['counts']['OHLC'] == 1
    assert first['counts']['ORDER'] == 1
    assert first['counts']['ACTIVITY'] == 1
    assert first['standard_gate'] == first['research_gate'] == 'BLOCKED'
    assert set(first['semantic'].values()) == {'UNKNOWN'}
    replay = quality.run(config, version, full=True)
    assert first['evidence_id'] == replay['evidence_id']
    assert quality.get_report(config['queue'], first['run_id'])['evidence_id'] == first['evidence_id']
    assert len(quality.list_runs(config['queue'], version)) == 2
    scoped = quality.run(config, version, start=20240103, end=20240103)
    assert scoped['records'] == 1
    assert scoped['evidence_id'] != first['evidence_id']
    issue = first['issues'][0]
    assert issue['samples']
    with pytest.raises(ValueError, match='WAIVER_EXPIRY'):
        quality.issue_event(config['queue'], first['run_id'], issue['id'], state='WAIVED',
                            actor='operator', reason='reviewed')
    event = quality.issue_event(config['queue'], first['run_id'], issue['id'], state='REVIEW',
                                actor='operator', reason='investigate')
    assert event['state'] == 'REVIEW'
    assert quality.get_report(config['queue'], first['run_id'])['technical'] == 'FAIL'


def test_cache_reuses_only_verified_inputs(raw, monkeypatch):
    config, version, _ = raw
    first = quality.run(config, version)
    def fail(*args):
        raise AssertionError('unexpected scan')
    monkeypatch.setattr(quality, '_partition', fail)
    assert quality.run(config, version)['evidence_id'] == first['evidence_id']
    monkeypatch.setattr(quality, 'EXECUTOR', 'new-executor')
    with pytest.raises(AssertionError):
        quality.run(config, version)


def test_corrupt_partition_and_evidence_rejected(raw):
    config, version, _ = raw
    report = quality.run(config, version)
    with closing(sqlite3.connect(config['queue'])) as db, db:
        with pytest.raises(sqlite3.IntegrityError, match='APPEND_ONLY'):
            db.execute('UPDATE day_quality_objects SET body=? WHERE id=?', ('{}', report['evidence_id']))
        db.execute('DROP TRIGGER day_quality_objects_no_update')
        db.execute('UPDATE day_quality_objects SET body=? WHERE id=?', ('{}', report['evidence_id']))
    with pytest.raises(ValueError, match='EVIDENCE_INTEGRITY'):
        quality.get_report(config['queue'], report['run_id'])
    root, manifest = manifest_at(config['raw_root'], version)
    part = next(iter(manifest['parts'].values()))
    (root/'versions'/(part['id']+'.parquet')).write_bytes(b'corrupt')
    with pytest.raises(ValueError, match='PARTITION_INTEGRITY'):
        quality.run(config, version)


def test_scope_validation_and_cancel(raw):
    config, version, _ = raw
    with pytest.raises(ValueError, match='QUALITY_DATE'):
        quality.run(config, version, start=20240230)
    with pytest.raises(ValueError, match='QUALITY_DATE'):
        quality.run(config, version, start=20240103, end=20240102)
    def cancelled():
        raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError, match='cancelled'):
        quality.run(config, version, check=cancelled)
    assert quality.list_runs(config['queue'], version) == []


def test_new_version_preserves_old_evidence(raw):
    config, version, file = raw
    first = quality.run(config, version)
    file.write_bytes(DAY.pack(20240102, 100, 120, 90, 110, 1000., 100, 0))
    new = ingest(file.parent, config['raw_root'])['version']
    second = quality.run(config, new)
    assert new != version and second['technical'] == 'PASS'
    assert second['standard_gate'] == 'BLOCKED'
    assert quality.get_report(config['queue'], first['run_id'])['technical'] == 'FAIL'


def test_repair_requires_all_original_rows_in_new_version(raw):
    config, version, file = raw
    first = quality.run(config, version)
    issue = next(i for i in first['issues'] if i['rule'] == 'DAY_OHLC')
    file.write_bytes(b''.join(DAY.pack(day, 100, 120, 90, 110, 1000., 100, 0)
                              for day in (20240102, 20240103, 20240104)))
    new = ingest(file.parent, config['raw_root'])['version']
    recheck = quality.run(config, new)
    event = quality.issue_event(config['queue'], first['run_id'], issue['id'], state='FIXED',
                                actor='operator', reason='new version checked',
                                recheck_run_id=recheck['run_id'], raw_root=config['raw_root'])
    assert quality.issue_history(config['queue'], first['run_id'], issue['id'])[0]['id'] == event['id']
    file.write_bytes(DAY.pack(20240102, 100, 120, 90, 110, 1000., 100, 0))
    shorter = quality.run(config, ingest(file.parent, config['raw_root'])['version'])
    with pytest.raises(ValueError, match='RECHECK_REQUIRED'):
        quality.issue_event(config['queue'], first['run_id'], issue['id'], state='FIXED',
                            actor='operator', reason='missing row',
                            recheck_run_id=shorter['run_id'], raw_root=config['raw_root'])
