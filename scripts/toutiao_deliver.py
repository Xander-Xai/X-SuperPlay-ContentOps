#!/usr/bin/env python3
"""Single unified end-to-end Toutiao (头条号) draft delivery pipeline.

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

import console_io  # noqa: E402
from contentops.graphic import browser_runtime, image_router  # noqa: E402
from contentops.graphic.toutiao_theme import (  # noqa: E402
    audit_toutiao_article,
    render_markdown_to_toutiao_html,
    render_toutiao_preview_html,
)
from contentops.platforms import (  # noqa: E402
    account_profiles,
    delivery_gate,
    delivery_runner,
    draft_attempts,
    graphic_brief,
)
from contentops.platforms.wcs_bridge import (  # noqa: E402
    bridge_session,
    parse_sync_result,
    run_cli,
)

SCHEMA = "contentops.toutiao-deliver/v1"
PLATFORM = "toutiao"
TOUTIAO_PUBLISH_URL = "https://mp.toutiao.com/profile_v4/graphic/publish"
TOUTIAO_MEDIA_INFO_URL = "https://mp.toutiao.com/mp/agw/media/get_media_info"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _write_receipt(project_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    payload = graphic_brief.sanitize_receipt(payload, project_dir)
    graphic_brief.write_delivery_receipt(project_dir / "toutiao-delivery-receipt.json", payload)
    return payload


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


def _ensure_pw_env() -> None:
    if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        default_pw = Path.home() / "AppData" / "Local" / "ms-playwright"
        if default_pw.is_dir():
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(default_pw)


def _render_preview_png(preview_html_path: Path, preview_png_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    _ensure_pw_env()
    with sync_playwright() as pw:
        browser = browser_runtime.launch_chromium(pw, headless=True)
        try:
            page = browser.new_page(viewport={"width": 760, "height": 1200}, device_scale_factor=1)
            page.goto(preview_html_path.resolve().as_uri(), wait_until="load", timeout=30_000)
            page.wait_for_timeout(400)
            page.screenshot(path=str(preview_png_path), full_page=True)
        finally:
            browser.close()


def _upload_image_to_toutiao(page, image_path: Path) -> str:
    """Upload a local PNG/JPEG directly in the mp.toutiao.com page context."""
    delivery_gate.require_transport_file(PLATFORM, image_path, visual=True)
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
    delivery_gate.register_uploaded_url(PLATFORM, image_path, url)
    return url


def _probe_toutiao_auth(context, page=None) -> dict[str, Any]:
    page = page or (context.pages[0] if context.pages else context.new_page())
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


def _deliver(
    *,
    project_dir: Path,
    cover: str = "",
    regen_cover: bool = False,
    regen_images: bool = False,
    image_mode: str = "auto",
    timeout: int = 60000,
    login_hold: int = 0,
    skip_preview_png: bool = False,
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
    claim = bool(brief.get("publish_authorized"))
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

    title = str(brief.get("title") or "").strip()
    digest = str(brief.get("digest") or "").strip()
    from contentops.graphic.wechat_theme import THEMES
    account_name = str(brief.get("account_name") or THEMES[account_slug]["brand_name"]).strip()
    tags = brief.get("tags") if isinstance(brief.get("tags"), list) else []

    cover_path = Path(cover).expanduser().resolve() if cover else (project_dir / "assets" / "cover-16x9.png")
    html_text = render_markdown_to_toutiao_html(md_text)
    html_path = project_dir / "article.html"
    html_path.write_text(html_text, encoding="utf-8")

    if regen_cover:
        image_router.ensure_cover(
            PLATFORM,
            project_dir=project_dir,
            brief=brief,
            cover_path=cover_path,
            regen=bool(regen_cover),
            mode=image_mode,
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
            blockers=list(dict.fromkeys([
                *list(brief_validation.blockers),
                *list(upstream.get("blockers") or []),
            ])),
            publish_authorized_claim=claim,
            mode="draft",
        )
    else:
        image_evidence = delivery_runner.check_regen_image_review(
            project_dir, brief, regenerated=False, preflight=preflight,
        )
    if not image_evidence.get("ok"):
        image_blockers = list(image_evidence.get("blockers") or ["IMAGE_VISUAL_REVIEW_REQUIRED"])
        gate = delivery_runner.authorize_delivery(
            PLATFORM,
            blockers=image_blockers,
            publish_authorized_claim=claim,
            mode="draft",
        )
        return _fail_res(
            "image_review",
            "; ".join(image_blockers),
            {"blockers": image_blockers, "image_evidence": image_evidence},
            gate=gate.to_dict(),
            img_ev=image_evidence,
        )
    if assets_changed and not upstream.get("ok"):
        return _fail_res(
            "upstream_review",
            "; ".join(upstream.get("blockers") or ["UPSTREAM_REVIEW_BLOCKED"]),
            {"blockers": list(upstream.get("blockers") or []), "upstream": upstream},
            gate=gate.to_dict() if gate is not None else None,
            img_ev=image_evidence,
        )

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
        gate = delivery_runner.authorize_delivery(
            PLATFORM,
            blockers=list(audit["blockers"]),
            publish_authorized_claim=claim,
            mode="draft",
        )
        return _fail_res(
            "editorial_audit",
            "未通过今日头条内容与视觉硬门禁",
            {"audit": audit, "gate": gate.to_dict()},
            gate=gate.to_dict(),
            warnings=brief_warnings + list(audit.get("warnings") or []),
        )

    gate = delivery_runner.authorize_delivery(
        PLATFORM,
        blockers=list(audit["blockers"]),
        publish_authorized_claim=claim,
        mode="draft",
    )
    gate_dict = gate.to_dict()
    if not gate.allowed:
        return _fail_res(
            "delivery_gate",
            "; ".join(gate.reasons),
            {"gate": gate_dict},
            gate=gate_dict,
            warnings=brief_warnings + list(audit.get("warnings") or []),
        )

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

    if not execute:
        if not skip_preview_png:
            _render_preview_png(preview_path, preview_png)
        return delivery_runner.write_success_receipt(
            PLATFORM,
            project_dir,
            schema=SCHEMA,
            status="DRY_RUN_READY",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings + list(audit.get("warnings") or []),
            preflight=preflight,
            image_evidence=image_evidence,
            emit=emit,
            extra={
                "title": title,
                "digest": audit["digest"],
                "tags": audit["tags"],
                "html_path": graphic_brief.relative_ref(html_path, project_dir),
                "preview_html": graphic_brief.relative_ref(preview_path, project_dir),
                "preview_png": graphic_brief.relative_ref(preview_png, project_dir) if preview_png.is_file() else "",
                "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                "audit": audit,
                "copy_style": preflight.copy_style_audit,
                "schema_state": brief_validation.schema_state,
            },
        )

    inline_assets = []
    for item in audit["inline_images"]:
        ref = str(item["ref"])
        img_file = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        inline_assets.append(img_file.resolve())

    existing = delivery_runner.check_existing_attempt(
        platform=PLATFORM,
        account=account_slug,
        article=html_path,
        title=title,
        cover=cover_path,
        assets=inline_assets,
    )
    if existing:
        return _fail_res(
            "draft_attempt",
            str(existing.get("reason") or existing.get("status")),
            {"attempt": existing},
            gate=gate_dict,
        )

    import contextlib

    def _run_with_session(active_session: dict[str, Any]) -> delivery_runner.DeliveryResult:
        if upstream.get("required"):
            from contentops.platforms.wcs_bridge import require_delivery_account

            require_delivery_account(active_session, PLATFORM, account_slug)
        owns_tab = session is not None
        toutiao_page = None
        try:
            if owns_tab:
                toutiao_page = active_session["context"].new_page()
                toutiao_page.goto(TOUTIAO_PUBLISH_URL, wait_until="domcontentloaded", timeout=30_000)
                auth = _probe_toutiao_auth(active_session["context"], page=toutiao_page)
            else:
                auth = _probe_toutiao_auth(active_session["context"])
            if not auth["logged_in"] and login_hold > 0:
                print(f"AUTH_WAIT {login_hold}s — 请在打开的浏览器中扫码登录头条号", flush=True)
                time.sleep(login_hold)
                auth = _probe_toutiao_auth(active_session["context"], page=toutiao_page)
            if not auth["logged_in"]:
                return _fail_res("auth_probe", "头条号未登录或会话失效", {"auth": auth}, gate=gate_dict)

            if not skip_preview_png:
                p_prev = active_session["context"].new_page()
                try:
                    p_prev.set_viewport_size({"width": 760, "height": 1200})
                    p_prev.goto(preview_path.resolve().as_uri(), wait_until="load", timeout=30_000)
                    p_prev.wait_for_timeout(300)
                    p_prev.screenshot(path=str(preview_png), full_page=True)
                finally:
                    p_prev.close()

            page = toutiao_page if toutiao_page is not None else active_session["context"].pages[0]

            def _send_toutiao() -> dict[str, Any]:
                toutiao_html = html_text
                substitutions = []
                for item in audit["inline_images"]:
                    ref = str(item["ref"])
                    img_file = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
                    cdn_url = _upload_image_to_toutiao(page, img_file)
                    substitutions.append((f'src="{ref}"', f'src="{cdn_url}"'))
                    toutiao_html = toutiao_html.replace(*substitutions[-1])
                toutiao_html_path = project_dir / "article.toutiao.html"
                toutiao_html_path.write_text(toutiao_html, encoding="utf-8")
                delivery_gate.register_transport_file(PLATFORM, html_path, toutiao_html_path, substitutions)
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
                return run_cli(argv_cli, timeout_ms=timeout, token=active_session["token"])

            submitted = draft_attempts.submit_platform_draft_once(
                platform=PLATFORM,
                account=account_slug,
                article=html_path,
                title=title,
                cover=cover_path,
                assets=inline_assets,
                send=_send_toutiao,
            )
            if isinstance(submitted, dict) and "attempt_id" in submitted:
                return _fail_res(
                    "draft_attempt",
                    str(submitted.get("reason") or submitted.get("status")),
                    {"auth": auth, "attempt": submitted},
                    gate=gate_dict,
                )
            out = submitted
            parsed = parse_sync_result(out["stdout"])
            if not (parsed["ok"] and parsed["url"]):
                return _fail_res(
                    "draft_push",
                    parsed.get("reason") or "Wechatsync 推送头条草稿失败",
                    {
                        "auth": auth,
                        "bridge_connected": out["bridge_connected"],
                        "stdout_tail": out["stdout"].strip().splitlines()[-10:],
                    },
                    gate=gate_dict,
                )

            readback_png = project_dir / "toutiao-draft-readback.png"
            readback = _verify_draft_readback(
                active_session["context"],
                parsed["url"],
                title,
                len(audit["inline_images"]),
                cover_path,
                readback_png,
            )
            if not readback["ok"]:
                return _fail_res(
                    "draft_readback",
                    "头条草稿写入后回读校验未通过",
                    {"auth": auth, "draft_url": parsed["url"], "readback": readback},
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
                warnings=brief_warnings + list(audit.get("warnings") or []),
                preflight=preflight,
                image_evidence=image_evidence,
                emit=emit,
                extra={
                    "reviewed_semantic_sha256": graphic_brief.reviewed_semantic_sha256(upstream),
                    "content_id": brief.get("content_id"),
                    "auth": auth,
                    "title": title,
                    "digest": audit["digest"],
                    "tags": audit["tags"],
                    "draft_url": parsed["url"],
                    "readback": readback,
                    "html_path": graphic_brief.relative_ref(html_path, project_dir),
                    "preview_png": graphic_brief.relative_ref(preview_png, project_dir) if preview_png.is_file() else "",
                    "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                    "audit": audit,
                },
            )
        finally:
            if owns_tab and toutiao_page is not None:
                toutiao_page.close()

    if session is not None:
        with contextlib.nullcontext(session) as active_session:
            return _run_with_session(active_session)

    from playwright.sync_api import sync_playwright

    _ensure_pw_env()
    with sync_playwright() as pw:
        profile_dir = account_profiles.wechatsync_profile_dir(account_slug) if account_slug else None
        with bridge_session(pw, open_url=TOUTIAO_PUBLISH_URL, profile_dir=profile_dir) as active_session:
            return _run_with_session(active_session)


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
    parser.add_argument("--cover", default="", help="16:9 cover image path (defaults to assets/cover-16x9.png)")
    parser.add_argument("--regen-cover", action="store_true",
                        help="Force regeneration of the 16:9 cover via the unified image pipeline")
    parser.add_argument("--regen-images", action="store_true",
                        help="Regenerate local inline Markdown images via the unified image pipeline")
    parser.add_argument("--image-mode", choices=("auto", "pure-ai", "html"), default="auto",
                        help="Image pipeline routing mode (auto | pure-ai | html)")
    parser.add_argument("--timeout", type=int, default=60000, help="Wechatsync CLI timeout (ms)")
    parser.add_argument("--login-hold", type=int, default=0, help="Seconds to wait for manual login if not authenticated")
    parser.add_argument("--skip-preview-png", action="store_true", help="Skip Playwright local preview screenshot")
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Require approved pre-copy research + delivery copy review")
    parser.add_argument("--execute", action="store_true", help="Push draft to Toutiao & run live readback verification")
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
        timeout=args.timeout,
        login_hold=args.login_hold,
        skip_preview_png=args.skip_preview_png,
        require_upstream_review=args.require_upstream_review,
        execute=args.execute,
        session=session,
        emit=True,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
