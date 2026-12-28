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
    def _fake_bridge(pw, *, open_url="about:blank", refresh_token=False, profile_dir=None):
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


def _seed_planned_manifest(tmp_path: Path, monkeypatch) -> tuple[Path, Path, Path]:
    import graphic_daily

    root = tmp_path / "repo"
    batch = root / "projects" / "_local" / "20261224"
    batch.mkdir(parents=True)
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    for script_name, _ in graphic_daily.PLATFORMS.values():
        (root / "scripts" / script_name).touch()
    manifest = graphic_daily.template("2026-12-24")
    # Explicit historical fixture, not a current visual-evidence approval.
    manifest["required_gates"] = ["creator_grill"]
    manifest["source"]["reference"] = "owner-picked topic"
    for idx, account in enumerate(graphic_daily.ACCOUNTS):
        dna_path = root / "config" / "accounts" / f"{account}.json"
        dna_path.parent.mkdir(parents=True, exist_ok=True)
        dna_path.write_text(json.dumps({
            "slug": account,
            "platform_roles": {
                name.removesuffix("_deliver.py"): {"role": "editorial", "status": "DERIVED"}
                for name, _ in graphic_daily.PLATFORMS.values()
            },
        }), encoding="utf-8")
        research = batch / "research" / account
        (research / "00_preresearch").mkdir(parents=True, exist_ok=True)
        topic = f"Topic {idx}"
        angle = f"Angle {idx}"
        manifest["editorial"][account].update({
            "topic": topic,
            "angle": angle,
            "research_project": research.relative_to(root).as_posix(),
        })
        (research / "00_preresearch" / "content-intent.json").write_text(
            json.dumps({"account_id": account, "topic": topic, "route_mode": "USER_TOPIC"}),
            encoding="utf-8",
        )
        (research / "00_preresearch" / "evidence-list.json").write_text(
            json.dumps({"items": [{"title": "src", "url": "https://example.com/1"}]}),
            encoding="utf-8",
        )
    for index, row in enumerate(manifest["targets"]):
        slug = f"projects/_local/20261224/targets/{row['platform']}/{row['account']}"
        row["project"] = slug
        row["platform_account"] = f"{row['platform']}-{index}"
        row["content_id"] = f"20261224-{index:03d}"
        tdir = root / slug
        (tdir / "assets").mkdir(parents=True, exist_ok=True)
        (tdir / "assets" / "cover-16x9.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (tdir / "assets" / "fig1.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        meta = {
            "account_slug": row["account"],
            "content_id": row["content_id"],
            "title": f"Title {index}",
            "post_copy": {"parts": [f"Unique X copy {index} for {row['account']}"]},
        }
        if row["platform"] == "weibo":
            meta["cover"] = "assets/cover-16x9.png"
            meta["images"] = [{"path": "assets/fig1.png", "alt": "fig"}]
        meta_path = graphic_daily.target_metadata(tdir, row)
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        (tdir / "article.md").write_text(
            f"Distinct article body {index} for {row['account']}\n\n![fig](assets/fig1.png)\n",
            encoding="utf-8",
        )
    manifest_path = batch / "daily-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(batch_deliver, "ROOT", root)
    monkeypatch.setattr(graphic_daily.preresearch, "check", lambda _p: {
        "ok": True, "state": "APPROVED", "intent_bound_to_brief": True, "artifacts_sha256": "a" * 64,
    })
    monkeypatch.setattr(graphic_daily.creator_grill, "check_creator_grill", lambda *_a, **_k: {
        "ok": True, "status": "CONFIRMED", "grill_sha256": "b" * 64,
    })
    return root, batch, manifest_path


def test_batch_deliver_reads_daily_manifest_for_both_accounts(capsys, tmp_path: Path, monkeypatch) -> None:
    root, batch, manifest_path = _seed_planned_manifest(tmp_path, monkeypatch)

    seen: list[tuple[str, str, list[str]]] = []

    def _stub(pid: str):
        def _main(argv, *, session=None):
            seen.append((pid, argv[argv.index("--project") + 1], list(argv)))
            assert "--require-upstream-review" in argv
            if pid == "x":
                assert argv[argv.index("--id") + 1].startswith("20261224-")
                assert "--require-ready" in argv
            return 0
        return _main

    monkeypatch.setattr(batch_deliver, "MODULES", {
        pid: types.SimpleNamespace(main=_stub(pid)) for pid in batch_deliver.ALL_PLATFORMS
    })

    rc = batch_deliver.main(["--manifest", str(manifest_path)])

    receipt = json.loads((batch / "batch-delivery-preview.json").read_text(encoding="utf-8"))
    assert rc == 0
    assert receipt["status"] == "DRY_RUN_READY"
    assert len(receipt["selected"]) == 14
    assert len([row for row in seen if row[0] == "x"]) == 2
    assert len({row[1] for row in seen}) == 14
    assert json.loads(capsys.readouterr().out)["succeeded"] == 14


def test_batch_deliver_manifest_execute_enforces_single_account_and_handle_confirmation(
    capsys, tmp_path: Path, monkeypatch
) -> None:
    root, batch, manifest_path = _seed_planned_manifest(tmp_path, monkeypatch)
    monkeypatch.setattr(batch_deliver, "MODULES", {
        pid: types.SimpleNamespace(main=lambda _argv, *, session=None: 0)
        for pid in batch_deliver.ALL_PLATFORMS
    })

    # H1: multi-account execute is refused.
    rc_multi = batch_deliver.main(["--manifest", str(manifest_path), "--execute"])
    assert rc_multi == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "MULTIPLE_ACCOUNTS_PER_EXECUTION"

    # H1: single-account execute without matching --confirm-account is refused.
    rc_mismatch = batch_deliver.main([
        "--manifest", str(manifest_path),
        "--account", "x-superplay-1024",
        "--platforms", "x",
        "--confirm-account", "x:wrong-handle",
        "--execute",
    ])
    assert rc_mismatch == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "PLATFORM_ACCOUNT_IDENTITY_MISMATCH"

    # H1: exact handle confirmation records operator_attestation with machine_verified=False.
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    x_expected = next(
        row["platform_account"] for row in manifest["targets"]
        if row["platform"] == "x" and row["account"] == "x-superplay-1024"
    )
    rc_ok = batch_deliver.main([
        "--manifest", str(manifest_path),
        "--account", "x-superplay-1024",
        "--platforms", "x",
        "--confirm-account", f"x:{x_expected}",
        "--execute",
    ])
    assert rc_ok == 0
    receipt = json.loads(capsys.readouterr().out)
    item = receipt["results"][0]
    assert item["account_confirmed"] is True
    assert item["account_confirmation"]["expected_handle"] == x_expected
    assert item["account_confirmation"]["observed_handle"] == x_expected
    assert item["account_confirmation"]["machine_verified"] is False


def test_batch_deliver_preserves_redacted_diagnostics_on_failure(capsys, tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "csdn").mkdir()

    def _failing_main(_argv, *, session=None):
        print("failed_stage: upstream_review token=super-secret-value")
        return 2

    monkeypatch.setattr(batch_deliver, "MODULES", {
        "csdn": types.SimpleNamespace(main=_failing_main),
    })

    rc = batch_deliver.main(["--root", str(tmp_path), "--platforms", "csdn"])
    assert rc == 2
    receipt = json.loads(capsys.readouterr().out)
    diag = receipt["results"][0]["stage1"]["diagnostics"]
    assert "upstream_review" in diag["stdout_tail"]
    assert "super-secret-value" not in diag["stdout_tail"]
    assert "<redacted>" in diag["stdout_tail"]


def _bridge_identity_fixture(tmp_path: Path, monkeypatch):
    root, batch, manifest_path = _seed_planned_manifest(tmp_path, monkeypatch)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for row in manifest["targets"]:
        if row["platform"] == "zhihu":
            row["platform_account"] = "1024" if row["account"] == "x-superplay-1024" else "未来智能"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    invoked: list[tuple[str, bool]] = []
    profiles: list = []

    def _stub(argv, *, session=None):
        invoked.append(("exec" if "--execute" in argv else "dry", session is not None))
        if "--execute" in argv:
            project = Path(argv[argv.index("--project") + 1])
            receipt = batch_deliver._receipt_path("zhihu", project)
            receipt.parent.mkdir(parents=True, exist_ok=True)
            receipt.write_text(json.dumps({"fixture": "exec"}), encoding="utf-8")
        return 0

    monkeypatch.setattr(batch_deliver, "MODULES", {"zhihu": types.SimpleNamespace(main=_stub)})

    # Formal scope test double only: the real authority/receipt binding is
    # exercised end to end in tests/test_batch_authority.py.
    def _authority(entry, context, *, preview_required=True):
        return {"manifest_sha256": context["manifest_sha256"], "target": entry["key"],
                "handoff_receipt_sha256": "f" * 64}, batch_deliver._current_metadata(entry)

    @contextlib.contextmanager
    def _fixture_scope(*_a, **_kw):
        yield

    monkeypatch.setattr(batch_deliver, "_formal_authority", _authority)
    monkeypatch.setattr(batch_deliver.delivery_gate, "reviewed_draft_execution", _fixture_scope)
    monkeypatch.setattr(batch_deliver.delivery_gate, "require_formal_draft", lambda *_a, **_kw: None)
    monkeypatch.setattr(batch_deliver, "_execution_receipt_kind", lambda entry, *_a: "DRAFT_READBACK")

    @contextlib.contextmanager
    def _fake_bridge(pw, *, open_url="about:blank", refresh_token=False, profile_dir=None):
        profiles.append(profile_dir)
        yield {"token": "tok-123", "ext_id": "ext", "context": object()}

    monkeypatch.setattr(wcs_bridge, "bridge_session", _fake_bridge)
    monkeypatch.setattr(wcs_bridge, "ensure_playwright_browsers_path", lambda *a, **k: None)

    fake_pw_mod = types.ModuleType("playwright.sync_api")

    @contextlib.contextmanager
    def _fake_sync_pw():
        yield object()

    fake_pw_mod.sync_playwright = _fake_sync_pw
    monkeypatch.setitem(sys.modules, "playwright.sync_api", fake_pw_mod)
    return batch, manifest_path, invoked, profiles


def test_batch_deliver_execute_blocks_mismatched_bridge_account(capsys, tmp_path: Path, monkeypatch) -> None:
    batch, manifest_path, invoked, profiles = _bridge_identity_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(wcs_bridge, "probe_logged_in_accounts", lambda _ctx, _ext: {
        "知乎": {"logged_in": True, "username": "X超玩·未来智能", "status": "X超玩·未来智能"},
    })

    rc = batch_deliver.main([
        "--manifest", str(manifest_path), "--account", "x-superplay-1024",
        "--platforms", "zhihu", "--confirm-account", "zhihu:1024",
        "--confirmed-by", "Fixture Reviewer", "--execute",
    ])

    receipt = json.loads((batch / "batch-delivery-receipt.json").read_text(encoding="utf-8"))
    item = receipt["results"][0]
    assert rc == 2
    assert item["ok"] is False
    assert item["execute"]["error"].startswith("ACCOUNT_IDENTITY_MISMATCH")
    assert item["account_confirmed"] is False
    assert item["account_confirmation"]["machine_verified"] is False
    assert item["account_confirmation"]["observed_handle"] == "X超玩·未来智能"
    assert profiles and profiles[0].name == "wechatsync-browser-1024"
    assert invoked == []


def test_batch_deliver_execute_records_machine_verified_bridge_account(capsys, tmp_path: Path, monkeypatch) -> None:
    batch, manifest_path, invoked, profiles = _bridge_identity_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(wcs_bridge, "probe_logged_in_accounts", lambda _ctx, _ext: {
        "知乎": {"logged_in": True, "username": "X超玩·1024", "status": "X超玩·1024"},
    })

    rc = batch_deliver.main([
        "--manifest", str(manifest_path), "--account", "x-superplay-1024",
        "--platforms", "zhihu", "--confirm-account", "zhihu:1024",
        "--confirmed-by", "Fixture Reviewer", "--execute",
    ])

    receipt = json.loads((batch / "batch-delivery-receipt.json").read_text(encoding="utf-8"))
    item = receipt["results"][0]
    assert rc == 0
    assert item["ok"] is True
    assert item["account_confirmed"] is True
    assert item["account_confirmation"]["machine_verified"] is True
    assert item["account_confirmation"]["method"] == "wechatsync_popup_probe"
    assert item["account_confirmation"]["observed_handle"] == "X超玩·1024"
    assert profiles and profiles[0].name == "wechatsync-browser-1024"
    assert invoked == [("exec", True)]


def test_batch_deliver_uses_run_delivery_python_interface_without_fake_argv(
    capsys, tmp_path: Path, monkeypatch
) -> None:
    import hashlib
    from contentops.platforms import delivery_runner

    pdir = tmp_path / "csdn"
    pdir.mkdir()
    seen_requests: list[delivery_runner.DeliveryRequest] = []

    def _run_delivery(req: delivery_runner.DeliveryRequest) -> delivery_runner.DeliveryResult:
        seen_requests.append(req)
        receipt = {
            "schema": "contentops.csdn-deliver/v1",
            "platform": "csdn",
            "status": "DRY_RUN_READY",
            "published": False,
            "publish_authorized": False,
        }
        receipt_path = req.project_dir / "csdn-delivery-receipt-preview.json"
        receipt_path.write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")
        return delivery_runner.DeliveryResult(
            platform="csdn",
            returncode=0,
            ok=True,
            receipt=receipt,
            receipt_path=receipt_path,
        )

    def _forbid_main(*_a, **_k):
        raise AssertionError("batch_deliver must call run_delivery instead of faking CLI argv")

    monkeypatch.setattr(batch_deliver, "MODULES", {
        "csdn": types.SimpleNamespace(run_delivery=_run_delivery, main=_forbid_main),
    })

    rc = batch_deliver.main(["--root", str(tmp_path), "--platforms", "csdn"])
    assert rc == 0
    assert len(seen_requests) == 1
    assert seen_requests[0].platform == "csdn"
    assert seen_requests[0].project_dir == pdir.resolve()
    assert seen_requests[0].execute is False
    assert seen_requests[0].emit is False

    batch_out = json.loads(capsys.readouterr().out)
    diag = batch_out["results"][0]["stage1"]["diagnostics"]
    expected_sha = hashlib.sha256((pdir / "csdn-delivery-receipt-preview.json").read_bytes()).hexdigest()
    assert diag["receipt_ref"] == "csdn-delivery-receipt-preview.json"
    assert diag["receipt_sha256"] == expected_sha

    # Failure path through run_delivery also propagates redacted diagnostics and receipt ref
    def _fail_delivery(req: delivery_runner.DeliveryRequest) -> delivery_runner.DeliveryResult:
        receipt = {
            "schema": "contentops.csdn-deliver/v1",
            "platform": "csdn",
            "status": "BLOCKED",
            "failed_stage": "hard_gate",
            "reason": "BLOCKED_IN_RUNNER token=secret-value-123",
            "published": False,
            "publish_authorized": False,
        }
        receipt_path = req.project_dir / "csdn-delivery-receipt-attempt.json"
        receipt_path.write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")
        return delivery_runner.DeliveryResult(
            platform="csdn",
            returncode=2,
            ok=False,
            receipt=receipt,
            receipt_path=receipt_path,
            failed_stage="hard_gate",
            reason="BLOCKED_IN_RUNNER token=secret-value-123",
        )

    monkeypatch.setattr(batch_deliver, "MODULES", {
        "csdn": types.SimpleNamespace(run_delivery=_fail_delivery, main=_forbid_main),
    })
    rc_fail = batch_deliver.main(["--root", str(tmp_path), "--platforms", "csdn"])
    assert rc_fail == 2
    batch_fail = json.loads(capsys.readouterr().out)
    fail_diag = batch_fail["results"][0]["stage1"]["diagnostics"]
    assert fail_diag["receipt_ref"] == "csdn-delivery-receipt-attempt.json"
    assert fail_diag["failed_stage"] == "hard_gate"
    assert "secret-value-123" not in json.dumps(fail_diag, ensure_ascii=False)
    assert "<redacted>" in fail_diag["reason"]
