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
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = "contentops.copy-review/v1"
GATE_SCHEMA = "contentops.copy-gate/v1"
RECORD = Path("receipts") / "script-review.json"
STATUSES = ("APPROVED", "CHANGES_REQUESTED")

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
SOURCE_PATHS = (Path("motion") / "timeline.json",)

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


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def copy_fingerprint(project: Path) -> str:
    """A digest of what the copy *says*, stable across builds."""
    script = project / "script"
    parts: List[bytes] = []
    for name in SOURCE_FILES:
        source = script / name
        if source.is_file():
            parts.append(b"script\0" + name.encode("utf-8") + b"\0" + source.read_bytes())
    for caption in sorted(script.glob("*.srt")):
        parts.append(b"srt\0" + caption.name.encode("utf-8") + b"\0" + caption.read_bytes())
    for relative in SOURCE_PATHS:
        source = project / relative
        if source.is_file():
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
    return _sha(b"\n".join(parts))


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
    """Everything a caller needs to explain the gate, without raising."""
    fingerprint = copy_fingerprint(project)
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
    if record.get("copy_sha256") != fingerprint:
        return {"schema": GATE_SCHEMA, "ok": False, "state": "STALE",
                "copy_sha256": fingerprint, "reviewed_sha256": record.get("copy_sha256"),
                "asset_drift": drift, "remedy": _remedy(project),
                "detail": "the copy changed after it was reviewed"}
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


def decide(project: Path, *, status_value: str, reviewer: str, opinion: str,
           reviewed_at: str, graphic_bundle: Optional[Dict[str, Any]] = None,
           bundle_binding: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Write a review record bound to the current copy fingerprint."""
    if status_value not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    if not reviewer.strip():
        raise ValueError("a review needs a named reviewer")
    if not opinion.strip():
        raise ValueError("a review needs a written opinion; 'looks fine' is not a record")
    record = {
        "schema": SCHEMA,
        "status": status_value,
        "reviewer": reviewer.strip(),
        "opinion": opinion.strip(),
        "reviewed_at": reviewed_at,
        "copy_sha256": copy_fingerprint(project),
    }
    if graphic_bundle is not None:
        record["graphic_bundle_approval"] = graphic_bundle
    if bundle_binding is not None:
        record["bundle_approval"] = bundle_binding
    _persist(project / RECORD, record, project)
    return record


def _persist(path: Path, document: Dict[str, Any], project: Path) -> None:
    """Publish one receipt atomically within the project, never via a symlink."""
    if (path.is_symlink() or project.resolve() not in path.resolve().parents):
        raise ValueError("review receipt lies outside the project")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".copy-review-",
                                     delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write((json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        except Exception:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _asset_binding(project: Path, bundle: Dict[str, Any], repo_root: Path,
                   fmt: str) -> str:
    from contentops.content_kernel.review_evidence import inside
    from contentops.graphic.package import _cover, _images
    import hashlib

    refs = set()
    for values in (bundle.get("assets") or {}).values():
        if not isinstance(values, list):
            raise ValueError("Bundle asset references must be lists")
        for value in values:
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Bundle asset references must be non-empty strings")
            refs.add(value)
    graphic_assets = None
    if fmt == "GRAPHIC_TEXT":
        graphic_file = project / "graphic-input.json"
        if not graphic_file.is_file():
            raise ValueError("the graphic input and its draft are required before approval")
        data = json.loads(graphic_file.read_text(encoding="utf-8"))
        graphic_assets = {"body": _images(project, data.get("images"), repo_root),
                          "cover": _cover(project, data.get("cover"), repo_root)}
        if not isinstance(data.get("draft"), str):
            raise ValueError("the graphic draft path must be present")
        refs.add(data["draft"])
    else:
        for value in _declared_assets(project).values():
            if not isinstance(value, dict) or not isinstance(value.get("path"), str):
                raise ValueError("declared video assets need known local paths")
            refs.add(value["path"])
        storyboard = project / "script" / "storyboard.json"
        if storyboard.is_file():
            board = json.loads(storyboard.read_text(encoding="utf-8"))
            for shot in board.get("shots") or []:
                for kind in ("image", "video"):
                    if shot.get(kind):
                        refs.add(shot[kind])
    files = {}
    for value in sorted(refs):
        if value.startswith("repo://"):
            path = inside(repo_root, value.removeprefix("repo://"))
        else:
            path = inside(project, value.removeprefix("project://"))
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1 << 20), b""):
                digest.update(chunk)
        files[value] = digest.hexdigest()
    return _sha(_canonical({"files": files, "graphic_assets": graphic_assets}))


def _bundle_approval_identity(project: Path, approved: Dict[str, Any], *,
                              repo_root: Path, account: str, fmt: str) -> Dict[str, Any]:
    from contentops.content_kernel.handoff import FORMATS, bundle_digest
    from contentops.content_kernel.review_evidence import project_document
    from contentops.workflow import preresearch

    project = project.resolve()
    if fmt not in FORMATS or account not in (approved.get("account_treatments") or {}):
        raise ValueError("Bundle review needs a compatible format and account treatment")
    research = preresearch.require(project)
    intent = json.loads((project / preresearch.INTENT_FILE).read_text(encoding="utf-8"))
    if intent.get("target_pipeline") != fmt:
        raise ValueError("signed research and Bundle review format differ")
    if fmt == "VIDEO" and not (project / "script" / "master.md").is_file():
        raise ValueError("review the video script before creating its handoff")
    return {
        "project_slug": project.name,
        "account": account,
        "format": fmt,
        "bundle_sha256": bundle_digest(approved),
        "copy_sha256": copy_fingerprint(project),
        "research_sha256": research["artifacts_sha256"],
        "evidence_sha256": _sha(_canonical(project_document(project, approved))),
        "assets_sha256": _asset_binding(project, approved, repo_root, fmt),
    }


def decide_bundle(project: Path, bundle_path: Path, *, reviewer: str, opinion: str,
                  reviewed_at: str, repo_root: Path, account: str, fmt: str,
                  graphic: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Bind the existing named copy decision to a specific Bundle and its current inputs."""
    from contentops.content_kernel.bundle import load_bundle, validate_bundle

    project, repo_root = project.resolve(), repo_root.resolve()
    if bundle_path.is_symlink():
        raise ValueError("a Bundle review cannot follow a symbolic link")
    path = bundle_path.resolve()
    if project not in path.parents and repo_root not in path.parents:
        raise ValueError("Bundle must be in the current project or repository")
    bundle = load_bundle(path)
    if bundle.get("status") != "approved" and not (
            bundle.get("status") == "draft" and path == project / "bundle.json"):
        raise ValueError("external Bundles must already be approved by Strategy")
    approved = {**bundle, "status": "approved"}
    problems = validate_bundle(approved)
    if problems:
        raise ValueError("invalid Bundle: " + "; ".join(problems))
    identity = _bundle_approval_identity(project, approved, repo_root=repo_root,
                                         account=account, fmt=fmt)
    record = decide(project, status_value="APPROVED", reviewer=reviewer, opinion=opinion,
                    reviewed_at=reviewed_at, graphic_bundle=graphic, bundle_binding=identity)
    if approved != bundle:
        # Interruption between these two records fails closed (both are checked).
        _persist(path, approved, project)
    return record


def require_bundle(project: Path, bundle: Dict[str, Any], *, repo_root: Path,
                   account: str, fmt: str) -> Dict[str, Any]:
    gate = require_approved(project)
    stored = (load(project) or {}).get("bundle_approval")
    if not isinstance(stored, dict):
        raise ValueError("record a named review for this Bundle before its formal handoff")
    current = _bundle_approval_identity(project, bundle, repo_root=repo_root,
                                        account=account, fmt=fmt)
    if stored != current or stored["copy_sha256"] != gate["copy_sha256"]:
        raise ValueError("Bundle approval no longer matches the copy, reviewed evidence or assets")
    return stored


def _graphic_approval_identity(project: Path, approved_bundle: Dict[str, Any],
                               repo_root: Path) -> Dict[str, Any]:
    """Reuse the copy reviewer; bind project, exact approved Bundle and real asset bytes."""
    from contentops.content_kernel.handoff import bundle_digest
    from contentops.graphic.package import _cover, _images, _inside
    from contentops.workflow import preresearch

    project = Path(project).resolve()
    research = preresearch.check(project)
    if not research["ok"]:
        raise ValueError(f"PRECOPY_RESEARCH_REQUIRED: {research['state']}")
    source = approved_bundle.get("source") or {}
    refs = source.get("source_refs") or []
    permissions = source.get("permission_refs") or []
    if (not refs or not isinstance(permissions, list)
            or any(not any(isinstance(permission, str)
                           and permission.startswith(ref + "#")
                           and permission.rsplit("#", 1)[-1].strip() not in ("", "review-required")
                           for permission in permissions) for ref in refs)):
        raise ValueError("GRAPHIC_SOURCE_PERMISSION_REQUIRED: complete the draft's source review")
    graphic = json.loads((project / "graphic-input.json").read_text(encoding="utf-8"))
    accounts = approved_bundle.get("account_treatments") or {}
    account = graphic.get("account")
    treatment = accounts.get(account) or {}
    brief = json.loads((project / "00_brief" / "brief.json").read_text(encoding="utf-8"))
    intent = brief.get("intent") or {}
    if (not treatment or not treatment.get("strategy_account")
            or intent.get("account_id") != treatment["strategy_account"]
            or intent.get("target_pipeline") != "GRAPHIC_TEXT"):
        raise ValueError("GRAPHIC_BUNDLE_IDENTITY_MISMATCH: brief, graphic input and Bundle must agree")
    draft, _ = _inside(project, graphic.get("draft"), "draft", repo_root)
    images = _images(project, graphic.get("images"), repo_root)
    cover = _cover(project, graphic.get("cover"), repo_root)
    return {
        "project_slug": project.name,
        "account": account,
        "bundle_id": approved_bundle.get("bundle_id"),
        "bundle_sha256": bundle_digest(approved_bundle),
        "graphic_input_sha256": _sha((project / "graphic-input.json").read_bytes()),
        "draft_sha256": _sha(draft.read_bytes()),
        "research_sha256": _sha((project / preresearch.RECEIPT).read_bytes()),
        "assets_sha256": _sha(_canonical({"body": images, "cover": cover})),
    }


def decide_graphic_bundle(project: Path, *, reviewer: str, opinion: str,
                          reviewed_at: str, repo_root: Path) -> Dict[str, Any]:
    """Owner-confirmed continuation of the existing review, not a second approval."""
    from contentops.content_kernel.bundle import load_bundle, validate_bundle

    project = Path(project).resolve()
    path = project / "bundle.json"
    if path.is_symlink() or not reviewer.strip() or not opinion.strip():
        raise ValueError("GRAPHIC_BUNDLE_APPROVAL_INVALID: use the project Bundle and a named reviewer")
    bundle = load_bundle(path)
    if bundle.get("status") not in {"draft", "approved"}:
        raise ValueError("GRAPHIC_BUNDLE_APPROVAL_INVALID: only draft or approved may be reviewed")
    approved = {**bundle, "status": "approved"}
    problems = validate_bundle(approved)
    if problems:
        raise ValueError("GRAPHIC_BUNDLE_INVALID: " + "; ".join(problems))
    binding = _graphic_approval_identity(project, approved, repo_root)
    return decide_bundle(project, path, reviewer=reviewer, opinion=opinion,
                         reviewed_at=reviewed_at, repo_root=repo_root,
                         account=binding["account"], fmt="GRAPHIC_TEXT", graphic=binding)


def require_graphic_bundle(project: Path, bundle: Dict[str, Any], *,
                           account: str, project_slug: str, repo_root: Path) -> None:
    gate = require_approved(project)
    record = load(project) or {}
    binding = record.get("graphic_bundle_approval")
    current = _graphic_approval_identity(project, bundle, repo_root)
    if (gate.get("state") != "APPROVED" or current["account"] != account
            or current["project_slug"] != project_slug or binding != current):
        raise ValueError("GRAPHIC_BUNDLE_APPROVAL_STALE: review the exact Bundle, copy and assets again")


def _remedy(project: Path) -> str:
    return (f"python scripts/copy_review.py {project.as_posix()} "
            "--approve --reviewer <name> --opinion \"<what you decided>\" --confirm")
