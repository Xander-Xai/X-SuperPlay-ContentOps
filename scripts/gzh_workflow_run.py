#!/usr/bin/env python3
"""Compatibility entry for trusted GZH runtime verification."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import console_io
from gzh_runtime import BLOCKED, BLOCKED_EXIT, ROOT, status


def main(argv: list[str] | None = None) -> int:
    console_io.configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", type=Path, help="installed GZH workflow root")
    parser.add_argument("--output", type=Path, help="write a status JSON receipt")
    for option in ("--python", "--article", "--content-env", "--wechat-env"):
        parser.add_argument(option, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    result = status(args.workflow, repo_root=ROOT)
    result.update(
        compatibility_entry=True,
        execution_authorized=False,
        production_ready=False,
        publish_authorized=False,
        delivery_entry="scripts/gzh_deliver.py",
        diagnostic_entry="scripts/gzh_runtime.py status",
    )
    raw = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(raw, encoding="utf-8")
    console_io.emit_json(result, indent=2)
    return BLOCKED_EXIT if result["state"] == BLOCKED else 0


if __name__ == "__main__":
    raise SystemExit(main())
