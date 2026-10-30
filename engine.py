"""
Hybrid State Loop Engine: Orchestrates pipeline execution, state transitions, and file persistence.
Supports declarative YAML pipelines (pipeline.yaml) as well as programmatic stages.
"""
import os
import json
import time
from pathlib import Path
from typing import Dict, Any, Optional

from config import FactoryConfig
from llm.client import LLMClient
from llm.tracker import UsageTracker
from stages.base import StageContext
from stages.architect import ArchitectStage
from stages.developer import DeveloperStage
from stages.devops import DevOpsStage
from stages.verifier import VerifierStage
from pipeline_loader import DeclarativePipeline


class FactoryEngine:
    def __init__(self, config: Optional[FactoryConfig] = None, pipeline_path: Optional[str] = "pipeline.yaml"):
        self.config = config or FactoryConfig()
        self.pipeline_path = pipeline_path
        self.tracker = UsageTracker(
            price_input_per_1m=self.config.price_input_per_1m,
            price_output_per_1m=self.config.price_output_per_1m,
        )
        self.client = LLMClient(config=self.config, tracker=self.tracker)

    def run(self, user_prompt: str, custom_app_name: Optional[str] = None) -> StageContext:
        """
        Executes the Pipeline to synthesize an application and its hosting infrastructure.
        Uses pipeline.yaml if available, otherwise runs the default Python stages.
        """
        start_time = time.time()
        print(f"\n🚀 [Agent Factory] Starting synthesis for goal: '{user_prompt}'")
        print(f"📡 Endpoint: {self.config.base_url} | Model: {self.config.model} | Mock: {self.config.mock_mode}")

        ctx = StageContext(user_prompt=user_prompt, output_dir=self.config.output_dir)

        # Check for Declarative YAML Pipeline
        if self.pipeline_path and Path(self.pipeline_path).is_file():
            print(f"📄 Loaded Declarative Pipeline from: {self.pipeline_path}")
            pipeline = DeclarativePipeline.from_yaml_file(self.pipeline_path, self.client)
            ctx = pipeline.execute(ctx)
        else:
            # Fallback to Built-in Programmatic Stages
            print("⚙️ Executing built-in Python stages...")
            ctx = ArchitectStage(self.client).execute(ctx)
            ctx = DeveloperStage(self.client).execute(ctx)
            ctx = DevOpsStage(self.client).execute(ctx)
            ctx = VerifierStage(self.client).execute(ctx)

        app_name = custom_app_name or ctx.specs.get("app_name", "generated-app")

        # Persist files to disk
        target_dir = Path(self.config.output_dir) / app_name
        self._write_files_to_disk(target_dir, ctx.all_files)
        print(f"\n📦 App bundle successfully created at: {target_dir.resolve()}")

        # Record metadata
        ctx.metadata["duration_seconds"] = round(time.time() - start_time, 2)
        ctx.metadata["app_directory"] = str(target_dir.resolve())

        # Print Usage & Token Analytics Table
        print("\n📊 LLM Resource & Cost Analytics:")
        print(self.tracker.format_table())

        return ctx

    def _write_files_to_disk(self, target_dir: Path, files: Dict[str, str]):
        target_dir.mkdir(parents=True, exist_ok=True)
        for rel_path, content in files.items():
            file_path = target_dir / rel_path
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
            # Make .sh scripts executable
            if file_path.suffix == ".sh":
                os.chmod(file_path, 0o755)
