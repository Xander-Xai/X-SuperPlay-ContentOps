#!/usr/bin/env python3
"""Unified graphic image generation CLI with 3-tier fallback & experiment ledger.

Default fallback chain (2026-12-23):
    codex (subscription) -> minimax (M Plan included-only) -> html (Playwright light Swiss)

Examples:
    python scripts/graphic_image.py health
    python scripts/graphic_image.py strategies
    python scripts/graphic_image.py generate --platform zhihu --kind cover --prompt "..." --title "..." --out cover.png
    python scripts/graphic_image.py record-outcome --strategy dark-editorial-v1 --status TRIED_REJECTED --reason "Too dark"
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
from contentops.graphic import image_router  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    console_io.configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("health", help="Probe Codex, MiniMax, and local Chromium availability (no billing call)")
    sub.add_parser("strategies", help="List configured strategies and experiment statuses")

    p_gen = sub.add_parser("generate", help="Generate one graphic image via the ordered fallback chain")
    p_gen.add_argument("--platform", required=True, help="wechat_article / zhihu / csdn / juejin / toutiao / weibo / x")
    p_gen.add_argument("--kind", required=True, choices=("cover", "cover_art", "illustration", "scene", "diagram", "table", "code_card"))
    p_gen.add_argument("--prompt", required=True, help="Visual generation brief")
    p_gen.add_argument("--title", default="", help="Exact headline text for HTML fallback/overlay")
    p_gen.add_argument("--subtitle", default="", help="Subtitle text for HTML fallback")
    p_gen.add_argument("--kicker", default="", help="Small eyebrow tag for HTML fallback")
    p_gen.add_argument("--out", required=True, help="Output PNG path")
    p_gen.add_argument("--mode", choices=("auto", "pure-ai", "html"), default="auto")
    p_gen.add_argument("--order", default="", help="Optional comma-separated provider override, e.g. codex,minimax,html")
    p_gen.add_argument("--strategy", default="", help="Optional explicit strategy_id")
    p_gen.add_argument("--allow-rejected", action="store_true", help="Allow a strategy marked TRIED_REJECTED")

    p_rec = sub.add_parser("record-outcome", help="Update a strategy's experiment status in image-strategies.yaml")
    p_rec.add_argument("--strategy", required=True)
    p_rec.add_argument("--status", required=True, choices=image_router.VALID_STATUSES)
    p_rec.add_argument("--reason", required=True)

    args = parser.parse_args(argv)
    if args.command == "health":
        console_io.emit_json(image_router.provider_health(), indent=2)
        return 0
    if args.command == "strategies":
        cfg = image_router.load_strategy_config()
        console_io.emit_json({
            "default_provider_order": cfg.get("default_provider_order"),
            "strategies": cfg.get("strategies"),
            "skills": cfg.get("skills"),
        }, indent=2)
        return 0
    if args.command == "record-outcome":
        updated = image_router.record_experiment_outcome(
            args.strategy, status=args.status, reason=args.reason,
        )
        console_io.emit_json({"ok": True, "updated": updated}, indent=2)
        return 0

    order = [x.strip() for x in args.order.split(",") if x.strip()] if args.order else None
    receipt = image_router.generate_graphic_image(
        platform=args.platform,
        asset_kind=args.kind,
        prompt=args.prompt,
        title=args.title,
        subtitle=args.subtitle,
        kicker=args.kicker,
        out_path=args.out,
        mode=args.mode,
        provider_order=order,
        strategy_id=args.strategy or None,
        allow_rejected=args.allow_rejected,
    )
    console_io.emit_json(receipt, indent=2)
    return 0 if receipt.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
