"""Small synthetic checks for Level 2B partition group semantics."""
import hashlib
from pathlib import Path

import duckdb
import pytest
from pfrt.cloud_validation_partitions import SCHEMA, schema_fingerprint

from pfrt.cloud_validation_partition_checks import (
    candidate_partitions,
    query_partition_group,
    validate_partition_group,
)

SCHEMA_HASH = schema_fingerprint()
FIELDS = ", ".join(f'"{name}" {kind}' for name, kind in SCHEMA.items())


def _row(revision=1, available="2020-01-02T07:01:00Z", close="10.00", instrument="INS_SYN_001"):
    return (instrument, "1d", "2020-01-02", "9.00", "11.00", "8.00", close,
            "100", "1000", "TRADING", "synthetic-m11", "CNY", "VALID",
            "2020-01-02T07:00:00Z", available, revision)


def _write(path: Path, rows):
    db = duckdb.connect()
    try:
        db.execute("CREATE TABLE bars (" + FIELDS + ")")
        db.executemany("INSERT INTO bars VALUES (" + ",".join("?" for _ in range(16)) + ")", rows)
        db.execute("COPY bars TO ? (FORMAT PARQUET)", [str(path)])
    finally:
        db.close()
    return {"partition_id": f"p{path.stem}", "sequence": int(path.stem[1:]),
            "row_count": len(rows), "schema_fingerprint": SCHEMA_HASH,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size,
            "path": str(path), "trade_date_min": "2020-01-02", "trade_date_max": "2020-01-02"}


def _manifest(parts, rows):
    return {"classification": "synthetic", "partition_count": len(parts),
            "expected_rows": rows, "schema_fingerprint": SCHEMA_HASH, "partitions": parts}


def test_validates_cross_partition_global_revision_uniqueness(tmp_path):
    a = _write(tmp_path / "p1.parquet", [_row()])
    b = _write(tmp_path / "p2.parquet", [_row(instrument="INS_SYN_002")])
    report = validate_partition_group(_manifest([a, b], 2), temp_directory=tmp_path)
    assert report["row_count"] == 2
    assert report["global_business_revision_unique"] is True

    duplicate = _write(tmp_path / "p3.parquet", [_row()])
    duplicate["sequence"] = 2
    with pytest.raises(ValueError, match="GLOBAL_DUPLICATE_BUSINESS_REVISION"):
        validate_partition_group(_manifest([a, duplicate], 2), temp_directory=tmp_path)


def test_partition_query_pit_pruning_matches_full_reference(tmp_path):
    old = _write(tmp_path / "p1.parquet", [_row(revision=1, available="2020-01-02T07:01:00Z", close="10.00")])
    later = _write(tmp_path / "p2.parquet", [_row(revision=2, available="2020-02-01T07:01:00Z", close="12.00")])
    parts = [old, later]
    old["trade_date_min"] = old["trade_date_max"] = "2020-01-02"
    later["trade_date_min"] = later["trade_date_max"] = "2020-01-02"
    assert len(candidate_partitions(parts, start="2020-01-01", end="2020-01-31")) == 2
    assert len(candidate_partitions([{**old, "trade_date_min": "2020-01-02", "trade_date_max": "2020-01-02"},
                                    {**later, "trade_date_min": "2020-02-01", "trade_date_max": "2020-02-28"}],
                                   start="2020-01-01", end="2020-01-31")) == 1
    old_cutoff = dict(as_of="2020-01-15T00:00:00Z", start="2020-01-02", end="2020-01-02")
    old_result = query_partition_group(parts, **old_cutoff, prune=True)
    assert len(old_result) == 1 and old_result[0]["revision"] == 1
    new_kwargs = {**old_cutoff, "as_of": "2020-03-01T00:00:00Z"}
    assert query_partition_group(parts, **new_kwargs, prune=True) == query_partition_group(parts, **new_kwargs, prune=False)
    assert query_partition_group(parts, **new_kwargs, prune=True)[0]["revision"] == 2


def test_partition_query_supports_bounded_pages(tmp_path):
    first = _write(tmp_path / "p1.parquet", [_row(instrument="INS_SYN_001")])
    second = _write(tmp_path / "p2.parquet", [_row(instrument="INS_SYN_002")])
    all_rows = query_partition_group([first, second], as_of="2025-01-01T00:00:00Z", limit=2)
    page_one = query_partition_group([first, second], as_of="2025-01-01T00:00:00Z", limit=1, offset=0)
    page_two = query_partition_group([first, second], as_of="2025-01-01T00:00:00Z", limit=1, offset=1)
    assert [*page_one, *page_two] == all_rows


def test_hash_or_row_count_mismatch_fails_closed(tmp_path):
    part = _write(tmp_path / "p1.parquet", [_row()])
    part["row_count"] = 2
    with pytest.raises(ValueError, match="PARTITION_CONTENT_ROW_COUNT"):
        validate_partition_group(_manifest([part], 2), temp_directory=tmp_path)
    part["row_count"] = 1
    part["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="PARTITION_HASH_MISMATCH"):
        validate_partition_group(_manifest([part], 1), temp_directory=tmp_path)


def test_unknown_pit_is_counted_and_excluded_from_strict_query(tmp_path):
    part = _write(tmp_path / "p1.parquet", [_row(available=None)])
    report = validate_partition_group(_manifest([part], 1), temp_directory=tmp_path)
    assert report["unknown_pit_rows"] == 1
    assert query_partition_group([part], as_of="2025-01-01T00:00:00Z") == []


def test_manifest_partition_sequence_and_schema_are_enforced(tmp_path):
    first = _write(tmp_path / "p1.parquet", [_row()])
    second = _write(tmp_path / "p2.parquet", [_row(instrument="INS_SYN_002")])
    second["sequence"] = 3
    with pytest.raises(ValueError, match="PARTITION_SEQUENCE"):
        validate_partition_group(_manifest([first, second], 2), temp_directory=tmp_path)
    second["sequence"] = 2
    second["schema_fingerprint"] = "b" * 64
    with pytest.raises(ValueError, match="PARTITION_SCHEMA_MISMATCH"):
        validate_partition_group(_manifest([first, second], 2), temp_directory=tmp_path)


def test_package_root_rejects_absolute_and_parent_paths(tmp_path):
    part = _write(tmp_path / "p1.parquet", [_row()])
    manifest = _manifest([part], 1)
    manifest["partitions"][0]["path"] = str(tmp_path / "p1.parquet")
    with pytest.raises(ValueError, match="PARTITION_FILE_PATH"):
        validate_partition_group(manifest, package_root=tmp_path)
    manifest["partitions"][0]["path"] = "../p1.parquet"
    with pytest.raises(ValueError, match="PARTITION_FILE_PATH"):
        validate_partition_group(manifest, package_root=tmp_path)
