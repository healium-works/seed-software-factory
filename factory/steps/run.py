"""Container entrypoint for running a single workflow step.

Invoked by Cloud Run Jobs (via env vars SESSION_ID, STEP_NAME, ATTEMPT) or locally:
    python -m factory.steps.run --session-id <id> --step analyze --attempt 1
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from factory.config import FactorySettings
from factory.llm.anthropic_client import AnthropicClient
from factory.steps.analyze import run_analyze_step
from factory.store.artifacts import GCSArtifactStore, LocalArtifactStore
from factory.store.base import ArtifactStore, SessionStore
from factory.store.firestore import FirestoreSessionStore

logger = logging.getLogger(__name__)


def _build_stores(
    backend: str, settings: FactorySettings
) -> tuple[SessionStore, ArtifactStore]:
    if backend == "gcp":
        store: SessionStore = FirestoreSessionStore(
            project=settings.gcp_project,
            database=settings.firestore_database,
        )
        artifacts: ArtifactStore = GCSArtifactStore(
            bucket_name=settings.gcs_bucket,
            project=settings.gcp_project,
        )
        return store, artifacts
    raise ValueError(
        f"Unsupported STORAGE_BACKEND '{backend}' for standalone step container. "
        "Use 'gcp' for Firestore+GCS (or call run_analyze_step directly in tests)."
    )


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    parser = argparse.ArgumentParser(description="Run one Agent Factory workflow step")
    parser.add_argument("--session-id", default=os.getenv("SESSION_ID"))
    parser.add_argument("--step", default=os.getenv("STEP_NAME"))
    parser.add_argument(
        "--attempt",
        type=int,
        default=int(os.getenv("ATTEMPT", "0")) or None,
    )
    parser.add_argument(
        "--backend",
        default=os.getenv("STORAGE_BACKEND", "gcp"),
        choices=["gcp"],
    )
    args = parser.parse_args()

    if not args.session_id or not args.step:
        logger.error("Both --session-id (SESSION_ID) and --step (STEP_NAME) are required")
        sys.exit(2)

    settings = FactorySettings.from_env()
    store, artifacts = _build_stores(args.backend, settings)
    llm = AnthropicClient()
    github_token = os.getenv("GITHUB_TOKEN")

    if args.step == "analyze":
        run_analyze_step(
            args.session_id,
            store=store,
            artifacts=artifacts,
            llm=llm,
            model=settings.anthropic_model,
            attempt=args.attempt,
            github_token=github_token,
        )
        return

    logger.error("Unknown or unimplemented step: '%s'", args.step)
    sys.exit(2)


if __name__ == "__main__":
    main()
