"""Shared receipt IO helpers for the unified video chain.

One canonical atomic JSON format (``ensure_ascii=False``, ``indent=2``,
``sort_keys=True``, trailing newline, LF line endings) for every receipt
writer, plus a UTF-8-SIG tolerant reader and a project-relative path helper.
Stdlib only, so both the business layer (``src/contentops``) and the ops
scripts can import it without cycles.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Optional

__all__ = ["atomic_write_json", "read_json_dict", "rel_path"]


def atomic_write_json(path: Path, payload: Any) -> None:
    """Write ``payload`` as canonical JSON atomically.

    The temporary file lives beside the target, is flushed and fsynced, then
    swapped in with :func:`os.replace`; a failure removes the temporary file
    and never truncates an existing receipt.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent,
            prefix=".txn-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_json_dict(path: Path) -> Optional[dict]:
    """Read a JSON object; ``None`` when missing, unreadable or not a dict."""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def rel_path(path: Path, root: Path) -> str:
    """Project-relative POSIX path when inside ``root``, else the file name."""
    path = Path(path)
    try:
        return path.resolve().relative_to(Path(root).resolve()).as_posix()
    except (OSError, ValueError):
        return path.name
