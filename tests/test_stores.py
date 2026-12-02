"""Unit tests for InMemorySessionStore and LocalArtifactStore."""

from pathlib import Path
import pytest

from factory.contracts import (
    JobExecutionRef,
    Session,
    SessionSpec,
    SessionStatus,
    StepError,
    StepStatus,
    TokenUsage,
    load_workflow,
)
from factory.store import InMemorySessionStore, LocalArtifactStore


def test_session_and_step_lifecycle() -> None:
    wf = load_workflow(Path("workflows/seed-v1.yaml"))
    store = InMemorySessionStore()
    session = store.create_session(
        Session(spec=SessionSpec(repo="acme/api", task="Add logging")), wf
    )

    steps = store.list_steps(session.id)
    assert [s.name for s in steps] == wf.step_names()
    assert all(s.status == StepStatus.PENDING for s in steps)

    started = store.start_step_attempt(
        session.id,
        "analyze",
        job=JobExecutionRef(runner="local_docker", execution_name="exec-1"),
    )
    assert started.attempt == 1
    assert started.status == StepStatus.RUNNING
    assert store.get_session(session.id).status == SessionStatus.RUNNING

    done = store.complete_step(
        session.id,
        "analyze",
        status=StepStatus.SUCCEEDED,
        usage=TokenUsage(
            model="claude-sonnet-4-20250514",
            input_tokens=1000,
            output_tokens=500,
            cost_usd=0.0105,
        ),
    )
    assert done.status == StepStatus.SUCCEEDED
    updated = store.get_session(session.id)
    assert updated.totals.input_tokens == 1000
    assert updated.totals.output_tokens == 500
    assert updated.totals.cost_usd == 0.0105


def test_session_lease_acquisition_and_release() -> None:
    wf = load_workflow(Path("workflows/seed-v1.yaml"))
    store = InMemorySessionStore()
    session = store.create_session(
        Session(spec=SessionSpec(repo="acme/api", task="Fix bug")), wf
    )

    assert store.acquire_lease(session.id, "orch-1", ttl_seconds=60) is True
    assert store.acquire_lease(session.id, "orch-2", ttl_seconds=60) is False
    # Same owner can renew
    assert store.acquire_lease(session.id, "orch-1", ttl_seconds=60) is True
    store.release_lease(session.id, "orch-1")
    assert store.acquire_lease(session.id, "orch-2", ttl_seconds=60) is True


def test_local_artifact_store_per_attempt_and_checksum(tmp_path: Path) -> None:
    artifacts = LocalArtifactStore(root_dir=tmp_path)
    ref1 = artifacts.write_text("sess-1", "analyze", 1, "output.json", '{"ok": true}')
    ref2 = artifacts.write_text("sess-1", "analyze", 2, "output.json", '{"ok": false}')

    assert "attempt-1/output.json" in ref1.uri
    assert "attempt-2/output.json" in ref2.uri
    assert artifacts.read_text(ref1) == '{"ok": true}'
    assert artifacts.read_text(ref2) == '{"ok": false}'

    # Corrupt file on disk to verify checksum enforcement
    path = Path(ref1.uri.removeprefix("file://"))
    path.write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        artifacts.read_text(ref1)


def test_local_artifact_store_rejects_path_traversal(tmp_path: Path) -> None:
    artifacts = LocalArtifactStore(root_dir=tmp_path)
    with pytest.raises(ValueError, match="Invalid artifact filename"):
        artifacts.write_text("sess-1", "analyze", 1, "../escape.txt", "bad")


def test_step_failure_records_error() -> None:
    wf = load_workflow(Path("workflows/seed-v1.yaml"))
    store = InMemorySessionStore()
    session = store.create_session(
        Session(spec=SessionSpec(repo="acme/api", task="Test")), wf
    )
    store.start_step_attempt(session.id, "analyze")
    failed = store.complete_step(
        session.id,
        "analyze",
        status=StepStatus.FAILED,
        error=StepError(type="TimeoutError", message="Exceeded 600s"),
    )
    assert failed.status == StepStatus.FAILED
    assert failed.error.type == "TimeoutError"
