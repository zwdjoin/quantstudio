"""Level 2A Center idempotency, recovery and integrity checks (synthetic only)."""
import copy
import threading
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pfrt.cloud_validation_scale import build_payload
from pfrt.datasets.center import Center, Query
from pfrt.datasets.store import digest
from pfrt.market.task_queue import TaskQueue


class ConsistencyRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="qs-l2a-consistency-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.payload = build_payload(48, seed=320032)

    def center(self):
        return Center(self.root / "center")

    def query(self, version):
        return Query(version=version, dataset="market_bar", as_of="2030-01-01T00:00:00Z", limit=100)

    def test_repeated_package_and_task_key_are_idempotent(self):
        center = self.center()
        first = center.publish_request(self.payload, "same-package")
        second = center.publish_request(copy.deepcopy(self.payload), "same-package")
        self.assertEqual(first, second)
        changed = copy.deepcopy(self.payload)
        changed["market_bar"][0]["close"] = "99.99"
        changed["market_bar"][0]["open"] = "99.98"
        changed["market_bar"][0]["high"] = "100.00"
        changed["market_bar"][0]["low"] = "99.92"
        with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_CONFLICT"):
            center.publish_request(changed, "same-package")
        self.assertEqual(len(center.list_versions()), 1)

        queue = TaskQueue(self.root / "tasks.sqlite")
        task, created = queue.enqueue("center_import", {"request_id": "same-package"}, "task-key")
        repeated, created_again = queue.enqueue("center_import", {"request_id": "same-package"}, "task-key")
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(repeated["task_id"], task["task_id"])
        with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_CONFLICT"):
            queue.enqueue("center_import", {"request_id": "different"}, "task-key")

    def test_two_workers_claim_one_idempotent_task_once(self):
        path = self.root / "workers.sqlite"
        left, right = TaskQueue(path), TaskQueue(path)
        left.enqueue("center_import", {"request_id": "race"}, "race-key")
        gate = threading.Barrier(3)

        def claim(queue):
            gate.wait()
            return queue.claim()

        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(claim, left)
            b = pool.submit(claim, right)
            gate.wait()
            claims = [a.result(), b.result()]
        claimed = [item for item in claims if item is not None]
        self.assertEqual(len(claimed), 1)
        self.assertEqual(claimed[0]["attempts"], 1)

    def test_cancel_retry_and_worker_restart(self):
        path = self.root / "retry.sqlite"
        queue = TaskQueue(path)
        task, _ = queue.enqueue("center_import", {"request_id": "retry"}, "retry-key")
        running = queue.claim()
        self.assertEqual(running["task_id"], task["task_id"])
        self.assertTrue(queue.finish(task["task_id"], error_code="SYNTHETIC_FAILURE", retry_after_seconds=0))
        self.assertEqual(queue.get(task["task_id"])["state"], "queued")
        retried = queue.claim()
        self.assertEqual(retried["attempts"], 2)
        # Process restart does not revoke an unexpired lease. Model the crash
        # recovery contract by advancing the persisted lease deadline before
        # constructing the replacement queue; startup then reclaims this work.
        with queue._db() as db:
            db.execute("UPDATE tasks SET lease_until='2000-01-01T00:00:00Z' WHERE task_id=?", (task["task_id"],))
        queue = TaskQueue(path)
        self.assertEqual(queue.get(task["task_id"])["state"], "queued")
        running = queue.claim()
        self.assertEqual(running["attempts"], 3)
        self.assertTrue(queue.cancel(task["task_id"]))
        self.assertTrue(queue.finish(task["task_id"], result={"version": "synthetic"}))
        self.assertEqual(queue.get(task["task_id"])["state"], "cancelled")

    def test_publish_failpoints_recover_without_partial_visibility(self):
        center = self.center()
        for failpoint in ("before_rename", "after_rename", "before_commit"):
            request_id = "failed-" + failpoint
            visible_before = len(center.list_versions())
            with self.assertRaises(RuntimeError):
                center.publish_request(self.payload, request_id, failpoint)
            self.assertEqual(center.request_status(request_id)["state"], "NOT_COMMITTED")
            self.assertEqual(len(center.list_versions()), visible_before)
            center = Center(self.root / "center")
            center.recover()
            self.assertIsNone(center.request_status(request_id)["version"])
            version = center.publish_request(self.payload, request_id)
            self.assertEqual(len(center.fetch(self.query(version))), 48)

        with self.assertRaises(RuntimeError):
            center.publish_request(self.payload, "committed-lost-response", "after_commit")
        # Catalog commit is durable even though the caller lost its acknowledgement.
        center = Center(self.root / "center")
        center.recover()
        status = center.request_status("committed-lost-response")
        self.assertEqual(status["state"], "COMMITTED")
        self.assertEqual(center.publish_request(self.payload, "committed-lost-response"), status["version"])
        self.assertEqual(len(center.list_versions()), 4)

    def test_quarantined_quality_and_unknown_pit_are_not_upgraded(self):
        center = self.center()
        quarantined = copy.deepcopy(self.payload)
        quarantined["market_bar"][0]["quality"] = "QUARANTINED"
        version = center.publish_request(quarantined, "quarantine")
        manifest = center.verify(version, strict=True)
        self.assertEqual(manifest["quality_status"], "QUARANTINED")
        with self.assertRaisesRegex(ValueError, "QUALITY_REJECTED"):
            center.fetch(self.query(version))

        # Missing PIT availability is rejected during validation; it cannot be
        # silently converted into validated synthetic data.
        unknown_pit = copy.deepcopy(self.payload)
        unknown_pit["market_bar"][0]["available_at"] = None
        before = len(center.recover()["committed"])
        with self.assertRaises(ValueError):
            center.publish_request(unknown_pit, "unknown-pit")
        self.assertIsNone(center.request_status("unknown-pit"))
        self.assertEqual(len(center.recover()["committed"]), before)

        # Facts with an unknown unit are likewise fail closed by Center schema.
        unknown_unit = copy.deepcopy(self.payload)
        unknown_unit["facts"] = [{
            "instrument_id": unknown_unit["instruments"][0], "issuer_id": unknown_unit["master"][0]["issuer_id"],
            "period_end": unknown_unit["calendar"][0], "period_type": "annual", "accounting": "CAS",
            "statement": "income", "scope": "consolidated", "field": "revenue", "source": unknown_unit["source"],
            "currency": "CNY", "unit": "UNKNOWN", "value": "1", "event_time": unknown_unit["calendar"][0]+"T07:00:00Z",
            "published_at": unknown_unit["calendar"][0]+"T07:01:00Z", "available_at": unknown_unit["calendar"][0]+"T07:02:00Z", "revision": 1,
        }]
        with self.assertRaises(ValueError):
            center.publish_request(unknown_unit, "unknown-unit")
        self.assertIsNone(center.request_status("unknown-unit"))

    def test_backup_restore_preserves_hash_rows_refs_and_version(self):
        center = self.center()
        version = center.publish_request(self.payload, "backup-source")
        center.reference("synthetic-validation", version)
        manifest = center.verify(version, strict=True)
        backup = self.root / "backup"
        center.backup(backup)

        restored = Center(self.root / "restored")
        self.assertEqual(restored.restore_missing(backup), [version])
        recovered = restored.recover()
        self.assertEqual(recovered["committed"], [version])
        self.assertIn(("synthetic-validation", version), recovered["references"])
        restored_manifest = restored.verify(version, strict=True)
        self.assertEqual(restored_manifest, manifest)
        file_entry = restored_manifest["files"]["market_bar"]
        self.assertEqual(file_entry["rows"], 48)
        self.assertEqual(digest(restored.path(file_entry["path"])), file_entry["sha256"])
        self.assertEqual(restored.fetch(self.query(version)), center.fetch(self.query(version)))
        self.assertEqual(restored.latest_version(), version)


if __name__ == "__main__":
    unittest.main()
