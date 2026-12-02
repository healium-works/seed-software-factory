"""Structured artifact contracts exchanged between workflow steps via GCS."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class ToolchainInfo(BaseModel):
    """Detected language, package manager, test runner, and linter info."""

    languages: list[str] = Field(default_factory=list)
    package_managers: list[str] = Field(default_factory=list)
    test_runners: list[str] = Field(default_factory=list)
    linters: list[str] = Field(default_factory=list)
    install_commands: list[str] = Field(default_factory=list)
    test_commands: list[str] = Field(default_factory=list)
    lint_commands: list[str] = Field(default_factory=list)


class RepoMap(BaseModel):
    """Deterministic repository map produced by step code before calling the LLM."""

    repo: str
    ref: str
    commit: str
    file_count: int
    files: list[str] = Field(default_factory=list)
    manifests: list[str] = Field(default_factory=list)
    ci_files: list[str] = Field(default_factory=list)
    toolchain: ToolchainInfo = Field(default_factory=ToolchainInfo)


class FileSelection(BaseModel):
    """Pass 1 output of analyze: files chosen from the repo tree."""

    files: list[str] = Field(default_factory=list)
    rationale: str = ""


class AnalyzeOutput(BaseModel):
    """Pass 2 output of analyze: structured codebase understanding."""

    summary: str
    relevant_files: list[str] = Field(default_factory=list)
    comparable_patterns: list[str] = Field(default_factory=list)
    existing_tests: list[str] = Field(default_factory=list)
    conventions: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class PlanOutput(BaseModel):
    """Output of the plan step."""

    summary: str
    files_to_modify: list[str] = Field(default_factory=list)
    files_to_create: list[str] = Field(default_factory=list)
    approach: list[str] = Field(default_factory=list)
    test_strategy: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)

    @property
    def allowed_paths(self) -> set[str]:
        return set(self.files_to_modify) | set(self.files_to_create)


class FileEdit(BaseModel):
    """Single file edit returned by the generate agent."""

    path: str
    action: Literal["create", "modify", "delete"]
    content: Optional[str] = None
    rationale: str = ""


class GenerateOutput(BaseModel):
    """Output of the generate step alongside patch.diff."""

    summary: str
    edits: list[FileEdit] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class TestRunSummary(BaseModel):
    """Outcome of one test/lint execution (baseline or patched)."""

    command: str
    exit_code: int
    passed: bool
    duration_seconds: float = 0.0


class TestResults(BaseModel):
    """Output of the deterministic test step."""

    baseline_passed: bool
    patched_passed: bool
    new_failures: list[str] = Field(default_factory=list)
    baseline_runs: list[TestRunSummary] = Field(default_factory=list)
    patched_runs: list[TestRunSummary] = Field(default_factory=list)


class ReviewOutput(BaseModel):
    """Output of the review step."""

    verdict: Literal["approve", "request_changes", "needs_human"]
    summary: str
    findings: list[str] = Field(default_factory=list)
    spec_coverage_notes: str = ""
