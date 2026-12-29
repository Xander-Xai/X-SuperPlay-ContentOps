#!/usr/bin/env python3
"""Read-only CLI for the Easel workbench handoff & AGPL exclusion audit.

No network calls, no live renders, no upstream modifications, no file writes.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.easel import handoff_audit, pins  # noqa: E402

MAX_INPUT_BYTES = 10 * 1024 * 1024


class _InputError(ValueError):
    """Sanitized CLI input error without exposing host paths."""


def _reject_json_constant(token: str) -> Any:
    raise _InputError(f"invalid JSON constant: {token}")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _InputError("duplicate JSON key")
        result[key] = value
    return result


def _load_samples_file(raw_path: str) -> list[dict[str, Any]]:
    path = Path(raw_path)
    try:
        lst = os.lstat(path)
    except OSError:
        raise _InputError("input file is missing or unreadable") from None

    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode):
        raise _InputError("input must be a regular non-symlink file")
    if lst.st_size > MAX_INPUT_BYTES:
        raise _InputError("input file exceeds 10 MB limit")

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        raise _InputError("input file could not be opened safely") from None

    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode) or fst.st_size > MAX_INPUT_BYTES:
            raise _InputError("input file failed safety checks")
        if fst.st_ino != lst.st_ino or fst.st_dev != lst.st_dev:
            raise _InputError("input file changed while opening")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_INPUT_BYTES:
                raise _InputError("input file exceeds 10 MB limit")
            chunks.append(chunk)
        raw_bytes = b"".join(chunks)
    finally:
        os.close(fd)

    try:
        payload = json.loads(
            raw_bytes.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except _InputError:
        raise
    except (UnicodeDecodeError, ValueError):
        raise _InputError("input must be valid UTF-8 JSON") from None

    if not isinstance(payload, list):
        raise _InputError("input JSON must be an array of request objects")
    return payload


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description="Read-only Easel workbench handoff and AGPL exclusion audit.",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        help="Optional path to a redacted JSON array of handoff request samples.",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit the audit report as JSON.",
    )
    args = parser.parse_args(argv)

    samples: list[dict[str, Any]] | None = None
    if args.input_path is not None:
        try:
            samples = _load_samples_file(args.input_path)
        except _InputError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

    try:
        report = handoff_audit.audit_workbench_handoff(repo_root=ROOT, samples=samples)
    except pins.PinError:
        print("error: pinned Easel registry is missing or invalid", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(handoff_audit.format_audit(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
