"""Offline CLI for 3-tier content breakdown (Issue #524 / OSS-06).

Reads an optional local SRT file and/or an optional local ASR segments JSON
file and prints the structured breakdown to stdout. Never invokes online ASR,
OCR, network calls, or paid APIs.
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
    segments_from_asr_local,
)

MAX_SRT_BYTES = 10 * 1024 * 1024
MAX_ASR_SEGMENTS_BYTES = 10 * 1024 * 1024


def _reject_non_finite_constant(token: str) -> None:
    raise ValueError(f"ASR segments input contains a non-finite JSON constant: {token}")


def _unique_object_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("ASR segments input contains duplicate JSON keys")
        result[key] = value
    return result


def _read_asr_segments_file(path_str: str) -> list[dict[str, object]]:
    """Read a regular, non-symlink, <= 10 MB JSON array of local ASR segments."""
    path = Path(path_str)
    try:
        lst = os.lstat(path)
    except OSError:
        raise ValueError("ASR segments input file is missing or unreadable") from None

    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode):
        raise ValueError("ASR segments input must be a regular non-symlink file")
    if lst.st_size > MAX_ASR_SEGMENTS_BYTES:
        raise ValueError("ASR segments input file exceeds the 10 MB size limit")

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(os.fspath(path), flags)
    except OSError:
        raise ValueError("ASR segments input file could not be opened safely") from None
    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode) or fst.st_size > MAX_ASR_SEGMENTS_BYTES:
            raise ValueError("ASR segments input file failed safety checks")
        if fst.st_ino != lst.st_ino or fst.st_dev != lst.st_dev:
            raise ValueError("ASR segments input file changed while opening")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_ASR_SEGMENTS_BYTES:
                raise ValueError("ASR segments input file exceeds the 10 MB size limit")
            chunks.append(chunk)
        raw_bytes = b"".join(chunks)
    except OSError:
        raise ValueError("ASR segments input file could not be read") from None
    finally:
        os.close(fd)

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("ASR segments input must be valid UTF-8") from None

    try:
        payload = json.loads(
            text,
            object_pairs_hook=_unique_object_pairs,
            parse_constant=_reject_non_finite_constant,
        )
    except ValueError as exc:
        message = str(exc)
        if message.startswith("ASR segments input "):
            raise ValueError(message) from None
        raise ValueError("ASR segments input must be valid strict JSON") from None

    if not isinstance(payload, list):
        raise ValueError("ASR segments input JSON must be an array of segments")
    try:
        return segments_from_asr_local(payload)
    except ValueError as exc:
        raise ValueError(f"ASR segments input is invalid: {exc}") from None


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
    parser.add_argument(
        "--asr-segments",
        default=None,
        help="Path to a local UTF-8 JSON array of ASR segments (<= 10 MB, no symlink)",
    )
    parser.add_argument("--source-id", default="unknown", help="Source identifier")
    parser.add_argument("--language", default="unknown", help="Language code or label")
    parser.add_argument("--duration-ms", type=int, default=None, help="Optional source duration in ms")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of formatted text")
    args = parser.parse_args(argv)

    try:
        srt_text = _read_srt_file(args.srt) if args.srt is not None else None
        asr_segments = (
            _read_asr_segments_file(args.asr_segments)
            if args.asr_segments is not None
            else None
        )
        local_asr_fn = (lambda: asr_segments) if asr_segments is not None else None
        breakdown = build_content_breakdown(
            source_id=args.source_id,
            language=args.language,
            duration_ms=args.duration_ms,
            subtitles=srt_text,
            local_asr_fn=local_asr_fn,
        )
    except (ValueError, OverflowError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(breakdown, ensure_ascii=False, indent=2))
    else:
        print(format_breakdown(breakdown))
    return 0


if __name__ == "__main__":
    sys.exit(main())
