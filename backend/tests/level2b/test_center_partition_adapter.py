"""Atomic Center global version lifecycle on isolated synthetic partitions."""
from pathlib import Path
import json
import pytest
import asyncio

from pfrt.cloud_validation_center_partitions import import_partitions_to_center, query_center_partition_group
from pfrt.cloud_validation_partitions import generate_partition_package
from pfrt.datasets.center import Center, Query

COMMIT = "b" * 40


def test_center_global_group_visibility_query_idempotency_backup_restore(tmp_path):
    package = tmp_path / "package"
    generate_partition_package(package, expected_rows=17, partition_rows=8, seed=6, source_commit=COMMIT)
    center_root = tmp_path / "isolated-center"
    center, group = import_partitions_to_center(package, center_root, request_prefix="atomic-group")
    global_version = group["global_version_id"]
    assert group["expected_rows"] == 17
    assert group["partition_count"] == 3
    assert group["global_quality"] == {"unit_status": "unknown", "pit_available_at_status": "unknown"}
    assert center.latest_version() == global_version
    assert [item["version"] for item in center.list_versions()] == [global_version]
    assert center.catalog_summary()["version_count"] == 1
    assert center.verify(global_version, strict=True)["expected_rows"] == 17

    for part in group["files"]["market_bar"]["partitions"]:
        with pytest.raises(ValueError, match="VERSION_NOT_VISIBLE"):
            center.verify(part["version_id"], strict=True)
        with pytest.raises(ValueError, match="VERSION_NOT_VISIBLE"):
            center.fetch(Query(version=part["version_id"], dataset="market_bar", as_of="2025-01-01T00:00:00Z"))

    rows = query_center_partition_group(
        center, global_version, as_of="2025-01-01T00:00:00Z",
        instruments=["INS_L2B_000000"], start="2020-01-02", end="2020-01-02", limit=10,
    )
    assert len(rows) == 1
    assert rows[0]["instrument_id"] == "INS_L2B_000000"

    # Lost acknowledgement retry returns the same version and doesn't expose children.
    center2, group2 = import_partitions_to_center(package, center_root, request_prefix="atomic-group")
    assert group2["global_version_id"] == global_version
    assert center2.latest_version() == global_version
    assert len(center2.list_versions()) == 1

    backup_root = tmp_path / "center-backup"
    center.backup(backup_root)
    restored = Center(backup_root)
    assert restored.latest_version() == global_version
    assert [item["version"] for item in restored.list_versions()] == [global_version]
    assert query_center_partition_group(
        restored, global_version, as_of="2025-01-01T00:00:00Z",
        instruments=["INS_L2B_000000"], start="2020-01-02", end="2020-01-02", limit=10,
    ) == rows

    empty = Center(tmp_path / "restore-target")
    assert empty.restore_missing(backup_root) == [global_version]
    assert empty.latest_version() == global_version
    assert query_center_partition_group(
        empty, global_version, as_of="2025-01-01T00:00:00Z",
        instruments=["INS_L2B_000000"], start="2020-01-02", end="2020-01-02", limit=10,
    ) == rows


def test_center_global_group_failure_is_invisible_and_rolls_back_active_version(tmp_path):
    from pfrt.cloud_validation_scale import build_payload
    center = Center(tmp_path / "isolated-center")
    old = center.publish_request(build_payload(2, seed=7), "old-single")
    root = tmp_path / "package"
    manifest = generate_partition_package(root, expected_rows=4, partition_rows=2, seed=8, source_commit=COMMIT)

    from pfrt.cloud_validation_center_partitions import _partition_payload
    def partition_items():
        for part in manifest["partitions"]:
            yield part["partition_id"], _partition_payload(root, part)

    seen = {}
    def observe_before_commit(c, proposed):
        reader = Center(c.root)
        seen["latest"] = reader.latest_version()
        seen["listed"] = [item["version"] for item in reader.list_versions()]
        with pytest.raises(ValueError, match="UNKNOWN_VERSION"):
            reader.verify(proposed)
        raise RuntimeError("INJECTED_PRECOMMIT_OBSERVER")

    with pytest.raises(RuntimeError, match="INJECTED_PRECOMMIT_OBSERVER"):
        center.publish_group_request(partition_items(), "failed-group", manifest["package_id"],
                                     global_quality={"unit_status":"unknown","pit_available_at_status":"unknown"},
                                     failpoint=observe_before_commit)
    assert seen == {"latest": old, "listed": [old]}
    assert center.latest_version() == old
    assert center.catalog_summary()["version_count"] == 1

    def partition_items_again():
        for part in manifest["partitions"]:
            yield part["partition_id"], _partition_payload(root, part)
    with pytest.raises(RuntimeError, match="INJECTED_AFTER_GROUP_COMMIT"):
        center.publish_group_request(partition_items_again(), "failed-group", manifest["package_id"],
                                     global_quality={"unit_status":"unknown","pit_available_at_status":"unknown"},
                                     failpoint="after_commit")
    committed = center.request_status("failed-group")["version"]
    assert committed == center.latest_version()
    assert len(center.list_versions()) == 2
    assert center.publish_group_request([], "failed-group", manifest["package_id"],
                                        global_quality={"unit_status":"unknown","pit_available_at_status":"unknown"}) == committed
    assert center.rollback(old) == old
    assert center.latest_version() == old
    assert center.verify(committed)["expected_rows"] == 4


def test_partition_local_calendars_keep_global_master_identity_stable(tmp_path):
    package = tmp_path / "package"
    generate_partition_package(package, expected_rows=10_000, partition_rows=5_000,
                               seed=21, source_commit=COMMIT)
    center, group = import_partitions_to_center(package, tmp_path / "center", request_prefix="stable-master")
    assert group["expected_rows"] == 10_000
    assert group["partition_count"] == 2
    assert len(group["master"]) == 5_000
    assert len({row["instrument_id"] for row in group["master"]}) == 5_000
    assert center.latest_version() == group["global_version_id"]


def test_center_global_fetch_resolves_pit_revisions_across_partition_files(tmp_path):
    from pfrt.cloud_validation_scale import build_payload
    center = Center(tmp_path / "isolated-center")
    old = build_payload(1, seed=10)
    new = build_payload(1, seed=10)
    old["market_bar"][0]["available_at"] = "2020-01-02T07:01:00Z"
    old["market_bar"][0]["revision"] = 1
    new["market_bar"][0]["available_at"] = "2020-02-01T07:01:00Z"
    new["market_bar"][0]["revision"] = 2
    new["market_bar"][0].update({"open":"11.00","high":"13.00","low":"10.00","close":"12.00"})
    metrics = {}
    version = center.publish_group_request(
        [("revision-1", old), ("revision-2", new)], "pit-group",
        "e" * 24, global_quality={"unit_status":"unknown","pit_available_at_status":"unknown"}, metrics=metrics,
    )
    assert set(metrics) == {"partition_write_seconds", "global_dedup_seconds", "catalog_publish_seconds"}
    assert all(value >= 0 for value in metrics.values())
    before = center.fetch(Query(version=version,dataset="market_bar",as_of="2020-01-15T00:00:00Z",limit=10))
    after = center.fetch(Query(version=version,dataset="market_bar",as_of="2020-03-01T00:00:00Z",limit=10))
    assert len(before) == len(after) == 1
    assert before[0]["revision"] == 1
    assert after[0]["revision"] == 2
    assert after[0]["close"] == "12.00"


def test_market_http_versions_catalog_and_bars_resolve_global_version(tmp_path):
    from urllib.parse import urlsplit
    from pfrt.market.api import create_market_app, NATIVE
    package = tmp_path / "package"
    generate_partition_package(package, expected_rows=17, partition_rows=8, seed=11, source_commit=COMMIT)
    center, group = import_partitions_to_center(package, tmp_path / "center", request_prefix="http-group")
    token = "http-native-" + "t" * 40
    app = create_market_app(tmp_path / "center", group["global_version_id"], tmp_path / "prefs.sqlite", token, "web-code-" + "w" * 40)

    async def request(path, body=None):
        url = urlsplit(path)
        headers = [(b"host", b"127.0.0.1:8785"), (b"origin", NATIVE.encode()),
                   (b"content-type", b"application/json"), (b"authorization", ("Bearer " + token).encode())]
        raw = json.dumps(body).encode() if body is not None else b""
        events = [dict(type="http.request", body=raw, more_body=False)]
        sent = []
        async def receive(): return events.pop(0) if events else dict(type="http.disconnect")
        async def send(event): sent.append(event)
        await app(dict(type="http", asgi={"version":"3.0"}, http_version="1.1", scheme="http",
                       method="POST" if body is not None else "GET", path=url.path, raw_path=url.path.encode(),
                       query_string=url.query.encode(), headers=headers, client=("127.0.0.1",1234),
                       server=("127.0.0.1",8785)), receive, send)
        start = next(item for item in sent if item["type"] == "http.response.start")
        raw_result = b"".join(item.get("body", b"") for item in sent if item["type"] == "http.response.body")
        return start["status"], json.loads(raw_result) if raw_result else None

    async def check():
        status, versions = await request("/api/v1/versions?limit=10")
        assert status == 200 and versions["returned_count"] == 1
        assert versions["versions"][0]["version"] == group["global_version_id"]
        status, catalog = await request("/api/v1/catalog")
        assert status == 200 and len(catalog["versions"]) == 1
        assert catalog["versions"][0]["rows"] == 17
        status, bars = await request("/api/v1/bars", {"version":group["global_version_id"],
            "instrument_id":"INS_L2B_000000", "start":"2020-01-02", "end":"2020-01-02",
            "as_of":"2025-01-01T00:00:00Z"})
        assert status == 200 and bars["returned_count"] == 1
        assert bars["version"] == group["global_version_id"]
        await app.router.shutdown()
    asyncio.run(check())


def test_group_reservation_serializes_workers_and_fences_expired_owner(tmp_path):
    from threading import Event, Thread
    from pfrt.cloud_validation_scale import build_payload
    center = Center(tmp_path / "concurrent-center")
    package = "f" * 24
    payloads = [("p1", build_payload(1, seed=71))]
    entered, release = Event(), Event()
    result, errors = {}, []

    def slow_items():
        entered.set()
        yield from payloads
        release.wait(timeout=10)

    def first_worker():
        try:
            result["first"] = center.publish_group_request(slow_items(), "worker-a", package)
        except BaseException as exc:
            errors.append(exc)

    thread = Thread(target=first_worker)
    thread.start()
    assert entered.wait(timeout=5)
    other_center = Center(center.root)
    # Same request and a different request for this package both serialize.
    with pytest.raises(ValueError, match="GROUP_RESERVATION_BUSY"):
        other_center.publish_group_request(iter(payloads), "worker-a", package)
    with pytest.raises(ValueError, match="GROUP_RESERVATION_BUSY"):
        other_center.publish_group_request(iter(payloads), "worker-b", package)

    # Expire worker A's durable lease, then allow B to acquire a larger fence.
    with center.db() as db:
        db.execute("update center_group_reservations set lease_until=0 where package_id=?", (package,))
    token_b = other_center._reserve_group("worker-b", package)
    assert token_b is not None
    # Simulate worker B finishing first through a fresh public call is blocked by
    # its own live reservation; manually discard only this reservation and let
    # the wrapper reserve a later token for the same request.
    other_center._release_group("worker-b", package, token_b)
    result["second"] = other_center.publish_group_request(iter(payloads), "worker-b", package)
    release.set()
    thread.join(timeout=15)
    assert not thread.is_alive()
    assert errors and str(errors[0]) == "STALE_FENCING_TOKEN"
    assert result["second"] == center.latest_version()
    assert center.latest_version() == result["second"]
    assert len(center.list_versions()) == 1


def test_group_lease_heartbeat_keeps_slow_live_publisher_owned(tmp_path):
    import time
    from pfrt.cloud_validation_scale import build_payload

    center = Center(tmp_path / "heartbeat-center", group_reservation_lease_seconds=0.3,
                    group_reservation_heartbeat_seconds=0.05)

    def slow_payloads():
        yield "p1", build_payload(1, seed=711)
        time.sleep(0.65)

    version = center.publish_group_request(slow_payloads(), "heartbeat-worker", "e" * 24)
    assert center.latest_version() == version
    with center.db() as db:
        assert db.execute("select count(*) from center_group_reservations").fetchone()[0] == 0


def test_recover_keeps_unexpired_group_reservations(tmp_path):
    center = Center(tmp_path / "active-lease-center", group_reservation_lease_seconds=5,
                    group_reservation_heartbeat_seconds=1)
    token = center._reserve_group("active-worker", "c" * 24)
    state = center.recover()
    assert state["expired_group_reservations"] == 0
    assert state["active_group_reservations"] == 1
    center._release_group("active-worker", "c" * 24, token)


def test_process_crash_before_group_commit_recovers_after_expiry(tmp_path):
    import os
    import subprocess
    import sys
    import time

    root = tmp_path / "crash-center"
    package = "d" * 24
    request = "crash-worker"
    child_code = r"""
import os, sys
from pfrt.datasets.center import Center
from pfrt.cloud_validation_scale import build_payload
center = Center(sys.argv[1], group_reservation_lease_seconds=0.35,
                group_reservation_heartbeat_seconds=0.05)
def crash_before_sqlite_commit(_center, _version):
    os._exit(73)
center.publish_group_request([('p1', build_payload(1, seed=712))],
                             'crash-worker', 'dddddddddddddddddddddddd',
                             failpoint=crash_before_sqlite_commit)
"""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2] / "src")
    process = subprocess.run([sys.executable, "-c", child_code, str(root)], env=env,
                             capture_output=True, text=True, timeout=30)
    assert process.returncode == 73, process.stderr

    # A new Center instance observes SQLite's rolled-back transaction and the
    # durable reservation left by the killed process.
    restarted = Center(root, group_reservation_lease_seconds=0.35,
                       group_reservation_heartbeat_seconds=0.05)
    with restarted.db() as db:
        assert db.execute("select count(*) from visible_versions").fetchone()[0] == 0
        token, lease_until = db.execute(
            "select token,lease_until from center_group_reservations where package_id=?", (package,)
        ).fetchone()
    while time.time() < lease_until:
        time.sleep(min(0.02, max(0.0, lease_until-time.time())))

    state = restarted.recover()
    assert state["expired_group_reservations"] == 1
    assert state["active_group_reservations"] == 0
    assert len(state["orphans"]) == 1
    with restarted.db() as db:
        assert db.execute("select count(*) from center_groups").fetchone()[0] == 0
        assert db.execute("select count(*) from center_group_members").fetchone()[0] == 0
        assert db.execute("select count(*) from refs").fetchone()[0] == 0
    # Simulate the dead worker resuming with its captured token: it cannot
    # publish after recovery has released the expired reservation.
    from pfrt.cloud_validation_scale import build_payload
    with pytest.raises(ValueError, match="STALE_FENCING_TOKEN"):
        restarted._publish_group_reserved([("p1", build_payload(1, seed=712))], request,
                                          package, token=token)

    retry = Center(root, group_reservation_lease_seconds=0.35,
                   group_reservation_heartbeat_seconds=0.05)
    version = retry.publish_group_request([("p1", build_payload(1, seed=712))], request, package)
    assert retry.latest_version() == version
    assert len(retry.list_versions()) == 1
    with retry.db() as db:
        assert db.execute("select count(*) from center_group_members").fetchone()[0] == 1
        assert db.execute("select count(*) from visible_versions where version=?", (version,)).fetchone()[0] == 1
        assert db.execute("select count(*) from center_group_reservations").fetchone()[0] == 0


def test_different_group_publishers_on_one_center_keep_request_lineage(tmp_path):
    from threading import Barrier, Thread
    import time
    from pfrt.cloud_validation_scale import build_payload

    center = Center(tmp_path / "shared-center")
    original_metadata = center.metadata

    def delayed_metadata(payload):
        # Widen the request-context interleaving window. Without the
        # per-instance publication lock both workers can read one another's
        # self.request/self.request_hash values here.
        time.sleep(0.02)
        return original_metadata(payload)

    center.metadata = delayed_metadata
    start = Barrier(2)
    results, errors = {}, []

    def worker(name, package, seed):
        try:
            start.wait(timeout=5)
            version = center.publish_group_request(
                [("part", build_payload(1, seed=seed))], name, package,
                global_quality={"unit_status":"unknown", "pit_available_at_status":"unknown"},
            )
            results[name] = version
        except BaseException as error:
            errors.append(error)

    threads = [
        Thread(target=worker, args=("request-a", "a" * 24, 901)),
        Thread(target=worker, args=("request-b", "b" * 24, 902)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    assert all(not thread.is_alive() for thread in threads)
    assert not errors
    assert set(results) == {"request-a", "request-b"}
    for request_id, version in results.items():
        manifest = center.verify(version, strict=True)
        assert manifest["request_id"] == request_id
        part = manifest["files"]["market_bar"]["partitions"][0]
        child = center.manifest(part["version_id"], _group_child=True)
        assert child["request_id"] == f"{request_id}_00001"


def test_market_snapshot_refreshes_across_center_instances_and_standalone_publish(tmp_path):
    from pfrt.cloud_validation_scale import build_payload
    from pfrt.market.api import create_market_app, NATIVE
    from urllib.parse import urlsplit
    root = tmp_path / "shared-center"
    first = Center(root)
    initial = first.publish_request(build_payload(1, seed=81), "standalone-a")
    app = create_market_app(root, initial, tmp_path / "prefs.sqlite", "native-" + "a" * 40, "web-" + "b" * 40)
    token = "native-" + "a" * 40

    async def request():
        path = "/api/v1/bars"
        headers = [(b"host", b"127.0.0.1:8785"), (b"origin", NATIVE.encode()),
                   (b"content-type", b"application/json"), (b"authorization", ("Bearer " + token).encode())]
        body = json.dumps({"instrument_id":"INS_L2A_00000", "start":"2020-01-02", "end":"2020-01-02",
                           "as_of":"2025-01-01T00:00:00Z"}).encode()
        events = [dict(type="http.request", body=body, more_body=False)]; sent=[]
        async def receive(): return events.pop(0) if events else dict(type="http.disconnect")
        async def send(event): sent.append(event)
        await app(dict(type="http",asgi={"version":"3.0"},http_version="1.1",scheme="http",method="POST",
                       path=path,raw_path=path.encode(),query_string=b"",headers=headers,client=("127.0.0.1",1234),
                       server=("127.0.0.1",8785)),receive,send)
        start=next(e for e in sent if e["type"]=="http.response.start")
        return start["status"], json.loads(b"".join(e.get("body",b"") for e in sent if e["type"]=="http.response.body"))

    async def scenario():
        status, before = await request()
        assert status == 200
        second_center = Center(root)
        new = second_center.publish_request(build_payload(1, seed=81), "standalone-b")
        assert new != initial and second_center.latest_version() == new
        status, after = await request()
        assert status == 200
        assert before["version"] == initial
        assert after["version"] == new
        assert second_center.rollback(initial) == initial
        status, rolled_back = await request()
        assert status == 200 and rolled_back["version"] == initial
        await app.router.shutdown()
    asyncio.run(scenario())
