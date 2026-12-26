#!/usr/bin/env python3
"""Bind a user-given topic to an Account DNA and emit a governed brief.json.

Prevents free-styling by locking the target account's promise, core audience,
selected pillar, and forbidden constraints into ``brief.json`` before writing.

Kept as a backward-compatible WeChat wrapper over
:mod:`contentops.platforms.graphic_brief`; new callers can use
``scripts/graphic_brief.py`` for every graphic platform.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms import graphic_brief  # noqa: E402
import console_io  # noqa: E402


def build_brief(
    *,
    account_slug: str,
    topic: str,
    pillar: str,
    title: str = "",
    digest: str = "",
    cover_hook: str = "",
    cover_subtitle: str = "",
    cover_art: str = "",
    highlights: list[str] | None = None,
) -> dict[str, Any]:
    try:
        return graphic_brief.build_delivery_brief(
            platform="wechat_article",
            account_slug=account_slug,
            topic=topic,
            pillar=pillar,
            title=title,
            digest=digest,
            cover_hook=cover_hook,
            cover_subtitle=cover_subtitle,
            cover_art=cover_art,
            highlights=highlights,
            schema=graphic_brief.GZH_BRIEF_SCHEMA,
            root=ROOT,
        )
    except graphic_brief.BriefBuildError as exc:
        raise SystemExit(str(exc)) from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--account", default="x-superplay-future-intelligence")
    parser.add_argument("--topic", required=True, help="Explicit topic or hotspot requested by the operator")
    parser.add_argument("--pillar", default="", help="Account content pillar (defaults to account DNA's first pillar)")
    parser.add_argument("--title", default="", help="Article title (defaults to topic)")
    parser.add_argument("--digest", default="", help="Article summary (<=120 chars)")
    parser.add_argument("--cover-hook", default="", help="Short 4-8 char cover conflict hook (distinct from title)")
    parser.add_argument("--cover-subtitle", default="", help="1-line cover sub-hook")
    parser.add_argument("--cover-art", default="", help="Project-relative PNG for multiply-blended cover art")
    parser.add_argument("--highlight", action="append", default=[], help="Up to 3 key takeaways")
    parser.add_argument("--out", required=True, help="Output brief.json path")
    args = parser.parse_args(argv)
    console_io.configure_stdio()

    brief = build_brief(
        account_slug=args.account,
        topic=args.topic,
        pillar=args.pillar,
        title=args.title,
        digest=args.digest,
        cover_hook=args.cover_hook,
        cover_subtitle=args.cover_subtitle,
        cover_art=args.cover_art,
        highlights=args.highlight[:3],
    )
    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    console_io.emit_json({"ok": True, "out": str(out_path), "account_slug": args.account, "pillar": brief["pillar"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
