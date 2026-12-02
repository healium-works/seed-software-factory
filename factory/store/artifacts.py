"""Immutable per-attempt artifact stores: Local filesystem and GCS."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional

from google.cloud import storage

from factory.contracts.session import ArtifactRef


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def artifact_object_path(
    session_id: str, step_name: str, attempt: int, filename: str
) -> str:
    """Canonical artifact path: sessions/<session-id>/<step-name>/attempt-<n>/<filename>."""
    if "/" in filename or "\\" in filename or filename in ("", ".", ".."):
        raise ValueError(f"Invalid artifact filename: '{filename}'")
    return f"sessions/{session_id}/{step_name}/attempt-{attempt}/{filename}"


class LocalArtifactStore:
    """Local filesystem artifact store mirroring the GCS layout."""

    def __init__(self, root_dir: str | Path = ".local_artifacts") -> None:
        self._root = Path(root_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def write_bytes(
        self,
        session_id: str,
        step_name: str,
        attempt: int,
        filename: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> ArtifactRef:
        rel = artifact_object_path(session_id, step_name, attempt, filename)
        target = self._root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return ArtifactRef(
            name=filename,
            uri=f"file://{target}",
            sha256=_sha256_hex(data),
            size_bytes=len(data),
        )

    def write_text(
        self,
        session_id: str,
        step_name: str,
        attempt: int,
        filename: str,
        text: str,
        content_type: str = "text/plain; charset=utf-8",
    ) -> ArtifactRef:
        return self.write_bytes(
            session_id,
            step_name,
            attempt,
            filename,
            text.encode("utf-8"),
            content_type=content_type,
        )

    def read_bytes(self, ref: ArtifactRef) -> bytes:
        if not ref.uri.startswith("file://"):
            raise ValueError(f"LocalArtifactStore cannot read URI: {ref.uri}")
        path = Path(ref.uri.removeprefix("file://"))
        data = path.read_bytes()
        if ref.sha256 and _sha256_hex(data) != ref.sha256:
            raise ValueError(f"Artifact checksum mismatch for {ref.uri}")
        return data

    def read_text(self, ref: ArtifactRef) -> str:
        return self.read_bytes(ref).decode("utf-8")


class GCSArtifactStore:
    """Google Cloud Storage artifact store using per-attempt immutable paths."""

    def __init__(
        self,
        bucket_name: str,
        project: Optional[str] = None,
        client: Optional[storage.Client] = None,
    ) -> None:
        self._bucket_name = bucket_name
        self._client = client or storage.Client(project=project)
        self._bucket = self._client.bucket(bucket_name)

    def write_bytes(
        self,
        session_id: str,
        step_name: str,
        attempt: int,
        filename: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> ArtifactRef:
        obj_path = artifact_object_path(session_id, step_name, attempt, filename)
        blob = self._bucket.blob(obj_path)
        blob.upload_from_string(data, content_type=content_type)
        return ArtifactRef(
            name=filename,
            uri=f"gs://{self._bucket_name}/{obj_path}",
            sha256=_sha256_hex(data),
            size_bytes=len(data),
        )

    def write_text(
        self,
        session_id: str,
        step_name: str,
        attempt: int,
        filename: str,
        text: str,
        content_type: str = "text/plain; charset=utf-8",
    ) -> ArtifactRef:
        return self.write_bytes(
            session_id,
            step_name,
            attempt,
            filename,
            text.encode("utf-8"),
            content_type=content_type,
        )

    def read_bytes(self, ref: ArtifactRef) -> bytes:
        if not ref.uri.startswith("gs://"):
            raise ValueError(f"GCSArtifactStore cannot read URI: {ref.uri}")
        without_scheme = ref.uri.removeprefix("gs://")
        bucket_name, _, blob_path = without_scheme.partition("/")
        bucket = (
            self._bucket
            if bucket_name == self._bucket_name
            else self._client.bucket(bucket_name)
        )
        data = bucket.blob(blob_path).download_as_bytes()
        if ref.sha256 and _sha256_hex(data) != ref.sha256:
            raise ValueError(f"Artifact checksum mismatch for {ref.uri}")
        return data

    def read_text(self, ref: ArtifactRef) -> str:
        return self.read_bytes(ref).decode("utf-8")
