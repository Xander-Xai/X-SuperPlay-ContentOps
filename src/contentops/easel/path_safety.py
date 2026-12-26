"""Fail-closed detection of links and Windows reparse points."""
from __future__ import annotations

import os
import stat
from pathlib import Path


def is_linklike(path: Path) -> bool:
    """Reject symlinks and all Windows reparse points, including junctions.

    ``Path.is_junction`` is not available on every supported Python version.
    Missing paths are not links; inaccessible paths fail closed.
    """
    try:
        info = Path(path).lstat()
    except FileNotFoundError:
        return False
    except OSError:
        return True
    if stat.S_ISLNK(info.st_mode):
        return True
    attributes = getattr(info, "st_file_attributes", None)
    if os.name == "nt" and attributes is None:
        return True
    return bool((attributes or 0) & 0x400)  # FILE_ATTRIBUTE_REPARSE_POINT


def linked_component(root: Path, path: Path) -> Path | None:
    """First symlink/junction component strictly below ``root`` for ``path``.

    Returns ``path`` itself when it is not under ``root`` so a caller cannot
    mistake an unprovable relative path for a clean one.
    """
    root = Path(root)
    path = Path(path)
    try:
        rel = path.relative_to(root)
    except ValueError:
        return path
    current = root
    for part in rel.parts:
        current = current / part
        if is_linklike(current):
            return current
    return None


def paths_overlap(first: Path, second: Path) -> bool:
    """True when two paths are equal, aliases of each other, or nested."""
    try:
        first_resolved = Path(first).resolve(strict=False)
    except (OSError, RuntimeError):
        first_resolved = Path(first).absolute()
    try:
        second_resolved = Path(second).resolve(strict=False)
    except (OSError, RuntimeError):
        second_resolved = Path(second).absolute()
    first_key = os.path.normcase(os.path.normpath(str(first_resolved)))
    second_key = os.path.normcase(os.path.normpath(str(second_resolved)))
    if first_key == second_key:
        return True
    first_path, second_path = Path(first_key), Path(second_key)
    for outer, inner in ((first_path, second_path), (second_path, first_path)):
        try:
            inner.relative_to(outer)
            return True
        except ValueError:
            continue
    return False
