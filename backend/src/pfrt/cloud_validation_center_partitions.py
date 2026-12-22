"""One-at-a-time Center application import adapter for synthetic partitions.

The adapter is intentionally explicit about the current Center boundary: each
Center.publish_request creates its own ordinary Center version. Callers must
stage this Center beneath an isolated test root and expose group queries only
through a separately published global catalog manifest.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile

import duckdb

from pfrt.cloud_validation_partitions import MAX_PARTITION_ROWS, SOURCE, validate_partition_package
from pfrt.datasets.center import Center
from pfrt.cloud_validation_partitions_catalog import PartitionGroupCatalog
from pfrt.datasets.model import day, utc

CENTER_SOURCE = "synthetic-m11"
CENTER_LICENSE = "project-test-only"
SESSION = [["09:30:00", "11:30:00"], ["13:00:00", "15:00:00"]]


def _iso(value):
    return value.isoformat().replace("+00:00", "Z") if hasattr(value, "isoformat") else value


def _partition_payload(package_root: Path, item: dict) -> dict:
    rows = item.get("row_count")
    if type(rows) is not int or not 1 <= rows <= MAX_PARTITION_ROWS:
        raise ValueError("CENTER_PARTITION_LIMIT")
    path = (package_root / item["path"]).resolve(strict=True)
    if not path.is_relative_to(package_root) or path.is_symlink():
        raise ValueError("CENTER_PARTITION_PATH")
    db = duckdb.connect()
    bars = []
    try:
        cursor = db.execute("SELECT * FROM read_parquet(?) ORDER BY instrument_id, period, trade_date, source", [str(path)])
        names = [column[0] for column in cursor.description]
        while True:
            batch = cursor.fetchmany(8192)
            if not batch:
                break
            bars.extend(dict(zip(names, row)) for row in batch)
    finally:
        db.close()
    if len(bars) != rows:
        raise ValueError("CENTER_PARTITION_ROWCOUNT")
    for row in bars:
        if row["source"] != SOURCE:
            raise ValueError("CENTER_PARTITION_SOURCE")
        row["source"] = CENTER_SOURCE
        row["trade_date"] = _iso(row["trade_date"])
        row["open"] = str(row["open"])
        row["high"] = str(row["high"])
        row["low"] = str(row["low"])
        row["close"] = str(row["close"])
        row["volume"] = str(row["volume"])
        row["turnover"] = str(row["turnover"])
        row["event_time"] = _iso(row["event_time"])
        row["available_at"] = _iso(row["available_at"])
    instruments = sorted({row["instrument_id"] for row in bars})
    calendar = sorted({row["trade_date"] for row in bars})
    issuers = []
    master = []
    for index, instrument_id in enumerate(instruments):
        issuer_id = f"ISS_L2B_{instrument_id.rsplit('_', 1)[-1]}"
        exchange = "XSHG" if index % 2 == 0 else "XSHE"
        issuers.append({"issuer_id": issuer_id, "name": f"Synthetic Level 2B Issuer {index:05d}"})
        code = f"L2B{index:06d}"
        master.append({
            "instrument_id": instrument_id, "issuer_id": issuer_id, "exchange": exchange,
            "market": "CN", "asset_type": "equity", "timezone": "Asia/Shanghai",
            "listed_on": calendar[0], "delisted_on": None,
            "aliases": [{"code": code, "name": f"Synthetic Level 2B {index:05d}",
                         "valid_from": calendar[0], "valid_to": None}],
        })
    return {
        "calendar": calendar, "instruments": instruments,
        # Center's current source allowlist names this synthetic fixture lineage.
        # This mapping never reads or derives from vendor or user data.
        "source": CENTER_SOURCE, "license": CENTER_LICENSE,
        "facts": [], "actions": [], "master": master, "issuers": issuers,
        "sessions": {day: [list(part) for part in SESSION] for day in calendar},
        "market_bar": bars, "factors": [],
    }


def import_partitions_to_center(package_dir: str | Path, center_root: str | Path,
                                *, request_prefix: str) -> tuple[Center, dict]:
    """Import each validated <=1m synthetic partition through actual Center API."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", request_prefix):
        raise ValueError("CENTER_REQUEST_PREFIX")
    package_root = Path(package_dir).resolve(strict=True)
    manifest = validate_partition_package(package_root)
    center = Center(Path(center_root))
    imported = []
    for part in manifest["partitions"]:
        payload = _partition_payload(package_root, part)
        request_id = f"{request_prefix}_{part['sequence']:05d}"
        version = center.publish_request(payload, request_id)
        center_manifest = center.verify(version, strict=True)
        entry = center_manifest["files"]["market_bar"]
        if entry["rows"] != part["row_count"]:
            raise ValueError("CENTER_PUBLISHED_ROWCOUNT")
        imported.append({
            "partition_id": part["partition_id"], "sequence": part["sequence"],
            "row_count": entry["rows"], "center_version_id": version,
            "trade_date_min": part["trade_date_min"], "trade_date_max": part["trade_date_max"],
            "bytes": center.path(entry["path"]).stat().st_size,
            "path": entry["path"], "center_path": entry["path"], "sha256": entry["sha256"],
        })
        # Avoid holding two full Center payloads at once when advancing to the
        # next physical partition.
        del payload
    return center, {
        "classification": "synthetic", "package_id": manifest["package_id"],
        "global_version_id": manifest["global_version_id"],
        "expected_rows": manifest["expected_rows"], "partition_count": len(imported),
        "partitions": imported,
        "global_pit_status": manifest["global_quality"]["pit_available_at_status"],
        "global_unit_status": manifest["global_quality"]["unit_status"],
        "center_versions_are_individually_visible": True,
    }


def query_center_partition_group(center: Center, catalog: PartitionGroupCatalog, global_version_id: str, *, as_of: str,
                                 instruments: list[str] | None = None,
                                 start: str | None = None, end: str | None = None,
                                 limit: int = 1000, offset: int = 0) -> list[dict]:
    """Query per-partition Center versions and return a globally sorted page."""
    group_manifest = catalog.published_manifest(global_version_id)
    if group_manifest.get("classification") != "synthetic":
        raise ValueError("SYNTHETIC_CLASSIFICATION_REQUIRED")
    if type(limit) is not int or not 1 <= limit <= 1000 or type(offset) is not int or not 0 <= offset <= 9_000:
        raise ValueError("CENTER_GROUP_PAGE")
    cutoff = utc(as_of)
    if instruments is not None and (len(instruments) > 1000 or any(not isinstance(x, str) for x in instruments)):
        raise ValueError("QUERY_INSTRUMENTS")
    if start is not None:
        day(start)
    if end is not None:
        day(end)
    if start and end and start > end:
        raise ValueError("DATE_RANGE")
    paths = []
    for part in group_manifest.get("partitions", []):
        # Center validates each query against that version; group visibility is
        # gated by the caller's published global manifest.
        version = part.get("center_version_id")
        if version is None:
            match = re.fullmatch(r"versions/([0-9a-f]{32})/market_bar\.parquet", str(part.get("path", "")))
            if match is None:
                raise ValueError("CENTER_PARTITION_REFERENCE")
            version = match.group(1)
        version_manifest = center.verify(version, strict=True)
        entry = version_manifest["files"].get("market_bar")
        if (entry is None or entry.get("path") != part.get("path")
                or entry.get("sha256") != part.get("sha256")
                or entry.get("rows") != part.get("row_count")):
            raise ValueError("CENTER_PARTITION_REFERENCE_MISMATCH")
        path = center.path(entry["path"])
        if path.stat().st_size != part.get("bytes"):
            raise ValueError("CENTER_PARTITION_REFERENCE_MISMATCH")
        calendar = version_manifest.get("calendar")
        if (not isinstance(calendar, list) or not calendar
                or part.get("trade_date_min") != calendar[0]
                or part.get("trade_date_max") != calendar[-1]):
            raise ValueError("CENTER_PARTITION_DATE_BOUNDS")
        if start and part["trade_date_max"] < start:
            continue
        if end and part["trade_date_min"] > end:
            continue
        paths.append(path)
    if not paths:
        return []
    where = ["available_at IS NOT NULL", "available_at <= ?"]
    params: list[object] = [[str(path) for path in paths], cutoff]
    if instruments:
        where.append("instrument_id IN (" + ",".join("?" for _ in instruments) + ")")
        params.extend(instruments)
    if start:
        where.append("trade_date >= ?")
        params.append(start)
    if end:
        where.append("trade_date <= ?")
        params.append(end)
    business_key = "instrument_id,period,trade_date,source"
    db = duckdb.connect()
    try:
        db.execute("SET memory_limit='256MB'")
        db.execute("SET threads=1")
        db.execute("SET preserve_insertion_order=false")
        with tempfile.TemporaryDirectory(prefix="qs-l2b-center-query-") as temp_dir:
            db.execute("SET temp_directory='" + temp_dir.replace("'", "''") + "'")
            duplicate_cursor = db.execute(
                "SELECT instrument_id,period,trade_date,source,revision FROM read_parquet(?) WHERE " +
                " AND ".join(where) + " ORDER BY instrument_id,period,trade_date,source,revision", params
            )
            previous = None
            while True:
                batch = duplicate_cursor.fetchmany(8192)
                if not batch:
                    break
                for key in batch:
                    if key == previous:
                        raise ValueError("GLOBAL_DUPLICATE_BUSINESS_REVISION")
                    previous = key
            sql = (
                "SELECT * FROM read_parquet(?) WHERE " + " AND ".join(where) +
                " QUALIFY row_number() OVER (PARTITION BY " + business_key +
                " ORDER BY revision DESC,available_at DESC)=1 ORDER BY " + business_key + " LIMIT ? OFFSET ?"
            )
            cursor = db.execute(sql, [*params, limit, offset])
            names = [column[0] for column in cursor.description]
            result = []
            while len(result) < limit:
                batch = cursor.fetchmany(min(256, limit - len(result)))
                if not batch:
                    break
                result.extend(dict(zip(names, row)) for row in batch)
    finally:
        db.close()
    for part in group_manifest["partitions"]:
        version = part.get("center_version_id")
        if version is None:
            version = re.fullmatch(r"versions/([0-9a-f]{32})/market_bar\.parquet", part["path"]).group(1)
        center.verify(version, strict=True)
    return result
