#!/usr/bin/env python3
"""Open every target platform's login page in the persistent profile, then hold.

The whole point is *once*: the profile under ``.runtime/wechatsync-browser`` keeps
its cookies, so after one manual login round every later delivery run works
without touching a browser by hand.

This script deliberately does not log in for you and does not type anything. It
opens tabs, prints which platform each tab is for, and keeps the browser alive so
you can sign in normally. Close the window (or let the hold expire) when done.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.platforms import graphic_specs  # noqa: E402
from contentops.platforms.draft_attempts import ATTEMPT_ROOT, staged_draft, submit_draft_once  # noqa: E402

LOGIN_URLS = {
    "wechat_article": "https://mp.weixin.qq.com/",
    "csdn": "https://passport.csdn.net/login",
    "juejin": "https://juejin.cn/login",
    "toutiao": "https://mp.toutiao.com/auth/page/login",
    "weibo": "https://weibo.com/login.php",
    "x": "https://x.com/i/flow/login",
    "zhihu": "https://www.zhihu.com/signin",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platforms", default="",
                        help="逗号分隔；默认全部有登录页的图文平台")
    parser.add_argument("--hold", type=int, default=900, help="保持窗口秒数")
    parser.add_argument("--then-deliver", action="store_true",
                        help="窗口关闭或 hold 结束后，自动对已登录的平台投递草稿并出回执")
    parser.add_argument("--no-cover", action="store_true")
    parser.add_argument("--output", default=str(ROOT / ".runtime" / "login-deliver.json"))
    args = parser.parse_args()

    ids = [p.strip() for p in args.platforms.split(",") if p.strip()] or list(LOGIN_URLS)
    ids = [p for p in ids if p in LOGIN_URLS]
    if not ids:
        print("BLOCKED: 没有可打开的登录页", file=sys.stderr)
        return 1

    try:
        from playwright.sync_api import sync_playwright
    except ModuleNotFoundError:
        print("BLOCKED: Playwright 未安装", file=sys.stderr)
        return 1

    from contentops.platforms.wcs_bridge import EXT_DIR, PROFILE_DIR, extension_id

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            args=[
                f"--disable-extensions-except={EXT_DIR}",
                f"--load-extension={EXT_DIR}",
                "--no-first-run",
                "--no-default-browser-check",
            ],
            viewport={"width": 1400, "height": 950},
        )
        try:
            try:
                ext_id = extension_id(context)
                print(f"EXTENSION id={ext_id}", flush=True)
            except Exception as exc:  # noqa: BLE001 - login still works without it
                print(f"EXTENSION_WARN {exc}", flush=True)

            first = True
            for pid in ids:
                page = context.pages[0] if first and context.pages else context.new_page()
                if first:
                    page = context.pages[0]
                    first = False
                try:
                    page.goto(LOGIN_URLS[pid], timeout=30_000)
                    label = graphic_specs.spec(pid)["display_name"]
                    print(f"TAB {pid:16} {label:12} {LOGIN_URLS[pid]}", flush=True)
                except Exception as exc:  # noqa: BLE001 - one bad tab must not stop the rest
                    print(f"TAB_FAILED {pid}: {type(exc).__name__}", flush=True)

            print(f"\n请在窗口里逐个登录：{' / '.join(ids)}", flush=True)
            print(f"登录完成后直接关闭这个窗口即可，最长等待 {args.hold}s", flush=True)

            # Poll instead of sleeping the full hold: closing the window is the
            # natural "I am done" signal, and blocking on sleep would make the
            # operator wait out the timer for no reason.
            deadline = time.time() + args.hold
            while time.time() < deadline:
                time.sleep(2)
                if not context.pages:
                    print("WINDOW_CLOSED", flush=True)
                    break
            else:
                print("HOLD_EXPIRED", flush=True)

            if args.then_deliver:
                _deliver(context, ids, args.output, no_cover=args.no_cover)
        finally:
            context.close()
    return 0


def _deliver(context, ids, output_path, *, no_cover=False) -> None:
    """Run the delivery pass inside the same browser session, then write a receipt."""
    from contentops.platforms.wcs_bridge import read_token, run_cli

    token = ""
    try:
        page = context.new_page()
        page.goto(f"chrome-extension://{extension_id_for(context)}/src/popup/index.html", timeout=20_000)
        token = read_token(page)
        page.close()
    except Exception as exc:  # noqa: BLE001 - delivery can still run on the cached token
        print(f"TOKEN_REFRESH_FAILED {type(exc).__name__}", flush=True)

    sys.path.insert(0, str(ROOT / "scripts"))
    import json as _json
    from contentops.platforms import multichannel as mc
    from contentops.platforms import delivery_gate

    package_file = ROOT / "projects" / "bundle-dual-line-graphic" / "receipts" / "graphic-package.json"
    package = _json.loads(package_file.read_text(encoding="utf-8"))
    package["_package_root"] = str(package_file.parent.parent)
    from contentops.graphic.cover import CoverError, cover_report, resolve_cover, snapshot_matches
    selected = None
    cover_error = None
    try:
        if not no_cover:
            selected = resolve_cover(package, package_file.parent.parent, ROOT)
    except CoverError as exc:
        cover_error = str(exc)
    results = []
    for pid in ids:
        try:
            draft = mc.MultiChannelAdapter(pid).pack(package, {"account_slug": "explorer"})
        except Exception as exc:  # noqa: BLE001 - report, never crash the batch
            results.append({"platform_id": pid, "status": "pack_failed", "ok": False, "reason": str(exc)[:120]})
            continue
        adapter = ""
        for ch in graphic_specs.channels(pid):
            if ch["kind"] == "browser_bridge":
                adapter = str(ch["id"]).split(":", 1)[1]
                break
        if not adapter:
            results.append({"platform_id": pid, "status": "no_bridge_channel", "ok": False})
            continue
        # Gate BEFORE writing an article or calling the browser bridge. Delivery
        # consumes the validation result; it must not reach run_cli when refused.
        gate = delivery_gate.authorize_delivery(
            pid,
            blockers=list(getattr(draft, "blockers", []) or []),
            publish_authorized_claim=bool(package.get("publish_authorized")),
            mode="draft",
        )
        if not gate.allowed:
            results.append({"platform_id": pid, "status": "refused_by_gate", "ok": False,
                            "reason": "; ".join(gate.reasons), "gate": gate.to_dict()})
            continue
        if cover_error:
            results.append({"platform_id": pid, "status": "blocked", "ok": False, "reason": cover_error})
            continue
        title = draft.title or draft.title_hint

        def prepare(directory):
            article = directory / "article.md"
            article.write_text(
                f"# {draft.title}\n\n{draft.body}" if draft.title else draft.body,
                encoding="utf-8",
            )
            return article

        try:
            with staged_draft(prepare, selected[0] if selected else None) as (article, snapshot):
                if selected and not snapshot_matches(snapshot, selected[1]):
                    raise OSError("cover changed while staging")
                argv = ["sync", str(article.resolve()), "-p", adapter, "--title", title]
                if snapshot is not None:
                    argv.extend(["--cover", str(snapshot)])
                result = submit_draft_once(
                    state_root=ATTEMPT_ROOT, platform=pid, article=article,
                    title=title, cover=snapshot,
                    send=lambda: run_cli(argv, timeout_ms=70_000, token=token),
                )
        except OSError:
            result = {"ok": False, "status": "draft_staging_unavailable",
                      "reason": "无法准备草稿文件；请查本地尝试记录"}
        results.append({"platform_id": pid, "cover": cover_report(selected, pid, no_cover=no_cover), **result})
        print(f"[{'OK  ' if result['ok'] else 'FAIL'}] {pid}: {result['status']}", flush=True)

    ok = sum(1 for r in results if r["ok"])
    payload = {"schema": "contentops.login-deliver/v1", "attempted": len(results),
               "delivered": ok, "bridge_reported": ok, "platform_verified": False, "failed": len(results) - ok, "published": False,
               "results": results}
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(_json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"DELIVER attempted={len(results)} delivered={ok} receipt={out_path}", flush=True)


def extension_id_for(context) -> str:
    from contentops.platforms.wcs_bridge import extension_id
    return extension_id(context)


if __name__ == "__main__":
    raise SystemExit(main())
