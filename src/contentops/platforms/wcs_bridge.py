"""Reusable Wechatsync session bootstrap.

This module starts one local bridge session (CLI WebSocket plus extension).
It is a helper for callers that already decided to write a draft. It is not
the seven-platform deliverer. External draft execution is scoped by the current
reviewed batch. Native ``scripts/*_deliver.py`` commands provide offline
previews and internal adapters.

The bridge is a two-sided thing and both sides must be alive at the same time:

  * the CLI is a WebSocket **server** on 127.0.0.1:9527
  * the extension inside the browser is the **client**

So "打通" is not a configuration value, it is a process lifetime. That is why
every earlier attempt reported ``EXTENSION_NOT_CONNECTED``: the browser had been
closed before the CLI ran, or the bridge switch was off, or the CLI had no token
to match the extension's.

Nothing here logs in to any platform, types a password, or reads a platform
credential. The token it copies is the local shared secret between this CLI and
this extension.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[3]
_scripts = str(ROOT / "scripts")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)

from process_utils import hidden_run  # noqa: E402
EXT_DIR = ROOT / ".runtime" / "wechatsync-ext"
PROFILE_DIR = ROOT / ".runtime" / "wechatsync-browser"
TOKEN_FILE = ROOT / ".runtime" / "wechatsync-token.txt"
CONFIG_DIR = ROOT / ".runtime" / "wechatsync-config"
CLI_DIR = ROOT / ".runtime" / "multichannel-tools"
CLI_ENTRY = CLI_DIR / "node_modules" / "@wechatsync" / "cli" / "dist" / "index.js"
OUT_DIR = CLI_DIR / "out"

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
MINIMUM_EXTENSION_VERSION = (2, 0, 11)

SETTINGS_JS = """(() => {
  const b=[...document.querySelectorAll('button')].find(e=>/设置|Settings/.test(e.innerText||''));
  if(!b) return false; b.click(); return true;
})()"""

SWITCH_JS_FIND = """(() => {
  const rows=[...document.querySelectorAll('*')].filter(e=>(e.innerText||'').trim()==='CLI / MCP 连接');
  if(!rows.length) return null;
  let node=rows[0];
  for(let i=0;i<5 && node.parentElement;i++){
    node=node.parentElement;
    const sw=node.querySelector('button,[role=switch],input[type=checkbox],.switch,.toggle');
    if(sw) return {cls:String(sw.className).slice(0,80)};
  }
  return null;
})()"""

SWITCH_JS_CLICK = """(() => {
  const rows=[...document.querySelectorAll('*')].filter(e=>(e.innerText||'').trim()==='CLI / MCP 连接');
  if(!rows.length) return false;
  let node=rows[0];
  for(let i=0;i<5 && node.parentElement;i++){
    node=node.parentElement;
    const sw=node.querySelector('button,[role=switch],input[type=checkbox],.switch,.toggle');
    if(sw){ sw.click(); return true; }
  }
  return false;
})()"""

OPEN_ACCOUNT_TAB_JS = """(() => {
  const b=[...document.querySelectorAll('button')].find(e=>(e.innerText||'').trim()==='账号');
  if(!b) return false; b.click(); return true;
})()"""

ACCOUNT_ROWS_JS = """(() => {
  const rows = [];
  const names = document.querySelectorAll('span[class*="flex-1"][class*="truncate"]');
  for (const node of names) {
    const row = node.parentElement;
    if (!row) continue;
    const spans = row.querySelectorAll('span');
    const status = spans.length ? (spans[spans.length - 1].innerText || '').trim() : '';
    rows.push({ name: (node.innerText || '').trim(), status });
  }
  return rows;
})()"""


class BridgeError(RuntimeError):
    """The bridge could not be brought up."""


# Repository-owned native draft callers currently use exactly one of these
# explicit adapters. Never pass implicit/all, an unrecognized option or a
# different target through to the external CLI.
_BRIDGE_DRAFT_ADAPTERS = frozenset({"zhihu", "csdn", "toutiao", "weibo", "weixin"})
_BRIDGE_AUTH_ADAPTERS = _BRIDGE_DRAFT_ADAPTERS | {"juejin", "x"}
# ``weixin`` is the WeChatSync adapter name for the official-account target;
# its formal batch scope uses the canonical platform id.
_BRIDGE_SCOPE_PLATFORM = {"weixin": "wechat_article"}


def scope_platform(platform: str) -> str:
    platform = str(platform).strip().casefold()
    return _BRIDGE_SCOPE_PLATFORM.get(platform, platform)


#: Per-invocation upload manifest envelope the Node upload helper requires.
#: It is a structural binding (schema, platform, exact resolved paths, SHA-256
#: of the bytes, short TTL) — not a cryptographic capability. The authoritative
#: formal batch boundary is enforced here in Python by
#: ``delivery_gate.DraftExecutionScope`` before this module spawns the Node
#: helper. The envelope only makes accidental or unintended direct Node calls
#: fail closed; a same-UID caller who controls the Node process, its
#: environment or its source can edit or re-mint it. Never describe it as
#: unforgeable.
UPLOAD_MANIFEST_SCHEMA = "contentops.wcs-upload-manifest/v1"
UPLOAD_MANIFEST_ENV = "WCS_UPLOAD_MANIFEST"
UPLOAD_MANIFEST_TTL_SECONDS = 300


def _upload_file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _issue_upload_manifest(platform: str, paths, *, ttl_seconds: int = UPLOAD_MANIFEST_TTL_SECONDS,
                           now: int | None = None, digests: dict[str, str] | None = None) -> str:
    """Build one per-invocation upload manifest envelope.

    Binds the platform, exact resolved paths, SHA-256 of each file's bytes and
    a short expiry. This is a structural envelope for the Node helper, not an
    unforgeable token; see the trust-boundary note above the schema constants.
    """
    issued_at = int(time.time() if now is None else now)
    files = []
    for p in paths:
        path = Path(p)
        digest = None
        if digests is not None:
            digest = digests.get(str(path))
        if not digest:
            digest = _upload_file_digest(path)
        files.append({"path": str(path), "sha256": digest})
    payload = {
        "schema": UPLOAD_MANIFEST_SCHEMA,
        "platform": str(platform).strip().casefold(),
        "issued_at": issued_at,
        "expires_at": issued_at + int(ttl_seconds),
        "files": files,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def require_bridge_command(args: list[str]) -> str | None:
    """Fail before browser/credential access on an unscoped or forbidden action."""
    if not args:
        raise BridgeError("BRIDGE_EXPLICIT_COMMAND_REQUIRED")
    cmd = args[0]
    if cmd in {"platforms", "--help", "--version"} and all(item == "--json" for item in args[1:]):
        return None
    if cmd == "auth":
        if len(args) not in {2, 3} or (len(args) == 3 and args[2] != "--json"):
            raise BridgeError("BRIDGE_EXPLICIT_PLATFORM_REQUIRED")
        platform = str(args[1]).strip().casefold()
        if platform in _BRIDGE_AUTH_ADAPTERS:
            return None
        raise BridgeError("BRIDGE_PLATFORM_NOT_SUPPORTED")
    if cmd != "sync" or len(args) < 4 or str(args[1]).startswith("-"):
        raise BridgeError("BRIDGE_EXPLICIT_SCOPED_COMMAND_REQUIRED")
    options, targets = iter(args[2:]), []
    for flag in options:
        if flag == "--json":
            continue
        if flag not in {"-p", "--platform", "--platforms", "--title", "--cover"}:
            raise BridgeError("BRIDGE_OPTION_NOT_SUPPORTED")
        value = next(options, "")
        if not value or value.startswith("-"):
            raise BridgeError("BRIDGE_OPTION_VALUE_REQUIRED")
        if flag in {"-p", "--platform", "--platforms"}:
            targets.extend(item.strip().casefold() for item in value.split(","))
    if len(targets) != 1 or targets[0] not in (_BRIDGE_DRAFT_ADAPTERS | {"x"}):
        raise BridgeError("BRIDGE_SINGLE_SUPPORTED_PLATFORM_REQUIRED")
    return targets[0]


def ensure_supported_extension(extension_dir: Path = EXT_DIR) -> str:
    """Refuse known-old or unreadable extension builds before opening a browser."""
    manifest_path = Path(extension_dir) / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        version = str(manifest.get("version") or "") if isinstance(manifest, dict) else ""
        parts = tuple(int(part) for part in version.split("."))
    except (OSError, ValueError, TypeError):
        raise BridgeError("WeChatSync 扩展版本无法识别；请安装官方商店当前版本") from None
    if not parts or parts < MINIMUM_EXTENSION_VERSION:
        minimum = ".".join(str(part) for part in MINIMUM_EXTENSION_VERSION)
        raise BridgeError(f"WeChatSync 扩展版本 {version or 'unknown'} 过旧；至少需要 {minimum}")
    return version


def _log(message: str) -> None:
    print(message, flush=True)


def extension_id(context) -> str:
    deadline = time.time() + 30
    while time.time() < deadline:
        workers = [w for w in context.service_workers if "chrome-extension://" in w.url]
        if workers:
            return workers[0].url.split("/")[2]
        time.sleep(0.5)
    raise BridgeError("扩展 service worker 未出现：Chromium 可能拒绝加载未打包扩展")


def profile_token_file(profile_dir: Path) -> Path:
    """The default profile retains its cache; isolated profiles own a cache each."""
    if profile_dir.resolve() == PROFILE_DIR.resolve():
        return TOKEN_FILE
    suffix = profile_dir.name.removeprefix("wechatsync-browser-")
    return TOKEN_FILE.with_name(f"{TOKEN_FILE.stem}-{suffix}{TOKEN_FILE.suffix}")


def read_token(page, *, token_file: Path | None = None) -> str:
    """Open the extension's settings panel and return the bridge token."""
    token_file = token_file or TOKEN_FILE
    page.wait_for_timeout(1200)
    if page.evaluate(SETTINGS_JS):
        page.wait_for_timeout(1400)
    panel = page.evaluate("document.body ? document.body.innerText : ''") or ""

    switch = page.evaluate(SWITCH_JS_FIND)
    if switch and "未启用" in panel:
        page.evaluate(SWITCH_JS_CLICK)
        page.wait_for_timeout(2200)
        panel = page.evaluate("document.body ? document.body.innerText : ''") or ""
        _log("BRIDGE_SWITCH CLICKED")
    elif switch:
        _log("BRIDGE_SWITCH ALREADY_ON")
    else:
        _log("BRIDGE_SWITCH NOT_FOUND")

    match = UUID_RE.search(panel)
    if match:
        token = match.group(0)
    elif token_file.is_file():
        token = token_file.read_text(encoding="utf-8").strip()
        _log("TOKEN from cache")
    else:
        token = ""

    if token:
        token_file.parent.mkdir(parents=True, exist_ok=True)
        token_file.write_text(token + "\n", encoding="utf-8")
        _log("BRIDGE_TOKEN_PRESENT")
    else:
        _log("TOKEN NOT FOUND")

    if "等待连接" in panel:
        _log("BRIDGE_STATE waiting_for_connection")
    elif "已启用" in panel:
        _log("BRIDGE_STATE enabled")
    return token


def _resolve_chromium_executable() -> str | None:
    """Find an installed Playwright Chromium executable without downloading."""
    candidates: list[Path] = []
    env_dir = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env_dir:
        candidates.append(Path(env_dir))
    local_pw = Path.home() / "AppData" / "Local" / "ms-playwright"
    if local_pw.is_dir():
        candidates.append(local_pw)
    d_pw = Path("D:/Caches/playwright")
    if d_pw.is_dir():
        candidates.append(d_pw)

    for base in candidates:
        if not base.is_dir():
            continue
        for rev_dir in sorted(base.glob("chromium-*"), reverse=True):
            exe = rev_dir / "chrome-win64" / "chrome.exe"
            if exe.is_file():
                return str(exe)
    return None


def _expected_chromium_revision() -> str:
    try:
        import json as _json
        import playwright as _pw

        bj = Path(_pw.__file__).parent / "driver" / "package" / "browsers.json"
        if bj.is_file():
            for b in _json.loads(bj.read_text(encoding="utf-8")).get("browsers", []):
                if b.get("name") == "chromium" and b.get("revision"):
                    return str(b["revision"])
    except Exception:  # noqa: BLE001
        pass
    return "*"


def ensure_playwright_browsers_path(pw: Any = None) -> None:
    """Point PLAYWRIGHT_BROWSERS_PATH at a root that holds pw's Chromium revision.

    Must be called BEFORE ``sync_playwright()`` starts the driver, because the
    Node driver caches ``PLAYWRIGHT_BROWSERS_PATH`` at startup.
    """
    rev = _expected_chromium_revision()
    shell_pat = f"chromium_headless_shell-{rev}/chrome-headless-shell-win64/chrome-headless-shell.exe"
    full_pat = f"chromium-{rev}/chrome-win64/chrome.exe"

    cur_raw = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or ""
    if cur_raw:
        cur_root = Path(cur_raw)
        if any(cur_root.glob(shell_pat)) and any(cur_root.glob(full_pat)):
            return

    candidates = [
        Path.home() / "AppData" / "Local" / "ms-playwright",
        Path("D:/Caches/playwright"),
    ]
    for cand in candidates:
        if not cand.is_dir():
            continue
        if any(cand.glob(shell_pat)) and any(cand.glob(full_pat)):
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(cand)
            return


def load_cached_token(*, profile_dir: Path | None = None) -> str:
    """Return a previously paired bridge token without touching the extension UI."""
    if profile_dir is not None and profile_dir.resolve() != PROFILE_DIR.resolve():
        path = profile_token_file(profile_dir)
        return path.read_text(encoding="utf-8").strip() if path.is_file() else ""
    env_token = (os.environ.get("WECHATSYNC_TOKEN") or "").strip()
    if env_token:
        return env_token
    if TOKEN_FILE.is_file():
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if token:
            return token
    for cfg_path in (CONFIG_DIR / "config.json", Path.home() / ".wechatsync" / "config.json"):
        if not cfg_path.is_file():
            continue
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        token = str(data.get("token") or "").strip() if isinstance(data, dict) else ""
        if token:
            return token
    return ""


def refresh_token_from_popup(context, ext_id: str, *, token_file: Path | None = None) -> str:
    """Open the extension popup tab, ensure the bridge switch is on, read token, and close."""
    panel = context.new_page()
    try:
        panel.goto(f"chrome-extension://{ext_id}/src/popup/index.html", timeout=20_000)
        return read_token(panel, token_file=token_file)
    finally:
        panel.close()


def _try_parse_json(text: str) -> dict[str, Any] | None:
    """Parse CLI JSON stdout even if stray non-JSON lines precede it."""
    stripped = (text or "").strip()
    if not stripped:
        return None
    try:
        parsed = json.loads(stripped)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        pass
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(stripped[start : end + 1])
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def _detect_bridge_connected(stdout: str, stderr: str) -> bool:
    """Determine whether the extension bridge connected from JSON or legacy output."""
    data = _try_parse_json(stdout)
    if data is not None:
        detail = data.get("errorDetail")
        if isinstance(detail, dict) and detail.get("code") == "EXTENSION_OFFLINE":
            return False
        if data.get("success") is True:
            return True
        if isinstance(data.get("results"), list):
            return True
        if "isAuthenticated" in data or "authenticated" in data:
            return True
    return "Chrome Extension 已连接" in (stderr or "") + (stdout or "")


def parse_auth_result(stdout: str) -> dict[str, Any]:
    """Parse ``wechatsync auth <platform>`` output (JSON first, legacy text fallback)."""
    data = _try_parse_json(stdout)
    if data is not None:
        if "isAuthenticated" in data:
            return {
                "logged_in": bool(data.get("isAuthenticated")),
                "username": str(data.get("username") or ""),
                "error": str(data.get("error") or ""),
                "offline": False,
            }
        detail = data.get("errorDetail")
        offline = isinstance(detail, dict) and detail.get("code") == "EXTENSION_OFFLINE"
        return {
            "logged_in": False,
            "username": "",
            "error": str(data.get("error") or ""),
            "offline": offline,
        }
    text = stdout or ""
    return {
        "logged_in": "已登录" in text and "未登录" not in text,
        "username": "",
        "error": text.strip() if "未登录" in text else "",
        "offline": False,
    }


@contextlib.contextmanager
def bridge_session(
    pw,
    *,
    open_url: str = "about:blank",
    viewport=(1440, 900),
    refresh_token: bool = False,
    profile_dir: Path | str | None = None,
) -> Iterator[dict]:
    """Boot a browser with the extension, yield ``{"token", "ext_id", "context"}``.

    Reuses a cached bridge token when available to avoid opening the extension
    popup and scraping its Chinese DOM on every run. Pass ``refresh_token=True``
    to force re-reading the popup UI and ensuring the bridge switch is enabled.

    ``profile_dir`` selects the persistent browser profile. Callers that already
    know the account slug must pass ``account_profiles.wechatsync_profile_dir``
    so the two accounts never share one login session.
    """
    if not (EXT_DIR / "manifest.json").is_file():
        raise BridgeError(f"扩展未解压到 {EXT_DIR}")
    ensure_supported_extension(EXT_DIR)
    if not CLI_ENTRY.is_file():
        raise BridgeError(f"CLI 未安装：{CLI_ENTRY}")
    selected_profile = Path(profile_dir).expanduser().resolve() if profile_dir else PROFILE_DIR
    selected_profile.mkdir(parents=True, exist_ok=True)
    ensure_playwright_browsers_path(pw)

    launch_kwargs: dict = {
        "user_data_dir": str(selected_profile),
        "headless": False,
        "ignore_default_args": ["--enable-automation"],
        "args": [
            f"--disable-extensions-except={EXT_DIR}",
            f"--load-extension={EXT_DIR}",
            "--disable-blink-features=AutomationControlled",
            "--no-first-run",
            "--no-default-browser-check",
        ],
        "viewport": {"width": viewport[0], "height": viewport[1]},
    }
    exe_path = _resolve_chromium_executable()
    if exe_path:
        launch_kwargs["executable_path"] = exe_path

    context = pw.chromium.launch_persistent_context(**launch_kwargs)
    try:
        ext_id = extension_id(context)
        _log(f"EXTENSION id={ext_id}")
        page = context.pages[0] if context.pages else context.new_page()
        if open_url and open_url != "about:blank":
            try:
                page.goto(open_url, timeout=30_000)
                _log(f"OPENED {open_url}")
            except Exception as exc:  # noqa: BLE001 - the page is only a convenience
                _log(f"OPEN_FAILED {type(exc).__name__}")
        token = "" if refresh_token else load_cached_token(profile_dir=selected_profile)
        if token:
            _log("BRIDGE_TOKEN_CACHED")
        else:
            token = refresh_token_from_popup(context, ext_id, token_file=profile_token_file(selected_profile))
        if not token:
            raise BridgeError("BRIDGE_TOKEN_MISSING: pair the selected account profile")
        yield {"token": token, "ext_id": ext_id, "context": context}
    finally:
        context.close()


def probe_logged_in_accounts(context, ext_id: str) -> dict[str, dict[str, Any]]:
    """Read the extension popup's 账号 tab and return platform login states.

    Returns ``{platform_name: {"logged_in": bool, "username": str, "status": str}}``.
    The caller compares the username with the expected manifest alias; this
    function only reports what the browser session actually shows.
    """
    from contentops.platforms import account_profiles

    page = context.new_page()
    try:
        page.goto(f"chrome-extension://{ext_id}/src/popup/index.html", timeout=15_000)
        page.wait_for_timeout(1500)
        page.evaluate(OPEN_ACCOUNT_TAB_JS)
        page.wait_for_timeout(5000)
        rows = page.evaluate(ACCOUNT_ROWS_JS)
    finally:
        page.close()
    return account_profiles.parse_account_rows(rows)


def session_accounts(session: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if "_account_rows" not in session:
        if session.get("context") is None or not session.get("ext_id"):
            raise BridgeError("ACCOUNT_IDENTITY_PROBE_UNAVAILABLE")
        try:
            session["_account_rows"] = probe_logged_in_accounts(session["context"], session["ext_id"])
        except Exception as exc:
            raise BridgeError("ACCOUNT_IDENTITY_PROBE_FAILED") from exc
    return session["_account_rows"]


def require_delivery_account(session: dict[str, Any], platform: str, account_slug: str) -> None:
    from contentops.platforms import account_profiles

    expected = (session.get("_expected_accounts") or {}).get(platform)
    expected = expected or account_profiles.expected_identity(account_slug, platform)
    if not expected:
        raise BridgeError("PLATFORM_ACCOUNT_IDENTITY_REQUIRED")
    check = account_profiles.verify_logged_in_identity(
        expected_by_platform={platform: expected}, observed=session_accounts(session),
        account_slug=account_slug,
    )["platforms"][platform]
    if not check["ok"]:
        raise BridgeError(f"PLATFORM_ACCOUNT_IDENTITY_REFUSED: {check['reason']}")


def preupload_images(
    image_paths: list[Path],
    *,
    platform: str,
    token: str = "",
    retries: int = 3,
    timeout_ms: int = 45_000,
    expected_host_substrings: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Fail-closed image pre-uploader using the WeChatSync extension bridge.

    Returns ``{"ok": bool, "uploads": {abs_path_str: cdn_url}, "failed": [...]}``.
    Retries transient failures per image and rejects any response missing a
    valid HTTPS CDN URL (optionally matching ``expected_host_substrings``).

    Trust boundary: the authoritative formal batch boundary is the Python
    ``delivery_gate.DraftExecutionScope`` check below, made before any path is
    read or child spawned. The upload manifest envelope handed to the Node
    helper is a structural binding only (platform, exact paths, SHA-256 bytes,
    TTL) — it closes accidental direct calls but is not an unforgeable proof.
    """
    platform = str(platform).strip().casefold()
    if platform not in _BRIDGE_DRAFT_ADAPTERS:
        return {"ok": False, "uploads": {}, "failed": [{"file": "*", "error": "BRIDGE_PLATFORM_NOT_SUPPORTED"}]}
    # The active reviewed batch is the authority, not a bridge token or an
    # independently callable image-upload CLI. Check before reading any paths.
    from contentops.platforms.delivery_gate import (
        require_formal_draft, require_transport_file, register_uploaded_url,
    )
    scope_id = scope_platform(platform)
    require_formal_draft(scope_id)
    unique_paths: list[Path] = []
    digests: dict[str, str] = {}
    seen: set[str] = set()
    for p in image_paths:
        resolved = Path(p).resolve()
        key = str(resolved)
        if key in seen:
            continue
        seen.add(key)
        if not resolved.is_file():
            # Surface the scope's typed refusal for a missing selected file.
            require_transport_file(scope_id, p, visual=True)
        # Hash before the reviewed-bytes check so the manifest can only bind
        # bytes the current formal scope confirmed as the reviewed visual.
        digest = _upload_file_digest(resolved)
        require_transport_file(scope_id, p, visual=True)
        digests[key] = digest
        unique_paths.append(resolved)
    if not unique_paths:
        return {"ok": True, "uploads": {}, "failed": []}

    helper = ROOT / "scripts" / "wcs_upload_images.cjs"
    if not helper.is_file():
        return {"ok": False, "uploads": {}, "failed": [{"file": str(helper), "error": "HELPER_MISSING"}]}

    env = dict(os.environ)
    if token:
        env["WECHATSYNC_TOKEN"] = token
    try:
        env[UPLOAD_MANIFEST_ENV] = _issue_upload_manifest(
            platform, unique_paths, digests=digests)
    except OSError:
        return {"ok": False, "uploads": {}, "failed": [{"file": "*", "error": "UPLOAD_MANIFEST_UNREADABLE"}]}
    upload_args = [
        "--platform",
        platform,
        "--retries",
        str(retries),
        "--timeout",
        str(timeout_ms),
        *(str(p) for p in unique_paths),
    ]
    # The child is a transport implementation, not an independently usable
    # upload command. Pass the exact arguments on stdin only after scope check;
    # the helper exposes no callable `require()` entrypoint.
    cmd = ["node", str(helper), "--internal-stdin"]
    try:
        proc = hidden_run(
            cmd,
            cwd=str(CLI_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            input=json.dumps(upload_args),
            timeout=(timeout_ms / 1000) * max(1, retries) * len(unique_paths) + 30,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "uploads": {}, "failed": [{"file": "*", "error": "PREUPLOAD_TIMEOUT"}]}

    data = _try_parse_json(proc.stdout or "")
    if data is None:
        return {
            "ok": False,
            "uploads": {},
            "failed": [{"file": "*", "error": f"INVALID_JSON_EXIT_{proc.returncode}"}],
            "stdout_tail": (proc.stdout or "")[-500:],
            "stderr_tail": (proc.stderr or "")[-500:],
        }

    uploads = dict(data.get("uploads") or {})
    failed = list(data.get("failed") or [])
    if expected_host_substrings:
        for k, url in list(uploads.items()):
            try:
                parsed = urlsplit(str(url))
                host = (parsed.hostname or "").casefold()
                valid = parsed.scheme == "https" and not parsed.username and not parsed.password and any(
                    host == h.casefold() or host.endswith("." + h.casefold()) for h in expected_host_substrings)
            except ValueError:
                valid = False
            if not valid:
                uploads.pop(k)
                failed.append({"file": k, "error": "UNEXPECTED_CDN_HOST"})

    # Verify every requested file succeeded.
    for p in unique_paths:
        if str(p) not in uploads and not any(str(f.get("file") or "") == str(p) for f in failed):
            failed.append({"file": str(p), "error": "MISSING_UPLOAD_RESULT"})

    # Register only actual successful responses corresponding to approved
    # images. The scope subsequently authorizes use of these exact CDN URLs.
    if proc.returncode == 0 and not failed and len(uploads) == len(unique_paths):
        for p in unique_paths:
            register_uploaded_url(scope_id, p, uploads[str(p)])
    return {
        "ok": proc.returncode == 0 and not failed and len(uploads) == len(unique_paths),
        "uploads": uploads,
        "failed": failed,
    }


def run_cli(
    args: list[str],
    *,
    timeout_ms: int = 45_000,
    token: str = "",
    json_output: bool | None = None,
) -> dict:
    """Invoke the CLI with the bridge token in its environment.

    Automatically appends ``--json`` for ``sync`` and ``auth`` commands unless
    ``json_output=False`` or ``--json`` is already present.
    """
    draft_platform = require_bridge_command(list(args))
    if draft_platform is not None and draft_platform != "x":
        from contentops.platforms.delivery_gate import (
            require_formal_draft, require_transport_file, require_cover_file, require_transport_title,
        )
        scope_id = scope_platform(draft_platform)
        require_formal_draft(scope_id)
        require_transport_file(scope_id, Path(args[1]))
        # require_bridge_command already validates the allowlisted option grammar.
        # A cover is a local approved visual or an exact URL returned by the
        # current scope's own pre-upload, never arbitrary external content.
        options = iter(args[2:])
        required = {"--title": 0, "--cover": 0}
        for flag in options:
            if flag == "--json":
                continue
            value = next(options)
            if flag == "--cover":
                required[flag] += 1
                require_cover_file(scope_id, value)
            elif flag == "--title":
                required[flag] += 1
                require_transport_title(scope_id, value)
        if any(count != 1 for count in required.values()):
            raise BridgeError("FORMAL_DRAFT_EXACT_TITLE_AND_COVER_REQUIRED")
    env = dict(os.environ)
    if token:
        env["WECHATSYNC_TOKEN"] = token
    cli_args = list(args)
    wants_json = json_output if json_output is not None else (
        bool(cli_args) and cli_args[0] in {"sync", "auth"}
    )
    if wants_json and "--json" not in cli_args:
        cli_args.append("--json")
    cmd = ["node", str(CLI_ENTRY), "--timeout", str(timeout_ms), *cli_args]
    try:
        proc = hidden_run(
            cmd, cwd=str(CLI_DIR), capture_output=True, text=True,
            encoding="utf-8", errors="replace", env=env, input="N\n",
            timeout=timeout_ms / 1000 + 40,
        )
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        return {
            "returncode": proc.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "bridge_connected": _detect_bridge_connected(stdout, stderr),
        }
    except subprocess.TimeoutExpired:
        return {"returncode": 124, "stdout": "", "stderr": "CLI_TIMEOUT", "bridge_connected": False}


def parse_sync_result(stdout: str) -> dict:
    """Extract per-platform outcome from ``wechatsync sync`` output.

    Supports structured ``--json`` output first and falls back to legacy
    human-readable stdout parsing for backward compatibility.
    """
    data = _try_parse_json(stdout)
    if data is not None:
        results = data.get("results")
        if isinstance(results, list) and results:
            chosen = next((r for r in results if isinstance(r, dict) and r.get("success")), results[0])
            if isinstance(chosen, dict):
                ok = bool(chosen.get("success"))
                url = str(chosen.get("postUrl") or chosen.get("url") or "").strip()
                platform = str(chosen.get("platform") or "").strip()
                err = str(chosen.get("error") or data.get("error") or "").strip()
                detail = chosen.get("errorDetail") or data.get("errorDetail") or {}
                recoverable = detail.get("recoverable") if isinstance(detail, dict) else None
                succ = int(data.get("successCount") or (1 if ok else 0))
                fail = int(data.get("failedCount") or (0 if ok else 1))
                return {
                    "ok": ok,
                    "url": url,
                    "platform_line": f"{'✓' if ok else '✗'} {platform}".strip(),
                    "reason": "" if ok else err,
                    "summary": f"同步完成: {succ} 成功, {fail} 失败",
                    "error_detail": detail if isinstance(detail, dict) else {},
                    "recoverable": recoverable,
                }
        detail = data.get("errorDetail") or {}
        recoverable = detail.get("recoverable") if isinstance(detail, dict) else None
        return {
            "ok": False,
            "url": "",
            "platform_line": "",
            "reason": str(data.get("error") or "").strip(),
            "summary": "",
            "error_detail": detail if isinstance(detail, dict) else {},
            "recoverable": recoverable,
        }

    result = {"ok": False, "url": "", "platform_line": "", "reason": "", "summary": ""}
    for line in stdout.splitlines():
        stripped = line.strip()
        if stripped.startswith("✓"):
            result["ok"] = True
            result["platform_line"] = stripped
        elif stripped.startswith("✗"):
            result["platform_line"] = stripped
        elif stripped.startswith("http") and result["ok"]:
            result["url"] = stripped
        elif stripped.startswith("同步完成"):
            result["summary"] = stripped
        elif result["platform_line"] and not result["ok"] and stripped and not stripped.startswith("http"):
            # The line right after ✗ is the failure reason.
            if not result["reason"] and "同步完成" not in stripped:
                result["reason"] = stripped
    return result
