import concurrent.futures
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path
import shutil
import socket
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pfrt.datasets.versioned_anchor import VersionedAnchor
from pfrt.datasets.trust_registry import Principal, TrustPolicy, TrustRegistry, AnchoredTrustRegistry, producer_message, command, canonical, digest
from pfrt.datasets.witness_service import WitnessService, WitnessClient, WitnessReceiptLog, registry_proof_provider, WitnessCheckpointStore, registry_proof_validator
from pfrt.datasets.historical_evidence import HistoricalEvidenceArchive


class WitnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.anchor = VersionedAnchor.create(self.root / "anchor.sqlite", "0"*64)
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        import os
        self.admin = Ed25519PrivateKey.generate()
        pub = self.admin.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.policy = TrustPolicy("test", {"admin": Principal("TRUST_ADMIN", pub)})
        self.proofs = {}
        self.service = WitnessService(self.anchor, self.key, "test", readers=[os.getuid()], writers=[os.getuid()],
                                      receipt_log=WitnessReceiptLog.create(self.root / "receipts.sqlite"), policy=self.policy, genesis="0"*64,
                                      proof_validator=lambda proof, old, new: None)
        self.listener = socket.socket(socket.AF_UNIX)
        self.address = str(self.root / "s")
        self.listener.bind(self.address)
        self.listener.listen(10)
        self.listener.settimeout(.1)
        self.stop = threading.Event()
        def serve():
            while not self.stop.is_set():
                try:
                    self.service.serve_once(self.listener)
                except socket.timeout:
                    pass
        self.thread = threading.Thread(target=serve, daemon=True)
        self.thread.start()
        self.addCleanup(self.shutdown)
        self.client = WitnessClient(self.address, "test", self.public, checkpoint=(0, "0"*64), synthetic_ephemeral=True, proof_provider=lambda old, new: self.proofs[new])

    def next_head(self, old, version, label):
        envelope = command(self.policy, "admin", "REGISTER", {"verification_hash": label*64},
                           sequence=version + 1, previous=old)
        signature = self.admin.sign(canonical(envelope)).hex()
        recorded_at = datetime.now(timezone.utc).isoformat()
        head = digest(["quantstudio-trust-event-v1", envelope, signature, recorded_at])
        self.proofs[head] = dict(command=envelope, signature=signature, recorded_at=recorded_at)
        return head

    def shutdown(self):
        self.stop.set()
        self.thread.join(timeout=6)
        self.listener.close()

    def test_signed_socket_cas_and_rollback_detection(self):
        backup = self.root / "backup.sqlite"
        shutil.copy2(self.anchor.path, backup)
        self.assertEqual(self.client.snapshot(), (0, "0"*64))
        head = self.next_head("0"*64, 0, "1")
        self.assertTrue(self.client.compare_and_swap("0"*64, head))
        self.assertFalse(self.client.compare_and_swap("0"*64, "2"*64))
        # Simulate an independently rolled-back witness store. Client retains its pin.
        self.service.anchor = VersionedAnchor(backup)
        with self.assertRaisesRegex(ValueError, "UNAVAILABLE_OR_INVALID"):
            self.client.snapshot()

    def test_unauthorized_and_wrong_signature_fail_closed(self):
        wrong = Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        with self.assertRaises(ValueError):
            WitnessClient(self.address, "test", wrong, checkpoint=(0, "0"*64), synthetic_ephemeral=True).snapshot()
        import os
        self.service.writers = frozenset()
        self.service.readers = frozenset([os.getuid()])
        with self.assertRaises(ValueError):
            self.client.compare_and_swap("0"*64, self.next_head("0"*64, 0, "1"))
        self.service.readers = frozenset()
        with self.assertRaises(ValueError):
            self.client.snapshot()
        self.assertEqual(self.anchor.snapshot(), (0, "0"*64))

    def test_concurrent_cas_and_unavailable(self):
        def advance(head):
            client = WitnessClient(self.address, "test", self.public, checkpoint=(0, "0"*64), synthetic_ephemeral=True, proof_provider=lambda old, new: self.proofs[new])
            try:
                return client.compare_and_swap("0"*64, self.next_head("0"*64, 0, head[0]))
            except ValueError:
                return False
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(advance, ["1"*64, "2"*64])), [False, True])
        absent = WitnessClient(str(self.root / "absent"), "test", self.public, checkpoint=(0, "0"*64), synthetic_ephemeral=True, proof_provider=lambda old, new: self.proofs[new])
        with self.assertRaises(ValueError):
            absent.snapshot()

    def test_registry_integration_and_forged_proof(self):
        producer, verifier = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
        def principal(role, key):
            return Principal(role, key.public_key().public_bytes(serialization.Encoding.Raw,
                serialization.PublicFormat.Raw), (("p", "d"),))
        policy = TrustPolicy("integration", {"producer": principal("DATA_PRODUCER", producer),
            "verifier": principal("ARCHIVE_VERIFIER", verifier)})
        registry = TrustRegistry.create(self.root / "registry.sqlite", policy)
        self.service.policy, self.service.genesis = policy, policy.genesis
        self.service.proof_validator = registry_proof_validator(registry.path, policy)
        self.service.anchor = VersionedAnchor.create(self.root / "anchor2.sqlite", policy.genesis)
        self.service.receipt_log = WitnessReceiptLog.create(self.root / "log2.sqlite")
        client = WitnessClient(self.address, "test", self.public, checkpoint=(0, policy.genesis), synthetic_ephemeral=True,
                               proof_provider=registry_proof_provider(registry))
        from datetime import timedelta
        import hashlib
        now = datetime.now(timezone.utc)
        raw, meta = b"synthetic", {"source": "test"}
        statement = dict(producer_id="producer", archive_id="a", version=1, provider_id="p",
            dataset_id="d", content_sha256=hashlib.sha256(raw).hexdigest(), metadata_sha256=digest(meta),
            event_time=now.isoformat(), expires_at=(now + timedelta(days=1)).isoformat())
        payload = dict(statement=statement, producer_signature=producer.sign(producer_message(statement)).hex(),
                       observed_at=now.isoformat())
        env = command(policy, "verifier", "VERIFY", payload, sequence=1, previous=policy.genesis)
        facade = AnchoredTrustRegistry(registry, client)
        head = facade.append(env, verifier.sign(canonical(env)).hex(), raw=raw, metadata=meta)
        self.assertEqual(client.snapshot(), (1, head))
        forged = WitnessClient(self.address, "test", self.public, checkpoint=(1, head), synthetic_ephemeral=True,
                               proof_provider=lambda old, new: dict(command=env, signature="00"*64,
                                                                   recorded_at=now.isoformat()))
        with self.assertRaises(ValueError):
            forged.compare_and_swap(head, "f"*64)
        # A correctly signed but semantically invalid event must not advance the witness.
        invalid = command(policy, "verifier", "VERIFY", {}, sequence=2, previous=head)
        signature = verifier.sign(canonical(invalid)).hex()
        recorded = datetime.now(timezone.utc).isoformat()
        invalid_head = digest(["quantstudio-trust-event-v1", invalid, signature, recorded])
        with sqlite3.connect(registry.path) as db:
            db.execute("INSERT INTO events VALUES (?,?,?,?,?)",
                       (2, canonical(invalid).decode(), signature, recorded, invalid_head))
        forged = WitnessClient(self.address, "test", self.public, checkpoint=(1, head),
            synthetic_ephemeral=True, proof_provider=lambda old, new: dict(
                command=invalid, signature=signature, recorded_at=recorded))
        with self.assertRaises(ValueError):
            forged.compare_and_swap(head, invalid_head)
        self.assertEqual(self.service.anchor.load(), head)


    def test_persistent_checkpoint_survives_client_restart(self):
        backup = self.root / "old-anchor.sqlite"
        shutil.copy2(self.anchor.path, backup)
        old_log = self.root / "old-log.sqlite"
        shutil.copy2(self.service.receipt_log.path, old_log)
        store = WitnessCheckpointStore.create(self.root / "pin.sqlite", (0, "0"*64))
        client = WitnessClient(self.address, "test", self.public, checkpoint=(0, "0"*64), synthetic_ephemeral=True,
            checkpoint_store=store, proof_provider=lambda old, new: self.proofs[new])
        head = self.next_head("0"*64, 0, "1")
        self.assertTrue(client.compare_and_swap("0"*64, head))
        self.assertEqual(store.load(), (1, head))
        self.service.anchor = VersionedAnchor(backup)
        self.service.receipt_log = WitnessReceiptLog(old_log)
        restarted = WitnessClient(self.address, "test", self.public, checkpoint=(0, "0"*64), synthetic_ephemeral=True,
                                  checkpoint_store=WitnessCheckpointStore(store.path))
        with self.assertRaises(ValueError):
            restarted.snapshot()

    def test_receipt_write_failure_blocks_future_requests(self):
        head = self.next_head("0"*64, 0, "1")
        # Fail only the CAS receipt, after the initial signed snapshot.
        original = self.service.receipt_log.append
        def fail_cas(statement, signature):
            if statement["operation"] == "cas":
                raise OSError("synthetic disk failure")
            return original(statement, signature)
        with patch.object(self.service.receipt_log, "append", side_effect=fail_cas):
            with self.assertRaises(ValueError):
                self.client.compare_and_swap("0"*64, head)
        self.assertEqual(self.anchor.snapshot(), (1, head))
        with self.assertRaises(ValueError):
            self.client.snapshot()

    def test_receipt_log_corruption_fails_closed(self):
        self.client.snapshot()
        with sqlite3.connect(self.service.receipt_log.path) as db:
            db.execute("DROP TRIGGER no_update")
            db.execute("UPDATE receipts SET body='{}'")
        with self.assertRaises(ValueError):
            self.client.snapshot()

    def test_provider_retries_transport_only_and_binds_environment(self):
        from types import SimpleNamespace
        from pfrt.datasets.trusted_time import TimestampProvider
        policy = SimpleNamespace(environment="SYNTHETIC_TEST")
        ledger = SimpleNamespace(consume=lambda *args: {"token_sha256": "1"*64})
        events = []
        with self.assertRaisesRegex(ValueError, "ENVIRONMENT"):
            TimestampProvider("https://example.invalid", policy, ledger, events.append,
                              environment="PRODUCTION_CONFIGURED")
        provider = TimestampProvider("https://example.invalid", policy, ledger, events.append,
                                     environment="SYNTHETIC_TEST")
        with patch("pfrt.datasets.trusted_time.make_query", return_value=b"query"), patch(
                "pfrt.datasets.trusted_time.request_timestamp",
                side_effect=[ValueError("TSA_UNAVAILABLE"), b"response"]):
            _, _, receipt = provider.obtain("0"*64)
        self.assertEqual(receipt["environment"], "SYNTHETIC_TEST")
        self.assertEqual([e["event"] for e in events],
                         ["TSA_REQUEST", "TSA_TRANSPORT_FAILED", "TSA_REQUEST", "TSA_VERIFIED"])

    def test_historical_material_is_not_validation(self):
        archive = HistoricalEvidenceArchive.create(self.root / "evidence.sqlite")
        ref = archive.archive({"HISTORICAL_OCSP": b"synthetic", "TSA_RESPONSE": b"token"},
                              policy_version="v1", message_sha256="0"*64)
        body, materials = archive.retrieve(ref)
        self.assertEqual(body["validation"], "NOT_PERFORMED")
        self.assertEqual(materials["HISTORICAL_OCSP"], b"synthetic")
        with self.assertRaises(PermissionError):
            archive.validate_historical(ref)
        with sqlite3.connect(archive.path) as db:
            db.execute("DROP TRIGGER blobs_update")
            db.execute("UPDATE blobs SET content=?", (b"tampered",))
        with self.assertRaisesRegex(ValueError, "INTEGRITY"):
            archive.retrieve(ref)
