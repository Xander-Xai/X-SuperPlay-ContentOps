"""Append-only, hash-chained ledger event log and content-addressed archive.

The ledger keeps two pieces of durable state per project under ``ledger/``:

``events.jsonl``
    One JSON object per line, appended and never rewritten.  Every event
    carries ``seq``, ``prev_sha256`` and ``event_sha256`` so a removed,
    reordered or edited line is detected by :func:`verify_chain`.  Kinds:
    ``checkpoint`` (ledger snapshot), ``operation`` (a validated Host command),
    ``decision`` (a named human review signature), ``receipt_superseded`` /
    ``receipt_removed`` (a receipt was overwritten or deleted after it was
    observed).

``archive/<sha256>/<name>``
    Every receipt version ever observed, kept byte-for-byte under its content
    hash.  An overwritten receipt is archived, never lost (覆盖留档).
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

EVENT_SCHEMA = "contentops.ledger-event/v1"
LEDGER_DIR = Path("ledger")
EVENTS_REL = LEDGER_DIR / "events.jsonl"
ARCHIVE_REL = LEDGER_DIR / "archive"
LOCK_REL = LEDGER_DIR / "events.lock"
GENESIS = "0" * 64
LOCK_STALE_SECONDS = 60.0
LOCK_WAIT_SECONDS = 5.0


class LedgerError(RuntimeError):
    """A ledger operation refused with a stable reason code."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def event_sha256(event: Dict[str, Any]) -> str:
    """Digest of an event without its own ``event_sha256`` field."""
    body = {key: value for key, value in event.items() if key != "event_sha256"}
    return sha256_text(canonical_json(body))


class _FileLock:
    """A small cross-process lock; a stale lock older than 60 s is reclaimed."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def __enter__(self) -> "_FileLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            try:
                handle = self.path.open("x", encoding="utf-8")
                handle.write(str(os.getpid()))
                handle.close()
                return self
            except FileExistsError:
                try:
                    age = time.time() - self.path.stat().st_mtime
                except OSError:
                    age = 0.0
                if age > LOCK_STALE_SECONDS:
                    try:
                        self.path.unlink()
                    except OSError:
                        pass
                    continue
                if time.monotonic() > deadline:
                    raise LedgerError(
                        "LEDGER_LOCKED",
                        "another writer holds ledger/events.lock; retry") from None
                time.sleep(0.05)

    def __exit__(self, *exc: Any) -> bool:
        try:
            self.path.unlink()
        except OSError:
            pass
        return False


def read_events(project: Path) -> List[Dict[str, Any]]:
    """Every appended event, in order. Unreadable lines fail closed."""
    path = Path(project) / EVENTS_REL
    if not path.is_file():
        return []
    events: List[Dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError as exc:
            raise LedgerError("EVENTS_UNREADABLE",
                              f"events.jsonl line {number}: {exc}") from None
        if not isinstance(event, dict):
            raise LedgerError("EVENTS_UNREADABLE",
                              f"events.jsonl line {number} is not an object")
        events.append(event)
    return events


def append_event(project: Path, *, kind: str, actor: str, command: str,
                 summary: str, data: Optional[Dict[str, Any]] = None,
                 at: Optional[str] = None) -> Dict[str, Any]:
    """Append one hash-chained event. Existing lines are never rewritten."""
    project = Path(project)
    path = project / EVENTS_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with _FileLock(project / LOCK_REL):
        existing = read_events(project)
        previous = existing[-1] if existing else None
        event: Dict[str, Any] = {
            "schema": EVENT_SCHEMA,
            "seq": (int(previous.get("seq") or 0) if previous else 0) + 1,
            "at": at or now_iso(),
            "kind": kind,
            "actor": actor,
            "command": command,
            "summary": summary,
            "data": data or {},
            "prev_sha256": (str(previous.get("event_sha256"))
                            if previous else GENESIS),
        }
        event["event_sha256"] = event_sha256(event)
        line = canonical_json(event) + "\n"
        with path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())
        return event


def verify_chain(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Whether the log is one intact chain from genesis to the last event."""
    problems: List[str] = []
    previous = GENESIS
    for index, event in enumerate(events, start=1):
        if not isinstance(event, dict):
            problems.append(f"event {index} is not an object")
            previous = ""
            continue
        if event.get("schema") != EVENT_SCHEMA:
            problems.append(f"event {index} schema is not {EVENT_SCHEMA}")
        if event.get("seq") != index:
            problems.append(f"event {index} seq is {event.get('seq')!r}")
        if event.get("prev_sha256") != previous:
            problems.append(f"event {index} prev_sha256 does not chain")
        try:
            expected = event_sha256(event)
        except (TypeError, ValueError):
            expected = None
        if event.get("event_sha256") != expected:
            problems.append(f"event {index} event_sha256 mismatch")
        previous = str(event.get("event_sha256") or "")
    return {
        "ok": not problems,
        "problems": problems,
        "count": len(events),
        "head_sha256": previous if events else GENESIS,
    }


def archive_bytes(project: Path, *, name: str, data: bytes) -> Dict[str, Any]:
    """Keep exact bytes under ``ledger/archive/<sha256>/<name>``; never overwrite."""
    digest = hashlib.sha256(data).hexdigest()
    safe_name = Path(str(name)).name or "receipt"
    target = Path(project) / ARCHIVE_REL / digest / safe_name
    created = False
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_bytes(data)
        os.replace(temporary, target)
        created = True
    return {
        "sha256": digest,
        "path": target.relative_to(Path(project)).as_posix(),
        "created": created,
        "bytes": len(data),
    }


def archive_file(project: Path, *, name: str, path: Path) -> Dict[str, Any]:
    return archive_bytes(project, name=name, data=Path(path).read_bytes())


def archived_copy(project: Path, sha256: str, name: str) -> Optional[Path]:
    """The archived copy for a digest/name pair, when it exists."""
    if not isinstance(sha256, str) or not sha256 or any(
            ch in sha256 for ch in ("/", "\\", "..")):
        return None
    candidate = Path(project) / ARCHIVE_REL / sha256 / (Path(str(name)).name or "receipt")
    return candidate if candidate.is_file() else None
