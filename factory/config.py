"""Runtime configuration for the seed-level Agent Factory."""

from __future__ import annotations

import os
from pathlib import Path
from pydantic import BaseModel, Field


def load_dotenv(dotenv_path: str = ".env") -> None:
    """Minimal .env loader that populates unset environment variables."""
    path = Path(dotenv_path)
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


class FactorySettings(BaseModel):
    """Typed settings loaded from environment variables."""

    gcp_project: str = Field(default="software-factory-dev-515418")
    gcp_region: str = Field(default="us-central1")
    firestore_database: str = Field(default="(default)")
    gcs_bucket: str = Field(default="software-factory-dev-515418-artifacts")
    artifact_registry_repo: str = Field(default="agent-factory")
    local_artifacts_dir: str = Field(default=".local_artifacts")
    default_workflow: str = Field(default="workflows/seed-v1.yaml")
    anthropic_model: str = Field(default="claude-sonnet-4-20250514")
    lease_duration_seconds: int = Field(default=120)
    poll_interval_seconds: float = Field(default=5.0)

    @classmethod
    def from_env(cls) -> "FactorySettings":
        load_dotenv()
        return cls(
            gcp_project=os.getenv("GCP_PROJECT", "software-factory-dev-515418"),
            gcp_region=os.getenv("GCP_REGION", "us-central1"),
            firestore_database=os.getenv("FIRESTORE_DATABASE", "(default)"),
            gcs_bucket=os.getenv(
                "GCS_ARTIFACT_BUCKET", "software-factory-dev-515418-artifacts"
            ),
            artifact_registry_repo=os.getenv("ARTIFACT_REGISTRY_REPO", "agent-factory"),
            local_artifacts_dir=os.getenv("LOCAL_ARTIFACTS_DIR", ".local_artifacts"),
            default_workflow=os.getenv("DEFAULT_WORKFLOW", "workflows/seed-v1.yaml"),
            anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
            lease_duration_seconds=int(os.getenv("LEASE_DURATION_SECONDS", "120")),
            poll_interval_seconds=float(os.getenv("POLL_INTERVAL_SECONDS", "5.0")),
        )
