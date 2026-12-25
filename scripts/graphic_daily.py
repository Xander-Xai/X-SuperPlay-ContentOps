#!/usr/bin/env python3
"""Plan and scaffold the daily graphic account matrix; record explicit human reviews."""
from __future__ import annotations

import argparse
import hashlib
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import uuid
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic_article_images import article_image_refs
from contentops.graphic import visual_evidence
from contentops.platforms import graphic_brief, graphic_specs  # noqa: E402
import console_io  # noqa: E402
from contentops.workflow import copy_review, creator_grill, preresearch, shared_copy  # noqa: E402

SCHEMA = "contentops.graphic-daily/v1"
ACCOUNTS = ("x-superplay-1024", "x-superplay-future-intelligence")
ALIASES = dict(zip(ACCOUNTS, ("1024", "未来智能")))
PLATFORMS = graphic_specs.NATIVE_PROJECTS

CONTENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")


def _positions():
    return {(platform, account) for platform in PLATFORMS for account in ACCOUNTS}


def template(day, targets=None):
    """Legacy catalog or an explicitly selected, not-yet-bound target subset."""
    day_id = date.fromisoformat(day).strftime("%Y%m%d")
    explicit = targets is not None
    if explicit:
        pairs = [tuple(value.split(":", 1)) if isinstance(value, str) else tuple(value)
                 for value in targets]
        if not pairs or len(set(pairs)) != len(pairs) or not set(pairs).issubset(_positions()):
            raise ValueError("select unique platform:account targets from the graphic catalog")
    else:
        pairs = [(platform, account) for platform in PLATFORMS for account in ACCOUNTS]
    accounts = {account for _, account in pairs}
    platforms = list(dict.fromkeys(platform for platform, _ in pairs))
    return {
        "schema": SCHEMA, "day": date.fromisoformat(day).isoformat(),
        **({"selection_mode": "EXPLICIT"} if explicit else {}),
        "required_gates": ["creator_grill", "visual_evidence", "writing_context"],
        "source": {"mode": "USER_TOPIC", "reference": ""}, "shared_assets_project": "",
        "distribution": {
            "first_release_platform": "",
            "release_order": platforms,
            "min_interval_minutes": 120,
            "same_copy_same_day_allowed": False,
        },
        "editorial": {account: {"topic": "", "angle": "", "research_project": ""}
                      for account in ACCOUNTS if account in accounts},
        "targets": [
            {"platform": platform, "account": account,
             # Old no-option templates remain a catalog for historical callers.
             # Explicit selection never invents actual platform login/handles.
             "platform_account": "" if explicit else ALIASES[account], "project": "",
             "content_id": f"{day_id}-{platform}-{'1024' if account == ACCOUNTS[0] else 'future'}"}
            for platform, account in pairs
        ],
    }


def normalize_distribution(manifest):
    """Validate and normalize optional first-release and pacing rules."""
    raw = manifest.get("distribution")
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("distribution must be an object when present")
    first = str(raw.get("first_release_platform") or "").strip()
    if first and first not in PLATFORMS:
        raise ValueError(f"invalid distribution.first_release_platform: {first}")
    order_raw = raw.get("release_order")
    if order_raw is None:
        order = list(PLATFORMS)
    else:
        if (not isinstance(order_raw, list)
                or any(not isinstance(item, str) or item not in PLATFORMS for item in order_raw)
                or len(set(order_raw)) != len(order_raw)):
            raise ValueError("distribution.release_order must be a list of unique valid graphic platform IDs")
        order = list(order_raw)
    effective_order = []
    if first:
        effective_order.append(first)
    for pid in (*order, *PLATFORMS):
        if pid not in effective_order:
            effective_order.append(pid)
    interval = raw.get("min_interval_minutes", 120)
    if isinstance(interval, bool) or not isinstance(interval, int) or interval < 0:
        raise ValueError("distribution.min_interval_minutes must be a non-negative integer")
    same_copy = raw.get("same_copy_same_day_allowed", False)
    if not isinstance(same_copy, bool):
        raise ValueError("distribution.same_copy_same_day_allowed must be a boolean")
    return {
        "first_release_platform": first,
        "release_order": order,
        "effective_release_order": effective_order,
        "min_interval_minutes": interval,
        "same_copy_same_day_allowed": same_copy,
    }


def private_path(root, relative):
    if not isinstance(relative, str):
        raise ValueError("local project path must be a string")
    base = Path(root).resolve()
    candidate_ref = Path(relative)
    if candidate_ref.is_absolute() or ".." in candidate_ref.parts:
        raise ValueError("daily inputs must be repository-relative paths without parent traversal")
    cursor = base
    for part in candidate_ref.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError("daily inputs cannot traverse symlinks")
    local = shared_copy.inside(base, "projects/_local")
    path = shared_copy.inside(base, relative)
    if local not in path.parents:
        raise ValueError("daily inputs must be in projects/_local")
    return path


def validate(root, manifest):
    if not isinstance(manifest, dict):
        raise ValueError("daily graphic manifest must be an object")
    if manifest.get("schema") != SCHEMA:
        raise ValueError("incorrect daily graphic manifest schema")
    required_gates = manifest.get("required_gates", [])
    if (not isinstance(required_gates, list)
            or any(not isinstance(item, str) for item in required_gates)):
        raise ValueError("required_gates must be a list of gate names")
    date.fromisoformat(manifest["day"])
    source = manifest.get("source")
    if (not isinstance(source, dict) or source.get("mode") not in {"USER_TOPIC", "HOTSPOT_DISCOVERY"}
            or not isinstance(source.get("reference"), str)):
        raise ValueError("source requires USER_TOPIC or HOTSPOT_DISCOVERY and a reference")
    shared = manifest.get("shared_assets_project", "")
    if not isinstance(shared, str) or (shared and not (private_path(root, shared) / "assets").is_dir()):
        raise ValueError("shared_assets_project must identify a local project with an assets directory")
    normalize_distribution(manifest)
    mode = manifest.get("selection_mode", "LEGACY_MATRIX")
    if mode not in {"EXPLICIT", "LEGACY_MATRIX"}:
        raise ValueError("invalid graphic target selection mode")
    editorial = manifest.get("editorial")
    if not isinstance(editorial, dict) or not set(editorial).issubset(ACCOUNTS):
        raise ValueError("unknown editorial account")
    if mode == "LEGACY_MATRIX" and set(editorial) != set(ACCOUNTS):
        raise ValueError("the historical manifest needs both editorial accounts")
    if not set(PLATFORMS).issubset(graphic_specs.platform_ids()):
        raise ValueError("the daily matrix and platform specifications disagree")
    rows = manifest.get("targets")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("expected a list of target objects")
    rows = [{"platform_account": "", **row} for row in rows]
    if any(any(not isinstance(row.get(k), str) for k in ("platform", "account", "platform_account", "project", "content_id")) for row in rows):
        raise ValueError("target platform, account, alias, project and content ID must be strings")
    expected = _positions()
    positions = {(row["platform"], row["account"]) for row in rows}
    if not rows or len(positions) != len(rows) or not positions.issubset(expected):
        raise ValueError("selected target positions must be unique and configured")
    if mode == "LEGACY_MATRIX" and positions != expected:
        raise ValueError("historical manifest needs the full matrix; select EXPLICIT for a subset")
    active_accounts = {row["account"] for row in rows if not row.get("skip_reason")}
    if not active_accounts.issubset(editorial):
        raise ValueError("each active target needs its own editorial account")
    for account in active_accounts:
        record = editorial[account]
        if not isinstance(record, dict) or any(not isinstance(record.get(k), str) for k in ("topic", "angle", "research_project")):
            raise ValueError("each active account needs a separate topic, angle and research_project")
        if record["research_project"]:
            private_path(root, record["research_project"])
    if mode == "EXPLICIT":
        first = (manifest.get("distribution") or {}).get("first_release_platform")
        if first and first.strip() not in {r["platform"] for r in rows if not r.get("skip_reason")}:
            raise ValueError("first release must be an active selected platform")
    projects, accounts, content_ids = set(), set(), set()
    for row in rows:
        if "skip_reason" in row:
            if not isinstance(row["skip_reason"], str) or not row["skip_reason"].strip():
                raise ValueError("skip_reason must be a non-empty string")
            # A skipped historic target is neither an active identity nor a
            # reason to touch its file tree or demand fresh account access.
            continue
        if row["project"]:
            project = private_path(root, row["project"])
            if any(project == used or project in used.parents or used in project.parents for used in projects):
                raise ValueError("each platform account needs its own target project")
            projects.add(project)
        alias = row["platform_account"].strip()
        if alias:
            key = row["platform"], alias.casefold()
            if key in accounts:
                raise ValueError("distinct platform accounts need distinct aliases")
            accounts.add(key)
        if row["content_id"] and not CONTENT_ID.fullmatch(row["content_id"]):
            raise ValueError("invalid target content ID")
        if row["content_id"]:
            content_key = (row["platform"], row["content_id"].casefold())
            if content_key in content_ids:
                raise ValueError("content IDs must be unique within each platform")
            content_ids.add(content_key)
        for field, required in (("handoff_review", ("reviewer", "copy_sha256", "receipt_sha256")),
                                ("metrics_review", ("reviewer", "post_url"))):
            if field in row:
                review = row[field]
                if not isinstance(review, dict) or any(
                    not isinstance(review.get(name), str) or not review[name].strip() for name in required
                ):
                    raise ValueError(f"{field} is missing required fields")
        if "metrics_review" in row and not isinstance(row["metrics_review"].get("windows"), dict):
            raise ValueError("metrics_review requires window states")
    return rows


def validate_batch_layout(root, manifest_path, rows):
    """Keep manifest targets below their batch directory so manifest links resolve."""
    batch_dir = Path(manifest_path).resolve().parent
    for row in rows:
        if row.get("skip_reason") or not row.get("project"):
            continue
        project = private_path(root, row["project"])
        if batch_dir not in project.parents:
            raise ValueError(
                f"target project must be inside its manifest batch directory: {row['platform']}:{row['account']}"
            )
        for ancestor in (project, *project.parents):
            if ancestor == batch_dir:
                break
            candidate = ancestor / "daily-manifest.json"
            if candidate.exists() or candidate.is_symlink():
                raise ValueError("target project has a competing nested daily manifest")


def research_for(root, record, account, source, *, require_creator_grill=True):
    path = record["research_project"]
    if not source["reference"].strip() or not record["topic"].strip() or not record["angle"].strip() or not path:
        return {"status": "AWAITING_TOPIC_OR_RESEARCH"}
    project = private_path(root, path)
    report = preresearch.check(project)
    if not (report["ok"] or preresearch.can_co_sign_with_copy(report)):
        return {"status": report["state"]}
    grill = None
    if require_creator_grill:
        grill = creator_grill.check_creator_grill(project, research_project=project)
        if not grill.get("ok"):
            return {
                "status": f"CREATOR_GRILL_{str(grill.get('status') or 'BLOCKED')}",
                "research_state": report.get("state"),
                "creator_grill_state": grill.get("status"),
            }
    intent = shared_copy.document(project / preresearch.INTENT_FILE)
    if (report["intent_bound_to_brief"] is not True or intent.get("account_id") != account
            or intent.get("topic") != record["topic"] or intent.get("route_mode") != source["mode"]):
        return {"status": "RESEARCH_SCOPE_MISMATCH"}
    evidence = project / preresearch.EVIDENCE_FILE
    if report["ok"]:
        return {"status": "APPROVED", "research_sha256": report["artifacts_sha256"],
                "evidence_sha256": shared_copy.digest(shared_copy.read(evidence)),
                "creator_grill_sha256": grill.get("grill_sha256") if grill else None}
    return {"status": "CO_SIGN_WITH_COPY", "research_state": report["state"],
            "research_sha256": report["artifacts_sha256"],
            "evidence_sha256": shared_copy.digest(shared_copy.read(evidence)),
            "creator_grill_sha256": grill.get("grill_sha256") if grill else None}


def target_metadata(project, row):
    platform = row["platform"]
    if platform == "x":
        from contentops.publish.x_paths import (content_record_path, resolve_inside,
                                                validate_content_id, verify_record_id)
        content_id = validate_content_id(row["content_id"])
        post_candidate = resolve_inside(project, f"posts/{content_id}.json")
        longform_candidate = resolve_inside(project, f"longform/{content_id}.json")
        if post_candidate is None or longform_candidate is None:
            raise ValueError("CONTENT_RECORD_PATH_INVALID")
        candidate = content_record_path(project, content_id,
            kind="longform" if longform_candidate.is_file() else "short")
        if candidate.is_file():
            verify_record_id(shared_copy.document(candidate), content_id)
            return candidate
        brief_candidate = shared_copy.inside(project, "brief.json")
        if brief_candidate.is_file() and (project / "article.md").is_file():
            return brief_candidate
        return post_candidate
    if platform == "weibo":
        brief_path = project / "brief.json"
        post_path = project / "weibo-post.json"
        if brief_path.is_file() and post_path.is_file():
            # Raises AMBIGUOUS_PROJECT_INPUT when the two disagree; the plan
            # records TARGET_COPY_UNREADABLE instead of picking arbitrarily.
            graphic_brief.load_delivery_brief(project, "weibo")
        if brief_path.is_file():
            return shared_copy.inside(project, "brief.json")
        return shared_copy.inside(project, "weibo-post.json")
    return shared_copy.inside(project, "brief.json")


def copy_digest(project, row, metadata):
    if row["platform"] == "x":
        if isinstance(metadata.get("post_copy"), dict):
            copy = metadata["post_copy"].get("parts")
            if not isinstance(copy, list) or not all(isinstance(part, str) for part in copy):
                raise ValueError("invalid X draft text")
            text = "\n".join(copy)
        elif isinstance(metadata.get("body"), dict) and (
                isinstance(metadata["body"].get("sections"), list) or isinstance(metadata["body"].get("parts"), list)):
            text = visual_evidence.body_text(project, metadata)
        else:
            text = shared_copy.read(shared_copy.inside(project, "article.md")).decode("utf-8")
            text = re.sub(r"(?m)^#{1,6}\s+.*$|!\[[^\]]*\]\([^)]*\)", "", text)
    else:
        if row["platform"] == "weibo":
            metadata = graphic_brief.brief_to_weibo_post(metadata)
            content_id = metadata.get("content_id") or "weibo-001"
            if not isinstance(content_id, str) or not CONTENT_ID.fullmatch(content_id):
                raise ValueError("invalid Weibo content ID")
            if metadata.get("article_path", "article.md") != "article.md":
                raise ValueError("daily Weibo drafts must use article.md")
            for asset in metadata.get("images") or []:
                shared_copy.inside(project, asset["path"])
            if metadata.get("cover"):
                shared_copy.inside(project, metadata["cover"])
        if metadata.get("cover_art"):
            shared_copy.inside(project, metadata["cover_art"])
        text = shared_copy.read(shared_copy.inside(project, "article.md")).decode("utf-8")
        # A changed Markdown heading or image caption does not make the body distinct.
        text = re.sub(r"(?m)^#{1,6}\s+.*$|!\[[^\]]*\]\([^)]*\)", "", text)
    if not text.strip():
        raise ValueError("empty editorial body")
    normalized = " ".join(text.casefold().split())
    return shared_copy.digest(normalized.encode("utf-8"))


def target_shape(project, row, metadata, *, require_image_review=True,
                 require_writing_context=False, require_assets=True, root=ROOT):
    """Apply the shared title/body and asset-count contract during planning."""
    platform = row["platform"]
    is_x_article = False
    if platform == "x":
        if isinstance(metadata.get("post_copy"), dict):
            parts = (metadata.get("post_copy") or {}).get("parts") or []
            title = ""
            body = "\n".join(str(part) for part in parts)
            image = metadata.get("image")
            image_refs = [str(image.get("path") or "")] if isinstance(image, dict) else []
        elif isinstance(metadata.get("body"), dict) and (
                isinstance(metadata["body"].get("sections"), list) or isinstance(metadata["body"].get("parts"), list)):
            is_x_article = True
            title = str(metadata.get("title") or "").strip()
            body = visual_evidence.body_text(project, metadata)
            image_refs = [
                str(item.get("path") or "") for item in metadata.get("media") or []
                if isinstance(item, dict) and str(item.get("role") or "").strip().lower() != "cover"
            ]
        else:
            is_x_article = True
            title = str(metadata.get("title") or "").strip()
            article = shared_copy.inside(project, str(metadata.get("article_path") or "article.md"))
            body = shared_copy.read(article).decode("utf-8") if article.is_file() else ""
            image_refs = article_image_refs(body)
    else:
        title = str(metadata.get("title") or "")
        article = shared_copy.inside(project, str(metadata.get("article_path") or "article.md"))
        # A legitimate new brief precedes the author's approved copy. Report
        # missing content/rights/research rather than claiming a broken brief.
        body = shared_copy.read(article).decode("utf-8") if article.is_file() else ""
        image_refs = article_image_refs(body)

    if is_x_article:
        blockers = []
        warnings = []
        if not title and metadata.get("format") != "longer_post":
            blockers.append("TITLE_MISSING")
        if not body.strip():
            blockers.append("BODY_EMPTY")
        shaped = {"title_len": len(title), "body_len": len(body.strip()), "blockers": blockers, "warnings": warnings}
    else:
        shaped = graphic_specs.shape(platform, title, body, use_pack_projection=False)
        blockers = list(shaped.get("blockers") or [])
        warnings = list(shaped.get("warnings") or [])

    spec = graphic_specs.spec(platform)
    if require_assets and spec.get("needs_cover"):
        cover = metadata.get("cover")
        if isinstance(cover, dict):
            cover = cover.get("path")
        cover_ref = str(cover or metadata.get("cover_art") or "").strip()
        candidates = [cover_ref] if cover_ref else [
            "assets/cover-235.png", "assets/cover-16x9.png", "assets/cover-169.png",
        ]
        cover_exists = False
        for ref in candidates:
            if not ref:
                continue
            try:
                cover_path = shared_copy.inside(project, ref)
            except ValueError:
                blockers.append("COVER_REF_ESCAPES_PROJECT")
                continue
            cover_exists = cover_exists or cover_path.is_file()
        if not cover_exists:
            blockers.append("COVER_REQUIRED")

    from contentops.graphic import image_router
    requirements = image_router.inline_requirements(platform)
    count = len({ref for ref in image_refs if ref.strip() and not ref.startswith(("http://", "https://", "//", "data:", "#"))
                 and (project / ref).is_file()})
    if require_assets:
        for ref in image_refs:
            cleaned = ref.strip()
            if cleaned and not cleaned.startswith(("http://", "https://", "//", "data:", "#")):
                candidate = Path(cleaned) if Path(cleaned).is_absolute() else project / cleaned
                if not candidate.is_file():
                    blockers.append(f"INLINE_IMAGE_MISSING:{cleaned}")
    review_evidence = graphic_brief.image_review_evidence(project, metadata, root=root)
    if "inline_images" in review_evidence and require_assets:
        count = review_evidence["inline_images"]
    if require_assets and count < requirements["minimum"]:
        blockers.append(f"INLINE_IMAGES_BELOW_MINIMUM:{count}<{requirements['minimum']}")
    elif require_assets and count < requirements["recommended"]:
        warnings.append(f"INLINE_IMAGES_BELOW_RECOMMENDED:{count}<{requirements['recommended']}")
    if require_image_review:
        blockers.extend(review_evidence["blockers"])
    writing_doc = dict(metadata)
    writing_doc.setdefault("platform", platform)
    writing_context = graphic_brief.writing_context_state(
        project, writing_doc, root=root, required_override=require_writing_context,
    )
    if not writing_context["ok"]:
        blockers.extend(writing_context.get("blockers") or [writing_context["status"]])
    return {
        "title_length": shaped.get("title_len"),
        "body_length": shaped.get("body_len"),
        "inline_images": count,
        "inline_image_minimum": requirements["minimum"],
        "inline_images_recommended": requirements["recommended"],
        "image_review": review_evidence,
        "writing_context": writing_context,
        "blockers": list(dict.fromkeys(blockers)),
        "warnings": list(dict.fromkeys(warnings)),
    }


def plan(root, manifest, *, require_image_review=True, require_assets=True):
    rows = validate(root, manifest)
    editorial = {}
    permissions = {}
    active_accounts = {row["account"] for row in rows if not row.get("skip_reason")}
    for account in ACCOUNTS:
        if account not in active_accounts:
            if any(row["account"] == account for row in rows):
                editorial[account] = {"status": "NO_ACTIVE_TARGETS", "angle": ""}
            continue
        record = manifest["editorial"][account]
        dna_path = f"config/accounts/{account}.json"
        try:
            raw = shared_copy.read(shared_copy.inside(root, dna_path))
            dna = json.loads(raw)
            if not isinstance(dna, dict) or dna.get("slug") != account:
                raise ValueError("account mismatch")
        except (OSError, ValueError):
            editorial[account] = {"status": "ACCOUNT_UNAVAILABLE", "angle": record["angle"]}
            permissions[account] = set()
            continue
        roles = dna.get("platform_roles")
        permissions[account] = {
            key for key, role in (roles.items() if isinstance(roles, dict) else ())
            if isinstance(role, dict) and isinstance(role.get("role"), str) and role["role"].strip()
            and role.get("status") in ("ACTIVE", "DERIVED", "EXPERIMENT")
        }
        research_ref = record["research_project"]
        if research_ref:
            research_ref = private_path(root, research_ref).relative_to(Path(root).resolve()).as_posix()
        editorial[account] = {
            **research_for(
                root, record, account, manifest["source"],
                require_creator_grill="creator_grill" in (manifest.get("required_gates") or []),
            ),
            "research_project": research_ref,
            "topic": record["topic"], "angle": record["angle"], "dna": dna_path,
            "dna_sha256": shared_copy.digest(raw), "promise": dna.get("promise"),
        }
    angles = {editorial[account]["angle"].strip().casefold() for account in active_accounts
              if editorial[account]["angle"].strip()}
    same_angle = (len(active_accounts) > 1 and len(angles) == 1
                  and all(editorial[account]["angle"].strip() for account in active_accounts))
    planned = []
    for row in rows:
        platform, account = row["platform"], row["account"]
        script, role = PLATFORMS[platform]
        blockers = []
        allowed = graphic_brief.allowed_accounts(platform)
        account_allowed = (not allowed) or account in allowed
        if row.get("skip_reason"):
            planned.append({**row, "role": role, "adapter": script, "blockers": [],
                            "copy_error": None, "platform_shape": None, "copy_sha256": None,
                            "allowed_accounts": list(allowed), "account_allowed": bool(account_allowed),
                            "status": "SKIPPED", "binding": "NOT_SELECTED_FOR_EXECUTION",
                            "machine_verified_account": False})
            continue
        if not (root / "scripts" / script).is_file():
            blockers.append("ADAPTER_UNAVAILABLE")
        elif not account_allowed:
            blockers.append("ADAPTER_LOCKED_TO_1024" if tuple(allowed) == (ACCOUNTS[0],)
                            else "ACCOUNT_NOT_ALLOWED")
        if ("gzh" if platform == "wechat_article" else platform) not in permissions[account]:
            blockers.append("PLATFORM_NOT_AUTHORIZED")
        if not row["platform_account"].strip():
            blockers.append("ACCOUNT_BINDING_MISSING")
        if not row["content_id"]:
            blockers.append("CONTENT_ID_REQUIRED")
        ed_status = editorial[account]["status"]
        co_sign_pending = ed_status == "CO_SIGN_WITH_COPY"
        if ed_status not in {"APPROVED", "CO_SIGN_WITH_COPY"}:
            blockers.append(ed_status)
        if same_angle:
            blockers.append("ACCOUNT_ANGLES_IDENTICAL")
        fingerprint = None
        copy_error = None
        shape = None
        if not row["project"]:
            blockers.append("AWAITING_TARGET_COPY")
        else:
            project = private_path(root, row["project"])
            try:
                metadata = shared_copy.document(target_metadata(project, row))
                fingerprint = copy_digest(project, row, metadata)
            except (KeyError, TypeError, ValueError, OSError) as exc:
                blockers.append("TARGET_COPY_UNREADABLE")
                copy_error = {
                    "code": str(getattr(exc, "code", "") or "TARGET_COPY_UNREADABLE"),
                    "detail": str(exc)[:400],
                }
            else:
                try:
                    shape = target_shape(
                        project, row, metadata,
                        require_image_review=require_image_review,
                        require_writing_context="writing_context" in (manifest.get("required_gates") or []),
                        require_assets=require_assets,
                        root=root,
                    )
                    blockers.extend(shape["blockers"])
                except (KeyError, TypeError, ValueError, OSError) as exc:
                    blockers.append("PLATFORM_SHAPE_UNREADABLE")
                    copy_error = {"code": "PLATFORM_SHAPE_UNREADABLE", "detail": str(exc)[:400]}
                if ("visual_evidence" in manifest.get("required_gates", []) and metadata.get("visual_evidence_required") is not True):
                    blockers.append("VISUAL_EVIDENCE_REQUIRED")
                if metadata.get("account_slug") != account:
                    blockers.append("TARGET_ACCOUNT_MISMATCH")
                if (manifest.get("selection_mode") == "EXPLICIT" and metadata.get("platform") != platform
                        and not (platform == "x" and metadata.get("platform") is None
                                 and metadata.get("schema") == "contentops.x-longform/v1")):
                    blockers.append("TARGET_PLATFORM_MISMATCH")
                if row["content_id"] and metadata.get("content_id") != row["content_id"]:
                    blockers.append("TARGET_CONTENT_ID_MISMATCH")
        planned.append({**row, "role": role, "adapter": script, "blockers": blockers,
                        "copy_error": copy_error if row["project"] else None,
                        "platform_shape": shape,
                        "copy_sha256": fingerprint,
                        "allowed_accounts": list(allowed),
                        "account_allowed": bool(account_allowed),
                        "status": "BLOCKED" if blockers else
                        "READY_FOR_COPY_REVIEW" if co_sign_pending else "READY_TO_BUILD",
                        "binding": "NAMED" if row["platform_account"].strip() else "UNCONFIRMED",
                        "machine_verified_account": False,
                        "account_authorization": "OWNER_CONFIRMATION_REQUIRED"})
    duplicate = Counter((row["platform"], row["copy_sha256"]) for row in planned
                        if row["copy_sha256"] and row["status"] != "SKIPPED")
    for row in planned:
        if row["status"] != "SKIPPED" and duplicate[row["platform"], row["copy_sha256"]] > 1:
            row["blockers"].append("DUPLICATE_ACCOUNT_COPY")
            row["status"] = "BLOCKED"
    distribution = normalize_distribution(manifest)
    active_by_account: dict[str, set[str]] = {}
    for row in planned:
        if row["status"] != "SKIPPED":
            active_by_account.setdefault(row["account"], set()).add(row["platform"])
    sensitive_active = sorted({
        row["platform"] for row in planned
        if row["status"] != "SKIPPED"
        and graphic_specs.compliance(row["platform"]).get("first_release_sensitive")
    })
    dist_warnings: list[str] = []
    if any(len(plats) >= 2 for plats in active_by_account.values()) and not distribution["first_release_platform"]:
        dist_warnings.append(
            "FIRST_RELEASE_NOT_DECLARED: 多个平台同批活跃但未声明首发平台，可能影响头条/掘金/公众号首发或原创权益"
        )
    active_platforms = {row["platform"] for row in planned if row["status"] != "SKIPPED"}
    if manifest.get("selection_mode") == "EXPLICIT":
        distribution["effective_release_order"] = [p for p in distribution["effective_release_order"] if p in active_platforms]
    if sum(row["platform"] == "toutiao" and row["status"] != "SKIPPED" for row in planned) > 1:
        dist_warnings.append("TOUTIAO_ACCOUNT_SUBJECT_UNVERIFIED: 两个候选品牌不是两个已认证个人头条号；需本人核对实际账号主体")
    distribution["first_release_sensitive_active"] = sensitive_active
    distribution["warnings"] = dist_warnings
    missing_positions = sorted(_positions() - {(row["platform"], row["account"]) for row in planned})
    return {"schema": SCHEMA, "day": manifest["day"], "source": manifest["source"], "editorial": editorial,
            "selection_mode": manifest.get("selection_mode", "LEGACY_MATRIX"),
            "not_selected_targets": [{"platform": p, "account": a, "status": "NOT_SELECTED"} for p, a in missing_positions],
            "distribution": distribution,
            "targets": planned, "counts": dict(Counter(row["status"] for row in planned)),
            "external_action": "none", "production_ready": False, "publish_authorized": False}


def scaffold(root, manifest_path, *, confirm=False):
    """Create missing target skeletons and stage shared assets without overwrites."""
    root = Path(root).resolve()
    manifest_input = Path(manifest_path)
    if manifest_input.is_symlink():
        raise ValueError("manifest symlinks are not accepted by scaffold")
    manifest_path = manifest_input.resolve()
    batch_dir = manifest_path.parent
    manifest_rel = manifest_path.relative_to(root).as_posix()
    private_path(root, manifest_rel)
    if manifest_path.name != "daily-manifest.json" or not manifest_path.is_file():
        raise ValueError("scaffold requires an existing daily-manifest.json")
    manifest = shared_copy.document(manifest_path)
    rows = validate(root, manifest)
    updated = json.loads(json.dumps(manifest, ensure_ascii=False))
    creations: list[tuple[Path, bytes, str]] = []
    target_projects: list[tuple[dict, Path]] = []
    shared_asset_count = 0

    for row, write_row in zip(rows, updated["targets"]):
        if row.get("skip_reason"):
            continue
        platform, account = row["platform"], row["account"]
        content_id = row["content_id"] or (
            f"{date.fromisoformat(manifest['day']):%Y%m%d}-{platform}-"
            f"{'1024' if account == ACCOUNTS[0] else 'future'}"
        )
        write_row["content_id"] = content_id
        relative = row["project"] or (
            manifest_path.parent / "targets" / platform / account
        ).relative_to(root).as_posix()
        project = private_path(root, relative)
        if batch_dir.resolve() not in project.parents:
            raise ValueError(f"scaffold target must stay inside the manifest batch directory: {relative}")
        write_row["project"] = relative
        target_projects.append((write_row, project))
        topic = str(manifest["editorial"][account].get("topic") or "").strip()
        if platform == "x":
            destination = project / "posts" / f"{content_id}.json"
            post = {
                "schema": "contentops.x-post/v2", "platform": "x", "content_id": content_id,
                "account_slug": account, "language": "zh-CN", "post_format": "text",
                "mode": "", "topic": topic, "sources": [], "audience_job": "",
                "proof_grade": "P0", "unique_artifact_ref": "", "experiment_variable": "",
                "label": "", "theses": [], "red_team": [], "post_copy": {"parts": []},
                "writing_context_required": True, "visual_evidence_required": True, "review": None, "status": "draft",
                "image_brief": "", "image": None, "image_status": "missing", "alt_text": "",
                "prompt_ref": "", "provenance": None,
                "originality": {"purpose": "general_writing", "author_input": {"state": "none",
                    "kind": None, "ref": None, "declared_by": None, "declared_at": None},
                    "ai_assistance": [], "platform_eligibility": "NOT_ASSESSED"},
                "source_category": "", "source_angles": [], "status_url": None,
                "scheduled_for": None, "metrics": None,
                "notes": "Scaffold only. Fill and review every field before packaging.",
            }
            payload = (json.dumps(post, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            project_yaml = project / "project.yaml"
            if not project_yaml.exists():
                creations.append((
                    project_yaml,
                    f"schema: contentops.project/v1\naccount_slug: {account}\n".encode("utf-8"),
                    "X project identity",
                ))
        else:
            destination = project / "brief.json"
            try:
                brief = graphic_brief.build_delivery_brief(
                    platform=platform, account_slug=account, topic=topic, title=topic,
                    extra={"content_id": content_id}, root=root,
                )
            except graphic_brief.BriefBuildError:
                brief = {
                    "schema": graphic_brief.DELIVERY_BRIEF_SCHEMA,
                    "platform": platform, "account_slug": account, "topic": topic,
                    "title": topic, "digest": "", "article_path": "article.md",
                    "content_id": content_id, "upstream_review_required": True,
                    "creator_grill_required": True, "writing_context_required": True, "visual_evidence_required": True,
                    "writing_context_sha256": graphic_brief.writing_context_payload(
                        account, platform, root=root,
                    )["context_sha256"],
                }
            payload = (json.dumps(brief, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            article = project / "article.md"
            if not article.exists():
                creations.append((article, b"", "empty article placeholder"))
        if not destination.exists():
            creations.append((destination, payload, "target template"))
        elif destination.is_symlink():
            raise ValueError(f"refusing target symlink: {destination.relative_to(root).as_posix()}")

    shared_ref = str(manifest.get("shared_assets_project") or "").strip()
    if shared_ref:
        source_assets = private_path(root, shared_ref) / "assets"
        if source_assets.is_symlink() or private_path(root, shared_ref) not in source_assets.resolve().parents:
            raise ValueError("shared assets directory must stay inside its project")
        for source in sorted(source_assets.rglob("*")):
            if source.is_symlink():
                raise ValueError(f"shared assets cannot contain symlinks: {source.name}")
            if not source.is_file():
                continue
            source_bytes = source.read_bytes()
            for _, project in target_projects:
                destination = project / "assets" / "shared" / source.relative_to(source_assets)
                if destination.exists():
                    if destination.is_symlink() or destination.read_bytes() != source_bytes:
                        raise ValueError(
                            "shared asset conflicts with existing target file: "
                            + destination.relative_to(root).as_posix()
                        )
                    continue
                creations.append((destination, source_bytes, "shared asset copy"))
                shared_asset_count += 1

    manifest_payload = None
    if updated != manifest:
        manifest_payload = (json.dumps(updated, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    if not confirm:
        return {
            "schema": SCHEMA, "status": "PREVIEW", "targets": len(target_projects),
            "files_to_create": [path.relative_to(root).as_posix() for path, _, _ in creations],
            "shared_asset_copies": shared_asset_count,
            "manifest_update_required": manifest_payload is not None,
            "external_action": "none",
        }

    for destination, payload, kind in creations:
        if destination.exists():
            if destination.is_symlink() or destination.read_bytes() != payload:
                raise ValueError(f"scaffold would overwrite existing work: {destination}")
    for _, project in target_projects:
        project.mkdir(parents=True, exist_ok=True)
        for child in ("assets", "receipts", "posts"):
            (project / child).mkdir(parents=True, exist_ok=True)
    for destination, payload, _kind in creations:
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with destination.open("xb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
        except FileExistsError:
            if destination.is_symlink() or destination.read_bytes() != payload:
                raise ValueError(f"scaffold race: existing file differs: {destination}")
    if manifest_payload is not None:
        temp = manifest_path.with_name(manifest_path.name + ".scaffold.tmp")
        with temp.open("xb") as handle:
            handle.write(manifest_payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, manifest_path)
    return {
        "schema": SCHEMA, "status": "SCAFFOLDED", "targets": len(target_projects),
        "files_created": [path.relative_to(root).as_posix() for path, _, _ in creations],
        "shared_asset_copies": shared_asset_count,
        "manifest_updated": manifest_payload is not None,
        "reviews": "handoff_review and metrics_review remain explicit human records",
        "external_action": "none",
    }


def _manifest_target(root, manifest_path, platform, account):
    manifest_input = Path(manifest_path).absolute()
    if manifest_input.is_symlink():
        raise ValueError("manifest symlinks are not accepted by review commands")
    relative = manifest_input.relative_to(Path(root).resolve()).as_posix()
    manifest_path = private_path(root, relative)
    if manifest_path != manifest_input:
        raise ValueError("manifest symlinks are not accepted by review commands")
    if manifest_path.name != "daily-manifest.json":
        raise ValueError("review commands require a regular daily-manifest.json")
    manifest = shared_copy.document(manifest_path)
    validate(root, manifest)
    matches = [row for row in manifest["targets"]
               if row["platform"] == platform and row["account"] == account]
    if len(matches) != 1:
        raise ValueError(f"target is not unique in manifest: {platform}:{account}")
    row = matches[0]
    if row.get("skip_reason") or not row.get("project"):
        raise ValueError("target must be active and have a project")
    return manifest_path, manifest, row, private_path(root, row["project"])


def _write_manifest(manifest_path, manifest):
    temp = manifest_path.with_name(manifest_path.name + f".{uuid.uuid4().hex}.tmp")
    payload = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    try:
        with temp.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, manifest_path)
    finally:
        if temp.exists():
            temp.unlink()


def delivery_receipt_path(project, row):
    platform, content_id = row["platform"], row["content_id"]
    rel = (f"deliveries/{content_id}/x-delivery-receipt.json" if platform == "x" else
           "receipts/weibo-delivery-receipt.json" if platform == "weibo" else
           f"{'gzh' if platform == 'wechat_article' else platform}-delivery-receipt.json")
    path = Path(project) / rel
    if path.is_symlink() or path.resolve() != path.absolute():
        raise ValueError("TARGET_RECEIPT_PATH_REFUSED")
    if Path(project).resolve() not in path.resolve().parents:
        raise ValueError("TARGET_RECEIPT_PATH_REFUSED")
    return path


def is_named_human(value):
    return (isinstance(value, str) and bool(value.strip()) and len(value.strip()) <= 120
            and not re.search(r"[\x00-\x1f]", value)
            and value.strip().casefold() not in {"ai", "agent", "assistant", "codex", "chatgpt", "system", "bot"})


def _checked_file_digests(project, files):
    if not isinstance(files, dict) or not files:
        raise ValueError("CURRENT_RENDITION_FINGERPRINT_REQUIRED")
    for ref, sha in files.items():
        path = visual_evidence.safe_path(project, ref)
        lexical = project / str(ref)
        if (not path or path != lexical.absolute() or not path.is_file()
                or not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha)
                or visual_evidence._digest(path) != sha):
            raise ValueError("CURRENT_REVIEWED_ARTIFACT_CHANGED")
    return dict(files)


def formal_draft_authority(root, manifest_path, manifest_sha256, *, platform, account, project,
                           content_id, observed_handle, confirmed_by, preview_required=True):
    """One current non-X draft authority, backed by the existing manifest.

    The pre-rendered target must have its own named human handoff review;
    authorial copy consent is not consent for a rendition or an external write.
    The caller must also own the checkout execution mutex (delivery_gate).
    """
    root = Path(root).resolve()
    project = Path(project).resolve()
    manifest_path, manifest, row, selected = _manifest_target(root, manifest_path, platform, account)
    if shared_copy.digest(shared_copy.read(manifest_path)) != manifest_sha256:
        raise ValueError("BATCH_MANIFEST_CHANGED")
    validate_batch_layout(root, manifest_path, validate(root, manifest))
    if platform == "x" or selected != project or row["content_id"] != content_id:
        raise ValueError("TARGET_IDENTITY_MISMATCH")
    if not is_named_human(confirmed_by):
        raise ValueError("NAMED_HUMAN_DRAFT_CONFIRMATION_REQUIRED")
    if (not isinstance(observed_handle, str) or not row["platform_account"].strip()
            or observed_handle.strip().casefold() != row["platform_account"].strip().casefold()):
        raise ValueError("PLATFORM_ACCOUNT_IDENTITY_MISMATCH")
    if not {"creator_grill", "visual_evidence"}.issubset(manifest.get("required_gates") or []):
        raise ValueError("CURRENT_MANIFEST_GATES_REQUIRED")
    metadata = shared_copy.document(target_metadata(project, row))
    if (metadata.get("account_slug") != account or metadata.get("content_id") != content_id
            or metadata.get("platform") != platform):
        raise ValueError("TARGET_IDENTITY_MISMATCH")
    if metadata.get("visual_evidence_required") is not True:
        raise ValueError("CURRENT_VISUAL_CONTRACT_REQUIRED")
    editorial = manifest["editorial"][account]
    research_project = private_path(root, editorial["research_project"])
    if graphic_brief.resolve_research_project(project, metadata, root=root) != research_project:
        raise ValueError("TARGET_RESEARCH_MANIFEST_MISMATCH")
    research_scope = research_for(root, editorial, account, manifest["source"], require_creator_grill=True)
    if research_scope["status"] != "APPROVED":
        raise ValueError("CURRENT_UPSTREAM_COPY_REVIEW_REQUIRED")
    upstream = graphic_brief.upstream_review_state(
        project, metadata, require=True, research_project=research_project, root=root)
    if not upstream.get("ok") or upstream.get("status") != "APPROVED":
        raise ValueError("CURRENT_UPSTREAM_COPY_REVIEW_REQUIRED")
    review = upstream.get("copy_review") or {}
    grill = upstream.get("creator_grill") or {}
    research = upstream.get("research") or {}
    if not is_named_human(review.get("reviewer")) or not review.get("copy_sha256") or not grill.get("ok"):
        raise ValueError("CURRENT_NAMED_REVIEW_REQUIRED")
    writing = graphic_brief.writing_context_state(
        project, {**metadata, "platform": platform}, root=root, required_override=True)
    if not writing.get("ok") or not writing.get("context_sha256"):
        raise ValueError("CURRENT_WRITING_CONTEXT_REQUIRED")
    visual = graphic_brief.image_review_evidence(project, metadata, root=root)
    if not visual.get("ok"):
        raise ValueError("CURRENT_VISUAL_RIGHTS_REVIEW_REQUIRED")
    selected_visuals = {image["path"]: image["sha256"] for image in visual["images"] if image.get("ok")}
    if selected_visuals:
        _checked_file_digests(project, selected_visuals)
    semantic = copy_review.delivery_semantic_fingerprint(project, metadata)
    handoff = row.get("handoff_review") or {}
    if (not is_named_human(handoff.get("reviewer")) or handoff.get("scope") != "target_handoff"
            or handoff.get("handoff_kind") != "LOCAL_PREVIEW" or handoff.get("platform") != platform
            or handoff.get("account") != account or handoff.get("content_id") != content_id
            or handoff.get("platform_account") != row["platform_account"].strip()
            or handoff.get("copy_sha256") != review["copy_sha256"]
            or not re.fullmatch(r"[0-9a-f]{64}", str(handoff.get("receipt_sha256") or ""))):
        raise ValueError("CURRENT_NAMED_LOCAL_PREVIEW_REVIEW_REQUIRED")
    binding = handoff.get("visual_binding")
    if not isinstance(binding, dict) or binding.get("semantic_sha256") != semantic:
        raise ValueError("CURRENT_LOCAL_PREVIEW_REVIEW_STALE")
    renditions = _checked_file_digests(project, binding.get("rendition_sha256"))
    # The real provider input is not necessarily the preview HTML/Markdown.
    # New formal review binds both rather than a decorative preview alone.
    mandatory = {"wechat_article": {"article.json", "article.html"},
                 "zhihu": {"article.zhihu.html", "article.zhihu.md"},
                 "csdn": {"csdn-sync.md"}, "toutiao": {"article.html"},
                 "juejin": {"preview.html"}}
    if not mandatory.get(platform, set()).issubset(renditions):
        raise ValueError("CURRENT_NATIVE_TRANSPORT_RENDITION_REQUIRED")
    if preview_required:
        receipt_path = delivery_receipt_path(project, row)
        receipt = shared_copy.document(receipt_path)
        if (visual_evidence.current_receipt_kind(project, metadata, receipt, row) != "LOCAL_PREVIEW"
                or receipt.get("visual_binding") != binding
                or shared_copy.digest(shared_copy.read(receipt_path)) != handoff["receipt_sha256"]):
            raise ValueError("CURRENT_LOCAL_PREVIEW_REVIEW_STALE")
    article_ref = str(metadata.get("article_path") or "article.md")
    if article_ref != "article.md":
        raise ValueError("CURRENT_NATIVE_SOURCE_PATH_MUST_MATCH_PRODUCER")
    article = shared_copy.inside(project, article_ref)
    if article.resolve() != (project / article_ref).absolute() or not article.is_file():
        raise ValueError("CURRENT_TARGET_COPY_UNREADABLE")
    stamp = {
        "manifest_sha256": manifest_sha256, "account": account, "platform_id": platform, "content_id": content_id,
        "reviewed_copy_sha256": review["copy_sha256"], "semantic_sha256": semantic,
        "research_sha256": research.get("artifacts_sha256"), "creator_grill_sha256": grill.get("grill_sha256"),
        "writing_context_sha256": writing["context_sha256"], "confirmed_by": confirmed_by.strip(),
        "observed_handle": observed_handle.strip(), "machine_verified_account": False,
        "handoff_reviewer": handoff["reviewer"], "handoff_receipt_sha256": handoff["receipt_sha256"],
        "reviewed_rendition_sha256": renditions, "reviewed_visual_sha256": selected_visuals,
        "reviewed_cover_ref": next((image["path"] for image in visual["images"] if image.get("where") == "cover" and image.get("ok")), None),
        "reviewed_source_sha256": {article_ref: shared_copy.digest(shared_copy.read(article))},
        "title_sha256": shared_copy.digest(str(metadata.get("title") or "").strip().encode("utf-8")),
    }
    return stamp, metadata


def handoff_review(root, manifest_path, platform, account, reviewer, *, confirm=False):
    if confirm:
        from contentops.platforms import delivery_gate
        try:
            with delivery_gate.graphic_batch_lock(root):
                return _handoff_review(root, manifest_path, platform, account, reviewer, confirm=True)
        except delivery_gate.DraftAuthorityError as exc:
            raise ValueError(exc.code) from None
    return _handoff_review(root, manifest_path, platform, account, reviewer, confirm=False)


def _handoff_review(root, manifest_path, platform, account, reviewer, *, confirm=False):
    manifest_path, manifest, row, project = _manifest_target(root, manifest_path, platform, account)
    research_project = str(manifest["editorial"][account].get("research_project") or "")
    metadata = shared_copy.document(target_metadata(project, row))
    upstream = graphic_brief.upstream_review_state(
        project, metadata, require=True, research_project=research_project, root=root,
    )
    if not upstream.get("ok"):
        raise ValueError("target copy/upstream gate is not approved: "
                         + "; ".join(upstream.get("blockers") or []))
    validate_batch_layout(root, manifest_path, validate(root, manifest))
    receipt_path = delivery_receipt_path(project, row)
    receipt_rel = receipt_path.relative_to(project).as_posix()
    if not receipt_path.is_file():
        raise ValueError(f"delivery receipt is missing: {receipt_rel}")
    receipt = shared_copy.document(receipt_path)
    record = handoff_record(project, row, metadata, upstream, receipt, receipt_path, reviewer)
    if confirm:
        row["handoff_review"] = record
        _write_manifest(manifest_path, manifest)
    return {"status": "RECORDED" if confirm else "PREVIEW", "target": f"{platform}:{account}",
            "handoff_review": record, "manifest_updated": bool(confirm), "external_action": "none"}


def handoff_record(project, row, metadata, upstream, receipt, receipt_path, reviewer):
    """The same current rendition contract is used by the signer and the reader.

    Historical receipts without the visual binding remain readable, but cannot
    receive a new target approval. A local preview is not a platform draft.
    """
    if not isinstance(receipt, dict):
        raise ValueError("delivery receipt is not an object")
    if row["platform"] == "x" and (receipt.get("delivery_mode") == "wechatsync_article_draft" or receipt.get("draft_url")):
        raise ValueError("X_NON_API_AUTOMATION_BLOCKED: reconcile the historical draft manually")
    kind = visual_evidence.current_receipt_kind(project, metadata, receipt, row)
    if kind is None:
        raise ValueError("visual rendition missing, changed or not ready for handoff; reconcile, do not resend")
    review = upstream.get("copy_review") or {}
    version = str(review.get("copy_sha256") or "")
    if not upstream.get("ok") or not version:
        raise ValueError("current copy review fingerprint is missing")
    if not is_named_human(reviewer):
        raise ValueError("named human reviewer is required")
    return {
        "reviewer": reviewer.strip(),
        "copy_sha256": version,
        "receipt_sha256": shared_copy.digest(shared_copy.read(receipt_path)),
        "reviewed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "scope": "target_handoff", "handoff_kind": kind,
        "platform": row["platform"], "account": row["account"], "content_id": row["content_id"],
        "platform_account": str(row.get("platform_account") or "").strip(),
        "visual_binding": receipt["visual_binding"],
    }


HANDOFF_FIELDS = ("scope", "handoff_kind", "platform", "account", "platform_account",
                  "content_id", "copy_sha256", "receipt_sha256", "visual_binding")


def handoff_matches(record, expected):
    return (isinstance(record, dict) and is_named_human(record.get("reviewer"))
            and bool(expected.get("platform_account"))
            and all(record.get(k) == expected.get(k) for k in HANDOFF_FIELDS))


def containing_manifest(root, project):
    """Find the explicit containing daily manifest without touching other projects."""
    root, project = Path(root).resolve(), Path(project).resolve()
    local = root / "projects/_local"
    if local not in project.parents:
        return None
    candidates = [base / "daily-manifest.json" for base in project.parents
                  if local in base.parents and ((base / "daily-manifest.json").exists()
                                                 or (base / "daily-manifest.json").is_symlink())]
    if len(candidates) > 1 or any(p.is_symlink() or not p.is_file() for p in candidates):
        raise ValueError("AMBIGUOUS_CONTAINING_GRAPHIC_MANIFEST")
    return candidates[0] if candidates else None


def publication_handoff(root, manifest_path, project, platform, content_id, account_handle,
                        reviewer, artifact_sha256):
    """Snapshot the already signed target, immediately before recording a human publication.

    A publication claim is not a remote check. Historical packages stay
    historical; the new record must name the actual rendition approved here.
    """
    if not is_named_human(reviewer):
        raise ValueError("NAMED_HUMAN_PUBLICATION_CONFIRMATION_REQUIRED")
    if not manifest_path:
        raise ValueError("CURRENT_GRAPHIC_MANIFEST_REQUIRED")
    project = Path(project).resolve()
    manifest_path = Path(manifest_path)
    if not manifest_path.is_absolute():
        manifest_path = Path(root) / manifest_path
    lexical = manifest_path.absolute()
    checked = private_path(root, lexical.relative_to(Path(root).resolve()).as_posix())
    if checked != lexical or lexical.is_symlink() or checked.name != "daily-manifest.json":
        raise ValueError("CURRENT_GRAPHIC_MANIFEST_REQUIRED")
    manifest_path = checked
    manifest = shared_copy.document(manifest_path)
    rows = validate(root, manifest)
    selected = [r for r in rows if r["platform"] == platform and r["content_id"] == content_id
                and not r.get("skip_reason") and r.get("project") and private_path(root, r["project"]) == project]
    if len(selected) != 1:
        raise ValueError("PUBLICATION_TARGET_MUST_MATCH_SELECTED_MANIFEST")
    row = selected[0]
    if not account_handle or str(account_handle).strip().lstrip("@").casefold() != (
            str(row.get("platform_account") or "").strip().lstrip("@").casefold()):
        raise ValueError("PUBLICATION_ACCOUNT_HANDLE_MISMATCH")
    signed = row.get("handoff_review") or {}
    expected = _handoff_review(root, manifest_path, platform, row["account"], reviewer)["handoff_review"]
    if not handoff_matches(signed, expected):
        raise ValueError("CURRENT_NAMED_HANDOFF_REVIEW_REQUIRED")
    if not re.fullmatch(r"[0-9a-f]{64}", str(artifact_sha256 or "")) or artifact_sha256 not in (
            expected["visual_binding"]["rendition_sha256"].values()):
        raise ValueError("PUBLISHED_ARTIFACT_MUST_MATCH_REVIEWED_RENDITION")
    return {**{field: signed[field] for field in HANDOFF_FIELDS},
            "reviewer": signed["reviewer"], "reviewed_at": signed["reviewed_at"],
            "artifact_sha256": artifact_sha256,
            "confirmed_by": reviewer.strip(), "platform_verification": "HUMAN_REPORTED_ONLY"}


def metrics_review(root, manifest_path, platform, account, reviewer, post_url, windows,
                   *, confirm=False, data_dir=None, as_of=None):
    # Re-read the actual operator-owned metric input under the same checkout
    # mutex as other manifest writers. Caller-provided statuses are assertions,
    # not evidence; no external data source is contacted.
    if confirm:
        from contentops.platforms import delivery_gate
        try:
            with delivery_gate.graphic_batch_lock(root):
                return _metrics_review(root, manifest_path, platform, account, reviewer,
                                       post_url, windows, confirm=True, data_dir=data_dir, as_of=as_of)
        except delivery_gate.DraftAuthorityError as exc:
            raise ValueError(exc.code) from None
    return _metrics_review(root, manifest_path, platform, account, reviewer,
                           post_url, windows, confirm=False, data_dir=data_dir, as_of=as_of)


def _metrics_review(root, manifest_path, platform, account, reviewer, post_url, windows,
                    *, confirm, data_dir, as_of):
    import graphic_operations as operations
    import platform_learning_loop as learning

    manifest_path, manifest, row, _project = _manifest_target(root, manifest_path, platform, account)
    post_url = str(post_url).strip()
    if not operations.URL_RULES[platform].fullmatch(post_url):
        raise ValueError("post_url must match the target platform")
    if not is_named_human(reviewer):
        raise ValueError("named human reviewer is required")
    if not operations.windows_complete(windows):
        raise ValueError("each of T+24H, T+72H and T+7D must have an actual observation or recorded unavailability")
    now = datetime.now(timezone.utc)
    stamp = learning._date(as_of) if as_of else now
    if not stamp or stamp > now:
        raise ValueError("metrics review as-of must not be in the future")
    directory = Path(data_dir) if data_dir is not None else Path(root) / ".local/platform-learning"
    if not directory.is_absolute():
        directory = Path(root) / directory
    report = operations.load_report(plan(root, manifest), directory, None, stamp.isoformat(), root=root)
    selected = next((target for target in report["targets"]
                     if target["platform"] == platform and target["account"] == account), None)
    evidence = (selected or {}).get("metrics_review_evidence")
    if (not evidence or evidence.get("post_url") != post_url
            or evidence.get("content_id") != row["content_id"] or evidence.get("windows") != windows):
        raise ValueError("current publication and actual metric observations do not match these assertions")
    record = {"reviewer": reviewer.strip(), **evidence,
              "scope": "target_metrics",
              "reviewed_at": now.replace(microsecond=0).isoformat().replace("+00:00", "Z")}
    if confirm:
        row["metrics_review"] = record
        _write_manifest(manifest_path, manifest)
    return {"status": "RECORDED" if confirm else "PREVIEW", "target": f"{platform}:{account}",
            "metrics_review": record, "manifest_updated": bool(confirm), "external_action": "none"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    template_parser = sub.add_parser("template")
    template_parser.add_argument("--day", required=True)
    template_parser.add_argument("--target", action="append", help="explicit platform:account selection; repeat for each target")
    sub.add_parser("plan").add_argument("--manifest", required=True)
    scaffold_parser = sub.add_parser("scaffold", help="Preview or create only the selected, active target project skeletons")
    scaffold_parser.add_argument("--manifest", required=True)
    scaffold_parser.add_argument("--confirm", action="store_true",
                                 help="Create missing local files and update target paths in the manifest")
    handoff_parser = sub.add_parser("handoff-review", help="Preview or record a version-bound target handoff review")
    handoff_parser.add_argument("--manifest", required=True)
    handoff_parser.add_argument("--platform", choices=PLATFORMS, required=True)
    handoff_parser.add_argument("--account", choices=ACCOUNTS, required=True)
    handoff_parser.add_argument("--reviewer", required=True)
    handoff_parser.add_argument("--confirm", action="store_true")
    metrics_parser = sub.add_parser("metrics-review", help="Preview or record the three-window metrics review")
    metrics_parser.add_argument("--manifest", required=True)
    metrics_parser.add_argument("--platform", choices=PLATFORMS, required=True)
    metrics_parser.add_argument("--account", choices=ACCOUNTS, required=True)
    metrics_parser.add_argument("--reviewer", required=True)
    metrics_parser.add_argument("--post-url", required=True)
    metrics_parser.add_argument("--windows-json", required=True,
                                help='JSON object with T+24H/T+72H/T+7D states')
    metrics_parser.add_argument("--data-dir", type=Path, help="Existing private native metric CSV directory")
    metrics_parser.add_argument("--as-of", help="Optional historical timezone-aware cutoff, not future")
    metrics_parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "template":
            result = template(args.day, args.target)
        elif args.command == "scaffold":
            result = scaffold(ROOT, ROOT / args.manifest, confirm=args.confirm)
        elif args.command == "handoff-review":
            result = handoff_review(
                ROOT, ROOT / args.manifest, args.platform, args.account,
                args.reviewer, confirm=args.confirm,
            )
        elif args.command == "metrics-review":
            result = metrics_review(
                ROOT, ROOT / args.manifest, args.platform, args.account,
                args.reviewer, args.post_url, json.loads(args.windows_json),
                confirm=args.confirm, data_dir=args.data_dir, as_of=args.as_of,
            )
        else:
            manifest = shared_copy.document(private_path(ROOT, args.manifest))
            validate_batch_layout(ROOT, ROOT / args.manifest, validate(ROOT, manifest))
            result = plan(ROOT, manifest)
        console_io.configure_stdio()
        console_io.emit_json(result, indent=2)
        return 0
    except (KeyError, ValueError, OSError, TypeError) as exc:
        console_io.emit_text(f"BLOCKED: {exc}", sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
