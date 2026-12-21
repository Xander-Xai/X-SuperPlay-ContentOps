#!/usr/bin/env python3
"""Single unified end-to-end Zhihu Column (专栏) delivery pipeline for ``1024``.

Runs the complete fail-closed chain from a reviewed project directory:
  brief.json + article.md -> zhihu lint & de-AI gate -> 16:9 safe-zone cover
  -> article.zhihu.md + 690px preview HTML/PNG -> wechatsync:zhihu draft push
  -> Playwright draft readback + screenshot verification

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
from contentops.platforms import delivery_gate, draft_attempts  # noqa: E402
from contentops.platforms.wcs_bridge import (  # noqa: E402
    BridgeError,
    _resolve_chromium_executable,
    bridge_session,
    parse_sync_result,
    run_cli,
)

SCHEMA = "contentops.zhihu-deliver/v1"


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


def _fail(stage: str, reason: str, project_dir: Path, extra: dict[str, Any] | None = None) -> int:
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "status": "BLOCKED",
        "generated_at": _now(),
        "failed_stage": stage,
        "reason": reason,
        **(extra or {}),
    }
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
        kicker=str(brief.get("cover_kicker") or brief.get("pillar") or "AI 工程实测 · 1024"),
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
    parser.add_argument("--execute", action="store_true", help="Push draft via wechatsync:zhihu and verify readback")
    args = parser.parse_args(argv)

    project_dir = Path(args.project).expanduser().resolve()
    brief_path = project_dir / "brief.json"
    md_path = project_dir / "article.md"
    if not brief_path.is_file():
        return _fail("brief_check", f"缺少 brief.json: {brief_path}", project_dir)
    if not md_path.is_file():
        return _fail("markdown_check", f"缺少 article.md: {md_path}", project_dir)

    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    md_text = md_path.read_text(encoding="utf-8")

    lint = lint_zhihu_article(brief, md_text, project_dir=project_dir)
    if not lint.ok:
        return _fail(
            "lint_gate",
            "; ".join(lint.errors),
            project_dir,
            {"warnings": lint.warnings, "stats": lint.stats},
        )

    if args.execute:
        gate = delivery_gate.authorize_delivery(
            "zhihu",
            blockers=list(lint.errors),
            publish_authorized_claim=False,
            mode="draft",
        )
        if not gate.allowed:
            return _fail("delivery_gate", "; ".join(gate.reasons), project_dir, {"gate": gate.to_dict()})

    cover_path = Path(args.cover).expanduser().resolve() if args.cover else (project_dir / "assets" / "cover-169.png")
    if args.regen_cover or (not args.cover and not cover_path.is_file()):
        _render_cover_png(brief, project_dir, cover_path)

    cover_ok, cover_detail = _verify_cover(cover_path)
    if not cover_ok:
        return _fail("cover_check", cover_detail, project_dir)

    title = str(brief["title"]).strip()
    zhihu_md = normalize_zhihu_markdown(md_text, title=title, project_dir=project_dir)
    zhihu_md_path = project_dir / "article.zhihu.md"
    zhihu_md_path.write_text(zhihu_md, encoding="utf-8")

    preview_html = render_zhihu_preview_html(
        brief=brief,
        md_text=md_text,
        cover_uri=cover_path.resolve().as_uri(),
        project_dir=project_dir,
    )
    preview_html_path = project_dir / "preview-zhihu.html"
    preview_html_path.write_text(preview_html, encoding="utf-8")

    zhihu_assets = []
    for _alt, ref in extract_markdown_images(zhihu_md):
        if ref.startswith(("http://", "https://", "data:")):
            continue
        asset = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        zhihu_assets.append(asset.resolve())

    if args.execute:
        existing = draft_attempts.existing_attempt_outcome(
            platform="zhihu",
            account=str(brief.get("account_slug") or "x-superplay-1024"),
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
            )

    preview_png_path: str | None = None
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
        preview_png_path = str(png_target)

    if not args.execute:
        receipt = {
            "schema": SCHEMA,
            "status": "DRY_RUN_READY",
            "generated_at": _now(),
            "account_slug": str(brief.get("account_slug") or "x-superplay-1024"),
            "title": title,
            "cover_path": str(cover_path),
            "cover_size": cover_detail,
            "zhihu_md_path": str(zhihu_md_path),
            "preview_html": str(preview_html_path),
            "preview_png": preview_png_path,
            "warnings": lint.warnings,
            "stats": lint.stats,
        }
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
                    platform="zhihu",
                    account=str(brief.get("account_slug") or "x-superplay-1024"),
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
                    )
                cli_out = submitted
                parsed = parse_sync_result(cli_out["stdout"])
                if not cli_out["bridge_connected"]:
                    return _fail("bridge_connect", "Wechatsync 扩展未连接", project_dir, {"cli": cli_out})
                if cli_out["returncode"] != 0 or not parsed["ok"] or not parsed["url"]:
                    return _fail(
                        "sync_push",
                        parsed["reason"] or "wechatsync:zhihu 推送草稿失败",
                        project_dir,
                        {"parsed": parsed, "stdout": cli_out["stdout"][-2000:], "stderr": cli_out["stderr"][-1000:]},
                    )

                readback_png = project_dir / "zhihu-draft-readback.png"
                readback = _readback_zhihu_draft(session["context"], parsed["url"], readback_png)
    except BridgeError as exc:
        return _fail("bridge_boot", str(exc), project_dir)

    if readback.get("broken_imgs"):
        return _fail("readback_images", f"知乎草稿存在裂图: {readback['broken_imgs']}", project_dir, {"readback": readback})

    receipt = {
        "schema": SCHEMA,
        "status": "DRAFT_VERIFIED",
        "published": False,
        "generated_at": _now(),
        "account_slug": str(brief.get("account_slug") or "x-superplay-1024"),
        "title": title,
        "draft_url": parsed["url"],
        "cover_path": str(cover_path),
        "cover_size": cover_detail,
        "zhihu_md_path": str(zhihu_md_path),
        "preview_html": str(preview_html_path),
        "preview_png": preview_png_path,
        "readback": readback,
        "warnings": lint.warnings,
        "stats": lint.stats,
    }
    (project_dir / "zhihu-delivery-receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
