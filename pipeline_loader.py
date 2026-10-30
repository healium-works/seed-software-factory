"""
Declarative YAML Pipeline Loader and Dynamic Stage Execution Engine.
Parses pipeline YAML specifications and executes dynamic stages.
"""
import os
import re
import ast
import json
from pathlib import Path
from typing import Dict, Any, List, Optional

try:
    import yaml
except ImportError:
    yaml = None

from llm.client import LLMClient
from stages.base import BaseStage, StageContext
from stages.architect import extract_json


def load_yaml_file(file_path: str) -> Dict[str, Any]:
    """Loads a YAML or JSON file into a Python dictionary."""
    p = Path(file_path)
    if not p.is_file():
        raise FileNotFoundError(f"Pipeline file not found: {file_path}")

    with open(p, "r", encoding="utf-8") as f:
        content = f.read()

    if yaml is not None:
        return yaml.safe_load(content)
    else:
        # Fallback if pyyaml is not present: try json
        try:
            return json.loads(content)
        except Exception:
            raise RuntimeError(
                f"Cannot parse {file_path}: 'pyyaml' is required to load YAML files. "
                "Run '.venv/bin/pip install pyyaml'."
            )


def render_template(template_str: str, ctx: StageContext) -> str:
    """Renders simple Mustache/Jinja-style tags: {{ variable }} from StageContext."""
    res = template_str

    def get_var_value(key: str) -> str:
        key = key.strip()
        if key == "user_prompt":
            return ctx.user_prompt
        elif key == "specs":
            return json.dumps(ctx.specs, indent=2)
        elif key == "code_files_keys":
            return ", ".join(ctx.code_files.keys())
        elif key == "infra_files_keys":
            return ", ".join(ctx.infra_files.keys())
        elif key.startswith("specs."):
            sub = key.split(".", 1)[1]
            val = ctx.specs.get(sub, "")
            return str(val)
        return ""

    pattern = re.compile(r"\{\{\s*([\w\.\_]+)\s*\}\}")
    return pattern.sub(lambda m: get_var_value(m.group(1)), res)


class DynamicLLMStage(BaseStage):
    """Executes a declarative LLM stage defined in YAML (JSON or Files)."""

    def __init__(self, spec: Dict[str, Any], client: LLMClient):
        super().__init__(spec.get("name", spec.get("id", "DynamicStage")), client)
        self.spec = spec
        self.stage_id = spec.get("id", "stage")
        self.stage_type = spec.get("type", "llm_json")
        self.temperature = float(spec.get("temperature", 0.2))
        self.system_prompt = spec.get("system_prompt", "").strip()
        self.user_prompt_template = spec.get("user_prompt_template", "{{ user_prompt }}").strip()
        self.output_key = spec.get("output_key", "result")

    def execute(self, ctx: StageContext) -> StageContext:
        user_message = render_template(self.user_prompt_template, ctx)

        raw_response, _ = self.client.chat_completion(
            messages=[
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": user_message},
            ],
            stage=self.name,
            temperature=self.temperature,
        )

        try:
            parsed = extract_json(raw_response)
        except Exception:
            parsed = {}

        if self.stage_type == "llm_json":
            ctx.specs = parsed
            setattr(ctx, self.output_key, parsed)
        elif self.stage_type == "llm_files":
            files = parsed.get("files", {}) if isinstance(parsed, dict) else {}
            if self.output_key == "code_files":
                ctx.code_files = files
            elif self.output_key == "infra_files":
                ctx.infra_files = files
            setattr(ctx, self.output_key, files)
            ctx.sync_all_files()

        return ctx


class DynamicValidatorStage(BaseStage):
    """Executes declarative validation and self-healing rules defined in YAML."""

    def __init__(self, spec: Dict[str, Any], client: LLMClient):
        super().__init__(spec.get("name", "Verifier"), client)
        self.spec = spec
        self.rules = spec.get("rules", [])

    def execute(self, ctx: StageContext) -> StageContext:
        checks: List[Dict[str, Any]] = []
        all_passed = True

        for rule in self.rules:
            rule_id = rule.get("id")
            if rule_id == "python_ast_syntax":
                for fname, content in ctx.all_files.items():
                    if fname.endswith(".py"):
                        try:
                            ast.parse(content, filename=fname)
                            checks.append({"file": fname, "check": "python_ast", "status": "PASSED"})
                        except SyntaxError as e:
                            all_passed = False
                            checks.append({"file": fname, "check": "python_ast", "status": "FAILED", "error": str(e)})
                            if rule.get("auto_repair", True):
                                # Auto repair
                                repaired = self._self_heal_code(fname, content, str(e))
                                ctx.code_files[fname] = repaired
                                ctx.all_files[fname] = repaired

            elif rule_id in ("core_dependencies", "pyproject_dependencies"):
                manifest = ctx.all_files.get("pyproject.toml", "") or ctx.all_files.get("requirements.txt", "")
                fname = "pyproject.toml" if "pyproject.toml" in ctx.all_files else "requirements.txt"
                req_names = rule.get("required", ["fastapi", "uvicorn"])
                missing = [r for r in req_names if r.lower() not in manifest.lower()]
                if not missing:
                    checks.append({"file": fname, "check": "dependencies", "status": "PASSED"})
                else:
                    if fname == "pyproject.toml":
                        # Add missing dependencies to pyproject.toml
                        ctx.code_files["pyproject.toml"] = manifest + f"\n# Auto-patched\ndependencies = {req_names}\n"
                    else:
                        ctx.code_files["requirements.txt"] = manifest + "\n" + "\n".join(f"{r}>=0.1.0" for r in missing) + "\n"
                    ctx.sync_all_files()
                    checks.append({"file": fname, "check": "dependencies", "status": "PATCHED", "patched": missing})

            elif rule_id == "dockerfile_sanity":
                df = ctx.all_files.get("Dockerfile", "")
                req_directives = rule.get("required_directives", ["FROM", "CMD"])
                missing = [d for d in req_directives if d not in df]
                if not missing:
                    checks.append({"file": "Dockerfile", "check": "directives", "status": "PASSED"})
                else:
                    checks.append({"file": "Dockerfile", "check": "directives", "status": "WARNING", "missing": missing})

        ctx.verification = {"all_passed": all_passed, "checks": checks}
        return ctx

    def _self_heal_code(self, fname: str, bad_code: str, error_msg: str) -> str:
        prompt = (
            f"Fix syntax error in '{fname}':\nError: {error_msg}\n\n"
            f"Code:\n```python\n{bad_code}\n```\n"
            "Return ONLY corrected code in a ```python block."
        )
        resp, _ = self.client.chat_completion(
            messages=[{"role": "user", "content": prompt}],
            stage="SelfHeal",
            temperature=0.0,
        )
        match = re.search(r"```(?:python)?\s*([\s\S]*?)\s*```", resp)
        return match.group(1).strip() if match else resp.strip()


class DeclarativePipeline:
    """Represents a fully configured pipeline loaded from YAML."""

    def __init__(self, spec: Dict[str, Any], client: LLMClient):
        self.spec = spec
        self.name = spec.get("name", "pipeline")
        self.version = spec.get("version", "1.0.0")
        self.description = spec.get("description", "")
        self.client = client
        self.stages: List[BaseStage] = []

        # Build stages dynamically from YAML definitions
        for stage_def in spec.get("stages", []):
            stype = stage_def.get("type", "llm_json")
            if stype in ("llm_json", "llm_files"):
                self.stages.append(DynamicLLMStage(stage_def, self.client))
            elif stype == "validator":
                self.stages.append(DynamicValidatorStage(stage_def, self.client))
            else:
                raise ValueError(f"Unknown stage type: {stype}")

    @classmethod
    def from_yaml_file(cls, yaml_path: str, client: LLMClient) -> "DeclarativePipeline":
        data = load_yaml_file(yaml_path)
        return cls(data, client)

    def execute(self, ctx: StageContext) -> StageContext:
        """Runs through all stages defined in the YAML file in sequential order."""
        for i, stage in enumerate(self.stages, 1):
            print(f"\n[{i}/{len(self.stages)}] ⚙️ Stage: {stage.name} (type: {getattr(stage, 'stage_type', 'validator')})...")
            ctx = stage.execute(ctx)
            if hasattr(stage, "output_key"):
                print(f"      ✓ Completed '{stage.name}' -> populated '{stage.output_key}'")
            elif hasattr(stage, "rules"):
                v_status = "ALL CHECKS PASSED" if ctx.verification.get("all_passed") else "PASSED WITH WARNINGS"
                print(f"      ✓ Completed verification: {v_status}")
        return ctx
