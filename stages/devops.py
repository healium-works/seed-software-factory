"""
DevOps Stage: Synthesizes production infrastructure, containerization with uv, and hosting scripts.
"""
import json
from typing import Dict, Any
from stages.base import BaseStage, StageContext
from stages.architect import extract_json


class DevOpsStage(BaseStage):
    def __init__(self, client):
        super().__init__("DevOps", client)

    def execute(self, ctx: StageContext) -> StageContext:
        app_name = ctx.specs.get("app_name", "app")
        app_title = ctx.specs.get("app_title", "Application")

        system_prompt = (
            "You are an expert Cloud DevOps & Site Reliability Engineer. "
            "Your task is to generate complete infrastructure, containerization using the ultra-fast uv runner, and deployment files for a full-stack Python FastAPI app.\n"
            "Requirements:\n"
            "1. 'Dockerfile': Python 3.11-slim with astral-sh/uv binary, fast uv pip install -r pyproject.toml, port 8000, HEALTHCHECK.\n"
            "2. 'docker-compose.yml': maps port 8000:8000, mounts ./data for persistent SQLite.\n"
            "3. '.dockerignore': ignores pycache, git, virtualenvs, local db, .uv.\n"
            "4. 'deploy-cloud-run.sh': executable bash script to build and deploy to Google Cloud Run with gcloud.\n"
            "5. 'README.md': clear documentation on how to run locally with `uv run`, via Docker Compose, and deploy to GCP Cloud Run.\n"
            "Return ONLY a valid JSON object in this format:\n"
            "{\n"
            '  "files": {\n'
            '    "Dockerfile": "...",\n'
            '    "docker-compose.yml": "...",\n'
            '    ".dockerignore": "...",\n'
            '    "deploy-cloud-run.sh": "...",\n'
            '    "README.md": "..."\n'
            "  }\n"
            "}"
        )

        user_message = (
            f"Generate deployment and infrastructure files for '{app_name}' ({app_title}).\n"
            f"Code files present: {list(ctx.code_files.keys())}\n"
            f"Specs: {json.dumps(ctx.specs)}"
        )

        raw_response, _ = self.client.chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            stage=self.name,
            temperature=0.1,
            max_tokens=4096,
        )

        try:
            data = extract_json(raw_response)
            files = data.get("files", {})
        except Exception:
            files = {}

        # Default fallback infra files if needed
        if "Dockerfile" not in files:
            files["Dockerfile"] = (
                "# Fast container build using astral-sh/uv\n"
                "FROM python:3.11-slim\n\n"
                "ENV PYTHONDONTWRITEBYTECODE=1 \\\n"
                "    PYTHONUNBUFFERED=1 \\\n"
                "    PORT=8000\n\n"
                "COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/\n\n"
                "WORKDIR /app\n"
                "RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*\n\n"
                "COPY pyproject.toml .\n"
                "RUN uv pip install --system --no-cache -r pyproject.toml\n\n"
                "COPY . .\n\n"
                "EXPOSE 8000\n\n"
                "HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \\\n"
                "  CMD curl -f http://localhost:8000/healthz || exit 1\n\n"
                "CMD [\"uvicorn\", \"main:app\", \"--host\", \"0.0.0.0\", \"--port\", \"8000\"]\n"
            )
        if "docker-compose.yml" not in files:
            files["docker-compose.yml"] = (
                "version: '3.8'\n"
                "services:\n"
                "  app:\n"
                "    build: .\n"
                f"    container_name: {app_name}\n"
                "    ports:\n"
                "      - \"8000:8000\"\n"
                "    volumes:\n"
                "      - ./data:/app/data\n"
                "    environment:\n"
                "      - DB_PATH=/app/data/app.db\n"
                "      - PORT=8000\n"
                "    restart: unless-stopped\n"
            )
        if ".dockerignore" not in files:
            files[".dockerignore"] = "__pycache__\n*.pyc\n*.pyo\n.git\n.env\n.venv\n.uv\ndata/\n"
        if "deploy-cloud-run.sh" not in files:
            files["deploy-cloud-run.sh"] = (
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n\n"
                f"SERVICE_NAME=\"{app_name}\"\n"
                "REGION=\"${GCP_REGION:-us-central1}\"\n"
                "PROJECT_ID=\"$(gcloud config get-value project)\"\n"
                "IMAGE=\"gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest\"\n\n"
                "echo \"==> Building container image with Google Cloud Build...\"\n"
                "gcloud builds submit --tag \"${IMAGE}\"\n\n"
                "echo \"==> Deploying service to Google Cloud Run...\"\n"
                "gcloud run deploy \"${SERVICE_NAME}\" \\\n"
                "  --image \"${IMAGE}\" \\\n"
                "  --platform managed \\\n"
                "  --region \"${REGION}\" \\\n"
                "  --allow-unauthenticated \\\n"
                "  --port 8000\n\n"
                "echo \"==> Deployed successfully! Check Cloud Run console for the public URL.\"\n"
            )

        ctx.infra_files = files
        ctx.sync_all_files()
        return ctx
