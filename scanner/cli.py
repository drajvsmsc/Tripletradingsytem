from __future__ import annotations

import argparse
import os
from typing import Optional

from scanner.agents.coordinator import Coordinator
from scanner.config import load_config
from scanner.logging import setup_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="scanner", description="Triple Screen Trading System scanner")
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="Run scan")
    run.add_argument("--config", default=None, help="Path to config.yaml")
    run.add_argument("--universe", default=None, help="Universe name (e.g., NIFTY500)")
    run.add_argument("--asof", default=None, help="As-of date YYYY-MM-DD")
    run.add_argument("--mode", default=None, help="Mode label (swing, position, etc)")

    validate = sub.add_parser("validate-config", help="Validate config and exit")
    validate.add_argument("--config", default=None, help="Path to config.yaml")

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 1

    config = load_config(args.config)
    setup_logging(config.get("app.log_level", "INFO"))

    if args.command == "validate-config":
        print(f"Config OK: {config.path}")
        return 0

    if args.mode:
        os.environ["SCANNER_MODE"] = args.mode
    coordinator = Coordinator(config)
    ctx = coordinator.run(universe=args.universe, asof=args.asof)
    outputs = ctx.get("outputs", {})
    if outputs:
        print("Outputs:")
        for key, value in outputs.items():
            print(f"- {key}: {value}")
    return 0
