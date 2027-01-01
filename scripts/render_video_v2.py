#!/usr/bin/env python3
"""CLI entry for the HyperFrames v2 master render chain (ticket W2).

Renders a project's final MP4 through the single master chain: MiniMax
subscription TTS + ``asr-1.0`` word-level ASR + pinned HyperFrames 0.10.84
render. Never calls ``remotion render`` and never touches Easel.

Usage:
  python scripts/render_video_v2.py --project <dir> [--slug <slug>]
      [--narration-audio <mp3|wav>] [--assets-dir <dir>] [--bgm <audio>]
      [--workers 2] [--quality draft|looks|delivery]
      [--demo-tts --reviewer <name>]

Without ``--narration-audio`` the narration is synthesized once with the
MiniMax subscription TTS into ``work/narration-v2/narration.mp3``. ASR defaults
to the subscription ``asr-1.0`` word-level timestamps. ``--demo-tts`` keeps the
non-interactive subscription path and records the runner output (redacted)
into ``receipts/render-v2-cli.json``.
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

from contentops.workflow import video_v2_compose as vc  # noqa: E402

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
    parser.add_argument("--demo-tts", action="store_true",
                        help="explicit non-interactive subscription TTS run; "
                             "runner output is recorded redacted in the receipt")
    parser.add_argument("--reviewer", default=None,
                        help="name of the human reviewing this render")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    project = Path(args.project).resolve()
    subscription_calls = list(vc._subscription_calls)
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    receipt = {
        "schema": SCHEMA,
        "started_at": started,
        "project": project.name,
        "slug": args.slug or project.name,
        "quality": args.quality,
        "workers": args.workers,
        "demo_tts": bool(args.demo_tts),
        "reviewer": args.reviewer,
        "production_ready": False,
        "publish_authorized": False,
        "easel_used": False,
        "ass_subtitle_burn_used": False,
    }
    try:
        compose_receipt = vc.compose_project_v2(
            project,
            slug=args.slug,
            narration_audio=Path(args.narration_audio) if args.narration_audio else None,
            assets_dir=Path(args.assets_dir) if args.assets_dir else None,
            bgm_audio=Path(args.bgm) if args.bgm else None,
            workers=args.workers,
            quality=args.quality,
        )
        receipt.update({
            "state": "OK",
            "compose_receipt": compose_receipt,
            "subscription_calls": subscription_calls + list(vc._subscription_calls),
            "finished_at": datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"),
        })
    except Exception as exc:  # noqa: BLE001 - CLI boundary reports and fails
        receipt.update({
            "state": "FAILED",
            "error": f"{type(exc).__name__}: {exc}",
            "subscription_calls": subscription_calls + list(vc._subscription_calls),
            "finished_at": datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"),
        })
        vc._atomic_json(project / "receipts" / "render-v2-cli.json", receipt)
        print(json.dumps(receipt, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    vc._atomic_json(project / "receipts" / "render-v2-cli.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
