#!/usr/bin/env python3
"""Unified end-to-end Juejin (掘金) delivery pipeline for X-SuperPlay 1024.

Runs the complete fail-closed chain from a reviewed project directory:
  brief.json + article.md -> deterministic audit & de-AI lint
  -> 16:9 cover (1600x900) + local preview HTML (+ optional PNG)
  -> Playwright login probe (when --probe / --execute)
  -> Juejin draft push (inline images -> CDN, title, body, category, tags,
     cover, digest) + reload/API readback verification -> receipt.

Never clicks "确定并发布"; always stops at a verified platform draft.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.platforms import delivery_gate, draft_attempts  # noqa: E402
from contentops.platforms.juejin_delivery import (  # noqa: E402
    DEFAULT_PROFILE_DIR,
    ensure_playwright_browsers_path,
    extract_local_markdown_images,
    probe_juejin_login,
    push_juejin_draft,
    render_juejin_cover_png,
    render_juejin_preview_html,
    validate_juejin_package,
)


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


def _fail(stage: str, reason: str, project_dir: Path, extra: dict[str, Any] | None = None) -> int:
    payload: dict[str, Any] = {
        "schema": "contentops.juejin-deliver/v1",
        "status": "BLOCKED",
        "failed_stage": stage,
        "reason": reason,
        **(extra or {}),
    }
    (project_dir / "juejin-delivery-receipt.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 2


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="Project directory containing brief.json & article.md")
    parser.add_argument("--cover", default="", help="Cover PNG path (defaults to assets/cover-16x9.png)")
    parser.add_argument("--regen-cover", action="store_true", help="Render 1600x900 Swiss-editorial cover from brief.json")
    parser.add_argument("--preview-png", action="store_true", help="Also capture preview.png of rendered preview.html")
    parser.add_argument("--probe", action="store_true", help="Probe Juejin login state without writing a draft")
    parser.add_argument("--execute", action="store_true", help="Push complete draft to Juejin and verify via readback")
    parser.add_argument("--profile", default=str(DEFAULT_PROFILE_DIR), help="Persistent browser profile directory")
    args = parser.parse_args(argv)

    project_dir = Path(args.project).expanduser().resolve()
    profile_dir = Path(args.profile).expanduser().resolve()

    if args.probe and not (project_dir / "brief.json").is_file():
        probe_res = probe_juejin_login(profile_dir)
        print(json.dumps(probe_res, ensure_ascii=False, indent=2))
        return 0 if probe_res.get("ok") else 2

    brief_path = project_dir / "brief.json"
    md_path = project_dir / "article.md"
    if not brief_path.is_file():
        return _fail("brief_check", f"缺少 brief.json: {brief_path}", project_dir)
    if not md_path.is_file():
        return _fail("markdown_check", f"缺少 article.md: {md_path}", project_dir)

    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    md_text = md_path.read_text(encoding="utf-8")

    title = str(brief.get("title") or "").strip()
    category = str(brief.get("category") or "").strip()
    tags = [str(t).strip() for t in (brief.get("tags") or []) if str(t).strip()]
    digest = str(brief.get("digest") or brief.get("summary") or "").strip()
    account_slug = str(brief.get("account_slug") or "x-superplay-1024").strip()

    validation = validate_juejin_package(
        title=title,
        body=md_text,
        category=category,
        tags=tags,
        digest=digest,
        project_dir=project_dir,
    )
    if not validation.ok:
        return _fail("validation_gate", "掘金内容门禁未通过", project_dir, {"validation": validation.as_dict()})

    if args.execute:
        gate = delivery_gate.authorize_delivery(
            "juejin",
            blockers=list(validation.blockers),
            publish_authorized_claim=False,
            mode="draft",
        )
        if not gate.allowed:
            return _fail("delivery_gate", "; ".join(gate.reasons), project_dir, {"gate": gate.to_dict()})

    cover_path = Path(args.cover).expanduser().resolve() if args.cover else (project_dir / "assets" / "cover-16x9.png")
    if args.regen_cover or (not args.cover and not cover_path.is_file()):
        art_ref = str(brief.get("cover_art") or (validation.inline_images[0] if validation.inline_images else "")).strip()
        art_path = (Path(art_ref) if Path(art_ref).is_absolute() else (project_dir / art_ref)) if art_ref else None
        render_juejin_cover_png(
            out_path=cover_path,
            title=str(brief.get("cover_title") or title),
            kicker=str(brief.get("cover_kicker") or "X·超玩 1024 · 工程实测"),
            subtitle=str(brief.get("cover_subtitle") or ""),
            art_path=art_path,
        )
    if not cover_path.is_file():
        return _fail("cover_check", f"缺少 16:9 封面图: {cover_path}", project_dir)

    juejin_assets = []
    for ref in extract_local_markdown_images(md_text):
        asset = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        juejin_assets.append(asset.resolve())

    if args.execute:
        existing = draft_attempts.existing_attempt_outcome(
            platform="juejin",
            account=account_slug,
            article=md_path,
            title=title,
            cover=cover_path,
            assets=juejin_assets,
        )
        if existing:
            return _fail(
                "draft_attempt",
                str(existing.get("reason") or existing.get("status")),
                project_dir,
                {"attempt": existing},
            )

    preview_html = render_juejin_preview_html(
        title=title,
        body_md=md_text,
        category=category,
        tags=tags,
        digest=digest,
        cover_path=cover_path,
        project_dir=project_dir,
    )
    preview_html_path = project_dir / "preview.html"
    preview_html_path.write_text(preview_html, encoding="utf-8")

    preview_png_path: Path | None = None
    if args.preview_png:
        ensure_playwright_browsers_path()
        from playwright.sync_api import sync_playwright

        preview_png_path = project_dir / "preview.png"
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            page.set_content(preview_html)
            page.screenshot(path=str(preview_png_path), full_page=True)
            browser.close()

    if not args.execute:
        probe_res = probe_juejin_login(profile_dir) if args.probe else None
        if args.probe and not (probe_res or {}).get("ok"):
            return _fail("probe", "掘金登录态探测失败", project_dir, {"probe": probe_res})
        result: dict[str, Any] = {
            "schema": "contentops.juejin-deliver/v1",
            "status": "DRY_RUN_READY",
            "account_slug": account_slug,
            "title": title,
            "category": category,
            "tags": tags,
            "cover_path": str(cover_path),
            "preview_html": str(preview_html_path),
            "preview_png": str(preview_png_path) if preview_png_path else None,
            "validation": validation.as_dict(),
            "probe": probe_res,
        }
        (project_dir / "juejin-delivery-receipt.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    probe_res = probe_juejin_login(profile_dir)
    if not probe_res.get("ok"):
        return _fail("probe", "掘金登录态不可用，无法写入草稿", project_dir, {"probe": probe_res})

    readback_png = project_dir / "juejin-draft-readback.png"

    def _send_juejin() -> dict[str, Any]:
        return push_juejin_draft(
            title=title,
            body_md=md_text,
            category=category,
            tags=tags,
            digest=digest,
            cover_path=cover_path,
            project_dir=project_dir,
            profile_dir=profile_dir,
            readback_screenshot=readback_png,
        )

    submitted = draft_attempts.submit_platform_draft_once(
        platform="juejin",
        account=account_slug,
        article=md_path,
        title=title,
        cover=cover_path,
        assets=juejin_assets,
        send=_send_juejin,
        locator=lambda out: out.get("draft_url") if isinstance(out, dict) and out.get("ok") else None,
    )
    if isinstance(submitted, dict) and "attempt_id" in submitted:
        return _fail(
            "draft_attempt",
            str(submitted.get("reason") or submitted.get("status")),
            project_dir,
            {"attempt": submitted},
        )
    push_res = submitted
    if not push_res.get("ok"):
        return _fail("readback_verify", "掘金草稿回读校验未通过", project_dir, {"push": push_res})

    summary = {
        "schema": "contentops.juejin-deliver/v1",
        "status": "DRAFT_VERIFIED",
        "account_slug": account_slug,
        "user_name": probe_res.get("user_name"),
        "draft_id": push_res.get("draft_id"),
        "draft_url": push_res.get("draft_url"),
        "published": False,
        "cover_path": str(cover_path),
        "preview_html": str(preview_html_path),
        "readback_screenshot": str(readback_png),
        "uploaded_images": push_res.get("uploaded_images", []),
        "readback": push_res.get("readback"),
    }
    (project_dir / "juejin-delivery-receipt.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
