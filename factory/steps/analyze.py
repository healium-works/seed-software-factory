"""`analyze` step: shallow clone, deterministic repo map, two-pass Claude analysis."""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Optional

from factory.agents.analyzer import AnalyzerAgent
from factory.contracts.session import (
    ArtifactRef,
    StepError,
    StepRecord,
    StepStatus,
    TokenUsage,
)
from factory.llm.base import LLMClient
from factory.steps.repo_map import build_repo_map
from factory.steps.runtime import StepLogBuffer, clone_repo, require_session
from factory.store.base import ArtifactStore, SessionStore

logger = logging.getLogger(__name__)

STEP_NAME = "analyze"


def run_analyze_step(
    session_id: str,
    *,
    store: SessionStore,
    artifacts: ArtifactStore,
    llm: LLMClient,
    model: str = "claude-sonnet-4-20250514",
    attempt: Optional[int] = None,
    github_token: Optional[str] = None,
) -> StepRecord:
    """Execute the `analyze` step end to end and persist artifacts + status."""
    session = require_session(store, session_id)
    step_rec = store.get_step(session_id, STEP_NAME)
    if step_rec is None:
        raise KeyError(f"Step '{STEP_NAME}' not initialized for session '{session_id}'")

    if attempt is None:
        step_rec = store.start_step_attempt(session_id, STEP_NAME)
        attempt = step_rec.attempt
    elif step_rec.status != StepStatus.RUNNING:
        step_rec = store.start_step_attempt(session_id, STEP_NAME)
        attempt = step_rec.attempt

    logs = StepLogBuffer(session_id=session_id, step_name=STEP_NAME, attempt=attempt)
    manifest: list[ArtifactRef] = []
    usage = TokenUsage(model=model)

    try:
        logs.info(
            f"Starting analyze step for repo='{session.spec.repo}' ref='{session.spec.ref}'"
        )
        with tempfile.TemporaryDirectory(prefix=f"factory-{session_id}-analyze-") as tmp:
            repo_dir = Path(tmp) / "repo"
            commit_sha = clone_repo(
                session.spec.repo,
                repo_dir,
                ref=session.spec.ref,
                commit=session.spec.commit,
                github_token=github_token,
            )
            logs.info(f"Cloned repository at commit {commit_sha}")

            if session.spec.commit != commit_sha:
                store.update_session(session_id, commit=commit_sha)

            repo_map = build_repo_map(
                repo_dir,
                repo=session.spec.repo,
                ref=session.spec.ref,
                commit=commit_sha,
            )
            logs.info(
                f"Built repo map: {repo_map.file_count} files, "
                f"languages={repo_map.toolchain.languages}, "
                f"runners={repo_map.toolchain.test_runners}"
            )

            repo_map_ref = artifacts.write_text(
                session_id,
                STEP_NAME,
                attempt,
                "repo-map.json",
                repo_map.model_dump_json(indent=2),
                content_type="application/json",
            )
            manifest.append(repo_map_ref)

            agent = AnalyzerAgent(llm, model=model)
            analysis, selection, usage = agent.run(
                repo_dir=repo_dir,
                repo_map=repo_map,
                task=session.spec.task,
            )
            logs.info(
                f"Two-pass analysis complete: selected={len(selection.files)} files, "
                f"tokens={usage.input_tokens}in/{usage.output_tokens}out, cost=${usage.cost_usd:.5f}"
            )

            output_ref = artifacts.write_text(
                session_id,
                STEP_NAME,
                attempt,
                "output.json",
                analysis.model_dump_json(indent=2),
                content_type="application/json",
            )
            manifest.append(output_ref)

        logs_ref = artifacts.write_text(
            session_id,
            STEP_NAME,
            attempt,
            "logs.txt",
            logs.render(),
            content_type="text/plain; charset=utf-8",
        )
        manifest.append(logs_ref)

        return store.complete_step(
            session_id,
            STEP_NAME,
            status=StepStatus.SUCCEEDED,
            manifest=manifest,
            usage=usage,
        )
    except Exception as exc:
        logger.exception("Step '%s' failed for session '%s'", STEP_NAME, session_id)
        logs.error(f"Step failed: {type(exc).__name__}: {exc}")
        logs_ref = artifacts.write_text(
            session_id,
            STEP_NAME,
            attempt,
            "logs.txt",
            logs.render(),
            content_type="text/plain; charset=utf-8",
        )
        manifest.append(logs_ref)
        store.complete_step(
            session_id,
            STEP_NAME,
            status=StepStatus.FAILED,
            manifest=manifest,
            usage=usage,
            error=StepError(type=type(exc).__name__, message=str(exc)),
        )
        raise
