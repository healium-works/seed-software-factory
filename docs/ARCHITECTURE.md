# Architecture: Seed-Level Software Factory

This document defines the system architecture, component boundaries, data contracts, storage layout, security model, and GCP deployment topology for `seed-software-factory`.

---

## 1. High-Level System Architecture

```mermaid
flowchart LR
    subgraph Clients["Clients"]
        UI["Next.js Console<br/>(Cloud Run)"]
        CLI["CLI / HTTP Client"]
    end

    subgraph ControlPlane["Control Plane (Cloud Run Service)"]
        API["FastAPI REST + SSE"]
        AUTH["Auth & Roles<br/>(admin / member / viewer)"]
    end

    subgraph State["State & Artifact Layer"]
        FS[("Cloud Firestore<br/>(default) Native")]
        GCS[("Cloud Storage<br/>software-factory-dev-515418-artifacts")]
        SM["Secret Manager<br/>(ANTHROPIC_API_KEY)"]
    end

    subgraph Execution["Execution Plane"]
        ORCH["Step Orchestrator<br/>(Lease + Poll Loop)"]
        JOB["Cloud Run Job per Step<br/>(Fresh Shallow Clone)"]
        LLM["Anthropic Direct API"]
    end

    UI --> API
    CLI --> API
    API --> AUTH
    API <--> FS
    API -->|Signed Read URLs| GCS
    ORCH <--> FS
    ORCH -->|Launch + Poll| JOB
    SM -.->|Inject at Job Start| JOB
    JOB <-->|Read/Write attempt-n| GCS
    JOB -->|Status, Manifest, Usage| FS
    JOB -->|Messages API| LLM
```

---

## 2. Core Architectural Invariants

These invariants are enforced both by design and by automated checks in `.agents/skills/pre-pr-test-generator/scripts/run_pre_pr_tests.py`:

1. **Explicit Handoff Only:** Nothing survives between steps in local disk or memory. Every step starts from a fresh shallow clone at `session.spec.commit` and reads prior outputs strictly via manifest pointers in Firestore -> GCS.
2. **Stateless Steps, Single Orchestrator:** Steps never launch other steps. Only the `Orchestrator` advances a session from one step to the next.
3. **Pure Contracts Layer (`factory/contracts/`):** Contains only Pydantic models and YAML validation. Zero imports of `google.cloud`, `anthropic`, or `fastapi`.
4. **Control Plane Isolation (`factory/api/`):** Accepts specs, manages auth, serves read/SSE views, and signs GCS URLs. It never imports `factory/steps/` or executes repository code.
5. **Immutable Per-Attempt Artifacts:** Retries write to `attempt-<n+1>` and never overwrite previous attempts. Every artifact carries a SHA-256 checksum verified on read.
6. **Deterministic Enforcement:** Models only return structured text/JSON. Step code validates schemas, enforces `PlanOutput.allowed_paths` on file edits, and runs linters/tests deterministically.

---

## 3. Package & Module Boundaries

```
agent-factory/
├── factory/
│   ├── config.py             # Typed FactorySettings loaded from env / .env
│   ├── cli.py                # Developer & operator CLI entrypoint
│   ├── contracts/            # Pure Pydantic schemas (session, workflow, artifacts)
│   ├── store/                # SessionStore (Firestore, Memory) & ArtifactStore (GCS, Local)
│   ├── runner/               # StepRunner protocol, CloudRunJobRunner, LocalDockerRunner
│   ├── orchestrator/         # Lease-based session advancement, retries, timeouts
│   ├── llm/                  # LLMClient protocol, AnthropicClient, token pricing
│   ├── agents/               # Versioned prompts & structured output parsers
│   ├── steps/                # Step runtimes: analyze, plan, generate, test, review
│   └── api/                  # Control Plane FastAPI app, auth, SSE, artifact routes
├── workflows/
│   └── seed-v1.yaml          # Pre-defined versioned workflow DAG
├── docker/                   # Step container image & Control Plane image
├── console/                  # Next.js App Router monitoring & submission UI
├── tests/                    # Multi-tier pytest suites (arch, functional, semantic, perf, security)
└── docs/                     # PLAN.md, ARCHITECTURE.md, CODING_GUIDELINES.md, milestones/
```

---

## 4. Data Model

### 4.1 Cloud Firestore Schema (`(default)` Native Mode)

```
sessions/{sessionId}
  id: string                  # 12-char hex ID
  workflow_version: string    # e.g. "seed-v1"
  status: string              # queued | running | succeeded | failed | failed_tests | cancelled
  current_step: string | null
  step_order: string[]        # Ordered step names from workflow YAML
  created_at: ISO-8601
  updated_at: ISO-8601
  spec:
    repo: string              # owner/name or HTTPS URL
    ref: string               # branch or tag
    commit: string | null     # pinned SHA resolved at analyze start
    task: string
    requested_by: string
  totals:
    input_tokens: int
    output_tokens: int
    cost_usd: float
  lease:                      # Transactional orchestrator ownership
    owner: string
    expires_at: ISO-8601
  error: { type, message } | null

  └── steps/{stepName}        # Subcollection
        name: string
        status: string        # pending | running | succeeded | failed
        attempt: int
        max_attempts: int
        started_at: ISO-8601 | null
        ended_at: ISO-8601 | null
        job: { runner, execution_name } | null
        manifest: [ { name, uri, sha256, size_bytes } ]
        usage: { model, input_tokens, output_tokens, cost_usd }
        error: { type, message } | null

users/{uid}
  email: string
  password_hash: string       # Argon2/bcrypt hash
  role: string                # admin | member | viewer
  created_at: ISO-8601
```

**Concurrency & Atomicity:**
- `acquire_lease` / `release_lease` run inside `@firestore.transactional` functions.
- `start_step_attempt` atomically increments `attempt`, marks the step `running`, and updates `sessions.current_step`.
- `complete_step` atomically writes the step manifest/usage and rolls `input_tokens`, `output_tokens`, and `cost_usd` into `sessions.totals`.
- All collection list queries (`list_sessions`) enforce `.limit(N)` and order by `created_at DESC`.

### 4.2 GCS Artifact Layout

Bucket: `gs://software-factory-dev-515418-artifacts` (Uniform bucket-level access, `us-central1`)

```
sessions/<session-id>/<step-name>/attempt-<n>/
  repo-map.json     # analyze
  output.json       # analyze, plan, generate, review
  patch.diff        # generate
  results.json      # test
  report.md         # test, review
  logs.txt          # all steps
```

---

## 5. Step Execution Lifecycle

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant FS as Firestore
    participant R as CloudRunJobRunner
    participant J as Step Container
    participant GCS as GCS Bucket
    participant C as Anthropic API

    O->>FS: acquire_lease(session_id, owner, ttl)
    O->>FS: start_step_attempt(session_id, step, job_ref)
    O->>R: launch(session_id, step, attempt, env)
    R-->>J: Start Cloud Run Job Execution
    J->>FS: Read session spec & prior step manifests
    J->>GCS: Download declared input artifacts (verify sha256)
    J->>J: Shallow git clone (--depth 1)
    J->>C: Structured prompt call (if agent step)
    J->>J: Validate Pydantic contract & apply deterministically
    J->>GCS: Upload outputs to attempt-n/
    J->>FS: complete_step(status, manifest, usage)
    O->>R: poll status() -> SUCCEEDED
    O->>FS: Advance to next step or mark session terminal
```

---

## 6. Security Model

| Boundary | Control |
| :--- | :--- |
| **API Auth & RBAC** | JWT bearer tokens backed by `users/{uid}` in Firestore. `viewer` = read-only; `member` = submit/cancel sessions; `admin` = user management & config. |
| **Model Secrets** | `ANTHROPIC_API_KEY` stored in GCP Secret Manager and mounted into step Cloud Run Jobs at runtime. Never logged, never persisted to Firestore or GCS. |
| **Step Container Isolation** | Each step runs in an ephemeral Cloud Run Job with its own least-privilege Service Account. No GitHub write credentials exist at the seed level. |
| **Path & Execution Safety** | Artifact filenames reject `/`, `\`, and `..`. `generate` rejects any edit path outside `PlanOutput.allowed_paths`. Subprocess calls use argument lists (`shell=False`). |
| **Artifact Access** | Console never gets direct GCS bucket credentials; Control Plane generates short-lived V4 signed URLs (or streams authenticated responses). |

---

## 7. GCP Deployment Topology (`software-factory-dev-515418`, `us-central1`)

| Component | GCP Service | Configuration |
| :--- | :--- | :--- |
| **Control Plane API** | Cloud Run Service | FastAPI + Uvicorn, min-instances 0 (or 1), HTTPS |
| **Orchestrator** | Cloud Run Service | Min-instances 1, `--no-cpu-throttling` (continuous lease/poll loop) |
| **Workflow Steps** | Cloud Run Jobs | One job definition (`factory-step`) invoked with `SESSION_ID`, `STEP_NAME`, `ATTEMPT` overrides |
| **Monitoring Console** | Cloud Run Service | Next.js standalone server, calls Control Plane API |
| **Session Store** | Cloud Firestore | `(default)` database, Native mode, `us-central1` |
| **Artifacts** | Cloud Storage | `gs://software-factory-dev-515418-artifacts`, lifecycle expiry rule |
| **Container Images** | Artifact Registry | `us-central1-docker.pkg.dev/software-factory-dev-515418/agent-factory` |
| **Secrets** | Secret Manager | `anthropic-api-key`, `jwt-secret` |
