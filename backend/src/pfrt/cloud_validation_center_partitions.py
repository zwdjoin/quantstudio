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

import duckdb

from pfrt.cloud_validation_partitions import MAX_PARTITION_ROWS, SOURCE, validate_partition_package
from pfrt.datasets.center import Center
from pfrt.datasets.center import Query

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
    for instrument_id in instruments:
        instrument_number = int(instrument_id.rsplit("_", 1)[-1])
        issuer_id = f"ISS_L2B_{instrument_number:06d}"
        exchange = "XSHG" if instrument_number % 2 == 0 else "XSHE"
        issuers.append({"issuer_id": issuer_id, "name": f"Synthetic Level 2B Issuer {instrument_number:05d}"})
        code = f"L2B{instrument_number:06d}"
        master.append({
            "instrument_id": instrument_id, "issuer_id": issuer_id, "exchange": exchange,
            "market": "CN", "asset_type": "equity", "timezone": "Asia/Shanghai",
            # The generated universe is present from the first synthetic day;
            # partition-local calendars must not alter security identity.
            "listed_on": "2020-01-02", "delisted_on": None,
            "aliases": [{"code": code, "name": f"Synthetic Level 2B {instrument_number:05d}",
                         "valid_from": "2020-01-02", "valid_to": None}],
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
    """Stage <=1m partitions and publish one atomic Center global version."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", request_prefix):
        raise ValueError("CENTER_REQUEST_PREFIX")
    package_root = Path(package_dir).resolve(strict=True)
    manifest = validate_partition_package(package_root)
    center = Center(Path(center_root))
    def items():
        for part in manifest["partitions"]:
            yield part["partition_id"], _partition_payload(package_root, part)
    version = center.publish_group_request(
        items(), request_prefix, manifest["package_id"],
        global_quality={"unit_status": manifest["global_quality"]["unit_status"],
                        "pit_available_at_status": manifest["global_quality"]["pit_available_at_status"]},
    )
    return center, center.verify(version, strict=True)


def query_center_partition_group(center: Center, global_version_id: str, *, as_of: str,
                                 instruments: list[str] | None = None,
                                 start: str | None = None, end: str | None = None,
                                 limit: int = 1000, offset: int = 0) -> list[dict]:
    """Use Center's global-version query path with a bounded result page."""
    return center.fetch(Query(version=global_version_id,dataset="market_bar",as_of=as_of,
                              instruments=instruments or [],start=start,end=end,limit=limit,offset=offset),strict=True)
