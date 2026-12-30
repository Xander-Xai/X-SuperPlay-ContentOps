#!/usr/bin/env python3
"""Read-only CLI summarizing external teardown patterns vs internal experiment outcomes."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import editorial_ops as ops  # noqa: E402
from contentops.workflow import replication_loop as loop  # noqa: E402


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_sum = sub.add_parser("summary", help="Summarize external outlier patterns and linked internal experiments")
    p_sum.add_argument("--data-dir", type=Path, default=ops.DEFAULT)
    p_sum.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    try:
        report = loop.build_loop_summary(args.data_dir)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(
                f"LOOP_SUMMARY: external_outliers={report['external_outliers_count']}, "
                f"linked_experiments={report['linked_experiments_count']}, "
                f"reviewed={report['reviewed_experiments_count']}, "
                f"untested_outliers={len(report['untested_outlier_patterns'])}"
            )
        return 0
    except (ValueError, OSError, KeyError) as exc:
        print(
            json.dumps(
                {"status": "BLOCKED", "error": str(exc), "production_ready": False},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
