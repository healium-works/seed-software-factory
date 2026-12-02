"""Unit tests for session, workflow, and artifact contracts."""

from pathlib import Path
import pytest

from factory.contracts import (
    AnalyzeOutput,
    PlanOutput,
    Session,
    SessionSpec,
    SessionStatus,
    WorkflowSpec,
    load_workflow,
)
from factory.llm.pricing import calculate_cost_usd


def test_seed_v1_workflow_loads_and_validates() -> None:
    wf = load_workflow(Path("workflows/seed-v1.yaml"))
    assert wf.version == "seed-v1"
    assert wf.step_names() == ["analyze", "plan", "generate", "test", "review"]
    assert wf.get_step("test").kind == "deterministic"
    assert wf.get_step("analyze").kind == "agent"


def test_workflow_rejects_forward_input_reference() -> None:
    with pytest.raises(ValueError, match="has not run before it"):
        WorkflowSpec.model_validate(
            {
                "version": "bad-v1",
                "name": "bad",
                "steps": [
                    {
                        "name": "step1",
                        "kind": "agent",
                        "agent": "a1",
                        "inputs": ["step2:output.json"],
                    },
                    {"name": "step2", "kind": "deterministic"},
                ],
            }
        )


def test_plan_allowed_paths() -> None:
    plan = PlanOutput(
        summary="Add health endpoint",
        files_to_modify=["app/main.py"],
        files_to_create=["tests/test_health.py"],
    )
    assert plan.allowed_paths == {"app/main.py", "tests/test_health.py"}


def test_session_defaults_and_json_roundtrip() -> None:
    session = Session(
        spec=SessionSpec(repo="acme/demo", task="Add rate limiter"),
    )
    assert session.status == SessionStatus.QUEUED
    assert len(session.id) == 12
    roundtrip = Session.model_validate_json(session.model_dump_json())
    assert roundtrip.id == session.id
    assert roundtrip.spec.repo == "acme/demo"


def test_analyze_output_schema_exports() -> None:
    schema = AnalyzeOutput.model_json_schema()
    assert "summary" in schema["properties"]
    assert "relevant_files" in schema["properties"]


def test_pricing_calculation() -> None:
    cost = calculate_cost_usd("claude-sonnet-4-20250514", 1_000_000, 1_000_000)
    assert cost == 18.0
