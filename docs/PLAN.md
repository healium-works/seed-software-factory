# Seed-Level Software Factory: Master Plan

This document is the single source of truth for the **Seed-Level Software Factory** (`seed-software-factory`). It captures the locked decisions, scope boundaries, workflow design, milestone roadmap, and growth path toward the full harness.

Detailed execution plans for each milestone live in `docs/milestones/`:
- [M0: Foundations & GCP Provisioning](milestones/M0-foundations.md) *(Complete)*
- [M1: `analyze` Step End to End](milestones/M1-analyze-step.md)
- [M2: Orchestrator & Cloud Run Jobs](milestones/M2-orchestrator-cloud-run.md)
- [M3: Control Plane API & Auth](milestones/M3-control-plane-api.md)
- [M4: `plan`, `generate`, `test`, `review` Steps](milestones/M4-remaining-steps.md)
- [M5: Next.js Monitoring Console](milestones/M5-nextjs-console.md)

System design, data schemas, and GCP topology live in [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 1. Goal

Build the smallest agent factory that works end to end in production on GCP:
1. Accept a **spec** (existing GitHub repo + ref + task description) via API or Next.js console.
2. Execute a **pre-defined, versioned workflow** (`workflows/seed-v1.yaml`) of containerised steps on **Cloud Run Jobs**, where each step starts from a fresh shallow clone.
3. Exchange all step state explicitly through **Firestore** (metadata, manifests, token/cost totals) and **GCS** (immutable per-attempt artifacts).
4. Hand back a reviewed **`patch.diff`** plus test and review reports for a human to inspect and apply, with every session observable in the **Next.js monitoring console**.

---

## 2. Locked Decisions

| Area | Decision |
| :--- | :--- |
| **GCP Project & Region** | `software-factory-dev-515418`, `us-central1` |
| **Session Store** | Cloud Firestore (`(default)`, Native mode) |
| **Artifact Store** | Cloud Storage (`gs://software-factory-dev-515418-artifacts`), immutable per-attempt paths |
| **Step Runner** | Cloud Run Jobs from day one, behind a `StepRunner` protocol (`LocalDockerRunner` for local dev) |
| **Orchestrator** | Custom lease-based orchestrator behind an `Orchestrator` interface (Temporal stays a swap-in option later) |
| **LLM Provider** | Anthropic direct API (`claude-sonnet-4-20250514` default), key from Secret Manager in GCP and `.env` locally; Gemini added later behind `LLMClient` |
| **Target Repos** | Existing GitHub repos only (never creates repos); Python and Node.js; toolchain detected at runtime |
| **Delivery Output (Seed)** | `patch.diff` + `report.md` artifacts only; branch push + PR delivery added after `seed-v1` is proven |
| **Console** | Next.js monitoring view in the first milestone (M5), backed by Control Plane REST/SSE API |
| **Users & Auth** | Team, single workspace (no multi-tenancy); simple email/password accounts with roles (`admin`, `member`, `viewer`) |
| **Python Tooling** | `uv` + `pyproject.toml` + `pytest` |

### Explicitly Out of Scope (Seed Level)
- Tool / MCP layer (models return structured JSON/edits; deterministic step code validates and applies them)
- Central Model Gateway (each step invokes `LLMClient` directly with Secret Manager key injection)
- Feedback & automated eval/learning loop
- Production deployment / hosting of generated applications
- Multi-tenancy

---

## 3. Workflow (`seed-v1`)

Defined declaratively in [workflows/seed-v1.yaml](../workflows/seed-v1.yaml):

| # | Step | Kind | Responsibility | Output Artifacts |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `analyze` | Agent | Shallow clone, deterministic repo map + toolchain detection, two-pass Claude analysis | `repo-map.json`, `output.json`, `logs.txt` |
| 2 | `plan` | Agent | Turn analysis + spec into a bounded change plan (`files_to_modify`, `files_to_create`, `test_strategy`) | `output.json`, `logs.txt` |
| 3 | `generate` | Agent | Load planned files, generate structured edits + tests, reject paths outside plan, emit unified diff | `output.json`, `patch.diff`, `logs.txt` |
| 4 | `test` | Deterministic | Run baseline lint/tests on untouched repo, apply `patch.diff`, re-run, compare new vs pre-existing failures | `results.json`, `report.md`, `logs.txt` |
| 5 | `review` | Agent | Judge `patch.diff` against spec, plan, and test results (`approve` / `request_changes` / `needs_human`) | `output.json`, `report.md`, `logs.txt` |

---

## 4. Milestone Summary

| Milestone | Scope | Status | Exit Criteria |
| :--- | :--- | :---: | :--- |
| **[M0](milestones/M0-foundations.md)** | Package layout, contracts, `seed-v1.yaml`, stores, GCP provisioning, pre-PR skill | Complete | 11 unit tests + 6-tier pre-PR audit passing; Firestore, GCS, Artifact Registry provisioned |
| **[M1](milestones/M1-analyze-step.md)** | `analyze` step end to end + step Dockerfile | In Progress | `analyze` clones a real repo, runs 2-pass Claude analysis, uploads artifacts, writes status/cost |
| **[M2](milestones/M2-orchestrator-cloud-run.md)** | Orchestrator lease loop + `CloudRunJobRunner` + `plan` step | Planned | `analyze -> plan` chains on Cloud Run Jobs; crash + restart resumes without duplicate work |
| **[M3](milestones/M3-control-plane-api.md)** | FastAPI Control Plane + accounts/roles + signed artifact URLs | Planned | Submit spec, list/get sessions, stream status, fetch artifacts over HTTP on Cloud Run |
| **[M4](milestones/M4-remaining-steps.md)** | `generate`, `test`, `review` steps | Planned | End-to-end spec -> `patch.diff` + reports verified on one Python and one Node.js repo |
| **[M5](milestones/M5-nextjs-console.md)** | Next.js monitoring console | Planned | Team submits specs, watches live step timelines, inspects diffs/reports/costs in browser |

---

## 5. Risks & Mitigations

| Risk | Mitigation |
| :--- | :--- |
| Text-only edits fail to apply or break tests | Strict Pydantic contracts, plan-scoped path allowlist, bounded LLM retries; add bounded repair loop in `seed-v2` |
| Fresh clone per step adds latency | Shallow clones (`--depth 1`), pinned commit SHA in session spec |
| Pre-existing test failures pollute results | `test` step always runs baseline before applying `patch.diff` and compares |
| Orchestrator restarts mid-session | Transactional Firestore leases + idempotent step attempts (`attempt-<n>`) |
| Secrets exposed in step containers | Inject via Secret Manager at job runtime, never log env vars or keys, AST SAST gate in pre-PR runner |

---

## 6. Growth Path (Post-Seed)

Once `seed-v1` is proven end to end:
1. **`seed-v2` Repair Loop:** Bounded `generate <-> test` retry cycle on test failure.
2. **GitHub PR Delivery:** Push `factory/<session>-<slug>` branch and open PR via GitHub App with secret scan gate.
3. **Model Gateway:** Route Anthropic, Gemini, and RunPod open-source models centrally and move provider keys out of step containers.
4. **Tool / MCP Layer:** Add bounded read/search tools when static context selection becomes a bottleneck.
5. **Feedback & Evals:** Read existing Firestore sessions and GCS artifacts to score agent versions and propose improvements.
