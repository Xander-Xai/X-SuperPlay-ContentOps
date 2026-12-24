"""Shared Playwright Chromium executable resolver and launcher.

Fixes recurring Windows path drift (e.g. ``PLAYWRIGHT_BROWSERS_PATH`` pointing
at an absent ``D:\\Caches\\playwright`` while Chromium lives under
``AppData\\Local\\ms-playwright``). Standard-library only at import time;
Playwright is only passed in by callers when launching a browser.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping, Optional

_FULL_CANDIDATES = (
    ("chrome-win64", "chrome.exe"),
    ("chrome-win", "chrome.exe"),
    ("chrome-linux", "chrome"),
    ("chrome-mac", "Chromium.app", "Contents", "MacOS", "Chromium"),
)
_SHELL_CANDIDATES = (
    ("chrome-headless-shell-win64", "chrome-headless-shell.exe"),
    ("chrome-win64", "headless_shell.exe"),
    ("chrome-linux", "headless_shell"),
)


def _candidate_bases(env: Optional[Mapping[str, str]] = None) -> list[Path]:
    source = env if env is not None else os.environ
    bases: list[Path] = []
    env_dir = str(source.get("PLAYWRIGHT_BROWSERS_PATH") or "").strip()
    if env_dir:
        bases.append(Path(env_dir))
    local_pw = Path.home() / "AppData" / "Local" / "ms-playwright"
    if local_pw not in bases:
        bases.append(local_pw)
    d_pw = Path("D:/Caches/playwright")
    if d_pw not in bases:
        bases.append(d_pw)
    return bases


def _find_in_base(base: Path) -> Optional[Path]:
    if not base.is_dir():
        return None
    for rev in sorted(base.glob("chromium-*"), reverse=True):
        if not rev.is_dir():
            continue
        for parts in _FULL_CANDIDATES:
            exe = rev.joinpath(*parts)
            if exe.is_file():
                return exe
    for rev in sorted(base.glob("chromium_headless_shell-*"), reverse=True):
        if not rev.is_dir():
            continue
        for parts in _SHELL_CANDIDATES:
            exe = rev.joinpath(*parts)
            if exe.is_file():
                return exe
    return None


def resolve_chromium_executable(env: Optional[Mapping[str, str]] = None) -> Optional[str]:
    """Return the newest usable Chromium executable path across known bases."""
    for base in _candidate_bases(env):
        found = _find_in_base(base)
        if found is not None:
            return str(found)
    return None


def ensure_playwright_browsers_path(env: Optional[Mapping[str, str]] = None) -> Optional[str]:
    """Point ``PLAYWRIGHT_BROWSERS_PATH`` at the first base with a real binary."""
    for base in _candidate_bases(env):
        if _find_in_base(base) is not None:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(base)
            return str(base)
    return None


def launch_chromium(playwright: Any, *, headless: bool = True, **kwargs: Any) -> Any:
    """Launch Playwright Chromium using the resolved local executable when found."""
    exe = resolve_chromium_executable()
    if exe:
        return playwright.chromium.launch(headless=headless, executable_path=exe, **kwargs)
    return playwright.chromium.launch(headless=headless, **kwargs)
