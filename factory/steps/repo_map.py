"""Deterministic repository mapper and Python/Node.js toolchain detector."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from factory.contracts.artifacts import RepoMap, ToolchainInfo

logger = logging.getLogger(__name__)

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".next",
        "dist",
        "build",
        "coverage",
        ".local_artifacts",
    }
)

MANIFEST_FILENAMES: frozenset[str] = frozenset(
    {
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "requirements.txt",
        "uv.lock",
        "poetry.lock",
        "package.json",
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "tsconfig.json",
        "pytest.ini",
        "vitest.config.ts",
        "vitest.config.js",
        "jest.config.ts",
        "jest.config.js",
        "playwright.config.ts",
        "playwright.config.js",
        "Dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        "README.md",
        "CONTRIBUTING.md",
    }
)

MAX_FILES_IN_MAP = 2000


def build_repo_map(
    repo_dir: Path,
    *,
    repo: str,
    ref: str,
    commit: str,
    max_files: int = MAX_FILES_IN_MAP,
) -> RepoMap:
    """Walk `repo_dir` deterministically and detect languages, runners, and linters."""
    root = repo_dir.resolve()
    files: list[str] = []
    manifests: list[str] = []
    ci_files: list[str] = []

    for path in sorted(root.rglob("*")):
        rel_parts = path.relative_to(root).parts
        if any(part in IGNORED_DIRS for part in rel_parts):
            continue
        if not path.is_file():
            continue
        rel_str = "/".join(rel_parts)
        files.append(rel_str)
        if path.name in MANIFEST_FILENAMES:
            manifests.append(rel_str)
        if len(rel_parts) >= 3 and rel_parts[0] == ".github" and rel_parts[1] == "workflows":
            ci_files.append(rel_str)

    toolchain = detect_toolchain(root, files)
    return RepoMap(
        repo=repo,
        ref=ref,
        commit=commit,
        file_count=len(files),
        files=files[:max_files],
        manifests=manifests,
        ci_files=ci_files,
        toolchain=toolchain,
    )


def detect_toolchain(root: Path, files: list[str]) -> ToolchainInfo:
    """Detect Python and Node.js package managers, test runners, and linters."""
    file_set = set(files)
    languages: list[str] = []
    package_managers: list[str] = []
    test_runners: list[str] = []
    linters: list[str] = []
    install_commands: list[str] = []
    test_commands: list[str] = []
    lint_commands: list[str] = []

    has_python = any(f.endswith(".py") for f in files) or "pyproject.toml" in file_set or "requirements.txt" in file_set
    has_ts = any(f.endswith((".ts", ".tsx")) for f in files) or "tsconfig.json" in file_set
    has_js = any(f.endswith((".js", ".jsx", ".mjs", ".cjs")) for f in files) or "package.json" in file_set

    if has_python:
        languages.append("python")
        _detect_python_tools(
            root,
            file_set,
            package_managers,
            test_runners,
            linters,
            install_commands,
            test_commands,
            lint_commands,
        )

    if has_ts:
        languages.append("typescript")
    elif has_js:
        languages.append("javascript")

    if has_ts or has_js:
        _detect_node_tools(
            root,
            file_set,
            package_managers,
            test_runners,
            linters,
            install_commands,
            test_commands,
            lint_commands,
        )

    return ToolchainInfo(
        languages=languages,
        package_managers=package_managers,
        test_runners=test_runners,
        linters=linters,
        install_commands=install_commands,
        test_commands=test_commands,
        lint_commands=lint_commands,
    )


def _detect_python_tools(
    root: Path,
    file_set: set[str],
    package_managers: list[str],
    test_runners: list[str],
    linters: list[str],
    install_commands: list[str],
    test_commands: list[str],
    lint_commands: list[str],
) -> None:
    pyproject_text = ""
    pyproject_path = root / "pyproject.toml"
    if pyproject_path.is_file():
        pyproject_text = pyproject_path.read_text(encoding="utf-8", errors="replace").lower()

    if "uv.lock" in file_set or "[tool.uv" in pyproject_text:
        package_managers.append("uv")
        install_commands.append("uv sync")
        py_prefix = "uv run "
    elif "poetry.lock" in file_set or "[tool.poetry" in pyproject_text:
        package_managers.append("poetry")
        install_commands.append("poetry install")
        py_prefix = "poetry run "
    elif "pyproject.toml" in file_set:
        package_managers.append("pip")
        install_commands.append("pip install -e .")
        py_prefix = ""
    elif "requirements.txt" in file_set:
        package_managers.append("pip")
        install_commands.append("pip install -r requirements.txt")
        py_prefix = ""
    else:
        py_prefix = ""

    if "pytest" in pyproject_text or "pytest.ini" in file_set or any(
        f.startswith("tests/") and f.endswith(".py") for f in file_set
    ):
        test_runners.append("pytest")
        test_commands.append(f"{py_prefix}pytest".strip())

    if "ruff" in pyproject_text or "ruff.toml" in file_set:
        linters.append("ruff")
        lint_commands.append(f"{py_prefix}ruff check .".strip())
    elif "flake8" in pyproject_text or ".flake8" in file_set:
        linters.append("flake8")
        lint_commands.append(f"{py_prefix}flake8 .".strip())


def _detect_node_tools(
    root: Path,
    file_set: set[str],
    package_managers: list[str],
    test_runners: list[str],
    linters: list[str],
    install_commands: list[str],
    test_commands: list[str],
    lint_commands: list[str],
) -> None:
    if "pnpm-lock.yaml" in file_set:
        pm = "pnpm"
        install_commands.append("pnpm install --frozen-lockfile")
    elif "yarn.lock" in file_set:
        pm = "yarn"
        install_commands.append("yarn install --frozen-lockfile")
    elif "package.json" in file_set:
        pm = "npm"
        install_commands.append(
            "npm ci" if "package-lock.json" in file_set else "npm install"
        )
    else:
        return

    package_managers.append(pm)

    pkg_path = root / "package.json"
    if not pkg_path.is_file():
        return

    try:
        pkg = json.loads(pkg_path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        logger.warning("Failed to parse package.json in %s: %s", root, exc)
        return

    deps = {
        **(pkg.get("dependencies") or {}),
        **(pkg.get("devDependencies") or {}),
    }
    scripts = pkg.get("scripts") or {}

    if "vitest" in deps or any("vitest.config" in f for f in file_set):
        test_runners.append("vitest")
    if "jest" in deps or any("jest.config" in f for f in file_set):
        test_runners.append("jest")
    if "@playwright/test" in deps or any("playwright.config" in f for f in file_set):
        test_runners.append("playwright")

    if "test" in scripts:
        test_commands.append(f"{pm} test" if pm != "npm" else "npm test")
    elif "vitest" in test_runners:
        test_commands.append(f"{pm} exec vitest run" if pm != "npm" else "npx vitest run")
    elif "jest" in test_runners:
        test_commands.append(f"{pm} exec jest" if pm != "npm" else "npx jest")

    if "eslint" in deps:
        linters.append("eslint")
    if "typescript" in deps or "tsconfig.json" in file_set:
        linters.append("tsc")

    if "lint" in scripts:
        lint_commands.append(f"{pm} run lint")
    if "typecheck" in scripts:
        lint_commands.append(f"{pm} run typecheck")
