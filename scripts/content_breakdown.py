"""Offline CLI for 3-tier content breakdown (Issue #524 / OSS-06).

Reads an optional local SRT file and prints the structured breakdown to stdout.
Never invokes online ASR, OCR, network calls, or paid APIs.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from contentops.media.content_breakdown import (  # noqa: E402
    build_content_breakdown,
    format_breakdown,
)

MAX_SRT_BYTES = 10 * 1024 * 1024


def _read_srt_file(path_str: str) -> str:
    path = Path(path_str)
    try:
        lstat_info = os.lstat(path)
    except FileNotFoundError as exc:
        raise ValueError("SRT input file was not found") from exc
    except OSError as exc:
        raise ValueError("SRT input path could not be accessed") from exc

    if stat.S_ISLNK(lstat_info.st_mode):
        raise ValueError("SRT input path must not be a symlink")
    if not stat.S_ISREG(lstat_info.st_mode):
        raise ValueError("SRT input path must be a regular file")
    if lstat_info.st_size > MAX_SRT_BYTES:
        raise ValueError("SRT input file exceeds the 10 MB size limit")

    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_SRT_BYTES + 1)
    except OSError as exc:
        raise ValueError("SRT input file could not be read") from exc

    if len(data) > MAX_SRT_BYTES:
        raise ValueError("SRT input file exceeds the 10 MB size limit")

    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("SRT input file must be valid UTF-8") from exc


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass

    parser = argparse.ArgumentParser(
        description="Build an offline 3-tier content breakdown from an optional SRT file."
    )
    parser.add_argument("--srt", default=None, help="Path to a local UTF-8 SRT file (<= 10 MB)")
    parser.add_argument("--source-id", default="unknown", help="Source identifier")
    parser.add_argument("--language", default="unknown", help="Language code or label")
    parser.add_argument("--duration-ms", type=int, default=None, help="Optional source duration in ms")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of formatted text")
    args = parser.parse_args(argv)

    try:
        srt_text = _read_srt_file(args.srt) if args.srt is not None else None
        breakdown = build_content_breakdown(
            source_id=args.source_id,
            language=args.language,
            duration_ms=args.duration_ms,
            subtitles=srt_text,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(breakdown, ensure_ascii=False, indent=2))
    else:
        print(format_breakdown(breakdown))
    return 0


if __name__ == "__main__":
    sys.exit(main())
