"""Explicitly driven, single-threaded bounded worker. No background loop starts on import."""
from __future__ import annotations

import json
import re
import resource
import sys
import threading
import time
import uuid
from pfrt.market.execution import CancellationToken, ExecutionContext, ExecutionResult, LeaseLost, TaskCancelled
from typing import Callable

_CODES = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")


class Worker:
    def __init__(self, queue, handlers: dict[str, Callable], *, heartbeat_seconds=None,
                 max_attempts=4, retry_base_seconds=2, retry_cap_seconds=300,
                 poll_seconds=0.05):
        if not isinstance(handlers, dict) or not handlers or not all(callable(getattr(h,"execute",None)) for h in handlers.values()):
            raise ValueError("HANDLERS")
        if heartbeat_seconds is None:
            heartbeat_seconds=max(1,min(10,queue.lease_seconds//3))
        if type(heartbeat_seconds) is not int or heartbeat_seconds < 1 or heartbeat_seconds >= queue.lease_seconds:
            raise ValueError("HEARTBEAT_INTERVAL")
        if type(max_attempts) is not int or not 1 <= max_attempts <= 20:
            raise ValueError("MAX_ATTEMPTS")
        if (type(retry_base_seconds) is not int or retry_base_seconds < 0 or
                type(retry_cap_seconds) is not int or retry_cap_seconds < retry_base_seconds):
            raise ValueError("RETRY_LIMIT")
        if not isinstance(poll_seconds, (int, float)) or not 0.001 <= poll_seconds <= 5:
            raise ValueError("POLL_INTERVAL")
        self.queue = queue
        self.handlers = dict(handlers)
        self.heartbeat_seconds = heartbeat_seconds
        self.max_attempts = max_attempts
        self.retry_base_seconds = retry_base_seconds
        self.retry_cap_seconds = retry_cap_seconds
        self.poll_seconds = float(poll_seconds)
        self._stop = threading.Event()
        self._gate = threading.Lock()
        self.worker_id=uuid.uuid4().hex
        self._active_task=None
        self._loop_running=False
        self._started_at=None

    def stop(self):
        self._stop.set()

    def status(self):
        usage=resource.getrusage(resource.RUSAGE_SELF)
        peak=int(usage.ru_maxrss if sys.platform=='darwin' else usage.ru_maxrss*1024)
        active=dict(self._active_task) if self._active_task else None
        return {'worker_id':self.worker_id,'loop_running':self._loop_running,'stopping':self._stop.is_set(),
                'active_task':active,'process':{'pid':__import__('os').getpid(),'rss_peak_bytes':peak,
                'user_cpu_seconds':usage.ru_utime,'system_cpu_seconds':usage.ru_stime}}

    def run_once(self):
        """Execute at most one claimed task and return its ID, or None."""
        if self._stop.is_set():
            return None
        if not self._gate.acquire(blocking=False):
            return None
        try:
            task = self.queue.claim()
            if task is None:
                return None
            ident = task["task_id"]
            attempt = task["attempts"]
            task = self.queue.get(ident)
            execution_id=uuid.uuid4().hex
            self._active_task={'task_id':ident,'execution_id':execution_id,'generation':attempt,'started_at':task['updated_at']}
            if not self.queue.set_execution(ident,attempt,self.worker_id,execution_id):return ident
            if task["attempts"] > 1 and task["next_attempt_at"] > task["created_at"] and task["error_code"]:
                pass
            handler = self.handlers.get(task["kind"])
            if handler is None:
                self.queue.finish(ident, error_code="HANDLER_UNAVAILABLE",attempt=attempt)
                return ident
            lease_lost=threading.Event()
            heartbeat_stop=threading.Event()
            def renew():
                while not heartbeat_stop.wait(self.heartbeat_seconds):
                    try:
                        if not self.queue.heartbeat(ident,attempt):
                            lease_lost.set()
                            return
                    except Exception:
                        lease_lost.set()
                        return
            heartbeat=threading.Thread(target=renew,name='pfrt-task-lease',daemon=True)
            heartbeat.start()
            try:
                payload = task["payload"]
                context=ExecutionContext(
                    task_id=ident,execution_id=execution_id,generation=attempt,worker_id=self.worker_id,
                    cancellation_token=CancellationToken(lambda:self._cancelled(ident,lease_lost)),
                    lease_guard=lambda:self.queue.heartbeat(ident,attempt),
                    progress_reporter=lambda value:self.queue.set_progress(ident,value,attempt),
                    commit_guard=lambda:self.queue.begin_commit(ident,attempt))
                value = handler.execute(payload,context)
                if not isinstance(value,ExecutionResult):
                    raise TypeError("HANDLER_RESULT_REQUIRED")
                if value.status=='cancelled':
                    if self._stop.is_set(): self.queue.abandon(ident,attempt)
                    else: self.queue.finish(ident,error_code='TASK_CANCELLED',attempt=attempt)
                    return ident
                if value.status!='succeeded':
                    raise RuntimeError(value.code or 'HANDLER_FAILED')
                result=value.value
                if lease_lost.is_set():
                    return ident
                self.queue.finish(ident, result=result,attempt=attempt)
            except TaskCancelled:
                if self._stop.is_set(): self.queue.abandon(ident,attempt)
                else: self.queue.finish(ident,error_code="TASK_CANCELLED",attempt=attempt)
            except Exception as exc:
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
            if 'heartbeat_stop' in locals():
                heartbeat_stop.set()
                heartbeat.join(timeout=self.heartbeat_seconds+0.5)
            self._active_task=None
            self._gate.release()

    def _cancelled(self, task_id, lease_lost):
        if lease_lost.is_set(): raise LeaseLost()
        task = self.queue.get(task_id)
        return task is None or bool(task.get("cancel_requested")) or task.get("state") != "running" or self._stop.is_set()

    def run(self):
        """Run until stop; caller explicitly owns this bounded single-thread loop."""
        self._loop_running=True
        try:
            while not self._stop.is_set():
                if self.run_once() is None:
                    self._stop.wait(self.poll_seconds)
        finally:self._loop_running=False
