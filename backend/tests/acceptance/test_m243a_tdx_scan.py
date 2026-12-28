"""M2.4.3-A: isolated DAY discovery against immutable test Raw versions."""
from pathlib import Path
import tempfile

import pytest

from pfrt.datasets.day_store import ingest, manifest_at
from pfrt.datasets.tdx import DAY
from pfrt.datasets.tdx_scan import scan_tdx, public_scan


@pytest.fixture
def source():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        directory = root / 'source'
        directory.mkdir()
        yield directory, root / 'raw'


def record(day, close=110):
    return DAY.pack(day, 100, 130, 90, close, 1000., 100, 0)


def scan(source, raw, **kwargs):
    return scan_tdx(source, raw, authorize=kwargs.pop('authorize', lambda: None), **kwargs)


def test_new_empty_repeat_and_read_only(source):
    directory, raw = source
    assert scan(directory, raw)['status'] == 'NO_CHANGES'
    assert not raw.exists()
    file = directory / 'sh600000.day'
    file.write_bytes(record(20240102))
    first = scan(directory, raw)
    second = scan(directory, raw)
    assert first['plan_id'] == second['plan_id']
    assert first['counts'] == {'NEW': 1}
    assert first['files'][0]['action'] == 'IMPORT_CANDIDATE'
    assert not first['executable'] and not raw.exists()
    assert 'files' not in public_scan(first)
    assert file.read_bytes() == record(20240102)


def test_append_revision_deletion_and_versions(source):
    directory, raw = source
    file = directory / 'sh600000.day'
    file.write_bytes(record(20240102) + record(20240104))
    published = ingest(directory, raw)
    original = manifest_at(raw, published['version'])[1]
    assert scan(directory, raw)['counts'] == {'UNCHANGED': 1}
    file.write_bytes(record(20240102) + record(20240104) + record(20240105))
    item = scan(directory, raw)['files'][0]
    assert item['change'] == 'MODIFIED'
    assert item['comparison']['appended'] == 1
    file.write_bytes(record(20240102, 111) + record(20240103) + record(20240104))
    item = scan(directory, raw)['files'][0]
    assert item['change'] == 'HISTORICAL_REVISION'
    assert item['comparison'] == dict(revised=1, removed=0, inserted=1, appended=0)
    assert item['action'] == 'REVIEW'
    file.unlink()
    assert scan(directory, raw)['counts'] == {'MISSING': 1}
    assert manifest_at(raw, published['version'])[1] == original


def test_truncated_quality_and_ambiguous_discovery(source):
    directory, raw = source
    file = directory / 'sh600000.day'
    file.write_bytes(record(20240102))
    ingest(directory, raw)
    file.write_bytes(b'bad')
    item = scan(directory, raw)['files'][0]
    assert item['change'] == 'INVALID' and item['action'] == 'REVIEW'
    file.write_bytes(record(20240102) * 2)
    item = scan(directory, raw)['files'][0]
    assert item['quality'] == 'FLAGGED' and item['action'] == 'REVIEW'
    sub = directory / 'sh' / 'lday'
    sub.mkdir(parents=True)
    (sub / file.name).write_bytes(record(20240102))
    plan = scan(directory, raw)
    assert plan['files'][0]['reasons'] == ['DISCOVERY_INCOMPLETE']
    assert plan['status'] == 'REVIEW_REQUIRED'


def test_change_during_read_and_cancellation(source):
    directory, raw = source
    file = directory / 'sh600000.day'
    file.write_bytes(record(20240102))
    calls = 0
    def mutate():
        nonlocal calls
        calls += 1
        if calls == 2:
            file.write_bytes(record(20240102) + record(20240103))
    assert scan(directory, raw, check=mutate)['counts'] == {'UNSTABLE': 1}
    def stop():
        raise InterruptedError('STOP')
    with pytest.raises(InterruptedError):
        scan(directory, raw, check=stop)
    assert not raw.exists()


def test_authorization_revoked(source):
    directory, raw = source
    (directory / 'sh600000.day').write_bytes(record(20240102))
    calls = 0
    def authorize():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise PermissionError('REVOKED')
    with pytest.raises(PermissionError):
        scan(directory, raw, authorize=authorize)
    assert not raw.exists()


def test_same_size_and_mtime_still_detects_revision(source):
    import os
    directory, raw = source
    file = directory / 'sh600000.day'
    file.write_bytes(record(20240102))
    ingest(directory, raw)
    timestamp = file.stat().st_mtime_ns
    file.write_bytes(record(20240102, 112))
    os.utime(file, ns=(timestamp, timestamp))
    assert scan(directory, raw)['counts'] == {'HISTORICAL_REVISION': 1}


def test_interrupt_inside_file_aborts_entire_scan(source):
    directory, raw = source
    (directory / 'sh600000.day').write_bytes(record(20240102))
    calls = 0
    def interrupt():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise InterruptedError('STOP')
    with pytest.raises(InterruptedError):
        scan(directory, raw, check=interrupt)
    assert not raw.exists()
