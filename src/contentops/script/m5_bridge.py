"""Turn a source-bound draft into the production contract the video chain reads.

Why this exists
---------------
The router ends at ``script/lines.json`` and ``script/claim-map.json``; the
production entry reads ``script/script.json`` and ``script/claims.json``. The
two were written months apart and never met, so a router episode could be
approved, drafted and reviewed and still have no way into the renderer.

This module is that adapter and nothing more. It converts, it does not invent:

- every line keeps the narration the draft wrote;
- a factual claim keeps its evidence, and its quote is checked against the
  saved document before the production chain is allowed to see it;
- a line with no evidence is not given a claim id, so the production channel cannot
  treat an editorial transition as a fact;
- every line must name a registered visual asset, because the chain composes from the
  asset inventory and a missing picture is a blocker, not a blank frame.

What must still be resolved
----------------------------
``script/asset-map.json`` maps each placement to a registered asset id, and
``00_brief/source-permissions.json`` states the permission for each evidence
item. The bridge refuses with the exact missing entries rather than guessing a
licence or a picture. That is the same rule the rest of the repository follows:
a named gap is honest; a default is a fabrication. An explicit unapproved
preview conversion does not set copy or publication approval.

Copy review is not enforced here because the review has to cover the copy this
bridge produces. REVIEW and STRICT enforce it at production; AUTO can render a
local draft preview while review remains pending. Publication review remains
separate, and conversion never approves the copy.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..routing import handoff
from ..evidence.source_artifact import EVIDENCE_CAPABLE_PERMISSIONS
from ..evidence.text_matching import quote_occurs
from ..media.local_assets import is_valid_local_preview_asset
from ..paths import output_root, relative_label, resolve_label

SCHEMA = "contentops.brief-m5-bridge/v1"
REFS_SCHEMA = "contentops.m5-source-refs/v1"
M5_SCRIPT_SCHEMA = "contentops.m5-script/v1"
LEDGER_SCHEMA = "contentops.claim-ledger/v1"

ASSET_MAP_FILE = Path("script") / "asset-map.json"
PERMISSIONS_FILE = Path("00_brief") / "source-permissions.json"
REFS_FILE = Path("sources") / "source-refs.json"
LINES_FILE = Path("script") / "lines.json"
CLAIM_MAP_FILE = Path("script") / "claim-map.json"
RECEIPT_FILE = Path("receipts") / "brief-to-m5.json"
PERMISSIONS_SCHEMA = "contentops.source-permissions/v1"
ASSET_MAP_SCHEMA = "contentops.asset-map/v1"

#: The claim kinds that assert something about the world. A transition or a
#: CTA is deliberately absent: it may appear in narration, never as a fact.
FACTUAL_KINDS = ("runtime", "source", "historical", "judgement")

#: A claim-map evidence path is project-relative inside a project directory.
PROJECT_PREFIX = "project://"


class BridgeBlocked(Exception):
    """The draft cannot become production input, and this is the named reason."""

    def __init__(self, code: str, detail: str, blockers: Optional[List[str]] = None) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail
        self.blockers = list(blockers or [])


def _read_json(path: Path, code: str) -> Dict[str, Any]:
    if not path.is_file():
        raise BridgeBlocked(code, f"{path.as_posix()} is missing")
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BridgeBlocked(code, f"{path.as_posix()} is unreadable: {exc}") from None
    if not isinstance(document, dict):
        raise BridgeBlocked(code, f"{path.as_posix()} is not a JSON object")
    return document


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _repo_root(module_file: Optional[Path] = None) -> Path:
    return (Path(module_file) if module_file else Path(__file__)).resolve().parents[3]


def _project_relative(project: Path, repo_root: Path) -> str:
    """The project's label, relative to the base its paths resolve against.

    A project inside the repository is labelled relative to the repository,
    which is what the receipts have always said. A project in the configured
    workspace is labelled relative to the output root, because a path outside
    the repository has no repository-relative form -- and this label is what
    lands in the receipt.
    """
    resolved = project.resolve()
    try:
        return resolved.relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        pass
    external = output_root()
    if external is not None:
        try:
            return resolved.relative_to(external).as_posix()
        except ValueError:
            pass
    raise BridgeBlocked(
        "PROJECT_OUTSIDE_REPO",
        f"{project.as_posix()} is outside the repository and the configured "
        f"output root; production assets and source refs are project-relative") from None


def _logical_path(logical: str, project: Path, root: Path) -> Path:
    """Where a logical evidence path points on this machine.

    ``project://`` names a file inside the project; ``repo://`` names a file
    in the repository. Resolving them against their own bases is what keeps
    a workspace project working without turning its evidence path into an
    absolute host path.
    """
    if logical.startswith(PROJECT_PREFIX):
        return project / logical[len(PROJECT_PREFIX):].lstrip("/")
    if logical.startswith("repo://"):
        return root / logical[len("repo://"):].lstrip("/")
    raise BridgeBlocked(
        "NON_LOGICAL_PATH",
        f"evidence path {logical!r} must be project:// or repo://")


def _permissions(project: Path) -> Dict[str, Dict[str, Any]]:
    document = _read_json(project / PERMISSIONS_FILE, "SOURCE_PERMISSIONS_MISSING")
    if document.get("schema") != PERMISSIONS_SCHEMA:
        raise BridgeBlocked(
            "SOURCE_PERMISSIONS_SCHEMA",
            f"{PERMISSIONS_FILE.as_posix()} must declare schema {PERMISSIONS_SCHEMA!r}")
    permissions = document.get("permissions")
    if not isinstance(permissions, dict):
        raise BridgeBlocked("SOURCE_PERMISSIONS_INVALID",
                            "permissions must be a mapping of evidence_id to a record")
    return permissions


def _assets(project: Path, repo_root: Path) -> Dict[str, Dict[str, Any]]:
    manifest = _read_json(project / "sources" / "assets.json", "ASSETS_MISSING")
    assets: Dict[str, Dict[str, Any]] = {}
    for raw in manifest.get("assets") or []:
        asset_id = str(raw.get("id") or "")
        if not asset_id or asset_id in assets:
            raise BridgeBlocked("ASSET_ID_INVALID",
                                "every asset needs a unique non-empty id")
        assets[asset_id] = raw
    return assets


def _asset_map(project: Path) -> Dict[str, str]:
    document = _read_json(project / ASSET_MAP_FILE, "ASSET_MAP_MISSING")
    if document.get("schema") != ASSET_MAP_SCHEMA:
        raise BridgeBlocked(
            "ASSET_MAP_SCHEMA",
            f"{ASSET_MAP_FILE.as_posix()} must declare schema {ASSET_MAP_SCHEMA!r}")
    mapping = document.get("mapping")
    if not isinstance(mapping, dict):
        raise BridgeBlocked("ASSET_MAP_INVALID",
                            "mapping must be a placement_id to asset_id object")
    return {str(key): str(value) for key, value in mapping.items()}


def build(project: Path, *, repo_root: Optional[Path] = None,
          allow_unapproved_preview: bool = False) -> Dict[str, Any]:
    """Convert the draft; return what was written. Raises BridgeBlocked."""
    project = Path(project)
    root = Path(repo_root) if repo_root else _repo_root()
    project_rel = _project_relative(project, root)

    brief = handoff.read_brief(project)
    verdict = handoff.check(brief,
                            allow_unapproved_preview=allow_unapproved_preview)
    if not verdict["ok"]:
        raise BridgeBlocked(verdict["reason"], verdict["detail"])

    lines_doc = _read_json(project / LINES_FILE, "DRAFT_MISSING")
    claim_doc = _read_json(project / CLAIM_MAP_FILE, "DRAFT_MISSING")
    beats = lines_doc.get("beats")
    claims = claim_doc.get("claims")
    if not isinstance(beats, list) or not beats:
        raise BridgeBlocked("DRAFT_EMPTY", f"{LINES_FILE.as_posix()} has no beats")
    if not isinstance(claims, list) or not claims:
        raise BridgeBlocked("DRAFT_EMPTY", f"{CLAIM_MAP_FILE.as_posix()} has no claims")

    permissions = _permissions(project)
    assets = _assets(project, root)
    mapping = _asset_map(project)

    claim_by_id = {str(claim.get("claim_id")): claim for claim in claims if isinstance(claim, dict)}
    blockers: List[str] = []
    missing_permissions: List[str] = []
    missing_assets: List[str] = []
    unmapped: List[str] = []

    # The ledger only carries claims that assert something and name evidence.
    # A claim-map claim that asserts a fact with no evidence cannot be spoken.
    ledger_claims: List[Dict[str, Any]] = []
    refs: List[Dict[str, Any]] = []
    ref_ids: Dict[str, str] = {}
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        claim_id = str(claim.get("claim_id") or "")
        kind = str(claim.get("kind") or "")
        evidence = [item for item in claim.get("evidence") or [] if isinstance(item, dict)]
        if kind not in FACTUAL_KINDS:
            if evidence:
                blockers.append(f"{claim_id}: a {kind!r} claim carries evidence, which "
                                f"the claim contract does not allow")
            continue
        if str(claim.get("support_status")) != "SUPPORTED" or not evidence:
            blockers.append(
                f"{claim_id}: a factual claim is spoken without SUPPORTED evidence; "
                f"narrow the claim or collect the material")
            continue
        artifacts: List[str] = []
        for item in evidence:
            evidence_id = str(item.get("evidence_id") or "")
            logical = str(item.get("logical_path") or "")
            if not evidence_id:
                blockers.append(f"{claim_id}: an evidence item has no evidence_id")
                continue
            permission = permissions.get(evidence_id)
            if not isinstance(permission, dict) or not permission.get("permission"):
                missing_permissions.append(evidence_id)
                continue
            value = str(permission["permission"])
            if value not in EVIDENCE_CAPABLE_PERMISSIONS:
                blockers.append(
                    f"{evidence_id}: permission {value!r} cannot back a claim; use "
                    f"{sorted(EVIDENCE_CAPABLE_PERMISSIONS)}")
                continue
            target = _logical_path(logical, project, root)
            repo_path = relative_label(target, root)
            if not target.is_file():
                blockers.append(
                    f"{evidence_id}: evidence file missing: {repo_path}")
                continue
            recorded = str(item.get("sha256") or "")
            if recorded and _sha256(target) != recorded:
                blockers.append(f"{evidence_id}: evidence bytes changed since collection")
                continue
            text = None
            try:
                text = target.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                blockers.append(
                    f"{evidence_id}: {repo_path} is not readable text, so the quote "
                    f"cannot be verified")
            sentence = str(claim.get("text") or "")
            quote_found = quote_occurs(sentence, text or "", repo_path)
            if text is not None and sentence and not quote_found:
                blockers.append(
                    f"{claim_id}: the narration text does not occur verbatim in "
                    f"{repo_path}; a claim without a verifiable quote is an assertion")
            artifact_id = ref_ids.get(repo_path)
            if artifact_id is None:
                artifact_id = evidence_id
                ref_ids[repo_path] = artifact_id
                refs.append({
                    "id": artifact_id,
                    "type": str(item.get("kind") or "document"),
                    "title": str(permission.get("title") or evidence_id),
                    "path": repo_path,
                    "permission": value,
                    "notes": str(permission.get("note") or ""),
                })
            if artifact_id not in artifacts:
                artifacts.append(artifact_id)
        if artifacts:
            ledger_claims.append({
                "id": claim_id,
                "text": str(claim.get("text") or ""),
                "artifacts": artifacts,
                "quotes": [str(claim.get("text") or "")],
            })

    # Keep the single reviewed authoring authority, including several visual
    # placements for one narration cue. The original cue-level map remains
    # compatible when no explicit plan was authored.
    m5_lines: List[Dict[str, Any]] = []
    visual_plan = lines_doc.get("visual_shots")
    explicit_visuals = []
    by_cue: Dict[str, List[Dict[str, Any]]] = {}
    # Adapt the #423 placement bridge to the current M5 evidence-need contract.
    # Stock selection, source trim/native audio and the full account-roll
    # contract must travel with their own reviewed integration; never ignore
    # an unsupported source directive.
    fields = {"shot_id", "segment_id", "asset_id", "visual_role", "evidence_ref",
              "duration_weight", "variation", "caption", "visual_focus", "roll",
              "motion_mode", "evidence_need", "motion_asset_id", "audio_mode"}
    from ..media.storyboard_adapter import VISUAL_ROLES

    def mapped_visual(placement: str) -> str:
        asset_id = mapping.get(placement, "")
        if not asset_id:
            unmapped.append(placement or "(no placement id)")
            return ""
        asset = assets.get(asset_id)
        if not asset:
            missing_assets.append(f"{placement}: asset {asset_id!r} is not registered")
            return ""
        repo_path = str(asset.get("repo_path") or "")
        target = resolve_label(repo_path, root) if repo_path else None
        if target is None or not target.is_file():
            missing_assets.append(f"{asset_id}: file missing: {repo_path}")
        elif asset.get("sha256") and _sha256(target) != str(asset.get("sha256")):
            missing_assets.append(f"{asset_id}: sha256 differs from the manifest")
        local_preview = is_valid_local_preview_asset(asset, project, root)
        if (asset.get("permission") not in {"OWNED", "CREATED_BY_OWNER", "LICENSED"}
                and not local_preview):
            missing_assets.append(f"{asset_id}: permission {asset.get('permission')!r} is not usable for visual preview")
        return asset_id

    if "visual_shots" in lines_doc:
        if not isinstance(visual_plan, list) or not visual_plan:
            raise BridgeBlocked("VISUAL_PLAN_INVALID", "visual_shots must be an ordered non-empty list")
        typed_roll = any(isinstance(row, dict) and ("roll" in row or "motion_mode" in row)
                         for row in visual_plan)
        main_visual = False
        for row in visual_plan:
            if not isinstance(row, dict) or set(row) - fields or row.get("audio_mode", "dub") != "dub":
                raise BridgeBlocked("VISUAL_PLAN_INVALID", "unsupported visual directive; prepare the actual local material before conversion")
            shot_id, segment_id = row.get("shot_id"), row.get("segment_id")
            role = row.get("visual_role")
            if (not isinstance(shot_id, str) or not shot_id.strip()
                    or not isinstance(segment_id, str) or not segment_id.strip()
                    or not isinstance(role, str) or role not in VISUAL_ROLES):
                raise BridgeBlocked("VISUAL_PLAN_INVALID", "shot_id, segment_id and visual_role are required")
            if typed_roll:
                roll, mode = row.get("roll"), row.get("motion_mode")
                if (roll not in ("A_ROLL", "B_ROLL") or mode not in ("SOURCE", "ANIMATE")
                        or not isinstance(row.get("visual_focus"), str) or not row["visual_focus"].strip()):
                    raise BridgeBlocked("VISUAL_PLAN_INVALID", "each roll needs a mode and visual purpose")
                if roll == "A_ROLL":
                    if role in ("context", "transition"):
                        raise BridgeBlocked("VISUAL_PLAN_INVALID", "a contextual insert is not a main visual")
                    main_visual = True
                if row.get("evidence_need") not in ("direct_observation", "explanation"):
                    raise BridgeBlocked("VISUAL_PLAN_INVALID", "each roll needs an explicit evidence_need")
                if ((mode == "SOURCE" and row.get("motion_asset_id"))
                        or (mode == "ANIMATE" and (not row.get("motion_asset_id")
                            or row["evidence_need"] != "explanation" or role in ("proof", "demo")))):
                    raise BridgeBlocked("VISUAL_PLAN_INVALID", "use the nominated source or explicitly name the reviewed animation derivative")
            if role == "proof" and row.get("evidence_need") != "direct_observation":
                raise BridgeBlocked("VISUAL_EVIDENCE_REQUIRED", "proof needs a real observation, not generated support")
            actual = mapped_visual(shot_id)
            if row.get("motion_mode") == "ANIMATE" and row.get("motion_asset_id") == actual:
                raise BridgeBlocked("VISUAL_ANIMATION_REQUIRED", "name the actual animation derivative, not the same static source")
            if row.get("asset_id") is not None and row["asset_id"] != actual:
                raise BridgeBlocked("VISUAL_ASSET_MAP_MISMATCH", "explicit asset disagrees with reviewed asset mapping")
            item = {**row, "asset_id": actual}
            explicit_visuals.append(item)
            by_cue.setdefault(segment_id, []).append(item)
        if typed_roll and not main_visual:
            raise BridgeBlocked("VISUAL_PLAN_INVALID", "at least one primary visual is required")

    ledger_ids = {claim["id"] for claim in ledger_claims}
    for beat in beats:
        if not isinstance(beat, dict):
            continue
        placement = str(beat.get("placement_id") or "")
        if placement in mapping or visual_plan is None:
            asset_id = mapped_visual(placement)
        else:
            candidates = by_cue.get(placement) or []
            primary = next((row for row in candidates if row.get("roll") == "A_ROLL"), None)
            asset_id = (primary or (candidates[0] if candidates else {})).get("asset_id") or ""
            if not asset_id:
                unmapped.append(placement or "(no placement id)")
        claim = claim_by_id.get(str(beat.get("claim_id") or ""))
        claim_id = str(claim.get("claim_id")) if claim else ""
        item = {
            "id": placement,
            "narration": str(beat.get("text") or ""),
            "caption": str(beat.get("caption") or beat.get("text") or ""),
            "claim": claim_id if claim_id in ledger_ids else None,
            "asset_id": asset_id,
        }
        for key in ("visual_role", "visual_focus", "variation", "evidence_ref", "evidence_need",
                    "motion_asset_id", "pronunciation", "caption_zh", "caption_en", "caption_exception",
                    "caption_transcript_en"):
            if key in beat:
                item[key] = beat[key]
        # Preserve authored languages exactly; never translate, trim an
        # explicit combined line into a different meaning, or assume that
        # a missing language was a deliberate exception. This matches the
        # #486 stage's combined-caption contract when integrated.
        if any(key in beat for key in ("caption_zh", "caption_en", "caption_exception")):
            zh, en, exception = (item.get("caption_zh"), item.get("caption_en"), item.get("caption_exception"))
            def nonempty(value):
                return isinstance(value, str) and bool(value.strip())
            if nonempty(zh) and nonempty(en) and not exception:
                joined = zh.strip() + " / " + en.strip()
            elif nonempty(exception) and ((nonempty(zh) and not en) or (nonempty(en) and not zh)):
                joined = (zh or en).strip()
            else:
                raise BridgeBlocked("SCRIPT_CUE_REVIEW_BLOCKED", "provide both authored languages or a specific single-language exception")
            if "caption" in beat and beat["caption"] != joined:
                raise BridgeBlocked("SCRIPT_CUE_REVIEW_BLOCKED", "combined caption disagrees with authored languages")
            item["caption"] = joined
        m5_lines.append(item)

    if missing_permissions:
        blockers.insert(0, "source permissions are missing for: "
                           + ", ".join(sorted(set(missing_permissions)))
                           + f" (declare them in {PERMISSIONS_FILE.as_posix()})")
    if unmapped:
        blockers.insert(0, "placements with no asset mapping: " + ", ".join(unmapped)
                           + f" (declare them in {ASSET_MAP_FILE.as_posix()})")
    if missing_assets:
        blockers.extend(missing_assets)

    if blockers:
        raise BridgeBlocked(
            "BRIDGE_BLOCKED",
            f"{len(blockers)} blocker(s) prevent the draft from reaching production",
            blockers)

    script = {"schema": M5_SCRIPT_SCHEMA, "lines": m5_lines}
    if "caption_transcript_source" in lines_doc:
        script["caption_transcript_source"] = lines_doc["caption_transcript_source"]
    if visual_plan is not None:
        script["visual_shots"] = explicit_visuals
        # Reuse the current ordered cue/shot gate; do not port old clock logic.
        from ..workflow.m5_storyboard_stage import validate_script_visual_order
        try:
            validate_script_visual_order(script, blocked_error=ValueError)
        except ValueError as exc:
            raise BridgeBlocked("VISUAL_PLAN_INVALID", str(exc)) from None
    from ..workflow.contract import WorkflowError
    from ..workflow.visual_route import require_authored_shots
    try:
        require_authored_shots(script, assets, project, root,
                               claims={row["id"]: row for row in ledger_claims})
    except WorkflowError as exc:
        raise BridgeBlocked("SCRIPT_VISUAL_REVIEW_BLOCKED", str(exc)) from None
    ledger = {"schema": LEDGER_SCHEMA, "claims": ledger_claims}
    return {
        "project": project_rel,
        "brief_id": str((brief or {}).get("brief_id") or ""),
        "content_digest": verdict.get("content_digest"),
        "preview_only": bool(verdict.get("preview_only")),
        "script": script,
        "claims": ledger,
        "source_refs": {"schema": REFS_SCHEMA, "refs": refs},
        "counts": {"lines": len(m5_lines), "claims": len(ledger_claims),
                   "source_refs": len(refs)},
    }


def write(result: Dict[str, Any], project: Path) -> Dict[str, Path]:
    """Write the converted documents into the project. Nothing else changes."""
    project = Path(project)
    written: Dict[str, Path] = {}
    payloads = {
        LINES_FILE.parent / "script.json": result["script"],
        LINES_FILE.parent / "claims.json": result["claims"],
        REFS_FILE: result["source_refs"],
    }
    for relative, document in payloads.items():
        path = project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        written[relative.as_posix()] = path
    receipt = {
        "schema": SCHEMA,
        "state": "CONVERTED_FOR_M5",
        "project": result["project"],
        "brief_id": result["brief_id"],
        "content_digest": result["content_digest"],
        "preview_only": bool(result.get("preview_only")),
        "counts": result["counts"],
        "note": ("The brief is unapproved. This conversion only prepares a local "
                 "draft preview; it grants no copy or publication approval."
                 if result.get("preview_only") else
                 "The production chain still ends at PENDING_FOUNDER_REVIEW; this conversion "
                 "grants no approval and publishes nothing."),
    }
    path = project / RECEIPT_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    written[RECEIPT_FILE.as_posix()] = path
    return written


def check(project: Path, *, repo_root: Optional[Path] = None,
          allow_unapproved_preview: bool = False) -> Dict[str, Any]:
    """Whether the files on disk still match what the bridge would write."""
    project = Path(project)
    result = build(project, repo_root=repo_root,
                   allow_unapproved_preview=allow_unapproved_preview)
    problems: List[str] = []
    for relative, expected in (("script/script.json", result["script"]),
                               ("script/claims.json", result["claims"]),
                               ("sources/source-refs.json", result["source_refs"])):
        path = project / relative
        if not path.is_file():
            problems.append(f"{relative} is missing")
            continue
        actual = json.loads(path.read_text(encoding="utf-8"))
        if actual != expected:
            problems.append(f"{relative} does not match the current draft")
    return {"ok": not problems, "problems": problems, "counts": result["counts"]}
