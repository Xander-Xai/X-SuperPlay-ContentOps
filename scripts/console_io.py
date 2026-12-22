"""Stdout/stderr writes that survive a Windows CP1252 console.

GitHub Actions ``windows-latest`` and a process started with
``PYTHONIOENCODING=cp1252`` expose ``sys.stdout`` as ``charmap``. ``print`` of
Chinese JSON then raises ``UnicodeEncodeError`` before the caller can read it.

Prefer UTF-8 when the stream can be reconfigured. When it cannot (a capture
buffer, ``StringIO``, or a wrapper whose ``reconfigure`` refuses), emit JSON
with ``ensure_ascii=True`` so ``json.loads`` still round-trips, and replace
unencodable prose rather than crashing.
"""

from __future__ import annotations

import json
import sys
from typing import Any, TextIO


def configure_stdio() -> None:
    """Ask stdout and stderr for UTF-8. Never fail the caller."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, OSError, TypeError, ValueError):
            continue


def _encoding(stream: TextIO) -> str:
    encoding = getattr(stream, "encoding", None) or "utf-8"
    try:
        "ok".encode(encoding)
    except LookupError:
        return "utf-8"
    return encoding


def _fits(stream: TextIO, text: str) -> bool:
    try:
        text.encode(_encoding(stream))
        return True
    except UnicodeEncodeError:
        return False


def emit_text(text: str, stream: TextIO | None = None, *, flush: bool = False) -> None:
    """Print *text*, replacing characters the stream cannot encode."""
    target = sys.stdout if stream is None else stream
    if not _fits(target, text):
        text = text.encode(_encoding(target), errors="replace").decode(_encoding(target), errors="replace")
    try:
        print(text, file=target, flush=flush)
    except UnicodeEncodeError:
        safe = text.encode("ascii", errors="replace").decode("ascii")
        print(safe, file=target, flush=flush)


def emit_json(payload: Any, stream: TextIO | None = None, *, indent: int | None = None, flush: bool = False) -> None:
    """Print JSON. Fall back to ASCII escapes when the stream is not Unicode."""
    target = sys.stdout if stream is None else stream
    text = json.dumps(payload, ensure_ascii=False, indent=indent)
    if not _fits(target, text):
        text = json.dumps(payload, ensure_ascii=True, indent=indent)
    try:
        print(text, file=target, flush=flush)
    except UnicodeEncodeError:
        print(json.dumps(payload, ensure_ascii=True, indent=indent), file=target, flush=flush)
