#!/usr/bin/env python3
"""Read-only CLI for the local operations & dual-draft-box view (OSS-04, #522).

Accepts an optional redacted JSON bundle and/or a local ``draft_attempts``
state directory, prints a normalized view to stdout, makes zero network calls,
reads no credentials, and writes no files.
"""

from __future__ import annotations

import argparse
import json
import stat
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms.dual_draft_view import (  # noqa: E402
    build_dual_draft_view,
    format_view,
)

MAX_BUNDLE_BYTES = 10 * 1024 * 1024
ALLOWED_BUNDLE_KEYS = frozenset(
    {
        "local_drafts",
        "attempt_records",
        "readbacks",
        "backfills",
        "cache_entries",
    }
)


def _load_bundle(path: Path) -> dict:
    try:
        if path.is_symlink():
            raise ValueError("input bundle must not be a symlink")
        st = path.lstat()
    except FileNotFoundError:
        raise ValueError("input bundle not found") from None
    except OSError:
        raise ValueError("input bundle cannot be accessed") from None

    if stat.S_ISLNK(st.st_mode):
        raise ValueError("input bundle must not be a symlink")
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("input bundle must be a regular file")
    if st.st_size > MAX_BUNDLE_BYTES:
        raise ValueError("input bundle exceeds 10 MB limit")

    try:
        with path.open("rb") as fh:
            raw = fh.read(MAX_BUNDLE_BYTES + 1)
    except OSError:
        raise ValueError("input bundle cannot be read") from None

    if len(raw) > MAX_BUNDLE_BYTES:
        raise ValueError("input bundle exceeds 10 MB limit")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("input bundle must be valid UTF-8") from None

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise ValueError("input bundle is not valid JSON") from None

    if not isinstance(data, dict):
        raise ValueError("input bundle must be a JSON object")

    unknown_keys = sorted(str(k) for k in set(data.keys()) - ALLOWED_BUNDLE_KEYS)
    if unknown_keys:
        raise ValueError(
            f"unknown top-level bundle key(s): {', '.join(unknown_keys)}"
        )

    for section in sorted(data.keys()):
        items = data[section]
        if not isinstance(items, list):
            raise ValueError(f"bundle section '{section}' must be a list")
        if any(not isinstance(item, dict) for item in items):
            raise ValueError(
                f"bundle section '{section}' entries must be JSON objects"
            )
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only local operations and dual-draft-box view."
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        help="Path to a redacted JSON bundle with local_drafts / attempt_records / readbacks / backfills / cache_entries.",
    )
    parser.add_argument(
        "--state-root",
        dest="state_root",
        help="Path to a draft_attempts state directory to scan read-only.",
    )
    parser.add_argument(
        "--account",
        help="Filter output rows to a single account slug (conflicts remain computed across all targets without leaking other accounts).",
    )
    parser.add_argument(
        "--as-of",
        dest="as_of",
        help="Optional ISO-8601 snapshot timestamp.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the view as JSON instead of a human-readable table.",
    )
    args = parser.parse_args(argv)

    bundle: dict = {}
    if args.input_path is not None:
        if not args.input_path.strip():
            print("error: input bundle path must not be blank", file=sys.stderr)
            return 2
        path = Path(args.input_path)
        try:
            bundle = _load_bundle(path)
        except ValueError as exc:
            print(f"error: failed to read input bundle: {exc}", file=sys.stderr)
            return 2

    try:
        view = build_dual_draft_view(
            local_drafts=bundle.get("local_drafts"),
            attempt_records=bundle.get("attempt_records"),
            readbacks=bundle.get("readbacks"),
            backfills=bundle.get("backfills"),
            cache_entries=bundle.get("cache_entries"),
            account=args.account,
            as_of=args.as_of,
            state_root=args.state_root,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(view, ensure_ascii=False, indent=2))
    else:
        print(format_view(view))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
