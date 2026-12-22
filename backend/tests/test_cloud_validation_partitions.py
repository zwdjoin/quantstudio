import hashlib
import json

import pytest

from pfrt.cloud_validation_partitions import (
    MAX_PARTITION_ROWS,
    generate_partition_package,
    validate_partition_package,
)
from pfrt.cloud_validation_partition_checks import candidate_partitions, query_partition_group

COMMIT = "a" * 40


def test_partition_package_is_deterministic_and_request_independent(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    manifest1 = generate_partition_package(
        first, expected_rows=17, partition_rows=8, seed=91,
        source_commit=COMMIT, request_id="request-one",
    )
    manifest2 = generate_partition_package(
        second, expected_rows=17, partition_rows=8, seed=91,
        source_commit=COMMIT, request_id="request-two",
    )
    assert manifest1["package_id"] == manifest2["package_id"]
    assert manifest1["global_version_id"] == manifest2["global_version_id"]
    assert [p["row_count"] for p in manifest1["partitions"]] == [8, 8, 1]
    assert all(p["row_count"] <= MAX_PARTITION_ROWS for p in manifest1["partitions"])
    assert all(p["source_bytes"] > 0 for p in manifest1["partitions"])
    assert all(p["trade_date_min"] <= p["trade_date_max"] for p in manifest1["partitions"])
    assert manifest1["global_quality"]["unit_status"] == "unknown"
    assert manifest1["global_quality"]["pit_available_at_status"] == "unknown"
    assert validate_partition_package(first)["package_id"] == manifest1["package_id"]
    for part in manifest1["partitions"]:
        assert (first / part["path"]).read_bytes() == (second / part["path"]).read_bytes()


def test_partition_package_rejects_file_tampering(tmp_path):
    root = tmp_path / "package"
    manifest = generate_partition_package(
        root, expected_rows=9, partition_rows=5, seed=4, source_commit=COMMIT,
    )
    target = root / manifest["partitions"][0]["path"]
    target.write_bytes(target.read_bytes() + b"tamper")
    with pytest.raises(ValueError, match="L2B_PARTITION_HASH"):
        validate_partition_package(root)


def test_partition_package_rejects_extra_file_and_manifest_identity_change(tmp_path):
    root = tmp_path / "package"
    generate_partition_package(root, expected_rows=3, source_commit=COMMIT)
    (root / "unexpected.txt").write_text("synthetic only")
    with pytest.raises(ValueError, match="L2B_UNKNOWN_FILE"):
        validate_partition_package(root)
    (root / "unexpected.txt").unlink()
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["expected_rows"] = 4
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="L2B_PACKAGE_IDENTITY"):
        validate_partition_package(root)


def test_generator_rejects_more_than_one_million_rows_per_part(tmp_path):
    with pytest.raises(ValueError, match="L2B_PARTITION_LIMIT"):
        generate_partition_package(
            tmp_path / "package", expected_rows=1, partition_rows=1_000_001,
            source_commit=COMMIT,
        )


def test_generated_date_major_partitions_prune_and_match_full_scan(tmp_path):
    root = tmp_path / "dated-package"
    manifest = generate_partition_package(root, expected_rows=10_000, partition_rows=5_000,
                                          seed=21, source_commit=COMMIT)
    parts = manifest["partitions"]
    assert parts[0]["trade_date_max"] < parts[1]["trade_date_min"]
    assert len(candidate_partitions(parts, start=parts[0]["trade_date_min"],
                                    end=parts[0]["trade_date_max"])) == 1
    kwargs = dict(package_root=root, as_of="2025-01-01T00:00:00Z",
                  instruments=["INS_L2B_000000"], start=parts[0]["trade_date_min"],
                  end=parts[0]["trade_date_max"], limit=100)
    assert query_partition_group(parts, prune=True, **kwargs) == query_partition_group(parts, prune=False, **kwargs)


def test_package_validator_rejects_tampered_date_pruning_bounds(tmp_path):
    root = tmp_path / "date-bounds-package"
    manifest = generate_partition_package(root, expected_rows=10_000, partition_rows=5_000,
                                          seed=22, source_commit=COMMIT)
    manifest["partitions"][0]["trade_date_max"] = "2025-01-01"
    identity = {key: value for key, value in manifest.items()
                if key not in {"package_id", "global_version_id", "request_id", "state", "global_quality"}}
    manifest["package_id"] = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:24]
    manifest["global_version_id"] = f"gv-{manifest['package_id']}"
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="L2B_PARTITION_DATE_BOUNDS"):
        validate_partition_package(root)
