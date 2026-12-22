"""Sequential Level 2A benchmark using the real Center publication/query APIs."""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import statistics
import sys
import tempfile
import time
from pathlib import Path

from pfrt.cloud_validation_scale import GENERATOR_VERSION, build_payload, write_scale_package, read_scale_package
from pfrt.datasets.center import Center, Query

SEED = 320032
SIZES = (100_000, 1_000_000)


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    pos = (len(ordered) - 1) * pct
    low = int(pos)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def _measure(row_count: int, run: int, root: Path, seed: int) -> dict:
    payload_start = time.perf_counter()
    payload = build_payload(row_count, seed=seed)
    generation_seconds = time.perf_counter() - payload_start
    center_root = root / f"run-{run}"
    package_dir = root / f"package-{run}"
    source_commit = __import__("subprocess").check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    package_write_start = time.perf_counter()
    manifest = write_scale_package(payload, package_dir, seed=seed, source_commit=source_commit)
    package_write_seconds = time.perf_counter() - package_write_start
    del payload
    package_read_start = time.perf_counter()
    read_manifest, payload = read_scale_package(package_dir)
    package_read_seconds = time.perf_counter() - package_read_start
    if read_manifest["package_id"] != manifest["package_id"]:
        raise RuntimeError("SCALE_PACKAGE_ID_MISMATCH")
    center = Center(center_root)
    request_id = f"l2a-{row_count}-{seed}-{run}"
    publish_start = time.perf_counter()
    version = center.publish_request(payload, request_id)
    publish_seconds = time.perf_counter() - publish_start
    del payload

    query = Query(version=version, dataset="market_bar", as_of="2030-01-01T00:00:00Z", limit=row_count)
    query_start = time.perf_counter()
    rows = center.fetch(query, strict=True)
    query_seconds = time.perf_counter() - query_start
    if len(rows) != row_count:
        raise RuntimeError(f"QUERY_COUNT:{len(rows)}!={row_count}")
    del rows
    first = center.master(version).instruments("2020-01-02")[0]["instrument_id"]
    single_start = time.perf_counter()
    single = center.fetch(Query(version=version, dataset="market_bar", as_of="2030-01-01T00:00:00Z", instruments=[first], limit=1000), strict=True)
    single_seconds = time.perf_counter() - single_start
    if not single:
        raise RuntimeError("SINGLE_SECURITY_QUERY_EMPTY")
    all_instruments = center.master(version).instruments("2020-01-02")
    selected = all_instruments[:min(10, len(all_instruments))]
    ids = [item["instrument_id"] for item in selected]
    multi_start = time.perf_counter()
    multi = center.fetch(Query(version=version, dataset="market_bar", as_of="2030-01-01T00:00:00Z", instruments=ids, start="2020-01-02", end="2023-12-31", limit=min(row_count, 10000)), strict=True)
    multi_seconds = time.perf_counter() - multi_start
    if not multi:
        raise RuntimeError("MULTI_SECURITY_RANGE_QUERY_EMPTY")
    del single, multi

    reimport_start = time.perf_counter()
    repeated_version = center.publish_request(build_payload(row_count, seed=seed), request_id)
    reimport_seconds = time.perf_counter() - reimport_start
    if repeated_version != version:
        raise RuntimeError("IDEMPOTENT_REIMPORT_VERSION_MISMATCH")
    recovery_start = time.perf_counter()
    recovered = center.recover()
    recovery_seconds = time.perf_counter() - recovery_start
    if recovered["invalid"] or version not in recovered["committed"]:
        raise RuntimeError("RECOVERY_VALIDATION_FAILED")
    backup_dir = root / f"backup-{run}"
    backup_start = time.perf_counter()
    center.backup(backup_dir)
    backup = Center(backup_dir)
    backup_version = backup.latest_version()
    if backup_version != version or backup.manifest(version) != center.manifest(version):
        raise RuntimeError("BACKUP_VERIFY_FAILED")
    check_query = Query(version=version, dataset="market_bar", as_of="2030-01-01T00:00:00Z", instruments=[first], start="2020-01-02", end="2020-01-15", limit=100)
    if backup.fetch(check_query, strict=True) != center.fetch(check_query, strict=True):
        raise RuntimeError("BACKUP_QUERY_VERIFY_FAILED")
    restore_root = root / f"restore-{run}"
    restored = Center(restore_root)
    restore_start = time.perf_counter()
    restored.restore_missing(backup_dir)
    restore_seconds = time.perf_counter() - restore_start
    if restored.latest_version() != version or restored.manifest(version) != backup.manifest(version):
        raise RuntimeError("RESTORE_VERIFY_FAILED")
    if restored.fetch(check_query, strict=True) != backup.fetch(check_query, strict=True):
        raise RuntimeError("RESTORE_QUERY_VERIFY_FAILED")
    backup_seconds = time.perf_counter() - backup_start - restore_seconds

    files = [p for p in (center_root / "versions" / version).glob("*.parquet")]
    parquet_bytes = sum(p.stat().st_size for p in files)
    import resource
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_rss_bytes = usage * (1024 if sys.platform != "darwin" else 1)
    return {
        "run": run,
        "version": version,
        "package_id": manifest["package_id"],
        "package_bytes": sum(p.stat().st_size for p in package_dir.rglob("*") if p.is_file()),
        "package_read_seconds": package_read_seconds,
        "package_write_seconds": package_write_seconds,
        "center_disk_bytes": sum(p.stat().st_size for p in center_root.rglob("*") if p.is_file()),
        "generation_seconds": generation_seconds,
        "import_seconds": publish_seconds,
        "reimport_seconds": reimport_seconds,
        "query_seconds": query_seconds,
        "single_security_query_seconds": single_seconds,
        "multi_security_range_query_seconds": multi_seconds,
        "query_rows": row_count,
        "recovery_seconds": recovery_seconds,
        "backup_seconds": backup_seconds,
        "restore_seconds": restore_seconds,
        "peak_rss_bytes_process": peak_rss_bytes,
        "parquet_files": len(files),
        "parquet_bytes": parquet_bytes,
        "compressed_package_bytes": manifest["files"][0]["bytes"],
        "uncompressed_package_bytes": manifest["files"][0]["uncompressed_bytes"],
        "compression_ratio": manifest["files"][0]["uncompressed_bytes"] / manifest["files"][0]["bytes"],
    }


def _summary(samples: list[dict], key: str) -> dict:
    values = [float(s[key]) for s in samples]
    return {
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
        "range": max(values) - min(values),
        "p50": _percentile(values, 0.50),
        "p95": _percentile(values, 0.95),
    }


def _run_one_subprocess(size: int, run: int, seed: int) -> dict:
    code = """import json,tempfile,resource
from pathlib import Path
from pfrt.cloud_validation_benchmark import _measure
with tempfile.TemporaryDirectory(prefix='qs-l2a-center-') as td:
 print(json.dumps(_measure(SIZE,RUN,Path(td),SEED)))
""".replace("SIZE", str(size)).replace("RUN", str(run)).replace("SEED", str(seed))
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2]) + os.pathsep + env.get("PYTHONPATH", "")
    output = subprocess.check_output([sys.executable, "-c", code], env=env, text=True)
    sample = json.loads(output.strip().splitlines()[-1])
    sample["peak_rss_bytes_process"] = sample.pop("peak_rss_bytes_process")
    return sample


def run_benchmark(sizes: tuple[int, ...] = SIZES, repeats: int = 3, seed: int = SEED, output: Path | None = None) -> dict:
    if repeats < 3:
        raise ValueError("AT_LEAST_THREE_RUNS_REQUIRED")
    results = []
    for size in sizes:
        if size not in SIZES:
            raise ValueError("UNSUPPORTED_LEVEL2A_SIZE")
        samples = []
        for run in range(1, repeats + 1):
            samples.append(_run_one_subprocess(size, run, seed))
        metrics = {key: _summary(samples, key) for key in (
            "generation_seconds", "package_write_seconds", "package_read_seconds", "import_seconds", "reimport_seconds", "query_seconds",
            "single_security_query_seconds", "multi_security_range_query_seconds", "recovery_seconds", "backup_seconds", "restore_seconds", "peak_rss_bytes_process", "parquet_bytes", "package_bytes", "compression_ratio",
            "center_disk_bytes", "parquet_files")}
        results.append({"row_count": size, "samples": samples, "summary": metrics})
    try:
        import duckdb
        duckdb_version = duckdb.__version__
    except ImportError:
        duckdb_version = None
    try:
        import pyarrow
        pyarrow_version = pyarrow.__version__
    except ImportError:
        pyarrow_version = None
    report = {
        "benchmark": "QuantStudio Level 2A Center publication/query",
        "generator_version": GENERATOR_VERSION,
        "benchmark_commit": __import__("subprocess").check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "seed": seed,
        "repeats": repeats,
        "environment": {
            "python": platform.python_version(), "platform": platform.platform(),
            "duckdb": duckdb_version, "pyarrow": pyarrow_version,
            "cpu_count": os.cpu_count(), "rss_units": "bytes (process ru_maxrss)",
        },
        "results": results,
        "limitations": [
            "Synthetic data only; results do not represent real financial data acceptance.",
            "Compression ratio compares exact UTF-8 JSON uncompressed bytes with the package gzip member bytes.",
            "Recovery, backup and restore use dedicated temporary roots; every copy is queried and version/hash checked.",
        ],
    }
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, choices=SIZES, action="append")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(json.dumps(run_benchmark(tuple(args.rows or SIZES), args.repeats, args.seed, args.output), sort_keys=True))


if __name__ == "__main__":
    main()
