import tempfile
import threading
import time
import unittest
from pathlib import Path
from pfrt.market.execution import ExecutionResult, TaskCancelled, LeaseLost
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker

class FunctionHandler:
 def __init__(self,fn): self.fn=fn
 def execute(self,request,context): return self.fn(request,context)

class WorkerTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.q=TaskQueue(Path(self.tmp.name)/'q.sqlite',lease_seconds=3)
 def test_cancel_is_not_failure(self):
  seen=[]
  def run(req,ctx): self.q.cancel(ctx.task_id);seen.append(ctx.cancellation_token.cancelled());return ExecutionResult('cancelled')
  task,_=self.q.enqueue('sync',{},'cancel');Worker(self.q,{'sync':FunctionHandler(run)}).run_once()
  self.assertTrue(seen[0]);self.assertEqual(self.q.get(task['task_id'])['state'],'cancelled')
 def test_retry_is_bounded_and_redacted(self):
  class PrivateError(Exception):error_code='UPSTREAM_TIMEOUT'
  count=[]
  def run(req,ctx):count.append(1);raise PrivateError('/Users/private/key secret')
  task,_=self.q.enqueue('sync',{},'retry');w=Worker(self.q,{'sync':FunctionHandler(run)},max_attempts=2,retry_base_seconds=0)
  w.run_once();self.assertEqual(self.q.get(task['task_id'])['error_code'],'UPSTREAM_TIMEOUT')
  w.run_once();self.assertEqual(self.q.get(task['task_id'])['state'],'failed');self.assertEqual(len(count),2)
  self.assertNotIn('private',str(self.q.events(task['task_id'])))
 def test_lease_renews_long_handler(self):
  task,_=self.q.enqueue('slow',{},'lease');seen=[]
  def run(req,ctx):time.sleep(3.3);seen.append(ctx.lease_guard());return ExecutionResult('succeeded')
  Worker(self.q,{'slow':FunctionHandler(run)},heartbeat_seconds=1).run_once()
  self.assertTrue(seen[0]);self.assertEqual(self.q.get(task['task_id'])['state'],'succeeded')
 def test_cancel_before_commit_prevents_publication(self):
  published=[];task,_=self.q.enqueue('sync',{},'race')
  def run(req,ctx):
   self.q.cancel(ctx.task_id)
   try:
    with ctx.before_commit(): published.append(1)
   except TaskCancelled: return ExecutionResult('cancelled')
   return ExecutionResult('succeeded')
  Worker(self.q,{'sync':FunctionHandler(run)}).run_once()
  self.assertEqual(published,[]);self.assertEqual(self.q.get(task['task_id'])['state'],'cancelled')
 def test_commit_wins_cancel_after_linearization(self):
  task,_=self.q.enqueue('sync',{},'commit');committed=[]
  competing_queue=TaskQueue(self.q.path,lease_seconds=3)
  cancel_result=[];cancel_threads=[]
  def run(req,ctx):
   with ctx.before_commit():
    cancel_thread=threading.Thread(target=lambda:cancel_result.append(competing_queue.cancel(ctx.task_id)))
    cancel_threads.append(cancel_thread);cancel_thread.start();time.sleep(.05);committed.append(1)
   return ExecutionResult('succeeded')
  Worker(self.q,{'sync':FunctionHandler(run)}).run_once()
  for cancel_thread in cancel_threads:cancel_thread.join(2)
  self.assertEqual(committed,[1]);self.assertEqual(cancel_result,[False]);self.assertEqual(self.q.get(task['task_id'])['state'],'succeeded')
  self.assertEqual(self.q.get(task['task_id'])['cancel_requested'],0)
 def test_stale_generation_cannot_commit_or_finish(self):
  task,_=self.q.enqueue('sync',{},'generation');old=self.q.claim();time.sleep(3.05);new=self.q.claim()
  self.assertGreater(new['attempts'],old['attempts']);self.assertFalse(self.q.begin_commit(task['task_id'],old['attempts']))
  self.assertFalse(self.q.finish(task['task_id'],result={},attempt=old['attempts']))

 def test_expired_lease_cannot_finish_before_reclaim(self):
  queue=TaskQueue(Path(self.tmp.name)/'short.sqlite',lease_seconds=1)
  task,_=queue.enqueue('sync',{},'expired-finish');claim=queue.claim();time.sleep(1.05)
  self.assertFalse(queue.finish(task['task_id'],result={},attempt=claim['attempts']))
  self.assertEqual(queue.get(task['task_id'])['state'],'running')
  self.assertIsNotNone(queue.claim())

 def test_commit_fence_serializes_cross_queue_lease_reclaim(self):
  queue=TaskQueue(Path(self.tmp.name)/'fence.sqlite',lease_seconds=1)
  other=TaskQueue(queue.path,lease_seconds=1)
  task,_=queue.enqueue('sync',{},'fence-race');old=queue.claim();claimed=[];done=threading.Event()
  with queue.commit_fence(task['task_id'],old['attempts']):
   thread=threading.Thread(target=lambda:(claimed.append(other.claim()),done.set()))
   thread.start();time.sleep(1.1)
   self.assertFalse(done.is_set())
  thread.join(2);self.assertTrue(done.is_set())
  self.assertGreater(claimed[0]['attempts'],old['attempts'])
  self.assertFalse(queue.finish(task['task_id'],result={'stale':True},attempt=old['attempts']))
  with self.assertRaises(LeaseLost):
   with queue.commit_fence(task['task_id'],old['attempts']):pass
 def test_restart_preserves_live_lease_and_recovers_expired_generation(self):
  queue=TaskQueue(Path(self.tmp.name)/'restart.sqlite',lease_seconds=1)
  task,_=queue.enqueue('sync',{},'restart');claim=queue.claim();q2=TaskQueue(queue.path,lease_seconds=1)
  self.assertEqual(q2.get(task['task_id'])['state'],'running')
  time.sleep(1.05);q2=TaskQueue(queue.path,lease_seconds=1)
  self.assertEqual(q2.get(task['task_id'])['state'],'queued');again=q2.claim();self.assertGreater(again['attempts'],claim['attempts'])

 def test_worker_stop_requeues_interrupted_execution(self):
  task,_=self.q.enqueue('sync',{},'stop');entered=threading.Event();holder={}
  def run(req,ctx):
   entered.set()
   while not ctx.cancellation_token.cancelled():time.sleep(.01)
   return ExecutionResult('cancelled',code='TASK_CANCELLED')
  worker=Worker(self.q,{'sync':FunctionHandler(run)},heartbeat_seconds=1);holder['thread']=threading.Thread(target=worker.run_once)
  holder['thread'].start();self.assertTrue(entered.wait(1));worker.stop();holder['thread'].join(2)
  self.assertFalse(holder['thread'].is_alive());self.assertEqual(self.q.get(task['task_id'])['state'],'queued')
