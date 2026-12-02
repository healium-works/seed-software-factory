"""
Multi-Level Test Suite: M1 Analyze Step
Covers all 5 pytest tiers:
1. Architecture  (@pytest.mark.arch)
2. Functional    (@pytest.mark.functional)
3. Semantic      (@pytest.mark.semantic)
4. Performance   (@pytest.mark.perf)
5. Security      (@pytest.mark.security)
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import pytest

from factory.agents.analyzer import AnalyzerAgent
from factory.contracts import (
    AnalyzeOutput,
    RepoMap,
    Session,
    SessionSpec,
    StepStatus,
    TokenUsage,
    load_workflow,
)
from factory.llm.base import LLMResponse
from factory.steps.analyze import run_analyze_step
from factory.steps.repo_map import build_repo_map
from factory.steps.runtime import clone_repo, normalize_repo_url, safe_read_repo_file
from factory.store import InMemorySessionStore, LocalArtifactStore


class FakeLLMClient:
    """Deterministic fake LLMClient returning canned responses in sequence."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, str]] = []

    def complete(
        self,
        *,
        system: str,
        user: str,
        model: str,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> LLMResponse:
        self.calls.append({"system": system, "user": user, "model": model})
        if not self._responses:
            raise RuntimeError("FakeLLMClient ran out of canned responses")
        content = self._responses.pop(0)
        return LLMResponse(
            content=content,
            usage=TokenUsage(
                model=model,
                input_tokens=500,
                output_tokens=200,
                cost_usd=0.0045,
            ),
            stop_reason="end_turn",
        )


def _create_temp_git_repo(repo_dir: Path, files: dict[str, str]) -> str:
    """Create a real local git repository on branch `main` and return HEAD SHA."""
    repo_dir.mkdir(parents=True, exist_ok=True)
    for rel_path, content in files.items():
        target = repo_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    env = {
        "GIT_AUTHOR_NAME": "Factory Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Factory Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=repo_dir,
        check=True,
        capture_output=True,
        env=env,
    )
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_dir,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return sha


def _sample_python_repo_files() -> dict[str, str]:
    return {
        "pyproject.toml": (
            '[project]\nname = "demo-api"\nversion = "0.1.0"\n'
            'dependencies = ["fastapi", "pytest", "ruff"]\n'
        ),
        "uv.lock": "# lockfile\n",
        "app/main.py": "from fastapi import FastAPI\napp = FastAPI()\n",
        "tests/test_main.py": "def test_ok():\n    assert True\n",
        ".github/workflows/ci.yml": "name: CI\n",
        "README.md": "# Demo API\n",
    }


# ============================================================================
# 1. ARCHITECTURE TESTS
# ============================================================================


@pytest.mark.arch
def test_analyze_outputs_match_workflow_contract(tmp_path: Path) -> None:
    """Verify artifacts uploaded by run_analyze_step exactly match workflows/seed-v1.yaml."""
    wf = load_workflow(Path("workflows/seed-v1.yaml"))
    expected_outputs = set(wf.get_step("analyze").outputs)

    repo_dir = tmp_path / "origin-repo"
    _create_temp_git_repo(repo_dir, _sample_python_repo_files())

    store = InMemorySessionStore()
    artifacts = LocalArtifactStore(root_dir=tmp_path / "artifacts")
    session = store.create_session(
        Session(spec=SessionSpec(repo=str(repo_dir), ref="main", task="Add /healthz")),
        wf,
    )
    llm = FakeLLMClient(
        [
            json.dumps({"files": ["app/main.py", "tests/test_main.py"], "rationale": "Core app"}),
            json.dumps(
                {
                    "summary": "FastAPI service with pytest suite.",
                    "relevant_files": ["app/main.py"],
                    "comparable_patterns": ["FastAPI route decorators"],
                    "existing_tests": ["tests/test_main.py"],
                    "conventions": ["pytest functions"],
                    "risks": [],
                    "open_questions": [],
                }
            ),
        ]
    )

    rec = run_analyze_step(session.id, store=store, artifacts=artifacts, llm=llm)
    actual_outputs = {ref.name for ref in rec.manifest}
    assert actual_outputs == expected_outputs


# ============================================================================
# 2. FUNCTIONAL TESTS
# ============================================================================


@pytest.mark.functional
def test_analyze_step_end_to_end_python_repo(tmp_path: Path) -> None:
    """Verify shallow clone, commit pinning, 2-pass analysis, manifest, and token rollup."""
    wf = load_workflow(Path("workflows/seed-v1.yaml"))
    repo_dir = tmp_path / "py-repo"
    expected_sha = _create_temp_git_repo(repo_dir, _sample_python_repo_files())

    store = InMemorySessionStore()
    artifacts = LocalArtifactStore(root_dir=tmp_path / "artifacts")
    session = store.create_session(
        Session(spec=SessionSpec(repo=str(repo_dir), ref="main", task="Add health endpoint")),
        wf,
    )
    llm = FakeLLMClient(
        [
            json.dumps({"files": ["app/main.py"], "rationale": "Entrypoint"}),
            json.dumps(
                {
                    "summary": "Add GET /healthz to app/main.py.",
                    "relevant_files": ["app/main.py"],
                    "comparable_patterns": [],
                    "existing_tests": ["tests/test_main.py"],
                    "conventions": ["uv + pytest + ruff"],
                    "risks": [],
                    "open_questions": [],
                }
            ),
        ]
    )

    rec = run_analyze_step(session.id, store=store, artifacts=artifacts, llm=llm)
    assert rec.status == StepStatus.SUCCEEDED
    assert rec.attempt == 1
    assert rec.usage.input_tokens == 1000
    assert rec.usage.output_tokens == 400
    assert rec.usage.cost_usd == 0.009

    updated_session = store.get_session(session.id)
    assert updated_session is not None
    assert updated_session.spec.commit == expected_sha
    assert updated_session.totals.input_tokens == 1000
    assert updated_session.totals.cost_usd == 0.009

    repo_map = RepoMap.model_validate_json(artifacts.read_text(rec.get_artifact("repo-map.json")))
    assert repo_map.commit == expected_sha
    assert "python" in repo_map.toolchain.languages
    assert "uv" in repo_map.toolchain.package_managers
    assert "pytest" in repo_map.toolchain.test_runners
    assert "ruff" in repo_map.toolchain.linters

    analysis = AnalyzeOutput.model_validate_json(artifacts.read_text(rec.get_artifact("output.json")))
    assert analysis.relevant_files == ["app/main.py"]
    assert "Cloned repository" in artifacts.read_text(rec.get_artifact("logs.txt"))


@pytest.mark.functional
def test_repo_map_detects_nodejs_typescript_toolchain(tmp_path: Path) -> None:
    """Verify Node.js/TypeScript toolchain detection (pnpm, vitest, playwright, eslint, tsc)."""
    repo_dir = tmp_path / "node-repo"
    files = {
        "package.json": json.dumps(
            {
                "name": "web-app",
                "scripts": {"test": "vitest run", "lint": "eslint .", "typecheck": "tsc --noEmit"},
                "devDependencies": {
                    "typescript": "^5.6.0",
                    "vitest": "^2.1.0",
                    "@playwright/test": "^1.48.0",
                    "eslint": "^9.0.0",
                },
            }
        ),
        "pnpm-lock.yaml": "lockfileVersion: '9.0'\n",
        "tsconfig.json": "{}\n",
        "src/index.ts": "export const hello = () => 'world';\n",
    }
    sha = _create_temp_git_repo(repo_dir, files)
    rmap = build_repo_map(repo_dir, repo="acme/web-app", ref="main", commit=sha)

    assert "typescript" in rmap.toolchain.languages
    assert "pnpm" in rmap.toolchain.package_managers
    assert "vitest" in rmap.toolchain.test_runners
    assert "playwright" in rmap.toolchain.test_runners
    assert "eslint" in rmap.toolchain.linters
    assert "tsc" in rmap.toolchain.linters
    assert "pnpm test" in rmap.toolchain.test_commands


@pytest.mark.functional
def test_analyze_retries_malformed_json_and_recovers(tmp_path: Path) -> None:
    """Verify bounded JSON retry recovers when the LLM returns invalid JSON once."""
    wf = load_workflow(Path("workflows/seed-v1.yaml"))
    repo_dir = tmp_path / "retry-repo"
    _create_temp_git_repo(repo_dir, _sample_python_repo_files())

    store = InMemorySessionStore()
    artifacts = LocalArtifactStore(root_dir=tmp_path / "artifacts")
    session = store.create_session(
        Session(spec=SessionSpec(repo=str(repo_dir), ref="main", task="Add endpoint")),
        wf,
    )
    llm = FakeLLMClient(
        [
            "not valid json at all",
            '```json\n{"files": ["app/main.py"], "rationale": "Fixed JSON"}\n```',
            json.dumps({"summary": "Recovered cleanly", "relevant_files": ["app/main.py"]}),
        ]
    )

    rec = run_analyze_step(session.id, store=store, artifacts=artifacts, llm=llm)
    assert rec.status == StepStatus.SUCCEEDED
    assert len(llm.calls) == 3


@pytest.mark.functional
def test_analyze_failure_persists_logs_and_error(tmp_path: Path) -> None:
    """Verify failed step still uploads logs.txt and records StepError."""
    wf = load_workflow(Path("workflows/seed-v1.yaml"))
    repo_dir = tmp_path / "fail-repo"
    _create_temp_git_repo(repo_dir, _sample_python_repo_files())

    store = InMemorySessionStore()
    artifacts = LocalArtifactStore(root_dir=tmp_path / "artifacts")
    session = store.create_session(
        Session(spec=SessionSpec(repo=str(repo_dir), ref="main", task="Fail test")),
        wf,
    )
    llm = FakeLLMClient(["bad", "still bad", "always bad"])

    with pytest.raises(ValueError, match="Failed to obtain valid FileSelection"):
        run_analyze_step(session.id, store=store, artifacts=artifacts, llm=llm)

    rec = store.get_step(session.id, "analyze")
    assert rec is not None
    assert rec.status == StepStatus.FAILED
    assert rec.error is not None
    assert rec.error.type == "ValueError"
    assert rec.get_artifact("logs.txt") is not None


# ============================================================================
# 3. SEMANTIC TESTS
# ============================================================================


@pytest.mark.semantic
def test_analyzer_filters_hallucinated_paths_and_caps_count(tmp_path: Path) -> None:
    """Verify AnalyzerAgent ignores non-existent paths returned by Pass 1."""
    repo_dir = tmp_path / "sem-repo"
    sha = _create_temp_git_repo(repo_dir, _sample_python_repo_files())
    rmap = build_repo_map(repo_dir, repo=str(repo_dir), ref="main", commit=sha)

    llm = FakeLLMClient(
        [
            json.dumps(
                {
                    "files": ["app/main.py", "does/not/exist.py", "../escape.py", "README.md"],
                    "rationale": "Test filtering",
                }
            ),
            json.dumps({"summary": "Clean", "relevant_files": ["app/main.py"]}),
        ]
    )
    agent = AnalyzerAgent(llm, max_selected_files=1)
    _, selection, _ = agent.run(repo_dir, rmap, "Test task")
    assert selection.files == ["app/main.py"]


@pytest.mark.semantic
def test_normalize_repo_url_variants() -> None:
    assert normalize_repo_url("healium-works/seed-software-factory") == (
        "https://github.com/healium-works/seed-software-factory.git"
    )
    assert normalize_repo_url("https://github.com/a/b.git") == "https://github.com/a/b.git"
    with pytest.raises(ValueError):
        normalize_repo_url("")


# ============================================================================
# 4. PERFORMANCE TESTS
# ============================================================================


@pytest.mark.perf
def test_repo_map_ignores_heavy_dirs_and_is_fast(tmp_path: Path) -> None:
    """Verify ignored dirs (.venv, node_modules) are skipped and mapping stays < 150ms."""
    repo_dir = tmp_path / "perf-repo"
    files = {
        "src/app.py": "x = 1\n",
        "node_modules/pkg/index.js": "module.exports = {};\n",
        ".venv/lib/site.py": "pass\n",
        "__pycache__/app.cpython-312.pyc": "binary\n",
    }
    sha = _create_temp_git_repo(repo_dir, files)

    start = time.perf_counter()
    rmap = build_repo_map(repo_dir, repo="acme/perf", ref="main", commit=sha)
    elapsed = time.perf_counter() - start

    assert rmap.files == ["src/app.py"]
    assert elapsed < 0.15, f"build_repo_map too slow: {elapsed:.3f}s"


# ============================================================================
# 5. SECURITY TESTS
# ============================================================================


@pytest.mark.security
def test_safe_read_repo_file_blocks_traversal(tmp_path: Path) -> None:
    """Verify safe_read_repo_file rejects .. traversal and absolute paths."""
    repo_dir = tmp_path / "sec-repo"
    repo_dir.mkdir()
    (repo_dir / "ok.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("top-secret", encoding="utf-8")

    assert safe_read_repo_file(repo_dir, "ok.txt") == "hello"
    with pytest.raises(ValueError):
        safe_read_repo_file(repo_dir, "../secret.txt")
    with pytest.raises(ValueError):
        safe_read_repo_file(repo_dir, "/etc/passwd")


@pytest.mark.security
def test_clone_repo_redacts_token_on_error(tmp_path: Path) -> None:
    """Verify GitHub tokens are redacted if git clone fails."""
    secret_tok = "ghs_superSecretTokenValue12345"
    with pytest.raises(RuntimeError) as exc_info:
        clone_repo(
            "https://github.com/nonexistent-org-xyz/nonexistent-repo-xyz.git",
            tmp_path / "dest",
            ref="main",
            github_token=secret_tok,
        )
    assert secret_tok not in str(exc_info.value)
