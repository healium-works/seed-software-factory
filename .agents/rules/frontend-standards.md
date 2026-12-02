---
trigger: glob
globs: console/**/*
description: Frontend coding standards, Next.js App Router patterns, security, and UI guidelines for the agent-factory monitoring console.
---

# Frontend Coding Standards & Design Patterns (`console/`)

Follow these rules for all TypeScript, React, and Next.js code in `console/`.

## 1. Architecture & Next.js App Router Patterns
- **Server Components by default:** Keep pages and layout shells as React Server Components (RSC). Add `"use client"` only on interactive leaves (forms, live SSE session monitor, diff copy/filter controls).
- **Single typed API client (`console/lib/api.ts`):** All calls to the FastAPI Control Plane go through one typed client whose TypeScript interfaces mirror `factory/contracts/session.py` and `factory/contracts/artifacts.py`. Never scatter raw `fetch()` calls across components.
- **Zero direct GCP credentials in the browser:** The console never talks directly to Firestore or GCS. All state and artifact reads go through the authenticated Control Plane API (or Next.js BFF Route Handlers).
- **Standalone output:** Maintain `output: "standalone"` in `next.config.*` for minimal Cloud Run container images.

## 2. State, Streaming & Data Fetching
- **Live Session Updates (SSE):** Subscribe to `GET /api/sessions/{id}/stream` inside a dedicated custom hook (`useSessionStream(sessionId)`) with automatic reconnect backoff and clean `EventSource.close()` on unmount.
- **Explicit UI States:** Every data-driven view must render distinct Loading (skeleton), Empty, Error (with retry action), and Success states. Never render blank screens or swallow fetch errors.
- **Role-Aware Rendering:** Hide mutating actions (Submit Session, Cancel Session) for `viewer` role and admin panels for non-`admin` users, while relying on the backend API as the authoritative RBAC gate.

## 3. Component & Styling Patterns
- **Small, composable components:** Keep components focused (< 200 lines). Split large views into `console/components/sessions/`, `console/components/artifacts/`, and `console/components/ui/`.
- **Tailwind CSS:** Use utility classes and a consistent semantic status palette:
  - `queued` (slate), `running` (blue/indigo with subtle pulse), `succeeded` (emerald), `failed` / `failed_tests` (rose), `cancelled` (amber).
- **Artifact Inspection:** Render `patch.diff` with monospace line-numbered unified diff highlighting (`+` emerald, `-` rose) and one-click copy/download. Sanitize any rendered Markdown (`report.md`) — never use `dangerouslySetInnerHTML` with unsanitized model or repo output.

## 4. TypeScript, Accessibility & Security
- **Strict TypeScript:** `"strict": true` in `tsconfig.json`; zero `any` types (use `unknown` + type guards).
- **Auth Cookie Hygiene:** Store JWTs in `HttpOnly`, `SameSite=Lax`, `Secure` cookies via Next.js Route Handlers rather than `localStorage` where possible.
- **Accessibility:** Use semantic HTML (`<main>`, `<nav>`, `<table>`, `<button>`), visible focus rings, `aria-live="polite"` on live session status updates, and keyboard-navigable tabs/dialogs.
- **Verification:** Before opening a PR touching `console/`, run `npm run lint`, `npm run typecheck`, and `npm run build`.
