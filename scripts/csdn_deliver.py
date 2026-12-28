#!/usr/bin/env python3
"""Unified end-to-end CSDN delivery pipeline.

Runs the complete automated chain from a reviewed project directory:
  brief.json + article.md -> hard gates (evidence, anti-AI-slop, code fences,
  16:9 cover, inline images) -> preview-csdn.html (+ PNG screenshot)
  -> csdn-sync.md -> wechatsync bridge probe & draft push
  -> Playwright CSDN editor readback verification + screenshot

Never publishes directly; stops at a verified CSDN platform draft.

Usage:
    python scripts/csdn_deliver.py --project projects/<slug> --regen-cover --render-preview
    python scripts/csdn_deliver.py --project projects/<slug> --execute
"""

from __future__ import annotations

import argparse
import base64
import json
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
from contentops.graphic.csdn_theme import render_csdn_preview_html  # noqa: E402
from contentops.platforms.csdn_delivery import (  # noqa: E402
    prepare_csdn_sync_markdown,
    validate_csdn_package,
    verify_csdn_draft_readback,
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
    TOKEN_FILE,
    bridge_session,
    ensure_playwright_browsers_path,
    ensure_supported_extension,
    parse_sync_result,
    preupload_images,
    run_cli,
)

SCHEMA = "contentops.csdn-deliver/v1"
PLATFORM = "csdn"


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
        flush=True,
    ).returncode


def _render_cover_if_needed(
    *,
    project_dir: Path,
    brief: dict[str, Any],
    cover_path: Path,
    inline_refs: list[str],
    regen: bool,
    mode: str = "auto",
) -> None:
    del inline_refs  # kept in signature for backwards compatibility with tests
    image_router.ensure_cover(
        PLATFORM,
        project_dir=project_dir,
        brief=brief,
        cover_path=cover_path,
        regen=regen,
        mode=mode,
    )


def _deliver(
    *,
    project_dir: Path,
    cover: str = "",
    regen_cover: bool = False,
    regen_images: bool = False,
    image_mode: str = "auto",
    render_preview: bool = False,
    execute: bool = False,
    attach: bool = False,
    login_hold: int = 0,
    timeout: str = "60000",
    require_upstream_review: bool = False,
    session: dict[str, Any] | None = None,
    emit: bool = True,
) -> delivery_runner.DeliveryResult:
    project_dir = Path(project_dir).expanduser().resolve()
    pre = delivery_runner.run_preflight(
        project_dir,
        PLATFORM,
        require_upstream=require_upstream_review,
        split_account_blockers=True,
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
            flush=True,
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
            flush=True,
        )

    cover_path = Path(cover).expanduser().resolve() if cover else (project_dir / "assets" / "cover-16x9.png")

    from contentops.platforms.csdn_delivery import extract_image_refs
    inline_refs = extract_image_refs(md_text)

    # Content gates run before any cover render / Playwright. Cover checks are
    # deferred until after the cover exists (or was supplied).
    cover_will_render = bool(regen_cover)
    pre_check = validate_csdn_package(
        project_dir=project_dir,
        brief=brief,
        md_text=md_text,
        cover_path=cover_path,
        require_cover=not cover_will_render,
    )
    gate = delivery_runner.authorize_delivery(
        PLATFORM,
        blockers=list(pre_check.blockers),
        publish_authorized_claim=claim,
        mode="draft",
    )
    gate_dict = gate.to_dict()
    if pre_check.blockers:
        return _fail_res(
            "hard_gate",
            "CSDN 前置硬门禁未通过",
            {"blockers": pre_check.blockers, "warnings": pre_check.warnings, "gate": gate_dict},
            gate=gate_dict,
            warnings=brief_warnings + list(pre_check.warnings),
        )
    if not gate.allowed:
        return _fail_res(
            "delivery_gate",
            "; ".join(gate.reasons),
            {"gate": gate_dict},
            gate=gate_dict,
            warnings=brief_warnings + list(pre_check.warnings),
        )

    title = str(brief["title"]).strip()
    digest = str(brief["digest"]).strip()
    category = str(brief["category"]).strip()
    tags = [str(t).strip() for t in brief["tags"] if str(t).strip()]

    sync_md_path = prepare_csdn_sync_markdown(
        project_dir=project_dir,
        title=title,
        md_text=md_text,
    )

    csdn_assets = []
    for ref in pre_check.images:
        if ref.startswith(("http://", "https://", "data:")):
            continue
        asset = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        csdn_assets.append(asset.resolve())

    def _attempt_precheck() -> delivery_runner.DeliveryResult | None:
        if not execute:
            return None
        existing = delivery_runner.check_existing_attempt(
            platform=PLATFORM,
            account=account_slug,
            article=sync_md_path,
            title=title,
            cover=cover_path,
            assets=csdn_assets,
        )
        if existing:
            return _fail_res(
                "draft_attempt",
                str(existing.get("reason") or existing.get("status")),
                {"attempt": existing},
                gate=gate_dict,
            )
        return None

    # Gate + attempt precheck happen before the cover renderer can import
    # Playwright or write anything.
    prechecked = False
    if execute and cover_path.is_file():
        blocked = _attempt_precheck()
        if blocked is not None:
            return blocked
        prechecked = True

    if regen_images:
        image_router.ensure_inline_images(
            PLATFORM,
            project_dir=project_dir,
            brief=brief,
            md_text=md_text,
            regen=True,
            mode=image_mode,
        )

    if regen_cover:
        _render_cover_if_needed(
            project_dir=project_dir,
            brief=brief,
            cover_path=cover_path,
            inline_refs=inline_refs,
            regen=regen_cover,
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
            publish_authorized_claim=claim,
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

    check = (
        pre_check
        if not assets_changed
        else validate_csdn_package(
            project_dir=project_dir,
            brief=brief,
            md_text=md_text,
            cover_path=cover_path,
        )
    )
    if not check.ok:
        gate2 = delivery_runner.authorize_delivery(
            PLATFORM,
            blockers=list(check.blockers),
            publish_authorized_claim=claim,
            mode="draft",
        )
        return _fail_res(
            "hard_gate",
            "CSDN 前置硬门禁未通过",
            {"blockers": check.blockers, "warnings": check.warnings, "gate": gate2.to_dict()},
            gate=gate2.to_dict(),
            warnings=brief_warnings + list(check.warnings),
        )

    if execute and not prechecked:
        blocked = _attempt_precheck()
        if blocked is not None:
            return blocked

    sync_md_text = sync_md_path.read_text(encoding="utf-8")

    # Local visual preview HTML (+ optional Playwright screenshot)
    deliveries_dir = project_dir / "deliveries"
    deliveries_dir.mkdir(parents=True, exist_ok=True)
    preview_html_path = deliveries_dir / "preview-csdn.html"
    preview_html = render_csdn_preview_html(
        account_slug=account_slug,
        title=title,
        digest=digest,
        tags=tags,
        category=category,
        md_text=sync_md_text,
        cover_src=cover_path.resolve().as_uri(),
        base_href=project_dir.resolve().as_uri().rstrip("/") + "/",
    )
    preview_html_path.write_text(preview_html, encoding="utf-8")

    preview_png_path: Path | None = None
    if render_preview:
        from playwright.sync_api import sync_playwright

        preview_png_path = deliveries_dir / "preview-csdn-desktop.png"
        ensure_playwright_browsers_path()
        with sync_playwright() as pw:
            browser = browser_runtime.launch_chromium(pw, headless=True)
            try:
                page = browser.new_page(viewport={"width": 1080, "height": 1440})
                page.goto(preview_html_path.resolve().as_uri())
                page.screenshot(path=str(preview_png_path), full_page=True)
            finally:
                browser.close()

    if not execute:
        return delivery_runner.write_success_receipt(
            PLATFORM,
            project_dir,
            schema=SCHEMA,
            status="DRY_RUN_READY",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings + list(check.warnings),
            preflight=preflight,
            image_evidence=image_evidence,
            emit=emit,
            flush=True,
            extra={
                "title": title,
                "category": category,
                "tags": tags,
                "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                "cover_size": list(check.cover_size) if check.cover_size else None,
                "inline_images": check.images,
                "sync_markdown": graphic_brief.relative_ref(sync_md_path, project_dir),
                "preview_html": graphic_brief.relative_ref(preview_html_path, project_dir),
                "preview_png": graphic_brief.relative_ref(preview_png_path, project_dir),
                "schema_state": brief_validation.schema_state,
                "copy_style": preflight.copy_style_audit,
            },
        )

    import contextlib as _ctx

    if attach:
        try:
            ensure_supported_extension()
        except BridgeError as exc:
            return _fail_res("extension_version", str(exc), gate=gate_dict)

    @_ctx.contextmanager
    def _session():
        if session is not None:
            yield session
        elif attach:
            cached = TOKEN_FILE.read_text(encoding="utf-8").strip() if TOKEN_FILE.is_file() else ""
            yield {"token": cached, "ext_id": "", "context": None}
        else:
            try:
                from playwright.sync_api import sync_playwright
            except ModuleNotFoundError as exc:
                raise RuntimeError("PLAYWRIGHT_MISSING") from exc
            ensure_playwright_browsers_path()
            open_url = "https://passport.csdn.net/login" if login_hold else "about:blank"
            with sync_playwright() as pw:
                profile_dir = account_profiles.wechatsync_profile_dir(account_slug) if account_slug else None
                with bridge_session(pw, open_url=open_url, profile_dir=profile_dir) as active:
                    yield active

    try:
        with _session() as active_session:
            if login_hold:
                print(f"HOLDING {login_hold}s — 请在打开的浏览器窗口中登录目标 CSDN 账号", flush=True)
                time.sleep(login_hold)

            if upstream.get("required"):
                from contentops.platforms.wcs_bridge import require_delivery_account

                require_delivery_account(active_session, PLATFORM, account_slug)
            token = active_session["token"]
            upload_md_path = sync_md_path
            if csdn_assets:
                up = preupload_images(
                    csdn_assets,
                    platform=PLATFORM,
                    token=token,
                    retries=3,
                    expected_host_substrings=("csdnimg.cn", "csdn.net"),
                )
                if not up.get("ok"):
                    return _fail_res(
                        "image_preupload",
                        "CSDN 正文图片预上传失败；已阻止推送避免裂图",
                        {"upload": up},
                        gate=gate_dict,
                    )
                uploaded_md = sync_md_text
                substitutions = []
                for ref in check.images:
                    if ref.startswith(("http://", "https://", "data:")):
                        continue
                    abs_key = str((Path(ref) if Path(ref).is_absolute() else (project_dir / ref)).resolve())
                    cdn_url = up["uploads"].get(abs_key, "")
                    if cdn_url:
                        substitutions.append((f"]({ref})", f"]({cdn_url})"))
                        uploaded_md = uploaded_md.replace(*substitutions[-1])
                upload_md_path = project_dir / "csdn-sync.upload.md"
                upload_md_path.write_text(uploaded_md, encoding="utf-8")
                delivery_gate.register_transport_file(PLATFORM, sync_md_path, upload_md_path, substitutions)

            argv_cli = [
                "sync",
                str(upload_md_path.resolve()),
                "-p",
                "csdn",
                "--title",
                title,
                "--cover",
                str(cover_path.resolve()),
            ]

            def _send_csdn() -> dict[str, Any]:
                return run_cli(argv_cli, timeout_ms=int(timeout), token=token)

            submitted = draft_attempts.submit_platform_draft_once(
                platform=PLATFORM,
                account=account_slug,
                article=sync_md_path,
                title=title,
                cover=cover_path,
                assets=csdn_assets,
                send=_send_csdn,
            )
            if isinstance(submitted, dict) and "attempt_id" in submitted:
                return _fail_res(
                    "draft_attempt",
                    str(submitted.get("reason") or submitted.get("status")),
                    {"attempt": submitted},
                    gate=gate_dict,
                )
            out = submitted
            parsed = parse_sync_result(out["stdout"])
            retried = False

            if not (parsed["ok"] and parsed["url"]):
                return _fail_res(
                    "sync_push",
                    parsed["reason"] or "wechatsync 推送 CSDN 草稿失败",
                    {
                        "bridge_connected": out["bridge_connected"],
                        "retried_once": retried,
                        "stdout_tail": out["stdout"].strip().splitlines()[-10:],
                        "stderr_tail": out["stderr"].strip().splitlines()[-10:],
                    },
                    gate=gate_dict,
                )

            readback: dict[str, Any] = {"ok": False, "skipped": True}
            if active_session.get("context") is not None:
                local_img_count = sum(1 for r in check.images if not r.startswith("http"))
                readback = verify_csdn_draft_readback(
                    active_session["context"],
                    draft_url=parsed["url"],
                    expected_title=title,
                    screenshot_path=deliveries_dir / "csdn-draft-readback.png",
                    expected_min_images=local_img_count,
                    cover_path=cover_path,
                )
                if not readback.get("ok"):
                    return _fail_res(
                        "readback_verify",
                        "CSDN 草稿后台回读核验未通过",
                        {"draft_url": parsed["url"], "readback": readback},
                        gate=gate_dict,
                    )

            verified = bool(readback.get("ok")) and not readback.get("skipped")
            status = "DRAFT_VERIFIED" if verified else "DRAFT_UNVERIFIED"
            extra: dict[str, Any] = {
                "reviewed_semantic_sha256": graphic_brief.reviewed_semantic_sha256(upstream),
                "content_id": brief.get("content_id"),
                "title": title,
                "category": category,
                "tags": tags,
                "draft_url": parsed["url"],
                "retried_once": retried,
                "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                "inline_images": check.images,
                "sync_markdown": graphic_brief.relative_ref(sync_md_path, project_dir),
                "preview_html": graphic_brief.relative_ref(preview_html_path, project_dir),
                "readback": readback,
                "verified": verified,
            }
            if not verified:
                extra["note"] = (
                    "--attach 跳过回读；草稿状态未核验，不能声明 DRAFT_VERIFIED"
                    if readback.get("skipped") else "回读未通过"
                )
            return delivery_runner.write_success_receipt(
                PLATFORM,
                project_dir,
                schema=SCHEMA,
                status=status,
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                warnings=brief_warnings + list(check.warnings),
                preflight=preflight,
                image_evidence=image_evidence,
                emit=emit,
                flush=True,
                returncode=0 if verified else 2,
                extra=extra,
            )
    except RuntimeError as exc:
        if str(exc) == "PLAYWRIGHT_MISSING":
            return _fail_res("playwright", "Playwright 未安装", gate=gate_dict)
        raise
    except BridgeError as exc:
        return _fail_res("bridge", str(exc), gate=gate_dict)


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
    parser.add_argument("--project", required=True, help="Project directory with brief.json & article.md")
    parser.add_argument("--cover", default="", help="Optional 16:9 cover PNG path (defaults to assets/cover-16x9.png)")
    parser.add_argument("--regen-cover", action="store_true", help="Regenerate 1600x900 cover via unified image_router (codex -> minimax -> html)")
    parser.add_argument("--regen-images", action="store_true", help="Regenerate inline Markdown images via unified image_router")
    parser.add_argument("--image-mode", choices=("auto", "pure-ai", "html"), default="auto",
                        help="Image generation mode for image_router")
    parser.add_argument("--render-preview", action="store_true", help="Capture preview-csdn-desktop.png via Playwright")
    parser.add_argument("--execute", action="store_true", help="Push draft via wechatsync and run backend readback")
    parser.add_argument("--attach", action="store_true", help="Reuse already running wechatsync browser bridge")
    parser.add_argument("--login-hold", type=int, default=0, help="If CSDN is not logged in, open login page and hold N seconds")
    parser.add_argument("--timeout", default="60000", help="wechatsync CLI timeout in ms")
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Require approved pre-copy research + delivery copy review")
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
        render_preview=args.render_preview,
        execute=args.execute,
        attach=args.attach,
        login_hold=args.login_hold,
        timeout=args.timeout,
        require_upstream_review=args.require_upstream_review,
        session=session,
        emit=True,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
