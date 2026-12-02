# Coding Guidelines & Design Patterns

This guide summarizes the engineering standards for `seed-software-factory`. Machine-readable agent rulesets live in `.agents/rules/`:
- [Backend Standards](../.agents/rules/backend-standards.md)
- [Frontend Standards](../.agents/rules/frontend-standards.md)
- [Workflow & Testing Rules](../.agents/rules/workflow-and-testing.md)

---

## Backend (`factory/`, Python 3.11+ & `uv`)

| Principle | Standard |
| :--- | :--- |
| **Layering** | `contracts/` is pure Pydantic + YAML (zero GCP/LLM/FastAPI imports). `api/` never imports `steps/`. `steps/` never imports `orchestrator/`. |
| **Abstractions** | Code against `SessionStore`, `ArtifactStore`, `StepRunner`, and `LLMClient` protocols so unit tests run offline with in-memory/local fakes. |
| **Atomicity** | Firestore leases, attempt increments, and token/cost rollups always run inside `@firestore.transactional`. |
| **Artifacts** | Immutable `sessions/<id>/<step>/attempt-<n>/<filename>` paths with SHA-256 verification and strict path-traversal rejection. |
| **Logging & Errors** | Zero raw `print()` outside `factory/cli.py`. Zero silent `except Exception: pass`. Log structured context and record `StepError`. |
| **Bounds** | Firestore list queries enforce `.limit(N)`; `git clone` uses `--depth 1`; every LLM/subprocess call has explicit retry and timeout bounds. |
| **Security** | Zero hardcoded keys, zero `shell=True`, zero `eval`/`exec`. `generate` enforces `PlanOutput.allowed_paths`. All API routes enforce JWT + RBAC. |

---

## Frontend (`console/`, Next.js App Router & TypeScript)

| Principle | Standard |
| :--- | :--- |
| **RSC First** | Server Components by default; `"use client"` only on interactive leaves (forms, live SSE monitor, diff inspector). |
| **Typed Client** | Single `console/lib/api.ts` mirroring `factory/contracts/` models. Zero direct Firestore or GCS credentials in the browser. |
| **Live Updates** | Consume `GET /api/sessions/{id}/stream` via `useSessionStream` with reconnect backoff and clean unmount teardown. |
| **UI States** | Every view handles Loading, Empty, Error (with retry), and Success states cleanly. |
| **Safe Rendering** | Never use `dangerouslySetInnerHTML` on unsanitized model/repo content. Render unified diffs with line numbers and sanitized Markdown for reports. |
| **Type Safety & A11y** | `"strict": true` TypeScript (no `any`), semantic HTML, keyboard navigation, and `aria-live="polite"` on live status updates. |

---

## Pre-PR Verification Gate

Every branch must pass all 6 tiers before opening a PR:
```bash
.venv/bin/python .agents/skills/pre-pr-test-generator/scripts/run_pre_pr_tests.py
```
