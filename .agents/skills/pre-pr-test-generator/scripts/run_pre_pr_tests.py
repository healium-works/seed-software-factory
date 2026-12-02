#!/usr/bin/env python3
"""
Pre-PR Multi-Level Test Runner & Scorecard Generator for agent-factory.
Executes 6-tier audits (Architecture, Functional, Semantic, Performance, Security,
Documentation), runs targeted pytest suites, and prints a formatted PR scorecard.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[4]
FACTORY_DIR = WORKSPACE_ROOT / "factory"
WORKFLOWS_DIR = WORKSPACE_ROOT / "workflows"


class Scorecard:
    def __init__(self) -> None:
        self.tiers: dict[str, dict[str, object]] = {
            tier: {"status": "PASS", "passed": 0, "failed": 0, "notes": []}
            for tier in (
                "Architecture",
                "Functional",
                "Semantic",
                "Performance",
                "Security",
                "Documentation",
            )
        }

    def record(self, tier: str, passed: bool, title: str, note: str = "") -> None:
        entry = self.tiers[tier]
        if passed:
            entry["passed"] = int(entry["passed"]) + 1
            print(f"  [PASS] [{tier}] {title}" + (f" ({note})" if note else ""))
        else:
            entry["failed"] = int(entry["failed"]) + 1
            entry["status"] = "FAIL"
            notes: list[str] = entry["notes"]  # type: ignore[assignment]
            notes.append(f"{title}: {note}")
            print(f"  [FAIL] [{tier}] {title} -> {note}")

    def all_passed(self) -> bool:
        return all(v["status"] == "PASS" for v in self.tiers.values())


def _iter_factory_py_files() -> list[Path]:
    if not FACTORY_DIR.is_dir():
        return []
    return sorted(
        p for p in FACTORY_DIR.rglob("*.py") if "__pycache__" not in p.parts
    )


def audit_architecture(scorecard: Scorecard) -> None:
    print("\n1. Auditing Architecture Invariants...")

    # 1a. Validate all YAML workflows via WorkflowSpec
    sys.path.insert(0, str(WORKSPACE_ROOT))
    try:
        from factory.contracts.workflow import load_workflow

        yaml_files = sorted(WORKFLOWS_DIR.glob("*.yaml")) if WORKFLOWS_DIR.is_dir() else []
        if not yaml_files:
            scorecard.record("Architecture", False, "Workflow Definitions Present", "No workflows/*.yaml found")
        else:
            errors = []
            for yf in yaml_files:
                try:
                    load_workflow(yf)
                except Exception as exc:
                    errors.append(f"{yf.name}: {exc}")
            if errors:
                scorecard.record("Architecture", False, "Workflow DAG Validation", "; ".join(errors))
            else:
                scorecard.record(
                    "Architecture",
                    True,
                    "Workflow DAG Validation",
                    f"{len(yaml_files)} workflow(s) valid",
                )
    except Exception as exc:
        scorecard.record("Architecture", False, "Workflow DAG Validation", str(exc))

    # 1b. Package boundary check: factory/contracts/ must stay pure (no google.cloud or anthropic imports)
    forbidden_in_contracts = ("google.cloud", "anthropic", "fastapi")
    contract_violations: list[str] = []
    contracts_dir = FACTORY_DIR / "contracts"
    if contracts_dir.is_dir():
        for py in contracts_dir.glob("*.py"):
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if any(alias.name.startswith(f) for f in forbidden_in_contracts):
                            contract_violations.append(f"{py.name} imports {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    if any(node.module.startswith(f) for f in forbidden_in_contracts):
                        contract_violations.append(f"{py.name} imports {node.module}")
    if contract_violations:
        scorecard.record("Architecture", False, "Pure Contracts Boundary", "; ".join(contract_violations))
    else:
        scorecard.record("Architecture", True, "Pure Contracts Boundary", "Zero SDK/framework imports in contracts/")

    # 1c. Control plane API must not import factory.steps
    api_dir = FACTORY_DIR / "api"
    api_violations: list[str] = []
    if api_dir.is_dir():
        for py in api_dir.rglob("*.py"):
            content = py.read_text(encoding="utf-8")
            if re.search(r'\b(from|import)\s+factory\.steps\b', content):
                api_violations.append(py.name)
    if api_violations:
        scorecard.record("Architecture", False, "Control Plane Isolation", f"factory/api imports steps: {api_violations}")
    else:
        scorecard.record("Architecture", True, "Control Plane Isolation", "Control plane does not import step code")


def audit_semantic(scorecard: Scorecard) -> None:
    print("\n2. Auditing Semantic & Code Hygiene...")
    raw_prints: list[str] = []
    silent_excepts: list[str] = []

    for py in _iter_factory_py_files():
        rel = str(py.relative_to(WORKSPACE_ROOT))
        tree = ast.parse(py.read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            # Disallow raw print() in library modules (allowed in factory/cli.py)
            if (
                rel != "factory/cli.py"
                and isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "print"
            ):
                raw_prints.append(f"{rel}:{node.lineno}")

            # Disallow silent `except Exception: pass` or bare `except: pass`
            if isinstance(node, ast.ExceptHandler):
                if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    silent_excepts.append(f"{rel}:{node.lineno}")

    if raw_prints:
        scorecard.record("Semantic", False, "No Raw print() in Library Modules", ", ".join(raw_prints[:5]))
    else:
        scorecard.record("Semantic", True, "No Raw print() in Library Modules", "Use structured logging outside cli.py")

    if silent_excepts:
        scorecard.record("Semantic", False, "No Silent Exception Swallowing", ", ".join(silent_excepts[:5]))
    else:
        scorecard.record("Semantic", True, "No Silent Exception Swallowing", "Zero silent except-pass blocks")


def audit_performance(scorecard: Scorecard) -> None:
    print("\n3. Auditing Performance Invariants...")

    # 3a. Ensure Firestore list_sessions uses .limit(...)
    fs_store = FACTORY_DIR / "store" / "firestore.py"
    if fs_store.is_file():
        text = fs_store.read_text(encoding="utf-8")
        if "def list_sessions" in text and ".limit(" in text:
            scorecard.record("Performance", True, "Bounded Firestore List Queries", "list_sessions enforces .limit()")
        else:
            scorecard.record("Performance", False, "Bounded Firestore List Queries", "list_sessions missing .limit()")

    # 3b. Ensure any git clone uses --depth
    unbounded_clones: list[str] = []
    for py in _iter_factory_py_files():
        text = py.read_text(encoding="utf-8")
        if '"clone"' in text or "'clone'" in text:
            if "git" in text and "--depth" not in text:
                unbounded_clones.append(str(py.relative_to(WORKSPACE_ROOT)))
    if unbounded_clones:
        scorecard.record("Performance", False, "Shallow Git Clones", f"Missing --depth in: {unbounded_clones}")
    else:
        scorecard.record("Performance", True, "Shallow Git Clones", "All git clones bounded (or none yet)")


def audit_security(scorecard: Scorecard) -> None:
    print("\n4. Auditing Security (SAST & SCA)...")

    secret_patterns = [
        (r'sk-ant-[A-Za-z0-9_\-]{20,}', "Anthropic API Key"),
        (r'AIza[0-9A-Za-z_\-]{35}', "Google API Key"),
        (r'ghp_[0-9A-Za-z]{36}', "GitHub Personal Access Token"),
        (r'-----BEGIN [A-Z ]*PRIVATE KEY-----', "Embedded Private Key"),
    ]
    detected_secrets: list[str] = []
    dangerous_calls: list[str] = []

    for py in _iter_factory_py_files():
        rel = str(py.relative_to(WORKSPACE_ROOT))
        content = py.read_text(encoding="utf-8")
        for pat, desc in secret_patterns:
            if re.search(pat, content):
                detected_secrets.append(f"{rel}: {desc}")

        tree = ast.parse(content, filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in ("eval", "exec"):
                    dangerous_calls.append(f"{rel}:{node.lineno} ({node.func.id})")
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        dangerous_calls.append(f"{rel}:{node.lineno} (shell=True)")

    if detected_secrets:
        scorecard.record("Security", False, "SAST: Hardcoded Secrets Scan", "; ".join(detected_secrets))
    else:
        scorecard.record("Security", True, "SAST: Hardcoded Secrets Scan", "Zero hardcoded credentials")

    if dangerous_calls:
        scorecard.record("Security", False, "SAST: Dangerous Execution Calls", "; ".join(dangerous_calls))
    else:
        scorecard.record("Security", True, "SAST: Dangerous Execution Calls", "Zero eval/exec/shell=True")

    # SCA: pyproject.toml + uv.lock presence
    has_pyproject = (WORKSPACE_ROOT / "pyproject.toml").is_file()
    has_lock = (WORKSPACE_ROOT / "uv.lock").is_file()
    if has_pyproject and has_lock:
        scorecard.record("Security", True, "SCA: Dependency Lockfile Present", "pyproject.toml and uv.lock verified")
    else:
        scorecard.record("Security", False, "SCA: Dependency Lockfile Present", "Missing pyproject.toml or uv.lock")


def audit_documentation(scorecard: Scorecard) -> None:
    print("\n5. Auditing Documentation Sync...")
    from analyze_pr_changes import get_changed_files

    changed = get_changed_files()
    code_changes = [
        f for f in changed if f.startswith(("factory/", "workflows/", "console/")) and not f.endswith(".md")
    ]
    doc_changes = [
        f for f in changed if f.endswith(".md") or f.startswith(("docs/", ".agents/skills/"))
    ]

    if doc_changes:
        names = ", ".join(Path(f).name for f in doc_changes[:4])
        if len(doc_changes) > 4:
            names += f" (+{len(doc_changes) - 4} more)"
        scorecard.record("Documentation", True, "PR Documentation Updated", f"{len(doc_changes)} doc(s): {names}")
    elif code_changes:
        scorecard.record(
            "Documentation",
            False,
            "PR Documentation Updated",
            f"{len(code_changes)} code file(s) changed without any doc update",
        )
    else:
        scorecard.record("Documentation", True, "PR Documentation Updated", "No code changes requiring doc sync")


def run_pytests(scorecard: Scorecard, target: str) -> None:
    print("\n6. Running Pytest Suite...")
    venv_pytest = WORKSPACE_ROOT / ".venv" / "bin" / "pytest"
    cmd = [str(venv_pytest) if venv_pytest.exists() else sys.executable, "-m", "pytest"]
    if venv_pytest.exists():
        cmd = [str(venv_pytest)]
    cmd.extend([target, "-q"])

    proc = subprocess.run(cmd, cwd=WORKSPACE_ROOT, capture_output=True, text=True)
    summary_line = (proc.stdout.strip().splitlines() or proc.stderr.strip().splitlines() or ["no output"])[-1]
    if proc.returncode == 0:
        scorecard.record("Functional", True, f"Pytest ({target})", summary_line)
    else:
        scorecard.record("Functional", False, f"Pytest ({target})", summary_line)


def print_scorecard(scorecard: Scorecard) -> None:
    print("\n" + "=" * 78)
    print("PRE-PR MULTI-LEVEL VERIFICATION SCORECARD (agent-factory)")
    print("=" * 78)
    print(f"{'Tier':<16} | {'Status':<6} | {'Passed':<6} | {'Failed':<6} | Notes")
    print("-" * 78)
    for tier, data in scorecard.tiers.items():
        notes: list[str] = data["notes"]  # type: ignore[assignment]
        note_str = "; ".join(notes) if notes else "All criteria satisfied"
        print(f"{tier:<16} | {data['status']:<6} | {data['passed']:<6} | {data['failed']:<6} | {note_str}")
    print("=" * 78)
    if scorecard.all_passed():
        print("RESULT: ALL TIERS PASSED — Ready for PR.")
    else:
        print("RESULT: ACTION REQUIRED — Fix failing checks before opening PR.")
    print("=" * 78)


def main() -> None:
    target = sys.argv[1] if len(sys.argv) > 1 else "tests/"
    scorecard = Scorecard()
    audit_architecture(scorecard)
    audit_semantic(scorecard)
    audit_performance(scorecard)
    audit_security(scorecard)
    audit_documentation(scorecard)
    run_pytests(scorecard, target)
    print_scorecard(scorecard)
    sys.exit(0 if scorecard.all_passed() else 1)


if __name__ == "__main__":
    main()
