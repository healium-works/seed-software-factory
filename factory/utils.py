"""Pure filesystem safety utilities shared across agents and steps."""

from __future__ import annotations

from pathlib import Path


def safe_read_repo_file(
    repo_dir: Path, rel_path: str, *, max_chars: int = 12_000
) -> str:
    """Safely read a UTF-8 file inside `repo_dir`, preventing path traversal."""
    if not rel_path or rel_path.startswith(("/", "\\")) or ".." in Path(rel_path).parts:
        raise ValueError(f"Unsafe repository file path: '{rel_path}'")
    root = repo_dir.resolve()
    target = (root / rel_path).resolve()
    if root not in target.parents and target != root:
        raise ValueError(f"Path escapes repository root: '{rel_path}'")
    if not target.is_file():
        raise FileNotFoundError(f"Repository file not found: '{rel_path}'")
    text = target.read_text(encoding="utf-8", errors="replace")
    if len(text) > max_chars:
        return text[:max_chars] + f"\n... [truncated at {max_chars} chars]\n"
    return text
