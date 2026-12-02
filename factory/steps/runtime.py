"""Shared runtime utilities for stateless workflow steps.

Handles shallow git cloning, commit SHA resolution, structured step log capture,
and manifest-driven input artifact loading.
"""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from factory.contracts.session import ArtifactRef, Session
from factory.store.base import ArtifactStore, SessionStore
from factory.utils import safe_read_repo_file

logger = logging.getLogger(__name__)

DEFAULT_CLONE_TIMEOUT_SECONDS = 120


@dataclass
class StepLogBuffer:
    """In-memory structured log buffer flushed to `logs.txt` at step completion."""

    session_id: str
    step_name: str
    attempt: int
    lines: list[str] = field(default_factory=list)

    def info(self, message: str) -> None:
        self._append("INFO", message)
        logger.info("[%s/%s#%d] %s", self.session_id, self.step_name, self.attempt, message)

    def warning(self, message: str) -> None:
        self._append("WARN", message)
        logger.warning("[%s/%s#%d] %s", self.session_id, self.step_name, self.attempt, message)

    def error(self, message: str) -> None:
        self._append("ERROR", message)
        logger.error("[%s/%s#%d] %s", self.session_id, self.step_name, self.attempt, message)

    def _append(self, level: str, message: str) -> None:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.lines.append(f"{ts} [{level}] {message}")

    def render(self) -> str:
        return "\n".join(self.lines) + ("\n" if self.lines else "")


def normalize_repo_url(repo: str) -> str:
    """Convert `owner/name` shorthand to HTTPS GitHub URL; preserve explicit URLs and local paths."""
    cleaned = repo.strip()
    if not cleaned:
        raise ValueError("Repository specifier cannot be empty")
    if cleaned.startswith(("https://", "http://", "file://", "/", "./", "../")):
        return cleaned
    if Path(cleaned).exists():
        return str(Path(cleaned).resolve())
    if "/" in cleaned and len(cleaned.split("/")) == 2:
        owner, name = cleaned.split("/", 1)
        if owner and name:
            suffix = "" if name.endswith(".git") else ".git"
            return f"https://github.com/{owner}/{name}{suffix}"
    raise ValueError(f"Unsupported repository format: '{repo}'")


def clone_repo(
    repo: str,
    dest_dir: Path,
    *,
    ref: str = "main",
    commit: Optional[str] = None,
    timeout_seconds: int = DEFAULT_CLONE_TIMEOUT_SECONDS,
    github_token: Optional[str] = None,
) -> str:
    """Perform a shallow clone (`--depth 1`) into `dest_dir` and return resolved HEAD SHA."""
    repo_url = normalize_repo_url(repo)
    clone_target = repo_url
    if github_token and repo_url.startswith("https://github.com/"):
        clone_target = repo_url.replace(
            "https://github.com/", f"https://x-access-token:{github_token}@github.com/", 1
        )

    dest_dir.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["git", "clone", "--depth", "1", "--branch", ref, clone_target, str(dest_dir)]
    result = subprocess.run(
        cmd,
        shell=False,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
    )
    if result.returncode != 0:
        # Redact token if present in stderr
        stderr = result.stderr.replace(github_token, "***") if github_token else result.stderr
        raise RuntimeError(f"Shallow git clone failed for '{repo}' (ref={ref}): {stderr.strip()}")

    if commit:
        # Fetch specific commit if HEAD does not match pinned SHA
        head_sha = _git_rev_parse_head(dest_dir, timeout_seconds=timeout_seconds)
        if head_sha != commit:
            fetch = subprocess.run(
                ["git", "fetch", "--depth", "1", "origin", commit],
                cwd=dest_dir,
                shell=False,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            if fetch.returncode != 0:
                stderr = fetch.stderr.replace(github_token, "***") if github_token else fetch.stderr
                raise RuntimeError(f"Failed to fetch pinned commit '{commit}': {stderr.strip()}")
            checkout = subprocess.run(
                ["git", "checkout", commit],
                cwd=dest_dir,
                shell=False,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            if checkout.returncode != 0:
                raise RuntimeError(f"Failed to checkout commit '{commit}': {checkout.stderr.strip()}")

    return _git_rev_parse_head(dest_dir, timeout_seconds=timeout_seconds)


def _git_rev_parse_head(repo_dir: Path, *, timeout_seconds: int = 30) -> str:
    rev = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_dir,
        shell=False,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
    )
    if rev.returncode != 0:
        raise RuntimeError(f"Failed to resolve HEAD commit: {rev.stderr.strip()}")
    return rev.stdout.strip()


def load_input_artifact(
    store: SessionStore,
    artifacts: ArtifactStore,
    session_id: str,
    step_artifact_ref: str,
) -> str:
    """Resolve `step_name:filename` via Firestore/memory manifest and read its text content."""
    if ":" not in step_artifact_ref:
        raise ValueError(f"Expected 'step_name:filename', got '{step_artifact_ref}'")
    src_step, filename = step_artifact_ref.split(":", 1)
    step_rec = store.get_step(session_id, src_step)
    if step_rec is None:
        raise KeyError(f"Source step '{src_step}' not found in session '{session_id}'")
    ref: Optional[ArtifactRef] = step_rec.get_artifact(filename)
    if ref is None:
        raise FileNotFoundError(
            f"Artifact '{filename}' not found in manifest for step '{src_step}'"
        )
    return artifacts.read_text(ref)


def require_session(store: SessionStore, session_id: str) -> Session:
    session = store.get_session(session_id)
    if session is None:
        raise KeyError(f"Session '{session_id}' not found")
    return session
