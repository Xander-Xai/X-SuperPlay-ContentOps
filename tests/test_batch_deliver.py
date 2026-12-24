"""Tests for WeChatSync JSON/cached-token upgrades and 4-stage batch_deliver."""

from __future__ import annotations

import contextlib
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import batch_deliver  # noqa: E402
from contentops.platforms import wcs_bridge  # noqa: E402


def test_parse_sync_result_json_success() -> None:
    stdout = json.dumps({
        "success": True,
        "successCount": 1,
        "failedCount": 0,
        "results": [{
            "platform": "zhihu",
            "success": True,
            "postUrl": "https://zhuanlan.zhihu.com/p/123456/edit",
        }],
    })
    parsed = wcs_bridge.parse_sync_result(stdout)
    assert parsed["ok"] is True
    assert parsed["url"] == "https://zhuanlan.zhihu.com/p/123456/edit"
    assert parsed["reason"] == ""
    assert wcs_bridge._detect_bridge_connected(stdout, "") is True


def test_parse_sync_result_json_error_and_offline() -> None:
    stdout = json.dumps({
        "success": False,
        "error": "Chrome/Edge 扩展未连接 (timeout)",
        "errorDetail": {"code": "EXTENSION_OFFLINE", "recoverable": False},
    })
    parsed = wcs_bridge.parse_sync_result(stdout)
    assert parsed["ok"] is False
    assert parsed["recoverable"] is False
    assert wcs_bridge._detect_bridge_connected(stdout, "") is False

    recoverable = json.dumps({
        "success": False,
        "successCount": 0,
        "failedCount": 1,
        "results": [{
            "platform": "toutiao",
            "success": False,
            "error": "标题超长",
            "errorDetail": {"code": "TITLE_TOO_LONG", "recoverable": True},
        }],
    })
    parsed2 = wcs_bridge.parse_sync_result(recoverable)
    assert parsed2["ok"] is False
    assert parsed2["recoverable"] is True
    assert parsed2["reason"] == "标题超长"
    assert wcs_bridge._detect_bridge_connected(recoverable, "") is True


def test_parse_sync_result_legacy_text_fallback() -> None:
    stdout = "  ✓ zhihu (草稿)\n    https://zhuanlan.zhihu.com/p/999/edit\n同步完成: 1 成功, 0 失败\n"
    parsed = wcs_bridge.parse_sync_result(stdout)
    assert parsed["ok"] is True
    assert parsed["url"] == "https://zhuanlan.zhihu.com/p/999/edit"
    assert wcs_bridge._detect_bridge_connected(stdout, "Chrome Extension 已连接") is True


def test_parse_auth_result_json_and_legacy() -> None:
    assert wcs_bridge.parse_auth_result('{"isAuthenticated": true, "username": "u1"}')["logged_in"] is True
    assert wcs_bridge.parse_auth_result('{"isAuthenticated": false, "error": "expired"}')["logged_in"] is False
    offline = wcs_bridge.parse_auth_result(
        '{"success": false, "error": "off", "errorDetail": {"code": "EXTENSION_OFFLINE"}}'
    )
    assert offline["logged_in"] is False and offline["offline"] is True
    assert wcs_bridge.parse_auth_result("✓ weibo 已登录")["logged_in"] is True
    assert wcs_bridge.parse_auth_result("✗ weibo 未登录")["logged_in"] is False


def test_load_cached_token_precedence(tmp_path: Path, monkeypatch) -> None:
    tok_file = tmp_path / "token.txt"
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    (cfg_dir / "config.json").write_text(json.dumps({"token": "from-config"}), encoding="utf-8")

    monkeypatch.setattr(wcs_bridge, "TOKEN_FILE", tok_file)
    monkeypatch.setattr(wcs_bridge, "CONFIG_DIR", cfg_dir)
    monkeypatch.delenv("WECHATSYNC_TOKEN", raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "empty-home"))

    assert wcs_bridge.load_cached_token() == "from-config"
    tok_file.write_text("from-file\n", encoding="utf-8")
    assert wcs_bridge.load_cached_token() == "from-file"
    monkeypatch.setenv("WECHATSYNC_TOKEN", "from-env")
    assert wcs_bridge.load_cached_token() == "from-env"


def test_batch_deliver_four_stage_single_session(tmp_path: Path, monkeypatch) -> None:
    events: list[str] = []
    for pid in batch_deliver.ALL_PLATFORMS:
        (tmp_path / pid).mkdir()

    def _make_stub(pid: str):
        def _main(argv, *, session=None):
            mode = "exec" if "--execute" in argv else "dry"
            events.append(f"{pid}:{mode}:sess={session is not None}")
            return 0
        return types.SimpleNamespace(main=_main)

    fake_modules = {pid: _make_stub(pid) for pid in batch_deliver.ALL_PLATFORMS}
    monkeypatch.setattr(batch_deliver, "MODULES", fake_modules)

    @contextlib.contextmanager
    def _fake_bridge(pw, *, open_url="about:blank", refresh_token=False):
        events.append("bridge:open")
        try:
            yield {"token": "tok-123", "ext_id": "ext", "context": object()}
        finally:
            events.append("bridge:close")

    monkeypatch.setattr(wcs_bridge, "bridge_session", _fake_bridge)
    monkeypatch.setattr(wcs_bridge, "ensure_playwright_browsers_path", lambda *a, **k: None)

    fake_pw_mod = types.ModuleType("playwright.sync_api")
    @contextlib.contextmanager
    def _fake_sync_pw():
        yield object()
    fake_pw_mod.sync_playwright = _fake_sync_pw
    monkeypatch.setitem(sys.modules, "playwright.sync_api", fake_pw_mod)

    rc = batch_deliver.main(["--root", str(tmp_path), "--x-id", "20261223-001", "--execute"])
    assert rc == 0
    receipt = json.loads((tmp_path / "batch-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "BATCH_VERIFIED"
    assert receipt["bridge_sessions_opened"] == 1
    assert receipt["succeeded"] == 7

    # Exact ordering: bridge opens once for zhihu/csdn/toutiao/weibo and closes before juejin.
    assert events.count("bridge:open") == 1
    assert events.count("bridge:close") == 1
    b_open = events.index("bridge:open")
    b_close = events.index("bridge:close")
    assert events[b_open + 1 : b_close] == [
        "zhihu:exec:sess=True",
        "csdn:exec:sess=True",
        "toutiao:exec:sess=True",
        "weibo:exec:sess=True",
    ]
    assert events.index("wechat_article:exec:sess=False") < b_open
    assert events.index("x:exec:sess=False") < b_open
    assert events.index("juejin:exec:sess=False") > b_close


def test_batch_deliver_skips_bridge_when_wechatsync_blocked(tmp_path: Path, monkeypatch) -> None:
    for pid in ("zhihu", "csdn", "juejin"):
        (tmp_path / pid).mkdir()

    def _fail_dry(argv, *, session=None):
        return 2

    def _ok_juejin(argv, *, session=None):
        return 0

    monkeypatch.setattr(batch_deliver, "MODULES", {
        "zhihu": types.SimpleNamespace(main=_fail_dry),
        "csdn": types.SimpleNamespace(main=_fail_dry),
        "juejin": types.SimpleNamespace(main=_ok_juejin),
    })

    def _must_not_open(*a, **k):
        raise AssertionError("bridge_session must not open when no WeChatSync platform passed Stage 1")

    monkeypatch.setattr(wcs_bridge, "bridge_session", _must_not_open)
    rc = batch_deliver.main([
        "--root", str(tmp_path),
        "--platforms", "zhihu,csdn,juejin",
        "--execute",
    ])
    assert rc == 2
    receipt = json.loads((tmp_path / "batch-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["bridge_sessions_opened"] == 0
    assert receipt["succeeded"] == 1
    assert receipt["failed"] == 2


def test_batch_deliver_emits_only_batch_json(capsys, tmp_path: Path, monkeypatch) -> None:
    for pid in batch_deliver.ALL_PLATFORMS:
        (tmp_path / pid).mkdir()

    def _noisy_main(_argv, *, session=None):
        print("platform diagnostic output")
        return 0

    monkeypatch.setattr(batch_deliver, "MODULES", {
        pid: types.SimpleNamespace(main=_noisy_main) for pid in batch_deliver.ALL_PLATFORMS
    })

    rc = batch_deliver.main(["--root", str(tmp_path)])

    captured = capsys.readouterr()
    assert rc == 0
    assert "platform diagnostic output" not in captured.out
    assert json.loads(captured.out)["status"] == "DRY_RUN_READY"


def test_batch_deliver_reads_daily_manifest_for_both_accounts(capsys, tmp_path: Path, monkeypatch) -> None:
    import graphic_daily

    root = tmp_path / "repo"
    batch = root / "projects" / "_local" / "20261224"
    batch.mkdir(parents=True)
    manifest = graphic_daily.template("2026-12-24")
    for index, row in enumerate(manifest["targets"]):
        slug = f"projects/_local/20261224/targets/{row['platform']}/{row['account']}"
        row["project"] = slug
        row["platform_account"] = f"{row['platform']}-{index}"
        row["content_id"] = f"20261224-{index:03d}"
        (root / slug).mkdir(parents=True)
    manifest["source"]["reference"] = "owner-picked topic"
    manifest_path = batch / "daily-manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(batch_deliver, "ROOT", root)

    seen: list[tuple[str, str]] = []

    def _stub(pid: str):
        def _main(argv, *, session=None):
            seen.append((pid, argv[argv.index("--project") + 1]))
            if pid == "x":
                assert argv[argv.index("--id") + 1].startswith("20261224-")
            return 0
        return _main

    monkeypatch.setattr(batch_deliver, "MODULES", {
        pid: types.SimpleNamespace(main=_stub(pid)) for pid in batch_deliver.ALL_PLATFORMS
    })

    rc = batch_deliver.main(["--manifest", str(manifest_path)])

    receipt = json.loads((batch / "batch-delivery-receipt.json").read_text(encoding="utf-8"))
    assert rc == 0
    assert receipt["status"] == "DRY_RUN_READY"
    assert len(receipt["selected"]) == 14
    assert len([row for row in seen if row[0] == "x"]) == 2
    assert len({row[1] for row in seen}) == 14
    assert json.loads(capsys.readouterr().out)["succeeded"] == 14
