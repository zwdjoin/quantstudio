"""RFC 3161 verification using OpenSSL. No implicit TSA or production admission."""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import urllib.request
import urllib.parse
import http.client

HEX = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class TimestampPolicy:
    ca_bundle: Path
    crl_bundle: Path
    policy_oid: str
    version: str
    openssl: str = ""
    openssl_sha256: str = ""
    ca_sha256: str = ""
    crl_sha256: str = ""
    trusted_uid: int = 0
    environment: str = "SYNTHETIC_TEST"

    def __post_init__(self):
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", self.policy_oid) or not self.version:
            raise ValueError("TSA_POLICY")
        if not Path(self.openssl).is_absolute() or not HEX.fullmatch(self.openssl_sha256):
            raise ValueError("TSA_TOOL_POLICY")
        if self.environment not in ("SYNTHETIC_TEST", "PRODUCTION_CONFIGURED"):
            raise ValueError("TSA_ENVIRONMENT")
        if not HEX.fullmatch(self.ca_sha256) or not HEX.fullmatch(self.crl_sha256):
            raise ValueError("TSA_TRUST_POLICY")


def _protected_file(path, *, executable=False, expected_hash=None, trusted_uid=0):
    path = Path(path)
    if not path.is_absolute() or path != path.resolve(strict=True):
        raise ValueError("TSA_PATH")
    for parent in path.parents:
        info = parent.lstat()
        if (os.getuid() != 0 and info.st_uid != os.getuid() and os.access(parent, os.W_OK)
                and not (info.st_uid == 0 and info.st_mode & stat.S_ISVTX)):
            raise ValueError("TSA_PATH_ACL")
        if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, trusted_uid) or (info.st_mode & 0o022 and not (info.st_uid == 0 and info.st_mode & stat.S_ISVTX)):
            raise ValueError("TSA_PATH_PERMISSIONS")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, trusted_uid)
                or info.st_mode & 0o022 or (executable and not info.st_mode & 0o111)):
            raise ValueError("TSA_FILE_PERMISSIONS")
        if os.getuid() != 0 and info.st_uid != os.getuid() and os.access(path, os.W_OK):
            raise ValueError("TSA_FILE_ACL")
        data = stream.read()
    if expected_hash and hashlib.sha256(data).hexdigest() != expected_hash:
        raise ValueError("TSA_FILE_DIGEST")
    return data


def _run(policy, args, root):
    env = {"PATH": os.defpath, "LC_ALL": "C", "TZ": "UTC",
           "OPENSSL_CONF": os.devnull, "SSL_CERT_FILE": str(root / "trust.pem"),
           "SSL_CERT_DIR": str(root / "empty")}
    try:
        _protected_file(policy.openssl, executable=True, expected_hash=policy.openssl_sha256, trusted_uid=policy.trusted_uid)
        result = subprocess.run([policy.openssl, *args], capture_output=True, timeout=20, env=env)
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("TSA_TOOL_UNAVAILABLE") from None
    if result.returncode:
        raise ValueError("TSA_VALIDATION_FAILED")
    return result.stdout


def _write(root, name, data):
    fd = os.open(root / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(data)


def make_query(sha256, policy):
    if not isinstance(sha256, str) or not HEX.fullmatch(sha256):
        raise ValueError("TSA_DIGEST")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        _run(policy, ["ts", "-query", "-sha256", "-digest", sha256, "-cert",
                      "-tspolicy", policy.policy_oid, "-out", str(root / "query")], root)
        return (root / "query").read_bytes()


def request_timestamp(query, endpoint, *, timeout=15):
    """Explicit operator-configured HTTPS endpoint; sends only the query."""
    parsed = urllib.parse.urlsplit(endpoint)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.fragment or not 0 < len(query) <= 65536 or not 0 < timeout <= 60):
        raise ValueError("TSA_ENDPOINT")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise ValueError("TSA_REDIRECT")
    req = urllib.request.Request(endpoint, data=query, headers={
        "Content-Type": "application/timestamp-query", "Accept": "application/timestamp-reply"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as response:
            token = response.read(1048577)
    except (OSError, ValueError, http.client.HTTPException):
        raise ValueError("TSA_UNAVAILABLE") from None
    if len(token) > 1048576:
        raise ValueError("TSA_RESPONSE_SIZE")
    return token


def _utcnow():
    return datetime.now(timezone.utc)


def verify_timestamp(sha256, query, response, policy):
    """Verify nonce, imprint, signer chain and current CRLs offline. Fail closed."""
    if not isinstance(sha256, str) or not HEX.fullmatch(sha256):
        raise ValueError("TSA_DIGEST")
    if not 0 < len(query) <= 65536 or not 0 < len(response) <= 1048576:
        raise ValueError("TSA_RESPONSE_SIZE")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "empty").mkdir(mode=0o700)
        ca = _protected_file(policy.ca_bundle, expected_hash=policy.ca_sha256, trusted_uid=policy.trusted_uid)
        crl = _protected_file(policy.crl_bundle, expected_hash=policy.crl_sha256, trusted_uid=policy.trusted_uid)
        _write(root, "trust.pem", ca + b"\n" + crl)
        _write(root, "query", query)
        _write(root, "response", response)
        common = ["ts", "-verify", "-in", str(root / "response"),
                  "-CAfile", str(root / "trust.pem"), "-CApath", str(root / "empty"),
                  "-CAstore", "file:" + str(root / "trust.pem"),
                  "-crl_check_all", "-x509_strict", "-tspolicy", policy.policy_oid]
        query_text = _run(policy, ["ts", "-query", "-in", str(root / "query"), "-text"], root)
        oid_line = b"Policy OID: " + policy.policy_oid.encode("ascii")
        if oid_line not in query_text.splitlines():
            raise ValueError("TSA_POLICY_MISMATCH")
        nonce = re.search(rb"Nonce: 0x([0-9A-Fa-f]+)", query_text)
        if not re.search(rb"Hash Algorithm: sha256\b", query_text) or not nonce:
            raise ValueError("TSA_QUERY_NONCE")
        _run(policy, common + ["-queryfile", str(root / "query")], root)
        _run(policy, common + ["-digest", sha256], root)
        detail = _run(policy, ["ts", "-reply", "-in", str(root / "response"), "-text"], root)
    if oid_line not in detail.splitlines():
        raise ValueError("TSA_POLICY_MISMATCH")
    match = re.search(rb"Time stamp: (.+) GMT", detail)
    if not match:
        raise ValueError("TSA_TIME")
    value = match.group(1).decode("ascii")
    parts = re.fullmatch(r"([A-Z][a-z]{2} +[0-9]{1,2} [0-9]{2}:[0-9]{2}:[0-9]{2})(?:\.([0-9]+))? ([0-9]{4})", value)
    if not parts:
        raise ValueError("TSA_TIME")
    try:
        stamp = datetime.strptime(parts.group(1) + " " + parts.group(3), "%b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc)
    except ValueError:
        raise ValueError("TSA_TIME") from None
    fraction = parts.group(2) or ""
    stamp = stamp.replace(microsecond=int((fraction + "000000")[:6]))
    accuracy_match = re.search(rb"Accuracy: (.+)", detail)
    timestamp_text = stamp.strftime("%Y-%m-%dT%H:%M:%S") + ("." + fraction if fraction else "") + "+00:00"
    now = _utcnow()
    if now.tzinfo is None or stamp > now + timedelta(seconds=30):
        raise ValueError("TSA_FUTURE_TIME")
    return dict(nonce=format(int(nonce.group(1), 16), "x"), message_sha256=sha256, token_sha256=hashlib.sha256(response).hexdigest(),
                query_sha256=hashlib.sha256(query).hexdigest(), timestamp=timestamp_text,
                accuracy=accuracy_match.group(1).decode("ascii") if accuracy_match else None,
                policy_oid=policy.policy_oid, policy_version=policy.version,
                trust_sha256=hashlib.sha256(ca).hexdigest(),
                crl_sha256=hashlib.sha256(crl).hexdigest(), strict_pit_allowed=False)


def save_receipt(directory, name, query, response, receipt):
    from .trust_registry import canonical, _private_path
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", name):
        raise ValueError("TSA_RECEIPT_NAME")
    root = _private_path(Path(directory) / (name + ".json")).parent
    for suffix, data in ((".tsq", query), (".tsr", response), (".json", canonical(receipt))):
        _write(root, name + suffix, data)


class TimestampLedger:
    """Private, append-only token consumption ledger for a single trust domain."""
    @classmethod
    def create(cls, path):
        from .trust_registry import _private_path
        import sqlite3
        from contextlib import closing
        path = _private_path(path)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
              CREATE TABLE tokens(token TEXT PRIMARY KEY, query TEXT NOT NULL UNIQUE, nonce TEXT NOT NULL UNIQUE, receipt TEXT NOT NULL);
              CREATE TRIGGER no_update BEFORE UPDATE ON tokens BEGIN SELECT RAISE(ABORT,'append only'); END;
              CREATE TRIGGER no_delete BEFORE DELETE ON tokens BEGIN SELECT RAISE(ABORT,'append only'); END;
            """)
        return cls(path)

    def __init__(self, path):
        from .trust_registry import _private_path
        self.path = _private_path(path)

    def consume(self, sha256, query, response, policy):
        import sqlite3
        import stat
        from contextlib import closing
        from .trust_registry import canonical
        info = self.path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("TSA_LEDGER_PRIVATE")
        receipt = verify_timestamp(sha256, query, response, policy)
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)) as db:
            try:
                db.execute("INSERT INTO tokens VALUES (?,?,?,?)", (receipt["token_sha256"],
                           receipt["query_sha256"], receipt["nonce"], canonical(receipt).decode()))
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                raise ValueError("TSA_REPLAY") from None
        return receipt


class TimestampProvider:
    """Explicit endpoint and policy; audit sink must durably record each attempt."""
    def __init__(self, endpoint, policy, ledger, audit, *, environment, attempts=2, timeout=15):
        if environment != policy.environment:
            raise ValueError("TSA_ENVIRONMENT")
        if type(attempts) is not int or not 1 <= attempts <= 3 or not 0 < timeout <= 60:
            raise ValueError("TSA_REQUEST_POLICY")
        self.endpoint, self.policy, self.ledger, self.audit = endpoint, policy, ledger, audit
        self.environment, self.attempts, self.timeout = environment, attempts, timeout

    def obtain(self, sha256):
        query = make_query(sha256, self.policy)
        for attempt in range(1, self.attempts + 1):
            self.audit(dict(event="TSA_REQUEST", attempt=attempt, environment=self.environment,
                            query_sha256=hashlib.sha256(query).hexdigest()))
            try:
                response = request_timestamp(query, self.endpoint, timeout=self.timeout)
            except ValueError as exc:
                self.audit(dict(event="TSA_TRANSPORT_FAILED", attempt=attempt))
                if str(exc) == "TSA_UNAVAILABLE" and attempt < self.attempts:
                    continue
                raise
            # Invalid tokens are never retried as transport failures.
            try:
                receipt = self.ledger.consume(sha256, query, response, self.policy)
            except ValueError:
                self.audit(dict(event="TSA_VALIDATION_FAILED", attempt=attempt))
                raise
            self.audit(dict(event="TSA_VERIFIED", token_sha256=receipt["token_sha256"],
                            environment=self.environment))
            return query, response, dict(receipt, environment=self.environment)
        raise ValueError("TSA_UNAVAILABLE")
