---
name: pre-pr-test-generator
description: >-
  Generates and runs comprehensive tests across all 6 levels (Architecture, Functional, Semantic, Performance, Security, Documentation)
  for agent-factory whenever workflows, contracts, stores, runners, steps, agents, API routes, or console pages are added or modified, prior to opening a Pull Request (PR).
---

# Pre-PR Multi-Level Test Generator Skill (`agent-factory`)

This skill analyzes git branch/working-tree diffs, scaffolds, and runs verification checks across **all 6 quality tiers** tailored to `agent-factory` before opening a Pull Request:

1. **Architecture Level (`@pytest.mark.arch`)**: Workflow YAML DAG validity (`workflows/*.yaml`), strict package boundaries (`contracts` pure, `api` never runs step code, `steps` stateless), protocol conformance (`SessionStore`, `ArtifactStore`, `StepRunner`), and immutable per-attempt artifact paths.
2. **Functional Level (`@pytest.mark.functional`)**: Contract Pydantic validation, store lifecycle (sessions, steps, transactional leases, token/cost rollups), step execution, orchestrator retry/resume, and Control Plane FastAPI contracts (`200`/`201`/`400`/`404`/`422`).
3. **Semantic Level (`@pytest.mark.semantic`)**: AST code-hygiene checks on `factory/` (no raw `print()` outside `factory/cli.py`, no silent `except Exception: pass` blocks), explicit workflow input/output contract alignment, and clean error reporting.
4. **Performance Level (`@pytest.mark.perf`)**: Bounded Firestore queries (`.limit(...)` enforced on all list queries), bounded `max_attempts` and `timeout_seconds` on every workflow step, shallow git clones (`--depth`), and local operation latency SLAs.
5. **Security Level (`@pytest.mark.security`)**: SAST (hardcoded Anthropic/GCP/GitHub secrets, `subprocess(..., shell=True)`, `eval`/`exec`), artifact path-traversal prevention, SCA (`pyproject.toml` / `uv.lock` / `console/package.json`), and RBAC/auth guards on Control Plane routes.
6. **Documentation Level**: Ensures `README.md`, `HANDOFF.md`, `docs/*.md`, or skill docs stay in sync when `factory/`, `workflows/`, or `console/` code changes.

---

## Workflow

```mermaid
flowchart TD
    A["1. Inspect Git Changes<br/>(scripts/analyze_pr_changes.py)"] --> B["2. Identify Impacted Areas<br/>(Contracts, Workflows, Stores, Steps, API, Console)"]
    B --> C["3. Formulate 6-Tier Test Matrix"]
    C --> D["4. Scaffold or Update Tests<br/>(tests/test_&lt;feature&gt;_levels.py)"]
    D --> E["5. Execute Pre-PR Runner<br/>(scripts/run_pre_pr_tests.py)"]
    E --> F["6. Output Pre-PR Verification Scorecard"]
```

---

## Phase 1: Diff & Impact Analysis

```bash
.venv/bin/python .agents/skills/pre-pr-test-generator/scripts/analyze_pr_changes.py
```

Inspects uncommitted changes and diffs against `main` across:
- **Workflows**: `workflows/*.yaml`
- **Contracts**: `factory/contracts/*.py`
- **Stores**: `factory/store/*.py`
- **Runners & Orchestrator**: `factory/runner/*.py`, `factory/orchestrator/*.py`
- **Steps & Agents**: `factory/steps/*.py`, `factory/agents/*.py`, `factory/llm/*.py`
- **Control Plane API**: `factory/api/*.py`
- **Console (Next.js)**: `console/**`
- **Tests & Docs**: `tests/*.py`, `*.md`, `docs/**`

---

## Phase 2: Scaffold Multi-Level Tests

Generate a 5-tier pytest suite for a new feature or step:

```bash
.venv/bin/python .agents/skills/pre-pr-test-generator/scripts/scaffold_multi_level_tests.py <feature_name>
```

Creates `tests/test_<feature_name>_levels.py` with registered pytest markers:
- `@pytest.mark.arch`
- `@pytest.mark.functional`
- `@pytest.mark.semantic`
- `@pytest.mark.perf`
- `@pytest.mark.security`

---

## Phase 3: Execute Pre-PR Verification & Scorecard

```bash
# Run all 6 tiers (static audits + pytest)
.venv/bin/python .agents/skills/pre-pr-test-generator/scripts/run_pre_pr_tests.py

# Or target a specific test file
.venv/bin/python .agents/skills/pre-pr-test-generator/scripts/run_pre_pr_tests.py tests/test_<feature_name>_levels.py
```

---

## Phase 4: Scorecard Format

Include the scorecard summary in the PR description or final response:

```markdown
## Pre-PR Multi-Level Verification Scorecard

| Tier | Status | Passed | Failed | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **Architecture** | PASS | X | 0 | Workflows valid, package boundaries clean |
| **Functional** | PASS | X | 0 | Pytest suite passed |
| **Semantic** | PASS | X | 0 | Zero raw print() / silent catch-alls |
| **Performance** | PASS | X | 0 | Bounded queries, retries, timeouts, shallow clones |
| **Security** | PASS | X | 0 | SAST clean, zero hardcoded secrets, no shell=True |
| **Documentation** | PASS | X | 0 | Docs updated in sync with code changes |
```
