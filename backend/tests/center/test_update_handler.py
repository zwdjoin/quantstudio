from pathlib import Path
from contextlib import contextmanager
import os
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from pfrt.datasets.day_store import DAY,summary
from pfrt.datasets.update_handler import LocalDayUpdateHandler
from pfrt.market.execution import CancellationToken,ExecutionContext
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker

class UpdateHandlerTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.src=self.root/'source';self.src.mkdir();self.dest=self.root/'database'
  self.file=self.src/'sh600000.day';self.file.write_bytes(DAY.pack(20240102,100,120,90,101,101.,100,0))
 def context(self,task='task-001',commit=True,cancel_check=lambda:False,progress=lambda p:True):
  @contextmanager
  def guard():
   if not commit: raise RuntimeError('TASK_COMMIT_REJECTED')
   yield
  return ExecutionContext(task,task,1,'worker-1',CancellationToken(cancel_check),lambda:True,progress,lambda:guard())
 def test_real_handler_import_and_idempotent_publish(self):
  handler=LocalDayUpdateHandler(self.src,self.dest);ctx=self.context()
  result=handler.execute({'mode':'full'},ctx);before=summary(self.dest)
  self.file.write_bytes(self.file.read_bytes()+DAY.pack(20240103,102,122,92,103,103.,120,0))
  repeated=handler.execute({'mode':'full'},ctx)
  self.assertEqual(result.value,before);self.assertEqual(repeated.value,before);self.assertEqual(summary(self.dest)['version'],before['version'])
 def test_worker_executes_real_handler_once_and_recovers_publish_before_finish(self):
  queue=TaskQueue(self.root/'tasks.sqlite',lease_seconds=3)
  task,created=queue.enqueue('LOCAL_INCREMENTAL',{'mode':'incremental'},'real-handler-1')
  late_cancel=[]
  def progress(value):
   if value.get('phase')=='complete':late_cancel.append(queue.cancel(task['task_id']))
   return True
  handler=LocalDayUpdateHandler(self.src,self.dest);worker=Worker(queue,{'LOCAL_INCREMENTAL':handler},heartbeat_seconds=1)
  # Exercise the real handler with a reporter that requests cancellation after
  # the SQLite publish transaction has committed.
  class ReportingHandler:
   def execute(self,request,context):
    proxy=SimpleNamespace(**context.__dict__);proxy.progress_reporter=progress;proxy.check_lease=context.check_lease;proxy.before_commit=context.before_commit
    return handler.execute(request,proxy)
  worker.handlers['LOCAL_INCREMENTAL']=ReportingHandler()
  self.assertTrue(created);worker.run_once();self.assertEqual(queue.get(task['task_id'])['state'],'succeeded',queue.get(task['task_id']));first=summary(self.dest)
  repeated,created=queue.enqueue('LOCAL_INCREMENTAL',{'mode':'incremental'},'real-handler-1')
  self.assertFalse(created);self.assertEqual(repeated['task_id'],task['task_id'])
  self.assertEqual(queue.get(task['task_id'])['state'],'succeeded')
  self.assertEqual(late_cancel,[False])
  self.assertEqual(summary(self.dest)['version'],first['version'])

 def test_restart_after_publish_before_finish_replays_same_publication(self):
  queue=TaskQueue(self.root/'tasks.sqlite',lease_seconds=2)
  task,_=queue.enqueue('LOCAL_INCREMENTAL',{'mode':'incremental'},'crash-window-1')
  claim=queue.claim();handler=LocalDayUpdateHandler(self.src,self.dest)
  context=ExecutionContext(task['task_id'],'execution-1',claim['attempts'],'worker-1',
   CancellationToken(lambda:False),lambda:queue.lease_valid(task['task_id'],claim['attempts']),
   lambda value:queue.set_progress(task['task_id'],value,claim['attempts']),
   lambda:queue.commit_fence(task['task_id'],claim['attempts']))
  first=handler.execute(queue.get(task['task_id'])['payload'],context)
  self.assertEqual(first.status,'succeeded')
  self.assertEqual(queue.get(task['task_id'])['state'],'running') # simulated process death before finish()
  import time
  time.sleep(2.05)
  restarted=TaskQueue(self.root/'tasks.sqlite',lease_seconds=2)
  worker=Worker(restarted,{'LOCAL_INCREMENTAL':handler},heartbeat_seconds=1)
  worker.run_once()
  self.assertEqual(restarted.get(task['task_id'])['state'],'succeeded')
  import sqlite3
  with sqlite3.connect(self.dest/'tdx-raw/catalog.sqlite') as db:
   self.assertEqual(db.execute('select count(*) from day_versions').fetchone()[0],1)
   self.assertEqual(db.execute('select count(*) from task_publications').fetchone()[0],1)

 def test_real_process_crash_after_store_commit_before_queue_finish(self):
  queue=TaskQueue(self.root/'crash-window.sqlite',lease_seconds=1)
  task,_=queue.enqueue('LOCAL_INCREMENTAL',{'mode':'incremental'},'real-process-crash')
  source,destination=self.src,self.dest
  child_code='''
import os,sys
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker
from pfrt.datasets.update_handler import LocalDayUpdateHandler
queue=TaskQueue(sys.argv[1],lease_seconds=1)
original=queue.finish
def crash_after_publication(task_id,**kwargs):
    if kwargs.get("result") is not None: os._exit(73)
    return original(task_id,**kwargs)
queue.finish=crash_after_publication
Worker(queue,{"LOCAL_INCREMENTAL":LocalDayUpdateHandler(sys.argv[2],sys.argv[3])}).run_once()
os._exit(74)
'''
  result=subprocess.run([sys.executable,'-c',child_code,str(queue.path),str(source),str(destination)],
                        env={**os.environ,'PYTHONPATH':str(Path(__file__).resolve().parents[2]/'src')},
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15)
  self.assertEqual(result.returncode,73,result.stderr.decode(errors='replace'))
  self.assertEqual(queue.get(task['task_id'])['state'],'running')
  import time
  time.sleep(1.05)
  restarted=TaskQueue(queue.path,lease_seconds=1)
  Worker(restarted,{'LOCAL_INCREMENTAL':LocalDayUpdateHandler(source,destination)}).run_once()
  self.assertEqual(restarted.get(task['task_id'])['state'],'succeeded')
  import sqlite3
  with sqlite3.connect(destination/'tdx-raw/catalog.sqlite') as db:
   self.assertEqual(db.execute('select count(*) from day_versions').fetchone()[0],1)
   self.assertEqual(db.execute('select count(*) from task_publications').fetchone()[0],1)

 def test_cancel_before_manifest_commit_leaves_no_version(self):
  handler=LocalDayUpdateHandler(self.src,self.dest)
  cancelled={'value':False}
  def progress(value):
   if value.get('phase')=='parse':cancelled['value']=True
   return True
  result=handler.execute({'mode':'incremental'},self.context(cancel_check=lambda:cancelled['value'],progress=progress))
  self.assertEqual(result.status,'cancelled')
  self.assertEqual(list((self.dest/'tdx-raw'/'staging').iterdir()),[])
  import sqlite3
  with sqlite3.connect(self.dest/'tdx-raw/catalog.sqlite') as db:
   self.assertEqual(db.execute('select count(*) from day_versions').fetchone()[0],0)
