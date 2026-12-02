# Handoff: Seed Level Software Factory

Use this as the starting context for a coding session. It combines the published design with the sections that were cut from the blog post (Design Consequences, What You Give Up, Build Order, Notes).

Published post: `showcase/thoughts/seed-level-software-factory.md` (learning-log repo). Diagram: `site/public/images/seed-level-software-factory.png`.

---

## 1. Goal

Build the smallest agent factory that still works end to end: take a spec (repo + task), run a fixed workflow of agent steps, and hand back a result a person can review, with every run recorded.

### In scope
- Control Plane
- Pre-defined workflow
- Each step in its own container / Cloud Run job on a **freshly cloned repo**
- Workflow-session management
- Pre-defined agents + LLM
- Monitoring
- Step orchestrator
- GCS artifacts as the handoff between steps

### Explicitly out of scope
- Tools / MCP layer
- Model gateway
- Feedback and evals

These can be added later without changing the shape (see section 8).

---

## 2. Architecture

```mermaid
flowchart LR
    U[Spec via API / console] --> CP[Control Plane]
    CP --> SM[(Workflow-Session Store)]
    CP --> ORCH[Step Orchestrator]
    ORCH -->|launch job| S1
    ORCH -->|launch job| S2
    ORCH -->|launch job| S3
    subgraph STEPS["Steps: one container each, fresh clone"]
        S1[Step 1] --- AG1[Agent + LLM]
        S2[Step 2] --- AG2[Agent + LLM]
        S3[Step 3] --- AG3[Agent + LLM]
    end
    S1 & S2 & S3 -->|status + artifact paths| SM
    S1 & S2 & S3 <-->|read / write artifacts| GCS[(GCS Artifact Store)]
    SM --> MON[Monitoring]
    MON --> CP
```

---

## 3. The Six Blocks

| Block | Job | Notes |
|---|---|---|
| **Control Plane** | API in, status out. Accepts a spec (repo + task), creates a session, handles accounts and roles. | Does not run work. |
| **Pre-defined Workflow** | A fixed, versioned list of steps (YAML or code) and the order they run in. | A change to the workflow is a reviewed change, not something an agent decides. |
| **Step Orchestrator** | Launches each step's job, waits, records the outcome, then launches the next. Handles retries, timeouts and failure. | The only component that moves a session forward. |
| **Workflow-Session Management** | The record of a run: spec, current step, per-step status, artifact pointers, timestamps, token use. | Source of truth for state. Artifact content lives in GCS. Steps are stateless. |
| **Pre-defined Agents + LLM** | Each agent is a fixed prompt, an output contract and a model setting. A step builds the input, calls the LLM, and parses the result. | The step's code, not the model, applies the output to the repo. |
| **Monitoring** | Live step status, durations, failures, logs and cost per session. | Reads from the session store plus job logs. |

---

## 4. How One Step Works

1. The orchestrator launches the step's container with the session id and step name.
2. The step **clones the repo fresh** at the commit/branch recorded in the session.
3. It downloads the previous steps' **artifacts from GCS** (paths come from the session record).
4. It calls its agent: prompt + context in, structured output out.
5. Deterministic code validates the output and applies it (write files, run tests, run lint).
6. It uploads its **output artifacts to GCS**, records their paths and the step status in the session store, then exits.
7. The orchestrator marks the step done and launches the next.

### Artifacts in GCS
Artifacts are the contract between steps. The session store holds metadata and pointers; GCS holds the content.

```
gs://<bucket>/sessions/<session-id>/<step-name>/attempt-<n>/
    output.json      # structured agent output
    patch.diff       # code changes, if any
    report.md        # test / lint / review results
    logs.txt
```

- **Per-attempt paths:** a retry never overwrites an earlier attempt, so failures stay inspectable.
- **Manifest:** each step records the artifact paths it produced in the session store; the next step reads the manifest, not a guessed path.
- **Immutable once the step succeeds:** later steps read, never modify, earlier outputs.
- **Access:** each step's service account gets read on the session prefix and write only on its own step prefix.
- **Retention:** set a lifecycle rule; artifacts are for debugging and review, not long-term storage.

Because every step starts from a clean clone, a failed step is simply re-run. There is no half-modified workspace to repair.

---

## 5. Failure Handling

- **Step fails:** orchestrator retries up to a limit, then marks the session failed with the step and error shown in monitoring.
- **Container dies or times out:** same as a failure; the next attempt starts from a clean clone.
- **Orchestrator restarts:** it reads the session store and continues from the last completed step.
- **Bad model output:** the step validates the contract, retries the LLM call a bounded number of times, then fails.

---

## 6. Original Plan Sections (cut from the blog, kept here in full)

### Design Consequences
- **Handoff is explicit.** The only things that survive between steps are the session store (metadata) and the GCS artifacts (content). The repo itself is never carried over; each step re-clones and re-applies the patch artifacts it needs. This keeps steps replayable and makes the monitoring view honest.
- **No tool layer means the model only produces text.** It returns JSON or a patch; step code applies it. That is less flexible than an agent that explores the repo, but far easier to constrain and debug.
- **No gateway means each step holds a model key.** Inject it from a secret manager at job start with least privilege, never write it to logs, and treat the container as untrusted. Cost is tracked per step from the token counts in each response.
- **Fresh clone per step costs time.** Clone depth and caching decide whether this feels slow. Shallow clones are usually enough.
- **Steps that run repo code (tests, installs) are the risky ones.** The per-job container is the isolation boundary, so give it no push credentials beyond what that step needs.

### What You Give Up

| Dropped | Effect |
|---|---|
| Tools/MCP | The agent cannot look around the repo on its own. Context selection must be done by step code. |
| Model gateway | No central model routing, fallback or budget enforcement. Handle retries and limits inside each step. |
| Feedback and evals | No measured improvement. Quality changes by editing prompts and the workflow by hand. |

These can be added later without changing the shape: a gateway slots in front of the LLM call, a tool layer slots into the agent, and feedback reads the session store that already exists.

### Build Order
1. Session store, GCS artifact layout, and one step that clones, calls an LLM, uploads an artifact and records its path.
2. Orchestrator that chains two steps through the store.
3. Control plane API to submit a spec and read status.
4. Remaining workflow steps.
5. Monitoring view over sessions and logs.

### Notes
- Keep the workflow versioned and record the version in each session so old runs stay explainable.
- If a step ever needs the model to explore the repo, that is the signal to add the tool layer. Not before.

---

## 7. Decisions Inherited from Earlier Planning

From the larger harness plan (v4) discussed earlier. They were made for the full factory; confirm they still apply to the seed level.

| Topic | Earlier decision |
|---|---|
| Users | A team, single workspace, no multi-tenancy. Simple accounts with roles (admin, member, viewer). |
| Models | Anthropic and Gemini via direct APIs. RunPod open-source models were also planned; with no gateway, decide whether the seed level uses them. |
| Targets | Existing GitHub repos only; the factory never creates repos. Python and Node.js. Toolchain (pytest, Vitest, Jest, Playwright, linters) detected from the repo at run time. |
| Delivery | Branch `factory/<session>-<slug>` plus a pull request; the PR is the only review gate. GitHub App on the org with a repo allowlist and short-lived tokens. |
| Hosting | GCP. Console in Next.js. |
| Orchestrator | Build our own, behind an `Orchestrator` interface so Temporal could replace it later. |
| Scope | Code generation and testing. Deploying generated apps is out of scope. |
| Process | Understand and research the codebase before planning. |

Note: the seed-level design above uses one container per step, so the "one all-tools sandbox image" idea becomes "one step image that has the tools that step needs".

---

## 8. Growth Path (later levels)

- **Model gateway:** slots in front of the LLM call; move provider keys out of step containers.
- **Tool layer / MCP:** slots into the agent so it can explore the repo.
- **Feedback and evals:** reads the session store and GCS artifacts that already exist.

---

## 9. Existing Prototype to Reuse

Local repo `/Users/anupmanekar/DevWorkspace/agent-factory` (one local commit, `1ee034e`, no remote):
- `pipeline.yaml`: declarative four-stage pipeline (architect, developer, devops, verifier). Good seed for the pre-defined workflow format.
- `stages/base.py`: `StageContext` and `BaseStage` contract (`execute(ctx) -> ctx`). Today `StageContext` has hardcoded fields; the seed level replaces in-memory context with GCS artifacts plus the session store.
- `llm/client.py`, `llm/tracker.py`: OpenAI-compatible client with per-stage token and cost tracking. Reuse the tracker idea for per-step token use in the session record.
- Known gaps in the prototype: only run in mock mode, verifier is AST/sanity only, no retry loop, no execution of generated code, devops stage targets Cloud Run (deployment is now out of scope).

---

## 10. Open Questions to Settle Early

1. **Session store:** which database (Firestore, Cloud SQL/Postgres)? Postgres matches the earlier plan for the job queue and event log.
2. **Job runner:** Cloud Run jobs confirmed, or GKE/GCE? Cloud Run cannot run Docker-in-Docker, so steps that need to build images need another approach.
3. **How are steps launched and awaited:** Cloud Run Jobs API execution plus polling, or Pub/Sub / Cloud Tasks callbacks?
4. **What does the workflow contain:** the concrete step list (for example analyze, plan, generate, test, review) and the artifact contract for each step (schema of `output.json`).
5. **Where does code land:** does the seed level push a branch and open a PR, or only produce `patch.diff` artifacts for a human to apply?
6. **Models:** which provider and model per step; where the key lives (Secret Manager) and how it is injected.
7. **Auth:** simple accounts for the control plane, and how step service accounts are scoped per step prefix in GCS.
8. **Console:** is the monitoring view in scope for the first milestone, or API-only first?

---

## 11. First Coding Session Checklist

- [ ] Choose repo layout and language for the control plane and steps (suggested: Python, matching the prototype).
- [ ] Define the session schema: session id, spec, workflow version, current step, per-step status, attempt count, artifact manifest, token usage, timestamps.
- [ ] Define the GCS layout and manifest format (section 4).
- [ ] Implement one step end to end: clone repo, read artifacts, call LLM, validate output, upload artifacts, record status. Run it locally in a container before Cloud Run.
- [ ] Implement the orchestrator for two steps with retry and timeout.
- [ ] Add a minimal control-plane endpoint: submit spec, get session status.
- [ ] Decide commit policy: no commits unless asked (the prototype repo has no remote yet).

---

## 12. Constraints and Working Rules

- Do not commit or push unless explicitly asked.
- Any write-up for the learning-log site must follow its AGENTS.md rules: dev-log voice, publish to both `showcase/` and `site/src/content/`, and never use the prohibited project name (use `astrological-signals-engine` where needed).
