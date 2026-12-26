#!/usr/bin/env python3
"""Inspect the operator BGM library without downloading or copying anything.

The catalog is ``config/media/bgm-library.json``. Downloaded audio and each
track's ``<id>.rights.json`` record live under ``assert/bgm/`` by default or
under ``CONTENTOPS_BGM_LIBRARY`` when that variable is set.

Usage::

    python scripts/bgm_library.py status
    python scripts/bgm_library.py status --json
    python scripts/bgm_library.py status --library-dir D:/Data/bgm

Exit codes: 0 report written (including NO_USABLE_TRACK), 1 manifest error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.media import bgm_library as library  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("status",))
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--library-dir", default=None,
                        help="override the library root directory")
    parser.add_argument("--manifest", default=None,
                        help="override config/media/bgm-library.json")
    args = parser.parse_args(argv)

    manifest = (Path(args.manifest).expanduser().resolve() if args.manifest
                else ROOT / "config" / "media" / "bgm-library.json")
    try:
        catalog = library.load_library(manifest)
    except library.BgmLibraryError as exc:
        print(json.dumps({"state": "BLOCKED", "code": exc.code,
                          "reason": exc.detail}, ensure_ascii=False, indent=2))
        return 1
    root = (Path(args.library_dir).expanduser().resolve() if args.library_dir
            else library.resolve_library_root(catalog, ROOT))
    resolved = library.resolve_library(catalog, ROOT, library_root=root)
    if args.json:
        print(json.dumps(resolved, ensure_ascii=False, indent=2))
        return 0

    print(f"BGM library: {root} ({'present' if resolved['root_exists'] else 'missing'})")
    print(f"State: {resolved['state']} ({resolved['usable_count']}/{resolved['total_count']} usable)")
    for row in resolved["tracks"]:
        suffix = f" [{row['file_name']}]" if row.get("file_name") else ""
        print(f"  {row['state']:15} {row['id']} — {row['title']}{suffix}")
        for problem in row.get("problems") or []:
            print(f"      - {problem}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
