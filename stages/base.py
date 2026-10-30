"""
Base definitions and shared context for the Agent Factory pipeline stages.
"""
from typing import Dict, Any, Optional
from llm.client import LLMClient


class StageContext:
    def __init__(self, user_prompt: str, output_dir: str):
        self.user_prompt: str = user_prompt
        self.output_dir: str = output_dir
        self.specs: Dict[str, Any] = {}
        self.code_files: Dict[str, str] = {}
        self.infra_files: Dict[str, str] = {}
        self.all_files: Dict[str, str] = {}
        self.verification: Dict[str, Any] = {}
        self.metadata: Dict[str, Any] = {}

    def sync_all_files(self):
        """Combine code and infra files into all_files dictionary."""
        self.all_files = {**self.code_files, **self.infra_files}


class BaseStage:
    def __init__(self, name: str, client: LLMClient):
        self.name = name
        self.client = client

    def execute(self, ctx: StageContext) -> StageContext:
        raise NotImplementedError
