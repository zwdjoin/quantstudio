"""Synthetic-only Level 2B adapter tests through the actual Center API."""
from pathlib import Path
import shutil
import sqlite3
import pytest

from pfrt.cloud_validation_center_partitions import (
    import_partitions_to_center,
    query_center_partition_group,
)
from pfrt.cloud_validation_partitions import generate_partition_package
from pfrt.cloud_validation_partitions_catalog import PartitionGroupCatalog
from pfrt.datasets.center import Center
from pfrt.cloud_validation_scale import build_payload


COMMIT = "b" * 40


def _ready_global_catalog(root: Path, group: dict) -> PartitionGroupCatalog:
    catalog = PartitionGroupCatalog(root / "group.sqlite")
    identifier = catalog.create_group(
        group["package_id"], group["global_version_id"], "center-adapter-test",
        group["expected_rows"], group["partition_count"], "a" * 64, "c" * 64,
        global_manifest={"schema_version": 2, "generator": "synthetic-only", "seed": 6},
    )
    token = catalog.claim(identifier, "test-worker", 60)
    for part in group["partitions"]:
        catalog.register_partition(
            identifier, token, partition_id=part["partition_id"], sequence=part["sequence"],
            row_count=part["row_count"], key_min=part["partition_id"], key_max=part["partition_id"],
            sha256=part["sha256"], byte_count=part["bytes"], schema_fingerprint="c" * 64,
            quality={"unit_status": group["global_unit_status"],
                     "pit_available_at_status": group["global_pit_status"]},
            object_path=part["path"],
            trade_date_min=part["trade_date_min"], trade_date_max=part["trade_date_max"],
        )
        catalog.validate_partition(identifier, token, part["partition_id"])
    catalog.advance(identifier, token, "PARTITIONS_VALIDATED")
    catalog.advance(identifier, token, "GLOBAL_VALIDATED")
    catalog.publish(identifier, token)
    return catalog


def test_partitions_import_query_idempotency_and_center_backup_restore(tmp_path):
    package = tmp_path / "package"
    generate_partition_package(package, expected_rows=17, partition_rows=8,
                               seed=6, source_commit=COMMIT)
    center_root = tmp_path / "isolated-center"
    center, group = import_partitions_to_center(package, center_root, request_prefix="adapter")
    assert group["expected_rows"] == 17
    assert group["partition_count"] == 3
    assert group["global_unit_status"] == "unknown"
    assert group["global_pit_status"] == "unknown"
    assert group["center_versions_are_individually_visible"] is True
    assert len(center.list_versions()) == 3

    # Repeating the same partition requests reuses the same Center versions.
    center2, group2 = import_partitions_to_center(package, center_root, request_prefix="adapter")
    assert [p["center_version_id"] for p in group2["partitions"]] == [p["center_version_id"] for p in group["partitions"]]
    assert len(center2.list_versions()) == 3

    catalog = PartitionGroupCatalog(tmp_path / "group.sqlite")
    with pytest.raises(ValueError, match="VERSION_NOT_PUBLISHED"):
        query_center_partition_group(center, catalog, group["global_version_id"], as_of="2025-01-01T00:00:00Z")
    catalog = _ready_global_catalog(tmp_path, group)
    published = catalog.published_manifest(group["global_version_id"])
    assert published["expected_rows"] == 17
    assert published["state"] == "PUBLISHED"
    assert [part["path"] for part in published["partitions"]] == [part["path"] for part in group["partitions"]]
    expected = query_center_partition_group(
        center, catalog, group["global_version_id"], as_of="2025-01-01T00:00:00Z", instruments=["INS_L2B_000000"],
        start="2020-01-02", end="2020-01-02", limit=100,
    )
    assert len(expected) == 1

    backup_root = tmp_path / "center-backup"
    center.backup(backup_root)
    restored = Center(backup_root)
    assert len(restored.list_versions()) == 3
    catalog_backup = tmp_path / "group-backup.sqlite"
    with sqlite3.connect(tmp_path / "group.sqlite") as source, sqlite3.connect(catalog_backup) as target:
        source.backup(target)
    restored_catalog = PartitionGroupCatalog(catalog_backup)
    actual = query_center_partition_group(
        restored, restored_catalog, group["global_version_id"], as_of="2025-01-01T00:00:00Z", instruments=["INS_L2B_000000"],
        start="2020-01-02", end="2020-01-02", limit=100,
    )
    assert actual == expected

    # Copy the group catalog through SQLite's backup API and verify manifest closure.
    assert restored_catalog.published_manifest(group["global_version_id"]) == catalog.published_manifest(group["global_version_id"])


def test_center_group_query_resolves_pit_revision_across_partitions(tmp_path):
    center = Center(tmp_path / "isolated-center")
    manifests = []
    for revision, available_at, request_id in (
        (1, "2020-01-02T07:01:00Z", "pit-r1"),
        (2, "2020-02-01T07:01:00Z", "pit-r2"),
    ):
        payload = build_payload(1, seed=12)
        payload["market_bar"][0]["revision"] = revision
        payload["market_bar"][0]["available_at"] = available_at
        close = 10 + revision
        payload["market_bar"][0].update({"open": f"{close - 1}.00", "high": f"{close + 1}.00",
                                         "low": f"{close - 2}.00", "close": f"{close}.00"})
        version = center.publish_request(payload, request_id)
        manifests.append(center.verify(version, strict=True))

    catalog = PartitionGroupCatalog(tmp_path / "pit-group.sqlite")
    group_id = catalog.create_group("pit-synthetic", "gv-pit-synthetic", "pit-group-request", 2, 2,
                                    "a" * 64, "c" * 64)
    token = catalog.claim(group_id, "worker", 60)
    for sequence, manifest in enumerate(manifests, 1):
        version = manifest["version"]
        file_entry = manifest["files"]["market_bar"]
        catalog.register_partition(
            group_id, token, partition_id=f"pit-{sequence}", sequence=sequence, row_count=1,
            key_min="INS_L2A_00000", key_max="INS_L2A_00000", sha256=file_entry["sha256"],
            byte_count=center.path(file_entry["path"]).stat().st_size, schema_fingerprint="c" * 64,
            object_path=file_entry["path"],
            trade_date_min="2020-01-02", trade_date_max="2020-01-02",
            quality={"unit_status": "unknown", "pit_available_at_status": "unknown"},
        )
        catalog.validate_partition(group_id, token, f"pit-{sequence}")
    catalog.advance(group_id, token, "PARTITIONS_VALIDATED")
    catalog.advance(group_id, token, "GLOBAL_VALIDATED")
    catalog.publish(group_id, token)

    old = query_center_partition_group(center, catalog, "gv-pit-synthetic", as_of="2020-01-15T00:00:00Z")
    latest = query_center_partition_group(center, catalog, "gv-pit-synthetic", as_of="2020-03-01T00:00:00Z")
    assert len(old) == len(latest) == 1
    assert old[0]["revision"] == 1
    assert latest[0]["revision"] == 2


def test_center_group_query_returns_bounded_global_pages(tmp_path):
    center = Center(tmp_path / "isolated-center")
    payload = build_payload(3, seed=19)
    version = center.publish_request(payload, "paged-center-version")
    manifest = center.verify(version, strict=True)
    entry = manifest["files"]["market_bar"]
    center_file = center.path(entry["path"])
    catalog = PartitionGroupCatalog(tmp_path / "paged-group.sqlite")
    group_id = catalog.create_group("paged-synthetic", "gv-paged-synthetic", "paged-request", 3, 1,
                                    "a" * 64, "c" * 64)
    token = catalog.claim(group_id, "worker", 60)
    catalog.register_partition(
        group_id, token, partition_id="paged-part", sequence=1, row_count=3,
        key_min="INS_L2A_00000", key_max="INS_L2A_00000", sha256=entry["sha256"],
        byte_count=center_file.stat().st_size, schema_fingerprint="c" * 64,
        object_path=entry["path"], trade_date_min=payload["calendar"][0],
        trade_date_max=payload["calendar"][-1],
        quality={"unit_status": "unknown", "pit_available_at_status": "unknown"},
    )
    catalog.validate_partition(group_id, token, "paged-part")
    catalog.advance(group_id, token, "PARTITIONS_VALIDATED")
    catalog.advance(group_id, token, "GLOBAL_VALIDATED")
    catalog.publish(group_id, token)

    kwargs = dict(as_of="2025-01-01T00:00:00Z", instruments=[payload["instruments"][0]], limit=1)
    first = query_center_partition_group(center, catalog, "gv-paged-synthetic", offset=0, **kwargs)
    second = query_center_partition_group(center, catalog, "gv-paged-synthetic", offset=1, **kwargs)
    full = query_center_partition_group(center, catalog, "gv-paged-synthetic", limit=3, **{k: v for k, v in kwargs.items() if k != "limit"})
    assert len(first) == len(second) == 1
    assert [*first, *second] == full[:2]

    mismatch_catalog = PartitionGroupCatalog(tmp_path / "mismatch-group.sqlite")
    mismatch_id = mismatch_catalog.create_group("mismatch-synthetic", "gv-mismatch-synthetic",
                                                "mismatch-request", 2, 1, "b" * 64, "c" * 64)
    mismatch_token = mismatch_catalog.claim(mismatch_id, "worker", 60)
    mismatch_catalog.register_partition(
        mismatch_id, mismatch_token, partition_id="mismatch-part", sequence=1, row_count=2,
        key_min="INS_L2A_00000", key_max="INS_L2A_00000", sha256=entry["sha256"],
        byte_count=center_file.stat().st_size, schema_fingerprint="c" * 64,
        object_path=entry["path"], trade_date_min=payload["calendar"][0],
        trade_date_max=payload["calendar"][-1], quality={"unit_status": "unknown"},
    )
    mismatch_catalog.validate_partition(mismatch_id, mismatch_token, "mismatch-part")
    mismatch_catalog.advance(mismatch_id, mismatch_token, "PARTITIONS_VALIDATED")
    mismatch_catalog.advance(mismatch_id, mismatch_token, "GLOBAL_VALIDATED")
    mismatch_catalog.publish(mismatch_id, mismatch_token)
    with pytest.raises(ValueError, match="CENTER_PARTITION_REFERENCE_MISMATCH"):
        query_center_partition_group(center, mismatch_catalog, "gv-mismatch-synthetic",
                                     as_of="2025-01-01T00:00:00Z")
