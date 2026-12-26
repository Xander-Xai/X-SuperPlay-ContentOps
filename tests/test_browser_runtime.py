"""Unit tests for shared Playwright Chromium discovery and launch."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic import browser_runtime  # noqa: E402


def _touch_exe(base: Path, rev: str, sub: tuple[str, ...]) -> Path:
    target = base / rev
    exe = target.joinpath(*sub)
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"stub")
    return exe


def test_prefers_env_base_and_newest_revision(tmp_path: Path, monkeypatch) -> None:
    env_base = tmp_path / "env_pw"
    other_base = tmp_path / "home_pw"
    _touch_exe(env_base, "chromium-1100", ("chrome-win64", "chrome.exe"))
    newest = _touch_exe(env_base, "chromium-1254", ("chrome-win64", "chrome.exe"))
    _touch_exe(other_base, "chromium-1300", ("chrome-win64", "chrome.exe"))

    monkeypatch.setattr(browser_runtime.Path, "home", lambda: tmp_path / "nohome")
    found = browser_runtime.resolve_chromium_executable({"PLAYWRIGHT_BROWSERS_PATH": str(env_base)})
    assert found == str(newest)


def test_falls_back_when_env_base_missing(tmp_path: Path, monkeypatch) -> None:
    fake_home = tmp_path / "home"
    fallback = fake_home / "AppData" / "Local" / "ms-playwright"
    expected = _touch_exe(fallback, "chromium-1200", ("chrome-win64", "chrome.exe"))

    monkeypatch.setattr(browser_runtime.Path, "home", lambda: fake_home)
    monkeypatch.setattr(browser_runtime, "_candidate_bases", lambda env=None: [tmp_path / "missing", fallback])
    assert browser_runtime.resolve_chromium_executable({}) == str(expected)


def test_prefers_full_chromium_over_headless_shell(tmp_path: Path, monkeypatch) -> None:
    base = tmp_path / "pw"
    _touch_exe(base, "chromium_headless_shell-1300", ("chrome-headless-shell-win64", "chrome-headless-shell.exe"))
    full = _touch_exe(base, "chromium-1200", ("chrome-win64", "chrome.exe"))

    monkeypatch.setattr(browser_runtime, "_candidate_bases", lambda env=None: [base])
    assert browser_runtime.resolve_chromium_executable({}) == str(full)


def test_launch_chromium_passes_or_omits_executable_path(monkeypatch) -> None:
    calls: list[dict] = []

    def _fake_launch(**kwargs):
        calls.append(kwargs)
        return "browser"

    pw = SimpleNamespace(chromium=SimpleNamespace(launch=_fake_launch))

    monkeypatch.setattr(browser_runtime, "resolve_chromium_executable", lambda: "C:/fake/chrome.exe")
    browser_runtime.launch_chromium(pw, headless=True)
    assert calls[-1]["executable_path"] == "C:/fake/chrome.exe"

    monkeypatch.setattr(browser_runtime, "resolve_chromium_executable", lambda: None)
    browser_runtime.launch_chromium(pw, headless=True)
    assert "executable_path" not in calls[-1]


def test_returns_none_when_no_binary_exists(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(browser_runtime, "_candidate_bases", lambda env=None: [tmp_path / "empty"])
    assert browser_runtime.resolve_chromium_executable({}) is None
    assert browser_runtime.ensure_playwright_browsers_path({}) is None


def test_wechatsync_launchers_use_shared_browser_runtime() -> None:
    for rel in ("scripts/wechatsync_browser.py", "src/contentops/platforms/wcs_login.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "resolve_chromium_executable" in text, rel
        assert "ensure_supported_extension" in text, rel


def test_wechatsync_browser_masks_uuid_tokens_on_stdout() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("wechatsync_browser", ROOT / "scripts" / "wechatsync_browser.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sample = "Token: 11111111-2222-3333-4444-555555555555"
    masked = mod._mask_tokens(sample)
    assert "11111111-2222-3333-4444-555555555555" not in masked
    assert "1111...5555" in masked
    src = (ROOT / "scripts" / "wechatsync_browser.py").read_text(encoding="utf-8")
    assert "--rotate-token" in src and "--probe-accounts" in src
    juejin_src = (ROOT / "scripts" / "juejin_deliver.py").read_text(encoding="utf-8")
    assert "--login" in juejin_src
