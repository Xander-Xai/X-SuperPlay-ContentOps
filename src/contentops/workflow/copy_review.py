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
from datetime import datetime
from pathlib import Path, PureWindowsPath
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
                "claim-map.json", "assets.json", "cut-plan.json", "platform-copy.json")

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


def _graphic_source_bytes(project: Path, reference: Any, *,
                          allow_repo: bool, limit: int) -> str | None:
    """Bind actual safe source bytes; never hash an arbitrary host path."""
    if not isinstance(reference, str) or not reference.strip():
        return None
    project = project.resolve()
    label = reference.strip()
    base = project
    if label.startswith("repo://"):
        if not allow_repo:
            return None
        label = label.removeprefix("repo://")
        base = next((p for p in (project, *project.parents)
                     if (p / "config/registry/platforms.json").is_file()),
                    Path(__file__).resolve().parents[3])
    else:
        label = label.removeprefix("project://")
    rel = PureWindowsPath(label)
    if (not label or rel.anchor or ".." in rel.parts or not rel.parts
            or ":" in label or any(ord(c) < 32 or ord(c) == 127 for c in label)):
        return None
    try:
        base = base.resolve()
        path = base.joinpath(*rel.parts).resolve()
        if not path.is_relative_to(base) or not path.is_file() or path.stat().st_size > limit:
            return None
        h = hashlib.sha256()
        total = 0
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                total += len(block)
                if total > limit:
                    return None
                h.update(block)
        return h.hexdigest()
    except (OSError, ValueError, RuntimeError):
        return None


def _graphic_source_assets(project: Path) -> bytes | None:
    """Graphic-only authority over the declared draft, selected images and review files.

    The inventory JSON already binds IDs, role and order. Binding the actual
    file bytes as well makes a same-path image or rights replacement stale.
    No graphic input means no extra part, preserving every video fingerprint.
    """
    data_path = project / "graphic-input.json"
    if not data_path.is_file():
        return None
    try:
        data = json.loads(data_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    from contentops.publish.x_image import MAX_IMAGE_BYTES
    from contentops.graphic.package import MAX_DRAFT_BYTES, MAX_RIGHTS_REVIEW_BYTES
    images = data.get("images")
    rows = []
    for row in images if isinstance(images, list) else []:
        item = row if isinstance(row, dict) else {}
        rights = item.get("rights") or {}
        rows.append({
            "image_sha256": _graphic_source_bytes(project, item.get("path"),
                                                   allow_repo=True, limit=MAX_IMAGE_BYTES),
            "rights_sha256": _graphic_source_bytes(project,
                                                    rights.get("review_evidence") if isinstance(rights, dict) else None,
                                                    allow_repo=False, limit=MAX_RIGHTS_REVIEW_BYTES),
        })
    # The conventional draft.md is already a direct input to _copy_parts.
    # A declared alternative path must bind its actual bytes just as strictly.
    draft = data.get("draft")
    alternate = isinstance(draft, str) and draft not in ("draft.md", "project://draft.md")
    if not rows and not alternate:
        return None
    return b"graphic-source-assets/v1\0" + _canonical({
        "images": rows,
        "alternate_draft_sha256": _graphic_source_bytes(
            project, draft, allow_repo=True, limit=MAX_DRAFT_BYTES) if alternate else None,
    })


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
    graphic_assets = _graphic_source_assets(project)
    if graphic_assets is not None:
        parts.append(graphic_assets)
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
    """The standard review gate, plus creator POV for router-created projects."""
    gate = _status(project)
    project = Path(project)
    # Creator grill is mandatory for router-created projects. Older approved
    # M5 projects can also carry research folders, but were not authored under
    # this gate and must keep their historical review state intact.
    if is_brief_driven(project):
        from contentops.workflow import creator_grill

        grill = creator_grill.check_creator_grill(project, research_project=project)
        gate["creator_grill"] = grill
        if not grill.get("ok"):
            gate.update({
                "ok": False,
                "state": "CREATOR_GRILL_REQUIRED",
                "blockers": [f"CREATOR_GRILL_REQUIRED:{grill.get('status') or 'BLOCKED'}"],
                "detail": "; ".join(grill.get("blockers") or []),
            })
    return gate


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
BATCH_REVIEW_SCHEMA = "contentops.batch-review/v1"
BATCH_REVIEW_RECORD = Path("receipts") / "batch-review.json"
DELIVERY_REVIEW_PROFILE = "delivery-semantic/v2"

#: Brief fields whose change alters editorial meaning (and therefore must
#: invalidate a human review). Formatting/meta tweaks such as tag ordering,
#: whitespace, or ``recommended_tags`` intentionally do not expire approval.
DELIVERY_SEMANTIC_FIELDS = (
    "platform",
    "account_slug",
    "content_id",
    "language",
    "post_copy",
    "pillar",
    "title",
    "digest",
    "lead",
    "feed_post",
    "cover_title",
    "cover_subtitle",
    "highlights",
    "ai_assistance",
    "proof_grade",
    "label",
    "creator_grill_required",
    "upstream_review_required",
    "required_gates",
)


def delivery_copy_fingerprint(project: Path) -> str:
    """Fingerprint the delivery project's exact copy input bytes."""
    project = Path(project)
    parts: List[bytes] = []
    relative_files = list(DELIVERY_COPY_FILES)
    for folder in ("posts", "longform"):
        relative_files.extend(
            path.relative_to(project) for path in sorted((project / folder).glob("*.json")) if path.is_file()
        )
    for relative in relative_files:
        source = project / relative
        if source.is_file() and project.resolve() in source.resolve().parents:
            parts.append(b"delivery\0" + relative.as_posix().encode("utf-8") + b"\0"
                         + source.read_bytes())
    return _sha(b"\n".join(parts))


def _hash_local_asset(project: Path, ref: Any) -> Optional[str]:
    if not isinstance(ref, str) or not ref.strip():
        return None
    raw = ref.strip()
    if raw.startswith(("http://", "https://", "data:")):
        return raw
    candidate = Path(raw) if Path(raw).is_absolute() else (project / raw)
    try:
        resolved = candidate.resolve()
        if resolved.is_file() and (resolved == project.resolve() or project.resolve() in resolved.parents):
            return _sha(resolved.read_bytes())
    except OSError:
        return None
    return None


def _legacy_delivery_semantic_fingerprint(project: Path, brief: Dict[str, Any]) -> str:
    """Reproduce the recorded v1 digest for previously reviewed inputs."""
    project = Path(project).resolve()
    meta = brief

    semantic_meta: Dict[str, Any] = {}
    for key in DELIVERY_SEMANTIC_FIELDS:
        if key in meta:
            val = meta[key]
            if isinstance(val, str):
                semantic_meta[key] = " ".join(val.split())
            elif isinstance(val, list):
                semantic_meta[key] = [" ".join(str(x).split()) if isinstance(x, str) else x for x in val]
            else:
                semantic_meta[key] = val

    article_text = ""
    post_copy = meta.get("post_copy")
    if isinstance(post_copy, dict) and isinstance(post_copy.get("parts"), list):
        article_text = "\n".join(str(part) for part in post_copy["parts"])
    article_path = project / str(meta.get("article_path") or "article.md")
    if not article_text and project in article_path.resolve().parents and article_path.is_file():
        raw_lines = article_path.read_text(encoding="utf-8").replace("\r\n", "\n").splitlines()
        article_text = "\n".join(line.rstrip() for line in raw_lines).strip()

    assets: Dict[str, Optional[str]] = {}
    cover_val = meta.get("cover")
    cover_ref = cover_val.get("path") if isinstance(cover_val, dict) else cover_val
    if cover_ref:
        assets["cover"] = _hash_local_asset(project, cover_ref)
    else:
        for default_cover in ("assets/cover-235.png", "assets/cover-16x9.png", "assets/cover-169.png"):
            if (project / default_cover).is_file():
                assets[default_cover] = _sha((project / default_cover).read_bytes())
                break
    for idx, item in enumerate(meta.get("images") or []):
        ref = item.get("path") if isinstance(item, dict) else item
        if ref:
            assets[f"image:{idx}"] = _hash_local_asset(project, ref)
    image = meta.get("image")
    if isinstance(image, dict) and image.get("path"):
        assets["image"] = _hash_local_asset(project, image["path"])

    payload = {
        "profile": "delivery-semantic/v1",
        "meta": semantic_meta,
        "article": article_text,
        "assets": assets,
    }
    return _sha(_canonical(payload))


def _current_visual_contract(project: Path, brief: Optional[Dict[str, Any]] = None) -> bool:
    """Whether this delivery carries the current declared visual-evidence contract."""
    from contentops.graphic.visual_evidence import required

    if isinstance(brief, dict):
        return required(brief)
    try:
        from contentops.platforms import graphic_brief
        return required(graphic_brief.delivery_copy_metadata(project))
    except Exception:  # noqa: BLE001 - an unreadable target has no visual contract
        return False


def delivery_semantic_fingerprint(project: Path, brief: Optional[Dict[str, Any]] = None) -> str:
    """Bind the selected copy, the delivery format and every referenced visual."""
    from contentops.platforms import graphic_brief

    project = Path(project).resolve()
    doc = brief if isinstance(brief, dict) else graphic_brief.delivery_copy_metadata(project)
    fields = DELIVERY_SEMANTIC_FIELDS + (
        "format", "post_format", "subtitle", "alt_text", "sources_note", "body",
        "originality_claim", "claim_original", "original_claim", "ai_generated",
    )
    metadata = {key: doc[key] for key in fields if key in doc}
    metadata["platform"] = graphic_brief.delivery_platform(doc)
    for key in ("image", "images", "media"):
        if key in doc:
            entries = doc[key] if isinstance(doc[key], list) else [doc[key]]
            metadata[key] = [
                {field: item[field] for field in ("path", "alt", "alt_text", "role", "section") if field in item}
                if isinstance(item, dict) else item for item in entries
            ]
    text = graphic_brief.delivery_copy_text(project, doc)
    body = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    assets = [(ref, _hash_local_asset(project, ref))
              for ref in graphic_brief.delivery_image_refs(project, doc)]
    from contentops.graphic.visual_evidence import required, body_text, safe_path
    if required(doc):
        from contentops.graphic_article_images import article_image_refs
        body = "\n".join(line.rstrip() for line in body_text(project, doc).splitlines()).strip()
        for key in ("visual_evidence_required", "images", "media", "cover_evidence",
                    "cover", "image", "alt_text", "body", "facts", "format", "post_format"):
            if key in doc:
                metadata[key] = doc[key]
        for ref in sorted(set(article_image_refs(body))):
            assets.append(("body:" + ref, _hash_local_asset(project, ref)))
        entries = [*list(doc.get("images") or []), *list(doc.get("media") or [])]
        for key in ("image", "cover_evidence"):
            if isinstance(doc.get(key), dict):
                entries.append(doc[key])
        for index, item in enumerate(entries):
            if not isinstance(item, dict):
                continue
            visual_path = safe_path(project, item.get("path"))
            assets.append((f"visual:{index}", _sha(visual_path.read_bytes())
                           if visual_path and visual_path.is_file() else None))
            rights = item.get("rights") if isinstance(item.get("rights"), dict) else {}
            receipt = safe_path(project, rights.get("review_evidence"))
            assets.append((f"rights:{index}", _sha(receipt.read_bytes())
                           if receipt and receipt.is_file() else None))
    return _sha(_canonical({
        "profile": DELIVERY_REVIEW_PROFILE,
        "meta": metadata,
        "article": body,
        "assets": assets,
    }))


def _review_match(project: Path, record: Dict[str, Any], doc: Dict[str, Any],
                  semantic_sha: str, exact_sha: str) -> Optional[str]:
    profile = record.get("semantic_profile")
    expected = record.get("semantic_sha256")
    if profile:
        return "semantic" if profile == DELIVERY_REVIEW_PROFILE and expected == semantic_sha else None
    if _current_visual_contract(project, doc):
        # A visual-evidence target cannot ride on a legacy exact-bytes or
        # semantic-v1 record; image, rights and placement bytes are bound.
        return None

    from contentops.platforms import graphic_brief

    # Legacy decisions did not bind longform copy or newly discovered media.
    refs = graphic_brief.delivery_image_refs(project, doc)
    body = doc.get("body")
    if isinstance(body, dict) or doc.get("media"):
        return None
    if expected:
        declared = {graphic_brief._norm_cover(doc.get("cover")),
                    graphic_brief._norm_cover(doc.get("image"))}
        declared.update(item["path"] for item in graphic_brief._norm_images(doc.get("images")))
        if not doc.get("cover"):
            default_cover = next((ref for ref in ("assets/cover-235.png", "assets/cover-16x9.png",
                                                  "assets/cover-169.png") if (project / ref).is_file()), "")
            declared.add(default_cover)
        if set(refs).issubset(declared) and expected == _legacy_delivery_semantic_fingerprint(project, doc):
            return "legacy_semantic"
        return None
    if (not refs and doc.get("article_path") in (None, "", "article.md")
            and record.get("copy_sha256") == exact_sha):
        return "exact"
    return None


def _batch_review_candidates(project: Path, brief: Optional[Dict[str, Any]] = None,
                             root: Optional[Path] = None) -> List[Path]:
    project = Path(project).resolve()
    candidates: List[Path] = []
    if isinstance(brief, dict):
        upstream = brief.get("upstream")
        if isinstance(upstream, dict) and upstream.get("batch_review"):
            br = Path(str(upstream["batch_review"]))
            candidates.append(br.resolve() if br.is_absolute()
                              else ((Path(root).resolve() if root else project) / br).resolve())
    for parent in list(project.parents)[:3]:
        candidate = parent / BATCH_REVIEW_RECORD
        if candidate not in candidates:
            candidates.append(candidate)
    return candidates


def _lookup_batch_review(project: Path, *, semantic_sha: str, exact_sha: str,
                         brief: Optional[Dict[str, Any]] = None,
                         research_sha256: Optional[str] = None,
                         root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    project = Path(project).resolve()
    repo_root = Path(root).resolve() if root is not None else None
    for candidate in _batch_review_candidates(project, brief=brief, root=root):
        if repo_root is not None and repo_root in project.parents and repo_root not in candidate.resolve().parents:
            continue
        if not candidate.is_file():
            continue
        try:
            doc = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(doc, dict) or doc.get("schema") != BATCH_REVIEW_SCHEMA:
            continue
        reviewer = doc.get("reviewer")
        opinion = doc.get("opinion")
        reviewed_at = doc.get("reviewed_at")
        if (doc.get("status") not in STATUSES
                or not isinstance(reviewer, str) or not reviewer.strip()
                or not isinstance(opinion, str) or not opinion.strip()
                or not isinstance(reviewed_at, str) or not reviewed_at.strip()):
            continue
        targets = doc.get("targets") if isinstance(doc.get("targets"), dict) else {}
        matched = None
        for key, entry in targets.items():
            if not isinstance(entry, dict):
                continue
            target_path = Path(str(entry.get("project") or key))
            resolved_candidates: List[Path] = []
            try:
                if target_path.is_absolute():
                    resolved_candidates.append(target_path.resolve())
                else:
                    resolved_candidates.append((candidate.parents[1] / target_path).resolve())
                    if repo_root is not None:
                        resolved_candidates.append((repo_root / target_path).resolve())
            except OSError:
                continue
            if any(cand == project for cand in resolved_candidates):
                matched = entry
                break
        if matched is None:
            continue
        entry_status = str(matched.get("status") or doc.get("status"))
        bound_research = matched.get("research_sha256")
        research_changed = bool(bound_research and research_sha256 != bound_research)
        if research_changed or _review_match(project, matched, brief or {}, semantic_sha, exact_sha) is None:
            return {"schema": GATE_SCHEMA, "ok": False, "state": "STALE",
                    "scope": "batch", "copy_sha256": exact_sha, "semantic_sha256": semantic_sha,
                    "reviewed_sha256": matched.get("semantic_sha256") or matched.get("copy_sha256"),
                    "reviewed_at": reviewed_at, "reviewer": reviewer,
                    "detail": ("the approved research changed after batch review" if research_changed else
                               "the target copy changed after batch review")}
        if entry_status != "APPROVED":
            return {"schema": GATE_SCHEMA, "ok": False, "state": "CHANGES_REQUESTED",
                    "scope": "batch", "copy_sha256": exact_sha, "semantic_sha256": semantic_sha,
                    "reviewer": reviewer, "opinion": opinion, "reviewed_at": reviewed_at,
                    "batch_review_file": candidate.name,
                    "detail": "batch review requested changes for this target"}
        return {"schema": GATE_SCHEMA, "ok": True, "state": "APPROVED",
                "scope": "batch", "copy_sha256": exact_sha, "semantic_sha256": semantic_sha,
                "reviewer": reviewer, "opinion": opinion, "reviewed_at": reviewed_at,
                "batch_review_file": candidate.name}
    return None


def delivery_review_status(
    project: Path,
    brief: Optional[Dict[str, Any]] = None,
    *,
    research_sha256: Optional[str] = None,
    root: Optional[Path] = None,
) -> Dict[str, Any]:
    """The review gate for a delivery project's ``brief.json`` + ``article.md``."""
    from contentops.platforms import graphic_brief

    project = Path(project)
    doc = brief if isinstance(brief, dict) else graphic_brief.delivery_copy_metadata(project.resolve())
    fingerprint = delivery_copy_fingerprint(project)
    semantic_sha = delivery_semantic_fingerprint(project, brief=doc)
    path = project / DELIVERY_RECORD
    batch_hit = _lookup_batch_review(
        project, semantic_sha=semantic_sha, exact_sha=fingerprint, brief=doc,
        research_sha256=research_sha256, root=root)
    remedy = (
        f"python scripts/copy_review.py --delivery {project.as_posix()} "
        "--approve --reviewer <name> --opinion \"<what you decided>\" --confirm"
    )
    if not path.is_file():
        if batch_hit is not None:
            return {**batch_hit, "source_record": batch_hit.get("batch_review_file"),
                    "remedy": "" if batch_hit["ok"] else remedy}
        return {"schema": GATE_SCHEMA, "ok": False, "state": "NOT_REVIEWED",
                "copy_sha256": fingerprint, "semantic_sha256": semantic_sha, "remedy": remedy,
                "detail": f"no {DELIVERY_RECORD.as_posix()} or covering batch-review.json"}
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        record = {"schema": SCHEMA, "status": "UNREADABLE"}
    local_reviewed_at = record.get("reviewed_at") if isinstance(record, dict) else None

    def review_time(value: Any) -> float | None:
        if not isinstance(value, str) or not value.strip():
            return None
        try:
            return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).timestamp()
        except (ValueError, OverflowError):
            return None

    batch_time = review_time(batch_hit.get("reviewed_at")) if batch_hit else None
    local_time = review_time(local_reviewed_at)
    if batch_hit is not None and batch_time is not None and (
        local_time is None or batch_time > local_time
    ):
        return {**batch_hit, "source_record": batch_hit.get("batch_review_file"),
                "remedy": "" if batch_hit["ok"] else remedy}
    if not isinstance(record, dict) or record.get("status") not in STATUSES:
        return {"schema": GATE_SCHEMA, "ok": False, "state": "NOT_REVIEWED",
                "copy_sha256": fingerprint, "semantic_sha256": semantic_sha, "remedy": remedy,
                "scope": "delivery", "source_record": DELIVERY_RECORD.as_posix(),
                "detail": f"unrecognised delivery review record {record!r}"[:300]}
    reviewer = record.get("reviewer")
    opinion = record.get("opinion")
    reviewed_at = record.get("reviewed_at")
    if (record.get("schema") != SCHEMA
            or not isinstance(reviewer, str) or not reviewer.strip()
            or not isinstance(opinion, str) or not opinion.strip()
            or not isinstance(reviewed_at, str) or not reviewed_at.strip()):
        return {"schema": GATE_SCHEMA, "ok": False, "state": "INVALID_RECORD",
                "copy_sha256": fingerprint, "semantic_sha256": semantic_sha, "remedy": remedy,
                "scope": "delivery", "source_record": DELIVERY_RECORD.as_posix(),
                "detail": "the delivery review record needs a named reviewer, a written "
                          "opinion and a review time"}
    match = _review_match(project, record, doc, semantic_sha, fingerprint)
    bound_research = record.get("research_sha256")
    research_changed = bool(bound_research and bound_research != research_sha256)
    if match is None or research_changed:
        return {"schema": GATE_SCHEMA, "ok": False, "state": "STALE",
                "copy_sha256": fingerprint, "semantic_sha256": semantic_sha,
                "reviewed_sha256": record.get("copy_sha256"),
                "scope": "delivery", "source_record": DELIVERY_RECORD.as_posix(),
                "reviewed_at": reviewed_at,
                "remedy": remedy,
                "detail": ("the approved research changed after review" if research_changed else
                           "the delivery copy changed after it was reviewed")}
    if record["status"] != "APPROVED":
        return {"schema": GATE_SCHEMA, "ok": False, "state": "CHANGES_REQUESTED",
                "copy_sha256": fingerprint, "semantic_sha256": semantic_sha,
                "scope": "delivery", "source_record": DELIVERY_RECORD.as_posix(),
                "reviewed_at": reviewed_at,
                "reviewer": record.get("reviewer"),
                "opinion": record.get("opinion"), "remedy": remedy,
                "detail": "the reviewer asked for changes"}
    return {"schema": GATE_SCHEMA, "ok": True, "state": "APPROVED",
            "copy_sha256": fingerprint, "semantic_sha256": semantic_sha,
            "scope": "delivery", "source_record": DELIVERY_RECORD.as_posix(),
            "match_mode": match,
            "reviewer": record.get("reviewer"),
            "opinion": record.get("opinion"), "reviewed_at": record.get("reviewed_at")}


def decide_delivery(project: Path, *, status_value: str, reviewer: str, opinion: str,
                    reviewed_at: str, brief: Optional[Dict[str, Any]] = None,
                    research_sha256: Optional[str] = None) -> Dict[str, Any]:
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
        "semantic_profile": DELIVERY_REVIEW_PROFILE,
        "semantic_sha256": delivery_semantic_fingerprint(project, brief=brief),
        "files": {
            relative.as_posix(): _sha((Path(project) / relative).read_bytes())
            for relative in DELIVERY_COPY_FILES
            if (Path(project) / relative).is_file()
        },
    }
    if research_sha256:
        record["research_sha256"] = research_sha256
    path = Path(project) / DELIVERY_RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def decide_batch(
    batch_dir: Path,
    targets: List[Dict[str, Any]],
    *,
    status_value: str,
    reviewer: str,
    opinion: str,
    reviewed_at: str,
    research_sha256: Optional[str] = None,
    research_by_account: Optional[Dict[str, str]] = None,
    root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Record one signed human decision covering all active targets in a batch."""
    from contentops.platforms import graphic_brief

    if status_value not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    if not reviewer.strip():
        raise ValueError("a batch review needs a named reviewer")
    if not opinion.strip():
        raise ValueError("a batch review needs a written opinion")
    repo_root = Path(root).resolve() if root is not None else None
    target_map: Dict[str, Dict[str, Any]] = {}
    for item in targets:
        rel_project = str(item.get("project") or "").strip()
        if not rel_project:
            continue
        platform = str(item.get("platform") or "")
        account = str(item.get("account") or "")
        proj_path = Path(rel_project)
        resolved = (proj_path.resolve() if proj_path.is_absolute()
                    else ((repo_root / proj_path).resolve() if repo_root else (batch_dir / proj_path).resolve()))
        content_id = str(item.get("content_id") or "")
        brief = graphic_brief.delivery_copy_metadata(resolved, platform=platform, content_id=content_id)
        key = f"{platform}:{account}" if platform and account else rel_project
        entry: Dict[str, Any] = {
            "platform": platform,
            "account": account,
            "project": rel_project,
            "status": status_value,
            "copy_sha256": delivery_copy_fingerprint(resolved),
            "semantic_profile": DELIVERY_REVIEW_PROFILE,
            "semantic_sha256": delivery_semantic_fingerprint(resolved, brief=brief),
        }
        if research_by_account and research_by_account.get(account):
            entry["research_sha256"] = research_by_account[account]
        target_map[key] = entry
    record = {
        "schema": BATCH_REVIEW_SCHEMA,
        "scope": "batch",
        "status": status_value,
        "reviewer": reviewer.strip(),
        "opinion": opinion.strip(),
        "reviewed_at": reviewed_at,
        "research_sha256": research_sha256,
        "targets": target_map,
    }
    path = Path(batch_dir) / BATCH_REVIEW_RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


#: Readable aliases for callers that name the delivery helpers explicitly.
delivery_status = delivery_review_status
record_delivery_review = decide_delivery


def _remedy(project: Path) -> str:
    return (f"python scripts/copy_review.py {project.as_posix()} "
            "--approve --reviewer <name> --opinion \"<what you decided>\" --confirm")
