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
import contextlib
import html
import json
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import console_io  # noqa: E402
import x_post  # noqa: E402
from contentops.graphic import browser_runtime, image_router  # noqa: E402
from contentops.platforms import (  # noqa: E402
    delivery_gate,
    delivery_runner,
    graphic_brief,
    graphic_preflight,
    x_article_sync,
)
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
<title>X Delivery Preview · {html.escape(str(post.get('content_id', '')))}</title>
<style>
  body {{
    margin: 0; padding: 32px; background: #0F1117; color: #F5F7FA;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }}
  .container {{ max-width: 720px; margin: 0 auto; }}
  .header {{
    display: flex; justify-content: space-between; align-items: center;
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
    display: flex; align-items: center; gap: 10px; margin-bottom: 12px; font-size: 13px;
  }}
  .handle {{ font-weight: 700; color: #F5F7FA; }}
  .part-tag {{ color: #8B95A5; }}
  .len-badge {{
    margin-left: auto; font-size: 12px; padding: 2px 8px;
    border-radius: 999px; border: 1px solid;
  }}
  .tweet-body {{
    font-size: 16px; line-height: 1.55; white-space: pre-wrap; color: #F5F7FA;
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
    raw = str(brief.get("cover") or "").strip()
    candidates = [Path(raw)] if raw else [Path("assets/cover-16x9.png"), Path("assets/cover-169.png")]
    for cand in candidates:
        p = cand if cand.is_absolute() else (project / cand)
        if p.is_file():
            return p.resolve()
    return None


@contextlib.contextmanager
def _sync_markdown_target(out_dir: Path, execute: bool):
    """Render the canonical sync source only on execute; dry-run stays ephemeral."""
    canonical = out_dir / x_article_sync.SYNC_MARKDOWN_NAME
    if execute:
        yield canonical
        return
    with tempfile.TemporaryDirectory(prefix="x-article-sync-") as tmp:
        yield Path(tmp) / canonical.name


def _deliver_article_draft(
    project: Path,
    content_id: str,
    *,
    execute: bool,
    require_upstream_review: bool,
    research_project: Optional[Path],
    require_ready: bool,
    session: Optional[Dict[str, Any]],
    _written_receipts: Optional[List[Path]] = None,
) -> Dict[str, Any]:
    """Deliver an X Article draft via ``wechatsync:x`` (from ``longform/<id>.json`` or ``brief.json``+``article.md``)."""
    longform_file = project / "longform" / f"{content_id}.json"
    brief_file = project / "brief.json"
    article_file = project / "article.md"
    out_dir = project / "deliveries" / content_id
    receipt_path = out_dir / "x-delivery-receipt.json"
    handoff_history = x_article_sync.check_manual_handoff_history(project, content_id)
    if execute and not handoff_history.get("ok"):
        raise x_post.Refusal(
            "X_PRIOR_DRAFT_RECONCILIATION_REQUIRED",
            "; ".join(str(item) for item in (handoff_history.get("blockers") or []))
            or "prior x-article-sync.md has no delivery receipt",
        )
    out_dir.mkdir(parents=True, exist_ok=True)

    if longform_file.is_file():
        import x_longform as _x_longform

        account = x_post.account_for(project)
        record = {**_x_longform._load_exact_longform(longform_file, content_id), "platform": "x"}
        if str(record.get("format") or "").strip().lower() != "article":
            raise x_post.Refusal(
                "X_ARTICLE_REQUIRED",
                f"{content_id} is {record.get('format')!r}; wechatsync:x only supports X Articles drafts",
            )
        writing_context = graphic_brief.writing_context_state(project, record)
        if not writing_context.get("ok"):
            raise x_post.Refusal(
                "WRITING_CONTEXT_REQUIRED",
                "; ".join(writing_context.get("blockers") or [writing_context.get("status") or "WRITING_CONTEXT_REQUIRED"]),
            )
        image_evidence = graphic_brief.image_review_evidence(project, record)
        if not image_evidence.get("ok"):
            raise x_post.Refusal(
                "IMAGE_VISUAL_REVIEW_REQUIRED",
                "; ".join(image_evidence.get("blockers") or ["IMAGE_VISUAL_REVIEW_REQUIRED"]),
            )
        upstream = graphic_brief.upstream_review_state(
            project, record, require=require_upstream_review or execute or require_ready, research_project=research_project,
        )
        upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")
        if (require_upstream_review or upstream.get("required")) and not upstream.get("ok"):
            raise x_post.Refusal(
                "UPSTREAM_REVIEW_BLOCKED",
                "; ".join(upstream.get("blockers") or ["UPSTREAM_REVIEW_BLOCKED"]),
            )
        verdict = _x_longform.longform_verdict(record, account, root=project)
        delivery = _x_longform.delivery_verdict(record, account, project)
        if verdict == "BLOCKED":
            issues = _x_longform.validate_longform(record, account, root=project)
            raise x_post.Refusal("BLOCKED", "; ".join(str(i) for i in issues) or "Longform record is BLOCKED", issues)
        if (require_ready or execute) and (verdict not in ("READY", "PUBLISHED") or delivery != "AWAITING_MANUAL_PUBLISH"):
            issues = _x_longform.validate_delivery(record, account, project)
            raise x_post.Refusal(
                "REVIEW_MISSING",
                f"Article {content_id} is {verdict} / {delivery}; review and facts must be current before X Article draft sync",
                issues,
            )
        title = str(record.get("title") or "").strip()
        account_slug = str(account.get("slug") or record.get("account_slug") or "")
        with _sync_markdown_target(out_dir, execute) as sync_target:
            md_path, local_assets, cover_path = x_article_sync.render_longform_article_markdown(
                record, project_dir=project, out_path=sync_target,
            )
        md_path = out_dir / x_article_sync.SYNC_MARKDOWN_NAME
        source_kind = "longform_article"
        publish_claim = bool(record.get("publish_authorized"))
    elif brief_file.is_file() and article_file.is_file():
        brief = graphic_brief.load_delivery_brief(project, "x")
        preflight = graphic_preflight.evaluate_preflight(
            project,
            "x",
            brief,
            require_upstream=require_upstream_review or execute or require_ready,
            research_project=research_project,
        )
        validation = preflight.validation
        if not validation.ok:
            raise x_post.Refusal("BRIEF_BLOCKED", "; ".join(validation.blockers))
        writing_context = preflight.writing_context
        if not writing_context.get("ok"):
            raise x_post.Refusal(
                "WRITING_CONTEXT_REQUIRED",
                "; ".join(writing_context.get("blockers") or [writing_context.get("status") or "WRITING_CONTEXT_REQUIRED"]),
            )
        image_evidence = preflight.image_evidence
        if not image_evidence.get("ok"):
            raise x_post.Refusal(
                "IMAGE_VISUAL_REVIEW_REQUIRED",
                "; ".join(image_evidence.get("blockers") or ["IMAGE_VISUAL_REVIEW_REQUIRED"]),
            )
        upstream = preflight.upstream
        upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")
        if (require_upstream_review or upstream.get("required")) and not upstream.get("ok"):
            raise x_post.Refusal(
                "UPSTREAM_REVIEW_BLOCKED",
                "; ".join(upstream.get("blockers") or ["UPSTREAM_REVIEW_BLOCKED"]),
            )
        if str(brief.get("content_id") or content_id) != content_id:
            raise x_post.Refusal("CONTENT_ID_MISMATCH", "X Article brief does not match the requested ID")
        article_file = project / str(brief.get("article_path") or "article.md")
        title = str(brief.get("title") or "").strip()
        if not title:
            raise x_post.Refusal("TITLE_MISSING", "X Article draft requires a non-empty brief.title")
        account_slug = validation.account_slug or str(brief.get("account_slug") or "")
        cover_path = _resolve_article_cover(project, brief)
        with _sync_markdown_target(out_dir, execute) as sync_target:
            md_path, local_assets = x_article_sync.prepare_x_article_markdown(
                title=title,
                subtitle=str(brief.get("digest") or "").strip(),
                markdown_text=preflight.copy_text or article_file.read_text(encoding="utf-8"),
                project_dir=project,
                out_path=sync_target,
            )
        md_path = out_dir / x_article_sync.SYNC_MARKDOWN_NAME
        verdict = "READY" if upstream.get("status") == "APPROVED" else "DRAFT"
        source_kind = "brief_article"
        publish_claim = bool(brief.get("publish_authorized"))
    else:
        raise x_post.Refusal(
            "X_ARTICLE_REQUIRED",
            "wechatsync:x only supports X Articles drafts (longform/<id>.json or brief.json + article.md); "
            "short 280-char posts remain manual handoff packages",
        )

    gate_decision = delivery_runner.authorize_delivery(
        "x",
        mode="draft",
        publish_authorized_claim=publish_claim,
    )
    if not gate_decision.allowed:
        raise x_post.Refusal("DELIVERY_GATE_REFUSED", "; ".join(gate_decision.reasons))

    if not execute:
        return {
            "schema": SCHEMA,
            "platform": "x",
            "delivery_mode": "wechatsync_article_draft",
            "source_kind": source_kind,
            "executed": False,
            "generated_at": _now(),
            "project": graphic_brief.relative_ref(project, project),
            "content_id": content_id,
            "account_slug": account_slug,
            "title": title,
            "sync_markdown": graphic_brief.relative_ref(md_path, project),
            "cover_path": graphic_brief.relative_ref(cover_path, project) if cover_path else None,
            "inline_images": [graphic_brief.relative_ref(p, project) for p in local_assets],
            "image_evidence": image_evidence["images"],
            "image_review_gate": image_evidence["status"],
            "writing_context_gate": writing_context["status"],
            "writing_context_sha256": writing_context.get("context_sha256"),
            "status": "DRY_RUN_READY",
            "verdict": verdict,
            "handoff_ready": verdict == "READY",
            "draft_only": True,
            "published": False,
            "publish_authorized": False,
            "production_ready": False,
            "upstream_gate": upstream_gate,
            "reviewed_semantic_sha256": graphic_brief.reviewed_semantic_sha256(upstream),
            "gate": gate_decision.to_dict(),
        }

    sync_res = x_article_sync.sync_x_article_draft(
        project_dir=project,
        account_slug=account_slug,
        title=title,
        markdown_path=md_path,
        cover_path=cover_path,
        assets=local_assets,
        session=session,
        readback_screenshot=out_dir / "x-article-draft-readback.png",
    )
    receipt = {
        "schema": SCHEMA,
        "platform": "x",
        "delivery_mode": "wechatsync_article_draft",
        "source_kind": source_kind,
        "executed": True,
        "generated_at": _now(),
        "project": graphic_brief.relative_ref(project, project),
        "content_id": content_id,
        "account_slug": account_slug,
        "title": title,
        "sync_markdown": graphic_brief.relative_ref(md_path, project),
        "cover_path": graphic_brief.relative_ref(cover_path, project) if cover_path else None,
        "inline_images": [graphic_brief.relative_ref(p, project) for p in local_assets],
        "image_evidence": image_evidence["images"],
        "image_review_gate": image_evidence["status"],
        "writing_context_gate": writing_context["status"],
        "writing_context_sha256": writing_context.get("context_sha256"),
        "status": sync_res.get("status"),
        "verdict": verdict,
        "handoff_ready": bool(sync_res.get("ok")),
        "draft_id": sync_res.get("draft_id"),
        "draft_url": sync_res.get("draft_url"),
        "readback": sync_res.get("readback"),
        "failed_stage": sync_res.get("failed_stage"),
        "reason": sync_res.get("reason"),
        "draft_only": True,
        "published": False,
        "publish_authorized": False,
        "production_ready": False,
        "upstream_gate": upstream_gate,
        "reviewed_semantic_sha256": graphic_brief.reviewed_semantic_sha256(upstream),
        "gate": sync_res.get("gate"),
    }
    disk_receipt = graphic_brief.sanitize_receipt(
        receipt,
        project,
        image_evidence=image_evidence,
        writing_context=writing_context,
        content_id=content_id,
    )
    written_receipt = graphic_brief.write_delivery_receipt(receipt_path, disk_receipt)
    if _written_receipts is not None:
        _written_receipts.append(written_receipt)
    if not sync_res.get("ok"):
        raise x_post.Refusal(
            str(sync_res.get("failed_stage") or "SYNC_DRAFT_FAILED").upper(),
            str(sync_res.get("reason") or "wechatsync:x article draft sync failed"),
        )
    return disk_receipt


def deliver(project: Path, content_id: str, *, execute: bool = False,
            render_preview_png: bool = False,
            require_upstream_review: bool = False,
            research_project: Optional[Path] = None,
            require_ready: bool = False,
            regen_image: bool = False,
            image_mode: str = "auto",
            sync_article_draft: bool = False,
            session: Optional[Dict[str, Any]] = None,
            _written_receipts: Optional[List[Path]] = None) -> Dict[str, Any]:
    project = Path(project).resolve()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", content_id):
        raise x_post.Refusal("CONTENT_ID_INVALID", "Use a local X content ID.")
    post_file = x_post.post_path(project, content_id)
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
            _written_receipts=_written_receipts,
        )

    account = x_post.account_for(project)
    if not post_file.is_file():
        raise x_post.Refusal("POST_NOT_FOUND", str(post_file))

    post = load_post(post_file)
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
        "reviewed_semantic_sha256": graphic_brief.reviewed_semantic_sha256(upstream),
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
        disk_receipt = graphic_brief.sanitize_receipt(
            receipt,
            project,
            image_evidence=image_evidence,
            writing_context=writing_context,
            content_id=content_id,
        )
        written_receipt = graphic_brief.write_delivery_receipt(receipt_path, disk_receipt)
        if _written_receipts is not None:
            _written_receipts.append(written_receipt)
    return receipt


def run_delivery(request: delivery_runner.DeliveryRequest) -> delivery_runner.DeliveryResult:
    project = Path(request.project_dir).resolve()
    base_receipt = delivery_runner.canonical_receipt_path("x", project, content_id=request.content_id)
    written_receipts: List[Path] = []
    try:
        receipt = deliver(
            project,
            request.content_id,
            execute=request.execute,
            require_upstream_review=request.require_upstream_review,
            require_ready=request.require_ready,
            sync_article_draft=request.x_article_sync,
            session=request.session,
            _written_receipts=written_receipts,
        )
    except x_post.Refusal as refusal:
        err_payload = {
            "schema": SCHEMA,
            "ok": False,
            "code": refusal.code,
            "detail": refusal.detail,
            "issues": [i.as_dict() for i in refusal.issues],
        }
        clean_err = graphic_brief.sanitize_receipt(
            err_payload, project, pure=True, content_id=request.content_id,
        )
        if request.emit:
            print(json.dumps(clean_err, indent=2, ensure_ascii=False))
        return delivery_runner.DeliveryResult(
            platform="x",
            returncode=1,
            ok=False,
            receipt=clean_err,
            receipt_path=written_receipts[-1] if written_receipts else None,
            failed_stage=refusal.code,
            reason=str(clean_err.get("detail") or refusal.detail),
        )
    actual_path = graphic_brief.delivery_receipt_destination(base_receipt, receipt)
    clean_receipt = graphic_brief.sanitize_receipt(
        receipt, project, pure=True, content_id=request.content_id,
    )
    if request.emit:
        print(json.dumps(clean_receipt, indent=2, ensure_ascii=False))
    return delivery_runner.DeliveryResult(
        platform="x",
        returncode=0,
        ok=True,
        receipt=clean_receipt,
        receipt_path=(
            actual_path
            if request.execute and actual_path.is_file()
            else None
        ),
    )


def main(argv: Optional[List[str]] = None, *, session: Optional[Dict[str, Any]] = None) -> int:
    console_io.configure_stdio()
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
                        help="Sync an X Article (longform/<id>.json or brief.json+article.md) to X Articles draft via wechatsync:x")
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
        err_payload = graphic_brief.sanitize_receipt(
            {
                "schema": SCHEMA,
                "ok": False,
                "code": refusal.code,
                "detail": refusal.detail,
                "issues": [i.as_dict() for i in refusal.issues],
            },
            Path(args.project).resolve(),
            pure=True,
            content_id=args.content_id,
        )
        print(json.dumps(err_payload, indent=2, ensure_ascii=False))
        return 1
    print(json.dumps(receipt, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
