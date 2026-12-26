"""Create an owner-only link record for existing local TDX audit evidence."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import uuid


def _read_json(path: Path, repo: Path) -> tuple[dict, str]:
    if path.is_symlink():
        raise ValueError("AUDIT_ARTIFACT_SYMLINK")
    if path.expanduser().resolve(strict=False).is_relative_to(repo):
        raise ValueError("AUDIT_ARTIFACT_MUST_BE_PRIVATE")
    resolved = path.resolve(strict=True)
    if resolved.is_relative_to(repo) or not resolved.is_file():
        raise ValueError("AUDIT_ARTIFACT_MUST_BE_PRIVATE")
    h = hashlib.sha256()
    with resolved.open("rb") as stream:
        raw = stream.read(32 * 1024 * 1024 + 1)
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError("AUDIT_ARTIFACT_LIMIT")
    h.update(raw)
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("AUDIT_ARTIFACT_SCHEMA")
    return value, h.hexdigest()


def create_existing_tdx_batch(import_report: Path, row_audit_report: Path, output: Path,
                              *, repo_root: Path, audit_commit: str,
                              now: datetime | None = None) -> dict:
    """Link PR #99 reports without rescanning data or changing either report.

    The returned record contains detailed identifiers and report fingerprints and
    must remain owner-only outside the repository.
    """
    repo = Path(repo_root).resolve(strict=True)
    target = Path(output).expanduser()
    if not target.is_absolute() or target.is_symlink():
        raise ValueError("AUDIT_OUTPUT_ABSOLUTE_REQUIRED")
    parent = target.parent.resolve(strict=True)
    if target.resolve(strict=False).is_relative_to(repo) or parent.stat().st_uid != os.getuid():
        raise ValueError("AUDIT_OUTPUT_PRIVATE_EXTERNAL_REQUIRED")
    if stat.S_IMODE(parent.stat().st_mode) & 0o077:
        raise ValueError("AUDIT_DIRECTORY_PERMISSIONS")
    if not isinstance(audit_commit, str) or not re.fullmatch(r"[a-f0-9]{40}", audit_commit):
        raise ValueError("AUDIT_COMMIT_INVALID")
    imported, import_sha = _read_json(Path(import_report).expanduser(), repo)
    audited, audit_sha = _read_json(Path(row_audit_report).expanduser(), repo)
    result = imported.get("import_result")
    if not isinstance(result, dict) or audited.get("status") != "PASS":
        raise ValueError("AUDIT_NOT_PASSED")
    for key in ("version", "files", "records", "partitions"):
        expected = result.get(key) if key != "version" else result.get("version")
        actual = audited.get("version") if key == "version" else audited.get(
            {"files": "imported_files", "records": "records_compared", "partitions": None}[key])
        if key == "partitions":
            # The row-audit report does not duplicate partition count. Its link is
            # validated by the import report and the private immutable store.
            continue
        if expected != actual:
            raise ValueError("AUDIT_REPORTS_DO_NOT_MATCH")
    if audited.get("row_differences") != 0 or audited.get("standard_allowed") is not False \
            or audited.get("strict_pit_allowed") is not False:
        raise ValueError("AUDIT_SCOPE_INVALID")
    created = now or datetime.now(timezone.utc)
    if created.tzinfo is None:
        raise ValueError("AUDIT_TIMEZONE_REQUIRED")
    batch_id = "tdx-raw-" + uuid.uuid4().hex
    record = {
        "schema_version": 1,
        "audit_batch_id": batch_id,
        "record_kind": "RETROSPECTIVE_LINK_TO_EXISTING_EVIDENCE",
        "created_at_utc": created.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "audit_commit": audit_commit,
        "parser_implementation": "pfrt.datasets.tdx.DAY / pfrt.datasets.day_store",
        "parser_commit": audit_commit,
        "source_scope": "USER_AUTHORIZED_LOCAL_TDX_SNAPSHOT",
        "original_reports_unchanged": True,
        "raw_import_created_at_utc": imported.get("created_at_utc"),
        "source_inventory_created_at_utc": imported.get("source_inventory_created_at_utc"),
        "raw_snapshot": {
            "version": result["version"], "files": result["files"],
            "records": result["records"], "partitions": result["partitions"],
            "quarantined": result["quarantined"],
        },
        "independent_row_audit": {
            "status": audited["status"], "records_compared": audited["records_compared"],
            "row_differences": audited["row_differences"],
        },
        "private_artifacts": {
            "import_report": {"name": Path(import_report).name, "sha256": import_sha},
            "row_audit_report": {"name": Path(row_audit_report).name, "sha256": audit_sha},
        },
        "admission": {"standard_allowed": False, "strict_pit_allowed": False,
                      "field_semantics": "UNKNOWN_OR_SCOPED_PARTIAL",
                      "security_identity": "UNKNOWN", "calendar": "UNKNOWN",
                      "corporate_actions": "UNKNOWN"},
    }
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(record, stream, sort_keys=True, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        try:
            target.unlink()
        except OSError:
            pass
        raise
    return record
