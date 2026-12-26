"""Supplemental owner-only SHA-256 fingerprints for individual raw DAY records."""
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat

from .catalog import external_root
from .tdx import DAY


def _private_target(path: Path, repo: Path, source: Path) -> Path:
    target = Path(path).expanduser()
    if not target.is_absolute() or target.is_symlink():
        raise ValueError("FINGERPRINT_OUTPUT_ABSOLUTE_REQUIRED")
    resolved = target.resolve(strict=False)
    if resolved.is_relative_to(repo) or resolved.is_relative_to(source):
        raise ValueError("FINGERPRINT_OUTPUT_PRIVATE_EXTERNAL_REQUIRED")
    parent = target.parent.resolve(strict=True)
    metadata = parent.stat()
    if metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) & 0o077:
        raise ValueError("FINGERPRINT_DIRECTORY_PERMISSIONS")
    return parent / target.name


def _read_report(path: Path, repo: Path) -> tuple[dict, str]:
    if path.is_symlink() or path.expanduser().resolve(strict=False).is_relative_to(repo):
        raise ValueError("FINGERPRINT_REPORT_PRIVATE_REQUIRED")
    resolved = path.resolve(strict=True)
    if not resolved.is_file():
        raise ValueError("FINGERPRINT_REPORT_REQUIRED")
    h = hashlib.sha256()
    with resolved.open("rb") as stream:
        raw = stream.read(32 * 1024 * 1024 + 1)
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError("FINGERPRINT_REPORT_LIMIT")
    h.update(raw)
    report = json.loads(raw)
    if not isinstance(report, dict):
        raise ValueError("FINGERPRINT_REPORT_SCHEMA")
    return report, h.hexdigest()


def _open_source(path: Path):
    if path.is_symlink():
        raise ValueError("FINGERPRINT_SOURCE_SYMLINK")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    metadata = os.fstat(fd)
    if (not stat.S_ISREG(metadata.st_mode) or metadata.st_size <= 0
            or metadata.st_size > 64 * 1024**2 or metadata.st_size % DAY.size):
        os.close(fd)
        raise ValueError("FINGERPRINT_SOURCE_LAYOUT")
    return fd, metadata


def create_private_record_fingerprints(source_root: Path, row_audit_report: Path,
                                       output_gzip: Path, output_manifest: Path,
                                       *, repo_root: Path, audit_batch_id: str) -> dict:
    """Write per-row SHA-256 JSONL+gzip and a private manifest, without editing reports.

    Each row hash covers exactly the original 32 bytes. The row ordinal is the
    zero-based source order; the referenced row-audit report binds each source
    symbol to its original file fingerprint and relative file name.
    """
    repo = Path(repo_root).resolve(strict=True)
    source = external_root(source_root)
    if not re.fullmatch(r"tdx-raw-[a-f0-9]{32}", audit_batch_id or ""):
        raise ValueError("FINGERPRINT_BATCH_ID")
    target = _private_target(output_gzip, repo, source)
    manifest_target = _private_target(output_manifest, repo, source)
    if target == manifest_target:
        raise ValueError("FINGERPRINT_OUTPUT_COLLISION")
    report, report_sha = _read_report(Path(row_audit_report).expanduser(), repo)
    files = report.get("file_results")
    if (report.get("status") != "PASS" or not isinstance(files, dict)
            or report.get("row_differences") != 0):
        raise ValueError("FINGERPRINT_AUDIT_NOT_PASSED")
    if target.exists() or manifest_target.exists():
        raise FileExistsError("FINGERPRINT_OUTPUT_EXISTS")
    created = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    target_created = True
    manifest_created = False
    total_rows = 0
    file_count = 0
    try:
        with os.fdopen(fd, "wb") as raw_output:
            with gzip.GzipFile(fileobj=raw_output, mode="wb", mtime=0) as compressed:
                compressed.write((json.dumps({"kind": "header", "schema_version": 1,
                                              "audit_batch_id": audit_batch_id,
                                              "fingerprint": "SHA256_OF_EXACT_RAW_DAY_RECORD_BYTES",
                                              "record_bytes": DAY.size}, sort_keys=True) + "\n").encode())
                for symbol, item in sorted(files.items()):
                    if not isinstance(item, dict) or item.get("status") != "PASS":
                        raise ValueError("FINGERPRINT_FILE_AUDIT_STATUS")
                    relative = item.get("relative_path")
                    rel = PurePosixPath(relative) if isinstance(relative, str) else None
                    if rel is None or rel.is_absolute() or ".." in rel.parts or not rel.parts:
                        raise ValueError("FINGERPRINT_SOURCE_RELATIVE_PATH")
                    path = source.joinpath(*rel.parts)
                    resolved = path.resolve(strict=True)
                    if not resolved.is_relative_to(source) or resolved.is_relative_to(repo):
                        raise ValueError("FINGERPRINT_SOURCE_PATH_ESCAPE")
                    parent = path.parent
                    while parent != source and parent.is_relative_to(source):
                        if parent.is_symlink():
                            raise ValueError("FINGERPRINT_SOURCE_SYMLINK")
                        parent = parent.parent
                    path = resolved
                    fd_in, before = _open_source(path)
                    file_hash = hashlib.sha256()
                    count = 0
                    try:
                        while True:
                            record = os.read(fd_in, DAY.size)
                            if not record:
                                break
                            if len(record) != DAY.size:
                                raise ValueError("FINGERPRINT_SOURCE_CHANGED")
                            file_hash.update(record)
                            line = {"source_symbol": symbol, "source_row": count,
                                    "record_sha256": hashlib.sha256(record).hexdigest()}
                            compressed.write((json.dumps(line, sort_keys=True, separators=(",", ":")) + "\n").encode())
                            count += 1
                        after = os.fstat(fd_in)
                    finally:
                        os.close(fd_in)
                    identity = lambda value: (value.st_dev, value.st_ino, value.st_size,
                                              value.st_mtime_ns, value.st_ctime_ns)
                    if (identity(before) != identity(after)
                            or file_hash.hexdigest() != item.get("source_sha256")
                            or count != item.get("records")):
                        raise ValueError("FINGERPRINT_SOURCE_MISMATCH")
                    total_rows += count
                    file_count += 1
            raw_output.flush()
            os.fsync(raw_output.fileno())
        if total_rows != report.get("records_compared") or file_count != report.get("imported_files"):
            raise ValueError("FINGERPRINT_TOTAL_MISMATCH")
        artifact_hash = hashlib.sha256()
        with target.open("rb") as artifact_stream:
            for block in iter(lambda: artifact_stream.read(1024 * 1024), b""):
                artifact_hash.update(block)
        manifest = {"schema_version": 1, "audit_batch_id": audit_batch_id,
                    "created_at_utc": created, "record_hash_algorithm": "SHA-256",
                    "record_encoding": "exact source DAY bytes; one line per source row",
                    "record_bytes": DAY.size, "source_file_count": file_count,
                    "record_count": total_rows,
                    "row_audit_report": {"name": Path(row_audit_report).name, "sha256": report_sha},
                    "fingerprint_artifact": {"name": target.name, "sha256": artifact_hash.hexdigest()},
                    "source_data_uploaded": False}
        manifest_fd = os.open(manifest_target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        manifest_created = True
        with os.fdopen(manifest_fd, "w", encoding="utf-8") as stream:
            json.dump(manifest, stream, sort_keys=True, ensure_ascii=False, indent=2)
            stream.write("\n"); stream.flush(); os.fsync(stream.fileno())
        return manifest
    except Exception:
        if target_created:
            try:
                target.unlink()
            except OSError:
                pass
        if manifest_created:
            try:
                manifest_target.unlink()
            except OSError:
                pass
        raise
