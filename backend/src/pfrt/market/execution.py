"""Stable execution protocol for durable background handlers."""
from dataclasses import dataclass
from threading import Event
from typing import Any, Callable, Protocol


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
    commit_guard:Callable[[],bool]
    def check_lease(self):
        if not self.lease_guard(): raise LeaseLost()
    def before_commit(self):
        self.cancellation_token.raise_if_cancelled()
        if not self.commit_guard():
            self.cancellation_token.raise_if_cancelled()
            raise LeaseLost()


@dataclass(frozen=True)
class ExecutionResult:
    status:str
    value:Any=None
    code:str|None=None


class Handler(Protocol):
    def execute(self, request:dict, context:ExecutionContext)->ExecutionResult: ...
