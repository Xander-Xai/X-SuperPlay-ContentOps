"""Read-only pre-flight health check for all 7 graphic delivery channels.

Everything here is offline and non-mutating: no browser is launched, no network
request is made, and no secret or token value is ever read into output. Each
platform is classified as:

* ``READY_LOCAL`` — local prerequisites (extension >= 2.0.11, CLI/SDK, profile,
  credential slot presence) are present on this machine. This NEVER proves a
  live platform login session; ``live_login_verified`` is always ``False``.
* ``MANUAL_FALLBACK`` — one or more local automation prerequisites are missing,
  so the operator should deliver via the local reviewed manual handoff package.
"""

from __future__ import annotations

import importlib.util
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from . import graphic_specs, wcs_bridge

SCHEMA = "contentops.channel-health/v1"
ROOT = Path(__file__).resolve().parents[3]


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def _probe_wechatsync(root: Path) -> dict[str, Any]:
    ext_dir = root / ".runtime" / "wechatsync-ext"
    profile_dir = root / ".runtime" / "wechatsync-browser"
    cli_entry = root / ".runtime" / "multichannel-tools" / "node_modules" / "@wechatsync" / "cli" / "dist" / "index.js"
    token_file = root / ".runtime" / "wechatsync-token.txt"
    config_file = root / ".runtime" / "wechatsync-config" / "config.json"

    ext_ok = False
    ext_version = ""
    ext_error = ""
    try:
        ext_version = wcs_bridge.ensure_supported_extension(ext_dir)
        ext_ok = True
    except wcs_bridge.BridgeError as exc:
        ext_error = str(exc)

    cli_ok = cli_entry.is_file()
    playwright_ok = _module_available("playwright")
    chromium_ok = bool(wcs_bridge._resolve_chromium_executable())
    profile_ok = profile_dir.is_dir()
    token_cached = bool(token_file.is_file() and token_file.read_text(encoding="utf-8", errors="ignore").strip())
    if not token_cached and config_file.is_file():
        token_cached = '"token"' in config_file.read_text(encoding="utf-8", errors="ignore")

    blockers: list[str] = []
    if not ext_ok:
        blockers.append(f"EXTENSION_UNSUPPORTED:{ext_error or 'missing'}")
    if not cli_ok:
        blockers.append("WECHATSYNC_CLI_MISSING")
    if not playwright_ok:
        blockers.append("PLAYWRIGHT_NOT_INSTALLED")
    if not chromium_ok:
        blockers.append("CHROMIUM_EXECUTABLE_MISSING")
    if not profile_ok:
        blockers.append("WECHATSYNC_PROFILE_MISSING")

    return {
        "ok": not blockers,
        "extension_version": ext_version or None,
        "extension_supported": ext_ok,
        "cli_installed": cli_ok,
        "playwright_installed": playwright_ok,
        "chromium_found": chromium_ok,
        "profile_present": profile_ok,
        "cached_token_present": token_cached,
        "blockers": blockers,
    }


def _probe_wechat_api(root: Path) -> dict[str, Any]:
    env_file = root / ".private" / "wechat.env"
    env_present = env_file.is_file()
    requests_ok = _module_available("requests")
    blockers: list[str] = []
    if not env_present:
        blockers.append("WECHAT_ENV_MISSING")
    if not requests_ok:
        blockers.append("REQUESTS_NOT_INSTALLED")
    return {
        "ok": not blockers,
        "credential_file_present": env_present,
        "requests_installed": requests_ok,
        "blockers": blockers,
    }


def _probe_juejin_playwright(root: Path) -> dict[str, Any]:
    profile_dir = root / ".runtime" / "juejin-browser"
    playwright_ok = _module_available("playwright")
    chromium_ok = bool(wcs_bridge._resolve_chromium_executable())
    profile_ok = profile_dir.is_dir()
    blockers: list[str] = []
    if not playwright_ok:
        blockers.append("PLAYWRIGHT_NOT_INSTALLED")
    if not chromium_ok:
        blockers.append("CHROMIUM_EXECUTABLE_MISSING")
    if not profile_ok:
        blockers.append("JUEJIN_PROFILE_MISSING")
    return {
        "ok": not blockers,
        "playwright_installed": playwright_ok,
        "chromium_found": chromium_ok,
        "profile_present": profile_ok,
        "blockers": blockers,
    }


def inspect_channels(
    *,
    root: Path = ROOT,
    platforms: list[str] | tuple[str, ...] | None = None,
    as_of: date | str | None = None,
) -> dict[str, Any]:
    """Inspect local readiness for all (or selected) graphic channels."""
    root = Path(root).resolve()
    all_ids = list(graphic_specs.platform_ids())
    selected = list(platforms) if platforms else all_ids
    unknown = [pid for pid in selected if pid not in all_ids]
    if unknown:
        raise ValueError(f"UNKNOWN_PLATFORM: {', '.join(unknown)}")

    wcs = _probe_wechatsync(root) if any(pid in {"zhihu", "csdn", "toutiao", "weibo"} for pid in selected) else {}
    wx = _probe_wechat_api(root) if "wechat_article" in selected else {}
    jj = _probe_juejin_playwright(root) if "juejin" in selected else {}
    freshness = graphic_specs.check_rule_freshness(as_of=as_of)

    channels_out: list[dict[str, Any]] = []
    for pid in selected:
        spec_row = graphic_specs.spec(pid)
        comp = graphic_specs.compliance(pid)
        if pid == "wechat_article":
            status = "READY_LOCAL" if wx["ok"] else "MANUAL_FALLBACK"
            blockers = list(wx["blockers"])
            channel_id = "wechatpy:draft"
            details = {k: v for k, v in wx.items() if k != "blockers"}
        elif pid == "juejin":
            status = "READY_LOCAL" if jj["ok"] else "MANUAL_FALLBACK"
            blockers = list(jj["blockers"])
            channel_id = "playwright:juejin"
            details = {k: v for k, v in jj.items() if k != "blockers"}
        elif pid == "x":
            from contentops.platforms.delivery_gate import X_POLICY_REFUSAL
            status = "MANUAL_FALLBACK"
            blockers = [X_POLICY_REFUSAL]
            channel_id = "manual_native_editor"
            details = {"local_manual_preparation": True, "automated_draft_supported": False,
                       "browser_bridge": "POLICY_HOLD", "official_api": "UNVERIFIED_CANDIDATE"}
        else:
            status = "READY_LOCAL" if wcs["ok"] else "MANUAL_FALLBACK"
            blockers = list(wcs["blockers"])
            channel_id = graphic_specs.primary_channel(pid)
            details = {k: v for k, v in wcs.items() if k != "blockers"}

        channels_out.append({
            "platform_id": pid,
            "display_name": spec_row["display_name"],
            "channel": channel_id,
            "status": status,
            "blockers": blockers,
            "details": details,
            "first_release_sensitive": bool(comp.get("first_release_sensitive")),
            "daily_cap_recommended": comp.get("daily_cap_recommended"),
            "live_login_verified": False,
        })

    ready_count = sum(1 for row in channels_out if row["status"] == "READY_LOCAL")
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "network_called": False,
        "live_login_verified": False,
        "published": False,
        "publish_authorized": False,
        "production_ready": False,
        "summary": {
            "total": len(channels_out),
            "ready_local": ready_count,
            "manual_fallback": len(channels_out) - ready_count,
            "rules_fresh": freshness["ok"],
        },
        "rules_freshness": freshness,
        "channels": channels_out,
        "note": "READY_LOCAL 仅表示本机运行依赖与配置目录就位，不代表平台已登录或实账号已验收。",
    }
