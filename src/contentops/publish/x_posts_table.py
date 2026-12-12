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
from pathlib import Path
from typing import Dict, List, Optional, Tuple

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
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="raise")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def upsert_row(project: Path, values: Dict[str, str]) -> Path:
    """Set the named columns on the row for this content id, creating it if new."""
    path = Path(project) / POSTS_CSV
    fields, rows = read_rows(path)
    unknown = [key for key in values if key not in fields]
    if unknown:
        raise TableError(
            f"{path.name} has no {unknown} column; the table contract is the "
            "contract")
    content_id = str(values.get("content_id") or "")
    if not content_id:
        raise TableError("a row update needs a content_id")
    for row in rows:
        if row.get("content_id") == content_id:
            row.update(values)
            break
    else:
        rows.append({field: "" for field in fields} | values)
    write_rows(path, fields, rows)
    return path


def row_for(project: Path, content_id: str) -> Optional[Dict[str, str]]:
    _fields, rows = read_rows(Path(project) / POSTS_CSV)
    for row in rows:
        if row.get("content_id") == content_id:
            return row
    return None
