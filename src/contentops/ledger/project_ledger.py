"""The unified project ledger: stages, receipts, decisions, cost and hashes.

One document is the single place a project's state is read from:

* ``build_ledger`` derives it from the receipts on disk through the unified
  envelope (``contentops.receipt-envelope/v1``).  It never writes, so a status
  read can never change state.
* ``refresh_ledger`` snapshots that view: every observed receipt version is
  archived byte-for-byte under ``ledger/archive/<sha256>/`` (an overwritten
  receipt is kept, not lost), superseded receipts and the new snapshot are
  appended to ``ledger/events.jsonl``, and ``ledger/ledger.json`` is written.
* ``verify_ledger`` checks the append-only event chain, the ledger head against
  the receipts on disk, and archive coverage.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import events as ledger_events
from .receipts import ENVELOPE_SCHEMA, canonical_json, envelope

LEDGER_SCHEMA = "contentops.project-ledger/v1"
VERIFY_SCHEMA = "contentops.ledger-verify/v1"
LEDGER_REL = ledger_events.LEDGER_DIR / "ledger.json"
RECEIPTS_DIR = "receipts"

#: Content stages in pipeline order.  A stage with no receipt is still listed
#: as ``MISSING`` so a board renders a complete picture.
STAGE_ORDER = ("intent", "copy_review", "compliance", "production", "steps",
               "render", "qc", "visual_qc", "review", "metrics")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def project_label(project: Path, root: Optional[Path] = None) -> str:
    resolved = Path(project).resolve()
    base = Path(root).resolve() if root is not None else None
    if base is not None:
        try:
            return resolved.relative_to(base).as_posix()
        except ValueError:
            pass
    return resolved.name


def project_format(project: Path) -> str:
    project = Path(project)
    if (project / "project.yaml").is_file():
        return "VIDEO"
    if (project / "graphic-input.json").is_file():
        return "GRAPHIC_TEXT"
    return "UNKNOWN"


def iter_receipt_files(project: Path) -> List[Path]:
    """Top-level ``receipts/*.json`` in name order (subdirectories are not receipts)."""
    receipts_dir = Path(project) / RECEIPTS_DIR
    if not receipts_dir.is_dir():
        return []
    return sorted(path for path in receipts_dir.glob("*.json") if path.is_file())


def _ledger_head(ledger: Dict[str, Any]) -> str:
    # The head covers the ledger *content* (stages, receipts, review,
    # decisions, cost).  ``generated_at`` and the ``events`` counters are
    # bookkeeping written by the snapshot itself, so excluding them keeps the
    # head stable between two identical builds and across its own refresh.
    body = {key: value for key, value in ledger.items()
            if key not in ("head_sha256", "generated_at", "events")}
    return hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()


def _iso_mtime(path: Path) -> Optional[str]:
    try:
        stamp = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    except OSError:
        return None
    return stamp.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _envelopes(project: Path) -> List[Dict[str, Any]]:
    envelopes: List[Dict[str, Any]] = []
    for path in iter_receipt_files(project):
        source = path.relative_to(project).as_posix()
        try:
            raw = path.read_bytes()
            payload = json.loads(raw.decode("utf-8"))
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            envelopes.append({
                "schema": ENVELOPE_SCHEMA,
                "kind": "unreadable",
                "stage": None,
                "owner": None,
                "payload_schema": None,
                "source": source,
                "payload_sha256": None,
                "file_sha256": None,
                "state": "UNREADABLE",
                "ok": False,
                "recorded_at": None,
                "modified_at": _iso_mtime(path),
                "hashes": {},
                "cost": {},
                "production_ready": None,
                "human_review": None,
                "error": f"{type(exc).__name__}: {str(exc)[:200]}",
            })
            continue
        envelopes.append(envelope(
            source, payload, project=project, raw_bytes=raw,
            mtime=_iso_mtime(path)))
    return envelopes


def _aggregate_stages(envelopes: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    stages: Dict[str, Dict[str, Any]] = {
        name: {"stage": name, "state": "MISSING", "ok": None, "updated_at": None,
               "receipts": [], "schemas": []}
        for name in STAGE_ORDER}
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for item in envelopes:
        stage = item.get("stage")
        if stage not in stages:
            continue
        grouped.setdefault(stage, []).append(item)
        entry = stages[stage]
        entry["receipts"].append(item["source"])
        schema = item.get("payload_schema")
        if schema and schema not in entry["schemas"]:
            entry["schemas"].append(schema)
    for stage, items in grouped.items():
        # The passing receipt wins; otherwise the most recent one describes
        # the stage.  ``ok`` stays tri-state: True pass, False fail, None unknown.
        primary = max(items, key=lambda item: (
            1 if item.get("ok") is True else 0,
            str(item.get("recorded_at") or item.get("modified_at") or ""),
            item["source"]))
        stamps = [str(item.get("recorded_at") or item.get("modified_at"))
                  for item in items if item.get("recorded_at") or item.get("modified_at")]
        stages[stage].update({
            "state": primary.get("state") or "UNKNOWN",
            "ok": primary.get("ok"),
            "updated_at": max(stamps) if stamps else None,
            "primary": primary["source"],
        })
    return stages


def _human_review(envelopes: List[Dict[str, Any]]) -> Dict[str, Any]:
    reviews = [item for item in envelopes if item.get("kind") == "human-review"]
    if not reviews:
        return {"state": "MISSING", "decision": None, "reviewer": None,
                "reviewed_at": None, "approved": False, "receipt": None}
    latest = max(reviews, key=lambda item: str(item.get("modified_at") or ""))
    return {
        "state": latest.get("state") or "UNKNOWN",
        "decision": None,
        "reviewer": None,
        "reviewed_at": latest.get("recorded_at"),
        "approved": latest.get("ok") is True,
        "receipt": latest.get("source"),
    }


def _decisions(project: Path, human_review: Dict[str, Any]) -> List[Dict[str, Any]]:
    decisions: List[Dict[str, Any]] = []
    try:
        recorded = ledger_events.read_events(project)
    except ledger_events.LedgerError:
        recorded = []
    for event in recorded:
        if event.get("kind") != "decision":
            continue
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        decisions.append({
            "seq": event.get("seq"),
            "at": event.get("at"),
            "actor": event.get("actor"),
            "command": event.get("command"),
            "decision": data.get("decision"),
            "reviewer": data.get("reviewer"),
            "video_target": data.get("video_target"),
            "video_sha256": data.get("video_sha256"),
            "reason": data.get("reason"),
            "note": data.get("note"),
        })
    if not decisions and human_review.get("approved"):
        # Older projects signed the review file before the ledger existed.
        decisions.append({
            "seq": None, "at": human_review.get("reviewed_at"),
            "actor": "human", "command": "review-receipt",
            "decision": "APPROVE", "reviewer": human_review.get("reviewer"),
            "video_target": None, "video_sha256": None,
            "reason": None, "note": "read from receipts/human-review.json",
        })
    return decisions


def _cost(envelopes: List[Dict[str, Any]]) -> Dict[str, Any]:
    calls = 0
    amount = 0.0
    reasons: List[str] = []
    sources: List[str] = []
    for item in envelopes:
        cost = item.get("cost") or {}
        if not cost:
            continue
        sources.append(item["source"])
        value = cost.get("external_provider_calls")
        if isinstance(value, int) and not isinstance(value, bool):
            calls = max(calls, value)
        value = cost.get("external_cost")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            amount = max(amount, float(value))
        reason = cost.get("external_cost_reason")
        if isinstance(reason, str) and reason not in reasons:
            reasons.append(reason)
    return {
        "external_provider_calls": calls,
        "external_cost": amount,
        "currency": "CNY",
        "reasons": reasons,
        "sources": sources,
        "note": "max across receipts; several receipts describe the same run",
    }


def _rights_section(project: Path) -> Dict[str, Any]:
    """Evidence/rights summary derived by ``contentops.evidence.rights_ledger``."""
    try:
        from contentops.evidence.rights_ledger import build_evidence_rights
        derived = build_evidence_rights(project)
        return {
            "schema": derived.get("schema"),
            "ok": derived.get("ok"),
            "summary": derived.get("summary"),
            "problems": derived.get("problems", [])[:20],
            "generated_assets": derived.get("generated_assets", []),
            "simulated_recording_assets": derived.get("simulated_recording_assets", []),
        }
    except Exception as exc:  # noqa: BLE001 - a ledger read must not crash on a bad project
        return {"schema": None, "ok": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}


def build_ledger(project: Path, *, root: Optional[Path] = None,
                 generated_at: Optional[str] = None) -> Dict[str, Any]:
    """The current ledger, derived read-only from the receipts on disk."""
    project = Path(project).resolve()
    envelopes = _envelopes(project)
    stages = _aggregate_stages(envelopes)
    human_review = _human_review(envelopes)
    # The review decision/reviewer live on the review receipt itself.
    review = next((item for item in envelopes if item.get("kind") == "human-review"), None)
    if review is not None:
        try:
            payload = json.loads((project / review["source"]).read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                human_review["decision"] = payload.get("decision")
                human_review["reviewer"] = payload.get("reviewer")
        except (OSError, ValueError):
            pass
    try:
        recorded = ledger_events.read_events(project)
        chain = ledger_events.verify_chain(recorded)
        events_info = {"count": chain["count"], "head_sha256": chain["head_sha256"],
                       "intact": chain["ok"],
                       "last_at": recorded[-1].get("at") if recorded else None}
    except ledger_events.LedgerError as exc:
        events_info = {"count": None, "head_sha256": None, "intact": False,
                       "last_at": None, "error": f"{exc.code}: {exc.detail}"}
    ledger: Dict[str, Any] = {
        "schema": LEDGER_SCHEMA,
        "project": project_label(project, root),
        "slug": project.name,
        "format": project_format(project),
        "generated_at": generated_at or _now(),
        "stages": stages,
        "receipts": envelopes,
        "human_review": human_review,
        "decisions": _decisions(project, human_review),
        "cost": _cost(envelopes),
        "rights": _rights_section(project),
        "events": events_info,
        "production_ready": bool(human_review.get("approved")),
        "publish_authorized": False,
        "note": ("Derived read-only from receipts/; a ledger is a record, not an "
                 "approval. Only a named human review signature sets "
                 "production_ready."),
    }
    ledger["head_sha256"] = _ledger_head(ledger)
    return ledger


def _write_ledger_file(project: Path, ledger: Dict[str, Any]) -> None:
    path = Path(project) / LEDGER_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(ledger, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(payload, encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def _last_checkpoint(events: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for event in reversed(events):
        if event.get("kind") == "checkpoint":
            return event
    return None


def refresh_ledger(project: Path, *, root: Optional[Path] = None,
                   actor: str = "workbench",
                   command: str = "refresh") -> Dict[str, Any]:
    """Snapshot the ledger: archive observed receipts, append a checkpoint.

    Every receipt version is archived before the checkpoint is appended, so an
    overwritten receipt stays retrievable under its old digest.  When nothing
    changed since the last checkpoint the call is a no-op (no new event, no
    rewrite of ``ledger.json``).
    """
    project = Path(project).resolve()
    ledger = build_ledger(project, root=root)
    snapshot: Dict[str, str] = {}
    archived: List[Dict[str, Any]] = []
    for item in ledger["receipts"]:
        path = project / item["source"]
        if not path.is_file():
            continue
        info = ledger_events.archive_bytes(project, name=path.name,
                                           data=path.read_bytes())
        snapshot[item["source"]] = info["sha256"]
        if info["created"]:
            archived.append({"source": item["source"], "sha256": info["sha256"]})
    ledger_path = project / LEDGER_REL
    previous_ledger_sha = None
    if ledger_path.is_file():
        previous_ledger_sha = hashlib.sha256(ledger_path.read_bytes()).hexdigest()
        ledger_events.archive_bytes(project, name="ledger.json",
                                    data=ledger_path.read_bytes())
    try:
        events = ledger_events.read_events(project)
    except ledger_events.LedgerError:
        events = []
    previous = _last_checkpoint(events)
    previous_snapshot = ((previous or {}).get("data") or {}).get("snapshot") or {}
    if not isinstance(previous_snapshot, dict):
        previous_snapshot = {}
    changed: List[Dict[str, Any]] = []
    for source in sorted(set(snapshot) | set(previous_snapshot)):
        old = previous_snapshot.get(source)
        new = snapshot.get(source)
        if old != new:
            changed.append({"source": source, "previous_sha256": old,
                            "current_sha256": new})
    result: Dict[str, Any] = {"appended": False, "changed": changed,
                              "archived": archived,
                              "ledger_sha256": ledger["head_sha256"]}
    if not changed and previous is not None and ledger_path.is_file():
        try:
            stored = json.loads(ledger_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            stored = None
        if isinstance(stored, dict) and stored.get("head_sha256") == ledger["head_sha256"]:
            return {"ledger": stored, "checkpoint": result}
    for item in changed:
        old, new = item["previous_sha256"], item["current_sha256"]
        if old and new and old != new:
            ledger_events.append_event(
                project, kind="receipt_superseded", actor=actor, command=command,
                summary=f"{item['source']} replaced {str(old)[:12]} -> {str(new)[:12]}",
                data=item)
        elif old and not new:
            ledger_events.append_event(
                project, kind="receipt_removed", actor=actor, command=command,
                summary=f"{item['source']} removed (was {str(old)[:12]})",
                data=item)
    checkpoint = ledger_events.append_event(
        project, kind="checkpoint", actor=actor, command=command,
        summary=(f"ledger checkpoint: {len(snapshot)} receipts, "
                 f"head {ledger['head_sha256'][:12]}"),
        data={"snapshot": snapshot, "ledger_sha256": ledger["head_sha256"],
              "previous_ledger_sha256": previous_ledger_sha,
              "changed": changed})
    ledger["generated_at"] = checkpoint["at"]
    ledger["events"] = {
        "count": checkpoint["seq"],
        "head_sha256": checkpoint["event_sha256"],
        "intact": True,
        "last_at": checkpoint["at"],
    }
    _write_ledger_file(project, ledger)
    result.update({"appended": True, "seq": checkpoint["seq"],
                   "event_sha256": checkpoint["event_sha256"],
                   "ledger_file_sha256": hashlib.sha256(
                       ledger_path.read_bytes()).hexdigest()})
    return {"ledger": ledger, "checkpoint": result}


def verify_ledger(project: Path, *, root: Optional[Path] = None) -> Dict[str, Any]:
    """Check the event chain, the ledger head and archive coverage."""
    project = Path(project).resolve()
    problems: List[str] = []
    try:
        recorded = ledger_events.read_events(project)
        chain = ledger_events.verify_chain(recorded)
    except ledger_events.LedgerError as exc:
        recorded = []
        chain = {"ok": False, "problems": [f"{exc.code}: {exc.detail}"],
                 "count": 0, "head_sha256": None}
    problems.extend(chain["problems"])
    live = build_ledger(project, root=root)
    ledger_path = project / LEDGER_REL
    stored = None
    if ledger_path.is_file():
        try:
            stored = json.loads(ledger_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            problems.append("ledger/ledger.json is unreadable")
    else:
        problems.append("ledger/ledger.json is missing; run project_ledger.py refresh")
    if isinstance(stored, dict):
        if stored.get("schema") != LEDGER_SCHEMA:
            problems.append("ledger/ledger.json schema is not contentops.project-ledger/v1")
        if stored.get("head_sha256") != live["head_sha256"]:
            problems.append("ledger/ledger.json is stale against the receipts on disk; "
                            "run project_ledger.py refresh")
    for item in live["receipts"]:
        digest = item.get("file_sha256")
        if not digest:
            continue
        name = Path(item["source"]).name
        if ledger_events.archived_copy(project, digest, name) is None:
            problems.append(f"receipt {item['source']} has no archived copy for "
                            f"{digest[:12]}; run project_ledger.py refresh")
    return {
        "schema": VERIFY_SCHEMA,
        "ok": not problems,
        "problems": problems,
        "events": {"count": chain.get("count", 0),
                   "head_sha256": chain.get("head_sha256")},
        "ledger": {
            "present": ledger_path.is_file(),
            "head_sha256": live["head_sha256"],
            "file_head_sha256": stored.get("head_sha256") if isinstance(stored, dict) else None,
        },
        "stages": {name: {"state": value["state"], "ok": value["ok"]}
                   for name, value in live["stages"].items()},
    }
