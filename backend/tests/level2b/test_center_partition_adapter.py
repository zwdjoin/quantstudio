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
            sha256=part["sha256"], byte_count=1, schema_fingerprint="c" * 64,
            quality={"unit_status": group["global_unit_status"],
                     "pit_available_at_status": group["global_pit_status"]},
            object_path=part["path"],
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

    with pytest.raises(ValueError, match="GLOBAL_VERSION_NOT_PUBLISHED"):
        query_center_partition_group(center, group, as_of="2025-01-01T00:00:00Z")
    catalog = _ready_global_catalog(tmp_path, group)
    published = catalog.published_manifest(group["global_version_id"])
    assert published["expected_rows"] == 17
    assert published["state"] == "PUBLISHED"
    assert [part["path"] for part in published["partitions"]] == [part["path"] for part in group["partitions"]]
    expected = query_center_partition_group(
        center, published, as_of="2025-01-01T00:00:00Z", instruments=["INS_L2B_000000"],
        start="2020-01-02", end="2020-01-02", limit=100,
    )
    assert len(expected) == 1

    backup_root = tmp_path / "center-backup"
    center.backup(backup_root)
    restored = Center(backup_root)
    assert len(restored.list_versions()) == 3
    actual = query_center_partition_group(
        restored, published, as_of="2025-01-01T00:00:00Z", instruments=["INS_L2B_000000"],
        start="2020-01-02", end="2020-01-02", limit=100,
    )
    assert actual == expected

    # Copy the group catalog through SQLite's backup API and verify manifest closure.
    catalog_backup = tmp_path / "group-backup.sqlite"
    with sqlite3.connect(tmp_path / "group.sqlite") as source, sqlite3.connect(catalog_backup) as target:
        source.backup(target)
    restored_catalog = PartitionGroupCatalog(catalog_backup)
    assert restored_catalog.published_manifest(group["global_version_id"]) == catalog.published_manifest(group["global_version_id"])
