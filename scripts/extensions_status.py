#!/usr/bin/env python3
"""Read-only stdout CLI listing all 7 Phase 2 default-OFF extensions (OSS-P2, #525).

Usage:
    python scripts/extensions_status.py
    python scripts/extensions_status.py --json

Zero network calls, zero credential reads, zero file writes.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
_SRC_DIR = str(ROOT / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from contentops.extensions import policy  # noqa: E402

SCHEMA = "contentops.phase2-extensions-status/v1"


def build_status() -> dict[str, object]:
    """Return read-only status metadata for all registered Phase 2 extensions."""
    descriptors = policy.list_extensions()
    return {
        "schema": SCHEMA,
        "read_only": True,
        "network_called": False,
        "total": len(descriptors),
        "extensions": [desc.to_dict() for desc in descriptors],
    }


def format_status(status: dict[str, object]) -> str:
    """Format Phase 2 extension status as plain text."""
    lines = [
        f"Phase 2 extensions (read_only={status['read_only']}, total={status['total']}):",
    ]
    for ext in status["extensions"]:  # type: ignore[index]
        lines.append(
            f"- {ext['extension_id']} (default_enabled={ext['default_enabled']})"
        )
        lines.append(f"  risk: {ext['risk_summary']}")
        lines.append(f"  license: {ext['license_boundary']}")
        for step in ext["rollback_steps"]:
            lines.append(f"  rollback: {step}")
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="List Phase 2 default-OFF extension interfaces (read-only stdout)."
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit JSON instead of formatted text.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    status = build_status()
    if args.as_json:
        print(json.dumps(status, ensure_ascii=False, indent=2))
    else:
        print(format_status(status))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
