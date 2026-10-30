#!/usr/bin/env python3
"""
CLI for Agent Factory: Build applications and cloud hosting infrastructure using open-source LLMs.
Supports Declarative YAML Pipelines (pipeline.yaml).
"""
import sys
import argparse
from config import FactoryConfig
from engine import FactoryEngine


def main():
    parser = argparse.ArgumentParser(
        description="Agent Factory - Synthesize fullstack apps and hosting infrastructure using open-source LLMs."
    )
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    build_parser = subparsers.add_parser("build", help="Build an application and its hosting infrastructure")
    build_parser.add_argument("prompt", type=str, help="Description of the application you want to build")
    build_parser.add_argument("--pipeline", "-l", type=str, default="pipeline.yaml", help="Path to declarative pipeline YAML")
    build_parser.add_argument("--name", "-n", type=str, default=None, help="Custom application directory name")
    build_parser.add_argument("--model", "-m", type=str, default=None, help="Model name (e.g. Qwen/Qwen2.5-Coder-32B-Instruct)")
    build_parser.add_argument("--endpoint", "-e", type=str, default=None, help="vLLM / OpenAI base URL (e.g. RunPod / GCP proxy)")
    build_parser.add_argument("--api-key", "-k", type=str, default=None, help="API key for authentication if required")
    build_parser.add_argument("--output-dir", "-o", type=str, default="generated_apps", help="Directory where app will be created")
    build_parser.add_argument("--mock", action="store_true", help="Run in mock/simulation mode (no active GPU endpoint required)")
    build_parser.add_argument("--price-in", type=float, default=0.20, help="Estimated price per 1M input tokens ($)")
    build_parser.add_argument("--price-out", type=float, default=0.60, help="Estimated price per 1M output tokens ($)")

    info_parser = subparsers.add_parser("info", help="Show current configuration and endpoints")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == "info":
        cfg = FactoryConfig()
        print("\n🔧 Agent Factory Configuration:")
        for k, v in cfg.to_dict().items():
            print(f"  {k:<20}: {v}")
        print()
        sys.exit(0)

    if args.command == "build":
        cfg = FactoryConfig(
            base_url=args.endpoint,
            api_key=args.api_key,
            model=args.model,
            output_dir=args.output_dir,
            mock_mode=args.mock,
            price_input_per_1m=args.price_in,
            price_output_per_1m=args.price_out,
        )

        engine = FactoryEngine(config=cfg, pipeline_path=args.pipeline)
        ctx = engine.run(user_prompt=args.prompt, custom_app_name=args.name)

        print("\n✨ Generation Complete! Next steps:")
        app_path = ctx.metadata.get("app_directory", "./generated_apps")
        print(f"  1. cd {app_path}")
        print("  2. Local Run:     uv pip install -r pyproject.toml && uv run uvicorn main:app --reload")
        print("  3. Docker Run:    docker compose up --build")
        print("  4. Cloud Run:     ./deploy-cloud-run.sh")
        print()


if __name__ == "__main__":
    main()
