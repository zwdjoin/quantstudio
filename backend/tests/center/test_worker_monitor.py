import tempfile
import threading
import unittest
from pathlib import Path

from pfrt.market.execution import ExecutionResult
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker


class MonitorTests(unittest.TestCase):
    def test_running_status_and_paged_queue(self):
        entered=threading.Event();release=threading.Event()
        class Handler:
            def execute(self, request, context):
                entered.set()
                if not release.wait(5):raise RuntimeError('TEST_TIMEOUT')
                return ExecutionResult('succeeded',{'version':'synthetic'})
        with tempfile.TemporaryDirectory() as tmp:
            queue=TaskQueue(Path(tmp)/'tasks.sqlite')
            first,_=queue.enqueue('test',{},'first');queue.enqueue('test',{},'second')
            worker=Worker(queue,{'test':Handler()})
            thread=threading.Thread(target=worker.run_once);thread.start()
            try:
                self.assertTrue(entered.wait(5))
                state=worker.status()
                self.assertEqual((state['task_id'],state['generation']),(first['task_id'],1))
                self.assertIsNotNone(state['last_poll_at'])
                self.assertEqual(queue.statistics()['states'],{'queued':1,'running':1})
                self.assertEqual(len(queue.list(1,0)),1)
                self.assertNotEqual(queue.list(1,0)[0]['task_id'],queue.list(1,1)[0]['task_id'])
            finally:
                release.set();thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertIsNone(worker.status()['task_id'])
            self.assertEqual(queue.statistics()['states'],{'queued':1,'succeeded':1})
