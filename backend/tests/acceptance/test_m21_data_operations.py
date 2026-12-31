"""Generated DAY fixtures and test-only operator grants. No real data writes."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from pfrt.datasets.data_operations import (Operations, Scheduler, authorize, backup_authorize,
    inventory, make_worker, plan_incremental, private_config, public_plan)
from pfrt.datasets.tdx import DAY
from pfrt.datasets.day_store import manifest_at, sample


@pytest.fixture
def config(tmp_path):
    source=tmp_path/"source";source.mkdir()
    (source/"sh600000.day").write_bytes(DAY.pack(20240102,100,120,90,110,1000.,100,0))
    grant=tmp_path/"grant.json"
    grant.write_text(json.dumps(dict(source_root=str(source),authorization=dict(
        provider_id="tdx-local",license_id="synthetic-fixture-license",datasets=["tdx-raw-day"],
        verified=True,synthetic=False,evidence_sha256="a"*64,approved_by="test-operator",
        raw_retention_allowed=True))))
    grant.chmod(0o600)
    path=tmp_path/"operations.json"
    path.write_text(json.dumps(dict(source=str(source),raw_root=str(tmp_path/"raw"),
        queue=str(tmp_path/"queue.sqlite"),raw_grant=str(grant),
        backup_root=str(tmp_path/"backup"),restore_root=str(tmp_path/"restore"))))
    path.chmod(0o600)
    return private_config(path),path


def test_incremental_versions_revisions_and_noop(config):
    c,_=config;ops=Operations(c);worker=make_worker(c,ops.queue)
    def sync(key):
        task,_=ops.enqueue("OPS_SYNC",{},key)
        assert worker.run_once()==task["task_id"]
        return ops.queue.get(task["task_id"])
    first=sync("first")
    assert first["state"]=="succeeded",first
    assert first["result"]["verification"]=="PASS"
    v=first["result"]["version"]
    assert sync("again")["result"]["operation"]=="NO_CHANGE"
    file=c["source"]/"sh600000.day"
    file.write_bytes(DAY.pack(20240102,100,120,90,111,1000.,100,0)+
                     DAY.pack(20240103,110,130,100,120,1200.,110,0))
    p=public_plan(plan_incremental(c["source"],c["raw_root"]))
    assert (p["changed"],p["appended_rows"],p["revised_positions"])==(1,1,1)
    second=sync("second")
    assert second["state"]=="succeeded",second
    assert second["result"]["version"]!=v and second["result"]["verification"]=="PASS"
    assert manifest_at(c["raw_root"],v)[1]["summary"]["records"]==1
    assert sample(c["raw_root"],v,"sh600000")
    assert inventory(c["raw_root"])["datasets"][0]["versions"]==2
    file.unlink()
    failed=sync("removed")
    assert failed["state"]=="failed" and failed["error_code"]=="SOURCE_REQUIRES_REVIEW"


def test_schedule_restarts_and_deduplicates(config):
    c,_=config;ops=Operations(c)
    now=datetime(2025,1,1,0,0,tzinfo=timezone.utc)
    ops.scheduler.set_daily("16:30","Asia/Shanghai",now=now)
    due=datetime(2025,1,1,8,30,tzinfo=timezone.utc)
    other=Operations(c)
    ops.scheduler.tick(due);other.scheduler.tick(due)
    assert len(ops.queue.list())==2
    assert ops.scheduler.status(due)["schedules"][0]["due"]>due.isoformat()
    task=next(t for t in ops.queue.list() if t["kind"]=="OPS_SYNC")
    assert ops.control(task["task_id"],"pause")
    assert ops.control(task["task_id"],"resume")
    assert ops.control(task["task_id"],"cancel")


def test_private_config_revocation_and_backup_denied(config):
    c,path=config
    with pytest.raises(PermissionError,match="BACKUP_AUTHORIZATION"):
        backup_authorize(c)
    path.chmod(0o644)
    with pytest.raises(PermissionError):private_config(path)
    c["raw_grant"].chmod(0o644)
    with pytest.raises(PermissionError):authorize(c)


def test_cli_and_queue_control(config):
    c,path=config
    out=subprocess.run([sys.executable,"-m","pfrt.data_operations","--config",str(path),
                        "sync","--key","cli-request"],capture_output=True,text=True,check=True)
    task=json.loads(out.stdout)["task"]["task_id"]
    env=os.environ.copy();env["PFRT_TEST_DEBUG_WORKER_ERRORS"]="1"
    out=subprocess.run([sys.executable,"-m","pfrt.data_operations","--config",str(path),
                        "worker","--once"],capture_output=True,text=True,check=True,env=env)
    assert json.loads(out.stdout)["task_id"]==task
    completed=Operations(c).queue.get(task)
    if completed["state"]!="succeeded":
        pytest.fail(f"isolated CLI worker failed: task={completed!r}\\nstdout={out.stdout}\\nstderr={out.stderr}")


def test_quality_and_source_fence(config):
    from pfrt.datasets.day_store import ingest
    c,_=config
    with pytest.raises(ValueError,match="SOURCE_CHANGED"):
        ingest(c["source"],c["raw_root"],expected_source_fingerprint="0"*64)
    assert not inventory(c["raw_root"])["datasets"]
    ops=Operations(c);worker=make_worker(c,ops.queue)
    for kind,key in (("OPS_SYNC","sync"),("LOCAL_QUALITY","quality")):
        task,_=ops.enqueue(kind,{},key)
        assert worker.run_once()==task["task_id"]
        result=ops.queue.get(task["task_id"])
        assert result["state"]=="succeeded",result
    assert result["result"]["duplicate_keys"]==0
    assert result["result"]["pit_eligible"] is False


def test_backup_restore_existing_handlers(config,monkeypatch):
    # The generated fixture has no real backup authorization. Exercise copying only
    # in this isolated test after separately testing the production denial above.
    c,_=config;ops=Operations(c);worker=make_worker(c,ops.queue)
    # This test patches authorization in this interpreter. Spawned processes
    # intentionally do not inherit monkeypatches; process lifecycle is covered
    # separately by the M2.3 isolation tests.
    worker.isolate_handlers=False
    monkeypatch.setattr("pfrt.datasets.data_operations.backup_authorize",lambda c:None)
    for kind,key in (("OPS_SYNC","sync"),("LOCAL_BACKUP","backup")):
        task,_=ops.enqueue(kind,{},key)
        assert worker.run_once()==task["task_id"]
        result=ops.queue.get(task["task_id"])
        assert result["state"]=="succeeded",result
    backup_id=result["result"]["artifact_id"]
    task,_=ops.enqueue("LOCAL_RESTORE",{"backup_id":backup_id},"restore")
    assert worker.run_once()==task["task_id"]
    result=ops.queue.get(task["task_id"])
    assert result["state"]=="succeeded",result
    assert manifest_at(c["restore_root"]/task["task_id"])[1]["summary"]["version"]==manifest_at(c["raw_root"])[1]["summary"]["version"]


def test_gap_tasks_are_version_scoped_and_activation_keeps_history(config):
    c,_=config;ops=Operations(c);worker=make_worker(c,ops.queue)
    def run(kind,payload,key):
        task,_=ops.enqueue(kind,payload,key)
        assert worker.run_once()==task["task_id"]
        result=ops.queue.get(task["task_id"])
        assert result["state"]=="succeeded",result
        return result["result"]
    first=run("OPS_SYNC",{},"first")["version"]
    gaps=ops.recheck_gaps()["tasks"]
    assert len(gaps)==7 and all(g["status"]=="NOT VERIFIED" for g in gaps)
    (c["source"]/"sh600000.day").write_bytes(DAY.pack(20240102,100,120,90,112,1000.,100,0))
    second=run("OPS_SYNC",{},"second")["version"]
    assert ops.status()["evidence_gaps"]==[]
    run("LOCAL_ACTIVATE",{"version":first,"expected_active_version":second},"rollback")
    assert inventory(c["raw_root"])["version_page"]["active_version"]==first
    assert manifest_at(c["raw_root"],second)[1]["summary"]["version"]==second
    assert len(ops.status()["evidence_gaps"])==7


def test_revoked_grant_blocks_already_queued_sync(config):
    c,_=config;ops=Operations(c);worker=make_worker(c,ops.queue)
    task,_=ops.enqueue("OPS_SYNC",{},"queued")
    c["raw_grant"].chmod(0o644)
    worker.run_once()
    assert ops.queue.get(task["task_id"])["state"]=="failed"
    assert not inventory(c["raw_root"])["datasets"]


def test_published_task_replay_checks_raw_again(config):
    from contextlib import nullcontext
    from pfrt.market.execution import CancellationToken, ExecutionContext
    from pfrt.datasets.data_operations import SyncHandler
    c,_=config;ops=Operations(c);worker=make_worker(c,ops.queue)
    task,_=ops.enqueue("OPS_SYNC",{},"replay")
    worker.run_once()
    context=ExecutionContext(task["task_id"],"test",1,"test",CancellationToken(lambda:False),
        lambda:True,lambda v:True,nullcontext)
    result=SyncHandler(c).execute({},context)
    assert result.status=="succeeded" and result.value["operation"]=="REPLAY_VERIFIED"
    (c["source"]/"sh600000.day").write_bytes(DAY.pack(20240102,100,120,90,112,1000.,100,0))
    result=SyncHandler(c).execute({},context)
    assert result.status=="failed" and result.code=="RAW_POSTCHECK_FAILED"


def test_existing_unrelated_database_is_never_migrated(config):
    import sqlite3
    c,_=config
    with sqlite3.connect(c["queue"]) as db:
        db.execute("CREATE TABLE unrelated (id INTEGER PRIMARY KEY)")
    before=c["queue"].read_bytes()
    with pytest.raises(ValueError,match="OPERATIONS_QUEUE_NOT_DEDICATED"):
        Operations(c)
    assert c["queue"].read_bytes()==before


def test_shared_provider_switch_blocks_independent_operations(config):
    from pfrt.datasets.provider_management import ProviderManagement
    c, _ = config
    audit = c['queue'].with_name('provider-audit.sqlite')
    c = dict(c, provider_management_db=audit)
    manager = ProviderManagement(audit, tdx_source=c['source'])
    manager.register('tdx-local')
    authorize(c)
    manager.set_enabled('tdx-local', False)
    with pytest.raises(PermissionError):
        authorize(c)
    manager.set_enabled('tdx-local', True)
    authorize(c)
