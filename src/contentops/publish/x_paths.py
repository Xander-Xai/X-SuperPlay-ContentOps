"""One path contract for the X publish slice.

Every path in an X record is data a caller supplies. A gate that opens it must
answer three questions before it touches the filesystem:

1. Is this a single name or a relative path, not an absolute path, drive path,
   UNC path or a backslash spelling that means something different on Windows?
2. Does it stay inside the root it claims to belong to?
3. Does any component of it arrive through a symlink?

All three are answered here so the pipeline, the bridge and the post gate cannot
disagree about what "inside the project" means.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

#: A content id is one file-name component, not a path.
SINGLE_COMPONENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_DRIVE = re.compile(r"^[A-Za-z]:")


def is_single_component(value: object) -> bool:
    """True only for one safe file-name component (no separators, no dots)."""
    return isinstance(value, str) and bool(SINGLE_COMPONENT.fullmatch(value))


def safe_relative(value: object) -> Optional[Path]:
    """A relative path that cannot traverse, or ``None``.

    Backslashes are refused on every platform, because ``..\\x`` is a harmless
    file name on Linux and a traversal on Windows. The check must mean the same
    thing on both CI runners.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or "\x00" in text or "\\" in text:
        return None
    if text.startswith("/") or _DRIVE.match(text):
        return None
    path = Path(text)
    if path.is_absolute() or str(path) in ("", "."):
        return None
    if any(part in ("", ".", "..") for part in path.parts):
        return None
    return path


def _has_symlink_component(root: Path, relative: Path) -> bool:
    current = root
    for part in relative.parts:
        current = current / part
        try:
            if current.is_symlink():
                return True
        except OSError:
            return True
    return False


def resolve_inside(root: Path, value: object, *,
                   must_be_file: bool = False) -> Optional[Path]:
    """Resolve ``value`` under ``root``, or return ``None`` if it is not safe.

    Absolute inputs are refused: a record names a project-relative artifact.
    Symlinks are refused even when they point back inside the root, because a
    link is a second identity the review of the record never approved.
    """
    relative = safe_relative(value)
    if relative is None:
        return None
    root_resolved = Path(root).resolve()
    if _has_symlink_component(root_resolved, relative):
        return None
    try:
        resolved = (root_resolved / relative).resolve()
    except OSError:
        return None
    try:
        resolved.relative_to(root_resolved)
    except ValueError:
        return None
    if must_be_file and not resolved.is_file():
        return None
    return resolved


def ensure_inside(root: Path, path: Path) -> bool:
    """True when an already-built path resolves inside ``root`` without links."""
    root_resolved = Path(root).resolve()
    try:
        resolved = Path(path).resolve()
        relative = resolved.relative_to(root_resolved)
    except (OSError, ValueError):
        return False
    return not _has_symlink_component(root_resolved, relative)


# X long- and short-form receipts share one posts.csv namespace. Apply the
# same path, case and identity rules on Linux and Windows, before any write.
_RECORD_DIRS = {"short": "posts", "longform": "longform"}
_DEVICE_NAMES = {"con", "nul", "aux", "prn"} | {
    f"{prefix}{number}" for prefix in ("com", "lpt") for number in range(1, 10)
}


class ContentRecordPathError(ValueError):
    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(detail)


def validate_content_id(content_id: object) -> str:
    if not is_single_component(content_id) or str(content_id).casefold() in _DEVICE_NAMES:
        raise ContentRecordPathError("CONTENT_ID_INVALID",
                                     "use one portable record name, not a path or device name")
    return str(content_id)


def content_record_path(project: Path, content_id: str, *, kind: str) -> Path:
    """Return the scoped, unambiguous path for a record in the shared ID space."""
    content_id = validate_content_id(content_id)
    if kind not in _RECORD_DIRS:
        raise ValueError(f"unknown X record kind {kind!r}")
    project = Path(project)
    name = f"{content_id}.json"
    for actual_kind, directory in _RECORD_DIRS.items():
        base = project / directory
        if resolve_inside(project, directory) is None or (base.exists() and not base.is_dir()):
            raise ContentRecordPathError("CONTENT_RECORD_PATH_INVALID",
                                         f"{directory}/ must be a real project directory")
        try:
            candidates = [p for p in base.iterdir() if p.name.casefold() == name.casefold()] if base.exists() else []
        except OSError as exc:
            raise ContentRecordPathError("CONTENT_RECORD_PATH_INVALID",
                                         f"cannot inspect the {directory} namespace") from exc
        if not candidates:
            continue
        if (len(candidates) != 1 or candidates[0].name != name
                or resolve_inside(project, f"{directory}/{name}", must_be_file=True) is None):
            # Do not follow a file symlink or treat an alias as the same ID.
            raise ContentRecordPathError("CONTENT_RECORD_PATH_INVALID",
                                         f"{content_id!r} is not a uniquely spelled regular record")
        if actual_kind != kind:
            selected = project / _RECORD_DIRS[kind] / name
            if selected.exists() or selected.is_symlink():
                raise ContentRecordPathError("CONTENT_ID_AMBIGUOUS",
                                             f"{content_id!r} is present in both format namespaces")
            raise ContentRecordPathError("CONTENT_ID_IN_USE",
                                         f"{content_id!r} belongs to another X record format")
    return project / _RECORD_DIRS[kind] / name


def verify_record_id(record: dict, expected: str) -> None:
    """Do not apply a receipt/CSV operation to a record named for a different ID."""
    if record.get("content_id") != expected:
        raise ContentRecordPathError("CONTENT_RECORD_ID_MISMATCH",
                                     "the record ID does not match its approved filename")


def create_content_record(project: Path, record: dict, *, kind: str) -> Path:
    """Create without overwriting, serializing the short/long namespace check.

    The lock is only a temporary empty directory. If a process crashes, the
    abandoned lock fails closed rather than guessing which writer owns the ID.
    """
    content_id = validate_content_id(record.get("content_id"))
    project = Path(project)
    lock = project / f".x-create-{content_id.casefold()}.lock"
    if resolve_inside(project, lock.name) is None:
        raise ContentRecordPathError("CONTENT_RECORD_PATH_INVALID", "unsafe record creation lock")
    try:
        lock.mkdir()
    except FileExistsError:
        raise ContentRecordPathError("CONTENT_ID_BUSY", "another writer holds this ID") from None
    try:
        path = content_record_path(project, content_id, kind=kind)
        # Serialize before opening, so malformed input cannot leave an empty record.
        data = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as handle:
            handle.write(data)
        return path
    finally:
        lock.rmdir()
