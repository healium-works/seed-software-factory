---
trigger: glob
globs: factory/**/*.py, tests/**/*.py, workflows/**/*.yaml
description: Backend coding standards, architectural boundaries, and design patterns for agent-factory (Python, FastAPI, Firestore, GCS, Cloud Run Jobs).
---

# Backend Coding Standards & Design Patterns (`factory/`)

Follow these rules for all Python code in `factory/` and `tests/`.

## 1. Architectural Boundaries (Strict)
- **`factory/contracts/` must stay pure:** Only `pydantic`, `pyyaml`, and Python stdlib. Never import `google.cloud`, `anthropic`, `fastapi`, or `subprocess` here.
- **Control Plane isolation (`factory/api/`):** Routes delegate to `SessionStore`, `ArtifactStore`, and `StepRunner`. Never import `factory/steps/` or execute target-repo code inside the API process.
- **Stateless steps (`factory/steps/`):** Steps never invoke other steps or import `factory/orchestrator/`. All cross-step handoff happens strictly through `SessionStore` manifests and `ArtifactStore` URIs.
- **Protocol-first design:** Depend on `SessionStore`, `ArtifactStore`, `StepRunner`, and `LLMClient` protocols (`typing.Protocol`), never concrete GCP classes, so unit tests run offline with in-memory/local fakes.

## 2. Design Patterns
- **Dependency Injection:** Pass `store`, `artifacts`, `runner`, and `llm` into constructors/functions rather than instantiating global singletons at import time.
- **Immutable Data Contracts:** Validate all external inputs, LLM JSON outputs, and Firestore documents via Pydantic v2 (`BaseModel`, `StrEnum`, `model_validate`, `model_dump(mode="json")`).
- **Transactional State Transitions:** All Firestore read-modify-write operations (leases, attempt increments, token/cost rollups) must run inside `@firestore.transactional`.
- **Per-Attempt Immutability:** Artifacts always write to `sessions/<session-id>/<step>/attempt-<n>/<filename>` with SHA-256 checksums. Never overwrite a previous attempt.
- **Bounded Execution:**
  - Every `list_*` query on Firestore must enforce `.limit(N)` (max 100 in API routes).
  - Every `git clone` must be shallow (`--depth 1`).
  - Every LLM retry loop and subprocess call must have explicit `max_attempts` and `timeout_seconds`.

## 3. Code Hygiene & Error Handling
- **No raw `print()`** in `factory/` (permitted only in `factory/cli.py`). Use Python `logging.getLogger(__name__)` with structured context (`session_id`, `step`, `attempt`).
- **No silent exception swallowing:** Never write `except Exception: pass`. Catch specific exceptions, log with `logger.exception(...)` or `logger.error(..., exc_info=True)`, and record a structured `StepError(type=..., message=...)`.
- **Type Annotations:** Use `from __future__ import annotations` and explicit parameter/return type hints on all public functions and methods.
- **Python Environment:** Always manage dependencies in `pyproject.toml` via `uv` (`uv add` / `uv sync`). Never add `requirements.txt`.

## 4. Security Rules (Enforced by SAST)
- **Zero hardcoded secrets:** Never embed API keys, JWT secrets, or private keys. Load from Secret Manager (in GCP) or `.env` (locally) and never log them.
- **No `shell=True`, `eval()`, or `exec()`:** Always pass argument lists to `subprocess.run([...], shell=False, timeout=...)`.
- **Path Safety:** Validate all artifact filenames and generated file edit paths against path traversal (`..`, leading `/`, `\`, `.git/`). In `generate`, reject any file outside `PlanOutput.allowed_paths`.
- **RBAC on every API route:** Every Control Plane route except `GET /healthz` and `POST /api/auth/login` must require an authenticated user and explicitly check roles (`admin`, `member`, `viewer`).
