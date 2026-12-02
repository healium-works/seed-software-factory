# Milestone M0: Foundations & GCP Provisioning

**Status:** Complete (committed in `c3df005`)

## Goal
Establish the clean `factory/` package structure, pure Pydantic contracts, declarative `seed-v1.yaml` workflow, Firestore/GCS and local/memory storage backends, GCP project resources, and the 6-tier `pre-pr-test-generator` verification harness.

## Deliverables
- [x] GCP APIs enabled on `software-factory-dev-515418`: Firestore, Cloud Run, Secret Manager, Artifact Registry, Cloud Build.
- [x] Cloud Firestore `(default)` database created in `us-central1` (Native mode).
- [x] GCS bucket `gs://software-factory-dev-515418-artifacts` created in `us-central1` (uniform bucket-level access).
- [x] Artifact Registry Docker repo `agent-factory` created in `us-central1`.
- [x] `pyproject.toml` + `uv.lock` configured with Python >= 3.11, `uv`, and registered pytest markers.
- [x] Pure contracts in `factory/contracts/` (`session.py`, `workflow.py`, `artifacts.py`).
- [x] Declarative 5-step workflow `workflows/seed-v1.yaml`.
- [x] `SessionStore` (`InMemorySessionStore`, `FirestoreSessionStore` with transactional leases and totals rollup) and `ArtifactStore` (`LocalArtifactStore`, `GCSArtifactStore` with SHA-256 verification).
- [x] `StepRunner` and `LLMClient` protocols + `AnthropicClient` + token pricing table.
- [x] `pre-pr-test-generator` skill and 6-tier audit runner in `.agents/skills/pre-pr-test-generator/`.

## Exit Criteria
- `uv run pytest` passes all unit tests (`11 passed`).
- `agent-factory validate-workflow` and `agent-factory info` succeed.
- `run_pre_pr_tests.py` passes all 6 tiers (Architecture, Functional, Semantic, Performance, Security, Documentation).
