"""Archive validation material without asserting historical validity."""
from contextlib import closing
import hashlib
import json
import os
import sqlite3
import stat

from .trust_registry import _private_path, canonical, digest, _hash, _id

KINDS = frozenset({"TSA_RESPONSE", "TSA_QUERY", "CERT_CHAIN", "HISTORICAL_CRL",
                   "HISTORICAL_OCSP", "CURRENT_CRL", "POLICY"})


class HistoricalEvidenceArchive:
    """Content-addressed private storage. Integrity is not historical validation."""
    @classmethod
    def create(cls, path):
        path = _private_path(path)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
              CREATE TABLE blobs(hash TEXT PRIMARY KEY, content BLOB NOT NULL);
              CREATE TABLE manifests(hash TEXT PRIMARY KEY, body TEXT NOT NULL);
              CREATE TRIGGER blobs_update BEFORE UPDATE ON blobs BEGIN SELECT RAISE(ABORT,'append only'); END;
              CREATE TRIGGER blobs_delete BEFORE DELETE ON blobs BEGIN SELECT RAISE(ABORT,'append only'); END;
              CREATE TRIGGER manifests_update BEFORE UPDATE ON manifests BEGIN SELECT RAISE(ABORT,'append only'); END;
              CREATE TRIGGER manifests_delete BEFORE DELETE ON manifests BEGIN SELECT RAISE(ABORT,'append only'); END;
            """)
        return cls(path)

    def __init__(self, path):
        self.path = _private_path(path)

    def _connect(self):
        info = self.path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("EVIDENCE_PRIVATE")
        return sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)

    def archive(self, materials, *, policy_version, message_sha256):
        _id(policy_version); _hash(message_sha256)
        if not materials or not set(materials) <= KINDS:
            raise ValueError("EVIDENCE_KIND")
        entries, blobs = {}, {}
        for kind, data in materials.items():
            if type(data) is not bytes or not 0 < len(data) <= 16 * 1024 * 1024:
                raise ValueError("EVIDENCE_SIZE")
            h = hashlib.sha256(data).hexdigest()
            entries[kind], blobs[h] = h, data
        body = dict(schema="historical-evidence-v1", policy_version=policy_version,
                    message_sha256=message_sha256, materials=entries, validation="NOT_PERFORMED")
        ref = digest(body)
        with closing(self._connect()) as db:
            with db:
                for h, data in blobs.items():
                    db.execute("INSERT OR IGNORE INTO blobs VALUES (?,?)", (h, data))
                db.execute("INSERT OR IGNORE INTO manifests VALUES (?,?)", (ref, canonical(body).decode()))
        return ref

    def retrieve(self, ref):
        _hash(ref)
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            row = db.execute("SELECT body FROM manifests WHERE hash=?", (ref,)).fetchone()
            if not row:
                raise ValueError("EVIDENCE_MISSING")
            body = json.loads(row[0])
            if digest(body) != ref:
                raise ValueError("EVIDENCE_INTEGRITY")
            materials = {}
            for kind, h in body["materials"].items():
                row = db.execute("SELECT content FROM blobs WHERE hash=?", (_hash(h),)).fetchone()
                if kind not in KINDS or not row or hashlib.sha256(row[0]).hexdigest() != h:
                    raise ValueError("EVIDENCE_INTEGRITY")
                materials[kind] = row[0]
            return body, materials

    def validate_historical(self, ref):
        self.retrieve(ref)
        raise PermissionError("HISTORICAL_VALIDATION_NOT_IMPLEMENTED")
