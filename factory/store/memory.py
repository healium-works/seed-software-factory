"""In-memory SessionStore for fast unit tests and offline dry runs."""

from __future__ import annotations

from datetime import timedelta
from typing import Optional

from factory.contracts.session import (
    ArtifactRef,
    JobExecutionRef,
    Lease,
    Session,
    SessionStatus,
    StepError,
    StepRecord,
    StepStatus,
    TokenUsage,
    utc_now,
)
from factory.contracts.workflow import WorkflowSpec


class InMemorySessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._steps: dict[str, dict[str, StepRecord]] = {}
        self._step_order: dict[str, list[str]] = {}

    def create_session(self, session: Session, workflow: WorkflowSpec) -> Session:
        if session.id in self._sessions:
            raise ValueError(f"Session '{session.id}' already exists")
        stored = session.model_copy(deep=True)
        stored.workflow_version = workflow.version
        self._sessions[stored.id] = stored
        self._steps[stored.id] = {
            step.name: StepRecord(name=step.name, max_attempts=step.max_attempts)
            for step in workflow.steps
        }
        self._step_order[stored.id] = workflow.step_names()
        return stored.model_copy(deep=True)

    def get_session(self, session_id: str) -> Optional[Session]:
        s = self._sessions.get(session_id)
        return s.model_copy(deep=True) if s else None

    def list_sessions(self, limit: int = 50) -> list[Session]:
        ordered = sorted(
            self._sessions.values(), key=lambda s: s.created_at, reverse=True
        )
        return [s.model_copy(deep=True) for s in ordered[:limit]]

    def update_session(
        self,
        session_id: str,
        *,
        status: Optional[SessionStatus] = None,
        current_step: Optional[str] = None,
        commit: Optional[str] = None,
        error: Optional[StepError] = None,
    ) -> Session:
        session = self._sessions.get(session_id)
        if session is None:
            raise KeyError(f"Session '{session_id}' not found")
        if status is not None:
            session.status = status
        if current_step is not None:
            session.current_step = current_step
        if commit is not None:
            session.spec.commit = commit
        if error is not None:
            session.error = error
        session.updated_at = utc_now()
        return session.model_copy(deep=True)

    def get_step(self, session_id: str, step_name: str) -> Optional[StepRecord]:
        step = self._steps.get(session_id, {}).get(step_name)
        return step.model_copy(deep=True) if step else None

    def list_steps(self, session_id: str) -> list[StepRecord]:
        if session_id not in self._steps:
            return []
        steps = self._steps[session_id]
        return [
            steps[name].model_copy(deep=True)
            for name in self._step_order.get(session_id, list(steps.keys()))
            if name in steps
        ]

    def start_step_attempt(
        self,
        session_id: str,
        step_name: str,
        job: Optional[JobExecutionRef] = None,
    ) -> StepRecord:
        step = self._steps.get(session_id, {}).get(step_name)
        if step is None:
            raise KeyError(f"Step '{step_name}' not found in session '{session_id}'")
        step.status = StepStatus.RUNNING
        step.attempt += 1
        step.started_at = utc_now()
        step.ended_at = None
        step.error = None
        if job is not None:
            step.job = job
        session = self._sessions[session_id]
        session.status = SessionStatus.RUNNING
        session.current_step = step_name
        session.updated_at = utc_now()
        return step.model_copy(deep=True)

    def complete_step(
        self,
        session_id: str,
        step_name: str,
        *,
        status: StepStatus,
        manifest: Optional[list[ArtifactRef]] = None,
        usage: Optional[TokenUsage] = None,
        error: Optional[StepError] = None,
    ) -> StepRecord:
        step = self._steps.get(session_id, {}).get(step_name)
        if step is None:
            raise KeyError(f"Step '{step_name}' not found in session '{session_id}'")
        step.status = status
        step.ended_at = utc_now()
        if manifest is not None:
            step.manifest = list(manifest)
        if usage is not None:
            step.usage = usage
            session = self._sessions[session_id]
            session.totals.input_tokens += usage.input_tokens
            session.totals.output_tokens += usage.output_tokens
            session.totals.cost_usd = round(
                session.totals.cost_usd + usage.cost_usd, 6
            )
        if error is not None:
            step.error = error
        self._sessions[session_id].updated_at = utc_now()
        return step.model_copy(deep=True)

    def acquire_lease(self, session_id: str, owner: str, ttl_seconds: int) -> bool:
        session = self._sessions.get(session_id)
        if session is None:
            return False
        now = utc_now()
        if (
            session.lease is not None
            and session.lease.owner != owner
            and session.lease.expires_at > now
        ):
            return False
        session.lease = Lease(
            owner=owner, expires_at=now + timedelta(seconds=ttl_seconds)
        )
        session.updated_at = now
        return True

    def release_lease(self, session_id: str, owner: str) -> None:
        session = self._sessions.get(session_id)
        if session and session.lease and session.lease.owner == owner:
            session.lease = None
            session.updated_at = utc_now()
