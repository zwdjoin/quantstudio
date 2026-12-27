"""Isolated task coordination and cooperative timeout checks."""
from concurrent.futures import ThreadPoolExecutor
import time

import pytest

from pfrt.datasets.data_operations import Operations
from pfrt.market.execution import ExecutionResult
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker


def test_dependency_waits_and_failure_is_durable(tmp_path):
    queue = TaskQueue(tmp_path / "queue.sqlite")
    first, _ = queue.enqueue("FIRST", {}, "first")
    second, _ = queue.enqueue("SECOND", {}, "second", depends_on=first["task_id"])
    with pytest.raises(ValueError, match="IDEMPOTENCY_CONFLICT"):
        queue.enqueue("SECOND", {}, "second")
    with ThreadPoolExecutor(max_workers=2) as pool:
        claimed = list(pool.map(lambda _: queue.claim(), range(2)))
    assert [t["task_id"] for t in claimed if t] == [first["task_id"]]
    queue.finish(first["task_id"], error_code="TEST_FAILURE", attempt=1)
    assert queue.claim() is None
    assert queue.get(second["task_id"])["error_code"] == "DEPENDENCY_FAILED"
    retried, _ = queue.retry(second["task_id"])
    assert queue.claim() is None
    assert queue.get(retried["task_id"])["error_code"] == "DEPENDENCY_FAILED"
    parent_retry, _ = queue.retry(first["task_id"])
    assert queue.claim()["task_id"] == parent_retry["task_id"]
    queue.finish(parent_retry["task_id"], attempt=1)
    child_retry, _ = queue.retry(retried["task_id"])
    assert queue.claim()["task_id"] == child_retry["task_id"]


def test_timeout_and_notification_acknowledgement(tmp_path):
    ops = Operations({"queue":tmp_path/"queue.sqlite", "raw_root":tmp_path/"raw"})
    class Slow:
        def execute(self, request, context):
            time.sleep(0.03)
            context.cancellation_token.raise_if_cancelled()
            return ExecutionResult("succeeded")
    task, _ = ops.queue.enqueue("SLOW", {}, "slow")
    Worker(ops.queue, {"SLOW":Slow()}, max_runtime_seconds=0.01).run_once()
    assert ops.queue.get(task["task_id"])["error_code"] == "TASK_TIMEOUT"
    notice = ops.status()["notifications"][0]
    assert notice["code"] == "TASK_TIMEOUT"
    assert ops.acknowledge(notice["event_id"])
    assert not ops.acknowledge(notice["event_id"])
    assert not ops.status()["notifications"]


def test_noncooperative_late_result_is_not_success(tmp_path):
    queue=TaskQueue(tmp_path/"queue.sqlite")
    class Slow:
        def execute(self, request, context):
            time.sleep(0.03)
            return ExecutionResult("succeeded")
    task,_=queue.enqueue("SLOW",{},"slow")
    Worker(queue,{"SLOW":Slow()},max_runtime_seconds=0.01).run_once()
    assert queue.get(task["task_id"])["error_code"]=="TASK_TIMEOUT"


def test_committed_result_is_not_reclassified_as_timeout(tmp_path):
    queue=TaskQueue(tmp_path/"queue.sqlite")
    class Committed:
        def execute(self, request, context):
            with context.before_commit():
                pass
            time.sleep(0.25)
            return ExecutionResult("succeeded")
    task,_=queue.enqueue("COMMIT",{},"commit")
    Worker(queue,{"COMMIT":Committed()},max_runtime_seconds=0.2).run_once()
    assert queue.get(task["task_id"])["state"]=="succeeded"
