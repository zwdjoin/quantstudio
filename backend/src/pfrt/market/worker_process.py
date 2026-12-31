"""Spawn trusted task handlers with queue fencing and bounded termination.

Only operator supplied, importable handler objects are supported. This is process
lifecycle isolation, not a sandbox for arbitrary code.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import multiprocessing
import os
import sys
import traceback
from multiprocessing.connection import wait
import os
import re
import threading
import time
import uuid

from pfrt.market.execution import (
    CancellationToken, ExecutionContext, ExecutionResult, LeaseLost, TaskCancelled,
)
from pfrt.market.task_queue import TaskQueue

_CODE = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")


def _run_handler(handler, payload, queue_options, task_id, attempt, worker_id, stop, sender):
    """Child owns its SQLite connections and all handler resources."""
    parent = multiprocessing.parent_process()
    if parent is not None:
        def watch_parent():
            wait([parent.sentinel])
            os._exit(1)
        threading.Thread(target=watch_parent, name="pfrt-parent-watch", daemon=True).start()
    try:
        queue = TaskQueue(**queue_options)

        def cancelled():
            if stop.is_set():
                return True
            task = queue.get(task_id)
            return (task is None or task["state"] != "running"
                    or bool(task["cancel_requested"]) or task["attempts"] != attempt)

        @contextmanager
        def fence(final):
            with queue.commit_fence(task_id, attempt, final=final):
                yield

        context = ExecutionContext(
            task_id=task_id, execution_id=uuid.uuid4().hex, generation=attempt,
            worker_id=worker_id, cancellation_token=CancellationToken(cancelled),
            lease_guard=lambda: queue.lease_valid(task_id, attempt),
            progress_reporter=lambda value: queue.set_progress(task_id, value, attempt),
            commit_guard=lambda: fence(True), checkpoint_guard=lambda: fence(False),
        )
        result = handler.execute(payload, context)
        if not isinstance(result, ExecutionResult):
            result = ExecutionResult("failed", code="HANDLER_RESULT_REQUIRED")
        sender.send(result)
    except TaskCancelled:
        sender.send(ExecutionResult("cancelled", code="TASK_CANCELLED"))
    except Exception as exc:
        if os.environ.get("PFRT_TEST_DEBUG_WORKER_ERRORS") == "1":
            traceback.print_exc(file=sys.stderr)
        code = getattr(exc, "error_code", None)
        if not isinstance(code, str) or not _CODE.fullmatch(code):
            code = "WORKER_ERROR"
        try:
            sender.send(ExecutionResult("failed", code=code))
        except (OSError, EOFError):
            pass
    finally:
        sender.close()


def run_isolated(handler, task, queue, worker_id, *, deadline, stopping, lease_lost):
    """Return a result and interruption code. Never signal unrelated processes.

    SQLite rolls back an interrupted queue transaction. Raw publication uses its
    own atomic catalog transaction and immutable files; replay checks the task's
    publication before continuing. A kill can leave unpublished staging files.
    """
    ctx = multiprocessing.get_context("spawn")
    stop = ctx.Event()
    receiver, sender = ctx.Pipe(duplex=False)
    options = dict(path=str(queue.path), max_pending=queue.max_pending,
                   max_payload_bytes=queue.max_payload_bytes, lease_seconds=queue.lease_seconds)
    process = ctx.Process(target=_run_handler, args=(
        handler, task["payload"], options, task["task_id"], task["attempts"],
        worker_id, stop, sender,
    ), name="pfrt-task-handler")
    reason = None
    try:
        process.start()
        sender.close()
        grace_until = None
        while True:
            now = time.monotonic()
            if reason is None:
                if lease_lost.is_set():
                    reason = "TASK_LEASE_LOST"
                elif stopping():
                    reason = "WORKER_STOPPED"
                elif deadline is not None and now >= deadline:
                    reason = "TASK_TIMEOUT"
                else:
                    current = queue.get(task["task_id"])
                    if current and current["cancel_requested"]:
                        reason = "TASK_CANCELLED"
                if reason:
                    stop.set()
                    grace_until = now + 0.5
            if receiver.poll(0.05):
                try:
                    result = receiver.recv()
                except EOFError:
                    result = None
                if reason:
                    return None, reason
                return result, None if result is not None else "TASK_PROCESS_EXIT"
            if not process.is_alive():
                # The child may send and exit after the timed poll above but
                # before is_alive(). Drain the pipe before declaring a crash.
                if receiver.poll():
                    try:
                        result = receiver.recv()
                    except EOFError:
                        result = None
                    if result is not None and not reason:
                        return result, None
                return None, reason or "TASK_PROCESS_EXIT"
            if grace_until is not None and time.monotonic() >= grace_until:
                return None, reason
    finally:
        sender.close()
        receiver.close()
        if process.pid is not None:
            process.join(timeout=0.1)
            if process.is_alive():
                process.terminate()
                process.join(timeout=2)
            if process.is_alive():
                process.kill()
                process.join()
            process.close()
