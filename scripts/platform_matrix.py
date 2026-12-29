#!/usr/bin/env python3
"""Read-only unified platform capability, limit, risk and evidence matrix CLI.

Prints to stdout only: no network, no credential reads, no filesystem writes.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.platforms import unified_matrix  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of a table")
    parser.add_argument("--track", choices=("all", "graphic", "video"), default="all")
    parser.add_argument("--platform", help="Filter by row_id or platform_id")
    parser.add_argument(
        "--account",
        help="Evaluate account allowlist/binding blockers for one account slug (does not filter rows)",
    )
    parser.add_argument("--grant-scope", help="Grant scope, e.g. draft_only")
    args = parser.parse_args(argv)

    matrix = unified_matrix.build_unified_matrix(
        repo_root=ROOT,
        account=args.account,
        grant_scope=args.grant_scope,
    )
    track_filter = {"all": None, "graphic": "GRAPHIC_TEXT", "video": "VIDEO"}[args.track]
    if track_filter:
        matrix["excluded"] = [
            e for e in matrix["excluded"] if e.get("track") == track_filter
        ]
    if track_filter or args.platform:
        matrix["rows"] = [
            r for r in matrix["rows"]
            if (track_filter is None or r["track"] == track_filter)
            and (args.platform is None or args.platform in (r["row_id"], r["platform_id"]))
        ]
    matrix["summary"] = unified_matrix._summarize(matrix["rows"], matrix["excluded"])

    if args.json:
        print(json.dumps(matrix, ensure_ascii=False, indent=2))
    else:
        print(unified_matrix.format_table(matrix))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
