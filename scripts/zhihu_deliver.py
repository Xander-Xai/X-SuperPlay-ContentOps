#!/usr/bin/env python3
"""Single unified end-to-end Zhihu Column (专栏) delivery pipeline.

Runs the complete fail-closed chain from a reviewed project directory:
  brief.json + article.md -> shared brief/account/upstream gate -> zhihu lint
  & de-AI gate -> 16:9 safe-zone cover -> article.zhihu.md + 690px preview
  HTML/PNG -> wechatsync:zhihu draft push -> Playwright draft readback +
  title/body/image verification

Never publishes publicly; stops at a verified Zhihu column draft.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import console_io  # noqa: E402
from contentops.graphic import browser_runtime, image_router  # noqa: E402
from contentops.graphic.zhihu_theme import (  # noqa: E402
    extract_markdown_images,
    lint_zhihu_article,
    normalize_zhihu_markdown,
    render_zhihu_preview_html,
    render_zhihu_sync_html,
)
from contentops.platforms import (  # noqa: E402
    account_profiles,
    delivery_gate,
    delivery_runner,
    draft_attempts,
    graphic_brief,
)
from contentops.platforms.wcs_bridge import (  # noqa: E402
    BridgeError,
    _resolve_chromium_executable,
    bridge_session,
    parse_sync_result,
    preupload_images,
    run_cli,
)

SCHEMA = "contentops.zhihu-deliver/v1"
PLATFORM = "zhihu"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _fail(
    stage: str,
    reason: str,
    project_dir: Path,
    extra: dict[str, Any] | None = None,
    *,
    account_slug: str = "",
    gate: dict[str, Any] | None = None,
    upstream_gate: str | None = None,
    warnings: list[Any] | None = None,
) -> int:
    return delivery_runner.write_failure_receipt(
        PLATFORM,
        project_dir,
        schema=SCHEMA,
        stage=stage,
        reason=reason,
        extra=extra,
        account_slug=account_slug,
        gate=gate,
        upstream_gate=upstream_gate,
        warnings=warnings,
        emit=True,
    ).returncode


def _launch_playwright_browser(pw):
    return browser_runtime.launch_chromium(pw, headless=True)


def _render_cover_png(brief: dict[str, Any], project_dir: Path, cover_path: Path, *, mode: str = "auto") -> None:
    image_router.ensure_cover(
        PLATFORM,
        project_dir=project_dir,
        brief=brief,
        cover_path=cover_path,
        regen=True,
        mode=mode,
    )


def _verify_cover(cover_path: Path) -> tuple[bool, str]:
    if not cover_path.is_file():
        return False, f"缺少 16:9 封面图: {cover_path}"
    try:
        with Image.open(cover_path) as im:
            w, h = im.size
        ratio = w / max(1, h)
        if abs(ratio - (16 / 9)) > 0.08:
            return False, f"封面比例非 16:9 ({w}x{h}, ratio={ratio:.2f})"
        if w < 1200:
            return False, f"封面分辨率过低 ({w}x{h} < 1200px 宽)"
        return True, f"{w}x{h}"
    except Exception as exc:  # noqa: BLE001
        return False, f"封面图损坏 ({exc}): {cover_path}"


def _count_markdown_tables(md_text: str) -> int:
    """Count GFM table separator rows outside code fences."""
    import re as _re

    count = 0
    in_fence = False
    for raw in md_text.splitlines():
        s = raw.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if s.startswith("|") and s.count("|") >= 2:
            cells = [c.strip() for c in s.strip("|").split("|")]
            if cells and all(_re.fullmatch(r":?-{3,}:?", c) for c in cells):
                count += 1
    return count


def _verify_zhihu_readback(
    readback: dict[str, Any],
    expected_title: str,
    *,
    expected_tables: int = 0,
    expected_images: int = 0,
) -> dict[str, Any]:
    """Title, body length, broken-image and table verification for the Zhihu draft."""
    observed_title = str(readback.get("draft_title") or "").strip()
    if not observed_title:
        observed_title = str(readback.get("page_title") or "").strip()
    body_chars = int(readback.get("body_chars") or 0)
    image_count = int(readback.get("zhimg_count") or 0)
    broken = list(readback.get("broken_imgs") or [])
    title_ok = bool(observed_title) and bool(
        expected_title[:12] in observed_title or observed_title[:12] in expected_title
    )
    body_ok = body_chars >= 200
    images_ok = not broken and image_count >= expected_images
    table_count = readback.get("table_count")
    has_raw_pipe = bool(readback.get("has_raw_pipe_table"))
    if expected_tables > 0 and table_count is not None:
        # Tables are intentionally linearized before upload for mobile readers.
        # A native table here means the delivery bypassed that conversion.
        tables_ok = int(table_count) == 0 and not has_raw_pipe
    else:
        tables_ok = True
    cover_ok = True if "cover_ok" not in readback else bool(readback.get("cover_ok"))
    return {
        "ok": bool(title_ok and body_ok and images_ok and tables_ok and cover_ok),
        "title_ok": title_ok,
        "body_ok": body_ok,
        "images_ok": images_ok,
        "zhimg_count": image_count,
        "expected_images": expected_images,
        "tables_ok": tables_ok,
        "cover_ok": cover_ok,
        "cover_src": str(readback.get("cover_src") or ""),
        "table_count": table_count,
        "has_raw_pipe_table": has_raw_pipe,
        "observed_title": observed_title,
        "body_chars": body_chars,
        "broken_imgs": broken,
    }


def _attach_zhihu_cover(page, cover_path: Path) -> dict[str, Any]:
    """Upload the 16:9 article cover inside the Zhihu Draft.js editor and verify."""
    page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(500)

    def _probe_cover() -> dict[str, Any]:
        return page.evaluate(
            """() => {
              const sels = [
                'img[alt="封面图"]',
                'img[class*="TitleImage"]',
                '.TitleImage img',
                '[class*="WriteCover"] img',
                '.UploadPicture-wrapper img',
              ];
              for (const sel of sels) {
                const img = document.querySelector(sel);
                if (img && img.complete && Number(img.naturalWidth || 0) > 0) {
                  return { ok: true, src: img.getAttribute('src') || '' };
                }
              }
              return { ok: false, src: '' };
            }"""
        )

    existing = _probe_cover()
    if existing.get("ok"):
        return {"cover_ok": True, "cover_src": existing["src"], "attached": False}

    try:
        inp = page.locator("input.UploadPicture-input").first
        inp.set_input_files(str(cover_path.resolve()), timeout=10_000)
    except Exception as exc:  # noqa: BLE001
        return {"cover_ok": False, "cover_src": "", "attached": False, "error": str(exc)}

    # Handle optional crop/confirm button if Zhihu opens a modal after upload.
    for _ in range(12):
        page.wait_for_timeout(600)
        clicked = page.evaluate(
            """() => {
              const modal = document.querySelector('.Modal-inner, [role="dialog"]');
              if (!modal) return false;
              const btn = [...modal.querySelectorAll('button')]
                .find(b => /^(确定|确认|完成|保存|应用)$/.test((b.innerText || '').trim()));
              if (btn && !btn.disabled) { btn.click(); return true; }
              return false;
            }"""
        )
        cur = _probe_cover()
        if cur.get("ok"):
            # Let Zhihu auto-save the updated draft cover.
            page.wait_for_timeout(2500)
            return {"cover_ok": True, "cover_src": cur["src"], "attached": True}
        if clicked:
            page.wait_for_timeout(1000)

    final = _probe_cover()
    return {"cover_ok": bool(final.get("ok")), "cover_src": final.get("src", ""), "attached": bool(final.get("ok"))}


def _readback_zhihu_draft(
    context,
    draft_url: str,
    screenshot_path: Path,
    cover_path: Path | None = None,
) -> dict[str, Any]:
    """Open the created Zhihu draft URL in the authenticated browser and verify."""
    page = context.new_page()
    try:
        page.goto(draft_url, wait_until="domcontentloaded", timeout=35_000)
        page.wait_for_timeout(3000)
        cover_info: dict[str, Any] = {}
        if cover_path is not None and cover_path.is_file():
            cover_info = _attach_zhihu_cover(page, cover_path)
        # Scroll through the draft so lazy-loaded zhimg.com images decode before checking.
        page.evaluate(
            """async () => {
              const step = 500;
              for (let y = 0; y < document.body.scrollHeight + step; y += step) {
                window.scrollTo(0, y);
                await new Promise(r => setTimeout(r, 350));
              }
              const editorSelectors = [
                '.Post-RichTextContainer',
                '.PostIndex-content',
                '.RichText',
                '.public-DraftEditor-content',
                '.DraftEditor-root',
                'article',
              ];
              let editor = null;
              for (const sel of editorSelectors) {
                const candidate = document.querySelector(sel);
                if (candidate) { editor = candidate; break; }
              }
              editor = editor || document.body;
              const imgs = [...editor.querySelectorAll('img')].filter(i => {
                const src = i.getAttribute('src') || '';
                return (src.includes('zhimg.com') || src.includes('pic-private.zhihu.com') || src.startsWith('blob:') || src.startsWith('data:'))
                  && !i.closest('.Avatar, [class*="avatar" i]');
              });
              await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(res => {
                const t = setTimeout(res, 4000);
                img.addEventListener('load', () => { clearTimeout(t); res(); }, {once: true});
                img.addEventListener('error', () => { clearTimeout(t); res(); }, {once: true});
              })));
              window.scrollTo(0, 0);
            }"""
        )
        page.wait_for_timeout(1200)
        info = page.evaluate(
            """() => {
              const titleEl = document.querySelector('textarea[placeholder*="标题"], input[placeholder*="标题"], h1, .PostIndex-title');
              const titleText = titleEl ? (titleEl.value || titleEl.innerText || '').trim() : '';
              const editorSelectors = [
                '.Post-RichTextContainer',
                '.PostIndex-content',
                '.RichText',
                '.public-DraftEditor-content',
                '.DraftEditor-root',
                'article',
              ];
              let editor = null;
              for (const sel of editorSelectors) {
                const candidate = document.querySelector(sel);
                if (candidate) { editor = candidate; break; }
              }
              editor = editor || document.body;
              const bodyText = editor ? (editor.innerText || '').trim() : (document.body ? document.body.innerText.trim() : '');
              const imgs = [...editor.querySelectorAll('img')].filter(img => {
                const src = img.getAttribute('src') || '';
                const inBodyImage = src.includes('zhimg.com') || src.includes('pic-private.zhihu.com')
                  || src.startsWith('blob:') || src.startsWith('data:');
                return inBodyImage && !img.closest('.Avatar, [class*="avatar" i]');
              });
              const broken = imgs.filter(img => !img.complete || img.naturalWidth === 0).map(img => img.src);
              const tableCount = editor.querySelectorAll('table').length;
              const hasRawPipeTable = /\\|\\s*:?-{3,}:?\\s*\\|/.test(bodyText);
              return {
                url: window.location.href,
                page_title: document.title,
                draft_title: titleText,
                body_chars: bodyText.length,
                zhimg_count: imgs.length,
                broken_imgs: broken,
                table_count: tableCount,
                has_raw_pipe_table: hasRawPipeTable,
              };
            }"""
        )
        page.screenshot(path=str(screenshot_path), full_page=False)
        info["screenshot"] = str(screenshot_path)
        if cover_info:
            info["cover_ok"] = bool(cover_info.get("cover_ok"))
            info["cover_src"] = str(cover_info.get("cover_src") or "")
            info["cover_attached"] = bool(cover_info.get("attached"))
        return info
    finally:
        page.close()


def _deliver(
    *,
    project_dir: Path,
    cover: str = "",
    regen_cover: bool = False,
    regen_images: bool = False,
    image_mode: str = "auto",
    render_preview_png: bool = False,
    require_upstream_review: bool = False,
    execute: bool = False,
    session: dict[str, Any] | None = None,
    emit: bool = True,
) -> delivery_runner.DeliveryResult:
    project_dir = Path(project_dir).expanduser().resolve()
    pre = delivery_runner.run_preflight(
        project_dir, PLATFORM, require_upstream=require_upstream_review,
    )
    if not pre.ok:
        return delivery_runner.write_failure_receipt(
            PLATFORM,
            project_dir,
            schema=SCHEMA,
            stage=pre.failed_stage,
            reason=pre.reason,
            extra=pre.extra or None,
            account_slug=pre.account_slug,
            gate=pre.gate,
            upstream_gate=pre.upstream_gate,
            warnings=pre.warnings,
            preflight=pre.report,
            emit=emit,
        )

    assert pre.report is not None and pre.brief is not None
    preflight = pre.report
    brief = pre.brief
    brief_validation = preflight.validation
    account_slug = pre.account_slug
    upstream = preflight.upstream
    upstream_gate = pre.upstream_gate
    brief_warnings = list(pre.warnings)
    md_text = pre.md_text
    image_evidence = preflight.image_evidence

    def _fail_res(
        stage: str,
        reason: str,
        extra: dict[str, Any] | None = None,
        *,
        gate: dict[str, Any] | None = None,
        warnings: list[Any] | None = None,
        img_ev: dict[str, Any] | None = None,
    ) -> delivery_runner.DeliveryResult:
        return delivery_runner.write_failure_receipt(
            PLATFORM,
            project_dir,
            schema=SCHEMA,
            stage=stage,
            reason=reason,
            extra=extra,
            account_slug=account_slug,
            gate=gate,
            upstream_gate=upstream_gate,
            warnings=brief_warnings if warnings is None else warnings,
            preflight=preflight,
            image_evidence=image_evidence if img_ev is None else img_ev,
            emit=emit,
        )

    if regen_images:
        image_router.ensure_inline_images(
            PLATFORM,
            project_dir=project_dir,
            brief=brief,
            md_text=md_text,
            regen=True,
            mode=image_mode,
        )

    lint = lint_zhihu_article(brief, md_text, project_dir=project_dir)
    if not lint.ok:
        gate = delivery_runner.authorize_delivery(
            PLATFORM,
            blockers=list(lint.errors),
            publish_authorized_claim=bool(brief.get("publish_authorized")),
            mode="draft",
        )
        return _fail_res(
            "lint_gate",
            "; ".join(lint.errors),
            {"warnings": lint.warnings, "stats": lint.stats, "gate": gate.to_dict()},
            gate=gate.to_dict(),
            warnings=brief_warnings + list(lint.warnings),
        )

    gate = delivery_runner.authorize_delivery(
        PLATFORM,
        blockers=list(lint.errors),
        publish_authorized_claim=bool(brief.get("publish_authorized")),
        mode="draft",
    )
    gate_dict = gate.to_dict()
    if not gate.allowed:
        return _fail_res("delivery_gate", "; ".join(gate.reasons), {"gate": gate_dict}, gate=gate_dict)

    title = str(brief["title"]).strip()
    zhihu_md = normalize_zhihu_markdown(md_text, title=title, project_dir=project_dir)
    zhihu_md_path = project_dir / "article.zhihu.md"
    zhihu_md_path.write_text(zhihu_md, encoding="utf-8")
    zhihu_html = render_zhihu_sync_html(title=title, md_text=md_text, project_dir=project_dir)
    zhihu_html_path = project_dir / "article.zhihu.html"
    zhihu_html_path.write_text(zhihu_html, encoding="utf-8")
    expected_tables = _count_markdown_tables(zhihu_md)

    zhihu_assets = []
    for _alt, ref in extract_markdown_images(zhihu_md):
        if ref.startswith(("http://", "https://", "data:")):
            continue
        asset = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        zhihu_assets.append(asset.resolve())

    brief_cover = str(brief.get("cover") or "").strip()
    if cover:
        cover_path = Path(cover).expanduser().resolve()
    elif brief_cover:
        cover_path = (Path(brief_cover) if Path(brief_cover).is_absolute() else (project_dir / brief_cover)).resolve()
    elif (project_dir / "assets" / "cover-16x9.png").is_file():
        cover_path = (project_dir / "assets" / "cover-16x9.png").resolve()
    else:
        cover_path = (project_dir / "assets" / "cover-169.png").resolve()

    def _attempt_precheck() -> delivery_runner.DeliveryResult | None:
        if not execute:
            return None
        existing = delivery_runner.check_existing_attempt(
            platform=PLATFORM,
            account=account_slug,
            article=zhihu_html_path,
            title=title,
            cover=cover_path,
            assets=zhihu_assets,
        )
        if existing:
            return _fail_res(
                "draft_attempt",
                str(existing.get("reason") or existing.get("status")),
                {"attempt": existing},
                gate=gate_dict,
            )
        return None

    # Precheck before any Playwright: when the cover already exists the full
    # attempt identity is known without rendering anything.
    prechecked = False
    if execute and cover_path.is_file():
        blocked = _attempt_precheck()
        if blocked is not None:
            return blocked
        prechecked = True

    if regen_cover:
        _render_cover_png(brief, project_dir, cover_path, mode=image_mode)

    cover_ok, cover_detail = _verify_cover(cover_path)
    if not cover_ok:
        return _fail_res("cover_check", cover_detail, gate=gate_dict)

    assets_changed = bool(regen_cover or regen_images or cover)
    if assets_changed:
        actual_cover_ref = delivery_runner.effective_cover_ref(project_dir, cover_path)
        preflight = delivery_runner.revalidate_after_asset_change(
            project_dir,
            PLATFORM,
            brief,
            require_upstream=require_upstream_review,
            cover_ref=actual_cover_ref,
        )
        brief = preflight.brief
        brief_validation = preflight.validation
        upstream = preflight.upstream
        upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")
        brief_warnings = list(brief_validation.warnings)
        image_evidence = preflight.image_evidence
        gate = delivery_runner.authorize_delivery(
            PLATFORM,
            blockers=[*list(lint.errors), *list(upstream.get("blockers") or [])],
            publish_authorized_claim=bool(brief.get("publish_authorized")),
            mode="draft",
        )
        gate_dict = gate.to_dict()
    else:
        image_evidence = delivery_runner.check_regen_image_review(
            project_dir, brief, regenerated=False, preflight=preflight,
        )
    if not image_evidence.get("ok"):
        image_blockers = list(image_evidence.get("blockers") or ["IMAGE_VISUAL_REVIEW_REQUIRED"])
        image_gate = delivery_runner.authorize_delivery(
            PLATFORM,
            blockers=image_blockers,
            publish_authorized_claim=bool(brief.get("publish_authorized")),
            mode="draft",
        )
        return _fail_res(
            "image_review",
            "; ".join(image_blockers),
            {"image_evidence": image_evidence, "blockers": image_blockers},
            gate=image_gate.to_dict(),
            img_ev=image_evidence,
        )
    if assets_changed and not upstream.get("ok"):
        return _fail_res(
            "upstream_review",
            "; ".join(upstream.get("blockers") or ["UPSTREAM_REVIEW_BLOCKED"]),
            {"blockers": list(upstream.get("blockers") or []), "upstream": upstream},
            gate=gate_dict,
            img_ev=image_evidence,
        )

    if execute and not prechecked:
        blocked = _attempt_precheck()
        if blocked is not None:
            return blocked

    preview_html = render_zhihu_preview_html(
        brief=brief,
        md_text=md_text,
        cover_uri=cover_path.resolve().as_uri(),
        project_dir=project_dir,
    )
    preview_html_path = project_dir / "preview-zhihu.html"
    preview_html_path.write_text(preview_html, encoding="utf-8")

    preview_png_path: Path | None = None
    if render_preview_png or execute:
        png_target = project_dir / "preview-zhihu-desktop.png"
        if session is not None and session.get("context") is not None:
            page = session["context"].new_page()
            try:
                page.set_viewport_size({"width": 980, "height": 1200})
                page.goto(preview_html_path.resolve().as_uri(), wait_until="load")
                page.screenshot(path=str(png_target), full_page=True)
            finally:
                page.close()
        else:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                browser = _launch_playwright_browser(pw)
                try:
                    page = browser.new_page(viewport={"width": 980, "height": 1200})
                    page.goto(preview_html_path.resolve().as_uri(), wait_until="load")
                    page.screenshot(path=str(png_target), full_page=True)
                finally:
                    browser.close()
        preview_png_path = png_target

    if not execute:
        return delivery_runner.write_success_receipt(
            PLATFORM,
            project_dir,
            schema=SCHEMA,
            status="DRY_RUN_READY",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings + list(lint.warnings),
            preflight=preflight,
            image_evidence=image_evidence,
            emit=emit,
            extra={
                "title": title,
                "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                "cover_size": cover_detail,
                "zhihu_md_path": graphic_brief.relative_ref(zhihu_md_path, project_dir),
                "zhihu_html_path": graphic_brief.relative_ref(zhihu_html_path, project_dir),
                "preview_html": graphic_brief.relative_ref(preview_html_path, project_dir),
                "preview_png": graphic_brief.relative_ref(preview_png_path, project_dir),
                "schema_state": brief_validation.schema_state,
                "stats": lint.stats,
                "copy_style": preflight.copy_style_audit,
            },
        )

    import contextlib

    def _run_with_session(active_session: dict[str, Any]) -> delivery_runner.DeliveryResult:
        if upstream.get("required"):
            from contentops.platforms.wcs_bridge import require_delivery_account

            require_delivery_account(active_session, PLATFORM, account_slug)
        upload_html_path = zhihu_html_path
        if zhihu_assets:
            up = preupload_images(
                zhihu_assets,
                platform=PLATFORM,
                token=active_session["token"],
                retries=3,
                expected_host_substrings=("zhimg.com",),
            )
            if not up.get("ok"):
                return _fail_res(
                    "image_preupload",
                    "知乎正文图片预上传失败；已阻止推送避免裂图",
                    {"upload": up},
                    gate=gate_dict,
                )
            uploaded_html = zhihu_html
            substitutions = []
            for abs_path_str, cdn_url in up["uploads"].items():
                posix_src = Path(abs_path_str).as_posix()
                for source in (posix_src, abs_path_str):
                    substitutions.append((f'src="{source}"', f'src="{cdn_url}"'))
                    uploaded_html = uploaded_html.replace(*substitutions[-1])
            upload_html_path = project_dir / "article.zhihu.upload.html"
            upload_html_path.write_text(uploaded_html, encoding="utf-8")
            delivery_gate.register_transport_file(PLATFORM, zhihu_html_path, upload_html_path, substitutions)

        def _send_zhihu() -> dict[str, Any]:
            return run_cli(
                [
                    "sync",
                    str(upload_html_path.resolve()),
                    "-p",
                    "zhihu",
                    "--title",
                    title,
                    "--cover",
                    str(cover_path.resolve()),
                ],
                timeout_ms=90_000,
                token=active_session["token"],
            )

        submitted = draft_attempts.submit_platform_draft_once(
            platform=PLATFORM,
            account=account_slug,
            article=zhihu_html_path,
            title=title,
            cover=cover_path,
            assets=zhihu_assets,
            send=_send_zhihu,
        )
        if isinstance(submitted, dict) and "attempt_id" in submitted:
            return _fail_res(
                "draft_attempt",
                str(submitted.get("reason") or submitted.get("status")),
                {"attempt": submitted},
                gate=gate_dict,
            )
        cli_out = submitted
        parsed = parse_sync_result(cli_out["stdout"])
        if not cli_out["bridge_connected"]:
            return _fail_res("bridge_connect", "Wechatsync 扩展未连接", {"cli": cli_out}, gate=gate_dict)
        if cli_out["returncode"] != 0 or not parsed["ok"] or not parsed["url"]:
            return _fail_res(
                "sync_push",
                parsed["reason"] or "wechatsync:zhihu 推送草稿失败",
                {"parsed": parsed, "stdout": cli_out["stdout"][-2000:], "stderr": cli_out["stderr"][-1000:]},
                gate=gate_dict,
            )

        readback_png = project_dir / "zhihu-draft-readback.png"
        readback = _readback_zhihu_draft(
            active_session["context"],
            parsed["url"],
            readback_png,
            cover_path=cover_path,
        )
        return _finish(parsed, readback)

    def _finish(parsed: dict[str, Any], readback: dict[str, Any]) -> delivery_runner.DeliveryResult:
        readback_check = _verify_zhihu_readback(
            readback, title, expected_tables=expected_tables, expected_images=len(zhihu_assets)
        )
        if not readback_check["ok"]:
            return _fail_res(
                "readback_verify",
                "知乎草稿回读校验未通过（标题/正文/图片/表格）",
                {"draft_url": parsed["url"], "readback": readback, "readback_check": readback_check},
                gate=gate_dict,
            )

        return delivery_runner.write_success_receipt(
            PLATFORM,
            project_dir,
            schema=SCHEMA,
            status="DRAFT_VERIFIED",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings + list(lint.warnings),
            preflight=preflight,
            image_evidence=image_evidence,
            emit=emit,
            extra={
                "reviewed_semantic_sha256": graphic_brief.reviewed_semantic_sha256(upstream),
                "content_id": brief.get("content_id"),
                "title": title,
                "draft_url": parsed["url"],
                "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                "cover_size": cover_detail,
                "zhihu_md_path": graphic_brief.relative_ref(zhihu_md_path, project_dir),
                "zhihu_html_path": graphic_brief.relative_ref(zhihu_html_path, project_dir),
                "preview_html": graphic_brief.relative_ref(preview_html_path, project_dir),
                "preview_png": graphic_brief.relative_ref(preview_png_path, project_dir),
                "readback": {**readback, "ok": bool(readback_check.get("ok")),
                             "screenshot": graphic_brief.relative_ref(readback.get("screenshot"), project_dir)},
                "readback_check": readback_check,
                "schema_state": brief_validation.schema_state,
                "stats": lint.stats,
            },
        )

    try:
        if session is not None:
            with contextlib.nullcontext(session) as active_session:
                return _run_with_session(active_session)
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            profile_dir = account_profiles.wechatsync_profile_dir(account_slug) if account_slug else None
            with bridge_session(
                pw, open_url="https://zhuanlan.zhihu.com/write", profile_dir=profile_dir
            ) as active_session:
                return _run_with_session(active_session)
    except BridgeError as exc:
        return _fail_res("bridge_boot", str(exc), gate=gate_dict)


def run_delivery(request: delivery_runner.DeliveryRequest) -> delivery_runner.DeliveryResult:
    return _deliver(
        project_dir=request.project_dir,
        require_upstream_review=request.require_upstream_review,
        execute=request.execute,
        session=request.session,
        emit=request.emit,
    )


def main(argv: list[str] | None = None, *, session: dict[str, Any] | None = None) -> int:
    console_io.configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="Project directory containing brief.json & article.md")
    parser.add_argument("--cover", default="", help="Override 16:9 cover path (defaults to brief.cover, then assets/cover-16x9.png, then assets/cover-169.png)")
    parser.add_argument("--regen-cover", action="store_true", help="Regenerate 1600x900 cover via unified image_router (codex -> minimax -> html)")
    parser.add_argument("--regen-images", action="store_true", help="Regenerate inline Markdown images via unified image_router")
    parser.add_argument("--image-mode", choices=("auto", "pure-ai", "html"), default="auto",
                        help="Image generation mode for image_router")
    parser.add_argument("--render-preview-png", action="store_true", help="Capture 690px desktop preview PNG")
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Require approved pre-copy research + delivery copy review")
    parser.add_argument("--execute", action="store_true", help="Push draft via wechatsync:zhihu and verify readback")
    args = parser.parse_args(argv)

    if args.execute:
        if delivery_gate.refuse_unreviewed_execute(
                PLATFORM, args.project, regenerate=args.regen_cover or args.regen_images):
            return 2

    if (args.regen_cover or args.regen_images) and not args.execute:
        parser.error("image generation is not allowed in preview mode; use scripts/graphic_image.py generate")

    return _deliver(
        project_dir=Path(args.project),
        cover=args.cover,
        regen_cover=args.regen_cover,
        regen_images=args.regen_images,
        image_mode=args.image_mode,
        render_preview_png=args.render_preview_png,
        require_upstream_review=args.require_upstream_review,
        execute=args.execute,
        session=session,
        emit=True,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
