#!/usr/bin/env python3
"""Unified end-to-end CSDN (x-superplay-1024) delivery pipeline.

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

from contentops.graphic.csdn_theme import render_csdn_cover_html, render_csdn_preview_html  # noqa: E402
from contentops.platforms.csdn_delivery import (  # noqa: E402
    prepare_csdn_sync_markdown,
    validate_csdn_package,
    verify_csdn_draft_readback,
)
from contentops.platforms import delivery_gate, draft_attempts  # noqa: E402
from contentops.platforms.wcs_bridge import (  # noqa: E402
    BridgeError,
    TOKEN_FILE,
    bridge_session,
    ensure_playwright_browsers_path,
    parse_sync_result,
    run_cli,
)

SCHEMA = "contentops.csdn-deliver/v1"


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
        "generated_at": _now(),
        "status": "BLOCKED",
        "failed_stage": stage,
        "reason": reason,
        **(extra or {}),
    }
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
) -> None:
    if not regen and cover_path.is_file():
        return
    cover_path.parent.mkdir(parents=True, exist_ok=True)
    art_uri = ""
    art_ref = str(brief.get("cover_art") or (inline_refs[0] if inline_refs else "")).strip()
    if art_ref:
        art_file = Path(art_ref) if Path(art_ref).is_absolute() else (project_dir / art_ref)
        if art_file.is_file():
            art_uri = "data:image/png;base64," + base64.b64encode(art_file.read_bytes()).decode("ascii")
    cover_html = render_csdn_cover_html(
        title=str(brief.get("cover_title") or brief.get("title") or ""),
        kicker=str(brief.get("cover_kicker") or brief.get("pillar") or "X·超玩 1024 · 工程实测"),
        subtitle=str(brief.get("cover_subtitle") or brief.get("digest") or ""),
        art_uri=art_uri,
    )
    from playwright.sync_api import sync_playwright

    ensure_playwright_browsers_path()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=1)
            page.set_content(cover_html)
            page.screenshot(path=str(cover_path))
        finally:
            browser.close()


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="Project directory with brief.json & article.md")
    parser.add_argument("--cover", default="", help="Optional 16:9 cover PNG path (defaults to assets/cover-16x9.png)")
    parser.add_argument("--regen-cover", action="store_true", help="Render 1600x900 16:9 cover from brief.json")
    parser.add_argument("--render-preview", action="store_true", help="Capture preview-csdn-desktop.png via Playwright")
    parser.add_argument("--execute", action="store_true", help="Push draft via wechatsync and run backend readback")
    parser.add_argument("--attach", action="store_true", help="Reuse already running wechatsync browser bridge")
    parser.add_argument("--login-hold", type=int, default=0, help="If CSDN is not logged in, open login page and hold N seconds")
    parser.add_argument("--timeout", default="60000", help="wechatsync CLI timeout in ms")
    args = parser.parse_args(argv)

    project_dir = Path(args.project).expanduser().resolve()
    brief_path = project_dir / "brief.json"
    md_path = project_dir / "article.md"
    if not brief_path.is_file():
        return _fail("brief_check", f"缺少 brief.json: {brief_path}", project_dir)
    if not md_path.is_file():
        return _fail("markdown_check", f"缺少 article.md: {md_path}", project_dir)

    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    account_slug = str(brief.get("account_slug") or "x-superplay-1024").strip()
    if account_slug != "x-superplay-1024":
        return _fail("account_check", f"当前主链路仅锁定 x-superplay-1024，收到: {account_slug}", project_dir)

    md_text = md_path.read_text(encoding="utf-8")
    cover_path = Path(args.cover).expanduser().resolve() if args.cover else (project_dir / "assets" / "cover-16x9.png")

    from contentops.platforms.csdn_delivery import extract_image_refs
    inline_refs = extract_image_refs(md_text)
    _render_cover_if_needed(
        project_dir=project_dir,
        brief=brief,
        cover_path=cover_path,
        inline_refs=inline_refs,
        regen=args.regen_cover,
    )

    check = validate_csdn_package(
        project_dir=project_dir,
        brief=brief,
        md_text=md_text,
        cover_path=cover_path,
    )
    if not check.ok:
        return _fail(
            "hard_gate",
            "CSDN 前置硬门禁未通过",
            project_dir,
            {"blockers": check.blockers, "warnings": check.warnings},
        )

    if args.execute:
        gate = delivery_gate.authorize_delivery(
            "csdn",
            blockers=list(check.blockers),
            publish_authorized_claim=False,
            mode="draft",
        )
        if not gate.allowed:
            return _fail("delivery_gate", "; ".join(gate.reasons), project_dir, {"gate": gate.to_dict()})

    title = str(brief["title"]).strip()
    digest = str(brief["digest"]).strip()
    category = str(brief["category"]).strip()
    tags = [str(t).strip() for t in brief["tags"] if str(t).strip()]

    sync_md_path = prepare_csdn_sync_markdown(
        project_dir=project_dir,
        title=title,
        md_text=md_text,
    )
    sync_md_text = sync_md_path.read_text(encoding="utf-8")

    # Local visual preview HTML (+ optional Playwright screenshot)
    deliveries_dir = project_dir / "deliveries"
    deliveries_dir.mkdir(parents=True, exist_ok=True)
    preview_html_path = deliveries_dir / "preview-csdn.html"
    preview_html = render_csdn_preview_html(
        title=title,
        digest=digest,
        tags=tags,
        category=category,
        md_text=sync_md_text,
        cover_src=cover_path.resolve().as_uri(),
        base_href=project_dir.resolve().as_uri().rstrip("/") + "/",
    )
    preview_html_path.write_text(preview_html, encoding="utf-8")

    csdn_assets = []
    for ref in check.images:
        if ref.startswith(("http://", "https://", "data:")):
            continue
        asset = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        csdn_assets.append(asset.resolve())

    if args.execute:
        existing = draft_attempts.existing_attempt_outcome(
            platform="csdn",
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
            )

    preview_png_path: Path | None = None
    if args.render_preview:
        from playwright.sync_api import sync_playwright

        preview_png_path = deliveries_dir / "preview-csdn-desktop.png"
        ensure_playwright_browsers_path()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": 1080, "height": 1440})
                page.goto(preview_html_path.resolve().as_uri())
                page.screenshot(path=str(preview_png_path), full_page=True)
            finally:
                browser.close()

    if not args.execute:
        receipt = {
            "schema": SCHEMA,
            "generated_at": _now(),
            "status": "DRY_RUN_READY",
            "account_slug": account_slug,
            "title": title,
            "category": category,
            "tags": tags,
            "cover_path": str(cover_path),
            "cover_size": list(check.cover_size) if check.cover_size else None,
            "inline_images": check.images,
            "warnings": check.warnings,
            "sync_markdown": str(sync_md_path),
            "preview_html": str(preview_html_path),
            "preview_png": str(preview_png_path) if preview_png_path else None,
        }
        (project_dir / "csdn-delivery-receipt.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(receipt, ensure_ascii=False, indent=2), flush=True)
        return 0

    try:
        from playwright.sync_api import sync_playwright
    except ModuleNotFoundError:
        return _fail("playwright", "Playwright 未安装", project_dir)

    import contextlib as _ctx

    @_ctx.contextmanager
    def _session(pw):
        if args.attach:
            cached = TOKEN_FILE.read_text(encoding="utf-8").strip() if TOKEN_FILE.is_file() else ""
            yield {"token": cached, "ext_id": "", "context": None}
        else:
            open_url = "https://passport.csdn.net/login" if args.login_hold else "about:blank"
            with bridge_session(pw, open_url=open_url) as session:
                yield session

    try:
        ensure_playwright_browsers_path()
        with sync_playwright() as pw:
            with _session(pw) as session:
                if args.login_hold:
                    print(f"HOLDING {args.login_hold}s — 请在打开的浏览器窗口中登录 CSDN (1024)", flush=True)
                    time.sleep(args.login_hold)

                token = session["token"]
                argv_cli = [
                    "sync",
                    str(sync_md_path.resolve()),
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
                    platform="csdn",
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
                    )

                readback: dict[str, Any] = {"ok": False, "skipped": True}
                if session.get("context") is not None:
                    local_img_count = sum(1 for r in check.images if not r.startswith("http"))
                    readback = verify_csdn_draft_readback(
                        session["context"],
                        draft_url=parsed["url"],
                        expected_title=title,
                        screenshot_path=deliveries_dir / "csdn-draft-readback.png",
                        expected_min_images=local_img_count,
                    )
                    if not readback.get("ok"):
                        return _fail(
                            "readback_verify",
                            "CSDN 草稿后台回读核验未通过",
                            project_dir,
                            {"draft_url": parsed["url"], "readback": readback},
                        )

                receipt = {
                    "schema": SCHEMA,
                    "generated_at": _now(),
                    "status": "DRAFT_VERIFIED",
                    "published": False,
                    "account_slug": account_slug,
                    "title": title,
                    "category": category,
                    "tags": tags,
                    "draft_url": parsed["url"],
                    "retried_once": retried,
                    "warnings": check.warnings,
                    "cover_path": str(cover_path),
                    "inline_images": check.images,
                    "preview_html": str(preview_html_path),
                    "readback": readback,
                }
                (project_dir / "csdn-delivery-receipt.json").write_text(
                    json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                print(json.dumps(receipt, ensure_ascii=False, indent=2), flush=True)
                return 0
    except BridgeError as exc:
        return _fail("bridge", str(exc), project_dir)


if __name__ == "__main__":
    raise SystemExit(main())
