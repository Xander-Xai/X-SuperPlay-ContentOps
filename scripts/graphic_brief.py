#!/usr/bin/env python3
"""Build a DNA-bound delivery brief (``contentops.graphic-delivery-brief/v1``).

Two modes:
  * from an account + topic/pillar (all graphic platforms);
  * ``--from-upstream <project>`` projecting the router/graphic package of an
    upstream project, with an ``upstream`` digest binding.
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--platform", default="", help="Graphic platform id (wechat_article, zhihu, juejin, toutiao, csdn, weibo)")
    parser.add_argument("--account", default="", help="Account DNA slug")
    parser.add_argument("--topic", default="", help="Explicit topic or hotspot requested by the operator")
    parser.add_argument("--pillar", default="", help="Account content pillar (defaults to account DNA's first pillar)")
    parser.add_argument("--title", default="", help="Article title (defaults to topic / upstream title)")
    parser.add_argument("--digest", default="", help="Article summary")
    parser.add_argument("--cover-hook", default="", help="Short cover conflict hook")
    parser.add_argument("--cover-subtitle", default="", help="1-line cover sub-hook")
    parser.add_argument("--cover-art", default="", help="Project-relative PNG for cover art")
    parser.add_argument("--highlight", action="append", default=[], help="Up to 3 key takeaways")
    parser.add_argument("--from-upstream", default="", help="Upstream project directory to project")
    parser.add_argument("--content-id", default="", help="Weibo content id")
    parser.add_argument("--lead", default="", help="Weibo lead (导语)")
    parser.add_argument("--feed-post", default="", help="Weibo companion feed post")
    parser.add_argument("--cover", default="", help="Explicit cover path for Weibo briefs")
    parser.add_argument("--image", action="append", default=[], help="Inline image path[|alt] (Weibo)")
    parser.add_argument("--red-team", action="append", default=[], help="Weibo red-team note")
    parser.add_argument("--out", required=True, help="Output brief.json path")
    args = parser.parse_args(argv)
    console_io.configure_stdio()

    try:
        if args.from_upstream:
            brief = graphic_brief.project_from_upstream(
                args.from_upstream,
                platform=args.platform or None,
                account_slug=args.account or None,
                pillar=args.pillar or None,
                title=args.title or None,
                digest=args.digest or None,
                root=ROOT,
            )
            platform = str(brief.get("platform") or args.platform)
        else:
            if not args.platform:
                raise graphic_brief.BriefBuildError("BLOCKED: --platform 必填（或使用 --from-upstream）")
            if not args.account:
                raise graphic_brief.BriefBuildError("BLOCKED: --account 必填（或使用 --from-upstream）")
            platform = args.platform
            extra: dict[str, Any] = {}
            if platform == "weibo" or args.content_id or args.lead or args.feed_post or args.cover or args.image or args.red_team:
                if args.content_id:
                    extra["content_id"] = args.content_id
                if args.lead:
                    extra["lead"] = args.lead
                if args.feed_post:
                    extra["feed_post"] = args.feed_post
                if args.cover:
                    extra["cover"] = args.cover
                if args.image:
                    images = []
                    for raw in args.image:
                        path, _, alt = raw.partition("|")
                        images.append({"path": path.strip(), "alt": alt.strip()})
                    extra["images"] = images
                if args.red_team:
                    extra["red_team"] = list(args.red_team)
            brief = graphic_brief.build_delivery_brief(
                platform=platform,
                account_slug=args.account,
                topic=args.topic,
                pillar=args.pillar,
                title=args.title,
                digest=args.digest,
                cover_hook=args.cover_hook,
                cover_subtitle=args.cover_subtitle,
                cover_art=args.cover_art,
                highlights=args.highlight[:3],
                extra=extra,
                root=ROOT,
            )
        validation = graphic_brief.validate_delivery_brief(
            brief, platform, project_dir=Path(args.out).expanduser().resolve().parent,
            root=ROOT, check_writing_context=False, preparation_only=True)
        if not validation.ok:
            raise graphic_brief.BriefBuildError("BLOCKED: " + "; ".join(validation.blockers))
    except graphic_brief.BriefBuildError as exc:
        console_io.emit_text(str(exc), sys.stderr)
        return 2

    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    console_io.emit_json({
        "ok": True,
        "out": str(out_path),
        "platform": platform,
        "account_slug": brief.get("account_slug"),
        "pillar": brief.get("pillar"),
        "schema": brief.get("schema"),
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
