# Milestone M3: Control Plane API & Auth

**Status:** Planned

## Goal
Expose a secure FastAPI Control Plane deployed on Cloud Run that allows authenticated team members to submit specs, monitor sessions in real time (REST + SSE), cancel sessions, and inspect/download GCS artifacts via short-lived signed URLs.

## Scope & Tasks
1. **Authentication & RBAC (`factory/api/auth.py`)**
   - Simple team accounts stored in Firestore `users/{uid}` with Argon2/bcrypt password hashes.
   - Roles: `admin`, `member`, `viewer`.
   - JWT bearer tokens signed with `JWT_SECRET` (from Secret Manager in GCP).
   - FastAPI dependencies: `get_current_user`, `require_role("member", "admin")`, `require_admin`.
   - CLI helper to seed the initial admin user.
2. **Control Plane Endpoints (`factory/api/app.py`, `factory/api/routes/`)**
   - `POST /api/auth/login` — issue JWT.
   - `POST /api/users` (`admin` only) — create team accounts.
   - `POST /api/sessions` (`member`, `admin`) — validate `SessionSpec`, create session + steps in Firestore (`status=queued`).
   - `GET /api/sessions?limit=50` (all roles) — paginated session list (bounded `limit <= 100`).
   - `GET /api/sessions/{session_id}` (all roles) — full session + ordered steps + totals.
   - `POST /api/sessions/{session_id}/cancel` (`member`, `admin`) — mark cancelled & cancel active job.
   - `GET /api/sessions/{session_id}/stream` (all roles) — Server-Sent Events (SSE) streaming step status & cost updates.
   - `GET /api/sessions/{session_id}/steps/{step_name}/artifacts/{filename}` (all roles) — return V4 signed GCS URL or proxied content (enforcing manifest membership, never arbitrary paths).
   - `GET /healthz` — unauthenticated health check.
3. **Deployment (`docker/Dockerfile.api`)**
   - Deploy Control Plane as a Cloud Run Service in `us-central1` with CORS configured for the Next.js console origin.
4. **Testing (`tests/test_api_levels.py`)**
   - Full `TestClient` contract tests (`200`, `201`, `400`, `401`, `403`, `404`, `422`), RBAC matrix, pagination bounds, and isolation check confirming `factory/api/` never imports `factory/steps/`.

## Exit Criteria
- Authenticated API clients can submit a spec, watch status updates via SSE, and read artifacts over HTTPS on Cloud Run.
- Unauthenticated requests to `/api/sessions` return `401`; `viewer` role attempting `POST /api/sessions` returns `403`.
- `run_pre_pr_tests.py` passes all 6 tiers.
