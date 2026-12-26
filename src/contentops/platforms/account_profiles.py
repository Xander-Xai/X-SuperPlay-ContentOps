"""Per-account browser profile selection and logged-in account identity checks.

Why this module exists
----------------------
The two editorial accounts share the same delivery scripts, but a persistent
Chromium profile can hold only **one logged-in account per platform**. Before
this module both accounts used the same ``.runtime/wechatsync-browser`` and
``.runtime/juejin-browser`` directories, so running both accounts required
logging out and back in between batches — and a forgotten switch could write a
draft into the wrong account.

Rules
-----
* Each account owns its own profile directory.
* The legacy directories (``wechatsync-browser`` / ``juejin-browser``) stay
  bound to ``x-superplay-future-intelligence`` because that is the account they
  were first logged in with. They are never used as a fallback for another
  account.
* A logged-in identity check compares the platform account name shown by the
  browser with the expected manifest alias (for example ``1024`` must appear in
  ``X超玩·1024``). The check is a guard, not proof of ownership: it refuses
  obvious mismatches such as a 未来智能 session being used for a 1024 batch.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[3]
IDENTITIES_FILE = ROOT / "config" / "accounts" / "platform_account_identities.json"

#: Account slug -> directory suffix used for its isolated profile.
PROFILE_KEYS: dict[str, str] = {
    "x-superplay-1024": "1024",
    "x-superplay-future-intelligence": "future-intelligence",
}

#: Legacy shared directories and the account they are bound to.
LEGACY_PROFILE_DIRS: dict[str, str] = {
    "wechatsync-browser": "x-superplay-future-intelligence",
    "juejin-browser": "x-superplay-future-intelligence",
}

#: WeChatSync popup platform name -> graphic platform id.
BRIDGE_PLATFORM_LABELS: dict[str, str] = {
    "zhihu": "知乎",
    "csdn": "CSDN",
    "toutiao": "头条",
    "weibo": "微博",
    "juejin": "掘金",
    "wechat_article": "微信公众号",
    "x": "X",
}

_SAFE_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_NON_IDENTITY = re.compile(r"[\s·・•.\-_/|]+")


def profile_key(account_slug: str) -> str:
    """Return the directory suffix for an account slug; fail closed on odd input."""
    slug = str(account_slug or "").strip()
    known = PROFILE_KEYS.get(slug)
    if known:
        return known
    if not _SAFE_SLUG.fullmatch(slug):
        raise ValueError(f"ACCOUNT_PROFILE_UNSAFE: {account_slug!r}")
    return slug


def _profile_dir(base: str, account_slug: str, *, root: Path = ROOT) -> Path:
    slug = str(account_slug or "").strip()
    if not slug:
        raise ValueError("ACCOUNT_SLUG_REQUIRED")
    key = profile_key(slug)
    if LEGACY_PROFILE_DIRS.get(base) == slug:
        return Path(root) / ".runtime" / base
    return Path(root) / ".runtime" / f"{base}-{key}"


def wechatsync_profile_dir(account_slug: str, *, root: Path = ROOT) -> Path:
    """Per-account persistent profile for the WeChatSync bridge browser."""
    return _profile_dir("wechatsync-browser", account_slug, root=root)


def juejin_profile_dir(account_slug: str, *, root: Path = ROOT) -> Path:
    """Per-account persistent profile for the direct Playwright Juejin browser."""
    return _profile_dir("juejin-browser", account_slug, root=root)


def normalize_identity(value: str) -> str:
    """Casefold and strip spacing/middle dots so ``X超玩·1024`` matches ``1024``."""
    return _NON_IDENTITY.sub("", str(value or "").strip().lstrip("@").casefold())


def identity_matches(expected_alias: str, observed_name: str) -> bool:
    """True when the observed platform account string names the expected alias.

    Empty values never match. Accept the exact alias or its established brand prefix.
    """
    expected = normalize_identity(expected_alias)
    observed = normalize_identity(observed_name)
    if not expected or not observed:
        return False
    return observed in {expected, "x超玩" + expected}


def parse_account_rows(rows: Any) -> dict[str, dict[str, Any]]:
    """Normalize the extension popup's account rows.

    Each row is ``{"name": platform, "status": username-or-"已登录"/"去登录"}``
    as read from the popup DOM. Returns ``{platform_name: {...}}``.
    """
    parsed: dict[str, dict[str, Any]] = {}
    if not isinstance(rows, list):
        return parsed
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        name = str(row.get("name") or "").strip()
        status = str(row.get("status") or "").strip()
        if not name:
            continue
        logged_in = bool(status) and not status.startswith("去登录") and status != "未登录"
        username = "" if status in {"", "已登录"} or not logged_in else status
        if name.casefold() in {"x", "twitter", "x (twitter)", "x/twitter"}:
            name = "X"
        parsed[name] = {"logged_in": logged_in, "username": username, "status": status}
    return parsed


def verify_logged_in_identity(
    *,
    expected_by_platform: Mapping[str, str],
    observed: Mapping[str, Mapping[str, Any]],
    labels: Mapping[str, str] | None = None,
    account_slug: str = "",
    root: Path = ROOT,
) -> dict[str, Any]:
    """Compare expected manifest aliases with the popup's logged-in accounts.

    When ``account_slug`` is given, owner-confirmed display names from
    ``config/accounts/platform_account_identities.json`` are accepted in
    addition to the manifest alias.
    """
    label_map = dict(labels or BRIDGE_PLATFORM_LABELS)
    platforms: dict[str, dict[str, Any]] = {}
    for platform_id, expected in expected_by_platform.items():
        expected_text = str(expected or "").strip()
        label = label_map.get(platform_id, "")
        entry = observed.get(label) if label else None
        if not label or entry is None:
            platforms[platform_id] = {
                "ok": False, "reason": "PLATFORM_NOT_FOUND",
                "expected": expected_text, "observed": "", "label": label,
            }
            continue
        username = str(entry.get("username") or "").strip()
        accepted = accepted_identities(account_slug, platform_id, expected_text, root=root) if account_slug else [expected_text]
        matched = any(identity_matches(alias, username) for alias in accepted)
        if not entry.get("logged_in"):
            platforms[platform_id] = {
                "ok": False, "reason": "NOT_LOGGED_IN",
                "expected": expected_text, "observed": username, "label": label,
            }
        elif matched:
            platforms[platform_id] = {
                "ok": True, "reason": "MATCHED",
                "expected": expected_text, "observed": username, "label": label,
            }
        else:
            platforms[platform_id] = {
                "ok": False, "reason": "ACCOUNT_MISMATCH",
                "expected": expected_text, "observed": username, "label": label,
            }
    return {"ok": bool(platforms) and all(item["ok"] for item in platforms.values()),
            "platforms": platforms}


def load_confirmed_identities(*, root: Path = ROOT) -> dict[str, Any]:
    path = Path(root) / "config" / "accounts" / "platform_account_identities.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    accounts = doc.get("accounts") if isinstance(doc, dict) else None
    return accounts if isinstance(accounts, dict) else {}


def accepted_identities(
    account_slug: str, platform_id: str, expected_alias: str, *, root: Path = ROOT,
) -> list[str]:
    names: list[str] = []
    expected = str(expected_alias or "").strip()
    if expected:
        names.append(expected)
    entry = (load_confirmed_identities(root=root).get(str(account_slug or "").strip()) or {}).get(platform_id)
    if isinstance(entry, dict):
        for item in entry.get("accepted_names") or []:
            text = str(item or "").strip()
            if text and text not in names:
                names.append(text)
    return names


def identity_matches_confirmed(
    account_slug: str, platform_id: str, expected_alias: str, observed_name: str, *, root: Path = ROOT,
) -> bool:
    return any(
        identity_matches(alias, observed_name)
        for alias in accepted_identities(account_slug, platform_id, expected_alias, root=root)
    )


def juejin_identity_matches(
    account_slug: str, expected_alias: str, probe: Mapping[str, Any] | None, *, root: Path = ROOT,
) -> bool:
    """True when a Juejin login probe names the expected alias or a confirmed identity."""
    if not isinstance(probe, Mapping) or not probe.get("ok"):
        return False
    user_name = str(probe.get("user_name") or "")
    if identity_matches_confirmed(account_slug, "juejin", expected_alias, user_name, root=root):
        return True
    user_id = str(probe.get("user_id") or "").strip()
    if not user_id:
        return False
    entry = (load_confirmed_identities(root=root).get(str(account_slug or "").strip()) or {}).get("juejin")
    if not isinstance(entry, dict):
        return False
    ids = [str(item).strip() for item in entry.get("accepted_user_ids") or [] if str(item).strip()]
    return user_id in ids


def expected_identity(account_slug: str, platform_id: str, *, root: Path = ROOT) -> str:
    if platform_id != "x":
        return {"x-superplay-1024": "1024", "x-superplay-future-intelligence": "未来智能"}.get(account_slug, "")
    path = Path(root) / "config" / "accounts" / f"{account_slug}.json"
    if not _SAFE_SLUG.fullmatch(account_slug):
        return ""
    try:
        dna = json.loads(path.read_text(encoding="utf-8"))
        publication = (dna.get("x_editorial") or {}).get("publication") or dna.get("publication") or {}
        return str(publication.get("handle") or "").strip()
    except (OSError, ValueError, AttributeError):
        return ""
