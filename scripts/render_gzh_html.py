#!/usr/bin/env python3
"""Render a project's reviewed mother copy into WeChat article HTML.

    python scripts/render_gzh_html.py projects/<slug> [--out assets/article/article-gzh.html]

Reads ``draft.md`` and ``graphic-input.json``; writes HTML that the pinned
``validate_gzh_html.py`` accepts with zero warnings. It does not publish, upload
an image, or approve copy. Run ``render_article.py`` afterwards to validate and
wrap the preview.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic import render  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    project = Path(args.project)
    if not project.is_absolute():
        project = ROOT / project
    try:
        target = render.render_project(project,
                                       Path(args.out) if args.out else None)
    except (OSError, ValueError, KeyError) as exc:
        print(f"BLOCKED: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 4
    print(json.dumps({
        "state": "HTML_RENDERED",
        "path": target.relative_to(project).as_posix(),
        "bytes": target.stat().st_size,
        "next": "python scripts/render_article.py <project> (validates + builds preview)",
        "production_ready": False,
        "publish_authorized": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
