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

LOGIN_URLS = {
    "wechat_article": "https://mp.weixin.qq.com/",
    "csdn": "https://passport.csdn.net/login",
    "juejin": "https://juejin.cn/login",
    "toutiao": "https://mp.toutiao.com/auth/page/login",
    "weibo": "https://weibo.com/login.php",
    "zhihu": "https://www.zhihu.com/signin",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platforms", default="",
                        help="逗号分隔；默认全部有登录页的图文平台")
    parser.add_argument("--hold", type=int, default=900, help="保持窗口秒数")
    parser.add_argument("--then-deliver", action="store_true",
                        help="Deprecated. Delivery is disabled.")
    parser.add_argument("--output", default=str(ROOT / ".runtime" / "login-deliver.json"))
    args = parser.parse_args()

    if args.then_deliver:
        print("DEPRECATED_ENTRY_POINT: use scripts/<platform>_deliver.py", file=sys.stderr)
        return 2

    ids = [p.strip() for p in args.platforms.split(",") if p.strip()] or list(LOGIN_URLS)
    from contentops.platforms.delivery_gate import x_policy_applies, X_POLICY_REFUSAL
    if any(x_policy_applies(pid) for pid in ids):
        print(f"BLOCKED: {X_POLICY_REFUSAL}", file=sys.stderr)
        return 2
    ids = [p for p in ids if p in LOGIN_URLS]
    if not ids:
        print("BLOCKED: 没有可打开的登录页", file=sys.stderr)
        return 1

    try:
        from playwright.sync_api import sync_playwright
    except ModuleNotFoundError:
        print("BLOCKED: Playwright 未安装", file=sys.stderr)
        return 1

    from contentops.graphic import browser_runtime
    from contentops.platforms.wcs_bridge import (
        BridgeError,
        EXT_DIR,
        PROFILE_DIR,
        ensure_supported_extension,
        extension_id,
    )

    try:
        ensure_supported_extension(EXT_DIR)
    except BridgeError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 1

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    browser_runtime.ensure_playwright_browsers_path()
    chromium_exe = browser_runtime.resolve_chromium_executable()
    launch_kwargs = {
        "user_data_dir": str(PROFILE_DIR),
        "headless": False,
        "args": [
            f"--disable-extensions-except={EXT_DIR}",
            f"--load-extension={EXT_DIR}",
            "--no-first-run",
            "--no-default-browser-check",
        ],
        "viewport": {"width": 1400, "height": 950},
    }
    if chromium_exe:
        launch_kwargs["executable_path"] = chromium_exe
    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(**launch_kwargs)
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

        finally:
            context.close()
    return 0


def extension_id_for(context) -> str:
    from contentops.platforms.wcs_bridge import extension_id
    return extension_id(context)


if __name__ == "__main__":
    raise SystemExit(main())
