"""Bounded-memory deterministic synthetic partition packages for Level 2B.

This module creates isolated Parquet objects and a manifest. It deliberately
does not publish a Center version or touch the user's data catalog.
"""
from __future__ import annotations

import csv
from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any

import duckdb

GENERATOR_VERSION = "center-partitions-v1"
SOURCE = "synthetic-l2b"
LICENSE = "project-test-only"
SCHEMA_VERSION = 2
MAX_PARTITION_ROWS = 1_000_000
DEFAULT_ROWS = 5_000_000
SCHEMA = {
    "instrument_id": "VARCHAR", "period": "VARCHAR", "trade_date": "DATE",
    "open": "DECIMAL(18, 2)", "high": "DECIMAL(18, 2)",
    "low": "DECIMAL(18, 2)", "close": "DECIMAL(18, 2)",
    "volume": "DECIMAL(24, 4)", "turnover": "DECIMAL(24, 4)",
    "status": "VARCHAR", "source": "VARCHAR", "currency": "VARCHAR",
    "quality": "VARCHAR", "event_time": "TIMESTAMPTZ",
    "available_at": "TIMESTAMPTZ", "revision": "INTEGER",
}
FIELDS = tuple(SCHEMA)
PRIMARY_KEY = ("instrument_id", "period", "trade_date", "source")


def _json_digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def schema_fingerprint() -> str:
    return _json_digest({"schema_version": SCHEMA_VERSION, "columns": SCHEMA})


def _row(ordinal: int, seed: int, calendar: list[date]) -> tuple[str, ...]:
    # Stable ordinal mapping means any part can be regenerated independently.
    instrument_index, day_index = ordinal % 5000, ordinal // 5000
    day = calendar[day_index]
    cents = 1000 + ((seed * 1_000_003 + ordinal * 7_919) % 89_000)
    return (
        f"INS_L2B_{instrument_index:06d}", "1d", day.isoformat(),
        f"{(cents - 2) // 100}.{(cents - 2) % 100:02d}",
        f"{(cents + 5) // 100}.{(cents + 5) % 100:02d}",
        f"{(cents - 7) // 100}.{(cents - 7) % 100:02d}",
        f"{cents // 100}.{cents % 100:02d}", "100", str(cents), "TRADING",
        SOURCE, "CNY", "VALID", f"{day.isoformat()}T07:00:00+00:00",
        f"{day.isoformat()}T07:01:00+00:00", "1",
    )


def _calendar() -> list[date]:
    days = []
    day = date(2020, 1, 2)
    while len(days) < 1000:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _write_part(root: Path, seq: int, start: int, rows: int, seed: int) -> dict[str, Any]:
    name = f"partition-{seq:05d}.parquet"
    target = root / name
    partial = root / f".{name}.partial"
    fd, csv_name = tempfile.mkstemp(prefix=".l2b-part-", suffix=".csv", dir=root)
    os.close(fd)
    csv_path = Path(csv_name)
    try:
        with csv_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(FIELDS)
            calendar = _calendar()
            for ordinal in range(start, start + rows):
                writer.writerow(_row(ordinal, seed, calendar))
        source_bytes = csv_path.stat().st_size
        con = duckdb.connect(database=":memory:")
        try:
            con.execute("SET preserve_insertion_order = true")
            columns = "{" + ",".join(f"'{name}': '{kind}'" for name, kind in SCHEMA.items()) + "}"
            con.execute(
                f"COPY (SELECT * FROM read_csv({_sql_literal(str(csv_path))}, header=true, columns={columns})) "
                f"TO {_sql_literal(str(partial))} (FORMAT PARQUET, COMPRESSION ZSTD)"
            )
            with partial.open("rb") as stream:
                os.fsync(stream.fileno())
            os.replace(partial, target)
            parquet = _sql_literal(str(target))
            count = con.execute(f"SELECT count(*) FROM read_parquet({parquet})").fetchone()[0]
            first = con.execute(
                f"SELECT instrument_id, period, trade_date, source FROM read_parquet({parquet}) "
                "ORDER BY instrument_id, period, trade_date, source LIMIT 1"
            ).fetchone()
            last = con.execute(
                f"SELECT instrument_id, period, trade_date, source FROM read_parquet({parquet}) "
                "ORDER BY instrument_id DESC, period DESC, trade_date DESC, source DESC LIMIT 1"
            ).fetchone()
            date_min = con.execute(f"SELECT min(trade_date) FROM read_parquet({parquet})").fetchone()[0].isoformat()
            date_max = con.execute(f"SELECT max(trade_date) FROM read_parquet({parquet})").fetchone()[0].isoformat()
        finally:
            con.close()
        if count != rows:
            raise ValueError("PARTITION_ROW_COUNT")
        return {
            "partition_id": f"p{seq:05d}", "sequence": seq, "row_count": rows,
            "ordinal_start": start, "ordinal_end_exclusive": start + rows,
            "primary_key_min": [first[0], first[1], first[2].isoformat(), first[3]],
            "primary_key_max": [last[0], last[1], last[2].isoformat(), last[3]],
            "trade_date_min": date_min, "trade_date_max": date_max,
            "schema_fingerprint": schema_fingerprint(), "sha256": _sha256(target),
            "bytes": target.stat().st_size, "source_bytes": source_bytes,
            "path": name, "classification": "synthetic",
        }
    finally:
        csv_path.unlink(missing_ok=True)
        partial.unlink(missing_ok=True)


def generate_partition_package(
    output_dir: Path, *, expected_rows: int = DEFAULT_ROWS, seed: int = 320054,
    source_commit: str, partition_rows: int = MAX_PARTITION_ROWS,
    request_id: str = "l2b-synthetic-run",
) -> dict[str, Any]:
    """Stream fixed-seed synthetic records into <=1m-row Parquet partitions.

    `request_id` is operational metadata and is excluded from package identity.
    The destination must be absent or empty so old files cannot enter a package.
    """
    if type(expected_rows) is not int or not 1 <= expected_rows <= DEFAULT_ROWS:
        raise ValueError("L2B_ROW_COUNT_LIMIT")
    if type(partition_rows) is not int or not 1 <= partition_rows <= MAX_PARTITION_ROWS:
        raise ValueError("L2B_PARTITION_LIMIT")
    if type(seed) is not int or seed < 0:
        raise ValueError("L2B_SEED_INVALID")
    if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        raise ValueError("L2B_SOURCE_COMMIT")
    if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", request_id):
        raise ValueError("L2B_REQUEST_ID")
    root = Path(output_dir)
    if root.exists() and (root.is_symlink() or not root.is_dir() or any(root.iterdir())):
        raise ValueError("L2B_PACKAGE_DIRECTORY")
    root.mkdir(parents=True, exist_ok=True)
    partitions = []
    for start in range(0, expected_rows, partition_rows):
        seq = len(partitions) + 1
        partitions.append(_write_part(root, seq, start, min(partition_rows, expected_rows - start), seed))
    identity = {
        "format_version": "1", "classification": "synthetic", "schema_version": SCHEMA_VERSION,
        "source_commit": source_commit, "expected_rows": expected_rows,
        "partition_count": len(partitions), "max_partition_rows": partition_rows,
        "generator": {"name": GENERATOR_VERSION, "seed": seed},
        "source": SOURCE, "license": LICENSE, "schema_fingerprint": schema_fingerprint(),
        "primary_key": list(PRIMARY_KEY), "partitions": partitions,
    }
    package_id = _json_digest(identity)[:24]
    manifest = {
        **identity, "package_id": package_id,
        "global_version_id": f"gv-{package_id}", "request_id": request_id,
        "state": "PARTITIONS_WRITTEN", "global_quality": {
            "expected_rows": expected_rows, "source_classification": "synthetic",
            "unit_status": "unknown", "pit_available_at_status": "unknown",
        },
    }
    (root / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    with (root / "manifest.json").open("rb") as stream:
        os.fsync(stream.fileno())
    directory_fd = os.open(root, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)
    return manifest


def validate_partition_package(package_dir: Path) -> dict[str, Any]:
    """Verify manifest identity, allowlist, file hashes, schema and row bounds."""
    root = Path(package_dir).resolve(strict=True)
    mp = root / "manifest.json"
    if not mp.is_file() or mp.is_symlink():
        raise ValueError("L2B_MANIFEST_MISSING")
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    if manifest.get("classification") != "synthetic" or manifest.get("source") != SOURCE or manifest.get("license") != LICENSE:
        raise ValueError("L2B_PROVENANCE")
    if manifest.get("schema_fingerprint") != schema_fingerprint():
        raise ValueError("L2B_SCHEMA_FINGERPRINT")
    partitions = manifest.get("partitions")
    if not isinstance(partitions, list) or len(partitions) != manifest.get("partition_count"):
        raise ValueError("L2B_PARTITION_SET")
    identity = {k: v for k, v in manifest.items() if k not in {"package_id", "global_version_id", "request_id", "state", "global_quality"}}
    if manifest.get("package_id") != _json_digest(identity)[:24]:
        raise ValueError("L2B_PACKAGE_IDENTITY")
    expected_names = {"manifest.json"}
    total = 0
    con = duckdb.connect(database=":memory:")
    try:
        for seq, item in enumerate(partitions, 1):
            name = item.get("path")
            if name != f"partition-{seq:05d}.parquet" or item.get("sequence") != seq or item.get("classification") != "synthetic":
                raise ValueError("L2B_PARTITION_ALLOWLIST")
            path = root / name
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
                raise ValueError("L2B_PARTITION_PATH")
            expected_names.add(name)
            count = item.get("row_count")
            if type(count) is not int or not 1 <= count <= MAX_PARTITION_ROWS:
                raise ValueError("L2B_PARTITION_LIMIT")
            if path.stat().st_size != item.get("bytes") or _sha256(path) != item.get("sha256"):
                raise ValueError("L2B_PARTITION_HASH")
            sqlpath = _sql_literal(str(path))
            desc = con.execute(f"DESCRIBE SELECT * FROM read_parquet({sqlpath})").fetchall()
            actual_schema = {row[0]: row[1].upper() for row in desc}
            expected_schema = {
                key: ("TIMESTAMP WITH TIME ZONE" if value == "TIMESTAMPTZ" else value.upper().replace(", ", ","))
                for key, value in SCHEMA.items()
            }
            actual_schema = {key: value.replace(", ", ",") for key, value in actual_schema.items()}
            if actual_schema != expected_schema:
                raise ValueError("L2B_PARTITION_SCHEMA")
            actual = con.execute(f"SELECT count(*), min(instrument_id), max(instrument_id), min(trade_date), max(trade_date) FROM read_parquet({sqlpath})").fetchone()
            if actual[0] != count or item.get("schema_fingerprint") != schema_fingerprint():
                raise ValueError("L2B_PARTITION_SCHEMA_OR_ROWS")
            if (item.get("trade_date_min") != actual[3].isoformat()
                    or item.get("trade_date_max") != actual[4].isoformat()):
                raise ValueError("L2B_PARTITION_DATE_BOUNDS")
            total += count
    finally:
        con.close()
    actual_files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if actual_files != expected_names:
        raise ValueError("L2B_UNKNOWN_FILE")
    if total != manifest.get("expected_rows") or manifest.get("global_quality", {}).get("unit_status") != "unknown" or manifest.get("global_quality", {}).get("pit_available_at_status") != "unknown":
        raise ValueError("L2B_GLOBAL_CONTRACT")
    return manifest
