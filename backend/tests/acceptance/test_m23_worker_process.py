"""Process lifecycle tests with generated tasks and private temporary queues."""
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

from pfrt.market.execution import ExecutionResult
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker


class Slow:
    def execute(self, request, context):
        Path(request["marker"]).write_text(str(os.getpid()))
        time.sleep(30)
        return ExecutionResult("succeeded")


class Crash:
    def execute(self, request, context):
        os._exit(17)


class Commit:
    def execute(self, request, context):
        with context.before_commit():
            Path(request["marker"]).write_text("committed")
        return ExecutionResult("succeeded", {"ok": True})


def wait_for_marker(path):
    until = time.monotonic() + 10
    while not path.exists() and time.monotonic() < until:
        time.sleep(0.02)
    assert path.exists(), "child did not start"


def test_isolated_timeout_and_retry(tmp_path):
    queue = TaskQueue(tmp_path / "queue.sqlite")
    marker = tmp_path / "started"
    task, _ = queue.enqueue("SLOW", {"marker": str(marker)}, "timeout")
    worker = Worker(queue, {"SLOW": Slow()}, isolate_handlers=True, max_runtime_seconds=2)
    worker.run_once()
    assert marker.exists()
    assert queue.get(task["task_id"])["error_code"] == "TASK_TIMEOUT"
    assert queue.retry(task["task_id"])[1]
    assert not any(p.name == "pfrt-task-handler" for p in multiprocessing.active_children())


def test_isolated_cancel_and_stop_recovery(tmp_path):
    queue = TaskQueue(tmp_path / "queue.sqlite")
    for mode in ("cancel", "stop"):
        marker = tmp_path / mode
        task, _ = queue.enqueue("SLOW", {"marker": str(marker)}, mode)
        worker = Worker(queue, {"SLOW": Slow()}, isolate_handlers=True)
        thread = threading.Thread(target=worker.run_once)
        thread.start()
        wait_for_marker(marker)
        if mode == "cancel":
            assert queue.cancel(task["task_id"])
        else:
            worker.stop()
        thread.join(10)
        assert not thread.is_alive()
        assert queue.get(task["task_id"])["state"] == ("cancelled" if mode == "cancel" else "queued")
    assert not any(p.name == "pfrt-task-handler" for p in multiprocessing.active_children())


def test_isolated_crash_and_fenced_commit(tmp_path):
    queue = TaskQueue(tmp_path / "queue.sqlite")
    crash, _ = queue.enqueue("CRASH", {}, "crash")
    Worker(queue, {"CRASH": Crash()}, isolate_handlers=True, max_attempts=1).run_once()
    assert queue.get(crash["task_id"])["error_code"] == "TASK_PROCESS_EXIT"
    marker = tmp_path / "committed"
    task, _ = queue.enqueue("COMMIT", {"marker": str(marker)}, "commit")
    Worker(queue, {"COMMIT": Commit()}, isolate_handlers=True).run_once()
    assert marker.read_text() == "committed"
    assert queue.get(task["task_id"])["state"] == "succeeded"


@pytest.mark.skipif(os.name != "posix", reason="POSIX process status check")
def test_parent_crash_stops_child_and_expired_lease_recovers(tmp_path):
    queue = TaskQueue(tmp_path / "queue.sqlite", lease_seconds=1)
    marker = tmp_path / "started"
    task, _ = queue.enqueue("SLOW", {"marker": str(marker)}, "restart")
    script = tmp_path / "worker.py"
    script.write_text('''
import os, sys, time
from pathlib import Path
from pfrt.market.execution import ExecutionResult
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker
class Slow:
    def execute(self, request, context):
        Path(request["marker"]).write_text(str(os.getpid()))
        time.sleep(30)
        return ExecutionResult("succeeded")
if __name__ == "__main__":
    Worker(TaskQueue(sys.argv[1], lease_seconds=1), {"SLOW": Slow()},
           isolate_handlers=True).run_once()
''')
    parent = subprocess.Popen([sys.executable, str(script), str(queue.path)])
    try:
        wait_for_marker(marker)
        child = int(marker.read_text())
        parent.kill()
        parent.wait(timeout=5)
        until = time.monotonic() + 10
        while time.monotonic() < until:
            status = subprocess.run(["ps", "-p", str(child), "-o", "stat="],
                                    capture_output=True, text=True).stdout.strip()
            if not status or status.startswith("Z"):
                break
            time.sleep(0.05)
        else:
            pytest.fail("task process survived its parent")
        # A new worker can reclaim the expired lease and finish the same task.
        time.sleep(1.2)
        Worker(queue, {"SLOW": Commit()}, isolate_handlers=True).run_once()
        result = queue.get(task["task_id"])
        assert result["state"] == "succeeded" and result["attempts"] == 2
    finally:
        if parent.poll() is None:
            parent.kill()
            parent.wait(timeout=5)


def test_result_arriving_between_poll_and_child_exit(monkeypatch):
    """A completed child can write after the timed poll has returned false."""
    from types import SimpleNamespace
    import threading
    from pfrt.market import worker_process
    from pfrt.market.execution import ExecutionResult

    result=ExecutionResult('succeeded',{'ok':True})
    class Receiver:
        def __init__(self):self.polls=0
        def poll(self,*args):
            self.polls+=1
            return self.polls>1
        def recv(self):return result
        def close(self):pass
    class Sender:
        def close(self):pass
    class Process:
        pid=123
        def __init__(self,**kwargs):pass
        def start(self):pass
        def is_alive(self):return False
        def join(self,**kwargs):pass
        def close(self):pass
    context=SimpleNamespace(Event=threading.Event,Pipe=lambda **kw:(Receiver(),Sender()),Process=Process)
    monkeypatch.setattr(worker_process.multiprocessing,'get_context',lambda method:context)
    queue=SimpleNamespace(path='test',max_pending=1,max_payload_bytes=100,lease_seconds=60,
                          get=lambda ident:{'cancel_requested':False})
    value,error=worker_process.run_isolated(object(),{'task_id':'test','attempts':1,'payload':{}},
        queue,'worker',deadline=None,stopping=lambda:False,lease_lost=threading.Event())
    assert value==result and error is None
