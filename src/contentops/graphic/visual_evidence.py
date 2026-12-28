"""A thin visual-use check over existing brief/images and RightsGate.

Never generates or fetches media. Review attests local bytes and the claimed
placement, not the truth of pixels, creative quality, or publication.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

from contentops.graphic_article_images import _visible_source, markdown_image_items, MARKDOWN_IMAGE, markdown_alt_text
from contentops.media.rights_gate import RightsError, validate_request_rights

ROLE = frozenset({"cover", "evidence", "diagram", "data", "support", "illustration", "decoration", "share_card"})
ORIGIN = frozenset({"real_capture", "licensed_original", "deterministic_raster", "generated_support", "image_router", "existing_licensed", "deterministic_html"})
COVER_DEFAULT = {"wechat_article": "assets/cover-235.png", "zhihu": "assets/cover-16x9.png",
                 "csdn": "assets/cover-16x9.png", "juejin": "assets/cover-16x9.png",
                 "toutiao": "assets/cover-16x9.png", "weibo": "", "x": "assets/cover-16x9.png"}


def required(doc):
    return doc.get("visual_evidence_required") is True or "visual_evidence" in (doc.get("required_gates") or [])


def safe_path(project, ref):
    if not isinstance(ref, str) or not ref or re.match(r"(?i)^[a-z][a-z0-9+.-]*:", ref) or "\\" in ref:
        return None
    p = Path(ref)
    if p.is_absolute() or ".." in p.parts or ref.startswith("//"):
        return None
    target = (project / p).resolve()
    return target if project in target.parents else None


def _path_field(raw):
    return raw.get("path", "") if isinstance(raw, dict) else raw if isinstance(raw, str) else ""


def body_text(project, doc):
    post = doc.get("post_copy") or {}
    if isinstance(post, dict) and isinstance(post.get("parts"), list):
        return "\n".join(str(p) for p in post["parts"])
    body = doc.get("body") or {}
    if isinstance(body, dict):
        if isinstance(body.get("parts"), list):
            return "\n".join(str(p) for p in body["parts"])
        if isinstance(body.get("sections"), list):
            return "\n\n".join("\n".join([str(s.get("heading") or ""), *(str(p) for p in s.get("paragraphs", []))])
                                if isinstance(s.get("paragraphs"), list) else str(s.get("body") or s.get("text") or "")
                                for s in body["sections"] if isinstance(s, dict))
    path = safe_path(project, str(doc.get("article_path") or "article.md"))
    return path.read_text(encoding="utf-8") if path and path.is_file() else ""


def _digest(path):
    d = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(128 * 1024), b""):
            d.update(chunk)
    return d.hexdigest()


def _visuals(project, doc):
    """The actual native attachment, article image position, or nominated cover."""
    text = body_text(project, doc)
    visible = _visible_source(text)
    occurrences = markdown_image_items(text)
    failures = []
    # The native authoring path supports simple markdown inline image references.
    # Unsupported reference-style images or raw img tags cannot silently disappear.
    if len(re.findall(r"!\[", visible)) != len(occurrences) or re.search(r"<img\b", visible, re.I):
        failures.append("VISUAL_IMAGE_SYNTAX_UNSUPPORTED")
    entries = doc.get("images") or []
    if not isinstance(entries, list):
        return text, [], {}, ["VISUAL_LEDGER_INVALID"]
    configured = list(entries)
    actual = {}
    # A strict native article uses local Markdown renderable references, not inventory counts.
    for alt, ref in occurrences:
        if ref in actual:
            failures.append("VISUAL_DUPLICATE_OCCURRENCE")
        actual[ref] = ("inline", alt)
    if isinstance(doc.get("post_copy"), dict):
        if doc.get("post_format") == "image":
            image = doc.get("image")
            if not isinstance(image, dict) or not image.get("path"):
                failures.append("VISUAL_ATTACHMENT_REQUIRED")
            else:
                configured.append({**image, "alt": image.get("alt") or doc.get("alt_text")})
                actual[image["path"]] = ("attachment", image.get("alt") or doc.get("alt_text"))
        elif doc.get("image"):
            failures.append("VISUAL_X_UNEXPECTED_ATTACHMENT")
    elif isinstance(doc.get("media"), list) and isinstance(doc.get("body"), dict):
        # X native long-form already validates ordered section IDs and frozen data.
        for item in doc["media"]:
            if not isinstance(item, dict) or not item.get("path"):
                failures.append("VISUAL_LEDGER_INVALID")
                continue
            configured.append(item)
            actual[item["path"]] = ("cover" if item.get("role") == "cover" else "native_media", item.get("alt"))
    else:
        platform = str(doc.get("platform") or "")
        from contentops.platforms import graphic_specs
        rules = graphic_specs.spec(platform) if platform in graphic_specs.platform_ids() else {}
        declared_cover = _path_field(doc.get("cover")) or _path_field(doc.get("cover_evidence"))
        article = safe_path(project, str(doc.get("article_path") or "article.md"))
        native_x_article = platform == "x" and (doc.get("format") == "article" or
                           bool(article and article.is_file()))
        if rules.get("needs_cover") or native_x_article or declared_cover:
            cover = declared_cover or COVER_DEFAULT.get(platform, "")
            if platform in {"zhihu", "x"} and cover == "assets/cover-16x9.png" and not (project / cover).is_file():
                cover = "assets/cover-169.png"
            if not cover:
                failures.append("VISUAL_COVER_REQUIRED")
            else:
                if cover in actual:
                    failures.append("VISUAL_COVER_NOT_BODY")
                actual[cover] = ("cover", None)
        cover_evidence = doc.get("cover_evidence")
        if cover_evidence is not None:
            configured.append(cover_evidence)
        # cover_art is a source texture, not a substitute for a reviewed final cover.
    return visible, configured, actual, failures


def check(project, doc, *, root, proof_sources=None, actual_cover=None):
    """The picture contract remains inside the current brief; no new ledger."""
    from contentops.graphic import image_router
    from contentops.publish import x_image

    project = Path(project).resolve()
    visible, configured, actual, blockers = _visuals(project, doc)
    by_ref = {}
    evidence = []
    for row in configured:
        ref = row.get("path") if isinstance(row, dict) else None
        if not isinstance(ref, str) or not ref or ref in by_ref:
            blockers.append("VISUAL_LEDGER_INVALID_OR_DUPLICATE")
            continue
        by_ref[ref] = row
    if actual_cover is not None:
        cover = Path(actual_cover).resolve()
        selected = [safe_path(project, ref) for ref, item in actual.items() if item[0] == "cover"]
        if cover not in selected:
            blockers.append("VISUAL_COVER_SELECTION_CHANGED")
    for ref in set(by_ref) - set(actual):
        blockers.append("VISUAL_UNUSED_DECLARED_ASSET")
    selected_inline = 0
    seen_bytes = set()
    for ref, (where, alt) in actual.items():
        path = safe_path(project, ref)
        row = by_ref.get(ref)
        if path is None or not path.is_file():
            blockers.append("VISUAL_LOCAL_FILE_REQUIRED")
            continue
        if row is None:
            blockers.append("VISUAL_EVIDENCE_NOT_DECLARED")
            continue
        problems = []
        role = row.get("role")
        origin = row.get("origin") or row.get("production")
        if role not in ROLE:
            problems.append("VISUAL_ROLE_REQUIRED")
        if origin not in ORIGIN:
            problems.append("VISUAL_ORIGIN_REQUIRED")
        if where == "cover" and role != "cover" or where != "cover" and role == "cover":
            problems.append("VISUAL_COVER_BODY_ROLE_MISMATCH")
        item_alt = row.get("alt")
        if not isinstance(item_alt, str) or not item_alt.strip() or (alt is not None and item_alt.strip() != str(alt).strip()):
            problems.append("VISUAL_ALT_MISSING_OR_CHANGED")
        if not isinstance(row.get("aigc"), bool):
            problems.append("VISUAL_AIGC_REQUIRED")
        if origin == "generated_support" and row.get("aigc") is not True:
            problems.append("VISUAL_AIGC_CONTRADICTORY")
        try:
            sha = _digest(path)
            x_image.image_facts(path)
            if not x_image.is_complete_raster(path):
                raise ValueError("incomplete raster")
            if row.get("sha256") != sha:
                problems.append("VISUAL_BYTES_CHANGED")
            if sha in seen_bytes:
                problems.append("VISUAL_DUPLICATE_BYTES")
            seen_bytes.add(sha)
        except (ValueError, OSError, x_image.UndecodableImage):
            problems.append("VISUAL_UNDECODABLE")
            sha = ""
        try:
            rights = validate_request_rights(row, project)
            if (row.get("rights") or {}).get("review_evidence_sha256") != rights["review_evidence_sha256"]:
                problems.append("VISUAL_RIGHTS_VERSION_CHANGED")
            if role == "evidence" and rights.get("synthetic") is True:
                problems.append("VISUAL_SYNTHETIC_IS_NOT_EVIDENCE")
        except (RightsError, ValueError, OSError):
            problems.append("VISUAL_RIGHTS_REQUIRED")
        visual = image_router.visual_review_state(path)
        if not isinstance(visual, dict) or visual.get("ok") is not True:
            problems.append("VISUAL_HUMAN_REVIEW_REQUIRED")
        if origin == "image_router":
            if not visual or not visual.get("generation_receipt"):
                problems.append("VISUAL_GENERATION_RECEIPT_REQUIRED")
            if visual and visual.get("provider_used") in {"codex", "minimax"} and row.get("aigc") is not True:
                problems.append("VISUAL_AIGC_CONTRADICTORY")
        if visual and visual.get("generation_receipt") and role == "evidence":
            problems.append("VISUAL_GENERATED_IS_NOT_EVIDENCE")
        if role == "evidence":
            if origin not in {"real_capture", "licensed_original", "existing_licensed"} or row.get("aigc") is not False:
                problems.append("VISUAL_GENERATED_IS_NOT_EVIDENCE")
            if where != "native_media":
                claim = row.get("claim_ref")
                source = row.get("source_ref")
                if not isinstance(claim, str) or not isinstance(source, str) or (proof_sources or {}).get(claim) != source:
                    problems.append("VISUAL_CLAIM_SOURCE_UNBOUND")
        if role == "data" and origin != "deterministic_raster":
            problems.append("VISUAL_DATA_MUST_BE_DETERMINISTIC")
        if where in {"inline", "attachment"} and role not in {"cover", "decoration"}:
            anchor = row.get("placement_anchor")
            if not isinstance(anchor, str) or not anchor.strip():
                problems.append("VISUAL_PLACEMENT_ANCHOR_REQUIRED")
            elif where == "attachment":
                if anchor not in visible:
                    problems.append("VISUAL_PLACEMENT_ANCHOR_MISSING")
            else:
                # A real figure comes after the text it supports. This is a
                # narrow, auditable localization, not an AI semantic score.
                candidates = [m.start() for m in MARKDOWN_IMAGE.finditer(visible)
                              if markdown_alt_text(m.group(1)) == alt and m.group(2) == ref]
                if not any(anchor in visible[max(0, pos - 600):pos] for pos in candidates):
                    problems.append("VISUAL_PLACEMENT_ANCHOR_MISSING")
        if not problems and where != "cover" and role != "decoration":
            selected_inline += 1
        blockers.extend(problems)
        evidence.append({"path": path.relative_to(project).as_posix(), "role": role, "where": where,
                         "sha256": sha, "status": "APPROVED" if not problems else "BLOCKED", "ok": not problems})
    return {"status": "BLOCKED" if blockers else "APPROVED" if evidence else "NO_VISUALS",
            "ok": not blockers, "images": evidence, "inline_images": selected_inline,
            "blockers": list(dict.fromkeys(blockers))}


# Actual rendition field names already emitted by the native delivery adapters.
# A producer stamp is not a publication receipt and cannot authorize a retry.
def receipt_kind(receipt):
    platform = receipt.get("platform")
    prefix = "gzh" if platform == "wechat_article" else platform
    if receipt.get("schema") != f"contentops.{prefix}-deliver/v1" or receipt.get("published") is not False:
        return None
    if receipt.get("publish_authorized") is True or receipt.get("production_ready") is True:
        return None
    attempt = receipt.get("attempt") or {}
    if not isinstance(attempt, dict) or attempt.get("status") in {
        "unknown_outcome", "reconciliation_required", "manually_reconciled", "existing_draft_id",
    }:
        return None
    status = receipt.get("status")
    if platform == "x":
        if receipt.get("delivery_mode") == "wechatsync_article_draft" or receipt.get("draft_url"):
            # Historical transport results are retained, never current authority
            # for an automated X draft or a new publication decision.
            return None
        return "MANUAL_PACKAGE" if receipt.get("executed") is True and receipt.get("verdict") == "READY" and receipt.get("handoff_ready") is True and status == "READY" else None
    if status == "DRY_RUN_READY" and platform != "x":
        return "LOCAL_PREVIEW"
    if status in {"DRAFT_CREATED", "DRAFT_VERIFIED"}:
        readback = receipt.get("readback_check" if platform == "zhihu" else "readback")
        if isinstance(readback, dict) and readback.get("ok") is True and not readback.get("skipped"):
            return "DRAFT_READBACK"
    return None


def _renditions(project, receipt):
    platform = receipt.get("platform")
    fixed = {"wechat_article": "html_path", "zhihu": "zhihu_md_path", "csdn": "sync_markdown",
             "juejin": "preview_html", "toutiao": "html_path"}
    if platform == "weibo":
        artifacts = receipt.get("artifacts") or {}
        refs = [artifacts.get("article_html"), artifacts.get("preview_html")] if isinstance(artifacts, dict) else []
    elif platform == "x":
        if receipt.get("delivery_mode") in {"manual_article", "manual_longer_post"}:
            refs = [receipt.get("manual_copy"), receipt.get("delivery_card")]
            if not all(refs):
                return {}
            if receipt.get("portable_path"):
                if not receipt.get("package_receipt"):
                    return {}
                refs.extend([receipt["portable_path"], receipt["package_receipt"]])
        else:
            refs = [receipt.get("preview_html"), receipt.get("delivery_card")]
    else:
        refs = [receipt.get(fixed.get(platform, ""))]
        if platform == "wechat_article" and receipt.get("article_json_path"):
            refs.append(receipt["article_json_path"])
        if platform == "zhihu" and receipt.get("zhihu_html_path"):
            refs.append(receipt["zhihu_html_path"])
        if receipt.get("preview_html") and receipt.get("preview_html") not in refs:
            refs.append(receipt["preview_html"])
    if not refs or not refs[0]:
        return {}
    result = {}
    for ref in refs:
        if not isinstance(ref, str) or not ref:
            continue
        if ref.startswith("project://"):
            ref = ref[len("project://"):]
        path = safe_path(project, ref)
        if path is None or path != (project / ref).absolute() or not path.is_file() or not path.stat().st_size:
            return {}
        result[path.relative_to(project).as_posix()] = _digest(path)
    return result


def receipt_binding(project, doc, receipt):
    project = Path(project).resolve()
    if not required(doc) or receipt_kind(receipt) is None:
        return None
    from contentops.workflow.copy_review import delivery_semantic_fingerprint
    if doc.get("content_id") != receipt.get("content_id") or doc.get("account_slug") != receipt.get("account_slug"):
        return None
    hashes = _renditions(project, receipt)
    if not hashes:
        return None
    return {"semantic_sha256": delivery_semantic_fingerprint(project, doc), "rendition_sha256": hashes}


def current_receipt_kind(project, doc, receipt, row):
    if (receipt.get("platform") != row.get("platform") or receipt.get("account_slug") != row.get("account")
            or receipt.get("content_id") != row.get("content_id")):
        return None
    stamp = receipt_binding(project, doc, receipt)
    return receipt_kind(receipt) if stamp and stamp == receipt.get("visual_binding") else None



def native_x_publication_binding(project, doc, account, reviewer, artifact_sha256=None, *, root):
    """Existing standalone X package authority (not a second daily ledger)."""
    import json
    from contentops.platforms import graphic_brief
    from contentops.workflow.copy_review import delivery_semantic_fingerprint
    from contentops.publish.x_paths import validate_content_id
    project = Path(project).resolve()
    if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer.strip()) > 120 or re.search(
            r"[\x00-\x1f]", reviewer) or reviewer.strip().casefold() in {
                "ai", "agent", "assistant", "codex", "chatgpt", "system", "bot"}:
        raise ValueError("NAMED_HUMAN_PUBLICATION_CONFIRMATION_REQUIRED")
    ident = validate_content_id(doc.get("content_id"))
    longform = doc.get("schema") == "contentops.x-longform/v1"
    prefix = "x-longform-package" if longform else "x-package"
    receipt_ref = f"receipts/{prefix}-{ident}.json"
    receipt_path = safe_path(project, receipt_ref)
    if not receipt_path or receipt_path != (project / receipt_ref).absolute() or not receipt_path.is_file():
        raise ValueError("CURRENT_NATIVE_MANUAL_PACKAGE_REQUIRED")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    semantic = delivery_semantic_fingerprint(project, doc)
    if (not isinstance(receipt, dict)
            or receipt.get("schema") != ("contentops.x-longform-package/v1" if longform else "contentops.x-publish-package/v1")
            or receipt.get("content_id") != ident or receipt.get("account_slug") != account.get("slug")
            or receipt.get("publication_mode") != "MANUAL_ONLY" or receipt.get("status") != "AWAITING_MANUAL_PUBLISH"
            or receipt.get("semantic_sha256") != semantic or receipt.get("review") != doc.get("review")
            or not graphic_brief.image_review_evidence(project, doc, root=root).get("ok")):
        raise ValueError("CURRENT_NATIVE_MANUAL_PACKAGE_STALE")
    from datetime import datetime
    built_at = datetime.fromisoformat(str(receipt.get("built_at") or "").replace("Z", "+00:00"))
    if built_at.utcoffset() is None:
        raise ValueError("CURRENT_NATIVE_MANUAL_PACKAGE_STALE")
    receipt_sha = _digest(receipt_path)
    artifact = receipt_sha
    if longform:
        archive_ref = f"receipts/x-longform-package-{ident}.zip"
        archive = safe_path(project, archive_ref)
        if (not archive or archive != (project / archive_ref).absolute()
                or receipt.get("portable_path") != archive_ref or not archive.is_file()
                or _digest(archive) != receipt.get("portable_sha256")):
            raise ValueError("CURRENT_NATIVE_MANUAL_ARCHIVE_STALE")
        from contentops.publish import x_longform_package
        import io
        import zipfile
        expected = x_longform_package.build_package(doc, account, project, now=built_at)
        if {k:v for k,v in receipt.items() if k not in {"portable_path", "portable_sha256"}} != expected:
            raise ValueError("CURRENT_NATIVE_MANUAL_PACKAGE_STALE")
        # ZIP metadata/timestamps may differ; compare each actual delivered file.
        try:
            with zipfile.ZipFile(archive) as observed, zipfile.ZipFile(io.BytesIO(
                    x_longform_package._portable_copy(project, expected))) as generated:
                if (observed.namelist() != generated.namelist()
                        or any(observed.getinfo(name).file_size != generated.getinfo(name).file_size
                               or observed.read(name) != generated.read(name) for name in generated.namelist())):
                    raise ValueError("CURRENT_NATIVE_MANUAL_ARCHIVE_STALE")
        except (zipfile.BadZipFile, RuntimeError, OSError) as exc:
            raise ValueError("CURRENT_NATIVE_MANUAL_ARCHIVE_STALE") from exc
        artifact = receipt["portable_sha256"]
    else:
        from contentops.publish import publisher
        expected = publisher.build_package(doc, account, project, now=built_at, write_receipt=False)
        if receipt.get("receipt") != receipt_ref or {k:v for k,v in receipt.items() if k != "receipt"} != expected:
            raise ValueError("CURRENT_NATIVE_MANUAL_PACKAGE_STALE")
    if artifact_sha256 and artifact_sha256 != artifact:
        raise ValueError("PUBLISHED_ARTIFACT_MUST_MATCH_REVIEWED_RENDITION")
    return {"scope": "native_x_manual_package", "platform": "x", "content_id": ident,
            "account": account.get("slug"), "receipt_sha256": receipt_sha, "semantic_sha256": semantic,
            "artifact_sha256": artifact, "confirmed_by": reviewer.strip(),
            "platform_verification": "HUMAN_REPORTED_ONLY"}
