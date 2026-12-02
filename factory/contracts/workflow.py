"""Declarative workflow definition schema and YAML loader."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, Field, model_validator


class WorkflowStepSpec(BaseModel):
    """Definition of one step in a pre-defined workflow."""

    name: str = Field(..., min_length=1)
    kind: Literal["agent", "deterministic"] = "agent"
    description: str = ""
    agent: Optional[str] = None
    model: Optional[str] = None
    max_attempts: int = Field(default=2, ge=1, le=5)
    timeout_seconds: int = Field(default=600, ge=30, le=3600)
    inputs: list[str] = Field(
        default_factory=list,
        description="Artifact references in 'step_name:artifact_name' format",
    )
    outputs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_agent_fields(self) -> "WorkflowStepSpec":
        if self.kind == "agent" and not self.agent:
            raise ValueError(f"Agent step '{self.name}' must specify an 'agent' name")
        for ref in self.inputs:
            if ":" not in ref:
                raise ValueError(
                    f"Input '{ref}' in step '{self.name}' must use 'step_name:artifact_name' format"
                )
        return self


class WorkflowSpec(BaseModel):
    """Versioned pre-defined workflow specification."""

    version: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    description: str = ""
    steps: list[WorkflowStepSpec] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_step_graph(self) -> "WorkflowSpec":
        seen: set[str] = set()
        for step in self.steps:
            if step.name in seen:
                raise ValueError(f"Duplicate step name '{step.name}' in workflow '{self.version}'")
            for ref in step.inputs:
                src_step, _ = ref.split(":", 1)
                if src_step not in seen:
                    raise ValueError(
                        f"Step '{step.name}' references input from '{src_step}', "
                        "which has not run before it"
                    )
            seen.add(step.name)
        return self

    def get_step(self, name: str) -> WorkflowStepSpec:
        for step in self.steps:
            if step.name == name:
                return step
        raise KeyError(f"Step '{name}' not found in workflow '{self.version}'")

    def step_names(self) -> list[str]:
        return [s.name for s in self.steps]


def load_workflow(path: str | Path) -> WorkflowSpec:
    """Load and validate a YAML workflow file."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Workflow file not found: {file_path}")
    data = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    return WorkflowSpec.model_validate(data)
