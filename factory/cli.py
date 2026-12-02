"""CLI for the seed-level Agent Factory."""

from __future__ import annotations

import argparse
import json
import sys

from factory.config import FactorySettings
from factory.contracts.workflow import load_workflow


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="agent-factory",
        description="Seed-level Agent Factory CLI",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("info", help="Print resolved factory settings")

    wf_parser = sub.add_parser("validate-workflow", help="Validate a workflow YAML file")
    wf_parser.add_argument(
        "path",
        nargs="?",
        default="workflows/seed-v1.yaml",
        help="Path to workflow YAML (default: workflows/seed-v1.yaml)",
    )

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == "info":
        settings = FactorySettings.from_env()
        print(json.dumps(settings.model_dump(), indent=2))
        return

    if args.command == "validate-workflow":
        wf = load_workflow(args.path)
        print(
            f"Valid workflow '{wf.name}' (version={wf.version}, steps={len(wf.steps)}): "
            + " -> ".join(wf.step_names())
        )
        return


if __name__ == "__main__":
    main()
