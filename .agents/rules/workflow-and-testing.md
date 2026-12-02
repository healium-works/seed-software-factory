---
trigger: always_on
description: Repository-wide workflow, branching, documentation sync, and 6-tier pre-PR testing rules for agent-factory.
---

# Workflow, Git & Pre-PR Testing Rules

## 1. Git & Branching Policy
- **Never commit or push** unless the user explicitly asks you to.
- Develop each milestone or feature in its own dedicated branch (e.g. `feat/m1-analyze-step`, `feat/m2-orchestrator`), never directly on `main` once feature work begins.
- Keep commits focused and atomic with conventional prefixes (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`).

## 2. Pre-PR Multi-Level Verification (Mandatory)
Before opening any PR or reporting a milestone complete:
1. Run the change analyzer:
   ```bash
   .venv/bin/python .agents/skills/pre-pr-test-generator/scripts/analyze_pr_changes.py
   ```
2. Ensure new features have tests tagged with `@pytest.mark.arch`, `@pytest.mark.functional`, `@pytest.mark.semantic`, `@pytest.mark.perf`, and `@pytest.mark.security` (scaffold via `scaffold_multi_level_tests.py <feature>`).
3. Run the 6-tier verification suite and include the scorecard in your report:
   ```bash
   .venv/bin/python .agents/skills/pre-pr-test-generator/scripts/run_pre_pr_tests.py
   ```

## 3. Documentation Sync
Whenever contracts, workflow YAML, API routes, or GCP resources change, update the corresponding docs in the same branch:
- `docs/PLAN.md` and `docs/milestones/M*.md`
- `docs/ARCHITECTURE.md`
- `README.md` (when CLI commands or setup steps change)
