#!/usr/bin/env python3
"""Evaluate objective rhythm signals on one video file.

Usage:
    python scripts/video_eval.py <video.mp4> [--account x-superplay-1024|future-intelligence]
        [--out <json path>] [--json]

Exit codes:
    0  all evaluated checks pass or are partial (warn)
    1  at least one hard check failed
    2  usage error, missing input file, unknown account, or ffmpeg/ffprobe unavailable
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from contentops.media import video_eval  # noqa: E402


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Measure objective rhythm signals on a local MP4 and emit a structured verdict.",
    )
    parser.add_argument("video", type=Path, help="local video file (MP4) to measure")
    parser.add_argument(
        "--account",
        default=None,
        help="account slug or short alias (x-superplay-1024, future-intelligence, ...)",
    )
    parser.add_argument("--out", type=Path, default=None, help="write the JSON result to this path")
    parser.add_argument("--json", action="store_true", help="print JSON instead of the markdown summary")
    parser.add_argument("--rubric", type=Path, default=None, help=argparse.SUPPRESS)
    return parser


def main(argv=None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    target = Path(args.video)
    if not target.is_file():
        print(f"error: video not found: {target}", file=sys.stderr)
        return 2
    try:
        result = video_eval.evaluate_video(
            target,
            account=args.account,
            rubric_path=args.rubric,
        )
    except video_eval.VideoEvalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.out is not None:
        try:
            output = Path(args.out)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(
                json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            print(f"error: could not write {args.out}: {exc}", file=sys.stderr)
            return 2

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(video_eval.render_markdown(result), end="")
    return video_eval.exit_code_for(result)


if __name__ == "__main__":
    raise SystemExit(main())
