"""RFC 3161 verification using OpenSSL. No implicit TSA or production admission."""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import urllib.request

HEX = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class TimestampPolicy:
    ca_bundle: Path
    crl_bundle: Path
    policy_oid: str
    version: str
    openssl: str = "openssl"

    def __post_init__(self):
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", self.policy_oid) or not self.version:
            raise ValueError("TSA_POLICY")


def _run(policy, args, root):
    env = {"PATH": os.defpath, "LC_ALL": "C", "TZ": "UTC",
           "OPENSSL_CONF": os.devnull, "SSL_CERT_FILE": str(root / "trust.pem"),
           "SSL_CERT_DIR": str(root / "empty")}
    try:
        executable = shutil.which(policy.openssl)
        if not executable:
            raise OSError()
        result = subprocess.run([executable, *args], capture_output=True, timeout=20, env=env)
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
    if not endpoint.startswith("https://") or len(query) > 65536:
        raise ValueError("TSA_ENDPOINT")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise ValueError("TSA_REDIRECT")
    req = urllib.request.Request(endpoint, data=query, headers={
        "Content-Type": "application/timestamp-query", "Accept": "application/timestamp-reply"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as response:
            token = response.read(1048577)
    except (OSError, ValueError):
        raise ValueError("TSA_UNAVAILABLE") from None
    if len(token) > 1048576:
        raise ValueError("TSA_RESPONSE_SIZE")
    return token


def verify_timestamp(sha256, query, response, policy, *, now=None):
    """Verify nonce, imprint, signer chain and current CRLs offline. Fail closed."""
    if not isinstance(sha256, str) or not HEX.fullmatch(sha256):
        raise ValueError("TSA_DIGEST")
    if not 0 < len(query) <= 65536 or not 0 < len(response) <= 1048576:
        raise ValueError("TSA_RESPONSE_SIZE")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "empty").mkdir(mode=0o700)
        ca, crl = Path(policy.ca_bundle).read_bytes(), Path(policy.crl_bundle).read_bytes()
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
    try:
        stamp = datetime.strptime(value.split(".")[0], "%b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc)
    except ValueError:
        raise ValueError("TSA_TIME") from None
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or stamp > now + timedelta(seconds=30):
        raise ValueError("TSA_FUTURE_TIME")
    return dict(nonce=format(int(nonce.group(1), 16), "x"), message_sha256=sha256, token_sha256=hashlib.sha256(response).hexdigest(),
                query_sha256=hashlib.sha256(query).hexdigest(), timestamp=stamp.isoformat(),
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
