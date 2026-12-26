"""Authenticated local witness IPC. OS identity separation is a deployment prerequisite."""
from contextlib import closing
import ctypes
import hashlib
import json
import logging
import os
import secrets
import socket
import struct
import sqlite3
import stat
import threading

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .trust_registry import canonical, _hash, _id, _private_path, digest, ACTION_ROLE, _time, _now

MAX_MESSAGE = 4096
DOMAIN = "quantstudio-witness-v1"


def peer_uid(conn):
    if hasattr(socket, "SO_PEERCRED"):
        return struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]
    if sys_platform_darwin():
        libc = ctypes.CDLL(None, use_errno=True)
        uid, gid = ctypes.c_uint(), ctypes.c_uint()
        if libc.getpeereid(conn.fileno(), ctypes.byref(uid), ctypes.byref(gid)) != 0:
            raise PermissionError("WITNESS_PEER")
        return uid.value
    raise PermissionError("WITNESS_PEER_UNSUPPORTED")


def sys_platform_darwin():
    import sys
    return sys.platform == "darwin"


def _receive(conn):
    data = bytearray()
    while len(data) <= MAX_MESSAGE:
        block = conn.recv(min(1024, MAX_MESSAGE + 1 - len(data)))
        if not block:
            break
        data.extend(block)
        if b"\n" in block:
            break
    if len(data) > MAX_MESSAGE or not data.endswith(b"\n") or data.count(b"\n") != 1:
        raise ValueError("WITNESS_FRAME")
    return json.loads(data)


def _send(conn, obj):
    data = canonical(obj) + b"\n"
    if len(data) > MAX_MESSAGE:
        raise ValueError("WITNESS_FRAME")
    conn.sendall(data)


class WitnessReceiptLog:
    """Append-only local receipt history; protect independently of clients."""
    @classmethod
    def create(cls, path):
        path = _private_path(path)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
              CREATE TABLE receipts(sequence INTEGER PRIMARY KEY, previous TEXT, hash TEXT UNIQUE,
                nonce TEXT UNIQUE, body TEXT NOT NULL);
              CREATE TRIGGER no_update BEFORE UPDATE ON receipts BEGIN SELECT RAISE(ABORT,'append only'); END;
              CREATE TRIGGER no_delete BEFORE DELETE ON receipts BEGIN SELECT RAISE(ABORT,'append only'); END;
            """)
        return cls(path)

    def __init__(self, path):
        self.path = _private_path(path)

    def validate_head(self, version, head, genesis, public_key, witness_id):
        info = self.path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("WITNESS_LOG_PRIVATE")
        current_version, current_head, previous, sequence = 0, _hash(genesis), None, 0
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            for seq, parent, h, body in db.execute(
                    "SELECT sequence,previous,hash,body FROM receipts ORDER BY sequence"):
                record = json.loads(body)
                if seq != sequence or parent != previous or digest([seq, parent, record]) != h:
                    raise ValueError("WITNESS_LOG_INTEGRITY")
                statement = record["statement"]
                try:
                    public_key.verify(bytes.fromhex(record["signature"]), canonical(statement))
                except (InvalidSignature, ValueError):
                    raise ValueError("WITNESS_LOG_SIGNATURE") from None
                if statement["domain"] != DOMAIN or statement["witness_id"] != witness_id:
                    raise ValueError("WITNESS_LOG_SCOPE")
                if statement["operation"] == "cas":
                    if (statement["pin_version"] != current_version or statement["pin_head"] != current_head
                            or statement["version"] != current_version + 1):
                        raise ValueError("WITNESS_LOG_CHAIN")
                    current_version, current_head = statement["version"], _hash(statement["head"])
                previous, sequence = h, sequence + 1
        if (current_version, current_head) != (version, head):
            raise ValueError("WITNESS_LOG_ANCHOR_MISMATCH")

    def require_unused_nonce(self, nonce):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("SELECT 1 FROM receipts WHERE nonce=?", (_hash(nonce),)).fetchone():
                raise ValueError("WITNESS_REPLAY")

    def append(self, statement, signature):
        info = self.path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("WITNESS_LOG_PRIVATE")
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                previous = None
                sequence = 0
                for seq, parent, h, body in db.execute(
                        "SELECT sequence,previous,hash,body FROM receipts ORDER BY sequence"):
                    if seq != sequence or parent != previous or digest([seq, parent, json.loads(body)]) != h:
                        raise ValueError("WITNESS_LOG_INTEGRITY")
                    previous, sequence = h, sequence + 1
                body = dict(statement=statement, signature=signature)
                h = digest([sequence, previous, body])
                db.execute("INSERT INTO receipts VALUES (?,?,?,?,?)",
                           (sequence, previous, h, statement["nonce"], canonical(body).decode()))
                db.commit()
            except BaseException:
                db.rollback()
                raise


class WitnessService:
    """Serve one authenticated request per connection. Signing key stays on server."""
    def __init__(self, anchor, signing_key, witness_id, *, readers, writers, receipt_log, policy, genesis, proof_validator):
        self.proof_validator = proof_validator
        self._lock = threading.Lock()
        self.genesis = _hash(genesis)
        self.policy = policy
        self.receipt_log = receipt_log
        self.anchor = anchor
        self.signing_key = signing_key
        self.witness_id = _id(witness_id)
        self.readers, self.writers = frozenset(readers), frozenset(writers)

    def handle(self, conn):
        with self._lock:
            return self._handle(conn)

    def _handle(self, conn):
        conn.settimeout(5)
        uid = peer_uid(conn)
        if uid not in self.readers | self.writers:
            raise PermissionError("WITNESS_PEER")
        req = _receive(conn)
        if type(req) is not dict or set(req) != {"operation", "nonce", "expected_version", "old", "new", "proof"}:
            raise ValueError("WITNESS_REQUEST")
        self.receipt_log.validate_head(*self.anchor.snapshot(), self.genesis,
                                       self.signing_key.public_key(), self.witness_id)
        nonce = _hash(req["nonce"])
        self.receipt_log.require_unused_nonce(nonce)
        op = req["operation"]
        if op == "snapshot":
            if req["new"] is not None or req["proof"] is not None or type(req["expected_version"]) is not int or req["expected_version"] < 0:
                raise ValueError("WITNESS_REQUEST")
            pin = _hash(req["old"])
            version, head = self.anchor.snapshot()
            with closing(self.anchor._connect()) as db:
                row = db.execute("SELECT head FROM history WHERE version=?", (req["expected_version"],)).fetchone()
            if row != (pin,) or version < req["expected_version"]:
                raise ValueError("WITNESS_ROLLBACK")
        elif op == "cas":
            if uid not in self.writers:
                raise PermissionError("WITNESS_WRITE")
            version, old, new = req["expected_version"], _hash(req["old"]), _hash(req["new"])
            proof = req["proof"]
            if type(proof) is not dict or set(proof) != {"command", "signature", "recorded_at"}:
                raise ValueError("WITNESS_PROOF")
            envelope = proof["command"]
            if (type(envelope) is not dict or set(envelope) !=
                    {"domain", "registry_id", "policy", "actor", "action", "payload", "sequence", "previous"}
                    or envelope["domain"] != "quantstudio-trust-command-v1"
                    or envelope["registry_id"] != self.policy.registry_id
                    or envelope["policy"] != self.policy.fingerprint
                    or type(envelope["sequence"]) is not int or envelope["sequence"] != version + 1
                    or envelope["previous"] != old or envelope["action"] not in ("VERIFY", "REGISTER", "REVOKE")):
                raise ValueError("WITNESS_PROOF")
            self.policy.verify(envelope["actor"], ACTION_ROLE[envelope["action"]],
                               canonical(envelope), proof["signature"])
            from datetime import timedelta
            if abs(_now() - _time(proof["recorded_at"])) > timedelta(seconds=60):
                raise ValueError("WITNESS_PROOF_TIME")
            if digest(["quantstudio-trust-event-v1", envelope, proof["signature"], proof["recorded_at"]]) != new:
                raise ValueError("WITNESS_PROOF_HASH")
            self.proof_validator(proof, old, new)
            if not self.anchor.compare_and_swap_version(version, old, new):
                raise ValueError("WITNESS_CONFLICT")
            version, head = self.anchor.snapshot()
            # A concurrent writer may already have advanced the head. Never attest
            # that this request committed a different head.
            if version != req["expected_version"] + 1 or head != new:
                raise ValueError("WITNESS_CONFLICT")
        else:
            raise ValueError("WITNESS_REQUEST")
        statement = dict(domain=DOMAIN, witness_id=self.witness_id, nonce=nonce,
                         operation=op, version=version, head=head,
                         pin_version=req["expected_version"], pin_head=req["old"])
        signature = self.signing_key.sign(canonical(statement)).hex()
        self.receipt_log.append(statement, signature)
        _send(conn, dict(statement=statement, signature=signature))

    def serve_once(self, listener):
        conn, _ = listener.accept()
        with closing(conn):
            try:
                self.handle(conn)
            except (ValueError, PermissionError, OSError, TypeError, sqlite3.Error, KeyError, IndexError, AttributeError, OverflowError):
                logging.getLogger(__name__).warning("witness request rejected")
                try:
                    _send(conn, {"error": "WITNESS_REJECTED"})
                except OSError:
                    pass


class WitnessClient:
    """Anchor adapter. Every response is signed and bound to a fresh challenge."""
    def __init__(self, socket_path, witness_id, public_key, *, checkpoint, proof_provider=None, checkpoint_store=None, synthetic_ephemeral=False):
        if checkpoint_store is None and not synthetic_ephemeral:
            raise ValueError("WITNESS_PERSISTENT_PIN_REQUIRED")
        self.socket_path = str(socket_path)
        self.witness_id = _id(witness_id)
        self.key = Ed25519PublicKey.from_public_bytes(public_key)
        version, head = checkpoint
        if type(version) is not int or version < 0:
            raise ValueError("WITNESS_CHECKPOINT")
        self.checkpoint = (version, _hash(head))
        self._lock = threading.RLock()
        self.proof_provider = proof_provider
        self.checkpoint_store = checkpoint_store

    def _request(self, operation, version=None, old=None, new=None):
        if operation == "snapshot":
            if self.checkpoint_store is not None:
                self.checkpoint = self.checkpoint_store.load()
            version, old = self.checkpoint
        nonce = secrets.token_hex(32)
        proof = None
        if operation == "cas":
            if self.proof_provider is None:
                raise ValueError("WITNESS_PROOF_REQUIRED")
            proof = self.proof_provider(old, new)
        request = dict(operation=operation, nonce=nonce, expected_version=version, old=old, new=new, proof=proof)
        try:
            with closing(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)) as conn:
                conn.settimeout(5)
                conn.connect(self.socket_path)
                _send(conn, request)
                response = _receive(conn)
            if type(response) is not dict or set(response) != {"statement", "signature"}:
                raise ValueError("WITNESS_REJECTED")
            statement = response["statement"]
            if (type(statement) is not dict or set(statement) !=
                    {"domain", "witness_id", "nonce", "operation", "version", "head", "pin_version", "pin_head"}
                    or statement["domain"] != DOMAIN or statement["witness_id"] != self.witness_id
                    or statement["nonce"] != nonce or statement["operation"] != operation
                    or type(statement["version"]) is not int or statement["version"] < 0
                    or statement["pin_version"] != version or statement["pin_head"] != old):
                raise ValueError("WITNESS_RESPONSE")
            self.key.verify(bytes.fromhex(response["signature"]), canonical(statement))
            _hash(statement["head"])
            if operation == "cas" and (statement["version"] != version + 1 or statement["head"] != new):
                raise ValueError("WITNESS_RESPONSE")
            if operation == "snapshot":
                if statement["version"] < version or (statement["version"] == version and statement["head"] != old):
                    raise ValueError("WITNESS_ROLLBACK")
                updated = (statement["version"], statement["head"])
                if self.checkpoint_store is not None:
                    self.checkpoint_store.advance(self.checkpoint, updated)
                self.checkpoint = updated
            elif operation == "cas":
                updated = (statement["version"], statement["head"])
                if self.checkpoint_store is not None:
                    self.checkpoint_store.advance(self.checkpoint, updated)
                self.checkpoint = updated
            return statement["version"], statement["head"]
        except (OSError, InvalidSignature, TypeError, KeyError, ValueError):
            raise ValueError("WITNESS_UNAVAILABLE_OR_INVALID") from None

    def snapshot(self):
        with self._lock:
            return self._request("snapshot")

    def load(self):
        return self.snapshot()[1]

    def compare_and_swap(self, old, new):
        with self._lock:
            version, head = self.snapshot()
            if head != old:
                return False
            self._request("cas", version, old, new)
            return True


def registry_proof_provider(registry):
    """Export the last event only after validating the complete local chain."""
    def export(old, new):
        with closing(registry._connect()) as db:
            db.execute("BEGIN")
            state = registry._replay(db, new)
            row = db.execute("SELECT command,signature,recorded_at FROM events WHERE sequence=?",
                             (state["sequence"],)).fetchone()
            if row is None:
                raise ValueError("WITNESS_PROOF")
            envelope = json.loads(row[0])
            if envelope["previous"] != old:
                raise ValueError("WITNESS_PROOF")
            return dict(command=envelope, signature=row[1], recorded_at=row[2])
    return export


class WitnessCheckpointStore:
    """Durable client pin. Its directory must be independently protected."""
    @classmethod
    def create(cls, path, checkpoint):
        version, head = checkpoint
        if type(version) is not int or version < 0:
            raise ValueError("WITNESS_CHECKPOINT")
        _hash(head)
        path = _private_path(path)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE pin(id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER, head TEXT)")
            db.execute("INSERT INTO pin VALUES (1,?,?)", (version, head))
            db.commit()
        return cls(path)

    def __init__(self, path):
        self.path = _private_path(path)

    def _connect(self):
        info = self.path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("WITNESS_PIN_PRIVATE")
        return sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)

    def load(self):
        with closing(self._connect()) as db:
            row = db.execute("SELECT version,head FROM pin WHERE id=1").fetchone()
            if not row or type(row[0]) is not int or row[0] < 0:
                raise ValueError("WITNESS_CHECKPOINT")
            return row[0], _hash(row[1])

    def advance(self, previous, current):
        version, head = current
        _hash(head)
        if type(version) is not int or version < previous[0] or (version == previous[0] and head != previous[1]):
            raise ValueError("WITNESS_ROLLBACK")
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute("UPDATE pin SET version=?,head=? WHERE id=1 AND version=? AND head=?",
                                (version, head, *previous))
            if result.rowcount != 1:
                db.rollback()
                raise ValueError("WITNESS_PIN_CONFLICT")
            db.commit()


def registry_proof_validator(path, policy):
    """Replay a separately configured read-only registry snapshot before signing a CAS.

    The path is service configuration, never supplied by the IPC caller.
    The database may be untrusted for contents; signatures and the pinned new
    head are verified by the existing registry replay implementation.
    """
    from .trust_registry import TrustRegistry
    from pathlib import Path

    class ReplayVerifier:
        _apply_state = TrustRegistry._apply_state
        _replay = TrustRegistry._replay

        def __init__(self):
            self.policy = policy

    uri = Path(path).resolve().as_uri() + "?mode=ro"
    verifier = ReplayVerifier()

    def validate(proof, old, new):
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("BEGIN")
            state = verifier._replay(db, new)
            row = db.execute("SELECT command,signature,recorded_at FROM events WHERE sequence=?",
                             (state["sequence"],)).fetchone()
            if not row:
                raise ValueError("WITNESS_PROOF")
            expected = dict(command=json.loads(row[0]), signature=row[1], recorded_at=row[2])
            if expected != proof or expected["command"]["previous"] != old:
                raise ValueError("WITNESS_PROOF")
    return validate
