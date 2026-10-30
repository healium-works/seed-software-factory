"""
Verifier Stage: Performs deterministic static analysis, Python AST validation, and self-healing.
"""
import ast
import json
from typing import Dict, Any, List
from stages.base import BaseStage, StageContext
from stages.architect import extract_json


class VerifierStage(BaseStage):
    def __init__(self, client):
        super().__init__("Verifier", client)

    def execute(self, ctx: StageContext) -> StageContext:
        checks: List[Dict[str, Any]] = []
        has_error = False

        # 1. Verify Python files with AST parser
        for fname, content in ctx.all_files.items():
            if fname.endswith(".py"):
                try:
                    ast.parse(content, filename=fname)
                    checks.append({"file": fname, "check": "python_ast_syntax", "status": "PASSED"})
                except SyntaxError as e:
                    has_error = True
                    checks.append({
                        "file": fname,
                        "check": "python_ast_syntax",
                        "status": "FAILED",
                        "error": f"Line {e.lineno}: {e.msg}",
                    })
                    # Attempt self-healing
                    content = self._self_heal_python(fname, content, str(e))
                    ctx.code_files[fname] = content
                    ctx.all_files[fname] = content

        # 2. Verify requirements.txt
        reqs = ctx.all_files.get("requirements.txt", "")
        if "fastapi" in reqs.lower() and "uvicorn" in reqs.lower():
            checks.append({"file": "requirements.txt", "check": "core_dependencies", "status": "PASSED"})
        else:
            # Patch requirements
            ctx.code_files["requirements.txt"] = reqs + "\nfastapi>=0.110.0\nuvicorn[standard]>=0.28.0\n"
            ctx.all_files["requirements.txt"] = ctx.code_files["requirements.txt"]
            checks.append({"file": "requirements.txt", "check": "core_dependencies", "status": "PATCHED"})

        # 3. Verify Dockerfile
        df = ctx.all_files.get("Dockerfile", "")
        if "FROM" in df and "CMD" in df:
            checks.append({"file": "Dockerfile", "check": "docker_directives", "status": "PASSED"})
        else:
            checks.append({"file": "Dockerfile", "check": "docker_directives", "status": "WARNING", "note": "Missing FROM or CMD"})

        # 4. Verify static/index.html
        html = ctx.all_files.get("static/index.html", "")
        if "<html" in html.lower() and "<body" in html.lower():
            checks.append({"file": "static/index.html", "check": "html_structure", "status": "PASSED"})
        else:
            checks.append({"file": "static/index.html", "check": "html_structure", "status": "WARNING"})

        ctx.verification = {
            "all_passed": not has_error,
            "checks": checks,
        }
        return ctx

    def _self_heal_python(self, fname: str, bad_code: str, error_msg: str) -> str:
        """Invokes LLM to repair syntax error."""
        prompt = (
            f"The Python file '{fname}' failed AST syntax validation with error:\n{error_msg}\n\n"
            f"Code:\n```python\n{bad_code}\n```\n\n"
            "Please fix the syntax error and return ONLY the corrected Python code inside a ```python ``` block."
        )
        resp, _ = self.client.chat_completion(
            messages=[{"role": "user", "content": prompt}],
            stage="SelfHeal",
            temperature=0.0,
        )
        # Extract code from code block if present
        import re
        m = re.search(r"```(?:python)?\s*([\s\S]*?)\s*```", resp)
        return m.group(1).strip() if m else resp.strip()
