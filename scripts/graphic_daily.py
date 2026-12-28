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

from contentops.graphic_article_images import article_image_refs  # noqa: E402
from contentops.graphic import visual_evidence  # noqa: E402
from contentops.platforms import account_profiles, graphic_brief, graphic_specs  # noqa: E402
import console_io  # noqa: E402
from contentops.workflow import copy_review, creator_grill, preresearch, shared_copy  # noqa: E402

SCHEMA = "contentops.graphic-daily/v1"
#: Separately recorded named-human confirmation for one formal draft target.
#: `batch_deliver.py --confirmed-by` is only an assertion that must match this
#: record; a name supplied at execute time is never authority on its own.
DRAFT_CONFIRMATION_SCHEMA = "contentops.graphic-draft-confirmation/v1"
ACCOUNTS = ("x-superplay-1024", "x-superplay-future-intelligence")
ALIASES = dict(zip(ACCOUNTS, ("1024", "未来智能")))
PLATFORMS = {
    platform: (graphic_specs.GRAPHIC_DELIVERY_SCRIPTS[platform], role)
    for platform, role in {
        "wechat_article": "articles", "zhihu": "articles", "csdn": "articles",
        "juejin": "articles", "toutiao": "articles", "weibo": "headline-article+feed",
        "x": "short-form",
    }.items()
}

CONTENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
REVIEWABLE_METRIC_WINDOWS = {
    "ORGANIC_OBSERVATION_RECORDED", "OBSERVATION_ONLY", "DATA_UNAVAILABLE", "WINDOW_MISSED",
}


def template(day):
    day_id = date.fromisoformat(day).strftime("%Y%m%d")
    return {
        "schema": SCHEMA, "day": date.fromisoformat(day).isoformat(),
        "required_gates": ["creator_grill", "visual_evidence"],
        "source": {"mode": "USER_TOPIC", "reference": ""}, "shared_assets_project": "",
        "distribution": {
            "first_release_platform": "",
            "release_order": list(PLATFORMS),
            "min_interval_minutes": 120,
            "same_copy_same_day_allowed": False,
        },
        "editorial": {account: {"topic": "", "angle": "", "research_project": ""} for account in ACCOUNTS},
        "targets": [
            {"platform": platform, "account": account, "platform_account": ALIASES[account], "project": "",
             "content_id": f"{day_id}-{platform}-{'1024' if account == ACCOUNTS[0] else 'future'}"}
            for platform in PLATFORMS for account in ACCOUNTS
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
    editorial = manifest.get("editorial")
    if not isinstance(editorial, dict) or set(editorial) != set(ACCOUNTS):
        raise ValueError("the manifest needs both editorial accounts")
    for record in editorial.values():
        if not isinstance(record, dict) or any(not isinstance(record.get(k), str) for k in ("topic", "angle", "research_project")):
            raise ValueError("each account needs a separate topic, angle and research_project")
        if record["research_project"]:
            private_path(root, record["research_project"])
    if not set(PLATFORMS).issubset(graphic_specs.platform_ids()):
        raise ValueError("the daily matrix and platform specifications disagree")
    rows = manifest.get("targets")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("expected a list of target objects")
    rows = [{"platform_account": "", **row} for row in rows]
    if any(any(not isinstance(row.get(k), str) for k in ("platform", "account", "platform_account", "project", "content_id")) for row in rows):
        raise ValueError("target platform, account, alias, project and content ID must be strings")
    if any(any(not isinstance(row.get(k, ""), str) for k in ("content_format", "topic_cluster", "experiment_id"))
           for row in rows):
        raise ValueError("target metrics scope fields must be strings")
    expected = {(platform, account) for platform in PLATFORMS for account in ACCOUNTS}
    positions = {(row["platform"], row["account"]) for row in rows}
    if positions != expected or len(rows) != len(expected):
        raise ValueError("each of the seven platforms needs exactly one target for each editorial account")
    projects, accounts, content_ids = set(), set(), set()
    for row in rows:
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
        if "skip_reason" in row and (not isinstance(row["skip_reason"], str)
                                     or not row["skip_reason"].strip()):
            raise ValueError("skip_reason must be a non-empty string")
        for field, required in (("handoff_review", ("reviewer", "copy_sha256", "receipt_sha256")),
                                ("metrics_review", ("reviewer", "post_url")),
                                ("draft_confirmation", ("reviewer", "platform", "account", "content_id",
                                                        "platform_account", "observed_handle",
                                                        "handoff_reviewer", "handoff_receipt_sha256",
                                                        "copy_sha256"))):
            if field in row:
                review = row[field]
                if not isinstance(review, dict) or any(
                    not isinstance(review.get(name), str) or not review[name].strip() for name in required
                ):
                    raise ValueError(f"{field} is missing required fields")
        confirmation = row.get("draft_confirmation")
        if confirmation is not None:
            if (not isinstance(confirmation, dict)
                    or confirmation.get("schema") != DRAFT_CONFIRMATION_SCHEMA
                    or any(not re.fullmatch(r"[0-9a-f]{64}", str(confirmation.get(name) or ""))
                           for name in ("handoff_receipt_sha256", "copy_sha256"))):
                raise ValueError("draft_confirmation is malformed")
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
        if not row["content_id"]:
            raise ValueError("set the X content ID")
        post_candidate = shared_copy.inside(project, f'posts/{row["content_id"]}.json')
        longform_candidate = shared_copy.inside(project, f'longform/{row["content_id"]}.json')
        brief_candidate = shared_copy.inside(project, "brief.json")
        candidates = [candidate for candidate in (post_candidate, longform_candidate) if candidate.is_file()]
        if brief_candidate.is_file():
            candidates.append(brief_candidate)
        if len(candidates) > 1:
            raise ValueError("X target has more than one source for the same content ID")
        return candidates[0] if candidates else post_candidate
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
                isinstance(metadata["body"].get("sections"), list)
                or isinstance(metadata["body"].get("parts"), list)):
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
                isinstance(metadata["body"].get("sections"), list)
                or isinstance(metadata["body"].get("parts"), list)):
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
        if not title:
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
    count = len({ref for ref in image_refs if ref.strip()
                 and not ref.startswith(("http://", "https://", "//", "data:", "#"))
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
    for account in ACCOUNTS:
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
    angles = {record["angle"].strip().casefold() for record in editorial.values() if record["angle"].strip()}
    same_angle = len(angles) == 1 and all(record["angle"].strip() for record in editorial.values())
    planned = []
    for row in rows:
        platform, account = row["platform"], row["account"]
        script, role = PLATFORMS[platform]
        blockers = []
        allowed = graphic_brief.allowed_accounts(platform)
        account_allowed = (not allowed) or account in allowed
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
        content_format = "text" if platform == "x" else "article"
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
                if platform == "x" and not isinstance(metadata.get("post_copy"), dict):
                    content_format = "article"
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
                if ("visual_evidence" in (manifest.get("required_gates") or [])
                        and metadata.get("visual_evidence_required") is not True):
                    blockers.append("VISUAL_EVIDENCE_REQUIRED")
                if metadata.get("account_slug") != account:
                    blockers.append("TARGET_ACCOUNT_MISMATCH")
                if row["content_id"] and metadata.get("content_id") != row["content_id"]:
                    blockers.append("TARGET_CONTENT_ID_MISMATCH")
        if platform == "x" and content_format == "article":
            role = "articles"
        planned.append({**row, "role": role, "adapter": script, "blockers": blockers,
                        "content_format": row.get("content_format") or content_format,
                        "copy_error": copy_error if row["project"] else None,
                        "platform_shape": shape,
                        "copy_sha256": fingerprint,
                        "allowed_accounts": list(allowed),
                        "account_allowed": bool(account_allowed),
                        "status": "SKIPPED" if row.get("skip_reason") else
                        "BLOCKED" if blockers else
                        "READY_FOR_COPY_REVIEW" if co_sign_pending else "READY_TO_BUILD",
                        "binding": "NAMED" if row["platform_account"].strip() else "UNCONFIRMED"})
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
    if not distribution["same_copy_same_day_allowed"]:
        same_copy = {}
        for row in planned:
            if row["status"] != "SKIPPED" and row["copy_sha256"]:
                same_copy.setdefault((row["account"], row["copy_sha256"]), []).append(row["platform"])
        for (account, _), platforms in same_copy.items():
            if len(platforms) > 1:
                dist_warnings.append(f"SAME_COPY_SAME_DAY_PLANNED: {account} / {', '.join(platforms)}")
    distribution["first_release_sensitive_active"] = sensitive_active
    distribution["warnings"] = dist_warnings
    return {"schema": SCHEMA, "day": manifest["day"], "source": manifest["source"], "editorial": editorial,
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
            destination = target_metadata(project, write_row)
            post = {
                "schema": "contentops.x-post/v2", "platform": "x", "content_id": content_id,
                "account_slug": account, "language": "zh-CN", "post_format": "text",
                "mode": "", "topic": topic, "sources": [], "audience_job": "",
                "proof_grade": "P0", "unique_artifact_ref": "", "experiment_variable": "",
                "label": "", "theses": [], "red_team": [], "post_copy": {"parts": []},
                "writing_context_required": True, "visual_evidence_required": True,
                "review": None, "status": "draft",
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
                    "creator_grill_required": True, "writing_context_required": True,
                    "visual_evidence_required": True,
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
    validate_batch_layout(root, manifest_path, validate(root, manifest))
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


def _handoff_receipt_state(receipt_path, receipt_rel, row, review, platform, content_id, project):
    raw = shared_copy.read(receipt_path)
    receipt = json.loads(raw)
    if (not isinstance(receipt, dict) or receipt.get("account_slug") != row["account"]
            or receipt.get("platform", platform) != platform or receipt.get("content_id", content_id) != content_id
            or receipt.get("published") is not False or receipt.get("publish_authorized", False) is not False):
        return {"stage": "RECONCILE_DELIVERY", "reasons": ["DELIVERY_RECEIPT_TARGET_MISMATCH"]}
    attempt = receipt.get("attempt")
    if isinstance(attempt, dict) and attempt.get("status") in {
        "unknown_outcome", "reconciliation_required", "manually_reconciled",
        "existing_draft_id",
    }:
        return {"stage": "RECONCILE_DELIVERY", "reasons": ["DRAFT_ATTEMPT_REQUIRES_RECONCILIATION"]}
    if (receipt.get("failed_stage") in {"draft_readback", "readback_verify"}
            or receipt.get("status") == "DRAFT_UNVERIFIED"):
        return {"stage": "RECONCILE_DELIVERY", "reasons": ["DRAFT_READBACK_UNVERIFIED"]}
    # A visual-evidence target only accepts a receipt bound to its current
    # reviewed copy and actual rendition bytes. Unbound local receipts are
    # reconciled, never promoted through a batch or copy approval.
    from contentops.graphic import visual_evidence
    try:
        brief_doc = (shared_copy.document(target_metadata(project, row)) if platform == "x" else
                     graphic_brief.load_delivery_brief(project, platform))
    except (OSError, ValueError, KeyError, TypeError):
        brief_doc = None
    if isinstance(brief_doc, dict) and visual_evidence.required(brief_doc):
        if visual_evidence.current_receipt_kind(project, brief_doc, receipt, row) is None:
            return {"stage": "RECONCILE_DELIVERY",
                    "reasons": ["X_NON_API_AUTOMATION_BLOCKED" if platform == "x" and
                                (receipt.get("delivery_mode") == "wechatsync_article_draft"
                                 or receipt.get("draft_url"))
                                else "VISUAL_RENDITION_MISSING_OR_STALE"]}
    handoff_kind = graphic_brief.delivery_handoff_kind(receipt)
    if not handoff_kind and isinstance(brief_doc, dict) and visual_evidence.required(brief_doc):
        # A current, byte-bound local preview is handoff-able only after the
        # independent named review binds its exact target and rendition.
        local_kind = visual_evidence.current_receipt_kind(project, brief_doc, receipt, row)
        if local_kind == "LOCAL_PREVIEW":
            handoff_kind = "LOCAL_PREVIEW"
    if not handoff_kind:
        return {"stage": "AWAITING_DELIVERY", "reasons": ["DELIVERY_READBACK_OR_PACKAGE_REQUIRED"]}
    if receipt.get("platform") != platform or receipt.get("content_id") != content_id:
        return {"stage": "RECONCILE_DELIVERY", "reasons": ["DELIVERY_RECEIPT_TARGET_MISMATCH"]}
    semantic = str(review.get("semantic_sha256") or "")
    version = str(review.get("copy_sha256") or "")
    if not semantic or not version:
        return {"stage": "AWAITING_COPY_REVIEW", "reasons": ["COPY_REVIEW_FINGERPRINT_MISSING"]}
    if handoff_kind != "LOCAL_PREVIEW" and receipt.get("reviewed_semantic_sha256") != semantic:
        return {"stage": "RECONCILE_DELIVERY", "reasons": ["DELIVERY_COPY_VERSION_MISMATCH"]}
    evidence = {"stage": "CONFIRM_HANDOFF_VERSION", "reasons": [],
                "copy_sha256": version, "receipt_sha256": shared_copy.digest(raw),
                "handoff_kind": handoff_kind}
    if isinstance(receipt.get("visual_binding"), dict):
        evidence["visual_binding"] = receipt["visual_binding"]
    if handoff_kind == "MANUAL_PACKAGE":
        package_ref = str(receipt["package_receipt"]).removeprefix("project://")
        expected_ref = f"receipts/x-package-{content_id}.json"
        package_path = shared_copy.inside(project, expected_ref)
        if package_ref != expected_ref or not package_path.is_file():
            return {"stage": "RECONCILE_DELIVERY", "reasons": ["DELIVERY_MANUAL_PACKAGE_MISSING"]}
        package_raw = shared_copy.read(package_path)
        package = json.loads(package_raw)
        if (not isinstance(package, dict) or package.get("content_id") != content_id
                or package.get("account_slug") != row["account"]
                or package.get("status") != "AWAITING_MANUAL_PUBLISH" or package.get("verdict") != "READY"):
            return {"stage": "RECONCILE_DELIVERY", "reasons": ["DELIVERY_MANUAL_PACKAGE_MISMATCH"]}
        evidence["package_sha256"] = shared_copy.digest(package_raw)
    return evidence


def delivery_handoff(project, row, review):
    """Resolve a delivery receipt against the current approved copy and target.

    Both the canonical receipt and a ``-attempt`` receipt are considered: older
    deliveries could file a verified draft under ``-attempt`` while the canonical
    path kept a superseded BLOCKED receipt, which silently blocked handoff.
    A verified candidate wins; otherwise the canonical failure is reported.
    """
    platform, content_id = row["platform"], row["content_id"]
    prefix = "gzh" if platform == "wechat_article" else platform
    receipt_rel = f"{prefix}-delivery-receipt.json"
    if platform == "x":
        receipt_rel = f"deliveries/{content_id}/{receipt_rel}"
    elif platform == "weibo":
        receipt_rel = f"receipts/{receipt_rel}"
    results = []
    for rel in (receipt_rel, receipt_rel.removesuffix(".json") + "-attempt.json",
                receipt_rel.removesuffix(".json") + "-preview.json"):
        receipt_path = shared_copy.inside(project, rel)
        if receipt_path.is_file():
            results.append(_handoff_receipt_state(receipt_path, rel, row, review, platform, content_id, project))
    if not results:
        return {"stage": "AWAITING_DELIVERY", "reasons": ["DELIVERY_RECEIPT_MISSING"]}
    for result in results:
        if result["stage"] == "CONFIRM_HANDOFF_VERSION":
            return result
    return results[0]


def delivery_receipt_path(project, row, *, preview=False):
    platform, content_id = row["platform"], row["content_id"]
    rel = (f"deliveries/{content_id}/x-delivery-receipt.json" if platform == "x" else
           "receipts/weibo-delivery-receipt.json" if platform == "weibo" else
           f"{'gzh' if platform == 'wechat_article' else platform}-delivery-receipt.json")
    path = Path(project) / rel
    if preview:
        # Dry-run previews live beside the canonical receipt on current main.
        path = path.with_name(f"{path.stem}-preview{path.suffix}")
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
    if (not isinstance(observed_handle, str) or not observed_handle.strip()
            or not row["platform_account"].strip()
            or not account_profiles.identity_matches_confirmed(
                account, platform, row["platform_account"].strip(), observed_handle.strip(), root=root)):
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
        receipt_path = delivery_receipt_path(project, row, preview=True)
        receipt = shared_copy.document(receipt_path)
        if (visual_evidence.current_receipt_kind(project, metadata, receipt, row) != "LOCAL_PREVIEW"
                or receipt.get("visual_binding") != binding
                or shared_copy.digest(shared_copy.read(receipt_path)) != handoff["receipt_sha256"]):
            raise ValueError("CURRENT_LOCAL_PREVIEW_REVIEW_STALE")
    # Authority for a formal batch execution is a separate, pre-recorded named
    # human confirmation bound to this exact reviewed handoff. The execute-time
    # name/handle is only an assertion that has to match it; a caller cannot
    # supply its own authority at the moment it writes.
    confirmation = row.get("draft_confirmation")
    if not isinstance(confirmation, dict):
        raise ValueError("FORMAL_DRAFT_CONFIRMATION_REQUIRED")
    if (confirmation.get("schema") != DRAFT_CONFIRMATION_SCHEMA
            or not is_named_human(confirmation.get("reviewer"))
            or confirmation.get("reviewer") != confirmed_by.strip()
            or confirmation.get("platform") != platform
            or confirmation.get("account") != account
            or confirmation.get("content_id") != content_id
            or confirmation.get("platform_account") != str(row.get("platform_account") or "").strip()
            # Same bounded identity resolver as preflight and the manifest check:
            # the recorded handle must be an accepted identity for this account,
            # platform and manifest alias, not a literal copy of the execute name.
            or not account_profiles.identity_matches_confirmed(
                account, platform, str(row.get("platform_account") or "").strip(),
                str(confirmation.get("observed_handle") or ""), root=root)
            or confirmation.get("handoff_reviewer") != str(handoff.get("reviewer") or "").strip()
            or confirmation.get("handoff_receipt_sha256") != handoff.get("receipt_sha256")
            or confirmation.get("copy_sha256") != review.get("copy_sha256")):
        raise ValueError("CURRENT_DRAFT_CONFIRMATION_MISMATCH")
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
        "draft_confirmation_sha256": shared_copy.digest(shared_copy.encode(confirmation)),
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
    metadata = (shared_copy.document(target_metadata(project, row)) if platform == "x" else
                graphic_brief.load_delivery_brief(project, platform))
    upstream = graphic_brief.upstream_review_state(
        project, metadata, require=True, research_project=research_project, root=root,
    )
    if not upstream.get("ok"):
        raise ValueError("target copy/upstream gate is not approved: "
                         + "; ".join(upstream.get("blockers") or []))
    review = upstream.get("copy_review") or {}
    delivery = delivery_handoff(project, row, review)
    if delivery["stage"] != "CONFIRM_HANDOFF_VERSION":
        raise ValueError("; ".join(delivery["reasons"]))
    record = {
        "reviewer": str(reviewer).strip(), "copy_sha256": delivery["copy_sha256"],
        "receipt_sha256": delivery["receipt_sha256"],
        "reviewed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "scope": "target_handoff",
    }
    if "package_sha256" in delivery:
        record["package_sha256"] = delivery["package_sha256"]
    handoff_kind = delivery.get("handoff_kind")
    if handoff_kind:
        record.update({"handoff_kind": handoff_kind, "platform": platform, "account": account,
                       "content_id": row["content_id"]})
        if isinstance(delivery.get("visual_binding"), dict):
            record["visual_binding"] = delivery["visual_binding"]
    if not is_named_human(record["reviewer"]):
        raise ValueError("named human reviewer is required")
    if confirm:
        # A re-signed handoff review invalidates any earlier separate batch
        # confirmation that was bound to the previous reviewer/receipt/copy.
        previous = row.get("draft_confirmation")
        if (not isinstance(previous, dict)
                or previous.get("handoff_reviewer") != record["reviewer"]
                or previous.get("handoff_receipt_sha256") != record["receipt_sha256"]
                or previous.get("copy_sha256") != record["copy_sha256"]):
            row.pop("draft_confirmation", None)
        row["handoff_review"] = record
        _write_manifest(manifest_path, manifest)
    return {"status": "RECORDED" if confirm else "PREVIEW", "target": f"{platform}:{account}",
            "handoff_review": record, "manifest_updated": bool(confirm), "external_action": "none"}


def draft_confirmation(root, manifest_path, platform, account, *, confirmed_by, observed_handle,
                       confirm=False):
    """Record the separate named-human confirmation for a formal draft target.

    The executing batch asserts this confirmation (`--confirmed-by` /
    `--confirm-account`); it cannot mint it. Like `handoff-review` this is an
    operator attestation bound to the current reviewed handoff, copy digest
    and observed handle — not a cryptographic signature against same-UID actors.
    """
    if confirm:
        from contentops.platforms import delivery_gate
        try:
            with delivery_gate.graphic_batch_lock(root):
                return _draft_confirmation(root, manifest_path, platform, account,
                                           confirmed_by=confirmed_by, observed_handle=observed_handle,
                                           confirm=True)
        except delivery_gate.DraftAuthorityError as exc:
            raise ValueError(exc.code) from None
    return _draft_confirmation(root, manifest_path, platform, account,
                               confirmed_by=confirmed_by, observed_handle=observed_handle, confirm=False)


def _draft_confirmation(root, manifest_path, platform, account, *, confirmed_by, observed_handle,
                        confirm=False):
    root = Path(root).resolve()
    manifest_path, manifest, row, project = _manifest_target(root, manifest_path, platform, account)
    if not is_named_human(confirmed_by):
        raise ValueError("named human confirmation is required")
    alias = str(row.get("platform_account") or "").strip()
    handle = observed_handle.strip() if isinstance(observed_handle, str) else ""
    if (not handle or not alias
            or not account_profiles.identity_matches_confirmed(
                account, platform, alias, handle, root=root)):
        raise ValueError("observed account handle does not match the manifest target identity")
    handoff = row.get("handoff_review")
    if (not isinstance(handoff, dict) or not is_named_human(handoff.get("reviewer"))
            or handoff.get("scope") != "target_handoff"
            or handoff.get("platform") != platform or handoff.get("account") != account
            or handoff.get("content_id") != row["content_id"]
            or not re.fullmatch(r"[0-9a-f]{64}", str(handoff.get("copy_sha256") or ""))
            or not re.fullmatch(r"[0-9a-f]{64}", str(handoff.get("receipt_sha256") or ""))):
        raise ValueError("a current named handoff review is required before batch confirmation")
    # Refresh the handoff state against the current project: a confirmation may
    # only bind a still-current reviewed LOCAL_PREVIEW, never a stale receipt or
    # a terminal readback/package from an earlier delivery.
    research_project = str(manifest["editorial"][account].get("research_project") or "")
    metadata = (shared_copy.document(target_metadata(project, row)) if platform == "x" else
                graphic_brief.load_delivery_brief(project, platform))
    upstream = graphic_brief.upstream_review_state(
        project, metadata, require=True, research_project=research_project, root=root)
    if not upstream.get("ok"):
        raise ValueError("target copy/upstream gate is not approved: "
                         + "; ".join(upstream.get("blockers") or []))
    delivery = delivery_handoff(project, row, upstream.get("copy_review") or {})
    if delivery["stage"] != "CONFIRM_HANDOFF_VERSION":
        raise ValueError("; ".join(delivery["reasons"]))
    if (delivery.get("handoff_kind") != "LOCAL_PREVIEW"
            or handoff.get("handoff_kind") != "LOCAL_PREVIEW"
            or delivery.get("receipt_sha256") != handoff.get("receipt_sha256")
            or delivery.get("copy_sha256") != handoff.get("copy_sha256")):
        raise ValueError("a current named local-preview handoff review is required before batch confirmation")
    record = {
        "schema": DRAFT_CONFIRMATION_SCHEMA,
        "reviewer": str(confirmed_by).strip(),
        "platform": platform, "account": account,
        "content_id": row["content_id"],
        "platform_account": alias,
        "observed_handle": handle,
        "handoff_reviewer": str(handoff["reviewer"]).strip(),
        "handoff_receipt_sha256": handoff["receipt_sha256"],
        "copy_sha256": handoff["copy_sha256"],
        "confirmed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }
    if confirm:
        row["draft_confirmation"] = record
        _write_manifest(manifest_path, manifest)
    return {"status": "RECORDED" if confirm else "PREVIEW", "target": f"{platform}:{account}",
            "draft_confirmation": record, "manifest_updated": bool(confirm), "external_action": "none"}


def metrics_review(root, manifest_path, platform, account, reviewer, post_url, windows, *,
                   metrics_dir=None, as_of=None, confirm=False):
    import graphic_operations
    import platform_learning_loop as learning

    manifest_path, manifest, row, _ = _manifest_target(root, manifest_path, platform, account)
    if not str(reviewer).strip():
        raise ValueError("reviewer is required")
    if not isinstance(windows, dict) or set(windows) != set(learning.WINDOW_HOURS):
        raise ValueError("windows must contain exactly T+24H, T+72H and T+7D")
    if any(value not in REVIEWABLE_METRIC_WINDOWS for value in windows.values()):
        raise ValueError("each metrics window must be observed, unavailable, or closed")
    stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    report = graphic_operations.load_report(
        plan(root, manifest), metrics_dir or Path(root) / ".local/platform-learning", None,
        as_of or stamp, root=root,
    )
    target = next(row for row in report["targets"] if row["platform"] == platform and row["account"] == account)
    evidence = target["metrics_review_input"] or {}
    if (evidence.get("post_url") != str(post_url).strip() or evidence.get("windows") != windows
            or not evidence.get("observations_sha256")):
        raise ValueError("metrics review does not match the target publication and current local observations")
    record = {"reviewer": str(reviewer).strip(), "post_url": str(post_url).strip(),
              "windows": windows, "observations_sha256": evidence["observations_sha256"],
              "reviewed_at": stamp.replace("+00:00", "Z")}
    if confirm:
        row["metrics_review"] = record
        _write_manifest(manifest_path, manifest)
    return {"status": "RECORDED" if confirm else "PREVIEW", "target": f"{platform}:{account}",
            "metrics_review": record, "manifest_updated": bool(confirm), "external_action": "none"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("template").add_argument("--day", required=True)
    sub.add_parser("plan").add_argument("--manifest", required=True)
    scaffold_parser = sub.add_parser("scaffold", help="Preview or create the 14 target project skeletons")
    scaffold_parser.add_argument("--manifest", required=True)
    scaffold_parser.add_argument("--confirm", action="store_true",
                                 help="Create missing local files and update target paths in the manifest")
    handoff_parser = sub.add_parser("handoff-review", help="Preview or record a version-bound target handoff review")
    handoff_parser.add_argument("--manifest", required=True)
    handoff_parser.add_argument("--platform", choices=PLATFORMS, required=True)
    handoff_parser.add_argument("--account", choices=ACCOUNTS, required=True)
    handoff_parser.add_argument("--reviewer", required=True)
    handoff_parser.add_argument("--confirm", action="store_true")
    confirm_parser = sub.add_parser(
        "draft-confirm",
        help="Preview or record the separate named-human confirmation for a formal draft batch")
    confirm_parser.add_argument("--manifest", required=True)
    confirm_parser.add_argument("--platform", choices=PLATFORMS, required=True)
    confirm_parser.add_argument("--account", choices=ACCOUNTS, required=True)
    confirm_parser.add_argument("--confirmed-by", dest="confirmed_by", required=True)
    confirm_parser.add_argument("--observed-handle", dest="observed_handle", required=True)
    confirm_parser.add_argument("--confirm", action="store_true")
    metrics_parser = sub.add_parser("metrics-review", help="Preview or record the three-window metrics review")
    metrics_parser.add_argument("--manifest", required=True)
    metrics_parser.add_argument("--platform", choices=PLATFORMS, required=True)
    metrics_parser.add_argument("--account", choices=ACCOUNTS, required=True)
    metrics_parser.add_argument("--reviewer", required=True)
    metrics_parser.add_argument("--post-url", required=True)
    metrics_parser.add_argument("--windows-json", required=True,
                                help='JSON object with T+24H/T+72H/T+7D states')
    metrics_parser.add_argument("--metrics-dir", type=Path, help="Local metrics directory used by the operations report")
    metrics_parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "template":
            result = template(args.day)
        elif args.command == "scaffold":
            result = scaffold(ROOT, ROOT / args.manifest, confirm=args.confirm)
        elif args.command == "handoff-review":
            result = handoff_review(
                ROOT, ROOT / args.manifest, args.platform, args.account,
                args.reviewer, confirm=args.confirm,
            )
        elif args.command == "draft-confirm":
            result = draft_confirmation(
                ROOT, ROOT / args.manifest, args.platform, args.account,
                confirmed_by=args.confirmed_by, observed_handle=args.observed_handle,
                confirm=args.confirm,
            )
        elif args.command == "metrics-review":
            result = metrics_review(
                ROOT, ROOT / args.manifest, args.platform, args.account,
                args.reviewer, args.post_url, json.loads(args.windows_json),
                metrics_dir=args.metrics_dir, confirm=args.confirm,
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
