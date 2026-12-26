"""Synthetic RFC 3161 TSA and isolated anchor fault tests."""
import concurrent.futures
import hashlib
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest

from pfrt.datasets.trusted_time import TimestampPolicy, make_query, verify_timestamp, request_timestamp, save_receipt, TimestampLedger
from pfrt.datasets.versioned_anchor import VersionedAnchor


class TimestampTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = r = Path(cls.tmp.name)
        def run(*args):
            subprocess.run(["openssl", *args], cwd=r, check=True, capture_output=True)
        cls.openssl = staticmethod(run)
        (r / "newcerts").mkdir()
        (r / "index").touch()
        (r / "serial").write_text("01\n")
        (r / "crlnumber").write_text("01\n")
        (r / "ca.cnf").write_text("""
[ ca ]
default_ca = ca_default
[ ca_default ]
database = index
new_certs_dir = newcerts
certificate = ca.pem
private_key = ca.key
serial = serial
crlnumber = crlnumber
default_md = sha256
default_days = 2
default_crl_days = 2
policy = policy
unique_subject = no
[ policy ]
commonName = supplied
[ tsa_cert ]
basicConstraints = critical,CA:false
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,timeStamping
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid,issuer
[ tsa ]
default_tsa = tsa_config
[ tsa_config ]
serial = tsaserial
crypto_device = builtin
signer_cert = tsa.pem
certs = ca.pem
signer_key = tsa.key
signer_digest = sha256
default_policy = 1.2.3.4.1
other_policies = 1.2.3.4.1
digests = sha256
accuracy = secs:1
ordering = yes
tsa_name = yes
ess_cert_id_chain = no
ess_cert_id_alg = sha256
""")
        (r / "tsaserial").write_text("01\n")
        run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem",
            "-days", "3", "-subj", "/CN=Synthetic CA", "-addext", "basicConstraints=critical,CA:true",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        run("req", "-new", "-newkey", "rsa:2048", "-nodes", "-keyout", "tsa.key", "-out", "tsa.csr",
            "-subj", "/CN=Synthetic TSA")
        run("ca", "-batch", "-config", "ca.cnf", "-extensions", "tsa_cert", "-in", "tsa.csr", "-out", "tsa.pem")
        run("ca", "-gencrl", "-config", "ca.cnf", "-out", "crl.pem")
        cls.policy = TimestampPolicy(r / "ca.pem", r / "crl.pem", "1.2.3.4.1", "synthetic-v1")
        cls.digest = hashlib.sha256(b"synthetic").hexdigest()
        cls.query = make_query(cls.digest, cls.policy)
        (r / "query").write_bytes(cls.query)
        run("ts", "-reply", "-config", "ca.cnf", "-section", "tsa_config", "-queryfile", "query", "-out", "response")
        cls.response = (r / "response").read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_offline_valid_and_mismatch(self):
        receipt = verify_timestamp(self.digest, self.query, self.response, self.policy)
        self.assertFalse(receipt["strict_pit_allowed"])
        with self.assertRaises(ValueError):
            verify_timestamp("0"*64, self.query, self.response, self.policy)
        with self.assertRaises(ValueError):
            verify_timestamp(self.digest, make_query(self.digest, self.policy), self.response, self.policy)
        damaged = bytearray(self.response)
        damaged[-1] ^= 1
        with self.assertRaises(ValueError):
            verify_timestamp(self.digest, self.query, bytes(damaged), self.policy)

    def test_revoked_and_missing_crl_fail_closed(self):
        r = self.root
        self.openssl("ca", "-config", "ca.cnf", "-revoke", "tsa.pem")
        self.openssl("ca", "-gencrl", "-config", "ca.cnf", "-out", "revoked.pem")
        policy = TimestampPolicy(r / "ca.pem", r / "revoked.pem", "1.2.3.4.1", "revoked")
        with self.assertRaises(ValueError):
            verify_timestamp(self.digest, self.query, self.response, policy)
        policy = TimestampPolicy(r / "ca.pem", r / "ca.pem", "1.2.3.4.1", "missing-crl")
        with self.assertRaises(ValueError):
            verify_timestamp(self.digest, self.query, self.response, policy)

    def test_expired_signer_rejected(self):
        self.openssl("ca", "-batch", "-config", "ca.cnf", "-extensions", "tsa_cert",
                     "-startdate", "20200101000000Z", "-enddate", "20200102000000Z",
                     "-in", "tsa.csr", "-out", "expired.pem")
        self.openssl("ts", "-reply", "-config", "ca.cnf", "-section", "tsa_config",
                     "-signer", "expired.pem", "-queryfile", "query", "-out", "expired.tsr")
        with self.assertRaises(ValueError):
            verify_timestamp(self.digest, self.query, (self.root / "expired.tsr").read_bytes(), self.policy)

    def test_query_reencoding_cannot_reconsume_nonce(self):
        # certReq BOOLEAN changes, while imprint and nonce remain unchanged.
        modified = self.query.replace(b"\x01\x01\xff", b"\x01\x01\x00")
        self.assertNotEqual(modified, self.query)
        with tempfile.TemporaryDirectory() as directory:
            ledger = TimestampLedger.create(Path(directory) / "ledger.sqlite")
            ledger.consume(self.digest, self.query, self.response, self.policy)
            with self.assertRaisesRegex(ValueError, "REPLAY"):
                ledger.consume(self.digest, modified, self.response, self.policy)

    def test_nonce_and_future_time_required(self):
        self.openssl("ts", "-query", "-sha256", "-digest", self.digest, "-cert",
                     "-tspolicy", self.policy.policy_oid, "-no_nonce", "-out", "no-nonce")
        with self.assertRaisesRegex(ValueError, "NONCE"):
            verify_timestamp(self.digest, (self.root / "no-nonce").read_bytes(), self.response, self.policy)
        from datetime import datetime, timezone
        with self.assertRaisesRegex(ValueError, "FUTURE"):
            verify_timestamp(self.digest, self.query, self.response, self.policy,
                             now=datetime(2000, 1, 1, tzinfo=timezone.utc))

    def test_replay_and_policy_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = TimestampLedger.create(Path(directory) / "ledger.sqlite")
            ledger.consume(self.digest, self.query, self.response, self.policy)
            with self.assertRaisesRegex(ValueError, "REPLAY"):
                ledger.consume(self.digest, self.query, self.response, self.policy)
        wrong = TimestampPolicy(self.policy.ca_bundle, self.policy.crl_bundle, "1.2.3.4.2", "wrong")
        with self.assertRaises(ValueError):
            verify_timestamp(self.digest, self.query, self.response, wrong)

    def test_unavailable_and_private_receipts(self):
        with self.assertRaises(ValueError):
            request_timestamp(self.query, "http://invalid.example")
        with tempfile.TemporaryDirectory() as directory:
            receipt = verify_timestamp(self.digest, self.query, self.response, self.policy)
            save_receipt(directory, "test", self.query, self.response, receipt)
            self.assertEqual((Path(directory) / "test.tsr").stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                save_receipt(directory, "test", self.query, self.response, receipt)


class AnchorTests(unittest.TestCase):
    def test_cas_concurrency_rollback_and_tamper(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "anchor.sqlite"
            anchor = VersionedAnchor.create(path, "0"*64)
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                results = list(pool.map(lambda h: anchor.compare_and_swap_version(0, "0"*64, h),
                                        ["1"*64, "2"*64]))
            self.assertEqual(sorted(results), [False, True])
            version, head = anchor.snapshot()
            self.assertEqual(version, 1)
            self.assertFalse(anchor.compare_and_swap_version(version, head, "0"*64))
            with sqlite3.connect(path) as db:
                db.execute("UPDATE anchor SET head=?", ("0"*64,))
            with self.assertRaisesRegex(ValueError, "ANCHOR_HISTORY"):
                anchor.snapshot()
