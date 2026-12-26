#!/usr/bin/env python3
"""Unified end-to-end Juejin (掘金) delivery pipeline for X-SuperPlay.

Runs the complete fail-closed chain from a reviewed project directory:
  brief.json + article.md -> shared brief/account/upstream gate
  -> deterministic audit & de-AI lint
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

from contentops.graphic import browser_runtime, image_router  # noqa: E402
from contentops.platforms import account_profiles, delivery_gate, draft_attempts, graphic_brief  # noqa: E402
from contentops.platforms.juejin_delivery import (  # noqa: E402
    DEFAULT_PROFILE_DIR,
    extract_local_markdown_images,
    probe_juejin_login,
    push_juejin_draft,
    readback_juejin_draft,
    render_juejin_preview_html,
    validate_juejin_package,
)

SCHEMA = "contentops.juejin-deliver/v1"
PLATFORM = "juejin"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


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
    graphic_brief.write_delivery_receipt(project_dir / "juejin-delivery-receipt.json", payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 2


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", default="", help="Project directory containing brief.json & article.md")
    parser.add_argument("--cover", default="", help="Cover PNG path (defaults to assets/cover-16x9.png)")
    parser.add_argument("--regen-cover", action="store_true", help="Render 1600x900 Swiss-editorial cover from brief.json")
    parser.add_argument("--regen-images", action="store_true",
                        help="Regenerate local inline Markdown images via the unified image pipeline")
    parser.add_argument("--image-mode", choices=("auto", "pure-ai", "html"), default="auto",
                        help="Image pipeline routing mode (auto | pure-ai | html)")
    parser.add_argument("--preview-png", action="store_true", help="Also capture preview.png of rendered preview.html")
    parser.add_argument("--login", action="store_true",
                        help="Open headed Chromium with the isolated Juejin profile for manual login")
    parser.add_argument("--hold", type=int, default=300,
                        help="Seconds to keep the --login browser window open (default: 300)")
    parser.add_argument("--probe", action="store_true", help="Probe Juejin login state without writing a draft")
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Require approved pre-copy research + delivery copy review")
    parser.add_argument("--execute", action="store_true", help="Push complete draft to Juejin and verify via readback")
    parser.add_argument("--reconcile-draft", default="",
                        help="Read back an existing manually-reconciled draft URL (no push) and write a "
                             "DRAFT_VERIFIED receipt; requires --execute")
    parser.add_argument("--profile", default="",
                        help="Persistent browser profile directory (defaults to the account's isolated profile)")
    parser.add_argument("--account", default="",
                        help="Account slug for --login/--probe without a project (selects its isolated profile)")
    parser.add_argument("--expect-account", default="",
                        help="Expected platform account alias; refuse --execute when the logged-in account differs")
    args = parser.parse_args(argv)

    if (args.regen_cover or args.regen_images) and not args.execute:
        parser.error("image generation is not allowed in preview mode; use scripts/graphic_image.py generate")
    if args.reconcile_draft and not args.execute:
        parser.error("--reconcile-draft requires --execute (it writes a verified receipt but never pushes)")

    def _resolve_profile(value: str, account: str) -> Path:
        if str(value or "").strip():
            return Path(value).expanduser().resolve()
        if str(account or "").strip():
            return account_profiles.juejin_profile_dir(account.strip())
        return DEFAULT_PROFILE_DIR

    profile_dir = _resolve_profile(args.profile, args.account)
    if args.login:
        from playwright.sync_api import sync_playwright
        from contentops.graphic.browser_runtime import ensure_playwright_browsers_path, resolve_chromium_executable
        import time as _time

        profile_dir.mkdir(parents=True, exist_ok=True)
        ensure_playwright_browsers_path()
        launch_kwargs: dict[str, Any] = {"headless": False, "viewport": {"width": 1400, "height": 900}}
        exe = resolve_chromium_executable()
        if exe:
            launch_kwargs["executable_path"] = exe
        print(f"profile : {profile_dir}", flush=True)
        print("请在弹出窗口完成掘金登录，登录后关闭窗口即可（或等待超时）。", flush=True)
        with sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(str(profile_dir), **launch_kwargs)
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.goto("https://juejin.cn/login", wait_until="domcontentloaded", timeout=30_000)
                deadline = _time.time() + max(5, int(args.hold))
                while _time.time() < deadline and ctx.pages:
                    _time.sleep(1)
            except KeyboardInterrupt:
                pass
            finally:
                try:
                    ctx.close()
                except Exception:  # noqa: BLE001
                    pass
        probe_res = probe_juejin_login(profile_dir)
        print(json.dumps(probe_res, ensure_ascii=False, indent=2))
        return 0 if probe_res.get("ok") else 2

    if args.probe and (not args.project or not (Path(args.project).expanduser().resolve() / "brief.json").is_file()):
        probe_res = probe_juejin_login(profile_dir)
        identity_ok = True
        if probe_res.get("ok") and args.expect_account.strip():
            identity_ok = account_profiles.juejin_identity_matches(
                args.account.strip() or "x-superplay-1024",
                args.expect_account.strip(),
                probe_res,
            )
            probe_res["identity_match"] = identity_ok
            probe_res["expected_account"] = args.expect_account.strip()
        print(json.dumps(probe_res, ensure_ascii=False, indent=2))
        return 0 if probe_res.get("ok") and identity_ok else 2

    if not args.project:
        parser.error("--project is required unless --login or --probe is specified")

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
    account_slug = brief_validation.account_slug or str(brief.get("account_slug") or "x-superplay-1024").strip()
    profile_dir = _resolve_profile(args.profile, args.account or account_slug)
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

    if args.regen_images:
        image_router.ensure_inline_images(
            PLATFORM,
            project_dir=project_dir,
            brief=brief,
            md_text=md_text,
            regen=True,
            mode=args.image_mode,
        )

    title = str(brief.get("title") or "").strip()
    category = str(brief.get("category") or "").strip()
    tags = [str(t).strip() for t in (brief.get("tags") or []) if str(t).strip()]
    digest = str(brief.get("digest") or brief.get("summary") or "").strip()

    validation = validate_juejin_package(
        title=title,
        body=md_text,
        category=category,
        tags=tags,
        digest=digest,
        project_dir=project_dir,
    )
    claim = bool(brief.get("publish_authorized"))
    if not validation.ok:
        gate = delivery_gate.authorize_delivery(
            PLATFORM,
            blockers=list(validation.blockers),
            publish_authorized_claim=claim,
            mode="draft",
        )
        return _fail(
            "validation_gate",
            "掘金内容门禁未通过",
            project_dir,
            {"validation": validation.as_dict(), "gate": gate.to_dict()},
            account_slug=account_slug,
            gate=gate.to_dict(),
            upstream_gate=upstream_gate,
            warnings=brief_warnings + list(validation.warnings),
        )

    gate = delivery_gate.authorize_delivery(
        PLATFORM,
        blockers=list(validation.blockers),
        publish_authorized_claim=claim,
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
            warnings=brief_warnings + list(validation.warnings),
        )

    cover_path = Path(args.cover).expanduser().resolve() if args.cover else (project_dir / "assets" / "cover-16x9.png")
    juejin_assets = []
    for ref in extract_local_markdown_images(md_text):
        asset = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        juejin_assets.append(asset.resolve())

    def _attempt_precheck() -> int | None:
        if not args.execute or args.reconcile_draft:
            return None
        existing = draft_attempts.existing_attempt_outcome(
            platform=PLATFORM,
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
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                warnings=brief_warnings,
            )
        return None

    prechecked = False
    if args.execute and cover_path.is_file():
        blocked = _attempt_precheck()
        if blocked is not None:
            return blocked
        prechecked = True

    if args.regen_cover:
        image_router.ensure_cover(
            PLATFORM,
            project_dir=project_dir,
            brief=brief,
            cover_path=cover_path,
            regen=bool(args.regen_cover),
            mode=args.image_mode,
        )
    if not cover_path.is_file():
        return _fail(
            "cover_check",
            f"缺少 16:9 封面图: {cover_path}",
            project_dir,
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings,
        )

    image_evidence = graphic_brief.image_review_evidence(project_dir, brief)
    if not image_evidence.get("ok"):
        return _fail(
            "image_review", "; ".join(image_evidence.get("blockers") or ["IMAGE_VISUAL_REVIEW_REQUIRED"]),
            project_dir, {"image_evidence": image_evidence}, account_slug=account_slug,
            gate=gate_dict, upstream_gate=upstream_gate, warnings=brief_warnings,
        )

    if args.execute and not prechecked:
        blocked = _attempt_precheck()
        if blocked is not None:
            return blocked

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
        browser_runtime.ensure_playwright_browsers_path()
        from playwright.sync_api import sync_playwright

        preview_png_path = project_dir / "preview.png"
        with sync_playwright() as pw:
            browser = browser_runtime.launch_chromium(pw, headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            page.set_content(preview_html)
            page.screenshot(path=str(preview_png_path), full_page=True)
            browser.close()

    if not args.execute:
        probe_res = probe_juejin_login(profile_dir) if args.probe else None
        if args.probe and not (probe_res or {}).get("ok"):
            return _fail(
                "probe",
                "掘金登录态探测失败",
                project_dir,
                {"probe": probe_res},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                warnings=brief_warnings,
            )
        from contentops.platforms import platform_audit

        result = graphic_brief.receipt_envelope(
            PLATFORM,
            schema=SCHEMA,
            status="DRY_RUN_READY",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings + list(validation.warnings),
            extra={
                "title": title,
                "category": category,
                "tags": tags,
                "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                "preview_html": graphic_brief.relative_ref(preview_html_path, project_dir),
                "preview_png": graphic_brief.relative_ref(preview_png_path, project_dir),
                "validation": validation.as_dict(),
                "copy_style": platform_audit.audit_copy_style(md_text, account_slug=account_slug),
                "probe": probe_res,
                "schema_state": brief_validation.schema_state,
            },
        )
        result = graphic_brief.sanitize_receipt(result, project_dir)
        graphic_brief.write_delivery_receipt(project_dir / "juejin-delivery-receipt.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    probe_res = probe_juejin_login(profile_dir)
    if not probe_res.get("ok"):
        return _fail(
            "probe",
            "掘金登录态不可用，无法写入草稿",
            project_dir,
            {"probe": probe_res},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings,
        )
    expected_account = args.expect_account.strip()
    if upstream.get("required") and not expected_account:
        expected_account = account_profiles.expected_identity(account_slug, PLATFORM)
    if (expected_account or upstream.get("required")) and not account_profiles.juejin_identity_matches(
        account_slug, expected_account, probe_res
    ):
        return _fail(
            "account_identity",
            f"当前掘金登录账号与期望不一致: expected={expected_account!r} "
            f"observed={probe_res.get('user_name')!r}",
            project_dir,
            {"probe": probe_res,
             "identity": {"expected": expected_account,
                          "observed": probe_res.get("user_name") or ""}},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings,
        )

    readback_png = project_dir / "juejin-draft-readback.png"

    if args.reconcile_draft:
        existing = draft_attempts.existing_attempt_outcome(
            platform=PLATFORM, account=account_slug, article=md_path, title=title,
            cover=cover_path, assets=juejin_assets,
        )
        if not existing or existing.get("status") != "manually_reconciled":
            return _fail(
                "reconcile", "只能对已人工对账(manually_reconciled)的草稿回读补回执；未发现对应记录",
                project_dir, {"attempt": existing}, account_slug=account_slug, gate=gate_dict,
                upstream_gate=upstream_gate, warnings=brief_warnings,
            )
        readback = readback_juejin_draft(
            draft_url=args.reconcile_draft, title=title, md_text=md_text,
            profile_dir=profile_dir, readback_screenshot=readback_png,
        )
        if not readback.get("ok"):
            return _fail(
                "reconcile_readback", "对账草稿回读校验未通过", project_dir,
                {"readback": readback}, account_slug=account_slug, gate=gate_dict,
                upstream_gate=upstream_gate, warnings=brief_warnings,
            )
        summary = graphic_brief.receipt_envelope(
            PLATFORM, schema=SCHEMA, status="DRAFT_VERIFIED", account_slug=account_slug,
            gate=gate_dict, upstream_gate=upstream_gate,
            warnings=brief_warnings + list(validation.warnings),
            extra={
                "reviewed_semantic_sha256": graphic_brief.reviewed_semantic_sha256(upstream),
                "content_id": brief.get("content_id"),
                "user_name": probe_res.get("user_name"),
                "draft_id": readback.get("draft_id"),
                "draft_url": readback.get("draft_url"),
                "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                "preview_html": graphic_brief.relative_ref(preview_html_path, project_dir),
                "readback_screenshot": graphic_brief.relative_ref(readback_png, project_dir),
                "readback": {**(readback.get("readback") or {}), "ok": True},
                "readback_check": {"ok": True, "source": "reconciled_existing_draft"},
                "reconciled_from_attempt": existing.get("attempt_id"),
                "validation": validation.as_dict(),
            },
        )
        summary = graphic_brief.sanitize_receipt(summary, project_dir)
        graphic_brief.write_delivery_receipt(project_dir / "juejin-delivery-receipt.json", summary)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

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
        platform=PLATFORM,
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
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings,
        )
    push_res = submitted
    if not push_res.get("ok"):
        return _fail(
            "readback_verify",
            "掘金草稿回读校验未通过",
            project_dir,
            {"push": push_res},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=brief_warnings,
        )

    summary = graphic_brief.receipt_envelope(
        PLATFORM,
        schema=SCHEMA,
        status="DRAFT_VERIFIED",
        account_slug=account_slug,
        gate=gate_dict,
        upstream_gate=upstream_gate,
        warnings=brief_warnings + list(validation.warnings),
        extra={
            "reviewed_semantic_sha256": graphic_brief.reviewed_semantic_sha256(upstream),
            "content_id": brief.get("content_id"),
            "user_name": probe_res.get("user_name"),
            "draft_id": push_res.get("draft_id"),
            "draft_url": push_res.get("draft_url"),
            "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
            "preview_html": graphic_brief.relative_ref(preview_html_path, project_dir),
            "readback_screenshot": graphic_brief.relative_ref(readback_png, project_dir),
            "uploaded_images": push_res.get("uploaded_images", []),
            "readback": push_res.get("readback"),
            "validation": validation.as_dict(),
        },
    )
    summary = graphic_brief.sanitize_receipt(summary, project_dir)
    graphic_brief.write_delivery_receipt(project_dir / "juejin-delivery-receipt.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
