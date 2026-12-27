#!/usr/bin/env python3
"""Single unified delivery pipeline for Weibo.

Subcommands:
    preflight --project <dir>                      Offline readiness & runtime check
    login     [--hold 300]                         Open isolated browser to login Weibo
    pack      --project <dir> [--render-preview-png]  Validate gates, render HTML/PNG preview
    publish   --project <dir> --execute [--render-preview-png]
                                                   Pack -> Wechatsync Weibo draft -> Playwright readback
    verify    --project <dir> [--url <draft_url>]  Re-open Weibo draft & verify content/images

Top-level compatibility:
    python scripts/weibo_deliver.py --project <dir> [--execute] [--render-preview-png]
    (no ``--execute`` behaves like ``pack``; ``--execute`` behaves like ``publish``).

Input: root ``brief.json`` (``contentops.graphic-delivery-brief/v1``) is preferred;
legacy ``weibo-post.json`` is projected. Both present and disagreeing is refused
as ``AMBIGUOUS_PROJECT_INPUT``.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import console_io  # noqa: E402
from contentops.graphic import browser_runtime, image_router  # noqa: E402
from contentops.platforms import (  # noqa: E402
    account_profiles,
    delivery_gate,
    delivery_runner,
    draft_attempts,
    graphic_brief,
    graphic_preflight,
    wcs_bridge,
    weibo_draft,
)

PLATFORM = "weibo"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _emit(payload: Dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)


def _collect_weibo_assets(post: Dict[str, Any], project: Path) -> list[Path]:
    """Collect unique local inline images from both brief metadata and Markdown body."""
    seen: set[Path] = set()
    assets: list[Path] = []

    def _add(ref: str) -> None:
        cleaned = ref.strip()
        if not cleaned or cleaned.startswith(("http://", "https://", "data:")):
            return
        asset = Path(cleaned) if Path(cleaned).is_absolute() else (project / cleaned)
        resolved = asset.resolve()
        if resolved not in seen:
            seen.add(resolved)
            assets.append(resolved)

    for item in post.get("images") or []:
        if isinstance(item, dict):
            _add(str(item.get("path") or ""))
    in_fence = False
    for raw in str(post.get("_article_markdown") or "").splitlines():
        stripped = raw.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = weibo_draft.IMG_MD_RE.match(stripped)
        if match:
            _add(match.group(2))
    return assets


def _replace_uploaded_inline_image_urls(
    article_html: str,
    image_paths: list[Path],
    uploads: dict[str, str],
) -> str:
    """Replace only known local image sources with verified upload URLs."""
    rewritten = article_html
    for image_path in image_paths:
        resolved = Path(image_path).resolve()
        upload_url = str(uploads.get(str(resolved)) or "").strip()
        if not upload_url:
            continue
        escaped_url = html.escape(upload_url, quote=True)
        for source in (str(resolved), resolved.as_posix(), resolved.as_uri()):
            rewritten = rewritten.replace(
                f'src="{html.escape(source, quote=True)}"',
                f'src="{escaped_url}"',
            )
    return rewritten


def _receipt_file(project: Path) -> Path:
    return Path(project) / "receipts" / "weibo-delivery-receipt.json"


def _write_receipt(
    project: Path,
    payload: Dict[str, Any],
    *,
    preflight: Optional[graphic_preflight.PreflightReport] = None,
) -> Path:
    path = _receipt_file(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = graphic_brief.sanitize_receipt(payload, project, preflight=preflight)
    payload.clear()
    payload.update(clean)
    return graphic_brief.write_delivery_receipt(path, clean)


def _relative_artifacts(paths: Dict[str, Path], project: Path) -> Dict[str, str]:
    return {
        key: (graphic_brief.relative_ref(value, project) or "")
        for key, value in paths.items()
    }


def _blocked_payload(
    project: Path,
    *,
    reason: str,
    command: str = "publish",
    account_slug: str = "",
    validation: Any = None,
    gate: Optional[Dict[str, Any]] = None,
    upstream_gate: str = "NOT_CONFIGURED",
    blockers: Optional[list[str]] = None,
    attempt: Optional[Dict[str, Any]] = None,
    extra: Optional[Dict[str, Any]] = None,
    failed_stage: Optional[str] = None,
) -> Dict[str, Any]:
    payload = graphic_brief.receipt_envelope(
        PLATFORM,
        schema=weibo_draft.SCHEMA,
        status="BLOCKED",
        account_slug=account_slug or weibo_draft.DEFAULT_ACCOUNT_SLUG,
        gate=gate,
        upstream_gate=upstream_gate,
        failed_stage=failed_stage or reason,
        reason=reason,
        extra=extra,
    )
    payload.update({"schema": weibo_draft.SCHEMA, "command": command, "ok": False,
                    "reason": reason})
    if validation is not None:
        payload["validation"] = validation.as_dict() if hasattr(validation, "as_dict") else validation
    if blockers is not None:
        payload["blockers"] = list(blockers)
    if attempt is not None:
        payload["attempt"] = attempt
    return payload


def _render_delivery_card(
    post: Dict[str, Any],
    validation: weibo_draft.WeiboValidation,
    draft_url: str = "",
) -> str:
    content_id = str(post.get("content_id") or "")
    title = str(post.get("title") or "")
    lead = str(post.get("lead") or "")
    feed_post = str(post.get("feed_post") or "")
    m = validation.metrics
    return "\n".join([
        f"# Weibo Delivery Card · `{content_id}`",
        "",
        f"- **Account**: `{post.get('account_slug')}`",
        f"- **Title** (`{m.get('title_len')}/{weibo_draft.TITLE_MAX_HARD}`): {title}",
        f"- **Lead** (`{m.get('lead_len')}/{weibo_draft.LEAD_MAX_SOFT}`): {lead}",
        f"- **Copy Quality**: `{m.get('copy_quality_score')}/100`",
        f"- **Draft URL**: `{draft_url or 'PENDING_PUSH'}`",
        "",
        "## Companion Feed Post (微博正文导流文案)",
        "```text",
        feed_post,
        "```",
        "",
    ])


def _probe_weibo_cover(page) -> Dict[str, Any]:
    """Strictly inspect Weibo v5 headline article cover slot (ignore body imgs)."""
    return page.evaluate("""() => {
      const emptyEl = document.querySelector('.cover-empty');
      const coverImgs = [...document.querySelectorAll('[class*="cover"] img, [class*="Cover"] img')]
        .filter(i => !i.closest('[contenteditable="true"], .ProseMirror, .ql-editor'));
      const valid = coverImgs.find(i => i.complete && Number(i.naturalWidth || 0) > 0 && (i.getAttribute('src') || '').length > 0);
      return {
        has_cover: !emptyEl && Boolean(valid),
        cover_empty: Boolean(emptyEl),
        cover_src: valid ? (valid.getAttribute('src') || '') : '',
      };
    }""")


def _attach_weibo_cover(page, cover_path: Path) -> Dict[str, Any]:
    """Attach a cover via Weibo v5 editor's ``.cover-empty`` slot and save draft."""
    cur = _probe_weibo_cover(page)
    if cur.get("has_cover"):
        return {**cur, "attached": False}
    try:
        with page.expect_file_chooser(timeout=8_000) as fc_info:
            page.locator(".cover-empty").first.click(timeout=8_000)
        fc_info.value.set_files(str(cover_path.resolve()))
    except Exception as exc:  # noqa: BLE001
        return {"has_cover": False, "cover_src": "", "attached": False, "error": str(exc)}

    for _ in range(12):
        page.wait_for_timeout(600)
        page.evaluate("""() => {
          const modal = document.querySelector('.n-modal, .n-dialog, [role="dialog"]');
          if (!modal) return false;
          const b = [...modal.querySelectorAll('button')].find(e => /^(确定|确认|完成|保存)$/.test((e.innerText || '').trim()));
          if (b && !b.disabled) { b.click(); return true; }
          return false;
        }""")
        cur = _probe_weibo_cover(page)
        if cur.get("has_cover"):
            page.evaluate("""() => {
              const b = [...document.querySelectorAll('button,span')].find(e => (e.innerText || '').trim() === '保存草稿');
              if (b) b.click();
            }""")
            page.wait_for_timeout(2000)
            return {**cur, "attached": True}
    return {**_probe_weibo_cover(page), "attached": False}


def _launch_browser_readback(context, url: str, screenshot_path: Path, cover_path: Optional[Path] = None) -> Dict[str, Any]:
    page = context.new_page()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        page.wait_for_timeout(4500)
        cover_info: Dict[str, Any] = {}
        if cover_path is not None and cover_path.is_file():
            cover_info = _attach_weibo_cover(page, cover_path)
        state = page.evaluate("""() => {
          const url = location.href;
          const bodyText = document.body ? document.body.innerText : '';
          const isLogin = url.includes('login') || url.includes('passport.weibo') || /扫码登录|账号登录/.test(bodyText);
          const titleInput = document.querySelector('input[placeholder*="标题"], textarea[placeholder*="标题"], .title-input input, [class*="title"] input');
          const observedTitle = titleInput ? (titleInput.value || titleInput.innerText || '') : (document.title || '');
          const editor = document.querySelector('[contenteditable="true"], .ProseMirror, .ql-editor, iframe');
          let bodyLen = bodyText.length;
          let imgCount = document.querySelectorAll('img').length;
          if (editor && editor.tagName !== 'IFRAME') {
            bodyLen = (editor.innerText || '').trim().length;
            imgCount = editor.querySelectorAll('img').length;
          }
          const emptyEl = document.querySelector('.cover-empty');
          const coverImgs = [...document.querySelectorAll('[class*="cover"] img, [class*="Cover"] img')]
            .filter(i => !i.closest('[contenteditable="true"], .ProseMirror, .ql-editor'));
          const validCover = coverImgs.find(i => i.complete && Number(i.naturalWidth || 0) > 0 && (i.getAttribute('src') || '').length > 0);
          const hasCover = !emptyEl && Boolean(validCover);
          const coverSrc = validCover ? (validCover.getAttribute('src') || '') : '';
          return {url, is_login_page: isLogin, title: observedTitle, body_len: bodyLen, img_count: imgCount, has_cover: hasCover, cover_src: coverSrc};
        }""")
        if cover_info and cover_info.get("has_cover"):
            state["has_cover"] = True
            state["cover_src"] = str(cover_info.get("cover_src") or state.get("cover_src") or "")
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(screenshot_path), full_page=False)
        return state
    finally:
        page.close()


def _validate_project(
    project: Path,
    *,
    require_upstream_review: bool = False,
) -> Dict[str, Any]:
    """Load the Weibo post and run every shared + platform gate (no writes)."""
    result: Dict[str, Any] = {
        "ok": False,
        "error_code": "",
        "error_detail": "",
        "post": None,
        "validation": None,
        "brief_validation": None,
        "upstream": {"status": "NOT_CONFIGURED", "ok": True, "blockers": []},
        "blockers": [],
        "account_slug": weibo_draft.DEFAULT_ACCOUNT_SLUG,
    }
    try:
        post = weibo_draft.load_weibo_project(project)
    except FileNotFoundError as exc:
        result["error_code"] = "BRIEF_MISSING"
        result["error_detail"] = str(exc)
        return result
    except graphic_brief.BriefError as exc:
        result["error_code"] = exc.code
        result["error_detail"] = exc.detail
        return result
    result["post"] = post
    preflight = graphic_preflight.evaluate_preflight(
        project, PLATFORM, post, require_upstream=require_upstream_review,
    )
    account_slug = preflight.account_slug or str(post.get("account_slug") or weibo_draft.DEFAULT_ACCOUNT_SLUG).strip()
    result["account_slug"] = account_slug or weibo_draft.DEFAULT_ACCOUNT_SLUG
    brief_validation = preflight.validation
    image_evidence = preflight.image_evidence
    upstream = preflight.upstream
    validation = weibo_draft.validate_weibo_post(post, project)
    result["preflight"] = preflight
    result["brief_validation"] = brief_validation
    result["image_evidence"] = image_evidence
    result["upstream"] = upstream
    result["validation"] = validation
    blockers = list(brief_validation.blockers)
    blockers.extend(image_evidence.get("blockers") or [])
    blockers.extend(b.code for b in validation.blockers)
    result["blockers"] = list(dict.fromkeys(blockers))
    result["ok"] = (not blockers and validation.ok
                    and bool(upstream.get("ok")))
    return result


def cmd_preflight(project: Path) -> int:
    try:
        slug = weibo_draft.load_weibo_project(project).get("account_slug")
    except (ValueError, OSError, graphic_brief.BriefError):
        slug = None
    chromium_exe = wcs_bridge._resolve_chromium_executable()
    checks = {
        "account_dna_exists": (slug in graphic_brief.allowed_accounts(PLATFORM)
                               and (ROOT / "config" / "accounts" / f"{slug}.json").is_file()),
        "wechatsync_ext_exists": (wcs_bridge.EXT_DIR / "manifest.json").is_file(),
        "wechatsync_cli_exists": wcs_bridge.CLI_ENTRY.is_file(),
        "chromium_executable": chromium_exe or "NOT_FOUND",
        "project_exists": project.is_dir(),
        "weibo_post_exists": (project / "weibo-post.json").is_file() or (project / "brief.json").is_file(),
        "weibo_brief_exists": (project / "brief.json").is_file(),
        "evidence_lock_exists": (project / "evidence" / "evidence-lock.json").is_file(),
    }
    ok = all(
        v is True or (isinstance(v, str) and v != "NOT_FOUND")
        for v in checks.values()
    )
    _emit({"schema": weibo_draft.SCHEMA, "command": "preflight", "ok": ok, "checks": checks})
    return 0 if ok else 1


def cmd_login(hold_seconds: int, account: str = "") -> int:
    from playwright.sync_api import sync_playwright

    try:
        profile_dir = account_profiles.wechatsync_profile_dir(account) if str(account or "").strip() else None
    except ValueError as exc:
        _emit({"ok": False, "command": "login", "reason": str(exc)})
        return 2
    with sync_playwright() as pw:
        with wcs_bridge.bridge_session(
            pw, open_url="https://weibo.com/login.php", profile_dir=profile_dir
        ) as session:
            print(
                f"WEIBO_LOGIN_WINDOW_OPEN: 请在打开的浏览器窗口中扫码登录微博目标账号（等待最多 {hold_seconds}s）。",
                flush=True,
            )
            deadline = time.time() + hold_seconds
            while time.time() < deadline:
                res = wcs_bridge.run_cli(["auth", "weibo"], timeout_ms=15_000, token=session["token"])
                if "✓ weibo" in res["stdout"] or "已登录" in res["stdout"]:
                    _emit({"ok": True, "command": "login", "status": "LOGGED_IN", "stdout": res["stdout"].strip()})
                    return 0
                time.sleep(5)
    _emit({"ok": False, "command": "login", "status": "LOGIN_TIMEOUT"})
    return 1


def run_pack(project: Path, *, render_preview_png: bool = False) -> tuple[Dict[str, Any], weibo_draft.WeiboValidation, Dict[str, Path]]:
    post = weibo_draft.load_weibo_project(project)
    validation = weibo_draft.validate_weibo_post(post, project)
    content_id = str(post.get("content_id") or "weibo-001")
    out_dir = project / "deliveries" / content_id
    out_dir.mkdir(parents=True, exist_ok=True)

    article_html_path = out_dir / "weibo-article.html"
    preview_html_path = out_dir / "preview-weibo.html"
    preview_png_path = out_dir / "preview-weibo-desktop.png"
    card_path = out_dir / "weibo-delivery-card.md"

    # newline="\n" keeps the rendered bytes identical across Windows/POSIX so
    # precheck attempt keys match the file submit_platform_draft_once reads.
    article_html_path.write_text(
        weibo_draft.render_weibo_html(post, project, for_preview=False),
        encoding="utf-8", newline="\n")
    preview_html_path.write_text(
        weibo_draft.render_preview_html(post, project, validation),
        encoding="utf-8", newline="\n")
    card_path.write_text(_render_delivery_card(post, validation), encoding="utf-8", newline="\n")

    paths: Dict[str, Path] = {
        "out_dir": out_dir,
        "article_html": article_html_path,
        "preview_html": preview_html_path,
        "delivery_card": card_path,
    }
    if render_preview_png:
        _render_preview_png(paths)

    return post, validation, paths


def _render_preview_png(paths: Dict[str, Path]) -> None:
    from playwright.sync_api import sync_playwright

    preview_html_path = paths["preview_html"]
    preview_png_path = paths["out_dir"] / "preview-weibo-desktop.png"
    with sync_playwright() as pw:
        browser = browser_runtime.launch_chromium(pw, headless=True)
        try:
            page = browser.new_page(viewport={"width": 1060, "height": 1200})
            page.goto(preview_html_path.resolve().as_uri(), wait_until="load")
            page.screenshot(path=str(preview_png_path), full_page=True)
        finally:
            browser.close()
    paths["preview_png"] = preview_png_path


def _ensure_weibo_assets(
    project: Path,
    *,
    regen_cover: bool = False,
    regen_images: bool = False,
    image_mode: str = "auto",
) -> None:
    """Auto-generate missing/requested Weibo cover and inline images via image_router."""
    try:
        post = weibo_draft.load_weibo_project(project)
    except (ValueError, OSError, graphic_brief.BriefError):
        return
    cover_rel = str(post.get("cover") or "").strip()
    if cover_rel:
        cover_path = Path(cover_rel) if Path(cover_rel).is_absolute() else (project / cover_rel)
        if regen_cover:
            image_router.ensure_cover(
                PLATFORM,
                project_dir=project,
                brief=post,
                cover_path=cover_path,
                regen=regen_cover,
                mode=image_mode,
            )
    if regen_images:
        image_router.ensure_inline_images(
            PLATFORM,
            project_dir=project,
            brief=post,
            md_text=str(post.get("_article_markdown") or ""),
            regen=True,
            mode=image_mode,
        )


def _run_pack_delivery(
    project: Path,
    *,
    render_preview_png: bool,
    require_upstream_review: bool = False,
    regen_cover: bool = False,
    regen_images: bool = False,
    image_mode: str = "auto",
    emit: bool = True,
) -> delivery_runner.DeliveryResult:
    if regen_cover or regen_images:
        _ensure_weibo_assets(project, regen_cover=regen_cover, regen_images=regen_images, image_mode=image_mode)
    checked = _validate_project(project, require_upstream_review=require_upstream_review)
    preflight = checked.get("preflight")
    if not checked["ok"]:
        upstream_gate = str(checked["upstream"].get("status") or "NOT_CONFIGURED")
        blockers = list(checked["blockers"])
        if checked["error_code"]:
            reason = checked["error_code"]
            detail = checked["error_detail"]
        elif not checked["upstream"].get("ok"):
            reason = "UPSTREAM_REVIEW_BLOCKED"
            detail = "; ".join(checked["upstream"].get("blockers") or [])
            blockers = list(dict.fromkeys(blockers + list(checked["upstream"].get("blockers") or [])))
        else:
            reason = "PACK_GATES_BLOCKED"
            detail = "; ".join(blockers)
        gate_blockers = blockers or ([checked["upstream"]["blockers"][0]] if not checked["upstream"].get("ok") else [])
        claim = bool((checked.get("post") or {}).get("publish_authorized"))
        gate = delivery_runner.authorize_delivery(
            PLATFORM, blockers=gate_blockers, publish_authorized_claim=claim, mode="draft")
        payload = _blocked_payload(
            project, reason=reason, command="pack",
            account_slug=str(checked.get("account_slug") or ""),
            validation=checked.get("validation"),
            gate=gate.to_dict(), upstream_gate=upstream_gate,
            blockers=blockers, failed_stage="pack_gates",
            extra={"detail": detail},
        )
        written = _write_receipt(project, payload, preflight=preflight)
        if emit:
            _emit(payload)
        return delivery_runner.DeliveryResult(
            platform=PLATFORM, returncode=2, ok=False, receipt=payload,
            receipt_path=written, failed_stage="pack_gates", reason=reason,
        )

    post, validation, paths = run_pack(project, render_preview_png=render_preview_png)
    claim = bool(post.get("publish_authorized"))
    pack_gate = delivery_runner.authorize_delivery(
        PLATFORM, blockers=[], publish_authorized_claim=claim, mode="draft")
    payload = graphic_brief.receipt_envelope(
        PLATFORM,
        schema=weibo_draft.SCHEMA,
        status="DRY_RUN_READY",
        account_slug=str(post.get("account_slug") or weibo_draft.DEFAULT_ACCOUNT_SLUG),
        gate=pack_gate.to_dict(),
        upstream_gate=str(checked["upstream"].get("status") or "NOT_CONFIGURED"),
        warnings=[w.as_dict() for w in validation.warnings],
        extra={
            "command": "pack",
            "ok": True,
            "project": project.name,
            "content_id": post.get("content_id"),
            "validation": validation.as_dict(),
            "artifacts": _relative_artifacts(paths, project),
        },
    )
    written = _write_receipt(project, payload, preflight=preflight)
    if emit:
        _emit(payload)
    return delivery_runner.DeliveryResult(
        platform=PLATFORM, returncode=0, ok=True, receipt=payload, receipt_path=written,
    )


def cmd_pack(
    project: Path,
    *,
    render_preview_png: bool,
    require_upstream_review: bool = False,
    regen_cover: bool = False,
    regen_images: bool = False,
    image_mode: str = "auto",
) -> int:
    return _run_pack_delivery(
        project,
        render_preview_png=render_preview_png,
        require_upstream_review=require_upstream_review,
        regen_cover=regen_cover,
        regen_images=regen_images,
        image_mode=image_mode,
        emit=True,
    ).returncode


def _run_publish_delivery(
    project: Path,
    *,
    execute: bool,
    render_preview_png: bool,
    require_upstream_review: bool = False,
    regen_cover: bool = False,
    regen_images: bool = False,
    image_mode: str = "auto",
    session: Optional[Dict[str, Any]] = None,
    emit: bool = True,
) -> delivery_runner.DeliveryResult:
    if regen_cover or regen_images:
        _ensure_weibo_assets(project, regen_cover=regen_cover, regen_images=regen_images, image_mode=image_mode)
    checked = _validate_project(project, require_upstream_review=require_upstream_review)
    preflight = checked.get("preflight")
    upstream = checked["upstream"]
    upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")
    account_slug = str(checked.get("account_slug") or weibo_draft.DEFAULT_ACCOUNT_SLUG)
    claim = bool((checked.get("post") or {}).get("publish_authorized"))

    def _emit_blocked(payload: Dict[str, Any], *, stage: str, reason: str) -> delivery_runner.DeliveryResult:
        written = _write_receipt(project, payload, preflight=preflight)
        if emit:
            _emit(payload)
        return delivery_runner.DeliveryResult(
            platform=PLATFORM, returncode=2, ok=False, receipt=payload,
            receipt_path=written, failed_stage=stage, reason=reason,
        )

    if checked["error_code"]:
        gate = delivery_runner.authorize_delivery(
            PLATFORM, blockers=[checked["error_code"]],
            publish_authorized_claim=claim, mode="draft")
        payload = _blocked_payload(
            project, reason=checked["error_code"], command="publish",
            account_slug=account_slug, gate=gate.to_dict(),
            upstream_gate=upstream_gate, blockers=[checked["error_code"]],
            extra={"detail": checked["error_detail"]},
        )
        return _emit_blocked(payload, stage=checked["error_code"], reason=checked["error_code"])

    post = checked["post"]
    validation = checked["validation"]
    blockers = list(checked["blockers"])
    upstream_blockers = list(checked["upstream"].get("blockers") or [])

    if blockers or not checked["upstream"].get("ok"):
        gate = delivery_runner.authorize_delivery(
            PLATFORM,
            blockers=list(dict.fromkeys(blockers + upstream_blockers)),
            publish_authorized_claim=claim,
            mode="draft",
        )
        if not checked["upstream"].get("ok"):
            reason = "UPSTREAM_REVIEW_BLOCKED"
            stage = "upstream_review"
            all_blockers = list(dict.fromkeys(blockers + upstream_blockers))
            extra = {"detail": "; ".join(upstream_blockers), "upstream": checked["upstream"]}
        else:
            reason = "PACK_GATES_BLOCKED"
            stage = "pack_gates"
            all_blockers = blockers
            extra = {"detail": "; ".join(blockers)}
        payload = _blocked_payload(
            project, reason=reason, command="publish",
            account_slug=account_slug, validation=validation,
            gate=gate.to_dict(), upstream_gate=upstream_gate,
            blockers=all_blockers, failed_stage=stage, extra=extra,
        )
        return _emit_blocked(payload, stage=stage, reason=reason)

    gate = delivery_runner.authorize_delivery(
        PLATFORM,
        blockers=[],
        publish_authorized_claim=claim,
        mode="draft",
    )
    gate_dict = gate.to_dict()
    if not gate.allowed:
        payload = _blocked_payload(
            project, reason="DELIVERY_GATE_REFUSED", command="publish",
            account_slug=account_slug, validation=validation,
            gate=gate_dict, upstream_gate=upstream_gate,
            failed_stage="delivery_gate",
        )
        return _emit_blocked(payload, stage="delivery_gate", reason="DELIVERY_GATE_REFUSED")

    title = str(post["title"]).strip()
    cover_path = (project / str(post["cover"])).resolve()
    weibo_assets = _collect_weibo_assets(post, project)

    if execute:
        # Gate + precheck run before run_pack writes files or imports Playwright.
        rendered = weibo_draft.render_weibo_html(post, project, for_preview=False)
        existing = delivery_runner.check_existing_attempt(
            platform=PLATFORM,
            account=account_slug,
            article=None,
            article_bytes=rendered.encode("utf-8"),
            title=title,
            cover=cover_path,
            assets=weibo_assets,
        )
        if existing:
            payload = _blocked_payload(
                project, reason="DRAFT_ATTEMPT_BLOCKED", command="publish",
                account_slug=account_slug, validation=validation,
                gate=gate_dict, upstream_gate=upstream_gate,
                attempt=existing, failed_stage="draft_attempt",
            )
            return _emit_blocked(payload, stage="draft_attempt", reason="DRAFT_ATTEMPT_BLOCKED")

    post, validation, paths = run_pack(project, render_preview_png=False)
    if render_preview_png:
        _render_preview_png(paths)

    if not execute:
        payload = graphic_brief.receipt_envelope(
            PLATFORM,
            schema=weibo_draft.SCHEMA,
            status="DRY_RUN_READY",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=[w.as_dict() for w in validation.warnings],
            extra={
                "command": "publish",
                "ok": True,
                "dry_run": True,
                "note": "Pass --execute to push draft via wechatsync:weibo and run Playwright readback",
                "content_id": post.get("content_id"),
                "title": title,
                "cover": graphic_brief.relative_ref(cover_path, project),
                "article_html": graphic_brief.relative_ref(paths["article_html"], project),
                "validation": validation.as_dict(),
                "artifacts": _relative_artifacts(paths, project),
            },
        )
        written = _write_receipt(project, payload, preflight=preflight)
        if emit:
            _emit(payload)
        return delivery_runner.DeliveryResult(
            platform=PLATFORM, returncode=0, ok=True, receipt=payload, receipt_path=written,
        )

    import contextlib

    def _run_with_session(active_session: Dict[str, Any]):
        if upstream.get("required"):
            wcs_bridge.require_delivery_account(active_session, PLATFORM, account_slug)
        auth_res = wcs_bridge.run_cli(["auth", "weibo"], timeout_ms=20_000, token=active_session["token"])
        auth_info = wcs_bridge.parse_auth_result(auth_res["stdout"])
        if not auth_info["logged_in"] or not auth_res["bridge_connected"]:
            payload = _blocked_payload(
                project, reason="WEIBO_NOT_LOGGED_IN", command="publish",
                account_slug=account_slug, validation=validation,
                gate=gate_dict, upstream_gate=upstream_gate,
                failed_stage="auth_probe",
                extra={
                    "hint": "Run: python scripts/weibo_deliver.py login",
                    "stdout": auth_res["stdout"].strip(),
                },
            )
            return _emit_blocked(payload, stage="auth_probe", reason="WEIBO_NOT_LOGGED_IN"), None, None, None

        cover_arg = str(cover_path)
        if cover_path.is_file():
            up = wcs_bridge.preupload_images(
                [cover_path],
                platform=PLATFORM,
                token=active_session["token"],
                retries=3,
                expected_host_substrings=("sinaimg.cn",),
            )
            if not up.get("ok"):
                payload = _blocked_payload(
                    project, reason="COVER_PREUPLOAD_FAILED", command="publish",
                    account_slug=account_slug, validation=validation,
                    gate=gate_dict, upstream_gate=upstream_gate,
                    failed_stage="cover_preupload",
                    extra={"upload": up},
                )
                return _emit_blocked(payload, stage="cover_preupload", reason="COVER_PREUPLOAD_FAILED"), None, None, None
            cover_arg = up["uploads"].get(str(cover_path.resolve()), str(cover_path))

        upload_article_path = paths["article_html"]
        if weibo_assets:
            image_upload = wcs_bridge.preupload_images(
                weibo_assets,
                platform=PLATFORM,
                token=active_session["token"],
                retries=3,
                expected_host_substrings=("sinaimg.cn",),
            )
            if not image_upload.get("ok"):
                payload = _blocked_payload(
                    project, reason="INLINE_IMAGE_PREUPLOAD_FAILED", command="publish",
                    account_slug=account_slug, validation=validation,
                    gate=gate_dict, upstream_gate=upstream_gate,
                    failed_stage="inline_image_preupload",
                    extra={"upload": image_upload},
                )
                return _emit_blocked(payload, stage="inline_image_preupload", reason="INLINE_IMAGE_PREUPLOAD_FAILED"), None, None, None
            substitutions = []
            for image_path in weibo_assets:
                resolved = Path(image_path).resolve()
                upload_url = str((image_upload.get("uploads") or {}).get(str(resolved)) or "").strip()
                if upload_url:
                    for ref in (str(resolved), resolved.as_posix(), resolved.as_uri()):
                        substitutions.append((f'src="{html.escape(ref, quote=True)}"',
                                              f'src="{html.escape(upload_url, quote=True)}"'))
            rewritten_html = _replace_uploaded_inline_image_urls(
                paths["article_html"].read_text(encoding="utf-8"),
                weibo_assets,
                image_upload.get("uploads") or {},
            )
            upload_article_path = paths["out_dir"] / "weibo-article.upload.html"
            upload_article_path.write_text(rewritten_html, encoding="utf-8", newline="\n")
            delivery_gate.register_transport_file(PLATFORM, paths["article_html"], upload_article_path, substitutions)

        sync_args = [
            "sync",
            str(upload_article_path),
            "--platforms", "weibo",
            "--title", title,
            "--cover", cover_arg,
        ]

        def _send_weibo() -> Dict[str, Any]:
            return wcs_bridge.run_cli(sync_args, timeout_ms=60_000, token=active_session["token"])

        submitted = draft_attempts.submit_platform_draft_once(
            platform=PLATFORM,
            account=account_slug,
            article=paths["article_html"],
            title=title,
            cover=cover_path,
            assets=weibo_assets,
            send=_send_weibo,
        )
        if isinstance(submitted, dict) and "attempt_id" in submitted:
            payload = _blocked_payload(
                project, reason="DRAFT_ATTEMPT_BLOCKED", command="publish",
                account_slug=account_slug, validation=validation,
                gate=gate_dict, upstream_gate=upstream_gate,
                attempt=submitted, failed_stage="draft_attempt",
            )
            return _emit_blocked(payload, stage="draft_attempt", reason="DRAFT_ATTEMPT_BLOCKED"), None, None, None
        sync_res = submitted
        parsed = wcs_bridge.parse_sync_result(sync_res["stdout"])
        if not parsed["ok"] or not parsed["url"]:
            reason = parsed["reason"] or "WECHATSYNC_WEIBO_FAILED"
            payload = _blocked_payload(
                project,
                reason=reason,
                command="publish",
                account_slug=account_slug, validation=validation,
                gate=gate_dict, upstream_gate=upstream_gate,
                failed_stage="sync_push",
                extra={"sync": parsed, "stdout": sync_res["stdout"], "stderr": sync_res["stderr"]},
            )
            return _emit_blocked(payload, stage="sync_push", reason=reason), None, None, None

        readback_png = paths["out_dir"] / "weibo-backend-readback.png"
        editor_state = _launch_browser_readback(
            active_session["context"],
            parsed["url"],
            readback_png,
            cover_path=cover_path,
        )
        readback = weibo_draft.readback_check(title, editor_state)
        return None, parsed, readback, readback_png

    try:
        if session is not None:
            with contextlib.nullcontext(session) as active_session:
                early_res, parsed, readback, readback_png = _run_with_session(active_session)
        else:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                profile_dir = account_profiles.wechatsync_profile_dir(account_slug) if account_slug else None
                with wcs_bridge.bridge_session(
                    pw, open_url="https://card.weibo.com/article/v5/editor", profile_dir=profile_dir
                ) as active_session:
                    early_res, parsed, readback, readback_png = _run_with_session(active_session)
        if early_res is not None:
            return early_res
    except wcs_bridge.BridgeError as exc:
        payload = _blocked_payload(
            project, reason="BRIDGE_ERROR", command="publish",
            account_slug=account_slug, validation=validation,
            gate=gate_dict, upstream_gate=upstream_gate,
            failed_stage="bridge", extra={"detail": str(exc)},
        )
        return _emit_blocked(payload, stage="bridge", reason="BRIDGE_ERROR")

    paths["delivery_card"].write_text(
        _render_delivery_card(post, validation, draft_url=parsed["url"]),
        encoding="utf-8", newline="\n",
    )
    if not readback.get("ok"):
        payload = _blocked_payload(
            project, reason="DRAFT_READBACK_FAILED", command="publish",
            account_slug=account_slug, validation=validation,
            gate=gate_dict, upstream_gate=upstream_gate,
            failed_stage="draft_readback",
            extra={
                "content_id": post.get("content_id"),
                "title": title,
                "draft_url": parsed["url"],
                "readback": readback,
                "readback_screenshot": graphic_brief.relative_ref(readback_png, project),
                "artifacts": _relative_artifacts(paths, project),
            },
        )
        return _emit_blocked(payload, stage="draft_readback", reason="DRAFT_READBACK_FAILED")

    receipt = graphic_brief.receipt_envelope(
        PLATFORM,
        schema=weibo_draft.SCHEMA,
        status="DRAFT_VERIFIED",
        account_slug=account_slug,
        gate=gate_dict,
        upstream_gate=upstream_gate,
        warnings=[w.as_dict() for w in validation.warnings],
        extra={
            "reviewed_semantic_sha256": graphic_brief.reviewed_semantic_sha256(upstream),
            "command": "publish",
            "ok": True,
            "content_id": post.get("content_id"),
            "title": title,
            "draft_url": parsed["url"],
            "note": "已写入微博头条文章草稿箱并完成 Playwright 回读核验；未自动公开发布。",
            "validation": validation.as_dict(),
            "readback": readback,
            "readback_screenshot": graphic_brief.relative_ref(readback_png, project),
            "artifacts": _relative_artifacts(paths, project),
        },
    )
    written = _write_receipt(project, receipt, preflight=preflight)
    if emit:
        _emit(receipt)
    return delivery_runner.DeliveryResult(
        platform=PLATFORM, returncode=0, ok=True, receipt=receipt, receipt_path=written,
    )


def cmd_publish(
    project: Path,
    *,
    execute: bool,
    render_preview_png: bool,
    require_upstream_review: bool = False,
    regen_cover: bool = False,
    regen_images: bool = False,
    image_mode: str = "auto",
    session: Optional[Dict[str, Any]] = None,
) -> int:
    if execute:
        if delivery_gate.refuse_unreviewed_execute(PLATFORM, project, regenerate=regen_cover or regen_images):
            return 2
    if regen_cover or regen_images:
        delivery_gate.refuse_unreviewed_execute(PLATFORM, project, regenerate=True)
        return 2
    return _run_publish_delivery(
        project,
        execute=execute,
        render_preview_png=render_preview_png,
        require_upstream_review=require_upstream_review,
        regen_cover=regen_cover,
        regen_images=regen_images,
        image_mode=image_mode,
        session=session,
        emit=True,
    ).returncode


def run_delivery(request: delivery_runner.DeliveryRequest) -> delivery_runner.DeliveryResult:
    project = Path(request.project_dir).resolve()
    if request.execute:
        return _run_publish_delivery(
            project,
            execute=True,
            render_preview_png=False,
            require_upstream_review=request.require_upstream_review,
            session=request.session,
            emit=request.emit,
        )
    return _run_pack_delivery(
        project,
        render_preview_png=False,
        require_upstream_review=request.require_upstream_review,
        emit=request.emit,
    )


def cmd_verify(project: Path, url: Optional[str]) -> int:
    receipt_file = _receipt_file(project)
    if not url:
        if not receipt_file.is_file():
            _emit({"ok": False, "reason": f"Missing receipt {receipt_file} and no --url provided"})
            return 1
        data = json.loads(receipt_file.read_text(encoding="utf-8"))
        url = str(data.get("draft_url") or "")
    post = weibo_draft.load_weibo_project(project)
    title = str(post.get("title") or "").strip()
    account_slug = str(post.get("account_slug") or weibo_draft.DEFAULT_ACCOUNT_SLUG).strip()
    readback_png = project / "deliveries" / str(post.get("content_id") or "weibo-001") / "weibo-backend-verify.png"

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        profile_dir = account_profiles.wechatsync_profile_dir(account_slug) if account_slug else None
        with wcs_bridge.bridge_session(pw, open_url="about:blank", profile_dir=profile_dir) as session:
            editor_state = _launch_browser_readback(session["context"], url, readback_png)
            readback = weibo_draft.readback_check(title, editor_state)

    _emit({"schema": weibo_draft.SCHEMA, "command": "verify", "readback": readback,
           "screenshot": graphic_brief.relative_ref(readback_png, project)})
    return 0 if readback["ok"] else 1


def main(argv: Optional[list[str]] = None, *, session: Optional[Dict[str, Any]] = None) -> int:
    console_io.configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", default=None, help="Project directory (top-level alias for publish/pack)")
    parser.add_argument("--execute", action="store_true", help="Top-level alias for publish --execute")
    parser.add_argument("--render-preview-png", action="store_true", help="Top-level preview screenshot flag")
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Require approved pre-copy research + delivery copy review")
    parser.add_argument("--regen-cover", action="store_true",
                        help="Regenerate 16:9 cover via unified image_router (codex -> minimax -> html)")
    parser.add_argument("--regen-images", action="store_true",
                        help="Regenerate inline Markdown images via unified image_router")
    parser.add_argument("--image-mode", choices=("auto", "pure-ai", "html"), default="auto",
                        help="Image generation routing mode")
    sub = parser.add_subparsers(dest="cmd", required=False)

    p_pre = sub.add_parser("preflight")
    p_pre.add_argument("--project", required=True, type=Path)

    p_login = sub.add_parser("login")
    p_login.add_argument("--hold", type=int, default=300)
    p_login.add_argument("--account", default="",
                         help="Account slug; selects its isolated WeChatSync profile")

    p_pack = sub.add_parser("pack")
    p_pack.add_argument("--project", required=True, type=Path)
    p_pack.add_argument("--render-preview-png", action="store_true")
    p_pack.add_argument("--require-upstream-review", action="store_true")
    p_pack.add_argument("--regen-cover", action="store_true")
    p_pack.add_argument("--regen-images", action="store_true")
    p_pack.add_argument("--image-mode", choices=("auto", "pure-ai", "html"), default="auto")

    p_pub = sub.add_parser("publish")
    p_pub.add_argument("--project", required=True, type=Path)
    p_pub.add_argument("--execute", action="store_true")
    p_pub.add_argument("--render-preview-png", action="store_true")
    p_pub.add_argument("--require-upstream-review", action="store_true")
    p_pub.add_argument("--regen-cover", action="store_true")
    p_pub.add_argument("--regen-images", action="store_true")
    p_pub.add_argument("--image-mode", choices=("auto", "pure-ai", "html"), default="auto")

    p_ver = sub.add_parser("verify")
    p_ver.add_argument("--project", required=True, type=Path)
    p_ver.add_argument("--url", default=None)

    args = parser.parse_args(argv)
    if (getattr(args, "regen_cover", False) or getattr(args, "regen_images", False)) and not (
        bool(getattr(args, "execute", False)) and getattr(args, "cmd", None) != "pack"
    ):
        parser.error("image generation is not allowed in preview mode; use scripts/graphic_image.py generate")
    if args.cmd is None:
        if not args.project:
            parser.error("--project is required (or use a subcommand)")
        project = Path(args.project).resolve()
        if args.execute:
            return cmd_publish(
                project,
                execute=True,
                render_preview_png=args.render_preview_png,
                require_upstream_review=args.require_upstream_review,
                regen_cover=args.regen_cover,
                regen_images=args.regen_images,
                image_mode=args.image_mode,
                session=session,
            )
        return cmd_pack(
            project,
            render_preview_png=args.render_preview_png,
            require_upstream_review=args.require_upstream_review,
            regen_cover=args.regen_cover,
            regen_images=args.regen_images,
            image_mode=args.image_mode,
        )
    if args.cmd == "preflight":
        return cmd_preflight(args.project.resolve())
    if args.cmd == "login":
        return cmd_login(args.hold, getattr(args, "account", ""))
    if args.cmd == "pack":
        return cmd_pack(
            args.project.resolve(),
            render_preview_png=args.render_preview_png,
            require_upstream_review=getattr(args, "require_upstream_review", False),
            regen_cover=getattr(args, "regen_cover", False),
            regen_images=getattr(args, "regen_images", False),
            image_mode=getattr(args, "image_mode", "auto"),
        )
    if args.cmd == "publish":
        return cmd_publish(
            args.project.resolve(),
            execute=args.execute,
            render_preview_png=args.render_preview_png,
            require_upstream_review=getattr(args, "require_upstream_review", False),
            regen_cover=getattr(args, "regen_cover", False),
            regen_images=getattr(args, "regen_images", False),
            image_mode=getattr(args, "image_mode", "auto"),
            session=session,
        )
    if args.cmd == "verify":
        return cmd_verify(args.project.resolve(), args.url)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
