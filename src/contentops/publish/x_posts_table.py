"""The private posts table: one row per intended post, read and written once.

``templates/posts.csv`` is the authoritative operational record the learning loop
reads. Until now the only writer lived inside ``scripts/x_post.py``, so a second
record type — an X long form — that published into the same account had no honest
way to add its row without a copy of the same CSV code.

The rules the writer keeps:

- a column this table does not declare is refused, not silently dropped;
- a row is identified by ``content_id`` and updated in place, so re-recording a
  publication does not create a duplicate;
- a blank metric stays blank. This module never writes ``0`` for "unobserved".
"""

from __future__ import annotations

import csv
from contextlib import contextmanager
import os
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from contentops.publish.x_paths import ContentRecordPathError, resolve_inside, validate_content_id
from contentops.publish.x_tables import POSTS_COLUMNS

__all__ = [
    "COLUMNS",
    "POSTS_CSV",
    "read_rows",
    "row_for",
    "upsert_row",
    "write_rows",
]

POSTS_CSV = Path("templates") / "posts.csv"
COLUMNS = POSTS_COLUMNS


class TableError(ValueError):
    """The table cannot take this write."""


def read_rows(path: Path) -> Tuple[List[str], List[Dict[str, str]]]:
    path = Path(path)
    if not path.is_file():
        return list(COLUMNS), []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or COLUMNS)
        return fields, list(reader)


def write_rows(path: Path, fields: List[str], rows: List[Dict[str, str]]) -> None:
    """Replace after writing a complete table so readers never see a partial."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                     dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
    try:
        with tmp.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="raise")
            writer.writeheader()
            writer.writerows(rows)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def locked_x_csv(project: Path, name: str):
    """Use the existing cross-process X ledger primitive for this CSV only."""
    from contentops.x.experience import LedgerBlocked, _ledger_lock

    if name not in {"posts.csv", "x-metric-snapshots.csv"}:
        raise TableError("unknown X CSV")
    name_rel = f"templates/{name}"
    lock_rel = f"templates/.{name}.lock"
    path = resolve_inside(project, name_rel)
    lock = resolve_inside(project, lock_rel)
    if path is None or lock is None:
        raise TableError("X CSV and lock must stay in the private project directory")
    try:
        with _ledger_lock(path.parent, lock_name=lock.name):
            yield Path(project) / name_rel
    except (LedgerBlocked, OSError) as exc:
        raise TableError(str(exc)) from None


def _table_path(project: Path) -> Path:
    if resolve_inside(project, POSTS_CSV.as_posix()) is None:
        raise TableError("posts.csv must be a real file in the private project")
    return Path(project) / POSTS_CSV


def _matching_row(rows: List[Dict[str, str]], content_id: str) -> Optional[Dict[str, str]]:
    try:
        content_id = validate_content_id(content_id)
    except ContentRecordPathError as exc:
        raise TableError(exc.detail) from None
    matches = [row for row in rows
               if (row.get("content_id") or "").casefold() == content_id.casefold()]
    if len(matches) > 1 or (matches and matches[0].get("content_id") != content_id):
        raise TableError(f"ambiguous posts.csv identity for {content_id!r}; repair the existing rows first")
    return matches[0] if matches else None


def upsert_row(project: Path, values: Dict[str, str]) -> Path:
    """Set the named columns on the row for this content id, creating it if new."""
    with locked_x_csv(project, POSTS_CSV.name) as path:
        fields, rows = read_rows(path)
        unknown = [key for key in values if key not in fields]
        if unknown:
            raise TableError(
                f"{path.name} has no {unknown} column; the table contract is the "
                "contract")
        content_id = str(values.get("content_id") or "")
        row = _matching_row(rows, content_id)
        if row is not None:
            row.update(values)
        else:
            rows.append({field: "" for field in fields} | values)
        write_rows(path, fields, rows)
        return path


def row_for(project: Path, content_id: str) -> Optional[Dict[str, str]]:
    _fields, rows = read_rows(_table_path(project))
    return _matching_row(rows, content_id)
