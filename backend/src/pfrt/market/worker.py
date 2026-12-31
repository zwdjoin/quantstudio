"""Explicitly driven, single-threaded bounded worker. No background loop starts on import."""
from __future__ import annotations

import re
import threading
import time
import uuid
from datetime import datetime, timezone
import sys
import os
import traceback
try:
    import resource
except ImportError:
    resource=None
from pfrt.market.execution import CancellationToken, ExecutionContext, ExecutionResult, LeaseLost, TaskCancelled
from typing import Callable

_CODES = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")


class Worker:
    def __init__(self, queue, handlers: dict[str, Callable], *, heartbeat_seconds=None,
                 max_attempts=4, retry_base_seconds=2, retry_cap_seconds=300,
                 poll_seconds=0.05, max_runtime_seconds=None, isolate_handlers=False):
        if not isinstance(handlers, dict) or not handlers or not all(callable(getattr(h,"execute",None)) for h in handlers.values()):
            raise ValueError("HANDLERS")
        if heartbeat_seconds is None:
            heartbeat_seconds=max(0.1,min(10,queue.lease_seconds/3))
        if (isinstance(heartbeat_seconds,bool) or not isinstance(heartbeat_seconds,(int,float))
                or not 0.05 <= heartbeat_seconds < queue.lease_seconds):
            raise ValueError("HEARTBEAT_INTERVAL")
        if type(max_attempts) is not int or not 1 <= max_attempts <= 20:
            raise ValueError("MAX_ATTEMPTS")
        if (type(retry_base_seconds) is not int or retry_base_seconds < 0 or
                type(retry_cap_seconds) is not int or retry_cap_seconds < retry_base_seconds):
            raise ValueError("RETRY_LIMIT")
        if not isinstance(poll_seconds, (int, float)) or not 0.001 <= poll_seconds <= 5:
            raise ValueError("POLL_INTERVAL")
        if max_runtime_seconds is not None and (isinstance(max_runtime_seconds, bool) or
                not isinstance(max_runtime_seconds, (int, float)) or not 0 < max_runtime_seconds <= 86400):
            raise ValueError("TASK_RUNTIME_LIMIT")
        self.queue = queue
        self.handlers = dict(handlers)
        self.heartbeat_seconds = float(heartbeat_seconds)
        self.max_attempts = max_attempts
        self.retry_base_seconds = retry_base_seconds
        self.retry_cap_seconds = retry_cap_seconds
        self.poll_seconds = float(poll_seconds)
        self.max_runtime_seconds = max_runtime_seconds
        self.isolate_handlers = bool(isolate_handlers)
        self._stop = threading.Event()
        self._gate = threading.Lock()
        self.worker_id=uuid.uuid4().hex
        self._status_lock=threading.Lock()
        self._status={'task_id':None,'generation':None,'last_poll_at':None,'last_heartbeat_at':None,'error_code':None}

    def _update_status(self,**fields):
        with self._status_lock:self._status.update(fields)

    def status(self):
        with self._status_lock:state=dict(self._status)
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if resource else None
        return dict(state,worker_id=self.worker_id,stopping=self._stop.is_set(),
                    process_peak_rss_bytes=None if rss is None else rss if sys.platform=='darwin' else rss*1024)

    def stop(self):
        self._stop.set()

    def run_once(self):
        """Execute at most one claimed task and return its ID, or None."""
        if self._stop.is_set():
            return None
        if not self._gate.acquire(blocking=False):
            return None
        try:
            self._update_status(last_poll_at=datetime.now(timezone.utc).isoformat(),error_code=None)
            task = self.queue.claim()
            if task is None:
                return None
            ident = task["task_id"]
            attempt = task["attempts"]
            self._update_status(task_id=ident,generation=attempt,last_heartbeat_at=None)
            task = self.queue.get(ident)
            handler = self.handlers.get(task["kind"])
            if handler is None:
                self.queue.finish(ident, error_code="HANDLER_UNAVAILABLE",attempt=attempt)
                return ident
            lease_lost=threading.Event()
            heartbeat_stop=threading.Event()
            committing=threading.Event()
            def renew():
                while not heartbeat_stop.wait(self.heartbeat_seconds):
                    if committing.is_set():
                        continue
                    try:
                        if not self.queue.heartbeat(ident,attempt):
                            lease_lost.set()
                            return
                        self._update_status(last_heartbeat_at=datetime.now(timezone.utc).isoformat())
                    except Exception:
                        lease_lost.set()
                        return
            heartbeat=threading.Thread(target=renew,name='pfrt-task-lease',daemon=True)
            heartbeat.start()
            started = time.monotonic()
            timed_out = False
            def cancelled():
                nonlocal timed_out
                if self.max_runtime_seconds is not None and time.monotonic()-started >= self.max_runtime_seconds:
                    timed_out = True
                    return True
                return self._cancelled(ident, lease_lost)
            from contextlib import contextmanager
            @contextmanager
            def fenced_commit():
                committing.set()
                try:
                    with self.queue.commit_fence(ident,attempt):
                        yield
                finally:
                    committing.clear()
            @contextmanager
            def fenced_checkpoint():
                committing.set()
                try:
                    with self.queue.commit_fence(ident,attempt,final=False):
                        yield
                finally:
                    committing.clear()
            try:
                payload = task["payload"]
                context=ExecutionContext(
                    task_id=ident,execution_id=uuid.uuid4().hex,generation=attempt,worker_id=self.worker_id,
                    cancellation_token=CancellationToken(cancelled),
                    lease_guard=lambda:self.queue.lease_valid(ident,attempt),
                    progress_reporter=lambda value:self.queue.set_progress(ident,value,attempt),
                    commit_guard=fenced_commit,checkpoint_guard=fenced_checkpoint)
                if self.isolate_handlers:
                    from pfrt.market.worker_process import run_isolated
                    deadline = None if self.max_runtime_seconds is None else started+self.max_runtime_seconds
                    value, interruption = run_isolated(handler, task, self.queue, self.worker_id,
                        deadline=deadline, stopping=self._stop.is_set, lease_lost=lease_lost)
                    if interruption:
                        if interruption == 'TASK_LEASE_LOST':
                            return ident
                        if interruption == 'WORKER_STOPPED' and self.queue.abandon(ident,attempt):
                            return ident
                        # A publication may already have committed. Retrying the
                        # task checks its publication before writing again.
                        self.queue.finish(ident,error_code=interruption,attempt=attempt)
                        return ident
                else:
                    value = handler.execute(payload,context)
                if not isinstance(value,ExecutionResult):
                    raise TypeError("HANDLER_RESULT_REQUIRED")
                # A non-cooperative handler can return after its deadline.
                # A final publication already committed must retain its outcome.
                if self.max_runtime_seconds is not None and time.monotonic()-started >= self.max_runtime_seconds:
                    current = self.queue.get(ident)
                    if current and not current["commit_started"]:
                        timed_out = True
                    elif current and current["commit_started"] and value.status == "succeeded":
                        timed_out = False
                if timed_out:
                    self.queue.finish(ident,error_code="TASK_TIMEOUT",attempt=attempt)
                    return ident
                if value.status=='cancelled':
                    if timed_out: self.queue.finish(ident,error_code='TASK_TIMEOUT',attempt=attempt)
                    elif self._stop.is_set(): self.queue.abandon(ident,attempt)
                    else: self.queue.finish(ident,error_code='TASK_CANCELLED',attempt=attempt)
                    return ident
                if value.status!='succeeded':
                    code=value.code if isinstance(value.code,str) and _CODES.fullmatch(value.code) else 'HANDLER_FAILED'
                    if not value.retryable or task["attempts"] >= self.max_attempts:
                        self.queue.finish(ident,error_code=code,attempt=attempt)
                    else:
                        delay=min(self.retry_cap_seconds,self.retry_base_seconds*(2 ** max(0,task["attempts"])))
                        self.queue.finish(ident,error_code=code,retry_after_seconds=delay,attempt=attempt)
                    return ident
                result=value.value
                if lease_lost.is_set():
                    return ident
                self.queue.finish(ident, result=result,attempt=attempt)
            except TaskCancelled:
                if timed_out: self.queue.finish(ident,error_code='TASK_TIMEOUT',attempt=attempt)
                elif self._stop.is_set(): self.queue.abandon(ident,attempt)
                else: self.queue.finish(ident,error_code="TASK_CANCELLED",attempt=attempt)
            except Exception as exc:
                if os.environ.get("PFRT_TEST_DEBUG_WORKER_ERRORS") == "1":
                    traceback.print_exc(file=sys.stderr)
                code = getattr(exc, "error_code", None)
                if not isinstance(code, str) or not _CODES.fullmatch(code):
                    code = "WORKER_ERROR"
                if lease_lost.is_set():
                    return ident
                if task["attempts"] >= self.max_attempts:
                    self.queue.finish(ident, error_code=code,attempt=attempt)
                else:
                    delay = min(self.retry_cap_seconds,
                                self.retry_base_seconds * (2 ** max(0, task["attempts"])))
                    self.queue.finish(ident, error_code=code, retry_after_seconds=delay,attempt=attempt)
            return ident
        finally:
            self._update_status(task_id=None,generation=None)
            if 'heartbeat_stop' in locals():
                heartbeat_stop.set()
                heartbeat.join(timeout=self.heartbeat_seconds+0.5)
            self._gate.release()

    def _cancelled(self, task_id, lease_lost):
        if lease_lost.is_set(): raise LeaseLost()
        task = self.queue.get(task_id)
        return task is None or bool(task.get("cancel_requested")) or task.get("state") != "running" or self._stop.is_set()

    def run(self):
        """Run until stop; caller explicitly owns this bounded single-thread loop."""
        while not self._stop.is_set():
            try:result=self.run_once()
            except Exception:
                self._update_status(error_code='WORKER_POLL_FAILED')
                result=None
            if result is None:
                self._stop.wait(self.poll_seconds)
