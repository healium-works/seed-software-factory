# Milestone M5: Next.js Monitoring Console

**Status:** Planned

## Goal
Build and deploy the Next.js web console (`console/`) on Cloud Run so the team can submit specs, monitor live session progress, inspect step timelines, logs, and token/cost breakdowns, and review/download `patch.diff` and reports.

## Scope & Tasks
1. **App Scaffold (`console/`)**
   - Next.js (App Router) + TypeScript + Tailwind CSS, configured for `output: "standalone"` Docker deployment.
   - Typed API client (`console/lib/api.ts`) mirroring `factory/contracts/session.py` schemas; zero direct Firestore or GCS credentials in the browser.
2. **Auth & Navigation**
   - Login page (`/login`) calling `POST /api/auth/login`, storing session token in `HttpOnly` cookie (via Next.js route handler proxy) or secure session storage.
   - Role-aware UI (`viewer` hides Submit/Cancel buttons; `admin` sees Users tab).
3. **Core Views**
   - **Sessions List (`/`):** Table of recent sessions with repo, task snippet, workflow version, status badge, current step, duration, total tokens & cost (`$`), and quick filter.
   - **New Session (`/sessions/new`):** Form for `repo`, `ref`, and `task` with client-side validation and submit -> redirect to live session page.
   - **Session Detail & Live Monitor (`/sessions/[id]`):**
     - Live SSE subscription (`GET /api/sessions/{id}/stream`) updating step statuses and cost counter without page reload.
     - 5-step horizontal/vertical timeline (`analyze -> plan -> generate -> test -> review`) showing status, attempt count, duration, model, tokens, and cost per step.
     - Error callout panel when a step fails.
     - **Artifact Inspector:** Syntax-highlighted `patch.diff` viewer (with copy/download button), rendered Markdown viewer for `test/report.md` and `review/report.md`, collapsible JSON viewer for `output.json` / `repo-map.json`, and scrollable `logs.txt` pane.
4. **Deployment & Testing**
   - `docker/Dockerfile.console` deployed to Cloud Run in `us-central1`.
   - Component tests + Playwright smoke test verifying login, session list, live detail view, and diff rendering.

## Exit Criteria
- A teammate logs into the Next.js console, submits a spec, watches all 5 steps progress live, sees per-step and total cost, and downloads the resulting `patch.diff`.
- `npm run lint`, `npm run typecheck`, `npm run build`, and `run_pre_pr_tests.py` all pass.
