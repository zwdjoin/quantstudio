"""Isolated SQLite catalog for synthetic multi-partition validation prototypes.

This module deliberately does not modify the production Center catalog. Files are
written and validated by callers; this catalog makes a complete partition group
visible atomically and fences expired workers from publishing stale results.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from contextlib import contextmanager
import re

STATES = ("PREPARING", "PARTITIONS_VALIDATED", "GLOBAL_VALIDATED", "PUBLISHED")
TERMINAL = ("FAILED", "ABORTED")
MAX_PARTITION_ROWS = 1_000_000


def _now():
    return datetime.now(timezone.utc)


def _stamp(value):
    return value.isoformat(timespec="microseconds")


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class PartitionGroupCatalog:
    """Durable group state and atomic publication for synthetic partitions only.

    The catalog stores metadata, not partition bytes. It must be created under a
    dedicated temporary test root. All public mutations use BEGIN IMMEDIATE and
    a monotonically increasing fencing token.
    """

    def __init__(self, db_path):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_symlink():
            raise ValueError("CATALOG_SYMLINK")
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS partition_groups(
                    group_id TEXT PRIMARY KEY,
                    package_id TEXT NOT NULL,
                    global_version_id TEXT NOT NULL UNIQUE,
                    request_id TEXT NOT NULL,
                    expected_rows INTEGER NOT NULL CHECK(expected_rows > 0),
                    expected_partitions INTEGER NOT NULL CHECK(expected_partitions > 0),
                    manifest_digest TEXT NOT NULL,
                    schema_fingerprint TEXT NOT NULL,
                    classification TEXT NOT NULL CHECK(classification='synthetic'),
                    state TEXT NOT NULL,
                    fencing_token INTEGER NOT NULL DEFAULT 0,
                    lease_owner TEXT,
                    lease_until TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    error_code TEXT
                );
                CREATE TABLE IF NOT EXISTS partition_refs(
                    group_id TEXT NOT NULL REFERENCES partition_groups(group_id),
                    partition_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    row_count INTEGER NOT NULL CHECK(row_count > 0),
                    key_min TEXT NOT NULL,
                    key_max TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    byte_count INTEGER NOT NULL CHECK(byte_count > 0),
                    schema_fingerprint TEXT NOT NULL,
                    object_path TEXT NOT NULL,
                    trade_date_min TEXT,
                    trade_date_max TEXT,
                    state TEXT NOT NULL,
                    quality_json TEXT NOT NULL,
                    PRIMARY KEY(group_id, partition_id),
                    UNIQUE(group_id, sequence)
                );
                CREATE TABLE IF NOT EXISTS published_versions(
                    global_version_id TEXT PRIMARY KEY,
                    group_id TEXT NOT NULL UNIQUE REFERENCES partition_groups(group_id),
                    manifest_json TEXT NOT NULL,
                    manifest_digest TEXT NOT NULL,
                    published_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS partition_refs_group_sequence
                    ON partition_refs(group_id, sequence);
            """)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA busy_timeout=30000")
        try:
            yield db
            if db.in_transaction:
                db.commit()
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _safe_metadata(metadata):
        """Keep a bounded manifest projection and reject path-shaped content."""
        if metadata is None:
            return {}
        if not isinstance(metadata, dict):
            raise ValueError("GLOBAL_METADATA")
        allowed = {"format_version", "source_commit", "schema_version", "generator", "seed", "parameters", "quality"}
        if set(metadata) - allowed:
            raise ValueError("GLOBAL_METADATA")
        def visit(value):
            if isinstance(value, dict):
                if any(any(part in str(key).lower() for part in ("path", "file", "root", "directory")) for key in value):
                    raise ValueError("GLOBAL_METADATA")
                for item in value.values():
                    visit(item)
            elif isinstance(value, (list, tuple)):
                for item in value:
                    visit(item)
            elif isinstance(value, str) and ("/" in value or "\\" in value or "~" in value):
                raise ValueError("GLOBAL_METADATA")
            elif value is not None and not isinstance(value, (str, int, float, bool)):
                raise ValueError("GLOBAL_METADATA")
        visit(metadata)
        return metadata

    @staticmethod
    def _check_digest(value, name):
        if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError(name)

    @staticmethod
    def _check_quality(value, sensitive_context=""):
        if isinstance(value, dict):
            for key, child in value.items():
                context = sensitive_context + " " + str(key).lower()
                PartitionGroupCatalog._check_quality(child, context)
        elif isinstance(value, (list, tuple)):
            for child in value:
                PartitionGroupCatalog._check_quality(child, sensitive_context)
        elif any(term in sensitive_context for term in ("unit", "pit", "available_at")):
            if isinstance(value, bool) and value:
                raise ValueError("UNKNOWN_UNIT_PIT_CANNOT_BE_UPGRADED")
            if isinstance(value, str) and value.lower() in {"verified", "validated", "known", "pass", "true"}:
                raise ValueError("UNKNOWN_UNIT_PIT_CANNOT_BE_UPGRADED")

    def create_group(self, package_id, global_version_id, request_id, expected_rows,
                     expected_partitions, manifest_digest, schema_fingerprint, global_manifest=None):
        if (not all(isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", x)
                     for x in (package_id, global_version_id, request_id))):
            raise ValueError("GROUP_IDENTITY")
        if type(expected_rows) is not int or expected_rows <= 0 or type(expected_partitions) is not int or expected_partitions <= 0:
            raise ValueError("GROUP_SIZE")
        self._check_digest(manifest_digest, "MANIFEST_DIGEST")
        self._check_digest(schema_fingerprint, "SCHEMA_FINGERPRINT")
        metadata = self._safe_metadata(global_manifest)
        self._check_quality(metadata)
        group_id = _sha(_canonical([package_id, global_version_id, request_id]))[:32]
        now = _stamp(_now())
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM partition_groups WHERE group_id=?", (group_id,)).fetchone()
            if row:
                same = (row["package_id"], row["global_version_id"], row["request_id"], row["expected_rows"],
                        row["expected_partitions"], row["manifest_digest"], row["schema_fingerprint"])
                expect = (package_id, global_version_id, request_id, expected_rows, expected_partitions,
                          manifest_digest, schema_fingerprint)
                if same != expect:
                    raise ValueError("GROUP_IDENTITY_CONFLICT")
                if json.loads(row["metadata_json"]) != metadata:
                    raise ValueError("GROUP_IDENTITY_CONFLICT")
                return group_id
            db.execute("INSERT INTO partition_groups VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (group_id, package_id, global_version_id, request_id, expected_rows, expected_partitions,
                        manifest_digest, schema_fingerprint, "synthetic", "PREPARING", 0, None, None, now, now,
                        _canonical(metadata), None))
            return group_id

    def claim(self, group_id, worker_id, lease_seconds=60):
        if not isinstance(worker_id, str) or not worker_id or type(lease_seconds) is not int or not 1 <= lease_seconds <= 3600:
            raise ValueError("LEASE_ARGUMENT")
        now = _now()
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM partition_groups WHERE group_id=?", (group_id,)).fetchone()
            if row is None:
                raise ValueError("UNKNOWN_GROUP")
            if row["state"] in ("PUBLISHED", *TERMINAL):
                if row["state"] == "PUBLISHED":
                    return row["fencing_token"]
                raise ValueError("GROUP_TERMINAL")
            lease_until = datetime.fromisoformat(row["lease_until"]) if row["lease_until"] else None
            if lease_until and lease_until > now and row["lease_owner"] != worker_id:
                raise RuntimeError("LEASE_BUSY")
            token = row["fencing_token"] + (1 if lease_until is None or lease_until <= now or row["lease_owner"] != worker_id else 0)
            db.execute("UPDATE partition_groups SET fencing_token=?,lease_owner=?,lease_until=?,updated_at=? WHERE group_id=?",
                       (token, worker_id, _stamp(now + timedelta(seconds=lease_seconds)), _stamp(now), group_id))
            return token

    def _owned(self, db, group_id, token):
        row = db.execute("SELECT * FROM partition_groups WHERE group_id=?", (group_id,)).fetchone()
        if row is None:
            raise ValueError("UNKNOWN_GROUP")
        if type(token) is not int or token != row["fencing_token"]:
            raise RuntimeError("STALE_FENCING_TOKEN")
        if row["state"] not in STATES[:-1]:
            raise ValueError("GROUP_TERMINAL")
        if not row["lease_until"] or datetime.fromisoformat(row["lease_until"]) <= _now():
            raise RuntimeError("LEASE_EXPIRED")
        return row

    def renew(self, group_id, worker_id, token, lease_seconds=60):
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 3600:
            raise ValueError("LEASE_ARGUMENT")
        now = _now()
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._owned(db, group_id, token)
            if row["lease_owner"] != worker_id:
                raise RuntimeError("LEASE_OWNER_MISMATCH")
            db.execute("UPDATE partition_groups SET lease_until=?,updated_at=? WHERE group_id=? AND fencing_token=?",
                       (_stamp(now + timedelta(seconds=lease_seconds)), _stamp(now), group_id, token))

    def register_partition(self, group_id, token, *, partition_id, sequence, row_count,
                           key_min, key_max, sha256, byte_count, schema_fingerprint,
                           quality=None, object_path=None, trade_date_min=None, trade_date_max=None):
        if (not isinstance(partition_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", partition_id)
                or type(sequence) is not int or sequence < 1):
            raise ValueError("PARTITION_IDENTITY")
        if type(row_count) is not int or not 1 <= row_count <= MAX_PARTITION_ROWS or type(byte_count) is not int or byte_count < 1:
            raise ValueError("PARTITION_SIZE")
        if not isinstance(key_min, str) or not key_min or not isinstance(key_max, str) or key_min > key_max:
            raise ValueError("PARTITION_KEY_RANGE")
        self._check_digest(sha256, "PARTITION_DIGEST")
        self._check_digest(schema_fingerprint, "SCHEMA_FINGERPRINT")
        quality = quality or {}
        if not isinstance(quality, dict):
            raise ValueError("PARTITION_QUALITY")
        object_path = object_path or f"partitions/{partition_id}.parquet"
        if (not isinstance(object_path, str) or not re.fullmatch(
                r"(?:partitions/[A-Za-z0-9_-]{1,128}|[A-Za-z0-9_-]{1,128}|versions/[0-9a-f]{32}/market_bar)\.parquet",
                object_path)):
            raise ValueError("PARTITION_PATH")
        if ((trade_date_min is None) != (trade_date_max is None)
                or (trade_date_min is not None and (not isinstance(trade_date_min, str)
                    or not isinstance(trade_date_max, str) or trade_date_min > trade_date_max))):
            raise ValueError("PARTITION_DATE_RANGE")
        self._check_quality(quality)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            group = self._owned(db, group_id, token)
            if schema_fingerprint != group["schema_fingerprint"]:
                raise ValueError("PARTITION_SCHEMA_MISMATCH")
            values = (group_id, partition_id, sequence, row_count, key_min, key_max, sha256, byte_count,
                      schema_fingerprint, object_path, trade_date_min, trade_date_max,
                      "REGISTERED", _canonical(quality))
            prior = db.execute("SELECT * FROM partition_refs WHERE group_id=? AND partition_id=?", (group_id, partition_id)).fetchone()
            if prior:
                fields = (prior["group_id"], prior["partition_id"], prior["sequence"], prior["row_count"], prior["key_min"],
                          prior["key_max"], prior["sha256"], prior["byte_count"], prior["schema_fingerprint"], prior["object_path"], prior["trade_date_min"], prior["trade_date_max"], prior["state"], prior["quality_json"])
                if fields != values:
                    raise ValueError("PARTITION_CONFLICT")
                return
            db.execute("INSERT INTO partition_refs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", values)

    def validate_partition(self, group_id, token, partition_id):
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._owned(db, group_id, token)
            cur = db.execute("UPDATE partition_refs SET state='VALIDATED' WHERE group_id=? AND partition_id=? AND state IN ('REGISTERED','VALIDATED')",
                             (group_id, partition_id))
            if cur.rowcount != 1:
                raise ValueError("PARTITION_NOT_REGISTERED")

    def advance(self, group_id, token, state):
        order = {"PREPARING": 0, "PARTITIONS_VALIDATED": 1, "GLOBAL_VALIDATED": 2}
        if state not in order:
            raise ValueError("GROUP_STATE")
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._owned(db, group_id, token)
            if order[state] != order.get(row["state"], -99) + 1:
                if row["state"] == state:
                    return
                raise ValueError("GROUP_STATE_TRANSITION")
            if state == "PARTITIONS_VALIDATED":
                parts = db.execute("SELECT sequence,row_count,state,schema_fingerprint FROM partition_refs WHERE group_id=? ORDER BY sequence", (group_id,)).fetchall()
                if len(parts) != row["expected_partitions"] or [p["sequence"] for p in parts] != list(range(1, row["expected_partitions"] + 1)):
                    raise ValueError("PARTITION_SET_INCOMPLETE")
                if any(p["state"] != "VALIDATED" or p["schema_fingerprint"] != row["schema_fingerprint"] for p in parts):
                    raise ValueError("PARTITION_NOT_VALIDATED")
                if sum(p["row_count"] for p in parts) != row["expected_rows"]:
                    raise ValueError("PARTITION_ROWCOUNT_MISMATCH")
            if state == "GLOBAL_VALIDATED":
                if row["state"] != "PARTITIONS_VALIDATED":
                    raise ValueError("PARTITIONS_NOT_VALIDATED")
                self._check_quality(json.loads(row["metadata_json"]))
                for part in db.execute("SELECT quality_json FROM partition_refs WHERE group_id=?", (group_id,)):
                    self._check_quality(json.loads(part[0]))
            db.execute("UPDATE partition_groups SET state=?,updated_at=? WHERE group_id=? AND fencing_token=?",
                       (state, _stamp(_now()), group_id, token))

    def terminate(self, group_id, token, state, error_code):
        """Persist only a bounded redacted code; never persist exception text/paths."""
        if state not in TERMINAL or not isinstance(error_code, str) or not re.fullmatch(r"[A-Z0-9_]{1,64}", error_code):
            raise ValueError("TERMINATION_ARGUMENT")
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._owned(db, group_id, token)
            db.execute("UPDATE partition_groups SET state=?,error_code=?,updated_at=? WHERE group_id=? AND fencing_token=?",
                       (state, error_code, _stamp(_now()), group_id, token))

    def publish(self, group_id, token, failpoint=None):
        """Atomically expose version and all references, or roll everything back.

        `before_commit` simulates a crash before visibility. `after_commit` models
        lost acknowledgement; retry returns the already-published version.
        """
        if failpoint not in (None, "before_commit", "after_commit"):
            raise ValueError("FAILPOINT")
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            group = db.execute("SELECT * FROM partition_groups WHERE group_id=?", (group_id,)).fetchone()
            if group is None:
                raise ValueError("UNKNOWN_GROUP")
            existing = db.execute("SELECT * FROM published_versions WHERE group_id=?", (group_id,)).fetchone()
            if existing:
                if group["state"] != "PUBLISHED":
                    raise RuntimeError("PUBLISHED_STATE_CORRUPT")
                result = json.loads(existing["manifest_json"])
                # Finish commit transaction before simulating a lost response.
                db.commit()
                return result
            group = self._owned(db, group_id, token)
            if group["state"] != "GLOBAL_VALIDATED":
                raise ValueError("GLOBAL_NOT_VALIDATED")
            parts = db.execute("SELECT * FROM partition_refs WHERE group_id=? ORDER BY sequence", (group_id,)).fetchall()
            if len(parts) != group["expected_partitions"] or sum(p["row_count"] for p in parts) != group["expected_rows"]:
                raise ValueError("GLOBAL_PARTITION_SET_MISMATCH")
            if any(p["state"] != "VALIDATED" or p["schema_fingerprint"] != group["schema_fingerprint"] for p in parts):
                raise ValueError("GLOBAL_PARTITION_INVALID")
            manifest = {
                "classification": "synthetic", "state": "PUBLISHED", "package_id": group["package_id"],
                "global_version_id": group["global_version_id"], "request_id": group["request_id"],
                "expected_rows": group["expected_rows"], "partition_count": group["expected_partitions"],
                "manifest_digest": group["manifest_digest"], "schema_fingerprint": group["schema_fingerprint"],
                "metadata": json.loads(group["metadata_json"]),
                "partitions": [{"partition_id": p["partition_id"], "sequence": p["sequence"],
                                "row_count": p["row_count"], "key_min": p["key_min"], "key_max": p["key_max"],
                                "sha256": p["sha256"], "bytes": p["byte_count"],
                                "path": p["object_path"],
                                "trade_date_min": p["trade_date_min"], "trade_date_max": p["trade_date_max"],
                                "schema_fingerprint": p["schema_fingerprint"], "quality": json.loads(p["quality_json"])} for p in parts],
            }
            encoded = _canonical(manifest)
            db.execute("INSERT INTO published_versions VALUES(?,?,?,?,?)",
                       (group["global_version_id"], group_id, encoded, _sha(encoded), _stamp(_now())))
            db.execute("UPDATE partition_groups SET state='PUBLISHED',updated_at=? WHERE group_id=? AND fencing_token=? AND state='GLOBAL_VALIDATED'",
                       (_stamp(_now()), group_id, token))
            if failpoint == "before_commit":
                raise RuntimeError("INJECTED_BEFORE_COMMIT")
            db.commit()
            if failpoint == "after_commit":
                raise RuntimeError("INJECTED_AFTER_COMMIT")
            return manifest

    def published_manifest(self, global_version_id):
        with self._db() as db:
            row = db.execute("SELECT manifest_json,manifest_digest FROM published_versions WHERE global_version_id=?", (global_version_id,)).fetchone()
        if row is None:
            raise ValueError("VERSION_NOT_PUBLISHED")
        if _sha(row["manifest_json"]) != row["manifest_digest"]:
            raise ValueError("PUBLISHED_MANIFEST_CORRUPT")
        return json.loads(row["manifest_json"])

    def group_state(self, group_id):
        with self._db() as db:
            row = db.execute("SELECT state,fencing_token,lease_owner,lease_until FROM partition_groups WHERE group_id=?", (group_id,)).fetchone()
        if row is None:
            raise ValueError("UNKNOWN_GROUP")
        return dict(row)
