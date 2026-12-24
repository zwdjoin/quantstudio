#!/usr/bin/env python3
"""Repeatable 5m synthetic Level 2B package, validation and catalog benchmark."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import time

import duckdb

from pfrt.cloud_validation_partition_checks import query_partition_group, validate_partition_group
from pfrt.cloud_validation_partitions import generate_partition_package, validate_partition_package
from pfrt.cloud_validation_partitions_catalog import PartitionGroupCatalog


def _git_commit() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def run_benchmark(work_dir: Path, *, runs: int, rows: int, seed: int, partition_rows: int) -> dict:
    if type(runs) is not int or runs < 3:
        raise ValueError("BENCHMARK_REQUIRES_THREE_RUNS")
    if work_dir.exists() and any(work_dir.iterdir()):
        raise ValueError("BENCHMARK_DIRECTORY_NOT_EMPTY")
    work_dir.mkdir(parents=True, exist_ok=True)
    commit = _git_commit()
    results = []
    for run in range(1, runs + 1):
        package = work_dir / f"run-{run}"
        started = time.perf_counter()
        manifest = generate_partition_package(
            package, expected_rows=rows, seed=seed, source_commit=commit,
            partition_rows=partition_rows, request_id=f"bench-run-{run}",
        )
        generation = time.perf_counter() - started
        started = time.perf_counter()
        validate_partition_package(package)
        validation = validate_partition_group(manifest, package_root=package, temp_directory=work_dir)
        global_validation = time.perf_counter() - started
        query_times = []
        query_rows = []
        for _ in range(20):
            started = time.perf_counter()
            query_rows = query_partition_group(
                manifest["partitions"], package_root=package,
                as_of="2025-01-01T00:00:00+00:00", instruments=["INS_L2B_000000"],
                start="2020-01-02", end="2020-01-02", limit=1000, prune=True,
            )
            query_times.append(time.perf_counter() - started)
        query_p50 = statistics.median(query_times)
        query_p95 = statistics.quantiles(query_times, n=20, method="inclusive")[18]

        catalog = PartitionGroupCatalog(work_dir / f"catalog-{run}.sqlite")
        group = catalog.create_group(
            manifest["package_id"], f"gv-{run}", f"request-{run}",
            manifest["expected_rows"], manifest["partition_count"],
            "a" * 64, manifest["schema_fingerprint"],
            global_manifest={"schema_version": 2, "generator": manifest["generator"]["name"], "seed": seed},
        )
        token = catalog.claim(group, "worker", 3600)
        for part in manifest["partitions"]:
            catalog.register_partition(
                group, token, partition_id=part["partition_id"], sequence=part["sequence"],
                row_count=part["row_count"], key_min=json.dumps(part["primary_key_min"]),
                key_max=json.dumps(part["primary_key_max"]), sha256=part["sha256"],
                byte_count=part["bytes"], schema_fingerprint=part["schema_fingerprint"],
                quality={"unit_status": "unknown", "pit_available_at_status": "unknown"},
                object_path=part["path"],
            )
            catalog.validate_partition(group, token, part["partition_id"])
        catalog.advance(group, token, "PARTITIONS_VALIDATED")
        catalog.advance(group, token, "GLOBAL_VALIDATED")
        started = time.perf_counter()
        first_manifest = catalog.publish(group, token)
        publish = time.perf_counter() - started
        started = time.perf_counter()
        if catalog.publish(group, token) != first_manifest:
            raise ValueError("IDEMPOTENT_REPUBLISH_MISMATCH")
        duplicate_publish = time.perf_counter() - started
        package_bytes = sum(path.stat().st_size for path in package.iterdir() if path.is_file())
        parquet_bytes = sum((package / part["path"]).stat().st_size for part in manifest["partitions"])
        source_bytes = sum(part["source_bytes"] for part in manifest["partitions"])
        peak_staging_bytes = 0
        completed_parquet_bytes = 0
        for part in manifest["partitions"]:
            peak_staging_bytes = max(peak_staging_bytes, completed_parquet_bytes + part["source_bytes"] + part["bytes"])
            completed_parquet_bytes += part["bytes"]
        results.append({
            "run": run, "package_id": manifest["package_id"], "seed": seed,
            "rows": rows, "partition_count": manifest["partition_count"],
            "generation_seconds": round(generation, 4),
            "global_validation_seconds": round(global_validation, 4),
            "query_p50_seconds": round(query_p50, 5), "query_p95_seconds": round(query_p95, 5),
            "query_rows": len(query_rows),
            "catalog_publish_seconds": round(publish, 5),
            "idempotent_republish_seconds": round(duplicate_publish, 5),
            "parquet_bytes": parquet_bytes, "package_bytes": package_bytes,
            "source_csv_bytes": source_bytes,
            "estimated_peak_staging_bytes": peak_staging_bytes,
            "compression_ratio_csv_to_parquet": round(source_bytes / parquet_bytes, 4),
            "peak_process_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "verified_rows": validation["row_count"],
        })
    report = {
        "commit": commit, "python": sys.version.split()[0], "duckdb": duckdb.__version__,
        "platform": platform.platform(), "seed": seed,
        "parameters": {"rows": rows, "partition_rows": partition_rows, "runs": runs},
        "runs": results,
        "summary": {
            field: {"median": statistics.median(item[field] for item in results),
                    "min": min(item[field] for item in results),
                    "max": max(item[field] for item in results)}
            for field in ("generation_seconds", "global_validation_seconds", "query_p50_seconds", "query_p95_seconds",
                          "catalog_publish_seconds", "idempotent_republish_seconds", "parquet_bytes", "package_bytes", "source_csv_bytes",
                          "estimated_peak_staging_bytes", "compression_ratio_csv_to_parquet", "peak_process_rss_kib")
        },
        "scope": "isolated synthetic partition prototype; not Center application ingestion acceptance",
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--rows", type=int, default=5_000_000)
    parser.add_argument("--seed", type=int, default=320054)
    parser.add_argument("--partition-rows", type=int, default=1_000_000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run_benchmark(args.work_dir, runs=args.runs, rows=args.rows,
                           seed=args.seed, partition_rows=args.partition_rows)
    encoded = json.dumps(report, sort_keys=True, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")


if __name__ == "__main__":
    main()
