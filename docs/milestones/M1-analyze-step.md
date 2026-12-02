# Milestone M1: `analyze` Step End to End

**Status:** Next (work in a dedicated feature branch, e.g. `feat/m1-analyze-step`)

## Goal
Implement the complete `analyze` step runtime so a single containerised step can clone an existing GitHub repository, detect its Python/Node.js toolchain deterministically, run two-pass Claude analysis, upload immutable artifacts (`repo-map.json`, `output.json`, `logs.txt`), and record status, manifest, and token/cost usage in the session store.

## Scope & Tasks
1. **Shared Step Runtime (`factory/steps/runtime.py`)**
   - Shallow git clone (`git clone --depth 1 --branch <ref>`) into an isolated temp directory, resolving and recording the exact `HEAD` commit SHA in `session.spec.commit`.
   - Structured in-memory log buffer flushed to `logs.txt` on completion or failure.
   - Input artifact loader reading prior step manifests from `SessionStore` -> `ArtifactStore`.
   - Step CLI entrypoint (`python -m factory.steps.run --session-id ... --step ... --attempt ...`).
2. **Deterministic Repo Map & Toolchain Detector (`factory/steps/repo_map.py`)**
   - Walk repo tree respecting `.gitignore` and skipping `.git/`, `node_modules/`, `.venv/`, `__pycache__/`, `dist/`, `build/`.
   - Detect languages (Python, TypeScript/JavaScript), package managers (`uv`, `pip`, `poetry`, `npm`, `pnpm`, `yarn`), test runners (`pytest`, `vitest`, `jest`, `playwright`), linters (`ruff`, `flake8`, `eslint`, `tsc`), and CI workflows (`.github/workflows/*`).
   - Emit `RepoMap` contract (`repo-map.json`).
3. **Analyzer Agent & Two-Pass Prompting (`factory/agents/analyzer.py`, `factory/steps/analyze.py`)**
   - **Pass 1:** Send repo file tree + manifests + task spec -> parse `FileSelection` (capped at e.g. 20 files).
   - **Pass 2:** Read selected files within a strict character/token budget -> parse `AnalyzeOutput` (`summary`, `relevant_files`, `comparable_patterns`, `existing_tests`, `conventions`, `risks`, `open_questions`).
   - Bounded JSON parse/schema retry (max 2 retries on malformed model output).
   - Aggregate `TokenUsage` across both passes.
4. **Step Container (`docker/Dockerfile.step`)**
   - Python 3.11+ slim + `uv` + `git` + Node.js LTS (`npm`/`pnpm`/`yarn`) so the same base image supports later steps.
5. **Testing (`tests/test_analyze_levels.py`)**
   - 5-tier tests using a fake `LLMClient` + local temp git repo fixture (no network required in unit tests).
   - Optional live smoke test against a real public GitHub repo + Anthropic API + Firestore/GCS.

## Exit Criteria
- Running `analyze` locally (and inside `docker/Dockerfile.step`) against a real repo produces valid `repo-map.json`, `output.json`, and `logs.txt` in `attempt-1/`, and records `SUCCEEDED` + token/cost totals in the store.
- `run_pre_pr_tests.py` passes all 6 tiers with zero violations.
