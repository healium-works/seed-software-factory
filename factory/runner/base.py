"""StepRunner protocol so Cloud Run Jobs and local Docker share one contract."""

from __future__ import annotations

from enum import StrEnum
from typing import Optional, Protocol

from pydantic import BaseModel


class ExecutionState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ExecutionHandle(BaseModel):
    runner: str
    execution_name: str
    session_id: str
    step_name: str
    attempt: int


class StepRunner(Protocol):
    """Launches and polls one step container."""

    def launch(
        self,
        session_id: str,
        step_name: str,
        attempt: int,
        *,
        env: Optional[dict[str, str]] = None,
        timeout_seconds: int = 600,
    ) -> ExecutionHandle: ...

    def status(self, handle: ExecutionHandle) -> ExecutionState: ...

    def cancel(self, handle: ExecutionHandle) -> None: ...
