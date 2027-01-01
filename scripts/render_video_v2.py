#!/usr/bin/env python3
"""CLI entry for the unified HyperFrames v2 master video producer (ADR-031).

Renders a project's episode through ``contentops.workflow.video_production``:
pre-release human gates (precopy research, copy review, creator grill where
required, production-intent), a work/ staging candidate that passes the
master-chain QC, one transaction-locked promotion into ``final/``, canonical
``qc_video`` + native visual QC and a pending named human-review package.
Never calls ``remotion render`` and never touches Easel.

Usage:
  python scripts/render_video_v2.py --project <dir> [--slug <slug>]
      [--narration-audio <mp3|wav>] [--assets-dir <dir>] [--bgm <audio>]
      [--workers 2] [--quality draft|looks|delivery]
      [--preview | --demo-tts] [--reviewer <name>]

Without ``--preview`` the formal path runs every pre-release gate and lands a
canonical-QC'd, review-pending MP4 in ``final/``. ``--preview`` writes only
``work/v2-preview/<slug>.mp4`` and ``receipts/compose-v2-preview.json`` and
never touches ``final/``. ``--demo-tts`` is kept as a compatibility alias for
preview semantics (non-interactive smoke; runner output is recorded redacted in
``receipts/render-v2-cli.json``).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _item in (ROOT / "src", ROOT / "scripts"):
    if str(_item) not in sys.path:
        sys.path.insert(0, str(_item))

from contentops.workflow import video_production  # noqa: E402

SCHEMA = "contentops.render-video-v2-cli/v1"


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Render a project MP4 through the HyperFrames v2 master chain")
    parser.add_argument("--project", required=True)
    parser.add_argument("--slug", default=None)
    parser.add_argument("--narration-audio", default=None)
    parser.add_argument("--assets-dir", default=None)
    parser.add_argument("--bgm", default=None)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--quality", default="looks",
                        choices=["draft", "looks", "delivery"])
    parser.add_argument("--preview", action="store_true",
                        help="diagnostic preview: output only under work/v2-preview/; "
                             "final/ is never written")
    parser.add_argument("--demo-tts", action="store_true",
                        help="compatibility alias for --preview (non-interactive "
                             "offline smoke); never writes final/")
    parser.add_argument("--reviewer", default=None,
                        help="name of the human reviewing this render")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    project = Path(args.project).resolve()
    preview_mode = bool(args.preview or args.demo_tts)
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    receipt = {
        "schema": SCHEMA,
        "started_at": started,
        "project": project.name,
        "slug": args.slug or project.name,
        "quality": args.quality,
        "workers": args.workers,
        "preview": preview_mode,
        "demo_tts": bool(args.demo_tts),
        "reviewer": args.reviewer,
        "production_ready": False,
        "publish_authorized": False,
        "easel_used": False,
        "ass_subtitle_burn_used": False,
    }
    try:
        result = video_production.produce_video_v2(
            project,
            mode="STRICT",
            slug=args.slug,
            narration_audio=(Path(args.narration_audio).resolve()
                             if args.narration_audio else None),
            assets_dir=Path(args.assets_dir) if args.assets_dir else None,
            bgm_audio=Path(args.bgm) if args.bgm else None,
            workers=args.workers,
            quality=args.quality,
            preview=preview_mode,
        )
        receipt.update({
            "state": "OK",
            "result": result,
            "finished_at": datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"),
        })
    except Exception as exc:  # noqa: BLE001 - CLI boundary reports and fails
        receipt.update({
            "state": "FAILED",
            "error": f"{type(exc).__name__}: {exc}",
            "finished_at": datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"),
        })
        video_production._atomic_json(
            project / "receipts" / "render-v2-cli.json", receipt)
        print(json.dumps(receipt, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    video_production._atomic_json(
        project / "receipts" / "render-v2-cli.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
