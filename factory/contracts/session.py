"""Session and step state contracts stored in Firestore."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SessionStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    FAILED_TESTS = "failed_tests"
    CANCELLED = "cancelled"


class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class SessionSpec(BaseModel):
    """Input specification submitted to the Control Plane."""

    repo: str = Field(..., description="Target GitHub repo (owner/name or HTTPS URL)")
    ref: str = Field(default="main", description="Branch, tag, or ref to clone")
    commit: Optional[str] = Field(
        default=None, description="Pinned commit SHA resolved at session start"
    )
    task: str = Field(..., min_length=1, description="Task description / specification")
    requested_by: str = Field(default="anonymous")


class ArtifactRef(BaseModel):
    """Pointer to an immutable artifact stored in GCS or local storage."""

    name: str
    uri: str
    sha256: str
    size_bytes: int = 0


class TokenUsage(BaseModel):
    """Token counts and cost for a step or LLM call."""

    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class UsageTotals(BaseModel):
    """Aggregated token counts and cost across a session."""

    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class StepError(BaseModel):
    """Structured error recorded when a step fails."""

    type: str
    message: str


class JobExecutionRef(BaseModel):
    """Handle to the Cloud Run Job execution or local container."""

    runner: str = "cloud_run"
    execution_name: str = ""


class Lease(BaseModel):
    """Orchestrator ownership lease for crash-safe resumption."""

    owner: str
    expires_at: datetime


class StepRecord(BaseModel):
    """State of a single workflow step within a session."""

    name: str
    status: StepStatus = StepStatus.PENDING
    attempt: int = 0
    max_attempts: int = 2
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    job: Optional[JobExecutionRef] = None
    manifest: list[ArtifactRef] = Field(default_factory=list)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    error: Optional[StepError] = None

    def get_artifact(self, name: str) -> Optional[ArtifactRef]:
        for item in self.manifest:
            if item.name == name:
                return item
        return None


class Session(BaseModel):
    """Top-level workflow session record."""

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    spec: SessionSpec
    workflow_version: str = "seed-v1"
    status: SessionStatus = SessionStatus.QUEUED
    current_step: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    totals: UsageTotals = Field(default_factory=UsageTotals)
    lease: Optional[Lease] = None
    error: Optional[StepError] = None
