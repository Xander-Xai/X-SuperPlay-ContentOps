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

from contentops.graphic import browser_runtime, image_router  # noqa: E402
from contentops.graphic.csdn_theme import render_csdn_preview_html  # noqa: E402
from contentops.platforms.csdn_delivery import (  # noqa: E402
    prepare_csdn_sync_markdown,
    validate_csdn_package,
    verify_csdn_draft_readback,
)
from contentops.platforms import delivery_gate, draft_attempts, graphic_brief  # noqa: E402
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
    (project_dir / "csdn-delivery-receipt.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
    return 2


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


def main(argv: list[str] | None = None, *, session: dict[str, Any] | None = None) -> int:
    _configure_stdio()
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
    claim = bool(brief.get("publish_authorized"))

    account_codes = {"ACCOUNT_NOT_ALLOWED", "ACCOUNT_DNA_MISSING", "ACCOUNT_REQUIRED"}
    if brief_validation.blockers:
        gate = delivery_gate.authorize_delivery(
            PLATFORM,
            blockers=list(brief_validation.blockers) + list(upstream.get("blockers") or []),
            publish_authorized_claim=claim,
            mode="draft",
        )
        gate_dict = gate.to_dict()
        account_problems = [
            item for item in brief_validation.blockers
            if item.split(":", 1)[0] in account_codes
        ]
        other_problems = [
            item for item in brief_validation.blockers if item not in account_problems
        ]
        if account_problems:
            return _fail(
                "account_check",
                "; ".join(account_problems),
                project_dir,
                {"blockers": brief_validation.blockers,
                 "schema_state": brief_validation.schema_state},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                warnings=brief_warnings,
            )
        return _fail(
            "brief_check",
            "; ".join(other_problems or brief_validation.blockers),
            project_dir,
            {"blockers": brief_validation.blockers,
             "schema_state": brief_validation.schema_state},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings,
        )
    if not upstream.get("ok"):
        gate = delivery_gate.authorize_delivery(
            PLATFORM,
            blockers=list(upstream.get("blockers") or []),
            publish_authorized_claim=claim,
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
    cover_path = Path(args.cover).expanduser().resolve() if args.cover else (project_dir / "assets" / "cover-16x9.png")

    from contentops.platforms.csdn_delivery import extract_image_refs
    inline_refs = extract_image_refs(md_text)

    # Content gates run before any cover render / Playwright. Cover checks are
    # deferred until after the cover exists (or was supplied).
    cover_will_render = bool(args.regen_cover)
    pre_check = validate_csdn_package(
        project_dir=project_dir,
        brief=brief,
        md_text=md_text,
        cover_path=cover_path,
        require_cover=not cover_will_render,
    )
    gate = delivery_gate.authorize_delivery(
        PLATFORM,
        blockers=list(pre_check.blockers),
        publish_authorized_claim=claim,
        mode="draft",
    )
    gate_dict = gate.to_dict()
    if pre_check.blockers:
        return _fail(
            "hard_gate",
            "CSDN 前置硬门禁未通过",
            project_dir,
            {"blockers": pre_check.blockers, "warnings": pre_check.warnings,
             "gate": gate_dict},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings + list(pre_check.warnings),
        )
    if not gate.allowed:
        return _fail(
            "delivery_gate",
            "; ".join(gate.reasons),
            project_dir,
            {"gate": gate_dict},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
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

    def _attempt_precheck() -> int | None:
        if not args.execute:
            return None
        existing = draft_attempts.existing_attempt_outcome(
            platform=PLATFORM,
            account=account_slug,
            article=sync_md_path,
            title=title,
            cover=cover_path,
            assets=csdn_assets,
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

    # Gate + attempt precheck happen before the cover renderer can import
    # Playwright or write anything.
    prechecked = False
    if args.execute and cover_path.is_file():
        blocked = _attempt_precheck()
        if blocked is not None:
            return blocked
        prechecked = True

    if args.regen_images:
        image_router.ensure_inline_images(
            PLATFORM,
            project_dir=project_dir,
            brief=brief,
            md_text=md_text,
            regen=True,
            mode=args.image_mode,
        )

    if args.regen_cover:
        _render_cover_if_needed(
            project_dir=project_dir,
            brief=brief,
            cover_path=cover_path,
            inline_refs=inline_refs,
            regen=args.regen_cover,
            mode=args.image_mode,
        )

    image_evidence = graphic_brief.image_review_evidence(project_dir, brief, actual_cover=cover_path)
    if not image_evidence.get("ok"):
        return _fail(
            "image_review", "; ".join(image_evidence.get("blockers") or ["IMAGE_VISUAL_REVIEW_REQUIRED"]),
            project_dir, {"image_evidence": image_evidence}, account_slug=account_slug,
            gate=gate_dict, upstream_gate=upstream_gate, warnings=brief_warnings,
        )

    check = validate_csdn_package(
        project_dir=project_dir,
        brief=brief,
        md_text=md_text,
        cover_path=cover_path,
    )
    if not check.ok:
        gate2 = delivery_gate.authorize_delivery(
            PLATFORM,
            blockers=list(check.blockers),
            publish_authorized_claim=claim,
            mode="draft",
        )
        return _fail(
            "hard_gate",
            "CSDN 前置硬门禁未通过",
            project_dir,
            {"blockers": check.blockers, "warnings": check.warnings,
             "gate": gate2.to_dict()},
            account_slug=account_slug,
            gate=gate2.to_dict(),
            upstream_gate=upstream_gate,
            warnings=brief_warnings + list(check.warnings),
        )

    if args.execute and not prechecked:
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
    if args.render_preview:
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

    if not args.execute:
        from contentops.platforms import platform_audit

        receipt = graphic_brief.receipt_envelope(
            PLATFORM,
            schema=SCHEMA,
            status="DRY_RUN_READY",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings + list(check.warnings),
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
                "copy_style": platform_audit.audit_copy_style(md_text, account_slug=account_slug),
            },
        )
        receipt = graphic_brief.sanitize_receipt(receipt, project_dir)
        (project_dir / "csdn-delivery-receipt.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(receipt, ensure_ascii=False, indent=2), flush=True)
        return 0

    import contextlib as _ctx

    if args.attach:
        try:
            ensure_supported_extension()
        except BridgeError as exc:
            return _fail(
                "extension_version", str(exc), project_dir,
                account_slug=account_slug, gate=gate_dict,
                upstream_gate=upstream_gate, warnings=brief_warnings,
            )

    @_ctx.contextmanager
    def _session():
        if session is not None:
            yield session
        elif args.attach:
            cached = TOKEN_FILE.read_text(encoding="utf-8").strip() if TOKEN_FILE.is_file() else ""
            yield {"token": cached, "ext_id": "", "context": None}
        else:
            try:
                from playwright.sync_api import sync_playwright
            except ModuleNotFoundError as exc:
                raise RuntimeError("PLAYWRIGHT_MISSING") from exc
            ensure_playwright_browsers_path()
            open_url = "https://passport.csdn.net/login" if args.login_hold else "about:blank"
            with sync_playwright() as pw:
                with bridge_session(pw, open_url=open_url) as active:
                    yield active

    try:
        with _session() as active_session:
                if args.login_hold:
                    print(f"HOLDING {args.login_hold}s — 请在打开的浏览器窗口中登录目标 CSDN 账号", flush=True)
                    time.sleep(args.login_hold)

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
                        return _fail(
                            "image_preupload",
                            "CSDN 正文图片预上传失败；已阻止推送避免裂图",
                            project_dir,
                            {"upload": up},
                            account_slug=account_slug, gate=gate_dict,
                            upstream_gate=upstream_gate, warnings=brief_warnings,
                        )
                    sync_md_text = sync_md_path.read_text(encoding="utf-8")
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
                    return run_cli(argv_cli, timeout_ms=int(args.timeout), token=token)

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
                    return _fail(
                        "draft_attempt",
                        str(submitted.get("reason") or submitted.get("status")),
                        project_dir,
                        {"attempt": submitted},
                        account_slug=account_slug, gate=gate_dict,
                        upstream_gate=upstream_gate, warnings=brief_warnings,
                    )
                out = submitted
                parsed = parse_sync_result(out["stdout"])
                retried = False

                if not (parsed["ok"] and parsed["url"]):
                    return _fail(
                        "sync_push",
                        parsed["reason"] or "wechatsync 推送 CSDN 草稿失败",
                        project_dir,
                        {
                            "bridge_connected": out["bridge_connected"],
                            "retried_once": retried,
                            "stdout_tail": out["stdout"].strip().splitlines()[-10:],
                            "stderr_tail": out["stderr"].strip().splitlines()[-10:],
                        },
                        account_slug=account_slug, gate=gate_dict,
                        upstream_gate=upstream_gate, warnings=brief_warnings,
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
                        return _fail(
                            "readback_verify",
                            "CSDN 草稿后台回读核验未通过",
                            project_dir,
                            {"draft_url": parsed["url"], "readback": readback},
                            account_slug=account_slug, gate=gate_dict,
                            upstream_gate=upstream_gate, warnings=brief_warnings,
                        )

                verified = bool(readback.get("ok")) and not readback.get("skipped")
                status = "DRAFT_VERIFIED" if verified else "DRAFT_UNVERIFIED"
                receipt = graphic_brief.receipt_envelope(
                    PLATFORM,
                    schema=SCHEMA,
                    status=status,
                    account_slug=account_slug,
                    gate=gate_dict,
                    upstream_gate=upstream_gate,
                    warnings=brief_warnings + list(check.warnings),
                    extra={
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
                    },
                )
                if not verified:
                    receipt["note"] = ("--attach 跳过回读；草稿状态未核验，不能声明 DRAFT_VERIFIED"
                                       if readback.get("skipped") else "回读未通过")
                receipt = graphic_brief.sanitize_receipt(receipt, project_dir)
                (project_dir / "csdn-delivery-receipt.json").write_text(
                    json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                print(json.dumps(receipt, ensure_ascii=False, indent=2), flush=True)
                return 0 if verified else 2
    except RuntimeError as exc:
        if str(exc) == "PLAYWRIGHT_MISSING":
            return _fail(
                "playwright", "Playwright 未安装", project_dir,
                account_slug=account_slug, gate=gate_dict, upstream_gate=upstream_gate)
        raise
    except BridgeError as exc:
        return _fail(
            "bridge", str(exc), project_dir,
            account_slug=account_slug, gate=gate_dict, upstream_gate=upstream_gate)


if __name__ == "__main__":
    raise SystemExit(main())
