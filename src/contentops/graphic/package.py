"""Build a manual graphic/text delivery package.

This is not a WeChat or Xiaohongshu publisher. It is the fail-closed step that
turns an approved draft and its real images into a reviewable package: copy,
image facts, rights records, ALT text and explicit pending review state.

The Markdown review file resolves project images relative to itself and keeps
a hash-addressed review copy of referenced repository images beside it. Move
the project as a unit; the manifest keeps its original logical asset references.

Nothing here renders HTML, logs in to a platform, writes a draft box or
publishes. The package is always ``AWAITING_MANUAL_REVIEW``.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath, PureWindowsPath
import os
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from contentops.content_kernel.handoff import (
    GRAPHIC_TEXT,
    HANDOFF_SCHEMA,
    HandoffError,
    verify_bundle_unchanged,
)
from contentops.media.rights_gate import RightsError, validate_request_rights
from contentops.platforms.delivery_gate import classify_blockers
from contentops.publish.x_image import MAX_IMAGE_BYTES, UndecodableImage, image_facts, is_complete_raster
from contentops.workflow.contract import (
    GRAPHIC_BRIEF_FILE,
    GRAPHIC_BRIEF_SCHEMA,
    GRAPHIC_CONTRACT_ID,
    ROUTER_BRIEF_FILE,
    WorkflowError,
    artifact_path,
    graphic_routing_brief,
    load_workflow,
    new_workflow,
    reconcile,
    save_workflow,
)

PACKAGE_SCHEMA = "contentops.graphic-package/v1"
MAX_DRAFT_BYTES = 200 * 1024
MAX_RIGHTS_REVIEW_BYTES = 1024 * 1024


class GraphicPackageError(ValueError):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_source_snapshots(project: Path, repo_root: Optional[Path]) -> int:
    """Check *registered local* text snapshots before creating a new graphic output.

    No fetching, evidence generation, or approval. Missing historical packs and
    link-only / excerpt-only rows contain no attestation about source bytes.
    Image rights remain the responsibility of the existing image gate.
    """
    project = Path(project).resolve()
    invalid = "registered graphic evidence snapshot or pack is invalid"
    stale = "registered graphic evidence snapshot changed or is missing"
    try:
        pack = project / "00_brief" / "evidence-pack.json"
        if not pack.exists() and not pack.is_symlink():
            return 0  # Standalone legacy export; not a verified snapshot.
        if not pack.resolve().is_relative_to(project):
            raise GraphicPackageError("EVIDENCE_SOURCE_INVALID", invalid)
        obj = json.loads(pack.read_text(encoding="utf-8"))
        items = obj.get("items") if isinstance(obj, dict) else None
        if not isinstance(items, list):
            raise GraphicPackageError("EVIDENCE_SOURCE_INVALID", invalid)
        checked = 0
        for item in items:
            if not isinstance(item, dict):
                raise GraphicPackageError("EVIDENCE_SOURCE_INVALID", invalid)
            relative, digest = item.get("document"), item.get("sha256")
            if item.get("kind") == "image_rights" or not (relative and digest):
                continue
            if not isinstance(relative, str) or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
                raise GraphicPackageError("EVIDENCE_SOURCE_INVALID", invalid)
            rel = PureWindowsPath(relative)
            if rel.anchor or ".." in rel.parts or not rel.parts:
                raise GraphicPackageError("EVIDENCE_SOURCE_INVALID", invalid)
            # Legacy locators may be project- or repo-relative. A matching copy
            # must not conceal a different file under the other allowed root.
            scopes = {project}
            if repo_root is not None:
                scopes.add(Path(repo_root).resolve())
            targets = set()
            for scope in scopes:
                candidate = scope.joinpath(*rel.parts).resolve()
                if not candidate.is_relative_to(scope):
                    raise GraphicPackageError("EVIDENCE_SOURCE_INVALID", invalid)
                if candidate.is_file():
                    targets.add(candidate)
            if not targets or any(_sha(path) != digest.lower() for path in targets):
                raise GraphicPackageError("EVIDENCE_SOURCE_STALE", stale)
            checked += 1
        return checked
    except GraphicPackageError:
        raise
    except (OSError, ValueError, RuntimeError):
        raise GraphicPackageError("EVIDENCE_SOURCE_INVALID", invalid) from None


def _inside(project: Path, relative: Any, label: str,
            repo_root: Optional[Path] = None) -> Tuple[Path, str]:
    text = str(relative or "").strip().replace("\\", "/")
    if text.startswith("repo://"):
        if repo_root is None:
            raise GraphicPackageError("PATH_INVALID",
                                      f"{label} uses repo:// without a repository root")
        text = text[len("repo://"):]
        base = Path(repo_root).resolve()
        scope = "repo"
    else:
        text = text.removeprefix("project://")
        base = project.resolve()
        scope = "project"
    if not text or text.startswith("/") or PureWindowsPath(text).anchor or ":" in text or ".." in text.split("/"):
        raise GraphicPackageError("PATH_INVALID", f"{label} must be a safe relative path")
    candidate = (base / text).resolve()
    try:
        candidate.relative_to(base)
    except ValueError:
        raise GraphicPackageError("PATH_ESCAPES_PROJECT", f"{label} resolves outside its root")
    if not candidate.is_file():
        raise GraphicPackageError("FILE_MISSING", f"{label} does not exist: {text}")
    return candidate, scope


def _load_handoff(path: Path) -> Dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GraphicPackageError("HANDOFF_UNREADABLE", str(exc)) from None
    if not isinstance(payload, dict) or payload.get("schema") != HANDOFF_SCHEMA:
        raise GraphicPackageError("HANDOFF_INVALID", f"expected {HANDOFF_SCHEMA}")
    if payload.get("content_format") != GRAPHIC_TEXT:
        raise GraphicPackageError("HANDOFF_FORMAT_MISMATCH",
                                  "graphic package input requires a GRAPHIC_TEXT handoff")
    if payload.get("publish_authorized") is not False:
        raise GraphicPackageError("HANDOFF_PUBLISH_FLAG_INVALID",
                                  "a handoff may never carry publish authorization")
    return payload


def _platform(input_data: Dict[str, Any], handoff: Dict[str, Any],
              registry_root: Optional[Path]) -> Dict[str, Any]:
    platform_id = str(input_data.get("platform_id") or "").strip()
    handoff_platform = (handoff.get("platform") or {}).get("platform_id")
    if handoff_platform and platform_id and platform_id != handoff_platform:
        raise GraphicPackageError("PLATFORM_MISMATCH",
                                  f"input targets {platform_id}, handoff targets {handoff_platform}")
    platform_id = platform_id or handoff_platform
    if not platform_id:
        raise GraphicPackageError("PLATFORM_REQUIRED", "a graphic package needs a target platform")
    if registry_root is None:
        return {"platform_id": platform_id, "status": "UNVERIFIED"}
    from contentops.platforms import RegistryError, load_platforms

    try:
        entries = load_platforms(Path(registry_root))
    except RegistryError as exc:
        raise GraphicPackageError("PLATFORM_REGISTRY_INVALID", exc.detail) from None
    entry = entries.get(platform_id)
    if entry is None:
        raise GraphicPackageError("PLATFORM_UNKNOWN", f"{platform_id!r} is not registered")
    if entry.pipeline == "VIDEO":
        raise GraphicPackageError("PLATFORM_FORMAT_MISMATCH",
                                  f"{platform_id} is a video platform")
    return {
        "platform_id": entry.platform_id,
        "strategy_platform": entry.strategy_platform,
        "pipeline": entry.pipeline,
        "status": entry.status,
        "delivery": "PLACEHOLDER" if entry.status == "PLANNED" else "MANUAL_PACKAGE_ONLY",
    }


def plan_delivery(project_dir: Path, registry_root: Path) -> Dict[str, Any]:
    """Resolve the project's single local output without inspecting old HTML outputs."""
    project = project_dir.resolve()
    try:
        data = json.loads((project / "graphic-input.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise GraphicPackageError("GRAPHIC_INPUT_UNREADABLE", "readable graphic-input.json is required") from None
    if not isinstance(data, dict):
        raise GraphicPackageError("GRAPHIC_INPUT_INVALID", "graphic-input.json must be an object")
    target = project / "receipts/bundle-handoff-graphic_text.json"
    handoff = _load_handoff(target) if target.exists() else {}
    platform = _platform(data, handoff, registry_root)["platform_id"]
    selected = data.get("delivery_format")
    article_input = project / "article-input.json"
    if selected is None:
        # A declared, platform-scoped legacy article input remains an opt-in.
        # A leftover article HTML by itself is never an opt-in.
        selected = "gzh-html" if platform == "wechat_article" and article_input.exists() else "markdown"
    if selected not in ("markdown", "gzh-html"):
        raise GraphicPackageError("GRAPHIC_DELIVERY_UNSUPPORTED",
                                  "select one delivery_format: markdown or gzh-html; separate projects for both")
    if selected == "markdown":
        return {"platform_id": platform, "format": selected, "article": None}
    if platform != "wechat_article":
        raise GraphicPackageError("GRAPHIC_DELIVERY_PLATFORM_MISMATCH", "gzh-html requires wechat_article")
    html_ref = "assets/article/article-gzh.html"
    if article_input.exists():
        from .articles import INPUT_SCHEMA

        try:
            if not article_input.resolve().is_relative_to(project):
                raise ValueError
            declared = json.loads(article_input.read_text(encoding="utf-8"))
            if not isinstance(declared, dict) or declared.get("schema") != INPUT_SCHEMA:
                raise ValueError
            html_ref = declared.get("html", html_ref)
            if not isinstance(html_ref, str) or not html_ref.strip():
                raise ValueError
        except (OSError, ValueError):
            raise GraphicPackageError("ARTICLE_INPUT_INVALID", "invalid article-input.json declaration") from None
    try:
        html, _ = _inside(project, html_ref, "selected GZH HTML")
    except GraphicPackageError as exc:
        if exc.code == "FILE_MISSING":
            raise GraphicPackageError("ARTICLE_HTML_MISSING",
                                      "the selected GZH HTML is missing; no Markdown fallback") from None
        raise
    if html.suffix.lower() != ".html":
        raise GraphicPackageError("ARTICLE_HTML_REQUIRED", "the selected GZH source must be an HTML file")
    return {"platform_id": platform, "format": selected, "article": html.relative_to(project).as_posix()}


def _images(project: Path, raw: Any, repo_root: Optional[Path] = None,
            *, verify_current: bool = False) -> List[Dict[str, Any]]:
    # An explicit empty list is the reviewed image plan for a text-only
    # mother draft. A missing/malformed ledger is not the same as no images.
    if not isinstance(raw, list):
        raise GraphicPackageError("IMAGES_REQUIRED",
                                  "declare the image ledger explicitly; use [] only for a text-only draft")
    seen = set()
    result = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise GraphicPackageError("IMAGE_INVALID", f"images[{index}] must be an object")
        asset_id = str(item.get("asset_id") or "").strip()
        if not asset_id or asset_id in seen:
            raise GraphicPackageError("IMAGE_ID_INVALID",
                                      f"images[{index}] needs a unique asset_id")
        seen.add(asset_id)
        path, scope = _inside(project, item.get("path"), f"images[{index}].path", repo_root)
        alt = str(item.get("alt") or "").strip()
        if not alt:
            raise GraphicPackageError("IMAGE_ALT_MISSING", f"{asset_id} needs ALT text")
        rights = item.get("rights")
        if not isinstance(rights, dict) or not rights:
            raise GraphicPackageError("IMAGE_RIGHTS_MISSING",
                                      f"{asset_id} needs a reviewed rights block")
        # Use only a portable, project-contained rights record that the
        # named graphic approval can actually fingerprint. Absolute paths and
        # oversized/unreadable review data cannot be treated as approval.
        review_ref = rights.get("review_evidence")
        if not isinstance(review_ref, str) or not review_ref.strip() or "\\" in review_ref or ":" in review_ref:
            raise GraphicPackageError("IMAGE_RIGHTS_INVALID", f"{asset_id}: rights review must be project-relative")
        try:
            review_path, _ = _inside(project, review_ref, "rights review")
            if review_path.stat().st_size > MAX_RIGHTS_REVIEW_BYTES:
                raise GraphicPackageError("IMAGE_RIGHTS_INVALID", f"{asset_id}: rights review exceeds the supported size")
            reviewed = validate_request_rights({"rights": rights}, project)
        except GraphicPackageError as exc:
            raise GraphicPackageError("IMAGE_RIGHTS_INVALID", f"{asset_id}: {exc.detail}") from None
        except RightsError as exc:
            raise GraphicPackageError("IMAGE_RIGHTS_INVALID", f"{asset_id}: {exc}") from None
        if path.stat().st_size > MAX_IMAGE_BYTES:
            raise GraphicPackageError("IMAGE_UNDECODABLE", f"{asset_id}: over the static image size limit")
        current_sha = _sha(path)
        if verify_current and current_sha != item.get("sha256"):
            raise GraphicPackageError("IMAGE_PACKAGE_STALE", "graphic asset drift")
        if verify_current and reviewed != item.get("rights"):
            raise GraphicPackageError("IMAGE_PACKAGE_STALE", "graphic asset rights receipt changed")
        try:
            facts = image_facts(path)
            if not is_complete_raster(path):
                raise UndecodableImage("not a complete decoded raster")
            # PNG can also carry animation (APNG). A static graphic image
            # ledger cannot silently accept a multi-frame asset.
            from PIL import Image
            with Image.open(path) as decoded:
                if getattr(decoded, "is_animated", False) or getattr(decoded, "n_frames", 1) != 1:
                    raise GraphicPackageError("IMAGE_ANIMATION_UNSUPPORTED", f"{asset_id}: static graphics only")
            if path.stat().st_size > MAX_IMAGE_BYTES or _sha(path) != current_sha:
                raise GraphicPackageError("IMAGE_PACKAGE_STALE", "graphic asset drift during decode")
        except GraphicPackageError:
            raise
        except (OSError, ValueError, ImportError, UndecodableImage) as exc:
            raise GraphicPackageError("IMAGE_UNDECODABLE", f"{asset_id}: {exc}") from None
        if scope == "repo":
            logical = "repo://" + path.relative_to(Path(repo_root).resolve()).as_posix()
        else:
            logical = path.relative_to(project.resolve()).as_posix()
        result.append({
            "asset_id": asset_id,
            "path": logical,
            "scope": scope,
            "sha256": current_sha,
            "bytes": path.stat().st_size,
            "facts": facts.as_dict(),
            "alt": alt,
            "rights": reviewed,
        })
    return result


def _logical_image_ref(ref: str, *, body_reference: bool = True) -> str:
    """Canonical project/repo image label for the existing ledger."""
    if not isinstance(ref, str) or not ref.strip():
        raise GraphicPackageError("IMAGE_REFERENCE_INVALID", "image reference is empty")
    path = ref.strip()
    prefix = "repo://" if path.startswith("repo://") else ""
    value = path.removeprefix("repo://") if prefix else path.removeprefix("project://")
    relative = PurePosixPath(value)
    if (not value or relative.is_absolute() or PureWindowsPath(value).anchor
            or not relative.parts or ".." in relative.parts or ":" in value or "\\" in value
            or (body_reference and any(c in value for c in "%?#<>\"'"))
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise GraphicPackageError("IMAGE_REFERENCE_INVALID", "only current declared local image paths are supported")
    return prefix + relative.as_posix()


def validate_draft_visuals(text: str, images: list[dict[str, Any]]) -> int:
    """Visible source refs must have one exact declared asset; no forced image generation."""
    from contentops.graphic_article_images import _visible_source, markdown_image_items

    visible = _visible_source(text)
    # Escaped literal examples are not requested media.
    visible = re.sub(r"\\!\[", "", visible)
    items = markdown_image_items(visible)
    if (len(re.findall(r"!\[", visible)) != len(items)
            or re.search(r"<(?:img|picture|svg)\b", visible, re.I)):
        raise GraphicPackageError("IMAGE_SYNTAX_UNSUPPORTED",
                                  "use a current declared local Markdown image; raw or unresolved image syntax is not a preview")
    paths: dict[str, int] = {}
    for item in images:
        # A reviewed inventory filename may contain a literal #/space;
        # the preview percent-encodes it. A body ref must use the supported
        # unambiguous authoring syntax, not a URL fragment or escape.
        ref = _logical_image_ref(item["path"], body_reference=False)
        paths[ref] = paths.get(ref, 0) + 1
    for alt, ref in items:
        if not alt.strip():
            raise GraphicPackageError("IMAGE_ALT_MISSING", "visible figure requires ALT text")
        if paths.get(_logical_image_ref(ref)) != 1:
            raise GraphicPackageError("IMAGE_REFERENCE_UNBOUND", "visible image is not uniquely declared in the existing ledger")
    # Restrict this to language actually asserting a displayed figure. A
    # technical discussion of images, a cited chart link, or code is fine.
    if not items and re.search(
            r"如[上下]图|见[上下]图|如图所示|如下截图|截图如下|"
            r"(?:见|参见|如)图\s*[0-9一二三四五六七八九十]+|图\s*[0-9一二三四五六七八九十]+\s*所示|"
            r"\b(?:see|shown in|as shown in)\s+(?:figure|fig\.)\s*\d+\b|"
            r"\b(?:see|as shown in)\s+the\s+(?:image|figure|screenshot)\s+(?:above|below)\b",
            visible, re.I):
        raise GraphicPackageError("IMAGE_CLAIM_UNBOUND", "draft refers to a displayed figure but no visible figure is declared")
    return len(items)


def verify_image_inventory(project: Path, package: dict[str, Any],
                           repo_root: Optional[Path] = None) -> list[dict[str, Any]]:
    """Recompute file, static format, ALT and rights identity from current bytes."""
    declared = package.get("images")
    current = _images(project, declared, repo_root, verify_current=True)
    if current != declared:
        raise GraphicPackageError("IMAGE_PACKAGE_STALE", "graphic asset bytes or rights receipt changed")
    return current


def validate_cover_selection(images: list[dict[str, Any]], cover: Any) -> None:
    if cover is not None and (not isinstance(cover, str) or not cover.strip() or
            sum(image.get("asset_id") == cover for image in images) != 1):
        raise GraphicPackageError("COVER_SELECTION_INVALID",
                                  "cover_asset_id must name exactly one existing reviewed image")


def target_needs_cover(platform_id: str) -> bool:
    """Use the repository target specification, not a global image quota."""
    from contentops.platforms import graphic_specs
    try:
        return graphic_specs.rules(platform_id)["needs_cover"]
    except (KeyError, ValueError, RuntimeError):
        raise GraphicPackageError("PLATFORM_UNKNOWN", "no current graphic target specification") from None


def verify_package_visuals(project: Path, package: dict[str, Any], draft_text: str,
                           repo_root: Optional[Path] = None) -> list[dict[str, Any]]:
    current = verify_image_inventory(project, package, repo_root)
    validate_draft_visuals(draft_text, current)
    validate_cover_selection(current, package.get("cover_asset_id"))
    return current


def build_package(project_dir: Path, handoff_path: Path, input_path: Path,
                  registry_root: Optional[Path] = None,
                  repo_root: Optional[Path] = None,
                  bundle_root: Optional[Path] = None) -> Dict[str, Any]:
    project = Path(project_dir).resolve()
    if not project.is_dir():
        raise GraphicPackageError("PROJECT_MISSING", project.as_posix())
    handoff = _load_handoff(Path(handoff_path))
    if bundle_root is not None:
        # The digest in a handoff is only a claim until the Bundle is re-read.
        # A stale handoff must not be able to produce a package.
        try:
            verify_bundle_unchanged(handoff, repo_root=bundle_root, project_dir=project)
        except HandoffError as exc:
            raise GraphicPackageError(exc.code, exc.detail) from None
    try:
        data = json.loads(Path(input_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GraphicPackageError("INPUT_UNREADABLE", str(exc)) from None
    if not isinstance(data, dict):
        raise GraphicPackageError("INPUT_INVALID", "input must be an object")

    title = str(data.get("title") or "").strip()
    if not title:
        raise GraphicPackageError("TITLE_REQUIRED", "a graphic package needs a title")
    if len(title) > 120:
        raise GraphicPackageError("TITLE_TOO_LONG", "title must be at most 120 characters")
    draft, draft_scope = _inside(project, data.get("draft"), "draft", repo_root)
    if draft.suffix.lower() not in (".md", ".txt"):
        raise GraphicPackageError("DRAFT_FORMAT_INVALID", "draft must be Markdown or text")
    draft_bytes = draft.stat().st_size
    if draft_bytes == 0 or draft_bytes > MAX_DRAFT_BYTES:
        raise GraphicPackageError("DRAFT_SIZE_INVALID",
                                  f"draft must be 1..{MAX_DRAFT_BYTES} bytes, got {draft_bytes}")
    try:
        draft_text = draft.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise GraphicPackageError("DRAFT_NOT_UTF8", "draft must be UTF-8") from None
    if not draft_text.strip():
        raise GraphicPackageError("DRAFT_SIZE_INVALID", "draft must contain readable text")

    check_source_snapshots(project, repo_root)
    platform = _platform(data, handoff, registry_root)
    from contentops.workflow import shared_copy
    lineage = None
    if (project / shared_copy.GRAPHIC_RECORD).exists() or data.get("shared_copy"):
        if repo_root is None:
            raise GraphicPackageError("SHARED_COPY_ROOT_REQUIRED", "repository root is required")
        try:
            lineage = shared_copy.verify_graphic(repo_root, project, handoff=handoff, title=title, draft=draft)
        except shared_copy.SharedCopyError as exc:
            raise GraphicPackageError("SHARED_COPY_BLOCKED", str(exc)) from None
    images = _images(project, data.get("images"), repo_root)
    validate_draft_visuals(draft_text, images)
    cover = data.get("cover_asset_id")
    validate_cover_selection(images, cover)
    blockers = list(handoff.get("blockers") or [])
    # Local mother previews remain available. A target requiring a cover
    # cannot promote or hand off an unselected/absent cover.
    if target_needs_cover(platform["platform_id"]) and cover is None:
        blockers.append("COVER_REQUIRED")
    if platform.get("delivery") == "PLACEHOLDER" and "PLATFORM_PLACEHOLDER" not in blockers:
        blockers.append("PLATFORM_PLACEHOLDER")

    return {
        "schema": PACKAGE_SCHEMA,
        "bundle_id": handoff.get("bundle_id"),
        "bundle_sha256": handoff.get("bundle_sha256"),
        "bundle_path": handoff.get("bundle_path"),
        "bundle_scope": handoff.get("bundle_scope"),
        "account": handoff.get("account"),
        "handoff_sha256": hashlib.sha256(
            Path(handoff_path).read_bytes()).hexdigest(),
        "title": title,
        **({"shared_copy": lineage} if lineage else {}),
        "platform": platform,
        "draft": {
            "path": ("repo://" + draft.relative_to(Path(repo_root).resolve()).as_posix())
                    if draft_scope == "repo"
                    else draft.relative_to(project).as_posix(),
            "scope": draft_scope,
            "sha256": _sha(draft),
            "bytes": draft_bytes,
        },
        "images": images,
        **({"cover_asset_id": cover} if cover is not None else {}),
        "aigc_provenance": {
            "required": True,
            "disclosure_review_status": "pending",
        },
        # A blocker is not one flat severity: record which permission each one
        # revokes so a downstream consumer can enforce the right scope.
        "blockers": sorted(set(blockers)),
        "blocker_permissions": classify_blockers(sorted(set(blockers))),
        "status": "AWAITING_MANUAL_REVIEW",
        "human_review": "NOT_STARTED",
        "production_ready": False,
        "publish_authorized": False,
        "note": "Manual package only. No platform draft, HTML render or publication was performed.",
    }


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def write_workflow(project_dir: Path, package: Dict[str, Any],
                   draft_text: str) -> Path:
    """Materialise the graphic contract's artifacts without granting approval.

    The files make the gate usable; they do not approve any stage. A human still
    runs `workflow_gate.py check` and `approve` stage by stage.
    """
    project = Path(project_dir).resolve()
    target = project / "workflow.json"
    if target.is_file():
        document = load_workflow(target)
        if document.get("contract") != GRAPHIC_CONTRACT_ID:
            raise GraphicPackageError(
                "WORKFLOW_CONTRACT_MISMATCH",
                f"{target.name} is {document.get('contract')}, not {GRAPHIC_CONTRACT_ID}")
    else:
        document = new_workflow(project.name, str(package.get("account") or ""),
                                GRAPHIC_CONTRACT_ID)

    routing_input = graphic_routing_brief(project)
    if routing_input["status"] == "UNVERIFIABLE":
        raise GraphicPackageError("ROUTING_BRIEF_UNVERIFIABLE",
                                  "recover the original router brief or reroute before packaging")
    try:
        owner_file = (project / ROUTER_BRIEF_FILE).resolve()
        brief_stage = document["stages"][0]
        if artifact_path(project, document, "brief") == owner_file:
            # Historical workflow.json may still point at the old shared file.
            # Change the projection target, not the authoritative/legacy bytes.
            brief_stage["artifact"] = GRAPHIC_BRIEF_FILE
        artifacts = {stage["id"]: artifact_path(project, document, stage["id"])
                     for stage in document["stages"]}
        if owner_file in artifacts.values():
            raise GraphicPackageError("ROUTER_BRIEF_WRITE_CONFLICT",
                                      "a graphic artifact cannot use the router brief path")
    except WorkflowError as exc:
        raise GraphicPackageError(exc.code, exc.detail) from None

    headings = [line.strip() for line in draft_text.splitlines()
                if line.strip().startswith("#")]
    checks = [
        {"id": "draft_nonempty", "ok": bool(draft_text.strip())},
        {"id": "image_plan_declared", "ok": isinstance(package.get("images"), list),
         "plan": "WITH_IMAGES" if package.get("images") else "TEXT_ONLY"},
        {"id": "target_cover_selected",
         "ok": (not target_needs_cover(package["platform"]["platform_id"])
                or package.get("cover_asset_id") is not None)},
        {"id": "image_alt_present",
         "ok": all(bool(image.get("alt")) for image in package.get("images") or [])},
        {"id": "image_rights_present",
         "ok": all(bool((image.get("rights") or {}).get("license_id"))
                   for image in package.get("images") or [])},
    ]
    _write_json(artifacts["brief"], {
        "schema": GRAPHIC_BRIEF_SCHEMA,
        "routing_brief": routing_input,
        "bundle_id": package.get("bundle_id"),
        "bundle_sha256": package.get("bundle_sha256"),
        "title": package.get("title"),
        "platform": package.get("platform"),
    })
    _write_json(artifacts["outline"], {
        "schema": "contentops.graphic-outline/v1",
        "headings": headings,
        "source_draft_sha256": package["draft"]["sha256"],
    })
    draft_target = artifacts["draft"]
    draft_target.parent.mkdir(parents=True, exist_ok=True)
    draft_target.write_text(draft_text, encoding="utf-8", newline="")
    _write_json(artifacts["images"], {
        "schema": "contentops.graphic-images/v1",
        "image_plan": "WITH_IMAGES" if package.get("images") else "TEXT_ONLY",
        "images": package.get("images") or [],
    })
    _write_json(artifacts["layout"], {
        "schema": "contentops.graphic-layout/v1",
        "preview": "receipts/graphic-preview.md",
        "image_order": [image["asset_id"] for image in package.get("images") or []],
    })
    _write_json(artifacts["quality"], {
        "schema": "contentops.graphic-qc/v1",
        "overall": "PASS" if all(check["ok"] for check in checks) else "FAIL",
        "checks": checks,
        "blockers": package.get("blockers") or [],
        "blocker_permissions": package.get("blocker_permissions") or {},
        "human_review": package.get("human_review"),
    })
    _write_json(artifacts["delivery"], {
        "schema": "contentops.graphic-delivery/v1",
        "package": "receipts/graphic-package.json",
        "preview": "receipts/graphic-preview.md",
        "status": package.get("status"),
        "publish_authorized": False,
        "production_ready": False,
    })
    reconcile(project, document)
    save_workflow(target, document)
    return target


def _preview_image(project: Path, receipts: Path, image: Dict[str, Any],
                   repo_root: Optional[Path]) -> str:
    """Build a Markdown target relative to the preview, not to the project root."""
    source, scope = _inside(project, image["path"], "preview image", repo_root)
    data = source.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != image["sha256"]:
        raise GraphicPackageError("IMAGE_CHANGED", "preview image differs from reviewed package input")
    target = source
    if scope == "repo":
        # Keep the canonical repo:// ref in the manifest; the movable review copy
        # must not require the recipient's checkout or expose its local path.
        ext = {"png": "png", "jpeg": "jpg"}.get(image["facts"]["format"])
        if not ext:
            raise GraphicPackageError("IMAGE_UNDECODABLE", "unknown preview image format")
        assets = receipts / "preview-assets"
        target = assets / f"{digest}.{ext}"
        if assets.is_symlink() or target.is_symlink():
            raise GraphicPackageError("PATH_INVALID", "preview assets must be project-local")
        assets.mkdir(exist_ok=True)
        target.write_bytes(data)
    relative = Path(os.path.relpath(target, receipts)).as_posix()
    return quote(relative, safe="/")


def write_package(project_dir: Path, package: Dict[str, Any],
                  repo_root: Optional[Path] = None) -> Dict[str, Path]:
    project = Path(project_dir).resolve()
    if package.get("schema") != PACKAGE_SCHEMA:
        raise GraphicPackageError("PACKAGE_SCHEMA_INVALID", f"expected {PACKAGE_SCHEMA}")
    receipts = project / "receipts"
    # A package always lives in the project's actual receipts directory.
    # Do not follow an existing alias, including a resolved Windows junction.
    try:
        local = not receipts.is_symlink() and receipts.resolve() == receipts
    except (OSError, RuntimeError):
        local = False
    if not local or (receipts.exists() and not receipts.is_dir()):
        raise GraphicPackageError("PATH_INVALID", "receipts must be a real directory directly under the project")
    receipts.mkdir(exist_ok=True)
    package_path = receipts / "graphic-package.json"
    draft_file, _ = _inside(project, package["draft"]["path"], "draft", repo_root)
    draft_bytes = draft_file.read_bytes()
    if hashlib.sha256(draft_bytes).hexdigest() != package["draft"]["sha256"]:
        raise GraphicPackageError("DRAFT_CHANGED", "current text differs from the prepared package")
    draft = draft_bytes.decode("utf-8")
    verify_package_visuals(project, package, draft, repo_root)
    visible = draft.replace("\r\n", "\n").replace("\r", "\n")
    lines = [f"# {package['title']}", "", visible.strip(), "", "## Images", ""]
    if not package["images"]:
        lines.append("No images declared (text-only draft).")
    for image in package.get("images") or []:
        lines.append(f"- `{image['asset_id']}` — {image['facts']['width']}x"
                     f"{image['facts']['height']} {image['facts']['format']}")
        href = _preview_image(project, receipts, image, repo_root)
        alt = image["alt"].replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
        lines.append(f"  ![{alt}]({href})")
    lines.extend([
        "",
        "## Review state",
        "",
        f"- status: `{package['status']}`",
        "- publish authorized: **no**",
        f"- blockers: {', '.join(package.get('blockers') or []) or 'none'}",
    ])
    preview_path = receipts / "graphic-preview.md"
    preview_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    workflow_path = write_workflow(project, package, draft)
    return {"package": package_path, "preview": preview_path, "workflow": workflow_path}


def load_and_build(project_dir: Path, handoff_path: Path, input_path: Path,
                   registry_root: Optional[Path] = None) -> Dict[str, Any]:
    return build_package(project_dir, handoff_path, input_path, registry_root)
