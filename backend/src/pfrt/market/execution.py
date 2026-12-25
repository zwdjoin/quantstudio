"""Stable execution protocol for durable background handlers."""
from dataclasses import dataclass
from contextlib import contextmanager
from typing import Any, Callable, ContextManager, Iterator, Optional, Protocol


class TaskCancelled(Exception):
    error_code = "TASK_CANCELLED"


class LeaseLost(Exception):
    error_code = "TASK_LEASE_LOST"


class CancellationToken:
    def __init__(self, check:Callable[[],bool]): self._check=check
    def cancelled(self): return bool(self._check())
    def raise_if_cancelled(self):
        if self.cancelled(): raise TaskCancelled()


@dataclass(frozen=True)
class ExecutionContext:
    task_id:str
    execution_id:str
    generation:int
    worker_id:str
    cancellation_token:CancellationToken
    lease_guard:Callable[[],bool]
    progress_reporter:Callable[[dict],bool]
    commit_guard:Callable[[],ContextManager[None]]
    checkpoint_guard:Optional[Callable[[],ContextManager[None]]]=None
    def check_lease(self):
        if not self.lease_guard(): raise LeaseLost()
    @contextmanager
    def before_checkpoint(self):
        self.cancellation_token.raise_if_cancelled()
        if self.checkpoint_guard is None:raise ValueError('CHECKPOINT_GUARD_REQUIRED')
        with self.checkpoint_guard():
            yield

    @contextmanager
    def before_commit(self):
        self.cancellation_token.raise_if_cancelled()
        with self.commit_guard():
            # commit_guard is the authoritative cancellation/generation check;
            # querying the queue again here would deadlock against its held
            # SQLite fencing transaction.
            yield


@dataclass(frozen=True)
class ExecutionResult:
    status:str
    value:Any=None
    code:Optional[str]=None
    retryable:bool=True


class Handler(Protocol):
    def execute(self, request:dict, context:ExecutionContext)->ExecutionResult: ...
