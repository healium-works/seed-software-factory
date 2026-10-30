"""
Architect Stage: Analyzes user requirements and designs app structure, data models, endpoints, and UI layout.
"""
import json
import re
from typing import Dict, Any
from stages.base import BaseStage, StageContext


def extract_json(raw: str) -> Dict[str, Any]:
    """Extract valid JSON from LLM output even if surrounded by markdown fences."""
    raw = raw.strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw)
    candidate = match.group(1) if match else raw
    try:
        return json.loads(candidate)
    except Exception:
        # Fallback: search for first { and last }
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start != -1 and end != -1:
            return json.loads(candidate[start : end + 1])
        raise


class ArchitectStage(BaseStage):
    def __init__(self, client):
        super().__init__("Architect", client)

    def execute(self, ctx: StageContext) -> StageContext:
        system_prompt = (
            "You are an expert Principal Software Architect. "
            "Your task is to take a user's product vision and produce a complete, production-ready specification.\n"
            "Return ONLY a valid JSON object with the following schema:\n"
            "{\n"
            '  "app_name": "kebab-case-name",\n'
            '  "app_title": "Human Readable Title",\n'
            '  "description": "Short summary",\n'
            '  "features": ["feature 1", "feature 2"],\n'
            '  "backend_stack": "FastAPI + SQLite",\n'
            '  "frontend_stack": "HTML5 + TailwindCSS + Reactive JS",\n'
            '  "data_models": [\n'
            '    {"name": "ModelName", "fields": ["field1", "field2"]}\n'
            "  ],\n"
            '  "endpoints": [\n'
            '    {"method": "GET|POST|PUT|DELETE", "path": "/api/...", "description": "..."}\n'
            "  ],\n"
            '  "hosting": {\n'
            '    "container_port": 8000,\n'
            '    "target": "GCP Cloud Run / Docker Compose"\n'
            "  }\n"
            "}"
        )

        user_message = f"Design a complete architecture specification for this application:\n\n{ctx.user_prompt}"

        raw_response, _ = self.client.chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            stage=self.name,
            temperature=0.1,
        )

        try:
            specs = extract_json(raw_response)
        except Exception as e:
            # Fallback structure if extraction fails
            specs = {
                "app_name": "custom-app",
                "app_title": "Custom Fullstack App",
                "description": ctx.user_prompt,
                "features": ["Core CRUD", "Interactive Web UI", "REST API"],
                "backend_stack": "FastAPI + SQLite",
                "frontend_stack": "HTML5 + TailwindCSS + Vanilla JS",
                "data_models": [{"name": "Item", "fields": ["id", "title", "content", "created_at"]}],
                "endpoints": [
                    {"method": "GET", "path": "/api/items", "description": "List items"},
                    {"method": "POST", "path": "/api/items", "description": "Create item"},
                    {"method": "GET", "path": "/healthz", "description": "Health check"},
                ],
                "hosting": {"container_port": 8000, "target": "Cloud Run / Docker"},
            }

        ctx.specs = specs
        return ctx
