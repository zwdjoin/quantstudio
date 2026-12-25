import tempfile
import time
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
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
  q=TaskQueue(self.path,lease_seconds=1)
  task,_=q.enqueue('sync',{},'k'); q.claim(); self.q=TaskQueue(self.path,lease_seconds=1)
  self.assertEqual(self.q.get(task['task_id'])['state'],'running')
  time.sleep(1.05); self.q=TaskQueue(self.path,lease_seconds=1)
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
 def test_restart_recovers_running_row_without_lease(self):
  task,_=self.q.enqueue('sync',{},'missing-lease');self.q.claim()
  with self.q._db() as db:db.execute("UPDATE tasks SET lease_until=NULL WHERE task_id=?",(task['task_id'],))
  restarted=TaskQueue(self.path,lease_seconds=10)
  self.assertEqual(restarted.get(task['task_id'])['state'],'queued')
  self.assertGreater(restarted.claim()['attempts'],1)
 def test_manual_retry_is_linked_and_idempotent(self):
  task,_=self.q.enqueue('sync',{},'manual-retry-source');claim=self.q.claim()
  self.assertTrue(self.q.finish(task['task_id'],error_code='UPSTREAM_TIMEOUT',attempt=claim['attempts']))
  first,created=self.q.retry(task['task_id']);second,created_again=self.q.retry(task['task_id'])
  self.assertTrue(created);self.assertFalse(created_again)
  self.assertEqual(first['task_id'],second['task_id']);self.assertEqual(first['retry_of'],task['task_id'])
  self.assertEqual(second['state'],'queued')
 def test_manual_retry_rejects_user_key_collision(self):
  task,_=self.q.enqueue('sync',{},'retry-collision-source');claim=self.q.claim()
  self.assertTrue(self.q.finish(task['task_id'],error_code='UPSTREAM_TIMEOUT',attempt=claim['attempts']))
  self.q.enqueue('sync',{'other':True},'retry-'+task['task_id'])
  with self.assertRaisesRegex(ValueError,'RETRY_IDEMPOTENCY_CONFLICT'):self.q.retry(task['task_id'])
 def test_concurrent_manual_retry_creates_one_child(self):
  task,_=self.q.enqueue('sync',{},'retry-race-source');claim=self.q.claim()
  self.assertTrue(self.q.finish(task['task_id'],error_code='UPSTREAM_TIMEOUT',attempt=claim['attempts']))
  other=TaskQueue(self.path,lease_seconds=10);out=[]
  threads=[threading.Thread(target=lambda queue=queue:out.append(queue.retry(task['task_id']))) for queue in (self.q,other)]
  for thread in threads:thread.start()
  for thread in threads:thread.join(2)
  self.assertTrue(all(not thread.is_alive() for thread in threads))
  self.assertEqual(sorted(created for _,created in out),[False,True])
  self.assertEqual(len({item['task_id'] for item,_ in out}),1)
 def test_concurrent_enqueue_across_queue_instances_is_idempotent(self):
  queues=[TaskQueue(self.path,lease_seconds=10) for _ in range(8)]
  barrier=threading.Barrier(len(queues))
  def submit(queue):
   barrier.wait(timeout=10)
   return queue.enqueue('sync',{'scope':'all'},'concurrent-submit')
  with ThreadPoolExecutor(max_workers=len(queues)) as pool:
   results=list(pool.map(submit,queues))
  self.assertEqual(sum(created for _,created in results),1)
  self.assertEqual(len({task['task_id'] for task,_ in results}),1)
  with self.assertRaisesRegex(ValueError,'IDEMPOTENCY_CONFLICT'):
   queues[0].enqueue('sync',{'scope':'other'},'concurrent-submit')
 def test_capacity_is_enforced_across_queue_instances(self):
  queues=[TaskQueue(self.path,max_pending=1) for _ in range(2)]
  barrier=threading.Barrier(2)
  def submit(index):
   barrier.wait(timeout=10)
   try:
    return queues[index].enqueue('sync',{},'capacity-'+str(index))[1]
   except OverflowError:
    return False
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(submit,range(2)))
  self.assertEqual(sorted(results),[False,True])

class TimestampCompatibility(unittest.TestCase):
    def test_queue_timestamp_roundtrip_on_supported_python(self):
        from datetime import datetime, timezone
        from pfrt.market.task_queue import _parse, _stamp
        value = datetime(2024, 2, 29, 12, 30, tzinfo=timezone.utc)
        self.assertEqual(_parse(_stamp(value)), value)

class RecoveryBoundaryTests(unittest.TestCase):
    def test_legacy_queued_cancel_request_is_terminalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'queue.sqlite'
            queue=TaskQueue(path)
            task,_=queue.enqueue('sync',{},'legacy')
            with queue._db() as db:
                db.execute('UPDATE tasks SET cancel_requested=1 WHERE task_id=?',(task['task_id'],))
            restarted=TaskQueue(path)
            self.assertEqual(restarted.get(task['task_id'])['state'],'cancelled')
            self.assertIsNone(restarted.claim())
            self.assertEqual(restarted.events(task['task_id'])[-1]['code'],'USER_CANCELLED')

    def test_cancelled_expired_lease_is_terminal_on_restart_or_claim(self):
        from datetime import datetime, timedelta, timezone
        from pfrt.market.task_queue import _stamp
        for restart in (False, True):
            with self.subTest(restart=restart), tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'queue.sqlite'
                queue=TaskQueue(path)
                task,_=queue.enqueue('sync',{},'cancel-crash')
                claim=queue.claim()
                self.assertTrue(queue.cancel(task['task_id']))
                with queue._db() as db:
                    db.execute('UPDATE tasks SET lease_until=? WHERE task_id=?',
                               (_stamp(datetime.now(timezone.utc)-timedelta(seconds=1)),task['task_id']))
                recovered=TaskQueue(path) if restart else queue
                self.assertIsNone(recovered.claim())
                self.assertEqual(recovered.get(task['task_id'])['state'],'cancelled')
                self.assertEqual(recovered.events(task['task_id'])[-1]['code'],'USER_CANCELLED')
                self.assertFalse(recovered.heartbeat(task['task_id'],claim['attempts']))

    def test_delayed_retry_does_not_block_ready_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue=TaskQueue(Path(tmp)/'queue.sqlite')
            first,_=queue.enqueue('sync',{},'delayed')
            claim=queue.claim()
            self.assertTrue(queue.finish(first['task_id'],error_code='TIMEOUT',
                                         retry_after_seconds=3600,attempt=claim['attempts']))
            ready,_=queue.enqueue('sync',{},'ready')
            self.assertEqual(queue.claim()['task_id'],ready['task_id'])
            self.assertEqual(queue.get(first['task_id'])['state'],'queued')
