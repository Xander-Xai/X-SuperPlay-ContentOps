#!/usr/bin/env python3
"""Single unified end-to-end Toutiao (头条号 / 1024) draft delivery pipeline.

Absorbs:
  - Offline editorial & anti-AI-slop gates + raster image verification
  - Toutiao-native clean HTML rendering & mobile preview screenshot
  - delivery_gate authorization (draft-only, never publishes)
  - Wechatsync single-process browser bridge + pre-flight auth probe
  - Live Toutiao backend draft readback verification & screenshot receipt

Usage:
    python scripts/toutiao_deliver.py --project projects/<slug>
    python scripts/toutiao_deliver.py --project projects/<slug> --execute
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.graphic.toutiao_theme import (  # noqa: E402
    audit_toutiao_article,
    render_markdown_to_toutiao_html,
    render_toutiao_preview_html,
)
from contentops.platforms import delivery_gate, draft_attempts  # noqa: E402
from contentops.platforms.wcs_bridge import (  # noqa: E402
    _resolve_chromium_executable,
    bridge_session,
    parse_sync_result,
    run_cli,
)

SCHEMA = "contentops.toutiao-deliver/v1"
TOUTIAO_PUBLISH_URL = "https://mp.toutiao.com/profile_v4/graphic/publish"
TOUTIAO_MEDIA_INFO_URL = "https://mp.toutiao.com/mp/agw/media/get_media_info"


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


def _write_receipt(project_dir: Path, payload: dict[str, Any]) -> None:
    (project_dir / "toutiao-delivery-receipt.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _fail(stage: str, reason: str, project_dir: Path, extra: dict[str, Any] | None = None) -> int:
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "generated_at": _now(),
        "status": "BLOCKED",
        "published": False,
        "failed_stage": stage,
        "reason": reason,
        **(extra or {}),
    }
    _write_receipt(project_dir, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 2


def _ensure_pw_env() -> None:
    if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        default_pw = Path.home() / "AppData" / "Local" / "ms-playwright"
        if default_pw.is_dir():
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(default_pw)


def _render_preview_png(preview_html_path: Path, preview_png_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    _ensure_pw_env()
    exe_path = _resolve_chromium_executable()
    launch_kwargs: dict[str, Any] = {"headless": True}
    if exe_path:
        launch_kwargs["executable_path"] = exe_path
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**launch_kwargs)
        try:
            page = browser.new_page(viewport={"width": 760, "height": 1200}, device_scale_factor=1)
            page.goto(preview_html_path.resolve().as_uri(), wait_until="load", timeout=30_000)
            page.wait_for_timeout(400)
            page.screenshot(path=str(preview_png_path), full_page=True)
        finally:
            browser.close()


def _upload_image_to_toutiao(page, image_path: Path) -> str:
    """Upload a local PNG/JPEG directly in the mp.toutiao.com page context."""
    raw = image_path.read_bytes()
    mime = "image/jpeg" if image_path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    b64 = base64.b64encode(raw).decode("ascii")
    res = page.evaluate(
        """async ({b64, mime, filename}) => {
            const csrfResp = await fetch('https://mp.toutiao.com/ttwid/check/', {
                method: 'HEAD', credentials: 'include',
                headers: {'x-secsdk-csrf-request': '1', 'x-secsdk-csrf-version': '1.2.22'}
            });
            const csrf = csrfResp.headers.get('x-ware-csrf-token') || '';
            const bin = atob(b64);
            const arr = new Uint8Array(bin.length);
            for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
            const fd = new FormData();
            fd.append('image', new Blob([arr], {type: mime}), filename);
            const up = await fetch('https://mp.toutiao.com/spice/image?upload_source=20020002&aid=1231&device_platform=web', {
                method: 'POST', credentials: 'include',
                headers: csrf ? {'x-secsdk-csrf-token': csrf} : {},
                body: fd
            });
            return await up.json();
        }""",
        {"b64": b64, "mime": mime, "filename": image_path.name},
    )
    data = res.get("data") or {}
    url = str(data.get("image_url") or "").strip()
    if res.get("code") != 0 or not url:
        raise RuntimeError(f"头条图片上传失败 ({image_path.name}): {res.get('message') or res}")
    return url


def _probe_toutiao_auth(context) -> dict[str, Any]:
    page = context.pages[0] if context.pages else context.new_page()
    page.wait_for_timeout(1500)
    res = page.evaluate(
        f"""async () => {{
            try {{
                const r = await fetch({json.dumps(TOUTIAO_MEDIA_INFO_URL)}, {{credentials: 'include'}});
                return await r.json();
            }} catch (e) {{
                return {{err_no: -1, message: String(e)}};
            }}
        }}"""
    )
    data = res.get("data") or {}
    user = data.get("user") or {}
    media = data.get("media") or {}
    logged_in = bool(res.get("err_no") == 0 and user.get("id"))
    return {
        "logged_in": logged_in,
        "err_no": res.get("err_no"),
        "message": res.get("message"),
        "user_id": str(user.get("id_str") or user.get("id") or ""),
        "screen_name": str(user.get("screen_name") or media.get("display_name") or ""),
        "media_status": str(media.get("media_status_str") or ""),
        "claim_origin_permission": bool(media.get("claim_origin_permission")),
    }


def _attach_single_cover(page, cover_path: Path) -> bool:
    """Ensure the draft has a 16:9 single cover attached and auto-saved."""
    existing = page.evaluate(
        "() => [...document.querySelectorAll('.article-cover img')].some(i => Number(i.naturalWidth || 0) > 0)"
    )
    if existing:
        return True
    single_radio = page.locator("label.byte-radio:has-text('单图')").first
    if single_radio.count() == 0:
        return False
    single_radio.scroll_into_view_if_needed()
    single_radio.click()
    page.wait_for_timeout(600)
    add_btn = page.locator(".article-cover-add").first
    if add_btn.count() == 0:
        return False
    add_btn.click()
    page.wait_for_timeout(1200)
    drawer = page.locator(".byte-drawer").last
    upload_tab = drawer.locator("text=上传图片").first
    if upload_tab.count() > 0:
        upload_tab.click()
        page.wait_for_timeout(600)
    file_input = drawer.locator("input[type='file']").first
    if file_input.count() == 0:
        return False
    file_input.set_input_files(str(cover_path))
    page.wait_for_timeout(3500)
    confirm = drawer.locator("button:has-text('确定')").last
    if confirm.count() > 0:
        confirm.click()
        page.wait_for_timeout(4500)
    return bool(
        page.evaluate(
            "() => [...document.querySelectorAll('.article-cover img')].some(i => Number(i.naturalWidth || 0) > 0)"
        )
    )


def _verify_draft_readback(
    context,
    draft_url: str,
    expected_title: str,
    expected_inline_count: int,
    cover_path: Path,
    screenshot_path: Path,
) -> dict[str, Any]:
    page = context.new_page()
    try:
        page.goto(draft_url, wait_until="domcontentloaded", timeout=35_000)
        page.wait_for_timeout(4500)
        cover_attached = _attach_single_cover(page, cover_path)

        # Scroll through editor so lazy-loaded images decode before evaluation
        page.evaluate(
            """async () => {
                const imgs = [...document.querySelectorAll('.ProseMirror img, .article-cover img')];
                for (const img of imgs) {
                    img.scrollIntoView({behavior: 'instant', block: 'center'});
                    await new Promise(r => setTimeout(r, 250));
                }
                window.scrollTo(0, 0);
            }"""
        )
        deadline = time.time() + 8.0
        while time.time() < deadline:
            ready = page.evaluate(
                """() => {
                    const imgs = [...document.querySelectorAll('.ProseMirror img')];
                    return imgs.every(img => img.complete && Number(img.naturalWidth || 0) > 0);
                }"""
            )
            if ready:
                break
            page.wait_for_timeout(400)

        snapshot = page.evaluate(
            """() => {
                const titleEl = document.querySelector('textarea[placeholder*="标题"], input[placeholder*="标题"], .article-title textarea, .publish-editor-title textarea');
                const titleVal = titleEl ? (titleEl.value || titleEl.innerText || '').trim() : '';
                const editor = document.querySelector('.ProseMirror, [contenteditable="true"]');
                const editorText = editor ? (editor.innerText || '').trim() : '';
                const pCount = editor ? editor.querySelectorAll('p, h2, h3, li, blockquote').length : 0;
                const seen = new Set();
                const imgs = [];
                if (editor) {
                    for (const img of editor.querySelectorAll('img')) {
                        const src = img.getAttribute('src') || '';
                        const base = src.split('?')[0];
                        if (seen.has(base)) continue;
                        seen.add(base);
                        imgs.push({
                            src,
                            complete: Boolean(img.complete),
                            naturalWidth: Number(img.naturalWidth || 0),
                        });
                    }
                }
                const coverImgs = [...document.querySelectorAll('.article-cover img')].map(img => ({
                    src: img.getAttribute('src') || '',
                    naturalWidth: Number(img.naturalWidth || 0),
                }));
                return {
                    url: location.href,
                    title: titleVal,
                    editor_chars: editorText.length,
                    block_count: pCount,
                    images: imgs,
                    cover_images: coverImgs,
                };
            }"""
        )
        page.screenshot(path=str(screenshot_path), full_page=True)
    finally:
        page.close()

    imgs = snapshot.get("images") or []
    broken_imgs = [
        im for im in imgs
        if (not im.get("complete")) or int(im.get("naturalWidth") or 0) <= 0 or str(im.get("src", "")).startswith("file://")
    ]
    cover_imgs = snapshot.get("cover_images") or []
    cover_ok = bool(cover_attached) and any(int(c.get("naturalWidth") or 0) > 0 for c in cover_imgs)
    title_observed = str(snapshot.get("title") or "")
    title_ok = bool(title_observed) and (
        expected_title[:10] in title_observed or title_observed[:10] in expected_title
    )
    body_ok = int(snapshot.get("editor_chars") or 0) >= 200 and int(snapshot.get("block_count") or 0) >= 3
    imgs_ok = len(imgs) >= min(1, expected_inline_count) and len(broken_imgs) == 0
    return {
        "ok": bool(title_ok and body_ok and imgs_ok and cover_ok),
        "title_ok": title_ok,
        "body_ok": body_ok,
        "imgs_ok": imgs_ok,
        "cover_ok": cover_ok,
        "observed_title": title_observed,
        "editor_chars": snapshot.get("editor_chars"),
        "block_count": snapshot.get("block_count"),
        "uploaded_image_count": len(imgs),
        "cover_images": cover_imgs,
        "broken_images": broken_imgs,
        "screenshot": str(screenshot_path),
    }


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="Project directory containing brief.json & article.md")
    parser.add_argument("--cover", default="", help="16:9 cover image path (defaults to assets/cover-16x9.png)")
    parser.add_argument("--timeout", type=int, default=60000, help="Wechatsync CLI timeout (ms)")
    parser.add_argument("--login-hold", type=int, default=0, help="Seconds to wait for manual login if not authenticated")
    parser.add_argument("--skip-preview-png", action="store_true", help="Skip Playwright local preview screenshot")
    parser.add_argument("--execute", action="store_true", help="Push draft to Toutiao & run live readback verification")
    args = parser.parse_args(argv)

    project_dir = Path(args.project).expanduser().resolve()
    brief_path = project_dir / "brief.json"
    md_path = project_dir / "article.md"
    if not brief_path.is_file():
        return _fail("brief_check", f"缺少 brief.json: {brief_path}", project_dir)
    if not md_path.is_file():
        return _fail("markdown_check", f"缺少 article.md: {md_path}", project_dir)

    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    title = str(brief.get("title") or "").strip()
    digest = str(brief.get("digest") or "").strip()
    account_slug = str(brief.get("account_slug") or "x-superplay-1024").strip()
    account_name = str(brief.get("account_name") or "X超玩·1024").strip()
    tags = brief.get("tags") if isinstance(brief.get("tags"), list) else []

    cover_path = Path(args.cover).expanduser().resolve() if args.cover else (project_dir / "assets" / "cover-16x9.png")
    md_text = md_path.read_text(encoding="utf-8")
    html_text = render_markdown_to_toutiao_html(md_text)
    html_path = project_dir / "article.html"
    html_path.write_text(html_text, encoding="utf-8")

    audit = audit_toutiao_article(
        title=title,
        md_text=md_text,
        html_text=html_text,
        project_dir=project_dir,
        cover_path=cover_path,
        digest=digest,
        tags=[str(t) for t in tags],
    )
    if not audit["ok"]:
        return _fail("editorial_audit", "未通过今日头条内容与视觉硬门禁", project_dir, {"audit": audit})

    try:
        cover_rel = os.path.relpath(cover_path, project_dir).replace("\\", "/")
    except ValueError:
        cover_rel = cover_path.as_uri()

    preview_html = render_toutiao_preview_html(
        title=title,
        digest=audit["digest"],
        tags=audit["tags"],
        account_name=account_name,
        cover_rel_src=cover_rel,
        article_html=html_text,
    )
    preview_path = project_dir / "preview.html"
    preview_path.write_text(preview_html, encoding="utf-8")
    preview_png = project_dir / "preview.png"

    if not args.execute:
        if not args.skip_preview_png:
            _render_preview_png(preview_path, preview_png)
        payload = {
            "schema": SCHEMA,
            "generated_at": _now(),
            "status": "DRY_RUN_READY",
            "published": False,
            "account_slug": account_slug,
            "title": title,
            "digest": audit["digest"],
            "tags": audit["tags"],
            "html_path": str(html_path),
            "preview_html": str(preview_path),
            "preview_png": str(preview_png) if preview_png.is_file() else "",
            "cover_path": str(cover_path),
            "audit": audit,
        }
        _write_receipt(project_dir, payload)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    gate = delivery_gate.authorize_delivery(
        "toutiao",
        blockers=audit["blockers"],
        publish_authorized_claim=False,
        mode="draft",
    )
    if not gate.allowed:
        return _fail("delivery_gate", "; ".join(gate.reasons), project_dir, {"gate": gate.to_dict()})

    inline_assets = []
    for item in audit["inline_images"]:
        ref = str(item["ref"])
        img_file = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        inline_assets.append(img_file.resolve())

    existing = draft_attempts.existing_attempt_outcome(
        platform="toutiao",
        account=account_slug,
        article=html_path,
        title=title,
        cover=cover_path,
        assets=inline_assets,
    )
    if existing:
        return _fail(
            "draft_attempt",
            str(existing.get("reason") or existing.get("status")),
            project_dir,
            {"attempt": existing},
        )

    from playwright.sync_api import sync_playwright

    _ensure_pw_env()
    with sync_playwright() as pw:
        with bridge_session(pw, open_url=TOUTIAO_PUBLISH_URL) as session:
            auth = _probe_toutiao_auth(session["context"])
            if not auth["logged_in"] and args.login_hold > 0:
                print(f"AUTH_WAIT {args.login_hold}s — 请在打开的浏览器中扫码登录头条号", flush=True)
                time.sleep(args.login_hold)
                auth = _probe_toutiao_auth(session["context"])
            if not auth["logged_in"]:
                return _fail("auth_probe", "头条号未登录或会话失效", project_dir, {"auth": auth})

            if not args.skip_preview_png:
                p_prev = session["context"].new_page()
                try:
                    p_prev.set_viewport_size({"width": 760, "height": 1200})
                    p_prev.goto(preview_path.resolve().as_uri(), wait_until="load", timeout=30_000)
                    p_prev.wait_for_timeout(300)
                    p_prev.screenshot(path=str(preview_png), full_page=True)
                finally:
                    p_prev.close()

            page = session["context"].pages[0]

            def _send_toutiao() -> dict[str, Any]:
                toutiao_html = html_text
                for item in audit["inline_images"]:
                    ref = str(item["ref"])
                    img_file = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
                    cdn_url = _upload_image_to_toutiao(page, img_file)
                    toutiao_html = toutiao_html.replace(f'src="{ref}"', f'src="{cdn_url}"')
                toutiao_html_path = project_dir / "article.toutiao.html"
                toutiao_html_path.write_text(toutiao_html, encoding="utf-8")
                argv_cli = [
                    "sync",
                    str(toutiao_html_path.resolve()),
                    "-p",
                    "toutiao",
                    "--title",
                    title,
                    "--cover",
                    str(cover_path.resolve()),
                ]
                return run_cli(argv_cli, timeout_ms=args.timeout, token=session["token"])

            submitted = draft_attempts.submit_platform_draft_once(
                platform="toutiao",
                account=account_slug,
                article=html_path,
                title=title,
                cover=cover_path,
                assets=inline_assets,
                send=_send_toutiao,
            )
            if isinstance(submitted, dict) and "attempt_id" in submitted:
                return _fail(
                    "draft_attempt",
                    str(submitted.get("reason") or submitted.get("status")),
                    project_dir,
                    {"auth": auth, "attempt": submitted},
                )
            out = submitted
            parsed = parse_sync_result(out["stdout"])
            if not (parsed["ok"] and parsed["url"]):
                return _fail(
                    "draft_push",
                    parsed.get("reason") or "Wechatsync 推送头条草稿失败",
                    project_dir,
                    {
                        "auth": auth,
                        "bridge_connected": out["bridge_connected"],
                        "stdout_tail": out["stdout"].strip().splitlines()[-10:],
                    },
                )

            readback_png = project_dir / "toutiao-draft-readback.png"
            readback = _verify_draft_readback(
                session["context"],
                parsed["url"],
                title,
                len(audit["inline_images"]),
                cover_path,
                readback_png,
            )
            if not readback["ok"]:
                return _fail(
                    "draft_readback",
                    "头条草稿写入后回读校验未通过",
                    project_dir,
                    {"auth": auth, "draft_url": parsed["url"], "readback": readback},
                )

    summary = {
        "schema": SCHEMA,
        "generated_at": _now(),
        "status": "DRAFT_VERIFIED",
        "published": False,
        "account_slug": account_slug,
        "auth": auth,
        "title": title,
        "digest": audit["digest"],
        "tags": audit["tags"],
        "draft_url": parsed["url"],
        "readback": readback,
        "html_path": str(html_path),
        "preview_png": str(preview_png) if preview_png.is_file() else "",
        "cover_path": str(cover_path),
        "audit": audit,
    }
    _write_receipt(project_dir, summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
