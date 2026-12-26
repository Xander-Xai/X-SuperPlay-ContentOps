"""Tests for per-account browser profiles and logged-in identity checks."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.platforms import account_profiles  # noqa: E402


def test_profile_dirs_are_isolated_per_account(tmp_path: Path) -> None:
    a = account_profiles.wechatsync_profile_dir("x-superplay-1024", root=tmp_path)
    b = account_profiles.wechatsync_profile_dir("x-superplay-future-intelligence", root=tmp_path)
    assert a != b
    assert a.name == "wechatsync-browser-1024"
    assert b.name == "wechatsync-browser"

    ja = account_profiles.juejin_profile_dir("x-superplay-1024", root=tmp_path)
    jb = account_profiles.juejin_profile_dir("x-superplay-future-intelligence", root=tmp_path)
    assert ja != jb
    assert ja.name == "juejin-browser-1024"
    assert jb.name == "juejin-browser"


def test_legacy_profiles_are_never_shared_with_the_other_account(tmp_path: Path) -> None:
    assert account_profiles.wechatsync_profile_dir("x-superplay-1024", root=tmp_path) != (
        tmp_path / ".runtime" / "wechatsync-browser"
    )
    assert account_profiles.juejin_profile_dir("x-superplay-1024", root=tmp_path) != (
        tmp_path / ".runtime" / "juejin-browser"
    )


def test_profile_slug_rejects_path_traversal(tmp_path: Path) -> None:
    for bad in ("../escape", "a/b", "UPPER", ""):
        with pytest.raises(ValueError):
            account_profiles.wechatsync_profile_dir(bad, root=tmp_path)


def test_identity_matches_normalizes_common_separators() -> None:
    assert account_profiles.identity_matches("未来智能", "X超玩·未来智能")
    assert account_profiles.identity_matches("未来智能", "X超玩未来智能")
    assert account_profiles.identity_matches("1024", "X超玩·1024")
    assert account_profiles.identity_matches("1024", "X超玩1024")
    assert not account_profiles.identity_matches("1024", "X超玩·未来智能")
    assert not account_profiles.identity_matches("未来智能", "X超玩·1024")
    assert not account_profiles.identity_matches("", "X超玩·1024")
    assert not account_profiles.identity_matches("1024", "")
    assert not account_profiles.identity_matches("1024", "fake1024")


def test_parse_account_rows_marks_login_and_username() -> None:
    rows = [
        {"name": "知乎", "status": "X超玩·未来智能"},
        {"name": "CSDN", "status": "X超玩·未来智能"},
        {"name": "微信公众号", "status": "已登录"},
        {"name": "哔哩哔哩", "status": "去登录"},
        {"name": "头条", "status": "未登录"},
    ]
    parsed = account_profiles.parse_account_rows(rows)
    assert parsed["知乎"] == {"logged_in": True, "username": "X超玩·未来智能", "status": "X超玩·未来智能"}
    assert parsed["微信公众号"] == {"logged_in": True, "username": "", "status": "已登录"}
    assert parsed["哔哩哔哩"]["logged_in"] is False
    assert parsed["头条"]["logged_in"] is False


def test_verify_logged_in_identity_reports_each_failure_reason() -> None:
    observed = account_profiles.parse_account_rows([
        {"name": "知乎", "status": "X超玩·未来智能"},
        {"name": "CSDN", "status": "X超玩·未来智能"},
        {"name": "微博", "status": "X超玩·1024"},
    ])
    result = account_profiles.verify_logged_in_identity(
        expected_by_platform={
            "zhihu": "未来智能",
            "csdn": "1024",
            "weibo": "1024",
            "toutiao": "1024",
        },
        observed=observed,
    )
    assert result["ok"] is False
    assert result["platforms"]["zhihu"]["ok"] is True
    assert result["platforms"]["csdn"]["reason"] == "ACCOUNT_MISMATCH"
    assert result["platforms"]["csdn"]["observed"] == "X超玩·未来智能"
    assert result["platforms"]["weibo"]["ok"] is True
    assert result["platforms"]["toutiao"]["reason"] == "PLATFORM_NOT_FOUND"


def test_verify_logged_in_identity_all_matched() -> None:
    observed = account_profiles.parse_account_rows([
        {"name": "知乎", "status": "X超玩·1024"},
        {"name": "CSDN", "status": "X超玩·1024"},
        {"name": "头条", "status": "X超玩·1024"},
        {"name": "微博", "status": "X超玩·1024"},
    ])
    result = account_profiles.verify_logged_in_identity(
        expected_by_platform={"zhihu": "1024", "csdn": "1024", "toutiao": "1024", "weibo": "1024"},
        observed=observed,
    )
    assert result["ok"] is True


def test_owner_confirmed_identity_accepts_non_alias_nickname(tmp_path: Path) -> None:
    cfg = tmp_path / "config" / "platforms" / "platform_account_identities.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text(
        '{"accounts": {"x-superplay-1024": {"juejin": {'
        '"accepted_names": ["用户39966075463"], "accepted_user_ids": ["753589558450571"]}}}}',
        encoding="utf-8",
    )
    probe = {"ok": True, "user_name": "用户39966075463", "user_id": "753589558450571"}
    assert account_profiles.juejin_identity_matches("x-superplay-1024", "1024", probe, root=tmp_path)
    assert not account_profiles.juejin_identity_matches("x-superplay-1024", "1024", {"ok": True, "user_name": "别人", "user_id": "1"}, root=tmp_path)
    assert not account_profiles.juejin_identity_matches("x-superplay-1024", "1024", {"ok": False}, root=tmp_path)

def test_isolated_bridge_token_never_falls_back_to_legacy(tmp_path: Path, monkeypatch) -> None:
    from contentops.platforms import wcs_bridge

    legacy = tmp_path / "wechatsync-browser"
    isolated = tmp_path / "wechatsync-browser-1024"
    token_path = tmp_path / "wechatsync-token.txt"
    monkeypatch.setattr(wcs_bridge, "PROFILE_DIR", legacy)
    monkeypatch.setattr(wcs_bridge, "TOKEN_FILE", token_path)
    monkeypatch.setenv("WECHATSYNC_TOKEN", "test-legacy-token")
    assert not wcs_bridge.load_cached_token(profile_dir=isolated)
    assert wcs_bridge.load_cached_token(profile_dir=legacy) == "test-legacy-token"
    isolated_cache = wcs_bridge.profile_token_file(isolated)
    isolated_cache.write_text("test-isolated-token", encoding="utf-8")
    assert wcs_bridge.load_cached_token(profile_dir=isolated) == "test-isolated-token"
