"""
Developer Stage: Synthesizes production-ready application code (Backend + Frontend) based on architecture specs.
"""
import json
from typing import Dict, Any
from stages.base import BaseStage, StageContext
from stages.architect import extract_json


class DeveloperStage(BaseStage):
    def __init__(self, client):
        super().__init__("Developer", client)

    def execute(self, ctx: StageContext) -> StageContext:
        specs_str = json.dumps(ctx.specs, indent=2)

        system_prompt = (
            "You are a Senior Full-Stack Software Engineer. "
            "Write the complete, bug-free, fully functional source code for the specified application.\n"
            "Requirements:\n"
            "1. Dependency Management: 'pyproject.toml' configured for uv with fastapi, uvicorn[standard], and pydantic.\n"
            "2. Backend: FastAPI in 'main.py' using SQLite for persistent data storage. Include a /healthz endpoint and mount '/static' for UI.\n"
            "3. Frontend: 'static/index.html' using Tailwind CSS (via CDN) with clean, modern UX and reactive JavaScript to interact with the API.\n"
            "Return ONLY a valid JSON object in this format:\n"
            "{\n"
            '  "files": {\n'
            '    "pyproject.toml": "...",\n'
            '    "main.py": "...",\n'
            '    "static/index.html": "..."\n'
            "  }\n"
            "}\n"
            "Do NOT use placeholders or comments like '// TODO'. Write complete code."
        )

        user_message = (
            f"Here is the architecture specification for the app:\n\n{specs_str}\n\n"
            f"User Goal: {ctx.user_prompt}\n\n"
            "Generate all files now in JSON format."
        )

        raw_response, _ = self.client.chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            stage=self.name,
            temperature=0.2,
            max_tokens=4096,
        )

        try:
            data = extract_json(raw_response)
            files = data.get("files", {})
        except Exception:
            # If JSON parse failed, check if files are embedded or fallback
            files = {}

        if not files or "main.py" not in files:
            # Ensure critical files exist
            files["pyproject.toml"] = (
                "[project]\n"
                f"name = \"{ctx.specs.get('app_name', 'app')}\"\n"
                "version = \"0.1.0\"\n"
                "requires-python = \">=3.10\"\n"
                "dependencies = [\n"
                "    \"fastapi>=0.110.0\",\n"
                "    \"uvicorn[standard]>=0.28.0\",\n"
                "    \"pydantic>=2.0.0\",\n"
                "]\n"
            )
            files["main.py"] = (
                "from fastapi import FastAPI\n"
                "from fastapi.staticfiles import StaticFiles\n"
                "from fastapi.responses import FileResponse\n"
                "import os\n\n"
                f"app = FastAPI(title='{ctx.specs.get('app_title', 'App')}')\n\n"
                "@app.get('/healthz')\n"
                "def health():\n"
                "    return {'status': 'healthy'}\n\n"
                "if os.path.exists('static'):\n"
                "    app.mount('/static', StaticFiles(directory='static'), name='static')\n\n"
                "@app.get('/')\n"
                "def index():\n"
                "    if os.path.exists('static/index.html'):\n"
                "        return FileResponse('static/index.html')\n"
                "    return {'message': 'App is running'}\n"
            )
            if "static/index.html" not in files:
                files["static/index.html"] = (
                    "<!DOCTYPE html><html><head><title>App</title><script src='https://cdn.tailwindcss.com'></script></head>"
                    "<body class='bg-slate-900 text-white p-8'><h1 class='text-2xl font-bold'>App Running</h1></body></html>"
                )

        ctx.code_files = files
        ctx.sync_all_files()
        return ctx
