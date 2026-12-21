"""A human review of the copy is a precondition, not a report.

The failure this prevents: a film is composed, narrated and published from a
script nobody read. Every producer in this repository could reach the script by
filename, so "the copy exists" was silently standing in for "a person approved
the copy".

So the gate is one small, boring contract:

- the *copy* is fingerprinted from the files that carry meaning (the master, the
  caption file, and each shot's unit/narration/visual/duration) — build metadata
  such as ``narration``, ``subtitle`` or ``runtime`` is excluded, because the
  pipeline writes those itself and they must not invalidate a review;
- a review record binds a decision to that fingerprint, a named reviewer and a
  written opinion;
- anything other than ``APPROVED`` on the current fingerprint blocks.

Two states are deliberately distinct: ``CHANGES_REQUESTED`` is a decision (the
copy must change), while a missing or stale review means nobody has decided yet.
Both stop the pipeline, but they demand different actions.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = "contentops.copy-review/v1"
GATE_SCHEMA = "contentops.copy-gate/v1"
RECORD = Path("receipts") / "script-review.json"
STATUSES = ("APPROVED", "CHANGES_REQUESTED")
SHARED_PROJECTION = "shared_content_projection_sha256"

#: Storyboard fields that carry meaning. Everything else is build metadata the
#: pipeline rewrites, and including it would invalidate a review on every build.
#: ``function`` and ``dna_role`` are here because the replication and composition
#: gates read them: without them, a shot could be relabelled from a recording to
#: an abstraction after approval and no review would be stale.
#:
#: ``video``, ``caption``, ``claim`` and ``source`` were added on 2026-11-01. They
#: were absent while the repository already supported video shots, which meant a
#: reviewed storyboard could have its clip, its caption, its claim binding or its
#: provenance swapped and still carry the old ``APPROVED``. The fingerprint covers
#: what the copy *claims and shows*, not only what it narrates.
COPY_FIELDS = ("unit", "narration", "caption", "claim", "image", "video",
               "source", "source_type", "duration", "designed_card",
               "placement", "function", "dna_role")

#: Declared asset digests live here. They are part of the fingerprint because a
#: path alone does not identify a file: replacing the bytes behind an unchanged
#: ``project://`` reference would otherwise leave a review looking current.
ASSET_MAP = Path("script") / "assets.json"

#: Files under ``script/`` that decide what the film says, in what order, and
#: what it claims. Notes, briefs and generated text (``narration.txt``,
#: ``*-output.txt``) are deliberately absent: they do not change the copy, and
#: hashing them would expire a review over an unrelated edit.
SOURCE_FILES = ("master.md", "lines.json", "script.json", "claims.json",
                "claim-map.json", "assets.json", "cut-plan.json")

#: Committed inputs outside ``script/``. ``motion/timeline.json`` carries shot
#: order and segment durations, so a hand edit to it changes the film without
#: touching a word. It is written by ``build_motion_film`` from measured
#: narration durations, so on a project that runs that driver the regenerated
#: content is a function of the narration already bound above — the hash does not
#: move. If it ever gains a timestamp, this entry is the thing to revisit.
VIDEO_TIMELINE = Path("motion") / "timeline.json"
SOURCE_PATHS = (VIDEO_TIMELINE,)

#: The GRAPHIC_TEXT line has no ``script/`` tree; its copy lives in the draft and
#: the image plan. Hashing them when present makes a graphic review mean
#: something, and leaves a video project's fingerprint byte-identical because
#: neither file exists there.
GRAPHIC_COPY_FILES = (Path("draft.md"), Path("graphic-input.json"))

#: Build products. Never hashed: they derive from the sources above, and hashing
#: them would expire a review on every rebuild.
GENERATED_PATHS = (Path("receipts") / "voice-lines.json",)


class CopyReviewRequired(Exception):
    """Raised by :func:`require_approved` when the pipeline must not continue."""

    def __init__(self, reason: str, remedy: str = "") -> None:
        super().__init__(reason)
        self.reason = reason
        self.remedy = remedy


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_sha256(value: Any) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(char in "0123456789abcdef" for char in value))


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _copy_parts(project: Path) -> tuple[list[bytes], list[bytes]]:
    """Collect the historical video fingerprint and the untimed projection once."""
    script = project / "script"
    parts: List[bytes] = []
    for name in SOURCE_FILES:
        source = script / name
        if source.is_file():
            parts.append(b"script\0" + name.encode("utf-8") + b"\0" + source.read_bytes())
    for caption in sorted(script.glob("*.srt")):
        parts.append(b"srt\0" + caption.name.encode("utf-8") + b"\0" + caption.read_bytes())
    timeline_index = None
    for relative in SOURCE_PATHS:
        source = project / relative
        if source.is_file():
            if relative == VIDEO_TIMELINE:
                timeline_index = len(parts)
            parts.append(b"source\0" + relative.as_posix().encode("utf-8") + b"\0"
                         + source.read_bytes())
    board = script / "storyboard.json"
    shots: List[Dict[str, Any]] = []
    if board.is_file():
        try:
            document = json.loads(board.read_text(encoding="utf-8"))
        except ValueError:
            document = {}
        for shot in document.get("shots") or []:
            shots.append({key: shot.get(key) for key in COPY_FIELDS})
        parts.append(b"storyboard\0" + _canonical({"shots": shots,
                                                   "size": document.get("size")}))
    for relative in GRAPHIC_COPY_FILES:
        source = project / relative
        if source.is_file():
            parts.append(b"graphic\0" + relative.as_posix().encode("utf-8") + b"\0"
                         + source.read_bytes())
    scoped = parts if timeline_index is None else parts[:timeline_index] + parts[timeline_index + 1:]
    return parts, scoped


def copy_fingerprint(project: Path) -> str:
    """Keep the existing exact per-medium fingerprint, including the video timeline."""
    full, _ = _copy_parts(project)
    return _sha(b"\n".join(full))


def _shared_projection(project: Path, parts: list[bytes]) -> str:
    from ..script.m5_bridge import PERMISSIONS_FILE

    roots = (Path("00_brief/evidence-pack.json"), PERMISSIONS_FILE)
    authorities = {}
    for relative in roots:
        actual = (project / relative).resolve()
        if not actual.is_relative_to(project.resolve()):
            raise ValueError("shared source authority must be project-local")
        authorities[relative.as_posix()] = _sha(actual.read_bytes()) if actual.is_file() else None
    return _sha(_canonical({"profile": "shared-without-video-timeline/v1",
                            "copy_sha256": _sha(b"\n".join(parts)), "authorities": authorities}))


def _declared_assets(project: Path) -> Dict[str, Any]:
    path = project / ASSET_MAP
    if not path.is_file():
        return {}
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    assets = document.get("assets")
    return assets if isinstance(assets, dict) else {}


def _resolve(project: Path, reference: Any) -> Optional[Path]:
    if not isinstance(reference, str) or not reference.startswith("project://"):
        return None
    return (project / reference[len("project://"):]).resolve()


def asset_integrity(project: Path) -> List[Dict[str, str]]:
    """Declared asset digests against the bytes on disk.

    Only files that exist are compared. A clean checkout intentionally carries no
    media, and a missing file is a composition problem rather than a review
    problem, so the two are reported separately instead of being folded together.
    """
    drift: List[Dict[str, str]] = []
    for asset_id, record in sorted(_declared_assets(project).items()):
        if not isinstance(record, dict):
            continue
        declared = record.get("sha256")
        path = _resolve(project, record.get("path"))
        if not declared or path is None or not path.is_file():
            continue
        actual = _sha(path.read_bytes())
        if actual != declared:
            drift.append({"asset_id": asset_id, "path": str(record.get("path")),
                          "declared_sha256": declared, "actual_sha256": actual})
    return drift


def missing_assets(project: Path) -> List[Dict[str, str]]:
    """Declared assets whose file is absent. Composition must refuse these."""
    absent: List[Dict[str, str]] = []
    for asset_id, record in sorted(_declared_assets(project).items()):
        if not isinstance(record, dict):
            continue
        path = _resolve(project, record.get("path"))
        if path is None:
            continue
        if not path.is_file():
            absent.append({"asset_id": asset_id, "path": str(record.get("path"))})
    return absent


def load(project: Path) -> Optional[Dict[str, Any]]:
    path = project / RECORD
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {"schema": SCHEMA, "status": "UNREADABLE"}


def status(project: Path) -> Dict[str, Any]:
    """The standard exact per-medium review gate."""
    return _status(project)


def _status(project: Path, *, shared_projection: str | None = None) -> Dict[str, Any]:
    full, scoped = _copy_parts(project)
    fingerprint = _sha(b"\n".join(full))
    record = load(project)
    drift = asset_integrity(project)
    if record is None:
        return {"schema": GATE_SCHEMA, "ok": False, "state": "NOT_REVIEWED",
                "copy_sha256": fingerprint, "asset_drift": drift,
                "remedy": _remedy(project),
                "detail": "no receipts/script-review.json"}
    if not isinstance(record, dict) or record.get("status") not in STATUSES:
        return {"schema": GATE_SCHEMA, "ok": False, "state": "NOT_REVIEWED",
                "copy_sha256": fingerprint, "asset_drift": drift,
                "remedy": _remedy(project),
                "detail": f"unrecognised review record {record!r}"[:300]}
    # A decision is only a decision if a person made it. The record has to be
    # the current schema and name the reviewer, the opinion and the time; a
    # matching hash alone is not an approval.
    reviewer = record.get("reviewer")
    opinion = record.get("opinion")
    reviewed_at = record.get("reviewed_at")
    if (record.get("schema") != SCHEMA
            or not isinstance(reviewer, str) or not reviewer.strip()
            or not isinstance(opinion, str) or not opinion.strip()
            or not isinstance(reviewed_at, str) or not reviewed_at.strip()):
        return {"schema": GATE_SCHEMA, "ok": False, "state": "INVALID_RECORD",
                "copy_sha256": fingerprint, "asset_drift": drift,
                "remedy": _remedy(project),
                "detail": "the review record is not a current copy-review/v1 record "
                          "bound to a named reviewer, a written opinion and a "
                          "review time"}
    if shared_projection is not None:
        if not _is_sha256(record.get("copy_sha256")) or not _is_sha256(shared_projection):
            return {"schema": GATE_SCHEMA, "ok": False, "state": "INVALID_RECORD",
                    "copy_sha256": fingerprint, "asset_drift": drift, "remedy": _remedy(project),
                    "detail": "invalid named shared-copy review fingerprint"}
        try:
            same_shared_copy = (record.get(SHARED_PROJECTION)
                                == _shared_projection(project, scoped) == shared_projection)
        except (ValueError, OSError, RuntimeError):
            same_shared_copy = False
        if not same_shared_copy:
            return {"schema": GATE_SCHEMA, "ok": False, "state": "STALE",
                    "copy_sha256": fingerprint, "asset_drift": drift, "remedy": _remedy(project),
                    "detail": "the approved shared copy or its source authority differs"}
    if record.get("copy_sha256") != fingerprint and shared_projection is None:
        return {"schema": GATE_SCHEMA, "ok": False, "state": "STALE",
                "copy_sha256": fingerprint, "reviewed_sha256": record.get("copy_sha256"),
                "asset_drift": drift, "remedy": _remedy(project),
                "detail": "the copy changed after it was reviewed"}
    if ("evidence_pack_sha256" in record
            and record["evidence_pack_sha256"] != evidence_pack_sha256(project)):
        return {"schema": GATE_SCHEMA, "ok": False, "state": "STALE",
                "copy_sha256": fingerprint, "asset_drift": drift,
                "remedy": _remedy(project),
                "detail": "the evidence pack changed after the copy and pack were reviewed"}
    if record["status"] != "APPROVED":
        return {"schema": GATE_SCHEMA, "ok": False, "state": "CHANGES_REQUESTED",
                "copy_sha256": fingerprint, "reviewer": record.get("reviewer"),
                "opinion": record.get("opinion"), "asset_drift": drift,
                "remedy": _remedy(project),
                "detail": "the reviewer asked for changes"}
    if drift:
        return {"schema": GATE_SCHEMA, "ok": False, "state": "ASSET_DRIFT",
                "copy_sha256": fingerprint, "reviewer": record.get("reviewer"),
                "asset_drift": drift, "remedy": _remedy(project),
                "detail": "declared asset digests no longer match the files on disk"}
    return {"schema": GATE_SCHEMA, "ok": True, "state": "APPROVED",
            "copy_sha256": fingerprint, "asset_drift": [],
            "reviewer": record.get("reviewer"),
            "opinion": record.get("opinion"), "reviewed_at": record.get("reviewed_at")}


def require_approved(project: Path) -> Dict[str, Any]:
    """Return the gate when approved; raise :class:`CopyReviewRequired` otherwise."""
    gate = status(project)
    if gate["ok"]:
        return gate
    raise CopyReviewRequired(
        f"copy review gate: {gate['state']} — {gate.get('detail', '')}".strip(),
        gate.get("remedy", ""))


def is_brief_driven(project: Path) -> bool:
    """Whether the project entered through the content router.

    A router project carries ``00_brief/brief.json``. The flag exists because
    the router chain has a copy that only exists after the brief bridge has
    written ``script/script.json`` and ``script/claims.json``: the review must
    cover those files, so the gate belongs after the conversion and before
    narration, not at the draft.
    """
    return (Path(project) / "00_brief" / "brief.json").is_file()


def require_if_brief_driven(project: Path) -> Optional[Dict[str, Any]]:
    """Enforce copy review for router projects; leave legacy projects alone.

    Historical M5 samples were produced before this gate existed and carry no
    router brief. Silently exempting them forever would be a hole, so the
    exemption is keyed to the absence of the brief, which a router project
    always has.
    """
    if not is_brief_driven(project):
        return None
    gate = require_approved(project)
    from . import shared_copy
    if (Path(project) / shared_copy.VIDEO_RECORD).exists():
        try:
            lineage = shared_copy.verify_video_production(shared_copy.repository_root(), project)
        except shared_copy.SharedCopyError as exc:
            raise CopyReviewRequired(str(exc), "Re-review and rebind shared copy") from None
        gate = {**gate, "shared_copy_id": lineage["shared_copy_id"]}
    return gate


def evidence_pack_sha256(project: Path) -> str | None:
    """Exact pack reviewed alongside the copy; not a substitute for source checks."""
    pack = project / "00_brief" / "evidence-pack.json"
    return _sha(pack.read_bytes()) if pack.is_file() else None


def decide(project: Path, *, status_value: str, reviewer: str, opinion: str,
           reviewed_at: str) -> Dict[str, Any]:
    """Write a review record bound to the current copy fingerprint."""
    if status_value not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    if not reviewer.strip():
        raise ValueError("a review needs a named reviewer")
    if not opinion.strip():
        raise ValueError("a review needs a written opinion; 'looks fine' is not a record")
    full, scoped = _copy_parts(project)
    record = {
        "schema": SCHEMA,
        "status": status_value,
        "reviewer": reviewer.strip(),
        "opinion": opinion.strip(),
        "reviewed_at": reviewed_at,
        "copy_sha256": copy_fingerprint(project),
        "evidence_pack_sha256": evidence_pack_sha256(project),
    }
    from . import preresearch
    if status_value == "APPROVED" and (project / preresearch.INTENT_FILE).exists():
        research = preresearch.check(project)
        if not research.get('ok'):
            raise ValueError("SIGNED_AUTHOR_DIRECTION_REQUIRED")
        record["research_sha256"] = research["artifacts_sha256"]
        if research.get("intent_bound_to_brief") is True:
            # Reuse the existing project-local signed intent reader; never
            # infer a shared VIDEO role from graphic files or a bare receipt.
            raw = preresearch._read_bytes(project, preresearch.INTENT_FILE)
            intent = json.loads(raw) if raw else {}
            if isinstance(intent, dict) and intent.get("target_pipeline") == "VIDEO":
                record[SHARED_PROJECTION] = _shared_projection(project, scoped)
    path = project / RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


#: Delivery projects carry a root ``brief.json`` plus ``article.md`` (and, for
#: the legacy Weibo layout, ``weibo-post.json``). They are fingerprinted by the
#: delivery helpers below so the historical video/graphic ``_copy_parts``
#: fingerprint above stays byte-identical for every existing project.
DELIVERY_COPY_FILES = (Path("brief.json"), Path("article.md"), Path("weibo-post.json"))
DELIVERY_RECORD = Path("receipts") / "delivery-copy-review.json"


def delivery_copy_fingerprint(project: Path) -> str:
    """Fingerprint the delivery project's copy inputs, not its build outputs."""
    project = Path(project)
    parts: List[bytes] = []
    for relative in DELIVERY_COPY_FILES:
        source = project / relative
        if source.is_file():
            parts.append(b"delivery\0" + relative.as_posix().encode("utf-8") + b"\0"
                         + source.read_bytes())
    return _sha(b"\n".join(parts))


def delivery_review_status(project: Path) -> Dict[str, Any]:
    """The review gate for a delivery project's ``brief.json`` + ``article.md``."""
    project = Path(project)
    fingerprint = delivery_copy_fingerprint(project)
    path = project / DELIVERY_RECORD
    remedy = (f"python -c \"from pathlib import Path; from contentops.workflow import copy_review; "
              f"copy_review.decide_delivery(Path({str(project)!r}), status_value='APPROVED', "
              f"reviewer='<name>', opinion='<what you decided>', reviewed_at='<ISO time>')\"")
    if not path.is_file():
        return {"schema": GATE_SCHEMA, "ok": False, "state": "NOT_REVIEWED",
                "copy_sha256": fingerprint, "remedy": remedy,
                "detail": f"no {DELIVERY_RECORD.as_posix()}"}
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        record = {"schema": SCHEMA, "status": "UNREADABLE"}
    if not isinstance(record, dict) or record.get("status") not in STATUSES:
        return {"schema": GATE_SCHEMA, "ok": False, "state": "NOT_REVIEWED",
                "copy_sha256": fingerprint, "remedy": remedy,
                "detail": f"unrecognised delivery review record {record!r}"[:300]}
    reviewer = record.get("reviewer")
    opinion = record.get("opinion")
    reviewed_at = record.get("reviewed_at")
    if (record.get("schema") != SCHEMA
            or not isinstance(reviewer, str) or not reviewer.strip()
            or not isinstance(opinion, str) or not opinion.strip()
            or not isinstance(reviewed_at, str) or not reviewed_at.strip()):
        return {"schema": GATE_SCHEMA, "ok": False, "state": "INVALID_RECORD",
                "copy_sha256": fingerprint, "remedy": remedy,
                "detail": "the delivery review record needs a named reviewer, a written "
                          "opinion and a review time"}
    if record.get("copy_sha256") != fingerprint:
        return {"schema": GATE_SCHEMA, "ok": False, "state": "STALE",
                "copy_sha256": fingerprint, "reviewed_sha256": record.get("copy_sha256"),
                "remedy": remedy, "detail": "the delivery copy changed after it was reviewed"}
    if record["status"] != "APPROVED":
        return {"schema": GATE_SCHEMA, "ok": False, "state": "CHANGES_REQUESTED",
                "copy_sha256": fingerprint, "reviewer": record.get("reviewer"),
                "opinion": record.get("opinion"), "remedy": remedy,
                "detail": "the reviewer asked for changes"}
    return {"schema": GATE_SCHEMA, "ok": True, "state": "APPROVED",
            "copy_sha256": fingerprint, "reviewer": record.get("reviewer"),
            "opinion": record.get("opinion"), "reviewed_at": record.get("reviewed_at")}


def decide_delivery(project: Path, *, status_value: str, reviewer: str, opinion: str,
                    reviewed_at: str) -> Dict[str, Any]:
    """Record a human decision bound to the delivery copy fingerprint."""
    if status_value not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    if not reviewer.strip():
        raise ValueError("a review needs a named reviewer")
    if not opinion.strip():
        raise ValueError("a review needs a written opinion; 'looks fine' is not a record")
    record = {
        "schema": SCHEMA,
        "scope": "delivery",
        "status": status_value,
        "reviewer": reviewer.strip(),
        "opinion": opinion.strip(),
        "reviewed_at": reviewed_at,
        "copy_sha256": delivery_copy_fingerprint(project),
        "files": {
            relative.as_posix(): _sha((Path(project) / relative).read_bytes())
            for relative in DELIVERY_COPY_FILES
            if (Path(project) / relative).is_file()
        },
    }
    path = Path(project) / DELIVERY_RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


#: Readable aliases for callers that name the delivery helpers explicitly.
delivery_status = delivery_review_status
record_delivery_review = decide_delivery


def _remedy(project: Path) -> str:
    return (f"python scripts/copy_review.py {project.as_posix()} "
            "--approve --reviewer <name> --opinion \"<what you decided>\" --confirm")
