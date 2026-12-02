#!/usr/bin/env python3
"""
Pre-PR Change & Impact Analyzer for agent-factory.
Inspects git working-tree changes and branch diffs to classify impacted components
and recommend targeted checks across all 6 tiers.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parents[4]


def get_changed_files(base_branch: str = "main") -> list[str]:
    """Return sorted list of uncommitted + branch-diff changed files."""
    changed: set[str] = set()

    # 1. Uncommitted changes (staged, unstaged, untracked)
    res = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=WORKSPACE_ROOT,
        capture_output=True,
        text=True,
    )
    if res.returncode == 0:
        for line in res.stdout.splitlines():
            if not line.strip():
                continue
            path_part = line[3:].strip()
            if " -> " in path_part:
                path_part = path_part.split(" -> ", 1)[1].strip()
            if path_part.endswith("/"):
                # Expand untracked directory
                dir_path = WORKSPACE_ROOT / path_part
                if dir_path.is_dir():
                    for p in dir_path.rglob("*"):
                        if p.is_file() and ".venv" not in p.parts and "__pycache__" not in p.parts:
                            changed.add(str(p.relative_to(WORKSPACE_ROOT)))
            else:
                changed.add(path_part)

    # 2. Branch diff against base_branch or HEAD~1
    for ref in (f"{base_branch}...HEAD", "HEAD~1"):
        res = subprocess.run(
            ["git", "diff", "--name-only", ref],
            cwd=WORKSPACE_ROOT,
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and res.stdout.strip():
            for f in res.stdout.splitlines():
                if f.strip():
                    changed.add(f.strip())
            break

    return sorted(changed)


def analyze_changes(files: list[str]) -> dict[str, list[str]]:
    """Classify changed files into agent-factory architectural areas."""
    buckets: dict[str, list[str]] = {
        "workflows": [],
        "contracts": [],
        "stores": [],
        "runners_orchestrator": [],
        "steps_agents_llm": [],
        "api": [],
        "console": [],
        "tests": [],
        "docs": [],
    }

    for f in files:
        if not (WORKSPACE_ROOT / f).exists():
            continue
        if f.startswith("workflows/") and f.endswith((".yaml", ".yml")):
            buckets["workflows"].append(f)
        elif f.startswith("factory/contracts/"):
            buckets["contracts"].append(f)
        elif f.startswith("factory/store/"):
            buckets["stores"].append(f)
        elif f.startswith(("factory/runner/", "factory/orchestrator/")):
            buckets["runners_orchestrator"].append(f)
        elif f.startswith(("factory/steps/", "factory/agents/", "factory/llm/")):
            buckets["steps_agents_llm"].append(f)
        elif f.startswith("factory/api/"):
            buckets["api"].append(f)
        elif f.startswith("console/"):
            buckets["console"].append(f)
        elif f.startswith("tests/"):
            buckets["tests"].append(f)
        elif f.endswith(".md") or f.startswith(("docs/", ".agents/skills/")):
            buckets["docs"].append(f)

    return buckets


def extract_fastapi_endpoints(rel_path: str) -> list[dict[str, str]]:
    full_path = WORKSPACE_ROOT / rel_path
    if not full_path.is_file():
        return []
    content = full_path.read_text(encoding="utf-8")
    pattern = r'@(?:router|app)\.(get|post|put|delete|patch)\(\s*["\']([^"\']+)["\']'
    return [{"method": m.upper(), "path": p} for m, p in re.findall(pattern, content)]


def print_report(analysis: dict[str, list[str]], changed_files: list[str]) -> None:
    print("=" * 72)
    print("PRE-PR CHANGE & IMPACT ANALYSIS (agent-factory)")
    print("=" * 72)
    print(f"Total changed files: {len(changed_files)}\n")

    for area, items in analysis.items():
        if items:
            print(f"  * {area.upper()} ({len(items)}):")
            for item in items[:15]:
                print(f"      - {item}")
            if len(items) > 15:
                print(f"      ... (+{len(items) - 15} more)")

    print("\n" + "=" * 72)
    print("RECOMMENDED 6-TIER CHECKS")
    print("=" * 72)

    print("\n1. ARCHITECTURE:")
    if analysis["workflows"] or analysis["contracts"]:
        print("  - Validate all workflows/*.yaml against WorkflowSpec (DAG order, unique steps, valid inputs).")
    if analysis["api"]:
        print("  - Verify factory/api/ delegates execution to SessionStore/Orchestrator, never runs step code.")
    if analysis["stores"]:
        print("  - Verify SessionStore/ArtifactStore protocol conformance & immutable attempt-<n> paths.")

    print("\n2. FUNCTIONAL:")
    for route_file in analysis["api"]:
        for ep in extract_fastapi_endpoints(route_file):
            print(f"  - {ep['method']} {ep['path']} ({route_file}): test 200/201, 400/422, 404, 401/403.")
    if analysis["steps_agents_llm"]:
        print("  - Verify step output contracts, JSON validation, and token/cost accounting.")
    if analysis["runners_orchestrator"]:
        print("  - Verify retry, timeout, lease acquisition, and crash-resume idempotency.")

    print("\n3. SEMANTIC:")
    print("  - AST audit: no raw print() in factory/ (except cli.py), no silent 'except Exception: pass'.")
    print("  - Verify step output filenames match workflows/seed-v1.yaml outputs.")

    print("\n4. PERFORMANCE:")
    print("  - Ensure Firestore list queries enforce .limit(...).")
    print("  - Ensure git clones use --depth (shallow) and workflow steps bound max_attempts & timeout_seconds.")

    print("\n5. SECURITY (SAST, SCA, DAST):")
    print("  - SAST: scan for hardcoded Anthropic/GCP/GitHub secrets, shell=True, eval/exec.")
    print("  - Path traversal guard on artifact filenames and generated file edits.")
    print("  - SCA: verify pyproject.toml & uv.lock consistency.")

    print("\n6. DOCUMENTATION:")
    print("  - Confirm README.md / HANDOFF.md / docs updated alongside code or workflow changes.")
    print("=" * 72)


def main() -> None:
    base_branch = sys.argv[1] if len(sys.argv) > 1 else "main"
    changed = get_changed_files(base_branch)
    analysis = analyze_changes(changed)
    print_report(analysis, changed)


if __name__ == "__main__":
    main()
