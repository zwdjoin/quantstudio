"""M2.4.3 B/C: isolated queue, source and Raw publication tests."""
import json
from pathlib import Path
import tempfile

import pytest

from pfrt.datasets.data_operations import Operations, make_worker, private_config
from pfrt.datasets.day_store import manifest_at, ingest
from pfrt.datasets.scan_plans import ScanPlans
from pfrt.datasets.tdx import DAY


@pytest.fixture
def setup():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        source = root / 'source'
        source.mkdir()
        grant = root / 'grant.json'
        grant.write_text(json.dumps(dict(source_root=str(source), authorization=dict(
            provider_id='tdx-local', license_id='test-license', datasets=['tdx-raw-day'],
            verified=True, synthetic=False, evidence_sha256='a'*64, approved_by='test-operator',
            raw_retention_allowed=True))))
        grant.chmod(0o600)
        cfg = root / 'config.json'
        cfg.write_text(json.dumps(dict(source=str(source), raw_root=str(root/'raw'),
            queue=str(root/'queue.sqlite'), raw_grant=str(grant))))
        cfg.chmod(0o600)
        config = private_config(cfg)
        ops = Operations(config)
        yield config, ops, ScanPlans(ops.queue)


def row(date, close=110):
    return DAY.pack(date, 100, 130, 90, close, 1000., 100, 0)


def run(ops, config, kind, payload, key):
    task, created = ops.enqueue(kind, payload, key)
    assert created
    assert make_worker(config, ops.queue).run_once() == task['task_id']
    return ops.queue.get(task['task_id'])


def scan(ops, config, key):
    task = run(ops, config, 'OPS_SCAN', {}, key)
    assert task['state'] == 'succeeded', task
    return task['result']['plan_id']


def execute(ops, config, ident, historical=False):
    return run(ops, config, 'OPS_PLAN_EXECUTE',
               dict(plan_id=ident, allow_historical=historical), 'plan-'+ident)


def test_scan_execute_replay_and_historical_confirmation(setup):
    c, ops, plans = setup
    file = c['source']/'sh600000.day'
    file.write_bytes(row(20240102))
    ident = scan(ops, c, 'scan-one')
    assert scan(ops, c, 'scan-two') == ident
    assert plans.get(ident, limit=1)['total'] == 1
    first = execute(ops, c, ident)
    assert first['state'] == 'succeeded', first
    version = first['result']['version']
    task, created = ops.enqueue('OPS_PLAN_EXECUTE', dict(plan_id=ident, allow_historical=False), 'plan-'+ident)
    assert not created and task['task_id'] == first['task_id']
    assert not plans.cancel(ident, raw_root=c["raw_root"])
    file.write_bytes(row(20240102, 112) + row(20240103))
    revision = scan(ops, c, 'scan-revision')
    with pytest.raises(PermissionError):
        ops.enqueue('OPS_PLAN_EXECUTE', dict(plan_id=revision, allow_historical=False), 'plan-'+revision)
    second = execute(ops, c, revision, historical=True)
    assert second['state'] == 'succeeded', second
    assert second['result']['version'] != version
    assert manifest_at(c['raw_root'], version)[1]['summary']['records'] == 1


def test_changed_source_and_baseline_are_rejected(setup):
    c, ops, plans = setup
    file = c['source']/'sh600000.day'
    file.write_bytes(row(20240102))
    ident = scan(ops, c, 'scan')
    file.write_bytes(row(20240103))
    task = execute(ops, c, ident)
    assert task['state'] == 'failed' and task['error_code'] == 'PLAN_STALE', task
    assert not (c['raw_root']/'tdx-raw').exists()
    ident = scan(ops, c, 'scan-new')
    ingest(c['source'], c['raw_root'])
    task = execute(ops, c, ident)
    assert task['state'] == 'failed' and task['error_code'] == 'PLAN_STALE', task


def test_cancel_and_revoke_before_execution(setup):
    c, ops, plans = setup
    (c['source']/'sh600000.day').write_bytes(row(20240102))
    ident = scan(ops, c, 'scan')
    task, _ = ops.enqueue('OPS_PLAN_EXECUTE', dict(plan_id=ident, allow_historical=False), 'plan-'+ident)
    assert plans.cancel(ident, raw_root=c["raw_root"])
    assert ops.queue.get(task['task_id'])['state'] == 'cancelled'
    with pytest.raises(PermissionError):
        plans.execution_spec(ident, False)
    other = scan(ops, c, 'rescan')
    task, _ = ops.enqueue('OPS_PLAN_EXECUTE', dict(plan_id=other, allow_historical=False), 'plan-'+other)
    grant = c['raw_grant']
    value = json.loads(grant.read_text())
    value['authorization']['verified'] = False
    grant.write_text(json.dumps(value))
    make_worker(c, ops.queue).run_once()
    assert ops.queue.get(task['task_id'])['state'] == 'failed'
    assert not (c['raw_root']/'tdx-raw').exists()


def test_invalid_and_missing_cannot_execute(setup):
    c, ops, plans = setup
    file = c['source']/'sh600000.day'
    file.write_bytes(row(20240102))
    ingest(c['source'], c['raw_root'])
    file.unlink()
    ident = scan(ops, c, 'missing')
    with pytest.raises(PermissionError):
        plans.execution_spec(ident, True)
    file.write_bytes(b'truncated')
    ident = scan(ops, c, 'invalid')
    with pytest.raises(PermissionError):
        plans.execution_spec(ident, True)


def test_expired_worker_lease_and_published_replay(setup):
    from contextlib import nullcontext, closing
    from pfrt.datasets.scan_plans import PlannedSyncHandler
    from pfrt.market.execution import CancellationToken, ExecutionContext
    c, ops, plans = setup
    (c['source']/'sh600000.day').write_bytes(row(20240102))
    ident = scan(ops, c, 'scan')
    task, _ = ops.enqueue('OPS_PLAN_EXECUTE', dict(plan_id=ident, allow_historical=False), 'plan-'+ident)
    assert ops.queue.claim()['task_id'] == task['task_id']
    with closing(ops.queue._db()) as db:
        db.execute("UPDATE tasks SET lease_until='2000-01-01T00:00:00.000000Z' WHERE task_id=?",
                   (task['task_id'],))
        db.commit()
    make_worker(c, ops.queue).run_once()
    assert ops.queue.get(task['task_id'])['state'] == 'succeeded'
    context = ExecutionContext(task['task_id'], 'replay', 1, 'test', CancellationToken(lambda:False),
        lambda:True, lambda value:True, nullcontext)
    replay = PlannedSyncHandler(c).execute(dict(plan_id=ident, allow_historical=False), context)
    assert replay.status == 'succeeded' and replay.value['operation'] == 'REPLAY_VERIFIED'


def test_store_rejects_changed_base_and_source_without_publication(setup):
    c, ops, plans = setup
    file = c['source']/'sh600000.day'
    file.write_bytes(row(20240102))
    first = ingest(c['source'], c['raw_root'])
    file.write_bytes(row(20240102) + row(20240103))
    with pytest.raises(ValueError, match='PLAN_BASE_CHANGED'):
        ingest(c['source'], c['raw_root'], expected_active_version=None)
    with pytest.raises(ValueError, match='SOURCE_CHANGED'):
        ingest(c['source'], c['raw_root'], expected_active_version=first['version'],
               expected_source_fingerprint='0'*64)
    assert manifest_at(c['raw_root'])[1]['summary']['version'] == first['version']


def test_authenticated_plan_api(setup):
    import asyncio
    import sys
    from urllib.parse import urlsplit
    from pfrt.datasets.center import Center
    from pfrt.market.api import create_market_app
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'fixtures/financial_golden'))
    from center_fixture import fixture
    c, ops, plans = setup
    (c['source']/'sh600000.day').write_bytes(row(20240102))
    root = c['queue'].parent
    version = Center(root/'center').publish_request(fixture(), 'fixture')
    token, code = 'n'*40, 'w'*40
    app = create_market_app(root/'center', version, root/'prefs.sqlite', token, code,
                            operations_config=root/'config.json')
    async def request(path, body=None, authenticated=True):
        url = urlsplit(path)
        headers = [(b'host',b'127.0.0.1:8785'), (b'origin',b'tauri://localhost'),
                   (b'content-type',b'application/json')]
        if authenticated:
            headers.append((b'authorization', ('Bearer '+token).encode()))
        events = [dict(type='http.request', body=json.dumps(body).encode() if body is not None else b'',
                       more_body=False)]
        sent = []
        async def receive():
            return events.pop(0) if events else dict(type='http.disconnect')
        async def send(event):
            sent.append(event)
        await app(dict(type='http', asgi={'version':'3.0'}, http_version='1.1', scheme='http',
            method='POST' if body is not None else 'GET', path=url.path, raw_path=url.path.encode(),
            query_string=url.query.encode(), headers=headers, client=('127.0.0.1',1234),
            server=('127.0.0.1',8785)), receive, send)
        status = next(e['status'] for e in sent if e['type']=='http.response.start')
        data = b''.join(e.get('body',b'') for e in sent if e['type']=='http.response.body')
        return status, json.loads(data)
    async def exercise():
        base = '/api/v1/data-operations'
        assert (await request(base, authenticated=False))[0] == 401
        status, task = await request(base+'/tasks', dict(kind='OPS_SCAN', payload={}, key='api-scan'))
        assert status == 200
        make_worker(c, ops.queue).run_once()
        ident = ops.queue.get(task['task_id'])['result']['plan_id']
        status, plan = await request(base+'/plans/'+ident+'?limit=1')
        assert status == 200 and plan['total'] == 1
        status, submitted = await request(base+'/plans/'+ident+'/execute', {})
        assert status == 200 and submitted['created']
        status, cancelled = await request(base+'/plans/'+ident+'/cancel', {})
        assert status == 200 and cancelled['cancelled']
        assert ops.queue.get(submitted['task_id'])['state'] == 'cancelled'
        status, sync = await request(base+'/tasks', dict(kind='OPS_SYNC', payload={}, key='api-sync'))
        assert status == 200
        make_worker(c, ops.queue).run_once()
        result = ops.queue.get(sync['task_id'])['result']
        run_id = result['quality_run']
        assert (await request(base+'/quality/runs/'+run_id, authenticated=False))[0] == 401
        status, report = await request(base+'/quality/runs/'+run_id)
        assert status == 200 and report['standard_gate'] == 'BLOCKED'
        status, issues = await request(base+'/quality/runs/'+run_id+'/issues?limit=1')
        assert status == 200 and issues['total'] >= 0
        status, rules = await request(base+'/quality/rules')
        assert status == 200 and any(r['id'] == 'DAY_OHLC' for r in rules)
        status, runs = await request(base+'/quality/runs?version='+result['version'])
        assert status == 200 and runs
        await app.router.shutdown()
    asyncio.run(exercise())


def test_failed_publication_preserves_active_version_and_can_replay(setup):
    from contextlib import contextmanager, nullcontext
    from pfrt.datasets.scan_plans import PlannedSyncHandler
    from pfrt.market.execution import CancellationToken, ExecutionContext
    c, ops, plans = setup
    file = c['source']/'sh600000.day'
    file.write_bytes(row(20240102))
    first = ingest(c['source'], c['raw_root'])
    file.write_bytes(row(20240102) + row(20240103))
    ident = scan(ops, c, 'scan')
    @contextmanager
    def fail_commit():
        raise RuntimeError('INJECTED_COMMIT_FAILURE')
        yield
    def context(guard, execution):
        return ExecutionContext('test-task', execution, 1, 'test',
            CancellationToken(lambda:False), lambda:True, lambda value:True, guard)
    request = dict(plan_id=ident, allow_historical=False)
    with pytest.raises(RuntimeError, match='INJECTED_COMMIT_FAILURE'):
        PlannedSyncHandler(c).execute(request, context(fail_commit, "attempt-one"))
    assert manifest_at(c['raw_root'])[1]['summary']['version'] == first['version']
    result = PlannedSyncHandler(c).execute(request, context(nullcontext, "attempt-two"))
    assert result.status == 'succeeded', result
    assert manifest_at(c['raw_root'], first['version'])[1]['summary']['records'] == 1


def test_source_change_between_plan_check_and_store_is_rejected(setup, monkeypatch):
    from contextlib import nullcontext
    from pfrt.datasets.scan_plans import PlannedSyncHandler
    from pfrt.datasets.update_handler import LocalDayUpdateHandler
    from pfrt.market.execution import CancellationToken, ExecutionContext
    c, ops, plans = setup
    file = c['source']/'sh600000.day'
    file.write_bytes(row(20240102))
    first = ingest(c['source'], c['raw_root'])
    file.write_bytes(row(20240102) + row(20240103))
    ident = scan(ops, c, 'scan')
    original = LocalDayUpdateHandler.execute
    def change_then_execute(handler, request, context):
        file.write_bytes(row(20240102) + row(20240104))
        return original(handler, request, context)
    monkeypatch.setattr(LocalDayUpdateHandler, 'execute', change_then_execute)
    context = ExecutionContext('test-task', 'test-execution', 1, 'test',
        CancellationToken(lambda:False), lambda:True, lambda value:True, nullcontext)
    result = PlannedSyncHandler(c).execute(dict(plan_id=ident, allow_historical=False), context)
    assert result.status == 'failed' and result.code == 'PLAN_STALE'
    assert manifest_at(c['raw_root'])[1]['summary']['version'] == first['version']


def test_cancel_cannot_hide_raw_publication_after_queue_crash(setup):
    from contextlib import nullcontext
    from pfrt.datasets.scan_plans import PlannedSyncHandler
    from pfrt.market.execution import CancellationToken, ExecutionContext
    c, ops, plans = setup
    (c['source']/'sh600000.day').write_bytes(row(20240102))
    ident = scan(ops, c, 'scan')
    task, _ = ops.enqueue('OPS_PLAN_EXECUTE', dict(plan_id=ident, allow_historical=False), 'plan-'+ident)
    ops.queue.claim()
    # Simulate the Raw commit succeeding before the queue records completion.
    context = ExecutionContext(task['task_id'], 'crash-attempt', 1, 'test',
        CancellationToken(lambda:False), lambda:True, lambda value:True, nullcontext)
    result = PlannedSyncHandler(c).execute(dict(plan_id=ident, allow_historical=False), context)
    assert result.status == 'succeeded'
    assert not plans.cancel(ident, raw_root=c['raw_root'])


def test_source_switch_blocks_queued_and_direct_scan(setup):
    import os
    import subprocess
    import sys
    c, ops, plans = setup
    (c['source']/'sh600000.day').write_bytes(row(20240102))
    task, _ = ops.enqueue('OPS_SCAN', {}, 'scan-disabled')
    ops.queue.update_source_settings('disabled', False)
    make_worker(c, ops.queue).run_once()
    assert ops.queue.get(task['task_id'])['state'] == 'failed'
    result = subprocess.run([sys.executable, '-m', 'pfrt.data_operations', '--config',
        str(c['queue'].parent/'config.json'), 'scan'], capture_output=True, text=True,
        env=os.environ.copy())
    assert result.returncode != 0 and 'SOURCE_DISABLED' in result.stderr


def test_daily_scan_only_schedule_deduplicates_and_never_publishes(setup):
    from datetime import datetime, timezone
    c, ops, plans = setup
    (c['source']/'sh600000.day').write_bytes(row(20240102))
    now = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    due = datetime(2025, 1, 1, 8, 30, tzinfo=timezone.utc)
    ops.scheduler.set_daily('16:30', 'Asia/Shanghai', now=now, scan_only=True)
    ops.scheduler.tick(due)
    Operations(c).scheduler.tick(due)
    tasks = ops.queue.list()
    assert len(tasks) == 1 and tasks[0]['kind'] == 'OPS_SCAN'
    make_worker(c, ops.queue).run_once()
    assert ops.queue.get(tasks[0]['task_id'])['state'] == 'succeeded'
    assert not (c['raw_root']/'tdx-raw').exists()


def test_schedule_change_before_enqueue_drops_stale_tick(setup, monkeypatch):
    from datetime import datetime, timezone
    c, ops, plans = setup
    now = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    due = datetime(2025, 1, 1, 8, 30, tzinfo=timezone.utc)
    ops.scheduler.set_daily('16:30', 'Asia/Shanghai', now=now)
    enqueue = ops.queue.enqueue
    def switch_before_enqueue(*args, **kwargs):
        ops.scheduler.set_daily('16:30', 'Asia/Shanghai', now=now, scan_only=True)
        return enqueue(*args, **kwargs)
    monkeypatch.setattr(ops.queue, 'enqueue', switch_before_enqueue)
    ops.scheduler.tick(due)
    assert not ops.queue.list()
