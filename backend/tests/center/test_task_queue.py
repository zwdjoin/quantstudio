import tempfile
import unittest
from pathlib import Path
from pfrt.market.task_queue import TaskQueue

class QueueTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.path=Path(self.tmp.name)/'q.sqlite'; self.q=TaskQueue(self.path,lease_seconds=10)
 def test_idempotency_claim_heartbeat_and_result(self):
  task,created=self.q.enqueue('tdx',{'symbol':'sh600000'},'same'); self.assertTrue(created)
  again,created=self.q.enqueue('tdx',{'symbol':'sh600000'},'same'); self.assertFalse(created); self.assertEqual(again['task_id'],task['task_id'])
  with self.assertRaisesRegex(ValueError,'IDEMPOTENCY_CONFLICT'):self.q.enqueue('tdx',{'symbol':'sz000001'},'same')
  claimed=self.q.claim(); self.assertEqual(claimed['state'],'running'); self.assertTrue(self.q.heartbeat(task['task_id']))
  self.assertTrue(self.q.finish(task['task_id'],result={'ok':True})); self.assertEqual(self.q.get(task['task_id'])['state'],'succeeded')
 def test_restart_recovers_running_and_cancel(self):
  task,_=self.q.enqueue('sync',{},'k'); self.q.claim(); self.q=TaskQueue(self.path)
  self.assertEqual(self.q.get(task['task_id'])['state'],'queued'); self.assertEqual(self.q.get(task['task_id'])['error_code'],None)
  self.assertTrue(self.q.cancel(task['task_id'])); self.assertEqual(self.q.get(task['task_id'])['state'],'cancelled')
 def test_retry_failure_redacts_and_audits(self):
  task,_=self.q.enqueue('sync',{},'k'); self.q.claim(); self.q.finish(task['task_id'],error_code='UPSTREAM_TIMEOUT',retry_after_seconds=30)
  self.assertEqual(self.q.get(task['task_id'])['state'],'queued'); self.assertEqual(self.q.get(task['task_id'])['error_code'],'UPSTREAM_TIMEOUT')
  self.q.pause(task['task_id']); self.assertEqual(self.q.get(task['task_id'])['state'],'paused'); self.q.resume(task['task_id'])
  claimed=self.q.claim()
  if claimed is None:
   with self.q._db() as db:db.execute("UPDATE tasks SET next_attempt_at='2000-01-01T00:00:00+00:00'")
   claimed=self.q.claim()
  self.q.finish(task['task_id'],error_code='path /secret/token')
  self.assertEqual(self.q.get(task['task_id'])['error_code'],'WORKER_ERROR'); self.assertEqual(len(self.q.events(task['task_id'])),7)
 def test_bounded_capacity(self):
  q=TaskQueue(self.path,max_pending=1); q.enqueue('sync',{},'one')
  with self.assertRaisesRegex(OverflowError,'QUEUE_FULL'):q.enqueue('sync',{},'two')

class TimestampCompatibility(unittest.TestCase):
    def test_queue_timestamp_roundtrip_on_supported_python(self):
        from datetime import datetime, timezone
        from pfrt.market.task_queue import _parse, _stamp
        value = datetime(2024, 2, 29, 12, 30, tzinfo=timezone.utc)
        self.assertEqual(_parse(_stamp(value)), value)
