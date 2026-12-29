#!/usr/bin/env python3
"""Read-only stdout CLI for redacted diagnostic bundles (OSS-05, #523).

Usage:
    python scripts/diagnostic_bundle.py
    python scripts/diagnostic_bundle.py --json
    python scripts/diagnostic_bundle.py --input <redacted-json> --strict --generated-at <iso>

Zero network calls, zero outbound webhooks, zero file writes.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
_SRC_DIR = str(ROOT / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from contentops.evidence.diagnostic_bundle import (  # noqa: E402
    build_diagnostic_bundle,
    format_bundle,
)

MAX_INPUT_BYTES = 10 * 1024 * 1024
ALLOWED_TOP_LEVEL_KEYS = frozenset(
    {
        "health_summary",
        "gate_summary",
        "receipt_summaries",
        "observations",
    }
)


def _load_redacted_input(path_str: str) -> dict[str, Any]:
    """Validate and load a regular, non-symlink JSON file (<= 10 MB)."""
    path = Path(path_str)
    try:
        st = os.lstat(path)
    except OSError as exc:
        raise ValueError("input file could not be inspected") from exc

    if stat.S_ISLNK(st.st_mode):
        raise ValueError("input file must not be a symlink")
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("input path must be a regular file")
    if st.st_size > MAX_INPUT_BYTES:
        raise ValueError("input file exceeds maximum allowed size (10 MB)")

    try:
        with path.open("rb") as fh:
            raw_bytes = fh.read(MAX_INPUT_BYTES + 1)
    except OSError as exc:
        raise ValueError("input file could not be read") from exc

    if len(raw_bytes) > MAX_INPUT_BYTES:
        raise ValueError("input file exceeds maximum allowed size (10 MB)")

    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("input file is not valid UTF-8 JSON") from exc

    if not isinstance(payload, dict):
        raise ValueError("input JSON root must be an object")

    unknown_count = sum(1 for k in payload.keys() if k not in ALLOWED_TOP_LEVEL_KEYS)
    if unknown_count:
        raise ValueError(f"input JSON contains {unknown_count} unknown top-level key(s)")

    return payload


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build a redacted, read-only diagnostic bundle (stdout only)."
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        help="Optional path to a regular JSON file with redacted diagnostic summaries.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Refuse inputs containing secret patterns, URL credentials, or host paths.",
    )
    parser.add_argument(
        "--generated-at",
        dest="generated_at",
        default=None,
        help="Optional ISO timestamp string recorded in the bundle envelope.",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit JSON instead of formatted text.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    payload: dict[str, Any] = {}
    try:
        if args.input_path is not None:
            payload = _load_redacted_input(args.input_path)

        bundle = build_diagnostic_bundle(
            health_summary=payload.get("health_summary"),
            gate_summary=payload.get("gate_summary"),
            receipt_summaries=payload.get("receipt_summaries"),
            observations=payload.get("observations"),
            strict=args.strict,
            generated_at=args.generated_at,
        )
    except ValueError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2

    if args.as_json:
        sys.stdout.write(
            json.dumps(bundle, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        )
    else:
        sys.stdout.write(format_bundle(bundle) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
