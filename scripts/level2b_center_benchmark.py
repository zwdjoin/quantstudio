#!/usr/bin/env python3
"""Run one isolated 5m Level 2B Center application acceptance round.

Invoke this script in three separate processes, each with a fresh --work-dir,
to retain an independent ru_maxrss reading and complete raw artifacts.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import time

import duckdb

from pfrt.cloud_validation_center_partitions import _partition_payload
from pfrt.cloud_validation_partition_checks import validate_partition_group
from pfrt.cloud_validation_partitions import generate_partition_package, validate_partition_package
from pfrt.datasets.center import Center, Query


def _commit() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def _version(distribution: str) -> str:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return "not-installed"


def _tree_bytes(root: Path) -> int:
    total = 0
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(current) / name).is_symlink()]
        for name in files:
            path = Path(current) / name
            if not path.is_symlink():
                total += path.stat().st_size
    return total


def _parquet_stats(roots: list[Path]) -> tuple[int, int]:
    paths = []
    for root in roots:
        paths.extend(path for path in root.rglob("*.parquet") if path.is_file() and not path.is_symlink())
    return len(paths), sum(path.stat().st_size for path in paths)


def run_round(work_dir: Path, *, seed: int = 320054, rows: int = 5_000_000,
              partition_rows: int = 1_000_000) -> dict:
    if work_dir.exists() and any(work_dir.iterdir()):
        raise ValueError("CENTER_BENCHMARK_DIRECTORY_NOT_EMPTY")
    work_dir.mkdir(parents=True, exist_ok=True)
    commit = _commit()
    package = work_dir / "package"
    center_root = work_dir / "center"
    backup_root = work_dir / "backup"
    restore_root = work_dir / "restored-center"

    started = time.perf_counter()
    manifest = generate_partition_package(
        package, expected_rows=rows, partition_rows=partition_rows,
        seed=seed, source_commit=commit, request_id="center-5m-benchmark",
    )
    generation_seconds = time.perf_counter() - started

    started = time.perf_counter()
    manifest = validate_partition_package(package)
    validation = validate_partition_group(
        manifest, package_root=package, temp_directory=work_dir / "validation-spill",
    )
    global_quality_seconds = time.perf_counter() - started
    if validation["row_count"] != rows:
        raise ValueError("CENTER_BENCHMARK_VALIDATION_ROWS")

    center = Center(center_root)
    center_metrics: dict[str, float] = {}
    request_id = f"center-5m-{seed}"

    def payloads():
        for part in manifest["partitions"]:
            yield part["partition_id"], _partition_payload(package, part)

    started = time.perf_counter()
    version = center.publish_group_request(
        payloads(), request_id, manifest["package_id"],
        global_quality={
            "unit_status": manifest["global_quality"]["unit_status"],
            "pit_available_at_status": manifest["global_quality"]["pit_available_at_status"],
        }, metrics=center_metrics,
    )
    center_import_seconds = time.perf_counter() - started
    center_manifest = center.verify(version, strict=True)
    if (center_manifest["expected_rows"] != rows
            or len(center_manifest["files"]["market_bar"]["partitions"]) != manifest["partition_count"]):
        raise ValueError("CENTER_BENCHMARK_GROUP_CONTRACT")

    query = Query(version=version, dataset="market_bar", as_of="2030-01-01T00:00:00Z",
                  instruments=["INS_L2B_000000"], start="2020-01-02", end="2023-11-01", limit=1000)
    query_times = []
    expected_rows = None
    for _ in range(20):
        started = time.perf_counter()
        rows = center.fetch(query, strict=True)
        query_times.append(time.perf_counter() - started)
        if expected_rows is None:
            expected_rows = rows
        elif rows != expected_rows:
            raise ValueError("CENTER_BENCHMARK_QUERY_NONDETERMINISTIC")

    list_times = []
    for _ in range(20):
        started = time.perf_counter()
        listed = center.list_versions()
        list_times.append(time.perf_counter() - started)
        if [item["version"] for item in listed] != [version]:
            raise ValueError("CENTER_BENCHMARK_VERSION_VISIBILITY")

    started = time.perf_counter()
    retry_version = center.publish_group_request(
        [], request_id, manifest["package_id"],
        global_quality={"unit_status": "unknown", "pit_available_at_status": "unknown"},
    )
    duplicate_import_seconds = time.perf_counter() - started
    if retry_version != version:
        raise ValueError("CENTER_BENCHMARK_IDEMPOTENCY")

    started = time.perf_counter()
    center.backup(backup_root)
    backup_seconds = time.perf_counter() - started
    restored = Center(restore_root)
    started = time.perf_counter()
    restored_versions = restored.restore_missing(backup_root)
    restore_seconds = time.perf_counter() - started
    if version not in restored_versions or restored.latest_version() != version:
        raise ValueError("CENTER_BENCHMARK_RESTORE_VERSION")
    restored_rows = restored.fetch(query, strict=True)
    if restored_rows != expected_rows:
        raise ValueError("CENTER_BENCHMARK_RESTORE_QUERY_MISMATCH")

    parquet_count, parquet_bytes = _parquet_stats([package, center_root, backup_root, restore_root])
    center_parquet_count, center_parquet_bytes = _parquet_stats([center_root])
    package_parquet_bytes = sum(part["bytes"] for part in manifest["partitions"])
    source_csv_bytes = sum(part["source_bytes"] for part in manifest["partitions"])
    return {
        "git_commit": commit, "package_id": manifest["package_id"], "global_version_id": version,
        "seed": seed, "rows": manifest["expected_rows"], "partition_count": manifest["partition_count"],
        "max_partition_rows": max(part["row_count"] for part in manifest["partitions"]),
        "environment": {
            "platform": platform.platform(), "python": sys.version.split()[0],
            "duckdb": duckdb.__version__,
            "pyarrow": _version("pyarrow"),
        },
        "generation_seconds": generation_seconds,
        "package_schema_quality_validation_seconds": global_quality_seconds,
        "center_partition_write_seconds": center_metrics.get("partition_write_seconds"),
        "center_global_dedup_seconds": center_metrics.get("global_dedup_seconds"),
        "center_catalog_publish_seconds": center_metrics.get("catalog_publish_seconds"),
        "center_import_total_seconds": center_import_seconds,
        "idempotent_reimport_seconds": duplicate_import_seconds,
        "query_samples": len(query_times),
        "query_p50_seconds": statistics.median(query_times),
        "query_p95_seconds": statistics.quantiles(query_times, n=20, method="inclusive")[18],
        "version_list_samples": len(list_times),
        "version_list_p50_seconds": statistics.median(list_times),
        "version_list_p95_seconds": statistics.quantiles(list_times, n=20, method="inclusive")[18],
        "backup_seconds": backup_seconds, "restore_seconds": restore_seconds,
        "restore_query_matches": True, "query_rows": len(expected_rows or []),
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "disk_bytes_all_roots": _tree_bytes(work_dir),
        "parquet_file_count_all_roots": parquet_count,
        "parquet_bytes_all_roots": parquet_bytes,
        "center_parquet_file_count": center_parquet_count,
        "center_parquet_bytes": center_parquet_bytes,
        "package_parquet_bytes": package_parquet_bytes,
        "source_csv_bytes": source_csv_bytes,
        "source_to_package_parquet_ratio": source_csv_bytes / package_parquet_bytes,
        "source_to_center_parquet_ratio": source_csv_bytes / center_parquet_bytes,
        "artifacts": {"package": str(package), "center": str(center_root),
                      "backup": str(backup_root), "restored_center": str(restore_root)},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=320054)
    parser.add_argument("--rows", type=int, default=5_000_000)
    parser.add_argument("--partition-rows", type=int, default=1_000_000)
    args = parser.parse_args()
    result = run_round(args.work_dir, seed=args.seed, rows=args.rows,
                       partition_rows=args.partition_rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
