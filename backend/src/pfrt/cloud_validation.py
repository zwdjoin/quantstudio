"""Deterministic, synthetic-only Cloud Validation package builder and verifier.

This module packages public structure contracts and existing synthetic fixtures. It
does not discover or read a data root, and it never uploads or mutates package input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import subprocess
import tempfile
import random
from datetime import datetime, timezone

VERSION = "cloud-validator-v1"
FORMAT_VERSION = "1"
SEED = 320032
M11_FIXTURE_SHA256 = "7fef5a6378328810cc62df731b30155842195c1c66cf7ebd56d816e3b844c2ce"
ALLOWLIST = {
    "packages/contracts/schema-v1.json": "schema-only",
    "packages/contracts/market-schema-v1.json": "schema-only",
    "packages/contracts/openapi-v1.json": "schema-only",
    "packages/contracts/market-openapi-v1.json": "schema-only",
    "fixtures/financial_golden/m11.json": "synthetic",
}
def synthetic_cases(seed: int = SEED) -> dict:
    rng = random.Random(seed)
    base = 10 + rng.randrange(1, 100) / 100
    return {
    "classification": "synthetic",
    "seed": SEED,
    "cases": [
        {"id": "normal", "instrument_id": "SYN_XSHG_000001", "exchange": "XSHG", "listing_status": "LISTED", "trade_date": "2024-01-02", "open": str(base), "high": str(base + 1), "low": str(base - 1), "close": str(base + 0.5), "quality": "VALID", "source": "synthetic-provider-a", "version": "SYN_VERSION_1", "pit_available_at": "2024-01-02T07:01:00Z"},
        {"id": "invalid_ohlc", "instrument_id": "SYN_XSHE_000002", "exchange": "XSHE", "listing_status": "LISTED", "trade_date": "2024-01-03", "open": "10", "high": "9", "low": "8", "close": "8.5", "quality": "QUARANTINED", "source": "synthetic-provider-a", "version": "SYN_VERSION_1", "pit_available_at": "2024-01-03T07:01:00Z"},
        {"id": "duplicate_revision", "instrument_id": "SYN_XSHG_000001", "trade_date": "2024-01-02", "revision": 2, "close": "10.75", "available_at": "2024-01-04T07:01:00Z", "source": "synthetic-provider-a", "version": "SYN_VERSION_2", "quality": "VALID"},
        {"id": "source_conflict", "instrument_id": "SYN_XSHE_000002", "trade_date": "2024-01-03", "source": "synthetic-provider-b", "close": "8.4", "quality": "QUARANTINED", "version": "SYN_VERSION_2"},
        {"id": "unknown_unit", "instrument_id": "SYN_XSHG_000001", "field": "revenue", "unit": "UNKNOWN", "quality": "QUARANTINED", "pit_eligible": False},
        {"id": "unknown_pit", "instrument_id": "SYN_XSHE_000002", "field": "revenue", "unit": "CNY", "available_at": None, "pit_eligible": False},
        {"id": "xbse_code_shape", "instrument_id": "SYN_XBSE_000003", "exchange": "XBSE", "code": "SYN_830001", "listing_status": "LISTED"},
        {"id": "delisted_security", "instrument_id": "SYN_XSHG_000004", "exchange": "XSHG", "listing_status": "DELISTED", "delisted_on": "2024-01-04", "effective_as_of": "2024-01-05"},
        {"id": "missing_observation", "instrument_id": "SYN_XSHE_000002", "trade_date": "2024-01-04", "status": "MISSING", "close": None, "quality": "QUARANTINED"},
    ],
    }

_SECRET = re.compile(r"(?i)(?:[\"']?(?:api[_-]?key|access[_-]?token|token|password|secret|client[_-]?secret|private[_-]?key)[\"']?\s*[:=]\s*[\"']?[^\s,}\"']{8,}|(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,}|sk-[A-Za-z0-9_-]{24,}|Bearer\s+[A-Za-z0-9._~-]{12,}))")
_ABS_PATH = re.compile(r"(?:^|[\s\"'=])(?:/(?:Users|home|root|tmp|var|private|Volumes|mnt|workspace|opt)/[^\s\"']+|[A-Za-z]:\\(?:Users|home|Documents)\\[^\s\"']+)")


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _safe_rel(name: str) -> PurePosixPath:
    p = PurePosixPath(name)
    if p.is_absolute() or not p.parts or any(x in ("", ".", "..") for x in p.parts) or "\\" in name:
        raise ValueError("UNSAFE_MANIFEST_PATH")
    return p


def _scan(path: Path, classification: str) -> None:
    if classification not in {"synthetic", "schema-only"}:
        raise ValueError("UNKNOWN_CLASSIFICATION")
    raw = path.read_bytes()
    if _SECRET.search(raw.decode("utf-8", "ignore")):
        raise ValueError("CREDENTIAL_PATTERN")
    if _ABS_PATH.search(raw.decode("utf-8", "ignore")):
        raise ValueError("LOCAL_PATH_PATTERN")


def _runtime_sqlite_ddl() -> str:
    from pfrt.datasets.store import CATALOG_DDL as STORE_DDL
    from pfrt.datasets.day_store import CATALOG_DDL as DAY_DDL
    return "-- Reused runtime catalog DDL.\n" + ";\n".join((*STORE_DDL, *DAY_DDL)) + ";\n"


SMOKE_SQL = "-- Synthetic-only package contract smoke query.\nSELECT id, quality FROM level1_cases ORDER BY id;\n"


def build(repo: Path, destination: Path) -> dict:
    repo = repo.resolve(strict=True)
    source_commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        raise ValueError("SOURCE_COMMIT_INVALID")
    destination = destination.absolute()
    if destination.exists():
        if destination.is_symlink() or not destination.is_dir() or any(destination.iterdir()):
            raise ValueError("OUTPUT_MUST_BE_EMPTY_DIRECTORY")
    else:
        destination.mkdir(parents=True)
    files = []
    for name, classification in sorted(ALLOWLIST.items()):
        source = repo / name
        if source.is_symlink() or not source.is_file():
            raise ValueError("ALLOWLIST_SOURCE_INVALID")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        _scan(target, classification)
        files.append({"path": name, "bytes": target.stat().st_size, "sha256": _sha(target), "classification": classification})
    (destination / "schema").mkdir(exist_ok=True)
    (destination / "schema/sqlite-schema.sql").write_text(_runtime_sqlite_ddl(), encoding="utf-8")
    (destination / "schema/data-dictionary.json").write_text(json.dumps({
        "source": "packages/contracts/market-schema-v1.json",
        "classification": "schema-only",
        "datasets": {"Bars": ["instrument_id", "start", "end", "as_of", "price_view", "anchor"], "BarRow": ["trade_date", "open", "high", "low", "close", "volume", "turnover", "source", "quality"]},
        "semantics": {"instrument_id": "stable synthetic security identifier", "trade_date": "market-local session date", "available_at": "PIT visibility timestamp; null is ineligible", "unit": "explicit financial unit; UNKNOWN remains quarantined", "quality": "VALID or quarantined state"},
    }, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (destination / "schema/provider-contracts.json").write_text(json.dumps({
        "classification": "schema-only", "source_files": ["backend/src/pfrt/datasets/provider.py", "backend/src/pfrt/datasets/registry.py", "backend/src/pfrt/market/task_queue.py", "backend/src/pfrt/datasets/center.py"],
        "authorization": ["provider_id", "license_id", "datasets", "verified", "synthetic", "evidence_sha256", "approved_by", "expires_at", "raw_retention_allowed"],
        "legacy_provider_runtime": {"protocol_fields": ["authorization"], "fetch": ["kind", "start", "end"], "returns": "list"},
        "paged_registry_runtime": {"data_request": ["dataset", "instruments", "start", "end", "frequency", "cursor", "batch_size"], "data_batch": ["records", "source", "license", "fetched_at", "next_cursor", "provenance"], "provider_method": "fetch_page(request)"},
        "worker": {"queue_states": ["queued", "running", "paused", "succeeded", "failed", "cancelled"], "lease_and_cancel": "TaskQueue.claim/heartbeat/cancel/finish"},
        "publication": {"entrypoint": "Center.publish_request", "versioning": "immutable snapshot", "idempotency": "request id and input hash"},
    }, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (destination / "schema/migrations.json").write_text(json.dumps({"classification": "schema-only", "schema_contracts": ["packages/contracts/schema-v1.json", "packages/contracts/market-schema-v1.json"], "database_migrations": [], "note": "No migration files are declared by the current data-center runtime."}, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (destination / "fixtures").mkdir(exist_ok=True)
    cases = synthetic_cases()
    (destination / "fixtures/level1-cases.synthetic.json").write_text(json.dumps(cases, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (destination / "README.md").write_text(
        "# QuantStudio synthetic cloud validation package\n\n"
        "This package contains schema-only contracts and deterministic synthetic fixtures. "
        "It does not represent real market-data acceptance.\n\n"
        "Build: `python -m pfrt.cloud_validation build --repo . --output <empty-directory>`\n\n"
        "Validate: `python -m pfrt.cloud_validation validate <package> --report <path-outside-package>`\n\n"
        "The validator reads package files only and writes its report outside the package. It does not upload data.\n",
        encoding="utf-8")
    (destination / "queries").mkdir(exist_ok=True)
    (destination / "queries/smoke.sql").write_text(SMOKE_SQL, encoding="utf-8")
    (destination / "expected/smoke-results.json").parent.mkdir(exist_ok=True)
    (destination / "expected/smoke-results.json").write_text(json.dumps({"classification": "synthetic", "case_count": len(cases["cases"]), "expected_rows": [[c["id"], c.get("quality", "UNKNOWN")] for c in sorted(cases["cases"], key=lambda x: x["id"])], "unknown_unit_pit_eligible": False, "unknown_time_pit_eligible": False}, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    for name in ("README.md", "schema/sqlite-schema.sql", "schema/data-dictionary.json", "schema/provider-contracts.json", "schema/migrations.json", "queries/smoke.sql", "expected/smoke-results.json", "fixtures/level1-cases.synthetic.json"):
        path = destination / name
        classification = "schema-only" if name.startswith("schema/") or name.startswith("queries/") or name == "README.md" else "synthetic"
        _scan(path, classification)
        rows = len(cases["cases"]) if name.endswith("synthetic.json") else None
        files.append({"path": name, "bytes": path.stat().st_size, "sha256": _sha(path), "classification": classification, **({"rows": rows} if rows is not None else {})})
    files = sorted(files, key=lambda x: x["path"])
    manifest = {
        "format_version": FORMAT_VERSION,
        "package_id": hashlib.sha256(json.dumps({"files": files, "source_commit": source_commit, "seed": SEED}, sort_keys=True).encode()).hexdigest()[:24],
        "created_at": "1970-01-01T00:00:00Z",
        "source_commit": source_commit,
        "schema_version": 2,
        "fixture_schema_version": 1,
        "profile": {"levels": [0, 1], "record_count": len(cases["cases"])},
        "classification": "synthetic-and-schema-only",
        "license_policy": {"policy_version": "synthetic-only-v1", "allowed": ["schema-only", "synthetic"], "prohibited": ["real-market-data", "credentials", "personal-paths"]},
        "generator": {"version": VERSION, "seed": SEED, "profile": "level-0-1"},
        "files": files,
        "validation": [{"name": "package-integrity", "version": VERSION, "status": "built"}],
        "limitations": ["Synthetic contract validation only; this is not real financial data acceptance.", "No file upload or network transfer is performed."],
    }
    manifest_path = destination / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    _scan(manifest_path, "schema-only")
    return manifest


def _verify_manifest(root: Path) -> tuple[dict, list[dict]]:
    manifest_path = root / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("MANIFEST_MISSING")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("format_version") != FORMAT_VERSION or manifest.get("classification") != "synthetic-and-schema-only":
        raise ValueError("MANIFEST_CONTRACT")
    listed = manifest.get("files")
    if not isinstance(listed, list) or not listed:
        raise ValueError("MANIFEST_FILES")
    paths = set()
    for item in listed:
        rel = _safe_rel(item.get("path", ""))
        if str(rel) in paths or item.get("classification") not in ("synthetic", "schema-only"):
            raise ValueError("MANIFEST_ENTRY")
        paths.add(str(rel))
        target = root.joinpath(*rel.parts)
        if target.is_symlink() or not target.is_file() or not target.resolve().is_relative_to(root.resolve()):
            raise ValueError("MANIFEST_PATH_ESCAPE")
        if target.stat().st_size != item.get("bytes") or _sha(target) != item.get("sha256"):
            raise ValueError("MANIFEST_HASH_MISMATCH")
        _scan(target, item["classification"])
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p.name != "manifest.json"}
    if actual != paths:
        raise ValueError("UNKNOWN_PACKAGE_FILE")
    _scan(manifest_path, "schema-only")
    if not re.fullmatch(r"[0-9a-f]{40}", str(manifest.get("source_commit", ""))):
        raise ValueError("SOURCE_COMMIT_INVALID")
    identity = hashlib.sha256(json.dumps({"files": listed, "source_commit": manifest["source_commit"], "seed": manifest.get("generator", {}).get("seed")}, sort_keys=True).encode()).hexdigest()[:24]
    if manifest.get("package_id") != identity:
        raise ValueError("PACKAGE_ID_MISMATCH")
    expected_classes = {**ALLOWLIST, "schema/sqlite-schema.sql": "schema-only", "schema/data-dictionary.json": "schema-only", "schema/provider-contracts.json": "schema-only", "schema/migrations.json": "schema-only", "queries/smoke.sql": "schema-only", "expected/smoke-results.json": "synthetic", "fixtures/level1-cases.synthetic.json": "synthetic", "README.md": "schema-only"}
    for item in listed:
        if expected_classes.get(item["path"]) != item["classification"]:
            raise ValueError("CLASSIFICATION_PROVENANCE")
        if item["path"] == "schema/sqlite-schema.sql" and (root / item["path"]).read_text(encoding="utf-8") != _runtime_sqlite_ddl():
            raise ValueError("UNTRUSTED_SQLITE_DDL")
        if item["path"] == "queries/smoke.sql" and (root / item["path"]).read_text(encoding="utf-8") != SMOKE_SQL:
            raise ValueError("UNTRUSTED_SMOKE_SQL")
        if item["path"] == "fixtures/financial_golden/m11.json":
            payload = json.loads((root / item["path"]).read_text(encoding="utf-8"))
            if _sha(root / item["path"]) != M11_FIXTURE_SHA256 or payload.get("synthetic") is not True or payload.get("payload", {}).get("source") != "synthetic-m11" or payload.get("payload", {}).get("license") != "project-test-only":
                raise ValueError("FIXTURE_PROVENANCE")
    return manifest, listed


def _validate_sqlite_schema(root: Path) -> dict:
    ddl = (root / "schema/sqlite-schema.sql").read_text(encoding="utf-8")
    if ddl != _runtime_sqlite_ddl():
        raise ValueError("UNTRUSTED_SQLITE_DDL")
    from pfrt.datasets.store import Store
    with tempfile.TemporaryDirectory() as td:
        store = Store(Path(td) / "contract-store")
        with store.db() as actual:
            actual_schema = {name: actual.execute(f"pragma table_info('{name}')").fetchall() for name in ("snapshots", "refs")}
            actual_fk = actual.execute("pragma foreign_key_list('refs')").fetchall()
        with sqlite3.connect(":memory:") as db:
            db.executescript(ddl)
            tables = {r[0] for r in db.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'")}
            # Center now adds global-version control tables to the shared Store
            # catalog. Validate the stable runtime Store/Day schema tables here;
            # Center lifecycle tables are covered by the Center contract tests.
            expected = {"snapshots", "refs", "visible_versions", "day_versions", "day_parts",
                        "day_active_version", "day_import_events", "day_import_runs",
                        "day_version_events", "task_publications"}
            if tables != expected:
                raise ValueError("SQLITE_SCHEMA_MISMATCH")
            for name, rows in actual_schema.items():
                if db.execute(f"pragma table_info('{name}')").fetchall() != rows:
                    raise ValueError("SQLITE_SCHEMA_MISMATCH")
            if db.execute("pragma foreign_key_list('refs')").fetchall() != actual_fk:
                raise ValueError("SQLITE_SCHEMA_MISMATCH")
    return {"tables": sorted(tables)}


def _validate_parquet_schema(root: Path) -> dict:
    from pfrt.datasets.store import Store
    from pfrt.datasets.day_store import SCHEMA as DAY_SCHEMA
    source = json.loads((root / "fixtures/financial_golden/m11.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as td:
        store = Store(Path(td) / "synthetic-store")
        version = store.publish(source["payload"])
        entry = store.manifest(version)["files"]["facts"]
        path = store.path(entry["path"])
        with store.db() as db:
            tables = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
        import duckdb
        with duckdb.connect() as db:
            cols = db.execute("describe select * from read_parquet(?)", [str(path)]).fetchall()
            day_sql = ",".join(f'"{name}" {kind}' for name, kind in DAY_SCHEMA.items())
            day_path = Path(td) / "synthetic-day.parquet"
            db.execute(f"create table synthetic_day({day_sql})")
            db.execute("insert into synthetic_day values ('sh000001',0,'20240102',100,110,90,105,1.5,100,0,'UNCHECKED_UNITS')")
            db.execute(f"copy synthetic_day to '{day_path}' (format parquet)")
            day_cols = db.execute("describe select * from read_parquet(?)", [str(day_path)]).fetchall()
    expected = {"instrument_id": "VARCHAR", "period_end": "VARCHAR", "statement": "VARCHAR", "scope": "VARCHAR", "field": "VARCHAR", "value": "VARCHAR", "currency": "VARCHAR", "unit": "VARCHAR", "source": "VARCHAR", "published_at": "VARCHAR", "available_at": "VARCHAR", "revision": "BIGINT"}
    observed = {r[0]: r[1].upper() for r in cols}
    if observed != expected:
        raise ValueError("PARQUET_SCHEMA_MISMATCH")
    observed_day = {r[0]: r[1].upper() for r in day_cols}
    expected_day = {name: kind.upper() for name, kind in DAY_SCHEMA.items()}
    if observed_day != expected_day:
        raise ValueError("RAW_PARQUET_SCHEMA_MISMATCH")
    if not {"snapshots", "refs"}.issubset(tables):
        raise ValueError("SQLITE_SCHEMA_MISMATCH")
    return {"standardized_fixture_columns": observed, "raw_day_columns": observed_day, "sqlite_tables": sorted(tables)}


def _validate_smoke_query(root: Path, cases: dict) -> dict:
    import duckdb
    sql = (root / "queries/smoke.sql").read_text(encoding="utf-8")
    if sql != SMOKE_SQL:
        raise ValueError("UNTRUSTED_SMOKE_SQL")
    expected = json.loads((root / "expected/smoke-results.json").read_text(encoding="utf-8"))
    by_id = {x["id"]: x for x in cases["cases"]}
    expected_contract = {"classification": "synthetic", "case_count": len(cases["cases"]), "expected_rows": [[c["id"], c.get("quality", "UNKNOWN")] for c in sorted(cases["cases"], key=lambda x: x["id"])], "unknown_unit_pit_eligible": by_id["unknown_unit"].get("pit_eligible") is not False, "unknown_time_pit_eligible": by_id["unknown_pit"].get("pit_eligible") is not False}
    if expected != expected_contract:
        raise ValueError("SMOKE_EXPECTATION_COUNT")
    with duckdb.connect() as db:
        db.execute("create table level1_cases(id varchar, quality varchar)")
        db.executemany("insert into level1_cases values (?,?)", [(c["id"], c.get("quality", "UNKNOWN")) for c in cases["cases"]])
        rows = [list(row) for row in db.execute(sql).fetchall()]
    if rows != expected.get("expected_rows"):
        raise ValueError("SMOKE_QUERY_RESULT")
    return {"rows": len(rows), "expected_rows": rows}


def validate(package: Path, report_path: Path | None = None) -> dict:
    root = package.resolve(strict=True)
    if report_path is not None:
        if report_path.is_symlink():
            raise ValueError("REPORT_SYMLINK")
        report_abs = report_path.resolve(strict=False)
        if report_abs == root or root in report_abs.parents:
            raise ValueError("REPORT_MUST_BE_OUTSIDE_PACKAGE")
    before = {p.relative_to(root).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns, _sha(p)) for p in root.rglob("*") if p.is_file()}
    manifest, listed = _verify_manifest(root)
    cases = json.loads((root / "fixtures/level1-cases.synthetic.json").read_text(encoding="utf-8"))
    if cases != synthetic_cases(manifest.get("generator", {}).get("seed")):
        raise ValueError("SYNTHETIC_REGENERATION_MISMATCH")
    ids = [c.get("id") for c in cases.get("cases", [])]
    required = {"normal", "invalid_ohlc", "duplicate_revision", "source_conflict", "unknown_unit", "unknown_pit", "xbse_code_shape", "delisted_security", "missing_observation"}
    if set(ids) != required or len(ids) != len(set(ids)):
        raise ValueError("LEVEL1_CASES")
    by_id = {c["id"]: c for c in cases["cases"]}
    normal = by_id["normal"]
    if not (float(normal["low"]) <= min(float(normal["open"]), float(normal["close"])) <= max(float(normal["open"]), float(normal["close"])) <= float(normal["high"])) or normal["quality"] != "VALID":
        raise ValueError("OHLC_VALID_CASE")
    invalid = by_id["invalid_ohlc"]
    if not float(invalid["high"]) < float(invalid["open"]) or invalid["quality"] != "QUARANTINED":
        raise ValueError("OHLC_QUARANTINE_CASE")
    if normal["instrument_id"] != "SYN_XSHG_000001" or normal["exchange"] != "XSHG" or normal["listing_status"] != "LISTED":
        raise ValueError("SECURITY_CONTRACT_CASE")
    xbse = by_id["xbse_code_shape"]
    delisted = by_id["delisted_security"]
    missing = by_id["missing_observation"]
    if xbse.get("exchange") != "XBSE" or not xbse.get("code", "").startswith("SYN_"):
        raise ValueError("XBSE_SECURITY_CASE")
    if delisted.get("listing_status") != "DELISTED" or delisted.get("effective_as_of") <= delisted.get("delisted_on"):
        raise ValueError("DELISTED_SECURITY_CASE")
    if missing.get("status") != "MISSING" or missing.get("close") is not None or missing.get("quality") != "QUARANTINED":
        raise ValueError("MISSING_DATA_CASE")
    revised = by_id["duplicate_revision"]
    if revised["revision"] <= 1 or revised["version"] == normal["version"] or revised["available_at"] <= normal["pit_available_at"]:
        raise ValueError("VERSION_REVISION_CASE")
    conflict = by_id["source_conflict"]
    if conflict["source"] == by_id["invalid_ohlc"]["source"] or conflict["version"] != revised["version"]:
        raise ValueError("SOURCE_CONFLICT_CASE")
    if by_id["unknown_unit"].get("pit_eligible") is not False or by_id["unknown_unit"].get("quality") != "QUARANTINED":
        raise ValueError("UNKNOWN_UNIT_GUARD")
    pit = next(c for c in cases["cases"] if c["id"] == "unknown_pit")
    if pit.get("available_at") is not None or pit.get("pit_eligible") is not False:
        raise ValueError("PIT_UNKNOWN_GUARD")
    if not all(x.get("classification") in {"synthetic", "schema-only"} for x in listed):
        raise ValueError("CLASSIFICATION_GUARD")
    checks = [{"name": "manifest-sha256-and-paths", "status": "passed", "files": len(listed)},
              {"name": "sqlite-schema", "status": "passed", "result": _validate_sqlite_schema(root)},
              {"name": "parquet-schema", "status": "passed", "result": _validate_parquet_schema(root)},
              {"name": "synthetic-smoke-query", "status": "passed", "result": _validate_smoke_query(root, cases)},
              {"name": "security-classification-scan", "status": "passed"},
              {"name": "level1-quality-and-pit-cases", "status": "passed", "cases": len(ids)}]
    after = {p.relative_to(root).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns, _sha(p)) for p in root.rglob("*") if p.is_file()}
    if before != after:
        raise ValueError("INPUT_MUTATED")
    report = {"package_id": manifest["package_id"], "source_commit": manifest["source_commit"], "validator_version": VERSION, "started_at": datetime.now(timezone.utc).isoformat(), "finished_at": datetime.now(timezone.utc).isoformat(), "checks": checks, "metrics": {"files": len(listed), "synthetic_cases": len(ids)}, "failures": [], "limitations": manifest["limitations"]}
    if report_path:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(report_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(report, sort_keys=True, indent=2) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p_build = sub.add_parser("build"); p_build.add_argument("--repo", type=Path, default=Path.cwd()); p_build.add_argument("--output", required=True, type=Path)
    p_validate = sub.add_parser("validate"); p_validate.add_argument("package", type=Path); p_validate.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = build(args.repo, args.output) if args.command == "build" else validate(args.package, args.report)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
