"""Real local CSDN producer + deterministic transport-boundary tests.

All pictures, authors, sources and provider readbacks are fixtures. No real
account, browser session, platform API, publication or paid resource is used.
"""
import contextlib
import json
import io
import subprocess
from pathlib import Path
import sys
import tempfile
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import batch_deliver
import csdn_deliver
import graphic_daily
from contentops.graphic import visual_evidence
from contentops.platforms import delivery_gate, draft_attempts, graphic_brief, wcs_bridge
from test_graphic_visual_evidence import raster, signed_asset
from workflow_fixtures import prepare_research_and_grill, approve_delivery_copy
from contentops.workflow import preresearch


@pytest.fixture
def current(request):
    platform = getattr(request, "param", "csdn")
    private = ROOT / "projects" / "_local"
    private.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="batch-authority-fixture-", dir=private) as tmp:
        batch = Path(tmp)
        project = batch / "targets" / platform
        project.mkdir(parents=True)
        account = "x-superplay-future-intelligence"
        prepare_research_and_grill(project, account)
        intent = json.loads((project / preresearch.INTENT_FILE).read_text(encoding="utf-8"))
        router = project / preresearch.BRIEF_FILE
        router.parent.mkdir(parents=True, exist_ok=True)
        router.write_text(json.dumps({"schema": preresearch.BRIEF_SCHEMA, "intent": intent}), encoding="utf-8")
        cover = raster(project, "cover-16x9.png", "navy")
        if platform == "wechat_article":
            from PIL import Image
            cover = project / "assets" / "cover-235.png"
            Image.new("RGB", (1800, 766), "navy").save(cover)
        diagram = raster(project, "logic.png", "teal")
        topic = f"Synthetic workflow fixture for {project.name}"
        text = (
            "# Agent 工程恢复的边界\n\n## 一、预先固定控制流\n\n"
            + "可验证的控制流可以独立记录每个阶段的输入与输出，避免边界不明确时产生重复调用。\n\n" * 16
            + "这里的检查流程用下图说明。\n\n![恢复流程](assets/logic.png)\n\n"
            + "## 二、记录未知状态\n\n"
            + "无法取得确定结果的操作保留未知状态，后续由本人根据实际平台结果决定如何处理。\n\n" * 16
            + "完整的流程应以实际复算的结果为准，不应根据一个退出码断言外部操作成功。\n\n"
        )
        meta = {
            "schema": graphic_brief.DELIVERY_BRIEF_SCHEMA, "platform": platform,
            "account_slug": account, "content_id": "fixture-current-batch",
            "title": "Agent 工程恢复的边界", "digest": "说明如何确定流程状态与恢复边界。",
            "category": "人工智能", "tags": ["Agent", "Python"],
            "article_path": "article.md", "visual_evidence_required": True,
            "creator_grill_required": True, "writing_context_required": True,
            "cover": cover.relative_to(project).as_posix(),
            "ai_assistance": "yes", "lead": "通过状态记录确定可恢复的边界。",
            "feed_post": "把执行状态与确认结果分开，避免重复提交。#AI开发# #工程实践#",
            "cover_evidence": signed_asset(project, cover, role="cover", origin="deterministic_raster",
                                           alt="恢复边界", synthetic=True),
            "images": [signed_asset(project, diagram, role="diagram", origin="deterministic_raster",
                                    alt="恢复流程", synthetic=True)],
        }
        meta["images"][0]["placement_anchor"] = "这里的检查流程用下图说明。"
        (project / "article.md").write_text(text, encoding="utf-8")
        context = graphic_brief.record_writing_context(project, account, platform, root=ROOT)
        meta["writing_context_sha256"] = context["context_sha256"]
        (project / "brief.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        manifest = graphic_daily.template("2026-12-25")
        manifest["source"]["reference"] = "synthetic test input"
        manifest["editorial"][account].update(topic=topic, angle="实际可核的恢复边界",
                                               research_project=project.relative_to(ROOT).as_posix())
        for row in manifest["targets"]:
            if row["account"] == account and row["platform"] == platform:
                row.update(project=project.relative_to(ROOT).as_posix(), platform_account=f"fixture-{platform}",
                           content_id=meta["content_id"])
            else:
                row["skip_reason"] = "not selected by offline fixture"
        manifest_path = batch / "daily-manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        approve_delivery_copy(project)
        argv = ["--manifest", str(manifest_path), "--account", account, "--platforms", platform,
                "--confirm-account", f"{platform}:fixture-{platform}", "--confirmed-by", "Fixture Human", "--execute"]
        actual = graphic_daily.plan(ROOT, manifest)
        selected = next(r for r in actual["targets"] if r["content_id"] == meta["content_id"])
        assert selected["status"] == "READY_TO_BUILD", selected["blockers"]
        # A separate human target-artifact decision, not just the copy approval.
        native = batch_deliver.MODULES[platform]
        preview_args = ["--project", str(project), "--require-upstream-review"]
        if platform == "toutiao":
            preview_args.append("--skip-preview-png")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            rc = native.main(preview_args)
        assert rc == 0, output.getvalue()[-1800:]
        receipt = json.loads(graphic_daily.delivery_receipt_path(project, selected).read_text(encoding="utf-8"))
        if platform == "wechat_article" and receipt["status"] == "PREVIEW_ONLY":
            # The pinned validator is not installed on every cloud. A rendered
            # local HTML is retained but must not receive a formal draft gate.
            with pytest.raises(ValueError, match="rendition"):
                graphic_daily.handoff_review(ROOT, manifest_path, platform, account,
                                             "Fixture Handoff Reviewer", confirm=True)
        else:
            accepted = graphic_daily.handoff_review(ROOT, manifest_path, platform, account,
                                                     "Fixture Handoff Reviewer", confirm=True)
            assert accepted["handoff_review"]["handoff_kind"] == "LOCAL_PREVIEW"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        yield batch, project, manifest, meta, argv


def fake_bridge(monkeypatch, calls, *, before_entry=None):
    @contextlib.contextmanager
    def browser():
        calls.append("browser")
        yield object()
    @contextlib.contextmanager
    def bridge(*_a, **_kw):
        calls.append("bridge")
        if before_entry:
            before_entry()
        yield {"fixture": True, "token": "fixture", "context": object()}
    module = types.ModuleType("playwright.sync_api")
    module.sync_playwright = browser
    monkeypatch.setitem(sys.modules, "playwright.sync_api", module)
    monkeypatch.setattr(wcs_bridge, "bridge_session", bridge)
    monkeypatch.setattr(wcs_bridge, "ensure_playwright_browsers_path", lambda: None)


def install_native_preview(monkeypatch, calls, *, scenario):
    original = csdn_deliver.main
    def main(argv, session=None):
        if "--execute" not in argv:
            calls.append("native-preview")
            return original(argv)
        project = Path(argv[argv.index("--project") + 1])
        scope = delivery_gate.require_formal_draft("csdn", project)
        assert scope.stamp["handoff_reviewer"] == "Fixture Handoff Reviewer"
        calls.append("fixture-send")
        path = project / "csdn-delivery-receipt.json"
        if scenario == "exit-only":
            return 0
        if scenario == "failure":
            return 2
        elif scenario == "fixture-readback":
            doc = json.loads(path.read_text(encoding="utf-8"))
            doc.update(status="DRAFT_VERIFIED", draft_url="https://editor.csdn.net/fixture",
                       readback={"ok": True}, fixture=True)
            path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            return 0
        raise AssertionError(scenario)
    monkeypatch.setitem(batch_deliver.MODULES, "csdn", types.SimpleNamespace(main=main))


def test_real_native_preview_exit_code_not_delivery(current, capsys, monkeypatch):
    batch, project, _, meta, argv = current
    calls = []
    fake_bridge(monkeypatch, calls)
    install_native_preview(monkeypatch, calls, scenario="exit-only")
    assert batch_deliver.main(argv) == 2
    report = json.loads(capsys.readouterr().out)
    row = report["results"][0]
    assert calls == ["browser", "bridge", "fixture-send"], report
    assert row["stage1"]["evidence_kind"] == "REVIEWED_LOCAL_PREVIEW" and row["execute"]["error"] == "CURRENT_HANDOFF_RECEIPT_REQUIRED"
    assert not row["ok"] and report["verified_draft_readbacks"] == 0
    assert report["published"] is False
    native_path = project / "csdn-delivery-receipt.json"
    native = json.loads(native_path.read_text(encoding="utf-8"))
    assert visual_evidence.current_receipt_kind(project, meta, native,
            {"platform":"csdn","account":meta["account_slug"],"content_id":meta["content_id"]}) == "LOCAL_PREVIEW"
    path = project / native["preview_html"].removeprefix("project://")
    assert "<html" in path.read_text(encoding="utf-8") or "<!DOCTYPE" in path.read_text(encoding="utf-8")
    native_bytes = native_path.read_bytes()
    for _ in range(2):
        assert batch_deliver.main(argv) == 2
        again = json.loads(capsys.readouterr().out)
        assert again["results"][0]["stage1"]["error"] == "EXISTING_EXTERNAL_DRAFT_OR_ATTEMPT_RECONCILE"
        assert native_path.read_bytes() == native_bytes
    assert calls.count("fixture-send") == 1
    assert list(batch.glob("batch-delivery-receipt.history-*.json"))
    # Interleave a different target report and an alternate preview report.
    # Neither may erase the previous uncertain send from the batch authority.
    other = ["--manifest", argv[argv.index("--manifest")+1], "--platforms", "x",
             "--account", meta["account_slug"]]
    assert batch_deliver.main(other) == 2
    capsys.readouterr()
    preview_args = ["--manifest", argv[argv.index("--manifest")+1], "--platforms", "csdn",
                    "--account", meta["account_slug"], "--output", str(batch/"batch-preview.json")]
    assert batch_deliver.main(preview_args) == 2
    capsys.readouterr()
    assert batch_deliver.main(argv) == 2
    latest = json.loads(capsys.readouterr().out)
    assert latest["results"][0]["stage1"]["error"] == "EXISTING_EXTERNAL_DRAFT_OR_ATTEMPT_RECONCILE"
    assert calls.count("fixture-send") == 1 and native_path.read_bytes() == native_bytes



def test_same_current_fixture_readback_reused_without_second_send(current, capsys, monkeypatch):
    batch, project, _, _, argv = current
    calls = []
    fake_bridge(monkeypatch, calls)
    install_native_preview(monkeypatch, calls, scenario="fixture-readback")
    assert batch_deliver.main(argv) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["verified_draft_readbacks"] == 1 and report["published"] is False
    published_native = project / "csdn-delivery-receipt.json"

    native_bytes = published_native.read_bytes()
    other = ["--manifest", argv[argv.index("--manifest")+1], "--platforms", "x",
             "--account", "x-superplay-future-intelligence"]
    assert batch_deliver.main(other) == 2
    capsys.readouterr()
    preview_args = ["--manifest", argv[argv.index("--manifest")+1], "--platforms", "csdn",
                    "--account", "x-superplay-future-intelligence",
                    "--output", str(batch/"batch-preview.json")]
    assert batch_deliver.main(preview_args) == 2
    capsys.readouterr()
    assert batch_deliver.main(argv) == 0
    again = json.loads(capsys.readouterr().out)
    assert again["reused_existing"] == 1 and again["bridge_sessions_opened"] == 0
    assert calls.count("fixture-send") == 1 and native_bytes == published_native.read_bytes()
    preview = project / "deliveries" / "preview-csdn.html"
    preview.write_text("changed output", encoding="utf-8")
    assert batch_deliver.main(argv) == 2
    changed = json.loads(capsys.readouterr().out)
    assert changed["results"][0]["stage1"]["error"] == "CURRENT_REVIEWED_ARTIFACT_CHANGED"
    assert calls.count("fixture-send") == 1 and native_bytes == published_native.read_bytes()


def test_manifest_account_and_stale_approval_precede_transport(current, capsys, monkeypatch):
    batch, project, manifest, _, argv = current
    def forbidden(*_args, **_kwargs):
        raise AssertionError("unapproved target must not open or produce")
    monkeypatch.setattr(batch_deliver, "_invoke_platform", forbidden)
    monkeypatch.setattr(wcs_bridge, "bridge_session", forbidden)
    no_owner = argv.copy()
    ix = no_owner.index("--confirmed-by")
    del no_owner[ix:ix+2]
    assert batch_deliver.main(no_owner) == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "NAMED_HUMAN_DRAFT_CONFIRMATION_REQUIRED"
    assert batch_deliver.main(argv + ["--confirm-account", "csdn:fixture-csdn"]) == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "PLATFORM_ACCOUNT_IDENTITY_MISMATCH"
    invalid_out = batch / "targets" / "csdn" / "brief.json"
    prior = invalid_out.read_bytes()
    assert batch_deliver.main(argv + ["--output", str(invalid_out)]) == 2
    assert json.loads(capsys.readouterr().out)["reason"].startswith("BATCH_")
    assert invalid_out.read_bytes() == prior
    (project / "article.md").write_text((project / "article.md").read_text(encoding="utf-8")+
                                       "\n\n未审定的新增事实。", encoding="utf-8")
    assert batch_deliver.main(argv) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["results"][0]["stage1"]["error"] == "CURRENT_UPSTREAM_COPY_REVIEW_REQUIRED"


def test_rechecks_changed_source_after_preview_before_provider(current, capsys, monkeypatch):
    _, project, _, _, argv = current
    calls = []
    def change():
        (project / "article.md").write_text((project / "article.md").read_text(encoding="utf-8") +
                                            "\n\n新的未审文字。", encoding="utf-8")
    install_native_preview(monkeypatch, calls, scenario="exit-only")
    fake_bridge(monkeypatch, calls, before_entry=change)
    assert batch_deliver.main(argv) == 2
    report = json.loads(capsys.readouterr().out)
    assert calls == ["browser", "bridge"], report
    assert report["results"][0]["execute"]["error"] == "CURRENT_UPSTREAM_COPY_REVIEW_REQUIRED"

def test_nested_manifest_and_parallel_batch_refuse_before_producer(current, capsys, monkeypatch):
    batch, project, _manifest, _, argv = current
    def forbidden(*_args, **_kwargs):
        raise AssertionError("competing authority must not call a producer")
    monkeypatch.setattr(batch_deliver, "_invoke_platform", forbidden)
    with batch_deliver._execution_lock(ROOT):
        assert batch_deliver.main(argv) == 2
        assert json.loads(capsys.readouterr().out)["reason"] == "BATCH_EXTERNAL_EXECUTION_BUSY"
    (project / "daily-manifest.json").write_text("{}", encoding="utf-8")
    assert batch_deliver.main(argv) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["reason"] == "MANIFEST_INVALID" and "competing nested" in report["detail"]


def test_approved_transport_failure_retains_manual_fallback(current, capsys, monkeypatch):
    _, project, _, _, argv = current
    calls = []
    fake_bridge(monkeypatch, calls)
    install_native_preview(monkeypatch, calls, scenario="failure")
    assert batch_deliver.main(argv) == 2
    report = json.loads(capsys.readouterr().out)
    assert calls == ["browser", "bridge", "fixture-send"]
    fallback = report["results"][0]["manual_fallback"]
    assert fallback["mode"] == "MANUAL_FALLBACK" and fallback["fallback_card"].startswith("project://")
    card = project / fallback["fallback_card"].removeprefix("project://")
    assert "publish_authorized: false" in card.read_text(encoding="utf-8")

@pytest.mark.parametrize("script,subcommand", [
    ("gzh_deliver.py", []), ("csdn_deliver.py", []), ("zhihu_deliver.py", []),
    ("juejin_deliver.py", []), ("toutiao_deliver.py", []), ("weibo_deliver.py", []),
    ("weibo_deliver.py", ["publish"]),
])
def test_direct_native_execute_refused_before_any_file_or_credentials(tmp_path, script, subcommand):
    project = tmp_path / "not-created"
    result = subprocess.run([sys.executable, str(ROOT/"scripts"/script), *subcommand,
                             "--project", str(project), "--execute"], capture_output=True,
                            text=True, encoding="utf-8", timeout=20)
    assert result.returncode == 2, result.stdout + result.stderr
    assert json.loads(result.stdout)["reason"] == "FORMAL_DRAFT_AUTHORITY_REQUIRED"
    assert not project.exists()


def test_copy_approval_without_named_artifact_cannot_send(current, capsys, monkeypatch):
    batch, project, manifest, _, argv = current
    selected = next(r for r in manifest["targets"] if r["project"] == project.relative_to(ROOT).as_posix())
    selected.pop("handoff_review")
    (batch/"daily-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    def forbidden(*_a, **_k):
        raise AssertionError("copy approval alone cannot reach a transport")
    monkeypatch.setattr(batch_deliver, "_invoke_platform", forbidden)
    monkeypatch.setattr(wcs_bridge, "bridge_session", forbidden)
    assert batch_deliver.main(argv) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["results"][0]["stage1"]["error"] == "CURRENT_NAMED_LOCAL_PREVIEW_REVIEW_REQUIRED"
    with pytest.raises(delivery_gate.DraftAuthorityError, match="FORMAL_DRAFT_AUTHORITY_REQUIRED"):
        delivery_gate.require_formal_draft("csdn", project)


def test_mutated_preview_cannot_be_rerendered_into_approval(current, capsys, monkeypatch):
    _, project, _, _, argv = current
    html = project / "deliveries" / "preview-csdn.html"
    html.write_text("changed by another editor", encoding="utf-8")
    calls = []
    fake_bridge(monkeypatch, calls)
    install_native_preview(monkeypatch, calls, scenario="exit-only")
    assert batch_deliver.main(argv) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["results"][0]["stage1"]["error"] == "CURRENT_REVIEWED_ARTIFACT_CHANGED"
    assert calls == [] and html.read_text(encoding="utf-8") == "changed by another editor"


def test_actual_native_adapter_with_current_scope_and_fake_provider(current, capsys, monkeypatch):
    batch, project, _, meta, argv = current
    calls = []
    fake_bridge(monkeypatch, calls)
    monkeypatch.setattr(draft_attempts, "ATTEMPT_ROOT", batch/"fixture-attempts")
    real_receipt = (project/"csdn-delivery-receipt.json").read_bytes()
    def fake_preupload(paths, *, platform, **_kwargs):
        # In this test only the transport is replaced; authority and selected
        # asset/derivative checks are production code.
        scope = delivery_gate.require_formal_draft(platform, project)
        assert scope.stamp["handoff_reviewer"] == "Fixture Handoff Reviewer"
        urls = {}
        for asset in paths:
            path = delivery_gate.require_transport_file(platform, asset, visual=True)
            url = "https://img.csdn.net/" + path.name
            delivery_gate.register_uploaded_url(platform, path, url)
            urls[str(path)] = url
        # An unrelated image never becomes approved by being in the same directory.
        extra = project/"assets"/"unused.png"
        extra.write_bytes((project/"assets"/"logic.png").read_bytes())
        with pytest.raises(delivery_gate.DraftAuthorityError, match="FORMAL_DRAFT_FILE_NOT_CURRENT"):
            delivery_gate.require_transport_file(platform, extra, visual=True)
        calls.append("fixture-upload")
        return {"ok": True, "uploads": urls, "failed": []}
    def fake_sync(command, **_kwargs):
        assert command[0] == "sync"
        sent = delivery_gate.require_transport_file("csdn", Path(command[1]))
        assert "https://img.csdn.net/logic.png" in sent.read_text(encoding="utf-8")
        delivery_gate.require_transport_title("csdn", command[command.index("--title")+1])
        delivery_gate.require_cover_file("csdn", command[command.index("--cover")+1])
        with pytest.raises(delivery_gate.DraftAuthorityError, match="FORMAL_DRAFT_TITLE_NOT_CURRENT"):
            delivery_gate.require_transport_title("csdn", "another title")
        calls.append("fixture-send")
        return {"returncode": 0, "stdout": "✓ csdn\nhttps://editor.csdn.net/fixture",
                "stderr": "", "bridge_connected": True}
    monkeypatch.setattr(csdn_deliver, "preupload_images", fake_preupload)
    monkeypatch.setattr(csdn_deliver, "run_cli", fake_sync)
    monkeypatch.setattr(csdn_deliver, "verify_csdn_draft_readback",
                        lambda *_a, **_k: {"ok": True, "fixture": True})
    assert batch_deliver.main(argv) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["verified_draft_readbacks"] == 1 and not result["published"]
    assert calls == ["browser", "bridge", "fixture-upload", "fixture-send"]
    assert (project/"csdn-delivery-receipt.json").read_bytes() != real_receipt
    assert len(list((batch/"fixture-attempts").iterdir())) == 1
    assert batch_deliver.main(argv) == 0
    reused = json.loads(capsys.readouterr().out)
    assert reused["reused_existing"] == 1 and calls.count("fixture-send") == 1

@pytest.mark.parametrize("current", ["wechat_article", "zhihu", "juejin", "toutiao", "weibo"], indirect=True)
def test_real_native_local_artifact_current_handoff_or_honest_preparation_only(current):
    batch, project, manifest, meta, argv = current
    platform, account = meta["platform"], meta["account_slug"]
    row = next(r for r in manifest["targets"] if r.get("project") == project.relative_to(ROOT).as_posix())
    path = graphic_daily.delivery_receipt_path(project, row)
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["published"] is False
    context = {"path": batch/"daily-manifest.json",
               "manifest_sha256": batch_deliver._sha(batch/"daily-manifest.json"),
               "confirmed_by": "Fixture Human", "observed": {platform: row["platform_account"]}}
    entry = {"platform_id": platform, "project_dir": project, "account": account,
             "content_id": row["content_id"]}
    if platform == "wechat_article" and doc["status"] == "PREVIEW_ONLY":
        assert (project/"article.html").is_file() and (project/"article.json").is_file()
        with pytest.raises(batch_deliver.BatchRefusal):
            batch_deliver._formal_authority(entry, context)
    else:
        stamp, _ = batch_deliver._formal_authority(entry, context)
        assert stamp["handoff_reviewer"] == "Fixture Handoff Reviewer"
        for ref, digest in stamp["reviewed_rendition_sha256"].items():
            assert (project/ref).stat().st_size > 0 and batch_deliver._sha(project/ref) == digest
        if platform == "zhihu":
            assert "article.zhihu.html" in stamp["reviewed_rendition_sha256"]
        assert stamp["reviewed_cover_ref"] is not None
