# Milestone M4: Remaining Steps (`generate`, `test`, `review`)

**Status:** Planned

## Goal
Complete the remaining three steps of `workflows/seed-v1.yaml` so a submitted spec against an existing Python or Node.js repository produces a validated `patch.diff`, a baseline-vs-patched test report, and an automated review verdict.

## Scope & Tasks
1. **`generate` Step (`factory/agents/generator.py`, `factory/steps/generate.py`)**
   - Fresh shallow clone at `session.spec.commit`.
   - Load `analyze:output.json` and `plan:output.json`.
   - Read current contents of `files_to_modify` within token budget.
   - Prompt Claude for `GenerateOutput` (`edits: list[FileEdit]`).
   - **Strict deterministic guardrails:**
     - Reject any edit path outside `plan.allowed_paths`.
     - Reject path traversal (`..`, absolute paths, `.git/`).
     - Apply edits to working tree and generate unified diff via `git diff` (+ untracked new files via `git add -N`).
   - Upload `output.json`, `patch.diff`, `logs.txt`.
2. **`test` Step (`factory/steps/test_runner.py`)**
   - Deterministic (zero LLM calls).
   - Fresh shallow clone at `session.spec.commit`; load `analyze:repo-map.json` and `generate:patch.diff`.
   - Install dependencies using detected `toolchain.install_commands` (bounded timeout).
   - **Baseline run:** execute detected `lint_commands` and `test_commands` on untouched repo; record `baseline_runs` and `baseline_passed`.
   - **Patched run:** apply `patch.diff` (`git apply --check` then `git apply`), re-run the same commands, record `patched_runs` and `patched_passed`.
   - Compute `new_failures` (failures present after patch that were not present in baseline).
   - Emit `results.json` (`TestResults`), `report.md`, and `logs.txt`.
   - If `new_failures` is non-empty or patch fails to apply, orchestrator marks session `FAILED_TESTS` (after `review` or immediately per policy).
3. **`review` Step (`factory/agents/reviewer.py`, `factory/steps/review.py`)**
   - Load `plan:output.json`, `generate:patch.diff`, `test:results.json`, and `test:report.md`.
   - Prompt Claude for `ReviewOutput` (`verdict`, `summary`, `findings`, `spec_coverage_notes`) and render human-readable `report.md`.
   - Upload `output.json`, `report.md`, `logs.txt`.
4. **End-to-End Verification (`tests/test_pipeline_e2e_levels.py`)**
   - Verify full 5-step execution on one real Python repo (pytest) and one real Node.js repo (Vitest/Jest).

## Exit Criteria
- Submitting a spec produces a clean `patch.diff`, baseline-vs-patched `report.md`, and `review/report.md` for both a Python repo and a Node.js repo.
- Out-of-plan file edits are rejected deterministically.
- `run_pre_pr_tests.py` passes all 6 tiers.
