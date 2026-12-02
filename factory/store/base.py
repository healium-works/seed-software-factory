"""Storage protocols for sessions (metadata) and artifacts (content)."""

from __future__ import annotations

from typing import Optional, Protocol

from factory.contracts.session import (
    ArtifactRef,
    JobExecutionRef,
    Session,
    SessionStatus,
    StepError,
    StepRecord,
    StepStatus,
    TokenUsage,
)
from factory.contracts.workflow import WorkflowSpec


class SessionStore(Protocol):
    """Metadata store for sessions and per-step state (Firestore in GCP, memory in tests)."""

    def create_session(self, session: Session, workflow: WorkflowSpec) -> Session: ...

    def get_session(self, session_id: str) -> Optional[Session]: ...

    def list_sessions(self, limit: int = 50) -> list[Session]: ...

    def update_session(
        self,
        session_id: str,
        *,
        status: Optional[SessionStatus] = None,
        current_step: Optional[str] = None,
        commit: Optional[str] = None,
        error: Optional[StepError] = None,
    ) -> Session: ...

    def get_step(self, session_id: str, step_name: str) -> Optional[StepRecord]: ...

    def list_steps(self, session_id: str) -> list[StepRecord]: ...

    def start_step_attempt(
        self,
        session_id: str,
        step_name: str,
        job: Optional[JobExecutionRef] = None,
    ) -> StepRecord: ...

    def complete_step(
        self,
        session_id: str,
        step_name: str,
        *,
        status: StepStatus,
        manifest: Optional[list[ArtifactRef]] = None,
        usage: Optional[TokenUsage] = None,
        error: Optional[StepError] = None,
    ) -> StepRecord: ...

    def acquire_lease(
        self, session_id: str, owner: str, ttl_seconds: int
    ) -> bool: ...

    def release_lease(self, session_id: str, owner: str) -> None: ...


class ArtifactStore(Protocol):
    """Immutable per-attempt artifact store (GCS in GCP, filesystem locally)."""

    def write_bytes(
        self,
        session_id: str,
        step_name: str,
        attempt: int,
        filename: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> ArtifactRef: ...

    def write_text(
        self,
        session_id: str,
        step_name: str,
        attempt: int,
        filename: str,
        text: str,
        content_type: str = "text/plain; charset=utf-8",
    ) -> ArtifactRef: ...

    def read_bytes(self, ref: ArtifactRef) -> bytes: ...

    def read_text(self, ref: ArtifactRef) -> str: ...
