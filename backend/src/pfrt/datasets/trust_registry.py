"""Local archive verification and an externally anchored, signed audit log.

Policy and head pins MUST be provisioned outside the business database by a
trusted operator. This module does not establish OS isolation or trusted time.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from types import MappingProxyType

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .catalog import external_root

ROLES = frozenset({"DATA_PRODUCER", "ARCHIVE_VERIFIER", "TRUST_ADMIN",
                   "PIT_CONTROLLER", "AUDITOR"})
ACTION_ROLE = {"VERIFY": "ARCHIVE_VERIFIER", "REGISTER": "TRUST_ADMIN",
               "REVOKE": "TRUST_ADMIN", "CHECK": "PIT_CONTROLLER", "AUDIT": "AUDITOR"}
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_HEX = re.compile(r"[0-9a-f]{64}")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("TRUST_ID")
    return value


def _hash(value):
    if not isinstance(value, str) or not _HEX.fullmatch(value):
        raise ValueError("TRUST_HASH")
    return value


def _time(value):
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            raise ValueError()
        return result.astimezone(timezone.utc)
    except (AttributeError, TypeError, ValueError):
        raise ValueError("TRUST_TIME") from None


def _now():
    return datetime.now(timezone.utc)


def _fields(obj, fields):
    if type(obj) is not dict or set(obj) != set(fields.split()):
        raise ValueError("TRUST_SCHEMA")


@dataclass(frozen=True)
class Principal:
    role: str
    public_key: bytes
    scopes: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        if self.role not in ROLES or type(self.public_key) is not bytes or len(self.public_key) != 32:
            raise ValueError("TRUST_PRINCIPAL")
        scopes = tuple(tuple(s) for s in self.scopes)
        for scope in scopes:
            if len(scope) != 2:
                raise ValueError("TRUST_SCOPE")
            _id(scope[0]); _id(scope[1])
        object.__setattr__(self, "scopes", scopes)


@dataclass(frozen=True)
class TrustPolicy:
    registry_id: str
    principals: dict

    def __post_init__(self):
        _id(self.registry_id)
        principals = dict(self.principals)
        keys = set()
        for name, principal in principals.items():
            _id(name)
            if not isinstance(principal, Principal) or principal.public_key in keys:
                raise ValueError("TRUST_KEY_SEPARATION")
            keys.add(principal.public_key)
        if not principals:
            raise ValueError("TRUST_POLICY_EMPTY")
        object.__setattr__(self, "principals", MappingProxyType(principals))

    @property
    def fingerprint(self):
        return digest({"registry_id": self.registry_id, "principals": {
            name: {"role": p.role, "key": p.public_key.hex(), "scopes": sorted(p.scopes)}
            for name, p in self.principals.items()}})

    @property
    def genesis(self):
        return digest(["quantstudio-trust-genesis-v1", self.fingerprint])

    def verify(self, actor, role, message, signature, scope=None):
        principal = self.principals.get(actor)
        if principal is None or principal.role != role or (scope is not None and scope not in principal.scopes):
            raise PermissionError("TRUST_ROLE_OR_SCOPE")
        try:
            if not isinstance(signature, str) or len(signature) != 128:
                raise ValueError()
            Ed25519PublicKey.from_public_bytes(principal.public_key).verify(bytes.fromhex(signature), message)
        except (ValueError, InvalidSignature):
            raise PermissionError("TRUST_SIGNATURE") from None


def command(policy, actor, action, payload, *, sequence, previous):
    """Unsigned envelope for an independently held role key to sign."""
    return dict(domain="quantstudio-trust-command-v1", registry_id=policy.registry_id,
                policy=policy.fingerprint, actor=actor, action=action, payload=payload,
                sequence=sequence, previous=previous)


def producer_message(statement):
    return canonical({"domain": "quantstudio-archive-producer-v1", "statement": statement})


def content_digest(stream):
    if isinstance(stream, bytes):
        return hashlib.sha256(stream).hexdigest()
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        if not isinstance(block, bytes):
            raise ValueError("TRUST_CONTENT")
        h.update(block)
    return h.hexdigest()


def _private_path(path):
    path = Path(path)
    if path.is_symlink():
        raise PermissionError("TRUST_PATH")
    path = external_root(path)
    parent = path.parent.stat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid() or parent.st_mode & 0o077:
        raise PermissionError("TRUST_PRIVATE_DIRECTORY")
    return path


class TrustRegistry:
    """Low-level signed log. Use AnchoredTrustRegistry at the application boundary."""

    @classmethod
    def create(cls, path, policy):
        path = _private_path(path)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
              CREATE TABLE events(sequence INTEGER PRIMARY KEY, command TEXT NOT NULL,
                signature TEXT NOT NULL, recorded_at TEXT NOT NULL, hash TEXT NOT NULL UNIQUE);
              CREATE TRIGGER no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'append only'); END;
              CREATE TRIGGER no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'append only'); END;
            """)
        return cls(path, policy)

    def __init__(self, path, policy):
        self.path = _private_path(path)
        self.policy = policy
        self._check_file()

    def _check_file(self):
        info = self.path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("TRUST_PRIVATE_FILE")

    def _connect(self):
        self._check_file()
        return sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=10)

    def _apply_state(self, state, envelope, signature, recorded_at, *, raw=None, metadata=None, live=False):
        _fields(envelope, "domain registry_id policy actor action payload sequence previous")
        if (envelope["domain"] != "quantstudio-trust-command-v1"
                or envelope["registry_id"] != self.policy.registry_id
                or envelope["policy"] != self.policy.fingerprint
                or type(envelope["sequence"]) is not int
                or envelope["sequence"] != state["sequence"] + 1
                or envelope["previous"] != state["head"]):
            raise ValueError("TRUST_CHAIN")
        action, actor, payload = envelope["action"], envelope["actor"], envelope["payload"]
        role = ACTION_ROLE.get(action)
        if role is None:
            raise PermissionError("TRUST_ACTION")
        self.policy.verify(actor, role, canonical(envelope), signature)
        at = _time(recorded_at)
        if state.get("last_recorded_at") and at < _time(state["last_recorded_at"]):
            raise ValueError("TRUST_CLOCK_ROLLBACK")
        if action == "VERIFY":
            _fields(payload, "statement producer_signature observed_at")
            statement = payload["statement"]
            _fields(statement, "producer_id archive_id version provider_id dataset_id content_sha256 metadata_sha256 event_time expires_at")
            for key in ("producer_id", "archive_id", "provider_id", "dataset_id"):
                _id(statement[key])
            if type(statement["version"]) is not int or statement["version"] < 1:
                raise ValueError("TRUST_VERSION")
            _hash(statement["content_sha256"]); _hash(statement["metadata_sha256"])
            scope = (statement["provider_id"], statement["dataset_id"])
            self.policy.verify(actor, "ARCHIVE_VERIFIER", canonical(envelope), signature, scope)
            self.policy.verify(statement["producer_id"], "DATA_PRODUCER", producer_message(statement),
                               payload["producer_signature"], scope)
            observed = _time(payload["observed_at"])
            if (_time(statement["event_time"]) > observed or observed > at
                    or observed >= _time(statement["expires_at"]) or at - observed > timedelta(seconds=60)):
                raise ValueError("TRUST_WITNESS_TIME")
            if live:
                if raw is None or metadata is None:
                    raise ValueError("TRUST_ARCHIVE_REQUIRED")
                if (not hmac.compare_digest(content_digest(raw), statement["content_sha256"])
                        or not hmac.compare_digest(digest(metadata), statement["metadata_sha256"])):
                    raise ValueError("TRUST_ARCHIVE_CONTENT")
            key = (statement["provider_id"], statement["dataset_id"], statement["archive_id"], statement["version"])
            if key in state["versions"]:
                raise ValueError("TRUST_DUPLICATE")
        elif action == "REGISTER":
            _fields(payload, "verification_hash")
            ref = _hash(payload["verification_hash"])
            if ref not in state["verified"] or ref in state["registered"]:
                raise ValueError("TRUST_VERIFICATION_REQUIRED")
            statement = state["verified"][ref]["statement"]
            self.policy.verify(actor, "TRUST_ADMIN", canonical(envelope), signature,
                               (statement["provider_id"], statement["dataset_id"]))
            if ref in state["revoked"] or at >= _time(statement["expires_at"]):
                raise ValueError("TRUST_EXPIRED")
            key = (statement["provider_id"], statement["dataset_id"], statement["archive_id"], statement["version"])
            prior = [v for *scope, v in state["registered_versions"] if tuple(scope) == key[:3]]
            if prior and key[3] <= max(prior):
                raise ValueError("TRUST_VERSION_ROLLBACK")
        elif action == "REVOKE":
            _fields(payload, "verification_hash reason")
            _id(payload["reason"])
            ref = _hash(payload["verification_hash"])
            if ref not in state["registered"] or ref in state["revoked"]:
                raise ValueError("TRUST_REVOCATION")
            statement = state["registered"][ref]["statement"]
            self.policy.verify(actor, "TRUST_ADMIN", canonical(envelope), signature,
                               (statement["provider_id"], statement["dataset_id"]))
        else:
            raise PermissionError("TRUST_READ_ONLY_ACTION")

    def _replay(self, db, expected_head):
        _hash(expected_head)
        state = dict(sequence=0, head=self.policy.genesis, verified={}, registered={},
                     versions=set(), registered_versions={}, revoked=set(), events=[])
        for seq, body, signature, recorded_at, event_hash in db.execute(
                "SELECT sequence,command,signature,recorded_at,hash FROM events ORDER BY sequence"):
            envelope = json.loads(body)
            if canonical(envelope).decode() != body or seq != state["sequence"] + 1:
                raise ValueError("TRUST_CHAIN")
            self._apply_state(state, envelope, signature, recorded_at)
            calculated = digest(["quantstudio-trust-event-v1", envelope, signature, recorded_at])
            if not hmac.compare_digest(calculated, event_hash):
                raise ValueError("TRUST_CHAIN")
            action, payload = envelope["action"], envelope["payload"]
            if action == "VERIFY":
                statement = payload["statement"]
                state["verified"][event_hash] = payload
                state["versions"].add((statement["provider_id"], statement["dataset_id"], statement["archive_id"], statement["version"]))
            elif action == "REGISTER":
                ref = payload["verification_hash"]
                item = state["verified"][ref]
                state["registered"][ref] = dict(item, registered_at=recorded_at)
                s = item["statement"]
                state["registered_versions"][(s["provider_id"], s["dataset_id"], s["archive_id"], s["version"])] = dict(
                    provider_id=s["provider_id"], dataset_id=s["dataset_id"], archive_id=s["archive_id"],
                    version=s["version"], registered_at=recorded_at, verification_hash=ref)
            elif action == "REVOKE":
                state["revoked"].add(payload["verification_hash"])
            event = dict(sequence=seq, hash=event_hash, action=action,
                         actor=envelope["actor"], recorded_at=recorded_at)
            if action == "VERIFY":
                event.update(archive_id=statement["archive_id"], version=statement["version"])
            elif action in ("REGISTER", "REVOKE"):
                event["verification_hash"] = payload["verification_hash"]
            state["events"].append(event)
            state["sequence"], state["head"] = seq, event_hash
            state["last_recorded_at"] = recorded_at
        if not hmac.compare_digest(state["head"], expected_head):
            raise ValueError("TRUST_HEAD_MISMATCH")
        return state

    def append(self, envelope, signature, *, expected_head, raw=None, metadata=None):
        # Freeze caller-owned values before verifying and storing.
        envelope = json.loads(canonical(envelope))
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                state = self._replay(db, expected_head)
                recorded_at = _now().isoformat()
                self._apply_state(state, envelope, signature, recorded_at, raw=raw,
                                  metadata=metadata, live=True)
                event_hash = digest(["quantstudio-trust-event-v1", envelope, signature, recorded_at])
                db.execute("INSERT INTO events VALUES (?,?,?,?,?)",
                           (envelope["sequence"], canonical(envelope).decode(), signature, recorded_at, event_hash))
                db.commit()
                return event_hash
            except BaseException:
                db.rollback()
                raise

    def read(self, envelope, signature, *, expected_head):
        """Signed, non-mutating audit or PIT-controller request."""
        envelope = json.loads(canonical(envelope))
        _fields(envelope, "domain registry_id policy actor action payload sequence previous")
        action = envelope["action"]
        if action not in ("AUDIT", "CHECK"):
            raise PermissionError("TRUST_READ_ONLY_ACTION")
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            state = self._replay(db, expected_head)
            if type(envelope["sequence"]) is not int or envelope != command(self.policy, envelope["actor"], action, envelope["payload"],
                                   sequence=state["sequence"] + 1, previous=state["head"]):
                raise ValueError("TRUST_CHAIN")
            self.policy.verify(envelope["actor"], ACTION_ROLE[action], canonical(envelope), signature)
            if action == "AUDIT":
                _fields(envelope["payload"], "")
                return state["events"]
            _fields(envelope["payload"], "verification_hash as_of")
            ref = _hash(envelope["payload"]["verification_hash"])
            cutoff = _time(envelope["payload"]["as_of"])
            now = _now()
            if state.get("last_recorded_at") and now < _time(state["last_recorded_at"]):
                raise PermissionError("TRUST_CLOCK_ROLLBACK")
            item = state["registered"].get(ref)
            if item is None or ref in state["revoked"]:
                raise PermissionError("TRUST_NOT_ACTIVE")
            s = item["statement"]
            scope = (s["provider_id"], s["dataset_id"])
            self.policy.verify(envelope["actor"], "PIT_CONTROLLER", canonical(envelope), signature, scope)
            if any((provider, dataset, archive) == (s["provider_id"], s["dataset_id"], s["archive_id"])
                   and version > s["version"] and _time(record["registered_at"]) <= cutoff
                   for (provider, dataset, archive, version), record in state["registered_versions"].items()):
                raise PermissionError("TRUST_SUPERSEDED")
            if cutoff > now or now >= _time(s["expires_at"]) or cutoff >= _time(s["expires_at"]):
                raise PermissionError("TRUST_EXPIRED")
            if max(_time(item["observed_at"]), _time(item["registered_at"])) > cutoff:
                raise PermissionError("TRUST_NOT_YET_OBSERVED")
            return dict(verification_hash=ref, observed_at=item["observed_at"],
                        time_basis="INDEPENDENT_LOCAL_WITNESS", strict_pit_allowed=False)


class AnchoredTrustRegistry:
    """Application boundary using a separately trusted monotonic head store.

    The anchor implements load() and compare_and_swap(old, new). It must be
    provisioned in a security domain the producer and registry writer cannot
    roll back. A failed CAS leaves the log ahead of the anchor and fails closed.
    Do not expose the low-level registry or accept head pins from clients.
    """
    def __init__(self, registry, anchor):
        if isinstance(anchor, LocalHeadAnchor) and anchor.path.parent == registry.path.parent:
            raise ValueError("TRUST_ANCHOR_NOT_SEPARATE")
        self._registry = registry
        self._anchor = anchor

    def append(self, envelope, signature, *, raw=None, metadata=None):
        previous = self._anchor.load()
        head = self._registry.append(envelope, signature, expected_head=previous,
                                     raw=raw, metadata=metadata)
        if not self._anchor.compare_and_swap(previous, head):
            raise RuntimeError("TRUST_ANCHOR_UPDATE_FAILED")
        return head

    def read(self, envelope, signature):
        return self._registry.read(envelope, signature, expected_head=self._anchor.load())


class LocalHeadAnchor:
    """Private SQLite CAS anchor for a separately administered local deployment.

    This protects against rollback of the registry alone. An actor able to
    rewrite both databases can roll back both. Use a separately controlled
    service implementing the same interface where that threat is in scope.
    """
    @classmethod
    def create(cls, path, initial_head):
        _hash(initial_head)
        path = _private_path(path)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE anchor (id INTEGER PRIMARY KEY CHECK(id=1), head TEXT NOT NULL)")
            db.execute("INSERT INTO anchor VALUES (1, ?)", (initial_head,))
            db.commit()
        return cls(path)

    def __init__(self, path):
        self.path = _private_path(path)
        self._check_file()

    def _check_file(self):
        info = self.path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("TRUST_PRIVATE_ANCHOR")

    def _connect(self):
        self._check_file()
        return sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=10)

    def load(self):
        with closing(self._connect()) as db:
            row = db.execute("SELECT head FROM anchor WHERE id=1").fetchone()
            if row is None:
                raise ValueError("TRUST_ANCHOR_MISSING")
            return _hash(row[0])

    def compare_and_swap(self, old, new):
        _hash(old); _hash(new)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute("UPDATE anchor SET head=? WHERE id=1 AND head=?", (new, old))
            db.commit()
            return result.rowcount == 1
