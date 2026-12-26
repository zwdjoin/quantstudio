"""Synthetic trust-boundary tests. No market files or production keys."""
import json
import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pfrt.datasets.trust_registry import (
    Principal, TrustPolicy, TrustRegistry, AnchoredTrustRegistry, LocalHeadAnchor, canonical, command, digest, content_digest, producer_message,
)


class TrustRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "registry.sqlite"
        self.keys = {role: Ed25519PrivateKey.generate() for role in (
            "DATA_PRODUCER", "ARCHIVE_VERIFIER", "TRUST_ADMIN", "PIT_CONTROLLER", "AUDITOR")}
        self.scope = (("provider", "daily"),)
        self.policy = TrustPolicy("registry", {
            name: Principal(name, key.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw), self.scope)
            for name, key in self.keys.items()
        })
        self.clock = datetime(2025, 1, 2, 16, tzinfo=timezone.utc)
        self.time_patch = patch("pfrt.datasets.trust_registry._now", return_value=self.clock)
        self.time_patch.start()
        self.addCleanup(self.time_patch.stop)
        self.registry = TrustRegistry.create(self.path, self.policy)
        self.head, self.seq = self.policy.genesis, 0
        self.raw, self.meta = b"synthetic archive bytes", {"format": "synthetic"}

    def sign(self, role, message):
        return self.keys[role].sign(message).hex()

    def envelope(self, role, action, payload):
        env = command(self.policy, role, action, payload, sequence=self.seq + 1, previous=self.head)
        return env, self.sign(role, canonical(env))

    def append(self, role, action, payload, **kwargs):
        env, sig = self.envelope(role, action, payload)
        self.head = self.registry.append(env, sig, expected_head=self.head, **kwargs)
        self.seq += 1
        return self.head

    def statement(self, version=1):
        return dict(producer_id="DATA_PRODUCER", archive_id="archive", version=version,
                    provider_id="provider", dataset_id="daily", content_sha256=content_digest(self.raw),
                    metadata_sha256=digest(self.meta), event_time="2020-01-01T00:00:00Z",
                    expires_at="2025-01-03T00:00:00Z")

    def verification(self, statement=None, observed="2025-01-02T16:00:00Z"):
        statement = statement or self.statement()
        return dict(statement=statement, producer_signature=self.sign("DATA_PRODUCER", producer_message(statement)),
                    observed_at=observed)

    def verify(self, version=1):
        return self.append("ARCHIVE_VERIFIER", "VERIFY", self.verification(self.statement(version)),
                           raw=self.raw, metadata=self.meta)

    def register(self, version=1):
        ref = self.verify(version)
        self.append("TRUST_ADMIN", "REGISTER", dict(verification_hash=ref))
        return ref

    def check(self, ref, cutoff="2025-01-02T16:00:00Z", role="PIT_CONTROLLER"):
        env, sig = self.envelope(role, "CHECK", dict(verification_hash=ref, as_of=cutoff))
        return self.registry.read(env, sig, expected_head=self.head)

    def test_prospective_witness_never_proves_historical_pit(self):
        ref = self.register()
        result = self.check(ref)
        self.assertFalse(result["strict_pit_allowed"])
        self.assertEqual(result["time_basis"], "INDEPENDENT_LOCAL_WITNESS")
        with self.assertRaises(PermissionError):
            self.check(ref, "2020-01-01T00:00:00Z")
        with self.assertRaises(PermissionError):
            self.check(ref, "2025-01-03T00:00:00Z")

    def test_content_metadata_and_signature_tamper(self):
        payload = self.verification()
        for raw, meta in ((b"tampered", self.meta), (self.raw, {"format": "changed"})):
            with self.assertRaisesRegex(ValueError, "CONTENT"):
                self.append("ARCHIVE_VERIFIER", "VERIFY", payload, raw=raw, metadata=meta)
        payload["statement"]["event_time"] = "2019-01-01T00:00:00Z"
        with self.assertRaisesRegex(PermissionError, "SIGNATURE"):
            self.append("ARCHIVE_VERIFIER", "VERIFY", payload, raw=self.raw, metadata=self.meta)
        env, sig = self.envelope("ARCHIVE_VERIFIER", "VERIFY", self.verification())
        env["payload"]["observed_at"] = "2025-01-01T00:00:00Z"
        with self.assertRaisesRegex(PermissionError, "SIGNATURE"):
            self.registry.append(env, sig, expected_head=self.head, raw=self.raw, metadata=self.meta)

    def test_role_scope_and_time_denial(self):
        for action, payload in (("VERIFY", self.verification()), ("REGISTER", {"verification_hash": "a"*64}),
                                ("REVOKE", {"verification_hash": "a"*64, "reason": "test"})):
            with self.assertRaises(PermissionError):
                self.append("DATA_PRODUCER", action, payload, raw=self.raw, metadata=self.meta)
        for observed in ("2024-01-01T00:00:00Z", "2025-01-02T17:00:00Z"):
            with self.assertRaisesRegex(ValueError, "TIME"):
                self.append("ARCHIVE_VERIFIER", "VERIFY", self.verification(observed=observed),
                            raw=self.raw, metadata=self.meta)
        s = self.statement()
        s["dataset_id"] = "other"
        with self.assertRaises(PermissionError):
            self.append("ARCHIVE_VERIFIER", "VERIFY", self.verification(s), raw=self.raw, metadata=self.meta)
        ref = self.register()
        with self.assertRaises(PermissionError):
            self.check(ref, role="DATA_PRODUCER")

    def test_version_order_duplicate_revoke_and_audit(self):
        ref2 = self.register(2)
        with self.assertRaisesRegex(ValueError, "DUPLICATE"):
            self.verify(2)
        ref1 = self.verify(1)
        with self.assertRaisesRegex(ValueError, "ROLLBACK"):
            self.append("TRUST_ADMIN", "REGISTER", dict(verification_hash=ref1))
        self.assertFalse(self.check(ref2)["strict_pit_allowed"])
        ref3 = self.register(3)
        with self.assertRaisesRegex(PermissionError, "SUPERSEDED"):
            self.check(ref2)
        self.append("TRUST_ADMIN", "REVOKE", dict(verification_hash=ref3, reason="withdrawn"))
        with self.assertRaisesRegex(PermissionError, "NOT_ACTIVE"):
            self.check(ref3)
        env, sig = self.envelope("AUDITOR", "AUDIT", {})
        events = self.registry.read(env, sig, expected_head=self.head)
        self.assertEqual([e["action"] for e in events],
                         ["VERIFY", "REGISTER", "VERIFY", "VERIFY", "REGISTER", "REVOKE"])
        self.assertNotIn("synthetic archive bytes", json.dumps(events))
        with self.assertRaises(PermissionError):
            env, sig = self.envelope("DATA_PRODUCER", "AUDIT", {})
            self.registry.read(env, sig, expected_head=self.head)

    def test_historical_supersession_boundaries_and_revocation(self):
        first = self.register(1)
        with patch("pfrt.datasets.trust_registry._now", return_value=datetime(2025, 1, 2, 18, tzinfo=timezone.utc)):
            second = self.append("ARCHIVE_VERIFIER", "VERIFY", self.verification(
                self.statement(2), observed="2025-01-02T18:00:00Z"), raw=self.raw, metadata=self.meta)
            self.append("TRUST_ADMIN", "REGISTER", dict(verification_hash=second))
            self.assertFalse(self.check(first, "2025-01-02T17:00:00Z")["strict_pit_allowed"])
            for cutoff in ("2025-01-02T18:00:00Z",):
                with self.assertRaisesRegex(PermissionError, "SUPERSEDED"):
                    self.check(first, cutoff)
            self.assertFalse(self.check(second, "2025-01-02T18:00:00Z")["strict_pit_allowed"])
            self.append("TRUST_ADMIN", "REVOKE", dict(verification_hash=second, reason="withdrawn"))
            with self.assertRaisesRegex(PermissionError, "NOT_ACTIVE"):
                self.check(second, "2025-01-02T18:00:00Z")
            with self.assertRaisesRegex(PermissionError, "SUPERSEDED"):
                self.check(first, "2025-01-02T18:00:00Z")
            self.assertFalse(self.check(first, "2025-01-02T17:00:00Z")["strict_pit_allowed"])

    def test_verified_is_not_registered_and_timezone_boundary(self):
        first = self.register()
        second = self.verify(2)
        self.assertFalse(self.check(first)["strict_pit_allowed"])
        with self.assertRaises(PermissionError):
            self.check(second)
        with patch("pfrt.datasets.trust_registry._now", return_value=datetime(2025, 1, 2, 18, tzinfo=timezone.utc)):
            self.append("TRUST_ADMIN", "REGISTER", dict(verification_hash=second))
            self.assertFalse(self.check(first, "2025-01-02T18:59:59+01:00")["strict_pit_allowed"])
            with self.assertRaisesRegex(PermissionError, "SUPERSEDED"):
                self.check(first, "2025-01-02T19:00:00+01:00")

    def test_versions_are_scoped_and_replayed_with_registration_time(self):
        scopes = (("provider", "daily"), ("other", "daily"), ("provider", "other"))
        self.policy = TrustPolicy("scoped", {k: Principal(v.role, v.public_key, scopes)
                                             for k, v in self.policy.principals.items()})
        self.registry = TrustRegistry.create(Path(self.tmp.name) / "scopes.sqlite", self.policy)
        self.head = self.policy.genesis
        first = self.register()
        for provider, dataset, archive in (("other", "daily", "archive"),
                                            ("provider", "other", "archive"),
                                            ("provider", "daily", "other")):
            statement = self.statement(2)
            statement.update(provider_id=provider, dataset_id=dataset, archive_id=archive)
            ref = self.append("ARCHIVE_VERIFIER", "VERIFY", self.verification(statement),
                              raw=self.raw, metadata=self.meta)
            self.append("TRUST_ADMIN", "REGISTER", dict(verification_hash=ref))
        self.registry = TrustRegistry(self.registry.path, self.policy)
        self.assertFalse(self.check(first)["strict_pit_allowed"])
        with sqlite3.connect(self.registry.path) as db:
            state = self.registry._replay(db, self.head)
        record = state["registered_versions"][("provider", "daily", "archive", 1)]
        self.assertEqual(record["registered_at"], self.clock.isoformat())
        self.assertEqual(record["verification_hash"], first)

    def test_registered_timestamp_tamper_fails_chain(self):
        ref = self.register()
        with sqlite3.connect(self.path) as db:
            db.execute("DROP TRIGGER no_update")
            db.execute("UPDATE events SET recorded_at=? WHERE hash=?",
                       ("2025-01-02T16:00:01+00:00", self.head))
        with self.assertRaisesRegex(ValueError, "CHAIN"):
            self.check(ref)

    def test_external_head_detects_database_rollback(self):
        self.verify()
        old = Path(self.tmp.name) / "old.sqlite"
        shutil.copy2(self.path, old)
        self.verify(2)
        rolled_back = TrustRegistry(old, self.policy)
        env, sig = self.envelope("AUDITOR", "AUDIT", {})
        with self.assertRaisesRegex(ValueError, "HEAD_MISMATCH"):
            rolled_back.read(env, sig, expected_head=self.head)
        with sqlite3.connect(self.path) as db:
            for sql in ("DELETE FROM events", "UPDATE events SET recorded_at='x'"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)

    def test_replay_and_policy_change_rejected(self):
        env, sig = self.envelope("ARCHIVE_VERIFIER", "VERIFY", self.verification())
        self.head = self.registry.append(env, sig, expected_head=self.head, raw=self.raw, metadata=self.meta)
        self.seq += 1
        with self.assertRaisesRegex(ValueError, "CHAIN"):
            self.registry.append(env, sig, expected_head=self.head, raw=self.raw, metadata=self.meta)
        changed = TrustPolicy("other", dict(self.policy.principals))
        other = TrustRegistry(self.path, changed)
        env, sig = self.envelope("AUDITOR", "AUDIT", {})
        with self.assertRaises(ValueError):
            other.read(env, sig, expected_head=self.head)

    def test_expired_now_cannot_be_revived_by_historical_cutoff(self):
        ref = self.register()
        with patch("pfrt.datasets.trust_registry._now", return_value=datetime(2025, 1, 4, tzinfo=timezone.utc)):
            with self.assertRaisesRegex(PermissionError, "EXPIRED"):
                self.check(ref)

    def test_clock_rollback_is_rejected(self):
        self.verify()
        with patch("pfrt.datasets.trust_registry._now", return_value=datetime(2025, 1, 1, tzinfo=timezone.utc)):
            with self.assertRaisesRegex(ValueError, "CLOCK_ROLLBACK"):
                self.append("TRUST_ADMIN", "REGISTER", dict(verification_hash=self.head))

    def test_anchor_is_not_taken_from_request_and_failed_cas_fails_closed(self):
        class Anchor:
            def __init__(self, head):
                self.head = head
            def load(self):
                return self.head
            def compare_and_swap(self, old, new):
                return False
        anchor = Anchor(self.head)
        facade = AnchoredTrustRegistry(self.registry, anchor)
        env, sig = self.envelope("ARCHIVE_VERIFIER", "VERIFY", self.verification())
        with self.assertRaisesRegex(RuntimeError, "ANCHOR_UPDATE_FAILED"):
            facade.append(env, sig, raw=self.raw, metadata=self.meta)
        env, sig = self.envelope("AUDITOR", "AUDIT", {})
        with self.assertRaisesRegex(ValueError, "HEAD_MISMATCH"):
            facade.read(env, sig)

    def test_admin_scope_applies_to_registration(self):
        principals = dict(self.policy.principals)
        admin = principals["TRUST_ADMIN"]
        principals["TRUST_ADMIN"] = Principal(admin.role, admin.public_key, (("other", "daily"),))
        self.policy = TrustPolicy("scoped", principals)
        self.registry = TrustRegistry.create(Path(self.tmp.name) / "scoped.sqlite", self.policy)
        self.head = self.policy.genesis
        ref = self.verify()
        with self.assertRaisesRegex(PermissionError, "SCOPE"):
            self.append("TRUST_ADMIN", "REGISTER", dict(verification_hash=ref))

    def test_read_rejects_clock_before_latest_event(self):
        ref = self.register()
        with patch("pfrt.datasets.trust_registry._now", return_value=datetime(2025, 1, 2, 18, tzinfo=timezone.utc)):
            self.append("ARCHIVE_VERIFIER", "VERIFY", self.verification(
                self.statement(2), observed="2025-01-02T18:00:00Z"), raw=self.raw, metadata=self.meta)
        with patch("pfrt.datasets.trust_registry._now", return_value=datetime(2025, 1, 2, 17, tzinfo=timezone.utc)):
            with self.assertRaisesRegex(PermissionError, "CLOCK_ROLLBACK"):
                self.check(ref)

    def test_local_anchor_persists_and_rejects_stale_cas(self):
        anchor_dir = Path(self.tmp.name) / "anchor"
        anchor_dir.mkdir(mode=0o700)
        anchor = LocalHeadAnchor.create(anchor_dir / "head.sqlite", self.head)
        facade = AnchoredTrustRegistry(self.registry, anchor)
        env, sig = self.envelope("ARCHIVE_VERIFIER", "VERIFY", self.verification())
        head = facade.append(env, sig, raw=self.raw, metadata=self.meta)
        self.assertEqual(LocalHeadAnchor(anchor.path).load(), head)
        self.assertFalse(anchor.compare_and_swap(self.head, head))
        self.head, self.seq = head, self.seq + 1
        env, sig = self.envelope("AUDITOR", "AUDIT", {})
        self.assertEqual(len(facade.read(env, sig)), 1)

    def test_admin_cannot_revoke_outside_scope(self):
        principals = dict(self.policy.principals)
        key = Ed25519PrivateKey.generate()
        self.keys["OTHER_ADMIN"] = key
        principals["OTHER_ADMIN"] = Principal("TRUST_ADMIN", key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw), (("other", "daily"),))
        self.policy = TrustPolicy("scoped", principals)
        self.registry = TrustRegistry.create(Path(self.tmp.name) / "scoped.sqlite", self.policy)
        self.head = self.policy.genesis
        ref = self.register()
        with self.assertRaisesRegex(PermissionError, "SCOPE"):
            self.append("OTHER_ADMIN", "REVOKE", dict(verification_hash=ref, reason="test"))

    def test_versioned_anchor_detects_registry_rollback_and_failed_cas(self):
        from pfrt.datasets.versioned_anchor import VersionedAnchor
        anchor_dir = Path(self.tmp.name) / "separate"
        anchor_dir.mkdir(mode=0o700)
        anchor = VersionedAnchor.create(anchor_dir / "anchor.sqlite", self.head)
        old = Path(self.tmp.name) / "old.sqlite"
        shutil.copy2(self.path, old)
        facade = AnchoredTrustRegistry(self.registry, anchor)
        env, sig = self.envelope("ARCHIVE_VERIFIER", "VERIFY", self.verification())
        self.head = facade.append(env, sig, raw=self.raw, metadata=self.meta)
        self.seq += 1
        env, sig = self.envelope("AUDITOR", "AUDIT", {})
        with self.assertRaisesRegex(ValueError, "HEAD_MISMATCH"):
            AnchoredTrustRegistry(TrustRegistry(old, self.policy), anchor).read(env, sig)
        env, sig = self.envelope("ARCHIVE_VERIFIER", "VERIFY", self.verification(self.statement(2)))
        with patch.object(anchor, "compare_and_swap", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "ANCHOR_UPDATE_FAILED"):
                facade.append(env, sig, raw=self.raw, metadata=self.meta)
        env, sig = self.envelope("AUDITOR", "AUDIT", {})
        with self.assertRaisesRegex(ValueError, "HEAD_MISMATCH"):
            facade.read(env, sig)

    def test_registry_rejects_symlink_and_public_permissions(self):
        link = Path(self.tmp.name) / "link.sqlite"
        link.symlink_to(self.path)
        with self.assertRaises(PermissionError):
            TrustRegistry(link, self.policy)
        self.path.chmod(0o644)
        with self.assertRaises(PermissionError):
            TrustRegistry(self.path, self.policy)

    def test_key_separation_and_private_file(self):
        with self.assertRaisesRegex(ValueError, "KEY_SEPARATION"):
            TrustPolicy("registry", {"one": self.policy.principals["AUDITOR"],
                                     "two": self.policy.principals["AUDITOR"]})
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.path.chmod(0o644)
        with self.assertRaises(PermissionError):
            self.registry._connect()


if __name__ == "__main__":
    unittest.main()
