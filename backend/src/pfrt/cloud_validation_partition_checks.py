"""Bounded-memory checks for isolated Level 2B synthetic partition groups.

This module does not publish into Center. It checks package declarations and
provides a DuckDB reference query over an already prepared partition set.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

import duckdb
from pfrt.cloud_validation_partitions import SCHEMA as EXPECTED_SCHEMA, schema_fingerprint as expected_schema_fingerprint

MAX_PARTITION_ROWS = 1_000_000
MAX_QUERY_PAGE_ROWS = 1_000
KEY_COLUMNS = ("instrument_id", "period", "trade_date", "source", "revision")
BUSINESS_KEY_COLUMNS = ("instrument_id", "period", "trade_date", "source")
SORT_COLUMNS = ("instrument_id", "period", "trade_date", "source")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_partition_group(manifest: dict, *, package_root: str | Path | None = None,
                             memory_limit: str = "256MB",
                             temp_directory: str | Path | None = None) -> dict:
    """Validate declarations and global business-key/revision uniqueness.

    DuckDB performs the global grouping with a configured memory limit and can
    spill to ``temp_directory``. Paths are consumed locally and never returned.
    """
    if not isinstance(manifest, dict):
        raise ValueError("PARTITION_MANIFEST")
    partitions = manifest.get("partitions")
    if not isinstance(partitions, list) or not partitions:
        raise ValueError("PARTITION_SET_EMPTY")
    count = len(partitions)
    expected_count = manifest.get("partition_count", count)
    expected_rows = manifest.get("expected_rows")
    if type(expected_count) is not int or expected_count != count:
        raise ValueError("PARTITION_COUNT")
    if type(expected_rows) is not int or expected_rows < 1:
        raise ValueError("GLOBAL_ROW_COUNT")
    schema = manifest.get("schema_fingerprint")
    if not isinstance(schema, str) or not re.fullmatch(r"[0-9a-f]{64}", schema):
        raise ValueError("SCHEMA_FINGERPRINT")
    if schema != expected_schema_fingerprint():
        raise ValueError("SCHEMA_FINGERPRINT_MISMATCH")
    if manifest.get("classification", "synthetic") != "synthetic":
        raise ValueError("SYNTHETIC_CLASSIFICATION_REQUIRED")

    paths: list[str] = []
    row_total = 0
    seen_ids: set[str] = set()
    for sequence, part in enumerate(partitions, 1):
        if not isinstance(part, dict) or part.get("sequence") != sequence:
            raise ValueError("PARTITION_SEQUENCE")
        ident = part.get("partition_id")
        if not isinstance(ident, str) or not ident or ident in seen_ids:
            raise ValueError("PARTITION_ID")
        seen_ids.add(ident)
        rows = part.get("row_count")
        if type(rows) is not int or not 1 <= rows <= MAX_PARTITION_ROWS:
            raise ValueError("PARTITION_ROW_LIMIT")
        if part.get("schema_fingerprint") != schema:
            raise ValueError("PARTITION_SCHEMA_MISMATCH")
        expected_hash = part.get("sha256")
        if not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
            raise ValueError("PARTITION_HASH_DECLARATION")
        declared_path = part.get("path", "")
        path = Path(declared_path)
        if package_root is not None:
            if path.is_absolute() or ".." in path.parts:
                raise ValueError("PARTITION_FILE_PATH")
            base = Path(package_root).resolve(strict=True)
            path = base / path
            if path.is_symlink() or not path.resolve(strict=True).is_relative_to(base):
                raise ValueError("PARTITION_FILE_PATH")
        elif path.is_symlink():
            raise ValueError("PARTITION_FILE_PATH")
        if not path.is_file() or path.is_symlink():
            raise ValueError("PARTITION_FILE_MISSING")
        declared_bytes = part.get("bytes")
        if declared_bytes is not None and (type(declared_bytes) is not int or path.stat().st_size != declared_bytes):
            raise ValueError("PARTITION_BYTE_COUNT")
        if _sha256(path) != expected_hash:
            raise ValueError("PARTITION_HASH_MISMATCH")
        connection = duckdb.connect()
        try:
            physical = connection.execute("DESCRIBE SELECT * FROM read_parquet(?)", [str(path)]).fetchall()
        finally:
            connection.close()
        actual_schema = {name: kind.upper().replace(", ", ",") for name, kind, *_ in physical}
        normalized_expected = {
            name: ("TIMESTAMP WITH TIME ZONE" if kind == "TIMESTAMPTZ" else kind.upper().replace(", ", ","))
            for name, kind in EXPECTED_SCHEMA.items()
        }
        if actual_schema != normalized_expected:
            raise ValueError("PARTITION_PHYSICAL_SCHEMA")
        paths.append(str(path.resolve()))
        row_total += rows
    if row_total != expected_rows:
        raise ValueError("GLOBAL_ROW_COUNT_MISMATCH")

    db = duckdb.connect()
    try:
        db.execute(f"SET memory_limit='{memory_limit}'")
        db.execute("SET threads=1")
        db.execute("SET preserve_insertion_order=false")
        if temp_directory is not None:
            db.execute("SET temp_directory='" + str(Path(temp_directory).resolve()).replace("'", "''") + "'")
        actual_rows = db.execute("SELECT count(*) FROM read_parquet(?)", [paths]).fetchone()[0]
        if actual_rows != expected_rows:
            raise ValueError("PARTITION_CONTENT_ROW_COUNT")
        # Center rejects repeated business-key/revision pairs. The explicit
        # group check runs across all files and does not infer uniqueness from
        # declared min/max ranges.
        # External sort is spillable; a hash aggregation over five million
        # unique keys can exceed a strict memory limit even with a temp dir.
        cursor = db.execute(
            "SELECT " + ",".join(KEY_COLUMNS) + " FROM read_parquet(?) ORDER BY " +
            ",".join(KEY_COLUMNS), [paths]
        )
        previous = None
        while True:
            batch = cursor.fetchmany(8192)
            if not batch:
                break
            for key in batch:
                if key == previous:
                    raise ValueError("GLOBAL_DUPLICATE_BUSINESS_REVISION")
                previous = key
        for part, path in zip(partitions, paths):
            part_rows = db.execute("SELECT count(*) FROM read_parquet(?)", [[path]]).fetchone()[0]
            if part_rows != part["row_count"]:
                raise ValueError("PARTITION_CONTENT_ROW_COUNT")
        missing_pit = db.execute(
            "SELECT count(*) FROM read_parquet(?) WHERE available_at IS NULL", [paths]
        ).fetchone()[0]
    finally:
        db.close()
    return {"partition_count": count, "row_count": actual_rows,
            "global_business_revision_unique": True,
            "unknown_pit_rows": missing_pit,
            "unknown_pit_policy": "FAIL_CLOSED"}


def candidate_partitions(partitions: list[dict], *, start: str | None = None,
                         end: str | None = None, prune: bool = True) -> list[dict]:
    """Return date-overlapping partitions; unknown bounds fail open to scanning."""
    selected = []
    for part in partitions:
        if not isinstance(part, dict) or not part.get("path"):
            raise ValueError("PARTITION_DECLARATION")
        if prune and start and part.get("trade_date_max") and part["trade_date_max"] < start:
            continue
        if prune and end and part.get("trade_date_min") and part["trade_date_min"] > end:
            continue
        selected.append(part)
    return selected


def query_partition_group(partitions: list[dict], *, as_of: str,
                          instruments: list[str] | None = None,
                          start: str | None = None, end: str | None = None,
                          limit: int = 1_000, offset: int = 0, prune: bool = True,
                          package_root: str | Path | None = None) -> list[dict]:
    """Run a globally ordered, PIT-aware synthetic market-bar query.

    Optional ``trade_date_min``/``trade_date_max`` manifest bounds are used
    only to select candidate files. Missing bounds keep the file in the scan.
    The same SQL is used for pruned and reference scans.
    """
    if type(limit) is not int or not 1 <= limit <= MAX_QUERY_PAGE_ROWS or type(offset) is not int or offset < 0:
        raise ValueError("QUERY_LIMIT")
    if not isinstance(as_of, str) or not as_of:
        raise ValueError("PIT_CUTOFF")
    candidates = []
    for part in candidate_partitions(partitions, start=start, end=end, prune=prune):
        path = Path(part["path"])
        if package_root is not None:
            if path.is_absolute() or ".." in path.parts:
                raise ValueError("PARTITION_FILE_PATH")
            base = Path(package_root).resolve(strict=True)
            path = base / path
            if path.is_symlink() or not path.resolve(strict=True).is_relative_to(base):
                raise ValueError("PARTITION_FILE_PATH")
        elif path.is_symlink():
            raise ValueError("PARTITION_FILE_PATH")
        candidates.append(str(path.resolve()))
    if not candidates:
        return []
    where = ["available_at IS NOT NULL", "available_at <= ?"]
    args: list[object] = [candidates, as_of]
    if instruments:
        where.append("instrument_id IN (" + ",".join("?" for _ in instruments) + ")")
        args.extend(instruments)
    if start:
        where.append("trade_date >= ?")
        args.append(start)
    if end:
        where.append("trade_date <= ?")
        args.append(end)
    sql = (
        "SELECT * FROM read_parquet(?) WHERE " + " AND ".join(where) +
        " QUALIFY row_number() OVER (PARTITION BY " + ",".join(BUSINESS_KEY_COLUMNS) +
        " ORDER BY revision DESC, available_at DESC) = 1 ORDER BY " +
        ",".join(SORT_COLUMNS) + " LIMIT ? OFFSET ?"
    )
    args.extend((limit, offset))
    db = duckdb.connect()
    try:
        db.execute("SET memory_limit='256MB'")
        db.execute("SET threads=1")
        cursor = db.execute(sql, args)
        names = [item[0] for item in cursor.description]
        output = []
        while len(output) < limit:
            batch = cursor.fetchmany(min(256, limit - len(output)))
            if not batch:
                break
            output.extend(dict(zip(names, row)) for row in batch)
        return output
    finally:
        db.close()
