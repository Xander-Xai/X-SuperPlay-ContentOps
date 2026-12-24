#!/usr/bin/env python3
"""Collect daily chat expressions into per-account Few-Shot style samples.

Usage:
    python scripts/collect_style_sample.py add --account x-superplay-1024 --category openings --text "..."
    python scripts/collect_style_sample.py show --account x-superplay-1024
    python scripts/collect_style_sample.py prompt-block --account x-superplay-1024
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

import console_io  # noqa: E402
from contentops.workflow.style_samples import (  # noqa: E402
    CATEGORIES,
    TRACKS,
    StyleSampleError,
    add_sample,
    load_style_samples,
    render_prompt_block,
)


def main() -> int:
    console_io.configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="Append one real expression sample")
    p_add.add_argument("--account", required=True)
    p_add.add_argument("--category", required=True, choices=CATEGORIES)
    p_add.add_argument("--text", required=True)
    p_add.add_argument("--source", default="daily_chat")
    p_add.add_argument("--public", action="store_true",
                       help="Write to tracked config/accounts/style-samples/ instead of .local/")

    p_show = sub.add_parser("show", help="Show merged style samples as JSON")
    p_show.add_argument("--account", required=True)

    p_block = sub.add_parser("prompt-block", help="Render Few-Shot prompt injection block")
    p_block.add_argument("--account", required=True)
    p_block.add_argument("--max-per-category", type=int, default=6)
    p_block.add_argument("--track", choices=TRACKS, default="both",
                         help="Separate graphic (article) vs video (spoken narration) register")
    p_block.add_argument("--platform", default="",
                         help="For --track graphic, compose full prompt + platform adaptation + Few-Shot")
    p_block.add_argument("--project", default="",
                         help="For --track graphic, save the exact prompt-source fingerprint under the target project")

    args = parser.parse_args()
    try:
        if args.cmd == "add":
            target = add_sample(
                args.account,
                args.category,
                args.text,
                source_note=args.source,
                public=args.public,
                root=ROOT,
            )
            print(json.dumps({"ok": True, "account": args.account, "category": args.category,
                              "target": target.relative_to(ROOT).as_posix()},
                             ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "show":
            print(json.dumps(load_style_samples(args.account, root=ROOT),
                             ensure_ascii=False, indent=2))
            return 0
        if args.track == "graphic" and args.platform:
            from contentops.platforms import graphic_brief

            context = graphic_brief.render_writing_brief_context(
                args.account, args.platform, root=ROOT, max_per_category=args.max_per_category
            )
            if args.project:
                receipt = graphic_brief.record_writing_context(
                    args.project, args.account, args.platform, root=ROOT,
                )
                print(json.dumps({"writing_context": receipt}, ensure_ascii=False), file=sys.stderr)
            print(context)
            return 0
        if args.project:
            raise StyleSampleError("--project requires --track graphic and --platform")
        print(render_prompt_block(args.account, max_per_category=args.max_per_category, track=args.track, root=ROOT))
        return 0
    except StyleSampleError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    sys.exit(main())
