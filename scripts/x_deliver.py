#!/usr/bin/env python3
"""Single unified delivery pipeline for X.

Account identities this command may package (it never posts):
  - ``x-superplay-english`` — registry row, bilingual public X account
  - ``x-superplay-1024`` — zh ``x_editorial``
  - ``x-superplay-future-intelligence`` — en ``x_editorial``

Absorbs the editorial gate (``scripts/x_post.py``), weighted character checks,
1600x900 image/ALT verification, X dark-mode HTML preview rendering, and
human-ready copy-paste card generation into one fail-closed command.

Usage:
    python scripts/x_deliver.py --project projects/x-growth-en --id 20261220-001 --execute
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import x_post  # noqa: E402
from contentops.graphic import browser_runtime, image_router  # noqa: E402
from contentops.platforms import delivery_gate, graphic_brief, x_article_sync  # noqa: E402
from contentops.publish import (  # noqa: E402
    build_package,
    load_post,
    post_format_for,
    post_verdict,
    validate_post,
    x_image,
    x_text,
)
from contentops.publish.x_post import IMAGE_CODES, copy_parts  # noqa: E402

SCHEMA = "contentops.x-deliver/v1"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _render_preview_html(
    post: Dict[str, Any],
    account: Dict[str, Any],
    project: Path,
    verdict: str,
    lengths: List[int],
    budget: int,
    image_info: Optional[Dict[str, Any]],
) -> str:
    parts = copy_parts(post)
    lang = str(post.get("language") or "en")
    mode = str(post.get("mode") or "")
    proof = str(post.get("proof_grade") or "P0")
    alt_text = str(post.get("alt_text") or "")
    audience_job = str(post.get("audience_job") or "")
    theses = post.get("theses") or []
    red_team = post.get("red_team") or []

    parts_html: List[str] = []
    handle_label = str(account.get("account") or "@XSuperPlay")
    for idx, (text, wlen) in enumerate(zip(parts, lengths), start=1):
        badge_color = "#38BDF8" if wlen <= budget else "#F07167"
        img_block = ""
        if idx == 1 and image_info:
            rel_src = image_info["preview_src"]
            img_block = (
                f'<div class="media-wrap">'
                f'<img src="{html.escape(rel_src)}" alt="{html.escape(alt_text)}" />'
                f'<div class="alt-badge">ALT · {html.escape(alt_text)}</div>'
                f"</div>"
            )
        parts_html.append(
            f'<div class="tweet-card">'
            f'<div class="tweet-meta">'
            f'<span class="handle">{html.escape(handle_label)}</span>'
            f'<span class="part-tag">Part {idx}/{len(parts)}</span>'
            f'<span class="len-badge" style="color:{badge_color};border-color:{badge_color}">'
            f'{wlen}/{budget} weighted</span>'
            f"</div>"
            f'<div class="tweet-body">{html.escape(text)}</div>'
            f"{img_block}"
            f"</div>"
        )

    theses_items = "".join(
        f"<li><strong>{html.escape(str(t.get('thesis', '')))}</strong>"
        f"<div class='sub'>Counterexample: {html.escape(str(t.get('counterexample', '')))}</div></li>"
        for t in theses
        if isinstance(t, dict)
    )
    red_items = "".join(f"<li>{html.escape(str(r))}</li>" for r in red_team)

    return f"""<!DOCTYPE html>
<html lang="{html.escape(lang)}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>X Delivery Preview · {html.escape(str(post.get('content_id', '')))}</title>
<style>
  body {{
    margin: 0; padding: 32px; background: #0F1117; color: #F5F7FA;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }}
  .container {{ max-width: 720px; margin: 0 auto; }}
  .header {{
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;
    padding-bottom: 16px; border-bottom: 1px solid #262C38; margin-bottom: 24px;
  }}
  .title {{ font-size: 18px; font-weight: 700; color: #F5F7FA; }}
  .pills {{ display: flex; gap: 8px; flex-wrap: wrap; }}
  .pill {{
    font-size: 12px; padding: 4px 10px; border-radius: 999px;
    background: #161A22; border: 1px solid #2B3342; color: #8B95A5;
  }}
  .pill.accent {{ color: #38BDF8; border-color: #38BDF8; }}
  .tweet-card {{
    background: #161A22; border: 1px solid #262C38; border-radius: 16px;
    padding: 20px; margin-bottom: 16px;
  }}
  .tweet-meta {{
    display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; font-size: 13px;
  }}
  .handle {{ font-weight: 700; color: #F5F7FA; }}
  .part-tag {{ color: #8B95A5; }}
  .len-badge {{
    margin-left: auto; font-size: 12px; padding: 2px 8px;
    border-radius: 999px; border: 1px solid;
  }}
  .tweet-body {{
    font-size: 16px; line-height: 1.55; white-space: pre-wrap; overflow-wrap: anywhere; color: #F5F7FA;
  }}
  .media-wrap {{ margin-top: 14px; border-radius: 12px; overflow: hidden; border: 1px solid #262C38; }}
  .media-wrap img {{ display: block; width: 100%; height: auto; }}
  .alt-badge {{
    background: #0F1117; color: #8B95A5; font-size: 12px; padding: 8px 12px;
    border-top: 1px solid #262C38;
  }}
  .panel {{
    background: #161A22; border: 1px solid #262C38; border-radius: 12px;
    padding: 16px 20px; margin-top: 20px; font-size: 13px; color: #8B95A5;
  }}
  .panel h3 {{ margin: 0 0 10px 0; font-size: 13px; color: #38BDF8; text-transform: uppercase; letter-spacing: 0.05em; }}
  .panel ul {{ margin: 0; padding-left: 18px; }}
  .panel li {{ margin-bottom: 8px; color: #F5F7FA; }}
  .panel .sub {{ color: #8B95A5; margin-top: 2px; }}
  @media (max-width: 540px) {{
    body {{ padding: 12px; }}
    .tweet-card, .panel {{ padding: 16px; }}
    .header {{ margin-bottom: 16px; }}
    .alt-badge, .panel {{ overflow-wrap: anywhere; }}
  }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <div class="title">X Delivery Preview · {html.escape(str(post.get('content_id', '')))}</div>
    <div class="pills">
      <span class="pill accent">{html.escape(verdict)}</span>
      <span class="pill">{html.escape(lang)}</span>
      <span class="pill">{html.escape(mode)}</span>
      <span class="pill">{html.escape(proof)}</span>
    </div>
  </div>
  {''.join(parts_html)}
  <div class="panel">
    <h3>Audience Job</h3>
    <div style="color:#F5F7FA">{html.escape(audience_job)}</div>
  </div>
  <div class="panel">
    <h3>Theses &amp; Counterexamples</h3>
    <ul>{theses_items}</ul>
  </div>
  <div class="panel">
    <h3>Red-Team Checks</h3>
    <ul>{red_items}</ul>
  </div>
</div>
</body>
</html>
"""


def _render_delivery_card(
    post: Dict[str, Any],
    project: Path,
    verdict: str,
    lengths: List[int],
    budget: int,
    image_info: Optional[Dict[str, Any]],
) -> str:
    content_id = str(post.get("content_id") or "")
    parts = copy_parts(post)
    lines = [
        f"# X Delivery Card · `{content_id}`",
        "",
        f"- **Account**: `{post.get('account_slug')}`",
        f"- **Verdict**: `{verdict}`",
        f"- **Language / Mode / Proof**: `{post.get('language')}` / `{post.get('mode')}` / `{post.get('proof_grade')}`",
        f"- **Format**: `{post.get('post_format')}`",
        "",
        "## Copy (Ready to Paste)",
        "",
    ]
    for idx, (text, wlen) in enumerate(zip(parts, lengths), start=1):
        lines.extend([
            f"### Part {idx}/{len(parts)} (`{wlen}/{budget}` weighted chars)",
            "```text",
            text,
            "```",
            "",
        ])
    if image_info:
        lines.extend([
            "## Image & ALT",
            f"- **File**: `{image_info['path']}` (`{image_info['width']}x{image_info['height']}` {image_info['format']})",
            f"- **ALT**: `{post.get('alt_text')}`",
            "",
        ])
    lines.extend([
        "## Next Step (After Manual Publish)",
        "```bash",
        f"python scripts/x_post.py --mark-published {project} --id {content_id} --url https://x.com/<handle>/status/<id>",
        "```",
        "",
    ])
    return "\n".join(lines)


def _resolve_article_cover(project: Path, brief: Dict[str, Any]) -> Optional[Path]:
    raw = brief.get("cover")
    if isinstance(raw, dict):
        raw = raw.get("path")
    if not raw and isinstance(brief.get("cover_evidence"), dict):
        raw = brief["cover_evidence"].get("path")
    # Current brief contracts confirm the same cover file and its rights.
    candidates = [Path(str(raw))] if raw else [Path("assets/cover-16x9.png"), Path("assets/cover-169.png")]
    for cand in candidates:
        path = (project / cand).resolve()
        if project in path.parents and path.is_file():
            return path
    return None


def _deliver_article_draft(
    project: Path,
    content_id: str,
    *,
    execute: bool,
    require_upstream_review: bool,
    research_project: Optional[Path],
    require_ready: bool,
    session: Optional[Dict[str, Any]],
    request_external: bool = False,
) -> Dict[str, Any]:
    """Prepare a local native Article/Longer Post, never a real platform draft.

    The explicit historical sync flag remains usable as a local dry-run for
    migration; its requesting an external write is always refused.
    """
    if request_external and execute:
        raise x_post.Refusal(delivery_gate.X_NON_API_AUTOMATION_BLOCKED,
                           delivery_gate.X_POLICY_REFUSAL + " Run --execute without --sync-article-draft for the local manual package.")
    longform_file = project / "longform" / f"{content_id}.json"
    brief_file = project / "brief.json"
    article_file = project / "article.md"
    from contentops.publish.x_paths import resolve_inside
    out_dir = resolve_inside(project, f"deliveries/{content_id}")
    if out_dir is None:
        raise x_post.Refusal("LOCAL_DELIVERY_PATH_INVALID", "Delivery paths must remain in the project.")
    receipt_path = out_dir / "x-delivery-receipt.json"
    if receipt_path.is_symlink():
        raise x_post.Refusal("LOCAL_DELIVERY_PATH_INVALID", "Delivery paths must remain in the project.")

    native_record = None
    native_account = None
    manual_mode = "manual_article"
    if longform_file.is_file():
        import x_longform as _x_longform
        from contentops.publish import x_formats

        account = x_post.account_for(project)
        record = _x_longform._load_exact_longform(longform_file, content_id)
        fmt = str(record.get("format") or "").strip().lower()
        if request_external and fmt != x_formats.ARTICLE:
            raise x_post.Refusal("X_ARTICLE_REQUIRED", "Use the ordinary manual pipeline for a Longer Post.")
        if fmt not in {x_formats.ARTICLE, x_formats.LONGER_POST}:
            raise x_post.Refusal("X_LONGFORM_FORMAT_REQUIRED", "Use the native short-post or longform entry.")
        writing_context = graphic_brief.writing_context_state(project, record)
        if not writing_context.get("ok"):
            raise x_post.Refusal("WRITING_CONTEXT_REQUIRED", "; ".join(writing_context.get("blockers") or ["WRITING_CONTEXT_REQUIRED"]))
        image_evidence = graphic_brief.image_review_evidence(project, record)
        if not image_evidence.get("ok"):
            raise x_post.Refusal("IMAGE_VISUAL_REVIEW_REQUIRED", "; ".join(image_evidence.get("blockers") or ["IMAGE_VISUAL_REVIEW_REQUIRED"]))
        upstream = graphic_brief.upstream_review_state(
            project, record, require=require_upstream_review, research_project=research_project,
        )
        upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")
        if (require_upstream_review or upstream.get("required")) and not upstream.get("ok"):
            raise x_post.Refusal("UPSTREAM_REVIEW_BLOCKED", "; ".join(upstream.get("blockers") or ["UPSTREAM_REVIEW_BLOCKED"]))
        verdict = _x_longform.longform_verdict(record, account, root=project)
        delivery = _x_longform.delivery_verdict(record, account, project)
        if verdict == "BLOCKED":
            issues = _x_longform.validate_longform(record, account, root=project)
            raise x_post.Refusal("BLOCKED", "; ".join(str(i) for i in issues) or "Longform record is BLOCKED", issues)
        if (require_ready or execute) and (verdict not in ("READY", "PUBLISHED") or delivery != "AWAITING_MANUAL_PUBLISH"):
            issues = _x_longform.validate_delivery(record, account, project)
            raise x_post.Refusal("REVIEW_MISSING", f"Longform {content_id} is {verdict} / {delivery}; current review and facts are required.", issues)
        title = str(record.get("title") or record.get("topic") or "").strip()
        account_slug = str(account.get("slug") or record.get("account_slug") or "")
        native_record, native_account = record, account
        source_kind = "longform_article" if fmt == x_formats.ARTICLE else "longer_post"
        if fmt == x_formats.LONGER_POST:
            manual_mode = "manual_longer_post"
        publish_claim = bool(record.get("publish_authorized"))
    elif brief_file.is_file() and article_file.is_file():
        brief = graphic_brief.load_delivery_brief(project, "x")
        if brief.get("content_id") and brief["content_id"] != content_id:
            raise x_post.Refusal("CONTENT_ID_MISMATCH", "Delivery must use the brief's actual content identity.")
        validation = graphic_brief.validate_delivery_brief(brief, "x", project)
        if not validation.ok:
            raise x_post.Refusal("BRIEF_BLOCKED", "; ".join(validation.blockers))
        writing_context = graphic_brief.writing_context_state(project, {**brief, "platform": "x"})
        if not writing_context.get("ok"):
            raise x_post.Refusal("WRITING_CONTEXT_REQUIRED", "; ".join(writing_context.get("blockers") or ["WRITING_CONTEXT_REQUIRED"]))
        cover_path = _resolve_article_cover(project, brief)
        image_evidence = graphic_brief.image_review_evidence(project, brief, actual_cover=cover_path)
        if not image_evidence.get("ok"):
            raise x_post.Refusal("IMAGE_VISUAL_REVIEW_REQUIRED", "; ".join(image_evidence.get("blockers") or ["IMAGE_VISUAL_REVIEW_REQUIRED"]))
        upstream = graphic_brief.upstream_review_state(
            project, brief, require=require_upstream_review, research_project=research_project,
        )
        upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")
        if (require_upstream_review or upstream.get("required")) and not upstream.get("ok"):
            raise x_post.Refusal("UPSTREAM_REVIEW_BLOCKED", "; ".join(upstream.get("blockers") or ["UPSTREAM_REVIEW_BLOCKED"]))
        title = str(brief.get("title") or "").strip()
        if not title:
            raise x_post.Refusal("TITLE_MISSING", "X Article draft requires a non-empty brief.title")
        account_slug = validation.account_slug or str(brief.get("account_slug") or "")
        verdict = "READY" if upstream_gate == "APPROVED" else "DRAFT"
        if (require_ready or execute) and verdict != "READY":
            raise x_post.Refusal("REVIEW_MISSING", "A named current copy and research review is required.")
        source_kind = "brief_article"
        publish_claim = bool(brief.get("publish_authorized"))
    else:
        raise x_post.Refusal("X_ARTICLE_REQUIRED", "Select an existing native X Article or Longer Post; short posts remain manual cards.")

    gate_decision = delivery_gate.authorize_delivery("x", mode="draft", publish_authorized_claim=publish_claim)
    # The external gate is expected to refuse only because X is manual-only.
    # Other refusals are real blockers, and cannot be hidden by local preparation.
    if not gate_decision.allowed and gate_decision.reasons != (delivery_gate.X_POLICY_REFUSAL,):
        raise x_post.Refusal("DELIVERY_GATE_REFUSED", "; ".join(gate_decision.reasons))

    out_dir.mkdir(parents=True, exist_ok=True)
    # Do not overwrite an old browser-draft receipt or its source. An unknown
    # external result must be reconciled by a human before a new handoff.
    if execute:
        try:
            x_article_sync.check_manual_handoff_history(project, content_id)
        except ValueError as exc:
            raise x_post.Refusal(str(exc), "Preserve the old delivery receipt and verify the prior draft manually; do not resend.") from None

    package = None
    if native_record is not None:
        if manual_mode == "manual_article":
            md_path, local_assets, cover_path = x_article_sync.render_longform_article_markdown(
                native_record, project_dir=project, out_path=out_dir / "x-article-manual.md",
            )
        else:
            from contentops.publish.x_paths import resolve_inside
            md_path = out_dir / "x-longer-post-manual.txt"
            if md_path.is_symlink():
                raise x_post.Refusal("LOCAL_DELIVERY_PATH_INVALID", "Local copy cannot be a symlink.")
            md_path.write_text("\n\n".join(str(p) for p in (native_record.get("body") or {}).get("parts", [])) + "\n", encoding="utf-8")
            cover_path = None
            local_assets = [resolve_inside(project, str(item.get("path") or "")) for item in native_record.get("media") or []]
            if any(path is None or not path.is_file() for path in local_assets):
                raise x_post.Refusal("IMAGE_MISSING", "A prepared longform asset is not available.")
        if execute:
            import x_longform as _x_longform
            package = _x_longform.action_package(project, native_account, content_id)
    else:
        md_path, local_assets = x_article_sync.prepare_x_article_markdown(
            title=title, subtitle=str(brief.get("digest") or "").strip(),
            markdown_text=article_file.read_text(encoding="utf-8"),
            project_dir=project, out_path=out_dir / "x-article-manual.md",
        )

    card_path = out_dir / "x-delivery-card.md"
    if card_path.is_symlink():
        raise x_post.Refusal("LOCAL_DELIVERY_PATH_INVALID", "Local card cannot be a symlink.")
    if execute:
        lines = ["# X manual editorial handoff", "", f"Title: {title}", f"Content: {content_id}", "",
                 f"Open the local copy: {md_path.relative_to(project).as_posix()}",
                 "Use the native Articles editor or normal post composer, as the format requires.",
                 "If an earlier draft exists, inspect it manually before creating another.",
                 "Verify actual title, image placement, ALT, cover and mobile preview; only the owner publishes.",
                 "No platform draft, API call or publication was performed by this tool."]
        if cover_path:
            lines.extend(["", "Cover: " + cover_path.relative_to(project).as_posix()])
        lines.extend("- " + p.relative_to(project).as_posix() for p in local_assets)
        card_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ready = execute and verdict == "READY"
    receipt = {
        "schema": SCHEMA, "platform": "x", "delivery_mode": manual_mode,
        "source_kind": source_kind, "executed": execute, "generated_at": _now(),
        "project": graphic_brief.relative_ref(project, project), "content_id": content_id,
        "account_slug": account_slug, "title": title,
        "manual_copy": graphic_brief.relative_ref(md_path, project),
        "delivery_card": graphic_brief.relative_ref(card_path, project) if execute else None,
        "cover_path": graphic_brief.relative_ref(cover_path, project) if cover_path else None,
        "inline_images": [graphic_brief.relative_ref(p, project) for p in local_assets],
        "image_evidence": image_evidence["images"], "image_review_gate": image_evidence["status"],
        "writing_context_gate": writing_context["status"], "writing_context_sha256": writing_context.get("context_sha256"),
        "status": "READY" if ready else "AWAITING_HUMAN_REVIEW" if execute else "DRY_RUN_READY",
        "verdict": verdict, "handoff_ready": ready,
        "external_action": "none", "real_platform_draft": False,
        "published": False, "publish_authorized": False, "production_ready": False, "upstream_gate": upstream_gate,
        "gate": {"platform_id": "x", "outcome": "MANUAL_ONLY", "channel": "manual_native_editor",
                 "reasons": [delivery_gate.X_POLICY_REFUSAL], "required_conditions": ["native_editor_manually"]},
        "external_gate": gate_decision.to_dict(),
    }
    if package:
        receipt["portable_path"] = "project://" + package["portable_path"]
        receipt["package_receipt"] = "project://" + package["receipt"]
    result = graphic_brief.sanitize_receipt(receipt, project)
    if execute:
        receipt_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def deliver(project: Path, content_id: str, *, execute: bool = False,
            render_preview_png: bool = False,
            require_upstream_review: bool = False,
            research_project: Optional[Path] = None,
            require_ready: bool = False,
            regen_image: bool = False,
            image_mode: str = "auto",
            sync_article_draft: bool = False,
            session: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    project = Path(project).resolve()
    from contentops.publish.x_paths import validate_content_id, resolve_inside, content_record_path, verify_record_id, ContentRecordPathError
    try:
        content_id = validate_content_id(content_id)
        post_file = resolve_inside(project, f"posts/{content_id}.json")
        longform_file = resolve_inside(project, f"longform/{content_id}.json")
        if post_file is None or longform_file is None:
            raise ContentRecordPathError("CONTENT_RECORD_PATH_INVALID", "Use an unambiguous project-local record")
        # Existing namespace/case checks also reject duplicate or differently
        # spelled content IDs. Empty native metadata may still use a brief.
        content_record_path(project, content_id, kind="longform" if longform_file.is_file() else "short")
    except ContentRecordPathError as exc:
        raise x_post.Refusal(exc.code, exc.detail) from None
    auto_article = (
        not post_file.is_file()
        and (
            (project / "longform" / f"{content_id}.json").is_file()
            or ((project / "brief.json").is_file() and (project / "article.md").is_file())
        )
    )
    if sync_article_draft or auto_article:
        return _deliver_article_draft(
            project,
            content_id,
            execute=execute,
            require_upstream_review=require_upstream_review,
            research_project=research_project,
            require_ready=require_ready,
            session=session,
            request_external=sync_article_draft,
        )

    account = x_post.account_for(project)
    if not post_file.is_file():
        raise x_post.Refusal("POST_NOT_FOUND", str(post_file))

    post = load_post(post_file)
    try:
        verify_record_id(post, content_id)
    except ContentRecordPathError as exc:
        raise x_post.Refusal(exc.code, exc.detail) from None
    writing_context = graphic_brief.writing_context_state(project, post)
    if not writing_context.get("ok"):
        raise x_post.Refusal(
            "WRITING_CONTEXT_REQUIRED",
            "; ".join(writing_context.get("blockers") or [writing_context.get("status") or "WRITING_CONTEXT_REQUIRED"]),
        )
    image_evidence = graphic_brief.image_review_evidence(project, post)
    if not image_evidence.get("ok"):
        raise x_post.Refusal(
            "IMAGE_VISUAL_REVIEW_REQUIRED",
            "; ".join(image_evidence.get("blockers") or ["IMAGE_VISUAL_REVIEW_REQUIRED"]),
        )
    upstream = graphic_brief.upstream_review_state(
        project,
        post,
        require=require_upstream_review,
        research_project=research_project,
    )
    upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")
    if (require_upstream_review or upstream.get("required")) and not upstream.get("ok"):
        raise x_post.Refusal(
            "UPSTREAM_REVIEW_BLOCKED",
            "; ".join(upstream.get("blockers") or ["UPSTREAM_REVIEW_BLOCKED"]),
        )
    allowed_langs = account.get("allowed_languages")
    post_lang = str(post.get("language") or "").strip()
    if isinstance(allowed_langs, list) and allowed_langs and post_lang not in allowed_langs:
        raise x_post.Refusal(
            "LANGUAGE_MISMATCH",
            f"Account {account.get('slug')!r} only allows languages {allowed_langs}, got {post_lang!r}",
        )
    post_format = post_format_for(post, account)
    img_declared = str((post.get("image") or {}).get("path") or "").strip() if isinstance(post.get("image"), dict) else ""
    if post_format == "image" and img_declared:
        img_target = Path(img_declared) if Path(img_declared).is_absolute() else (project / img_declared)
        has_brief = bool(str(post.get("image_brief") or "").strip() or str(post.get("alt_text") or "").strip())
        if regen_image or (execute and not img_target.is_file() and has_brief):
            image_router.ensure_cover(
                "x",
                project_dir=project,
                brief={
                    **post,
                    "cover_title": str(post.get("topic") or "").strip(),
                    "image_brief": str(post.get("image_brief") or post.get("alt_text") or "").strip(),
                },
                cover_path=img_target,
                regen=regen_image,
                mode=image_mode,
            )
            image_evidence = graphic_brief.image_review_evidence(project, post)
            if not image_evidence.get("ok"):
                raise x_post.Refusal(
                    "IMAGE_VISUAL_REVIEW_REQUIRED",
                    "; ".join(image_evidence.get("blockers") or ["IMAGE_VISUAL_REVIEW_REQUIRED"]),
                )

    issues = validate_post(post, account, root=project)
    verdict = post_verdict(post, account, root=project)
    if verdict in ("BLOCKED", "IMAGE_MISSING"):
        raise x_post.Refusal(
            verdict,
            "; ".join(str(i) for i in issues) or f"Post {content_id} is {verdict}",
            issues,
        )
    if require_ready and verdict != "READY":
        raise x_post.Refusal(
            "REVIEW_MISSING",
            f"Post {content_id} is {verdict}; human editorial review is required before handoff",
            issues,
        )

    parts = copy_parts(post)
    lengths = x_text.parts_lengths(parts)
    budget = int((account.get("editorial") or {}).get("max_chars_per_post") or 280)

    image_info: Optional[Dict[str, Any]] = None
    if post_format == "image":
        image_issues = [i for i in issues if i.code in IMAGE_CODES]
        if image_issues:
            raise x_post.Refusal(
                "IMAGE_MISSING",
                "; ".join(str(i) for i in image_issues),
                image_issues,
            )
        img_rel = str((post.get("image") or {}).get("path") or "")
        img_path = Path(img_rel) if Path(img_rel).is_absolute() else (project / img_rel)
        if not img_path.is_file():
            raise x_post.Refusal("IMAGE_MISSING", f"Image file not found: {img_path}")
        facts = x_image.image_facts(img_path)
        image_info = {
            "path": img_rel,
            "abs_path": str(img_path.resolve()),
            "preview_src": img_path.resolve().as_uri(),
            "format": facts.format,
            "width": facts.width,
            "height": facts.height,
        }

    out_dir = project / "deliveries" / content_id
    out_dir.mkdir(parents=True, exist_ok=True)
    preview_html_path = out_dir / "preview-x.html"
    delivery_card_path = out_dir / "x-delivery-card.md"
    receipt_path = out_dir / "x-delivery-receipt.json"

    preview_html = _render_preview_html(post, account, project, verdict, lengths, budget, image_info)
    delivery_card = _render_delivery_card(post, project, verdict, lengths, budget, image_info)

    package_receipt: Optional[str] = None
    preview_png_path: Optional[str] = None

    if execute:
        try:
            x_article_sync.check_manual_handoff_history(project, content_id)
        except ValueError as exc:
            raise x_post.Refusal(str(exc), "Preserve and manually reconcile a previous X draft attempt.") from None
        preview_html_path.write_text(preview_html, encoding="utf-8")
        delivery_card_path.write_text(delivery_card, encoding="utf-8")
        if verdict == "READY":
            pkg = build_package(post, account, project)
            pkg_file = project / "receipts" / f"x-package-{content_id}.json"
            pkg_file.parent.mkdir(parents=True, exist_ok=True)
            pkg_file.write_text(json.dumps(pkg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            package_receipt = str(pkg_file)

        if render_preview_png:
            try:
                from playwright.sync_api import sync_playwright  # type: ignore

                png_target = out_dir / "preview-x-desktop.png"
                with sync_playwright() as p:
                    browser = browser_runtime.launch_chromium(p, headless=True)
                    page = browser.new_page(viewport={"width": 820, "height": 1100})
                    page.goto(preview_html_path.resolve().as_uri())
                    page.screenshot(path=str(png_target), full_page=True)
                    browser.close()
                preview_png_path = str(png_target)
            except Exception as exc:  # pragma: no cover
                preview_png_path = f"SKIPPED: {exc}"

    status = "AWAITING_HUMAN_REVIEW" if verdict == "DRAFT" else verdict
    receipt = {
        "schema": SCHEMA,
        "platform": "x",
        "executed": execute,
        "generated_at": _now(),
        "project": graphic_brief.relative_ref(project, project),
        "content_id": content_id,
        "account_slug": account.get("slug"),
        "image_evidence": image_evidence["images"],
        "image_review_gate": image_evidence["status"],
        "writing_context_gate": writing_context["status"],
        "writing_context_sha256": writing_context.get("context_sha256"),
        "status": status,
        "verdict": verdict,
        "handoff_ready": verdict == "READY",
        "published": False,
        "publish_authorized": False,
        "production_ready": False,
        "upstream_gate": upstream_gate,
        "gate": {
            "platform_id": "x",
            "outcome": "MANUAL_ONLY",
            "reasons": ["MANUAL_ONLY: X has no automated draft channel; human posts manually"],
            "required_conditions": ["human_review_approved"] if verdict != "READY" else [],
            "channel": "manual",
        },
        "post_format": post_format,
        "parts_count": len(parts),
        "weighted_lengths": lengths,
        "budget": budget,
        "image": (
            {
                **image_info,
                "abs_path": graphic_brief.relative_ref(image_info["abs_path"], project),
                "preview_src": graphic_brief.relative_ref(image_info["abs_path"], project),
            }
            if image_info else None
        ),
        "issues": [i.as_dict() for i in issues],
        "preview_html": str(preview_html_path) if execute else None,
        "preview_png": preview_png_path,
        "delivery_card": str(delivery_card_path) if execute else None,
        "package_receipt": package_receipt,
    }
    if execute:
        disk_receipt = graphic_brief.sanitize_receipt(receipt, project)
        receipt_path.write_text(json.dumps(disk_receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return receipt


def main(argv: Optional[List[str]] = None, *, session: Optional[Dict[str, Any]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="X project directory")
    parser.add_argument("--id", required=True, dest="content_id", help="Post content_id")
    parser.add_argument("--execute", action="store_true", help="Write preview, delivery card, and receipt")
    parser.add_argument("--render-preview-png", action="store_true", help="Capture Playwright desktop preview PNG")
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Require approved upstream pre-copy research before packaging")
    parser.add_argument("--research-project", default="", help="Optional shared research project directory")
    parser.add_argument("--require-ready", action="store_true",
                        help="Fail non-zero unless editorial review is complete (verdict == READY)")
    parser.add_argument("--sync-article-draft", action="store_true",
                        help="Historical X bridge flag: local dry-run only; external execution is policy-blocked. Use ordinary --execute for the manual package.")
    parser.add_argument("--regen-image", action="store_true",
                        help="Regenerate declared 1600x900 image via unified image_router (codex -> minimax -> html)")
    parser.add_argument("--image-mode", choices=("auto", "pure-ai", "html"), default="auto",
                        help="Image generation routing mode")
    args = parser.parse_args(argv)

    if args.regen_image and not args.execute:
        parser.error("image generation is not allowed in preview mode; use scripts/graphic_image.py generate")

    try:
        receipt = deliver(
            Path(args.project),
            args.content_id,
            execute=args.execute,
            render_preview_png=args.render_preview_png,
            require_upstream_review=args.require_upstream_review,
            research_project=Path(args.research_project) if args.research_project else None,
            require_ready=args.require_ready,
            regen_image=args.regen_image,
            image_mode=args.image_mode,
            sync_article_draft=args.sync_article_draft,
            session=session,
        )
    except x_post.Refusal as refusal:
        print(json.dumps({
            "schema": SCHEMA,
            "ok": False,
            "code": refusal.code,
            "detail": refusal.detail,
            "issues": [i.as_dict() for i in refusal.issues],
        }, indent=2, ensure_ascii=False))
        return 1
    except (ValueError, OSError) as exc:
        import re
        code = str(exc).split(":", 1)[0]
        code = code if re.fullmatch(r"[A-Z][A-Z0-9_]{2,80}", code) else "LOCAL_PREPARATION_BLOCKED"
        print(json.dumps({"schema": SCHEMA, "ok": False, "code": code,
                          "detail": "Local preparation is blocked. Inspect the current project's source and approved assets."},
                         indent=2, ensure_ascii=False))
        return 2
    print(json.dumps(receipt, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
