#!/usr/bin/env python3
"""Create a local acceptance packet for review of an existing MP4."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from contentops.media.multimodal_packet import build_multimodal_packet  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--out-dir", "--output-dir", type=Path, required=True, help="new or empty packet directory")
    parser.add_argument("--storyboard", type=Path)
    parser.add_argument("--captions", type=Path, help="SRT or ASS sidecar for the rendered video")
    parser.add_argument("--platforms", nargs="+", help="HUD platform keys, separated by spaces or commas")
    args = parser.parse_args()
    platforms = None if args.platforms is None else [
        key.strip() for group in args.platforms for key in group.split(",")]
    try:
        build_multimodal_packet(args.video, args.out_dir, storyboard=args.storyboard,
                                captions=args.captions, platforms=platforms)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"could not build multimodal packet: {exc}\n")
    print(args.out_dir / "packet.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
