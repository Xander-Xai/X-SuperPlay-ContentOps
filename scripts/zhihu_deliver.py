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

from contentops.graphic.zhihu_theme import (  # noqa: E402
    extract_markdown_images,
    lint_zhihu_article,
    normalize_zhihu_markdown,
    render_zhihu_cover_html,
    render_zhihu_preview_html,
)
from contentops.platforms import delivery_gate, draft_attempts, graphic_brief  # noqa: E402
from contentops.platforms.wcs_bridge import (  # noqa: E402
    BridgeError,
    _resolve_chromium_executable,
    bridge_session,
    parse_sync_result,
    run_cli,
)

SCHEMA = "contentops.zhihu-deliver/v1"
PLATFORM = "zhihu"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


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
    payload = graphic_brief.receipt_envelope(
        PLATFORM,
        schema=SCHEMA,
        status="BLOCKED",
        account_slug=account_slug,
        gate=gate,
        upstream_gate=upstream_gate,
        failed_stage=stage,
        reason=reason,
        warnings=warnings,
        extra=extra,
    )
    payload = graphic_brief.sanitize_receipt(payload, project_dir)
    (project_dir / "zhihu-delivery-receipt.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 2


def _launch_playwright_browser(pw):
    exe_path = _resolve_chromium_executable()
    kwargs: dict[str, Any] = {}
    if exe_path:
        kwargs["executable_path"] = exe_path
    return pw.chromium.launch(**kwargs)


def _render_cover_png(brief: dict[str, Any], project_dir: Path, cover_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    art_uri = ""
    art_ref = str(brief.get("cover_art") or "").strip()
    if art_ref:
        art_file = Path(art_ref) if Path(art_ref).is_absolute() else (project_dir / art_ref)
        if art_file.is_file():
            art_uri = "data:image/png;base64," + base64.b64encode(art_file.read_bytes()).decode("ascii")

    cover_html = render_zhihu_cover_html(
        title=str(brief.get("cover_title") or brief.get("title") or ""),
        kicker=str(brief.get("cover_kicker") or brief.get("pillar") or "AI 工程实测"),
        subtitle=str(brief.get("cover_subtitle") or ""),
        account_slug=str(brief.get("account_slug") or "x-superplay-1024"),
        art_uri=art_uri,
    )
    cover_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = _launch_playwright_browser(pw)
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=1)
            page.set_content(cover_html, wait_until="load")
            page.screenshot(path=str(cover_path))
        finally:
            browser.close()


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


def _verify_zhihu_readback(readback: dict[str, Any], expected_title: str) -> dict[str, Any]:
    """Title, body length and broken-image verification for the Zhihu draft."""
    observed_title = str(readback.get("draft_title") or "").strip()
    if not observed_title:
        observed_title = str(readback.get("page_title") or "").strip()
    body_chars = int(readback.get("body_chars") or 0)
    broken = list(readback.get("broken_imgs") or [])
    title_ok = bool(observed_title) and bool(
        expected_title[:12] in observed_title or observed_title[:12] in expected_title
    )
    body_ok = body_chars >= 200
    images_ok = not broken
    return {
        "ok": bool(title_ok and body_ok and images_ok),
        "title_ok": title_ok,
        "body_ok": body_ok,
        "images_ok": images_ok,
        "observed_title": observed_title,
        "body_chars": body_chars,
        "broken_imgs": broken,
    }


def _readback_zhihu_draft(context, draft_url: str, screenshot_path: Path) -> dict[str, Any]:
    """Open the created Zhihu draft URL in the authenticated browser and verify."""
    page = context.new_page()
    try:
        page.goto(draft_url, wait_until="domcontentloaded", timeout=35_000)
        page.wait_for_timeout(3000)
        # Scroll through the draft so lazy-loaded zhimg.com images decode before checking.
        page.evaluate(
            """async () => {
              const step = 600;
              for (let y = 0; y < document.body.scrollHeight; y += step) {
                window.scrollTo(0, y);
                await new Promise(r => setTimeout(r, 250));
              }
              window.scrollTo(0, 0);
            }"""
        )
        page.wait_for_timeout(1200)
        info = page.evaluate(
            """() => {
              const titleEl = document.querySelector('textarea[placeholder*="标题"], input[placeholder*="标题"], h1, .PostIndex-title');
              const titleText = titleEl ? (titleEl.value || titleEl.innerText || '').trim() : '';
              const editor = document.querySelector('.DraftEditor-root, .public-DraftEditor-content, .RichText, article');
              const bodyText = editor ? (editor.innerText || '').trim() : (document.body ? document.body.innerText.trim() : '');
              const imgs = [...document.querySelectorAll('img')].filter(img => {
                const src = img.getAttribute('src') || '';
                return src.includes('zhimg.com') || src.startsWith('blob:') || src.startsWith('data:');
              });
              const broken = imgs.filter(img => !img.complete || img.naturalWidth === 0).map(img => img.src);
              return {
                url: window.location.href,
                page_title: document.title,
                draft_title: titleText,
                body_chars: bodyText.length,
                zhimg_count: imgs.length,
                broken_imgs: broken,
              };
            }"""
        )
        page.screenshot(path=str(screenshot_path), full_page=False)
        info["screenshot"] = str(screenshot_path)
        return info
    finally:
        page.close()


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="Project directory containing brief.json & article.md")
    parser.add_argument("--cover", default="", help="Override 16:9 cover path (defaults to assets/cover-169.png)")
    parser.add_argument("--regen-cover", action="store_true", help="Render 1600x900 central-safe-zone cover")
    parser.add_argument("--render-preview-png", action="store_true", help="Capture 690px desktop preview PNG")
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Require approved pre-copy research + delivery copy review")
    parser.add_argument("--execute", action="store_true", help="Push draft via wechatsync:zhihu and verify readback")
    args = parser.parse_args(argv)

    project_dir = Path(args.project).expanduser().resolve()
    brief_path = project_dir / "brief.json"
    md_path = project_dir / "article.md"
    if not brief_path.is_file():
        return _fail("brief_check", f"缺少 brief.json: {brief_path}", project_dir)
    if not md_path.is_file():
        return _fail("markdown_check", f"缺少 article.md: {md_path}", project_dir)

    try:
        brief = graphic_brief.load_delivery_brief(project_dir, PLATFORM)
    except graphic_brief.BriefError as exc:
        return _fail("brief_check", str(exc), project_dir)

    brief_validation = graphic_brief.validate_delivery_brief(brief, PLATFORM, project_dir)
    account_slug = brief_validation.account_slug or str(brief.get("account_slug") or "").strip()
    upstream = graphic_brief.upstream_review_state(
        project_dir, brief, require=args.require_upstream_review)
    upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")
    brief_warnings = list(brief_validation.warnings)

    if brief_validation.blockers:
        gate = delivery_gate.authorize_delivery(
            PLATFORM,
            blockers=list(brief_validation.blockers) + list(upstream.get("blockers") or []),
            publish_authorized_claim=bool(brief.get("publish_authorized")),
            mode="draft",
        )
        return _fail(
            "brief_check",
            "; ".join(brief_validation.blockers),
            project_dir,
            {"blockers": brief_validation.blockers,
             "schema_state": brief_validation.schema_state},
            account_slug=account_slug,
            gate=gate.to_dict(),
            upstream_gate=upstream_gate,
            warnings=brief_warnings,
        )
    if not upstream.get("ok"):
        gate = delivery_gate.authorize_delivery(
            PLATFORM,
            blockers=list(upstream.get("blockers") or []),
            publish_authorized_claim=bool(brief.get("publish_authorized")),
            mode="draft",
        )
        return _fail(
            "upstream_review",
            "; ".join(upstream.get("blockers") or ["UPSTREAM_REVIEW_BLOCKED"]),
            project_dir,
            {"blockers": list(upstream.get("blockers") or []), "upstream": upstream},
            account_slug=account_slug,
            gate=gate.to_dict(),
            upstream_gate="BLOCKED",
            warnings=brief_warnings,
        )

    md_text = md_path.read_text(encoding="utf-8")

    lint = lint_zhihu_article(brief, md_text, project_dir=project_dir)
    if not lint.ok:
        gate = delivery_gate.authorize_delivery(
            PLATFORM,
            blockers=list(lint.errors),
            publish_authorized_claim=bool(brief.get("publish_authorized")),
            mode="draft",
        )
        return _fail(
            "lint_gate",
            "; ".join(lint.errors),
            project_dir,
            {"warnings": lint.warnings, "stats": lint.stats, "gate": gate.to_dict()},
            account_slug=account_slug,
            gate=gate.to_dict(),
            upstream_gate=upstream_gate,
            warnings=brief_warnings + list(lint.warnings),
        )

    gate = delivery_gate.authorize_delivery(
        PLATFORM,
        blockers=list(lint.errors),
        publish_authorized_claim=bool(brief.get("publish_authorized")),
        mode="draft",
    )
    gate_dict = gate.to_dict()
    if not gate.allowed:
        return _fail(
            "delivery_gate",
            "; ".join(gate.reasons),
            project_dir,
            {"gate": gate_dict},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings,
        )

    title = str(brief["title"]).strip()
    zhihu_md = normalize_zhihu_markdown(md_text, title=title, project_dir=project_dir)
    zhihu_md_path = project_dir / "article.zhihu.md"
    zhihu_md_path.write_text(zhihu_md, encoding="utf-8")

    zhihu_assets = []
    for _alt, ref in extract_markdown_images(zhihu_md):
        if ref.startswith(("http://", "https://", "data:")):
            continue
        asset = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        zhihu_assets.append(asset.resolve())

    cover_path = Path(args.cover).expanduser().resolve() if args.cover else (project_dir / "assets" / "cover-169.png")

    def _attempt_precheck() -> int | None:
        if not args.execute:
            return None
        existing = draft_attempts.existing_attempt_outcome(
            platform=PLATFORM,
            account=account_slug,
            article=zhihu_md_path,
            title=title,
            cover=cover_path,
            assets=zhihu_assets,
        )
        if existing:
            return _fail(
                "draft_attempt",
                str(existing.get("reason") or existing.get("status")),
                project_dir,
                {"attempt": existing},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                warnings=brief_warnings,
            )
        return None

    # Precheck before any Playwright: when the cover already exists the full
    # attempt identity is known without rendering anything.
    prechecked = False
    if args.execute and cover_path.is_file():
        blocked = _attempt_precheck()
        if blocked is not None:
            return blocked
        prechecked = True

    if args.regen_cover or (not args.cover and not cover_path.is_file()):
        _render_cover_png(brief, project_dir, cover_path)

    cover_ok, cover_detail = _verify_cover(cover_path)
    if not cover_ok:
        return _fail(
            "cover_check",
            cover_detail,
            project_dir,
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings,
        )

    if args.execute and not prechecked:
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
    if args.render_preview_png or args.execute:
        from playwright.sync_api import sync_playwright

        png_target = project_dir / "preview-zhihu-desktop.png"
        with sync_playwright() as pw:
            browser = _launch_playwright_browser(pw)
            try:
                page = browser.new_page(viewport={"width": 980, "height": 1200})
                page.goto(preview_html_path.resolve().as_uri(), wait_until="load")
                page.screenshot(path=str(png_target), full_page=True)
            finally:
                browser.close()
        preview_png_path = png_target

    if not args.execute:
        from contentops.platforms import platform_audit

        receipt = graphic_brief.receipt_envelope(
            PLATFORM,
            schema=SCHEMA,
            status="DRY_RUN_READY",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings + list(lint.warnings),
            extra={
                "title": title,
                "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                "cover_size": cover_detail,
                "zhihu_md_path": graphic_brief.relative_ref(zhihu_md_path, project_dir),
                "preview_html": graphic_brief.relative_ref(preview_html_path, project_dir),
                "preview_png": graphic_brief.relative_ref(preview_png_path, project_dir),
                "schema_state": brief_validation.schema_state,
                "stats": lint.stats,
                "copy_style": platform_audit.audit_copy_style(md_text, account_slug=account_slug),
            },
        )
        receipt = graphic_brief.sanitize_receipt(receipt, project_dir)
        (project_dir / "zhihu-delivery-receipt.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
        return 0

    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as pw:
            with bridge_session(pw, open_url="https://zhuanlan.zhihu.com/write") as session:
                def _send_zhihu() -> dict[str, Any]:
                    return run_cli(
                        [
                            "sync",
                            str(zhihu_md_path.resolve()),
                            "-p",
                            "zhihu",
                            "--title",
                            title,
                            "--cover",
                            str(cover_path.resolve()),
                        ],
                        timeout_ms=90_000,
                        token=session["token"],
                    )

                submitted = draft_attempts.submit_platform_draft_once(
                    platform=PLATFORM,
                    account=account_slug,
                    article=zhihu_md_path,
                    title=title,
                    cover=cover_path,
                    assets=zhihu_assets,
                    send=_send_zhihu,
                )
                if isinstance(submitted, dict) and "attempt_id" in submitted:
                    return _fail(
                        "draft_attempt",
                        str(submitted.get("reason") or submitted.get("status")),
                        project_dir,
                        {"attempt": submitted},
                        account_slug=account_slug,
                        gate=gate_dict,
                        upstream_gate=upstream_gate,
                        warnings=brief_warnings,
                    )
                cli_out = submitted
                parsed = parse_sync_result(cli_out["stdout"])
                if not cli_out["bridge_connected"]:
                    return _fail(
                        "bridge_connect", "Wechatsync 扩展未连接", project_dir,
                        {"cli": cli_out},
                        account_slug=account_slug, gate=gate_dict,
                        upstream_gate=upstream_gate, warnings=brief_warnings,
                    )
                if cli_out["returncode"] != 0 or not parsed["ok"] or not parsed["url"]:
                    return _fail(
                        "sync_push",
                        parsed["reason"] or "wechatsync:zhihu 推送草稿失败",
                        project_dir,
                        {"parsed": parsed, "stdout": cli_out["stdout"][-2000:], "stderr": cli_out["stderr"][-1000:]},
                        account_slug=account_slug, gate=gate_dict,
                        upstream_gate=upstream_gate, warnings=brief_warnings,
                    )

                readback_png = project_dir / "zhihu-draft-readback.png"
                readback = _readback_zhihu_draft(session["context"], parsed["url"], readback_png)
    except BridgeError as exc:
        return _fail(
            "bridge_boot", str(exc), project_dir,
            account_slug=account_slug, gate=gate_dict,
            upstream_gate=upstream_gate, warnings=brief_warnings,
        )

    readback_check = _verify_zhihu_readback(readback, title)
    if not readback_check["ok"]:
        return _fail(
            "readback_verify",
            "知乎草稿回读校验未通过（标题/正文/图片）",
            project_dir,
            {"draft_url": parsed["url"], "readback": readback,
             "readback_check": readback_check},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings,
        )

    receipt = graphic_brief.receipt_envelope(
        PLATFORM,
        schema=SCHEMA,
        status="DRAFT_VERIFIED",
        account_slug=account_slug,
        gate=gate_dict,
        upstream_gate=upstream_gate,
        warnings=brief_warnings + list(lint.warnings),
        extra={
            "title": title,
            "draft_url": parsed["url"],
            "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
            "cover_size": cover_detail,
            "zhihu_md_path": graphic_brief.relative_ref(zhihu_md_path, project_dir),
            "preview_html": graphic_brief.relative_ref(preview_html_path, project_dir),
            "preview_png": graphic_brief.relative_ref(preview_png_path, project_dir),
            "readback": {**readback, "screenshot": graphic_brief.relative_ref(readback.get("screenshot"), project_dir)},
            "readback_check": readback_check,
            "schema_state": brief_validation.schema_state,
            "stats": lint.stats,
        },
    )
    receipt = graphic_brief.sanitize_receipt(receipt, project_dir)
    (project_dir / "zhihu-delivery-receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
