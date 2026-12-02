# Milestone M2: Orchestrator & Cloud Run Jobs

**Status:** Planned

## Goal
Build the lease-based `Orchestrator`, the `CloudRunJobRunner` (and `LocalDockerRunner` dev tool), and the `plan` step so the factory chains `analyze -> plan` durably on Cloud Run Jobs with crash-safe resumption, retries, and timeouts.

## Scope & Tasks
1. **Plan Agent & Step (`factory/agents/planner.py`, `factory/steps/plan.py`)**
   - Load `analyze:output.json` and `analyze:repo-map.json` from GCS/local artifact store.
   - Prompt Claude for `PlanOutput` (`files_to_modify`, `files_to_create`, `approach`, `test_strategy`, `risks`).
   - Deterministically validate that every file in `files_to_modify` exists in `repo-map.json` and no paths escape repo root.
2. **Step Runners (`factory/runner/cloud_run.py`, `factory/runner/local_docker.py`)**
   - `CloudRunJobRunner`: invoke `JobsClient.run_job()` with per-execution env overrides (`SESSION_ID`, `STEP_NAME`, `ATTEMPT`, `STORAGE_BACKEND=gcp`), poll `ExecutionsClient.get_execution()`, and support `cancel()`.
   - `LocalDockerRunner`: run `docker run --rm` with local volume mounts for fast offline iteration.
3. **Orchestrator (`factory/orchestrator/engine.py`)**
   - Define `Orchestrator` protocol (`advance_session`, `run_loop`, `cancel_session`) so Temporal can replace it later.
   - Claim queued/running sessions with transactional Firestore lease (`acquire_lease`), renew while polling, release on exit.
   - Inspect step statuses, launch the next `PENDING` (or retryable `FAILED` with `attempt < max_attempts`) step, poll until terminal, enforce `timeout_seconds`, and advance or mark session `SUCCEEDED` / `FAILED`.
   - Idempotency: if the orchestrator crashes while a job is running, a restarted instance picks up the stored `job.execution_name` instead of launching a duplicate job.
4. **GCP Deployment (`infra/`, `docker/Dockerfile.orchestrator`)**
   - Build & push step image to `us-central1-docker.pkg.dev/software-factory-dev-515418/agent-factory/step:latest`.
   - Create Cloud Run Job `factory-step` mounting `ANTHROPIC_API_KEY` from Secret Manager.
   - Deploy Orchestrator as a Cloud Run Service (`min-instances=1`, `--no-cpu-throttling`).
5. **Testing (`tests/test_orchestrator_levels.py`)**
   - Test happy chain (`analyze -> plan`), retry on transient failure, max-attempts exhaustion, timeout cancellation, and crash-restart resumption without duplicate launches.

## Exit Criteria
- `analyze -> plan` executes end to end on Cloud Run Jobs against Firestore and GCS.
- Killing the orchestrator mid-session and restarting resumes cleanly from Firestore without duplicating attempts.
- `run_pre_pr_tests.py` passes all 6 tiers.
