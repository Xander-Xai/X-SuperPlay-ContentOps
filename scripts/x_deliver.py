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


def deliver(project: Path, content_id: str, *, execute: bool = False,
            render_preview_png: bool = False) -> Dict[str, Any]:
    project = Path(project).resolve()
    account = x_post.account_for(project)
    post_file = x_post.post_path(project, content_id)
    if not post_file.is_file():
        raise x_post.Refusal("POST_NOT_FOUND", str(post_file))

    post = load_post(post_file)
    allowed_langs = account.get("allowed_languages")
    post_lang = str(post.get("language") or "").strip()
    if isinstance(allowed_langs, list) and allowed_langs and post_lang not in allowed_langs:
        raise x_post.Refusal(
            "LANGUAGE_MISMATCH",
            f"Account {account.get('slug')!r} only allows languages {allowed_langs}, got {post_lang!r}",
        )
    issues = validate_post(post, account, root=project)
    verdict = post_verdict(post, account, root=project)
    if verdict in ("BLOCKED", "IMAGE_MISSING"):
        raise x_post.Refusal(
            verdict,
            "; ".join(str(i) for i in issues) or f"Post {content_id} is {verdict}",
            issues,
        )

    parts = copy_parts(post)
    lengths = x_text.parts_lengths(parts)
    budget = int((account.get("editorial") or {}).get("max_chars_per_post") or 280)
    post_format = post_format_for(post, account)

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
                    browser = p.chromium.launch()
                    page = browser.new_page(viewport={"width": 820, "height": 1100})
                    page.goto(preview_html_path.resolve().as_uri())
                    page.screenshot(path=str(png_target), full_page=True)
                    browser.close()
                preview_png_path = str(png_target)
            except Exception as exc:  # pragma: no cover
                preview_png_path = f"SKIPPED: {exc}"

    receipt = {
        "schema": SCHEMA,
        "executed": execute,
        "generated_at": _now(),
        "project": str(project),
        "content_id": content_id,
        "account_slug": account.get("slug"),
        "verdict": verdict,
        "post_format": post_format,
        "parts_count": len(parts),
        "weighted_lengths": lengths,
        "budget": budget,
        "image": image_info,
        "issues": [i.as_dict() for i in issues],
        "preview_html": str(preview_html_path) if execute else None,
        "preview_png": preview_png_path,
        "delivery_card": str(delivery_card_path) if execute else None,
        "package_receipt": package_receipt,
    }
    if execute:
        receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return receipt


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="X project directory")
    parser.add_argument("--id", required=True, dest="content_id", help="Post content_id")
    parser.add_argument("--execute", action="store_true", help="Write preview, delivery card, and receipt")
    parser.add_argument("--render-preview-png", action="store_true", help="Capture Playwright desktop preview PNG")
    args = parser.parse_args(argv)

    try:
        receipt = deliver(
            Path(args.project),
            args.content_id,
            execute=args.execute,
            render_preview_png=args.render_preview_png,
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
    print(json.dumps(receipt, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
