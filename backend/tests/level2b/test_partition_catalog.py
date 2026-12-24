import hashlib
import time

import pytest

from pfrt.cloud_validation_partitions_catalog import PartitionGroupCatalog


def h(value):
    return hashlib.sha256(value.encode()).hexdigest()


def prepared(tmp_path, *, metadata=None):
    catalog = PartitionGroupCatalog(tmp_path / "isolated-synthetic-catalog.sqlite")
    group = catalog.create_group("pkg-synthetic-1", "gv-synthetic-1", "req-synthetic-1", 4, 2,
                                 h("manifest"), h("schema"), global_manifest=metadata)
    token = catalog.claim(group, "worker-a", 60)
    for seq in (1, 2):
        catalog.register_partition(group, token, partition_id=f"part-{seq}", sequence=seq,
                                   row_count=2, key_min=f"S{seq}A", key_max=f"S{seq}Z",
                                   sha256=h(f"part-{seq}"), byte_count=512,
                                   schema_fingerprint=h("schema"), quality={"unknown_unit": 2, "pit_unknown": 2})
        catalog.validate_partition(group, token, f"part-{seq}")
    catalog.advance(group, token, "PARTITIONS_VALIDATED")
    catalog.advance(group, token, "GLOBAL_VALIDATED")
    return catalog, group, token


def test_publish_is_atomic_and_retry_after_lost_ack_is_idempotent(tmp_path):
    catalog, group, token = prepared(tmp_path, metadata={"schema_version": 3, "generator": "fixed-seed-v1", "seed": 7})
    with pytest.raises(RuntimeError, match="INJECTED_BEFORE_COMMIT"):
        catalog.publish(group, token, "before_commit")
    with pytest.raises(ValueError, match="VERSION_NOT_PUBLISHED"):
        catalog.published_manifest("gv-synthetic-1")
    assert catalog.group_state(group)["state"] == "GLOBAL_VALIDATED"

    with pytest.raises(RuntimeError, match="INJECTED_AFTER_COMMIT"):
        catalog.publish(group, token, "after_commit")
    visible = catalog.published_manifest("gv-synthetic-1")
    assert visible["expected_rows"] == 4
    assert [p["sequence"] for p in visible["partitions"]] == [1, 2]
    assert visible["partitions"][0]["path"] == "partitions/part-1.parquet"
    assert visible["metadata"]["seed"] == 7
    assert catalog.publish(group, token) == visible
    assert catalog.group_state(group)["state"] == "PUBLISHED"


def test_rejects_partial_or_inconsistent_partition_sets(tmp_path):
    catalog = PartitionGroupCatalog(tmp_path / "isolated-synthetic-catalog.sqlite")
    group = catalog.create_group("pkg", "gv", "req", 4, 2, h("m"), h("s"))
    token = catalog.claim(group, "worker", 60)
    catalog.register_partition(group, token, partition_id="p1", sequence=1, row_count=3,
                               key_min="A", key_max="Z", sha256=h("p1"), byte_count=1,
                               schema_fingerprint=h("s"))
    catalog.validate_partition(group, token, "p1")
    with pytest.raises(ValueError, match="PARTITION_SET_INCOMPLETE"):
        catalog.advance(group, token, "PARTITIONS_VALIDATED")
    with pytest.raises(ValueError, match="VERSION_NOT_PUBLISHED"):
        catalog.published_manifest("gv")


def test_expired_worker_is_fenced_after_recovery_claim(tmp_path):
    catalog = PartitionGroupCatalog(tmp_path / "isolated-synthetic-catalog.sqlite")
    group = catalog.create_group("pkg", "gv", "req", 1, 1, h("m"), h("s"))
    old = catalog.claim(group, "worker-old", 1)
    time.sleep(1.05)
    new = catalog.claim(group, "worker-new", 30)
    assert new > old
    with pytest.raises(RuntimeError, match="STALE_FENCING_TOKEN"):
        catalog.register_partition(group, old, partition_id="p", sequence=1, row_count=1,
                                   key_min="A", key_max="A", sha256=h("p"), byte_count=1,
                                   schema_fingerprint=h("s"))
    with pytest.raises(RuntimeError, match="LEASE_OWNER_MISMATCH"):
        catalog.renew(group, "worker-old", new, 30)


def test_path_shaped_metadata_and_errors_are_rejected(tmp_path):
    catalog = PartitionGroupCatalog(tmp_path / "isolated-synthetic-catalog.sqlite")
    with pytest.raises(ValueError, match="GLOBAL_METADATA"):
        catalog.create_group("pkg", "gv", "req", 1, 1, h("m"), h("s"),
                             global_manifest={"generator": "fixed", "parameters": {"input_path": "/Users/example/private"}})
    group = catalog.create_group("pkg", "gv", "req", 1, 1, h("m"), h("s"))
    token = catalog.claim(group, "worker", 60)
    with pytest.raises(ValueError, match="TERMINATION_ARGUMENT"):
        catalog.terminate(group, token, "FAILED", "failed /Users/example/private")
    catalog.terminate(group, token, "FAILED", "SYNTHETIC_VALIDATION_FAILED")
    assert catalog.group_state(group)["state"] == "FAILED"


def test_catalog_preserves_one_million_row_physical_partition_cap(tmp_path):
    catalog = PartitionGroupCatalog(tmp_path / "isolated-synthetic-catalog.sqlite")
    group = catalog.create_group("pkg", "gv", "req", 1_000_001, 1, h("m"), h("s"))
    token = catalog.claim(group, "worker", 60)
    with pytest.raises(ValueError, match="PARTITION_SIZE"):
        catalog.register_partition(group, token, partition_id="too-large", sequence=1,
                                   row_count=1_000_001, key_min="A", key_max="Z",
                                   sha256=h("p"), byte_count=1,
                                   schema_fingerprint=h("s"))


def test_catalog_rejects_unknown_unit_pit_upgrade_and_unsafe_paths(tmp_path):
    catalog = PartitionGroupCatalog(tmp_path / "isolated-synthetic-catalog.sqlite")
    group = catalog.create_group("pkg-safe", "gv-safe", "req-safe", 1, 1, h("m"), h("s"))
    token = catalog.claim(group, "worker", 60)
    with pytest.raises(ValueError, match="UNKNOWN_UNIT_PIT_CANNOT_BE_UPGRADED"):
        catalog.register_partition(group, token, partition_id="p1", sequence=1, row_count=1,
                                   key_min="A", key_max="A", sha256=h("p"), byte_count=1,
                                   schema_fingerprint=h("s"), quality={"unit_status": "verified"})
    with pytest.raises(ValueError, match="PARTITION_PATH"):
        catalog.register_partition(group, token, partition_id="p1", sequence=1, row_count=1,
                                   key_min="A", key_max="A", sha256=h("p"), byte_count=1,
                                   schema_fingerprint=h("s"), object_path="../../Users/example/data.parquet")


def test_catalog_rejects_unknown_unit_pit_upgrade_in_global_quality(tmp_path):
    catalog = PartitionGroupCatalog(tmp_path / "isolated-synthetic-catalog.sqlite")
    with pytest.raises(ValueError, match="UNKNOWN_UNIT_PIT_CANNOT_BE_UPGRADED"):
        catalog.create_group("pkg-safe", "gv-safe", "req-safe", 1, 1, h("m"), h("s"),
                             global_manifest={"quality": {"pit": {"status": "verified"}}})

