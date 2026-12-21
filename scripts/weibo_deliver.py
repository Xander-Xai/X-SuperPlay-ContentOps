#!/usr/bin/env python3
"""Single unified delivery pipeline for Weibo (x-superplay-1024).

Subcommands:
    preflight --project <dir>                      Offline readiness & runtime check
    login     [--hold 300]                         Open isolated browser to login Weibo 1024
    pack      --project <dir> [--render-preview-png]  Validate gates, render HTML/PNG preview
    publish   --project <dir> --execute [--render-preview-png]
                                                   Pack -> Wechatsync Weibo draft -> Playwright readback
    verify    --project <dir> [--url <draft_url>]  Re-open Weibo draft & verify content/images
"""

from __future__ import annotations

import argparse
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

from contentops.platforms import delivery_gate, draft_attempts, wcs_bridge, weibo_draft  # noqa: E402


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


def _emit(payload: Dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)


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
        f"# Weibo 1024 Delivery Card · `{content_id}`",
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


def _launch_browser_readback(context, url: str, screenshot_path: Path) -> Dict[str, Any]:
    page = context.new_page()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        page.wait_for_timeout(4500)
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
          const hasCover = Boolean(document.querySelector('[class*="cover"] img, .cover-preview img, img[src*="sinaimg"]'));
          return {url, is_login_page: isLogin, title: observedTitle, body_len: bodyLen, img_count: imgCount, has_cover: hasCover};
        }""")
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(screenshot_path), full_page=False)
        return state
    finally:
        page.close()


def cmd_preflight(project: Path) -> int:
    account_file = ROOT / "config" / "accounts" / f"{weibo_draft.DEFAULT_ACCOUNT_SLUG}.json"
    chromium_exe = wcs_bridge._resolve_chromium_executable()
    checks = {
        "account_dna_exists": account_file.is_file(),
        "wechatsync_ext_exists": (wcs_bridge.EXT_DIR / "manifest.json").is_file(),
        "wechatsync_cli_exists": wcs_bridge.CLI_ENTRY.is_file(),
        "chromium_executable": chromium_exe or "NOT_FOUND",
        "project_exists": project.is_dir(),
        "weibo_post_exists": (project / "weibo-post.json").is_file(),
        "evidence_lock_exists": (project / "evidence" / "evidence-lock.json").is_file(),
    }
    ok = all(
        v is True or (isinstance(v, str) and v != "NOT_FOUND")
        for v in checks.values()
    )
    _emit({"schema": weibo_draft.SCHEMA, "command": "preflight", "ok": ok, "checks": checks})
    return 0 if ok else 1


def cmd_login(hold_seconds: int) -> int:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        with wcs_bridge.bridge_session(pw, open_url="https://weibo.com/login.php") as session:
            print(
                f"WEIBO_LOGIN_WINDOW_OPEN: 请在打开的浏览器窗口中扫码登录微博「1024」账号（等待最多 {hold_seconds}s）。",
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

    article_html_path.write_text(weibo_draft.render_weibo_html(post, project, for_preview=False), encoding="utf-8")
    preview_html_path.write_text(weibo_draft.render_preview_html(post, project, validation), encoding="utf-8")
    card_path.write_text(_render_delivery_card(post, validation), encoding="utf-8")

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
        wcs_bridge.ensure_playwright_browsers_path(pw)
        exe = wcs_bridge._resolve_chromium_executable()
        launch_opts: Dict[str, Any] = {"headless": True}
        if exe:
            launch_opts["executable_path"] = exe
        browser = pw.chromium.launch(**launch_opts)
        try:
            page = browser.new_page(viewport={"width": 1060, "height": 1200})
            page.goto(preview_html_path.resolve().as_uri(), wait_until="load")
            page.screenshot(path=str(preview_png_path), full_page=True)
        finally:
            browser.close()
    paths["preview_png"] = preview_png_path


def cmd_pack(project: Path, *, render_preview_png: bool) -> int:
    post, validation, paths = run_pack(project, render_preview_png=render_preview_png)
    payload = {
        "schema": weibo_draft.SCHEMA,
        "command": "pack",
        "ok": validation.ok,
        "project": str(project),
        "content_id": post.get("content_id"),
        "validation": validation.as_dict(),
        "artifacts": {k: str(v) for k, v in paths.items()},
    }
    _emit(payload)
    return 0 if validation.ok else 4


def cmd_publish(project: Path, *, execute: bool, render_preview_png: bool) -> int:
    post, validation, paths = run_pack(project, render_preview_png=False)
    if not validation.ok:
        _emit({
            "schema": weibo_draft.SCHEMA,
            "command": "publish",
            "ok": False,
            "reason": "PACK_GATES_BLOCKED",
            "validation": validation.as_dict(),
        })
        return 4

    title = str(post["title"]).strip()
    cover_path = (project / str(post["cover"])).resolve()
    if not execute:
        if render_preview_png:
            _render_preview_png(paths)
        _emit({
            "schema": weibo_draft.SCHEMA,
            "command": "publish",
            "ok": True,
            "dry_run": True,
            "note": "Pass --execute to push draft via wechatsync:weibo and run Playwright readback",
            "title": title,
            "cover": str(cover_path),
            "article_html": str(paths["article_html"]),
            "validation": validation.as_dict(),
        })
        return 0

    gate = delivery_gate.authorize_delivery(
        "weibo",
        blockers=[item.get("code", str(item)) if isinstance(item, dict) else str(item) for item in validation.blockers],
        publish_authorized_claim=False,
        mode="draft",
    )
    if not gate.allowed:
        _emit({
            "schema": weibo_draft.SCHEMA,
            "command": "publish",
            "ok": False,
            "reason": "DELIVERY_GATE_REFUSED",
            "gate": gate.to_dict(),
        })
        return 2

    weibo_assets = []
    for item in post.get("images") or []:
        if not isinstance(item, dict):
            continue
        ref = str(item.get("path") or "").strip()
        if not ref or ref.startswith(("http://", "https://", "data:")):
            continue
        asset = Path(ref) if Path(ref).is_absolute() else (project / ref)
        weibo_assets.append(asset.resolve())

    existing = draft_attempts.existing_attempt_outcome(
        platform="weibo",
        account=weibo_draft.DEFAULT_ACCOUNT_SLUG,
        article=paths["article_html"],
        title=title,
        cover=cover_path,
        assets=weibo_assets,
    )
    if existing:
        _emit({
            "schema": weibo_draft.SCHEMA,
            "command": "publish",
            "ok": False,
            "reason": "DRAFT_ATTEMPT_BLOCKED",
            "attempt": existing,
        })
        return 2

    if render_preview_png:
        _render_preview_png(paths)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        with wcs_bridge.bridge_session(pw, open_url="https://card.weibo.com/article/v5/editor") as session:
            auth_res = wcs_bridge.run_cli(["auth", "weibo"], timeout_ms=20_000, token=session["token"])
            if "未登录" in auth_res["stdout"] or not auth_res["bridge_connected"]:
                _emit({
                    "schema": weibo_draft.SCHEMA,
                    "command": "publish",
                    "ok": False,
                    "reason": "WEIBO_NOT_LOGGED_IN",
                    "hint": "Run: python scripts/weibo_deliver.py login",
                    "stdout": auth_res["stdout"].strip(),
                })
                return 4

            sync_args = [
                "sync",
                str(paths["article_html"]),
                "--platforms", "weibo",
                "--title", title,
                "--cover", str(cover_path),
            ]

            def _send_weibo() -> Dict[str, Any]:
                return wcs_bridge.run_cli(sync_args, timeout_ms=60_000, token=session["token"])

            submitted = draft_attempts.submit_platform_draft_once(
                platform="weibo",
                account=weibo_draft.DEFAULT_ACCOUNT_SLUG,
                article=paths["article_html"],
                title=title,
                cover=cover_path,
                assets=weibo_assets,
                send=_send_weibo,
            )
            if isinstance(submitted, dict) and "attempt_id" in submitted:
                _emit({
                    "schema": weibo_draft.SCHEMA,
                    "command": "publish",
                    "ok": False,
                    "reason": "DRAFT_ATTEMPT_BLOCKED",
                    "attempt": submitted,
                })
                return 2
            sync_res = submitted
            parsed = wcs_bridge.parse_sync_result(sync_res["stdout"])
            if not parsed["ok"] or not parsed["url"]:
                _emit({
                    "schema": weibo_draft.SCHEMA,
                    "command": "publish",
                    "ok": False,
                    "reason": parsed["reason"] or "WECHATSYNC_WEIBO_FAILED",
                    "sync": parsed,
                    "stdout": sync_res["stdout"],
                    "stderr": sync_res["stderr"],
                })
                return 1

            readback_png = paths["out_dir"] / "weibo-backend-readback.png"
            editor_state = _launch_browser_readback(session["context"], parsed["url"], readback_png)
            readback = weibo_draft.readback_check(title, editor_state)

    paths["delivery_card"].write_text(
        _render_delivery_card(post, validation, draft_url=parsed["url"]),
        encoding="utf-8",
    )
    receipt = {
        "schema": weibo_draft.SCHEMA,
        "generated_at": _now(),
        "account_slug": weibo_draft.DEFAULT_ACCOUNT_SLUG,
        "content_id": post.get("content_id"),
        "title": title,
        "draft_url": parsed["url"],
        "published": False,
        "note": "已写入微博头条文章草稿箱并完成 Playwright 回读核验；未自动公开发布。",
        "validation": validation.as_dict(),
        "readback": readback,
        "readback_screenshot": str(readback_png),
        "artifacts": {k: str(v) for k, v in paths.items()},
    }
    receipt_file = project / "receipts" / "weibo-delivery-receipt.json"
    receipt_file.parent.mkdir(parents=True, exist_ok=True)
    receipt_file.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _emit(receipt)
    return 0 if readback["ok"] else 1


def cmd_verify(project: Path, url: Optional[str]) -> int:
    receipt_file = project / "receipts" / "weibo-delivery-receipt.json"
    if not url:
        if not receipt_file.is_file():
            _emit({"ok": False, "reason": f"Missing receipt {receipt_file} and no --url provided"})
            return 1
        data = json.loads(receipt_file.read_text(encoding="utf-8"))
        url = str(data.get("draft_url") or "")
    post = weibo_draft.load_weibo_project(project)
    title = str(post.get("title") or "").strip()
    readback_png = project / "deliveries" / str(post.get("content_id") or "weibo-001") / "weibo-backend-verify.png"

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        with wcs_bridge.bridge_session(pw, open_url="about:blank") as session:
            editor_state = _launch_browser_readback(session["context"], url, readback_png)
            readback = weibo_draft.readback_check(title, editor_state)

    _emit({"schema": weibo_draft.SCHEMA, "command": "verify", "readback": readback, "screenshot": str(readback_png)})
    return 0 if readback["ok"] else 1


def main(argv: Optional[list[str]] = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pre = sub.add_parser("preflight")
    p_pre.add_argument("--project", required=True, type=Path)

    p_login = sub.add_parser("login")
    p_login.add_argument("--hold", type=int, default=300)

    p_pack = sub.add_parser("pack")
    p_pack.add_argument("--project", required=True, type=Path)
    p_pack.add_argument("--render-preview-png", action="store_true")

    p_pub = sub.add_parser("publish")
    p_pub.add_argument("--project", required=True, type=Path)
    p_pub.add_argument("--execute", action="store_true")
    p_pub.add_argument("--render-preview-png", action="store_true")

    p_ver = sub.add_parser("verify")
    p_ver.add_argument("--project", required=True, type=Path)
    p_ver.add_argument("--url", default=None)

    args = parser.parse_args(argv)
    if args.cmd == "preflight":
        return cmd_preflight(args.project.resolve())
    if args.cmd == "login":
        return cmd_login(args.hold)
    if args.cmd == "pack":
        return cmd_pack(args.project.resolve(), render_preview_png=args.render_preview_png)
    if args.cmd == "publish":
        return cmd_publish(args.project.resolve(), execute=args.execute, render_preview_png=args.render_preview_png)
    if args.cmd == "verify":
        return cmd_verify(args.project.resolve(), args.url)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
