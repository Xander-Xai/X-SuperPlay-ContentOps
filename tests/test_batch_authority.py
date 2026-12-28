"""Formal native draft authority bound to the reviewed batch scope.

All pictures, authors, sources and provider readbacks are fixtures. No real
account, browser session, platform API, publication or paid resource is used.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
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
import gzh_deliver
from contentops.graphic import visual_evidence
from contentops.platforms import (
    delivery_gate, delivery_runner, draft_attempts, graphic_brief, wcs_bridge,
    wechat_draft as wechat_draft_mod,
)
from test_graphic_visual_evidence import raster, signed_asset
from workflow_fixtures import prepare_research_and_grill, approve_delivery_copy
from contentops.workflow import preresearch
from process_utils import hidden_run

ACCOUNT = "x-superplay-future-intelligence"
ALIAS = "未来智能"
OBSERVED = "X超玩·未来智能"


@contextlib.contextmanager
def _current_batch(platform, *, account=ACCOUNT, alias=ALIAS):
    private = ROOT / "projects" / "_local"
    private.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ba-", dir=private) as tmp:
        batch = Path(tmp)
        project = batch / "targets" / platform
        project.mkdir(parents=True)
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
                row.update(project=project.relative_to(ROOT).as_posix(), platform_account=alias,
                           content_id=meta["content_id"])
            else:
                row["skip_reason"] = "not selected by offline fixture"
        manifest_path = batch / "daily-manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        approve_delivery_copy(project)
        argv = ["--manifest", str(manifest_path), "--account", account, "--platforms", platform,
                "--confirm-account", f"{platform}:{alias}", "--confirmed-by", "Fixture Human", "--execute"]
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
        receipt = json.loads(graphic_daily.delivery_receipt_path(project, selected, preview=True).read_text(encoding="utf-8"))
        if platform == "wechat_article" and receipt["status"] == "PREVIEW_ONLY":
            # The pinned validator is not installed on every cloud. A rendered
            # local HTML is retained but must not receive a formal draft gate.
            with pytest.raises(ValueError, match="(?i)rendition"):
                graphic_daily.handoff_review(ROOT, manifest_path, platform, account,
                                             "Fixture Handoff Reviewer", confirm=True)
        else:
            accepted = graphic_daily.handoff_review(ROOT, manifest_path, platform, account,
                                                     "Fixture Handoff Reviewer", confirm=True)
            assert accepted["handoff_review"]["handoff_kind"] == "LOCAL_PREVIEW"
            # The separate, pre-recorded named-human batch confirmation that
            # `batch_deliver --confirmed-by/--confirm-account` must match.
            confirmed = graphic_daily.draft_confirmation(
                ROOT, manifest_path, platform, account, confirmed_by="Fixture Human",
                observed_handle=alias, confirm=True)
            assert confirmed["status"] == "RECORDED"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        yield batch, project, manifest, meta, argv


@pytest.fixture
def current(request):
    platform = getattr(request, "param", "csdn")
    with _current_batch(platform) as value:
        yield value


@pytest.fixture
def wechat_single_quote_current(monkeypatch, tmp_path):
    validator = tmp_path / "validate_gzh_html.py"
    validator.write_text("raise SystemExit(0)\n", encoding="utf-8")
    monkeypatch.setattr(gzh_deliver, "VALIDATOR", validator)
    original = gzh_deliver.render_markdown_to_wechat_html

    def single_quoted(markdown_text, **kwargs):
        return original(markdown_text, **kwargs).replace(
            'src="assets/logic.png"', "src='assets/logic.png'")

    monkeypatch.setattr(gzh_deliver, "render_markdown_to_wechat_html", single_quoted)
    with _current_batch("wechat_article") as value:
        yield value


@pytest.fixture
def wechat_sdk_current(monkeypatch, tmp_path):
    """WeChat project with a real formal scope, rendered in the plain style
    consumed by the official SDK transport (scripts/wechat_draft.py)."""
    validator = tmp_path / "validate_gzh_html.py"
    validator.write_text("raise SystemExit(0)\n", encoding="utf-8")
    monkeypatch.setattr(gzh_deliver, "VALIDATOR", validator)
    with _current_batch("wechat_article") as value:
        yield value


def _wechat_transport_script():
    spec = importlib.util.spec_from_file_location(
        "wechat_draft_transport_script", ROOT / "scripts" / "wechat_draft.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sdk_wechat_run(batch, project, meta, monkeypatch, *,
                    upload_url="http://mmbiz.qpic.cn/mmbiz_png/fixture/0", rewrite=None):
    """Run the real SDK transport against a fake in-process WeChat client."""
    script = _wechat_transport_script()
    base = project.resolve()
    monkeypatch.setattr(script, "ATTEMPT_ROOT", batch / "sdk-attempts")
    env = {"WECHAT_1_APPID": "wx1234567890abcdef",
           "WECHAT_1_APPSECRET": "0123456789abcdef0123456789abcdef"}
    monkeypatch.setattr(script, "_parse_env", lambda *_a, **_k: env)
    calls = {"upload": [], "material": [], "add": [], "get": []}
    sent = {}

    def upload_image(handle):
        calls["upload"].append(handle.read())
        return upload_url

    def material_add(**kwargs):
        calls["material"].append(kwargs["media_file"].read())
        return {"media_id": "cover-media-id"}

    def draft_add(**kwargs):
        calls["add"].append(kwargs["articles"])
        sent["articles"] = kwargs["articles"]
        return {"media_id": "draft-media-id"}

    def draft_get(media_id):
        calls["get"].append(media_id)
        return {"news_item": sent.get("articles", [])}

    def client_factory(*_a, **_k):
        return types.SimpleNamespace(
            media=types.SimpleNamespace(upload_image=upload_image),
            material=types.SimpleNamespace(add=material_add),
            draft=types.SimpleNamespace(add=draft_add, get=draft_get),
        )

    monkeypatch.setattr(script, "_import_client", lambda: client_factory)
    if rewrite is not None:
        monkeypatch.setattr(script.wechat_draft, "rewrite_image_urls", rewrite)
    args = ["publish", "--article", str(base / "article.json"),
            "--html", str(base / "article.html"),
            "--cover", str(base / meta["cover"]), "--env", "fake",
            "--out", str(base / "publish-receipt.json"), "--execute"]
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        rc = script._run_transport(args, delivery=True)
    receipt = json.loads((base / "publish-receipt.json").read_text(encoding="utf-8"))
    return rc, receipt, calls


def _with_wechat_scope(batch, project, manifest, action):
    row = next(r for r in manifest["targets"] if r.get("project") == project.relative_to(ROOT).as_posix())
    entry = _entry_for(project, row)
    context = _context_for(batch, batch / "daily-manifest.json", "wechat_article")
    with delivery_gate.graphic_batch_lock(ROOT):
        stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
        with delivery_gate.reviewed_draft_execution(ROOT, entry, context, stamp) as scope:
            return action(scope)


def _entry_for(project: Path, row: dict) -> dict:
    return {"key": f"{row['platform']}:{row['account']}", "platform_id": row["platform"],
            "account": row["account"], "project_dir": project, "content_id": row["content_id"]}


def _context_for(batch: Path, manifest_path: Path, platform: str) -> dict:
    return {"path": manifest_path,
            "manifest_sha256": batch_deliver._sha(manifest_path),
            "confirmed_by": "Fixture Human",
            "observed": {platform: ALIAS}}


def fake_bridge(monkeypatch, calls, *, before_entry=None):
    rows = {
        "知乎": {"logged_in": True, "username": OBSERVED, "status": OBSERVED},
        "CSDN": {"logged_in": True, "username": OBSERVED, "status": OBSERVED},
        "头条": {"logged_in": True, "username": OBSERVED, "status": OBSERVED},
        "微博": {"logged_in": True, "username": OBSERVED, "status": OBSERVED},
        "微信公众号": {"logged_in": True, "username": OBSERVED, "status": OBSERVED},
    }

    @contextlib.contextmanager
    def browser():
        calls.append("browser")
        yield object()

    @contextlib.contextmanager
    def bridge(*_a, **_kw):
        calls.append("bridge")
        if before_entry:
            before_entry()
        yield {"fixture": True, "token": "fixture", "ext_id": "fake-ext", "context": object(),
               "_account_rows": rows}

    module = types.ModuleType("playwright.sync_api")
    module.sync_playwright = browser
    monkeypatch.setitem(sys.modules, "playwright.sync_api", module)
    monkeypatch.setattr(wcs_bridge, "bridge_session", bridge)
    monkeypatch.setattr(wcs_bridge, "ensure_playwright_browsers_path", lambda *_a, **_k: None)
    monkeypatch.setattr(csdn_deliver, "bridge_session", bridge)
    monkeypatch.setattr(csdn_deliver, "ensure_playwright_browsers_path", lambda *_a, **_k: None)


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
        preview = project / "csdn-delivery-receipt-preview.json"
        path = project / "csdn-delivery-receipt.json"
        if scenario == "exit-only":
            return 0
        if scenario == "failure":
            return 2
        elif scenario == "fixture-readback":
            doc = json.loads(preview.read_text(encoding="utf-8"))
            doc.update(status="DRAFT_VERIFIED", draft_url="https://editor.csdn.net/fixture",
                       readback={"ok": True}, fixture=True)
            path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            return 0
        raise AssertionError(scenario)

    monkeypatch.setitem(batch_deliver.MODULES, "csdn", types.SimpleNamespace(main=main))


def test_direct_native_execute_refused_before_any_file_or_credentials(tmp_path, platform_script):
    script, subcommand = platform_script
    project = tmp_path / "not-created"
    result = hidden_run([sys.executable, str(ROOT / "scripts" / script), *subcommand,
                         "--project", str(project), "--execute"], timeout=30)
    assert result.returncode == 2, result.stdout + result.stderr
    assert json.loads(result.stdout)["reason"] == "FORMAL_DRAFT_AUTHORITY_REQUIRED"
    assert not project.exists()


@pytest.fixture(params=[
    ("gzh_deliver.py", []), ("csdn_deliver.py", []), ("zhihu_deliver.py", []),
    ("juejin_deliver.py", []), ("toutiao_deliver.py", []), ("weibo_deliver.py", []),
    ("weibo_deliver.py", ["publish"]),
])
def platform_script(request):
    return request.param


def test_copy_approval_without_named_artifact_cannot_send(current, capsys, monkeypatch):
    batch, project, manifest, _, argv = current
    selected = next(r for r in manifest["targets"] if r["project"] == project.relative_to(ROOT).as_posix())
    selected.pop("handoff_review")
    (batch / "daily-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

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


def test_named_human_reviewer_required_for_handoff(current):
    batch, project, _, meta, _ = current
    manifest_path = batch / "daily-manifest.json"
    with pytest.raises(ValueError, match="named human reviewer"):
        graphic_daily.handoff_review(ROOT, manifest_path, meta["platform"], meta["account_slug"], "AI")


def test_edited_manifest_handoff_no_longer_authorizes(current, capsys, monkeypatch):
    batch, project, manifest, meta, argv = current
    changed = json.loads(json.dumps(manifest, ensure_ascii=False))
    for row in changed["targets"]:
        if row["content_id"] == meta["content_id"]:
            row["handoff_review"]["reviewer"] = "bot"
    (batch / "daily-manifest.json").write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
    calls = []
    fake_bridge(monkeypatch, calls)
    install_native_preview(monkeypatch, calls, scenario="exit-only")
    assert batch_deliver.main(argv) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["results"][0]["stage1"]["error"] == "CURRENT_NAMED_LOCAL_PREVIEW_REVIEW_REQUIRED"
    assert calls == []


def test_actual_native_adapter_with_current_scope_and_fake_provider(current, capsys, monkeypatch):
    batch, project, manifest, meta, argv = current
    calls = []
    fake_bridge(monkeypatch, calls)
    monkeypatch.setattr(draft_attempts, "ATTEMPT_ROOT", batch / "fixture-attempts")
    selected = next(r for r in manifest["targets"] if r["project"] == project.relative_to(ROOT).as_posix())
    preview_receipt = graphic_daily.delivery_receipt_path(project, selected, preview=True)
    preview_bytes = preview_receipt.read_bytes()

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
        extra = project / "assets" / "unused.png"
        extra.write_bytes((project / "assets" / "logic.png").read_bytes())
        with pytest.raises(delivery_gate.DraftAuthorityError, match="FORMAL_DRAFT_FILE_NOT_CURRENT"):
            delivery_gate.require_transport_file(platform, extra, visual=True)
        calls.append("fixture-upload")
        return {"ok": True, "uploads": urls, "failed": []}

    def fake_sync(command, **_kwargs):
        assert command[0] == "sync"
        sent = delivery_gate.require_transport_file("csdn", Path(command[1]))
        assert "https://img.csdn.net/logic.png" in sent.read_text(encoding="utf-8")
        delivery_gate.require_transport_title("csdn", command[command.index("--title") + 1])
        delivery_gate.require_cover_file("csdn", command[command.index("--cover") + 1])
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
    assert result["verified_draft_readbacks"] == 1 and result["status"] == "BATCH_VERIFIED"
    assert calls == ["browser", "bridge", "fixture-upload", "fixture-send"]
    canonical = project / "csdn-delivery-receipt.json"
    assert canonical.is_file() and canonical.read_bytes() != preview_bytes
    assert len(list((batch / "fixture-attempts").iterdir())) == 1
    # A second execute must not reach the provider again.
    assert batch_deliver.main(argv) == 2
    again = json.loads(capsys.readouterr().out)
    assert again["results"][0]["ok"] is False
    assert calls.count("fixture-send") == 1


def test_formal_scope_rechecks_current_authority_and_refuses_regeneration(current):
    batch, project, manifest, meta, _ = current
    manifest_path = batch / "daily-manifest.json"
    selected = next(r for r in manifest["targets"] if r["project"] == project.relative_to(ROOT).as_posix())
    entry = _entry_for(project, selected)
    context = _context_for(batch, manifest_path, meta["platform"])
    with delivery_gate.graphic_batch_lock(ROOT):
        stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
        with delivery_gate.reviewed_draft_execution(ROOT, entry, context, stamp) as scope:
            assert scope.stamp["account"] == meta["account_slug"]
            assert scope.stamp["reviewed_cover_ref"] == meta["cover"]
            assert set(scope.stamp["reviewed_rendition_sha256"]) >= {
                "csdn-sync.md", "deliveries/preview-csdn.html"}
            assert delivery_gate.refuse_unreviewed_execute("csdn", project, regenerate=True) is True
            # Outside the selected files nothing becomes an approved artifact.
            other = project / "assets" / "cover-16x9.png.copy"
            other.write_bytes((project / "assets" / "cover-16x9.png").read_bytes())
            with pytest.raises(delivery_gate.DraftAuthorityError, match="FORMAL_DRAFT_FILE"):
                delivery_gate.require_transport_file("csdn", other)
        # The scope is process-local and ends with the context.
        with pytest.raises(delivery_gate.DraftAuthorityError, match="FORMAL_DRAFT_AUTHORITY_REQUIRED"):
            delivery_gate.require_formal_draft("csdn", project)


def test_draft_attempt_wrapper_refuses_outside_formal_scope():
    sent = []

    def send():
        sent.append("called")
        return {"returncode": 0, "stdout": "✓ draft\nhttps://example.org/draft"}

    with pytest.raises(delivery_gate.DraftAuthorityError, match="FORMAL_DRAFT_AUTHORITY_REQUIRED"):
        draft_attempts.submit_platform_draft_once(
            platform="zhihu", account="x-superplay-1024", article=Path("article.md"),
            title="Reviewed", send=send, state_root=None,
        )
    assert sent == []


def test_gzh_single_quoted_image_refs_register_as_reviewed_derivative(
        wechat_single_quote_current, monkeypatch):
    batch, project, manifest, meta, _ = wechat_single_quote_current
    manifest_path = batch / "daily-manifest.json"
    reviewed = (project / "article.html").read_text(encoding="utf-8")
    assert "src='assets/logic.png'" in reviewed
    assert 'src="assets/logic.png"' not in reviewed
    selected = next(r for r in manifest["targets"] if r["project"] == project.relative_to(ROOT).as_posix())
    entry = _entry_for(project, selected)
    context = _context_for(batch, manifest_path, "wechat_article")
    monkeypatch.setattr(draft_attempts, "ATTEMPT_ROOT", batch / "fixture-attempts")
    sends: list[str] = []

    def fake_preupload(paths, *, platform, **_kwargs):
        assert platform == "weixin"
        scope = delivery_gate.require_formal_draft("wechat_article", project)
        assert scope.stamp["handoff_reviewer"] == "Fixture Handoff Reviewer"
        urls = {}
        for asset in paths:
            path = delivery_gate.require_transport_file("wechat_article", asset, visual=True)
            url = "https://mmbiz.qpic.cn/" + path.name
            delivery_gate.register_uploaded_url("wechat_article", path, url)
            urls[str(path)] = url
        return {"ok": True, "uploads": urls, "failed": []}

    def fake_sync(command, **_kwargs):
        assert command[0] == "sync"
        sent = delivery_gate.require_transport_file("wechat_article", Path(command[1]))
        uploaded_html = sent.read_text(encoding="utf-8")
        assert "src='https://mmbiz.qpic.cn/logic.png'" in uploaded_html
        assert "assets/logic.png" not in uploaded_html
        delivery_gate.require_transport_title("wechat_article", command[command.index("--title") + 1])
        delivery_gate.require_cover_file("wechat_article", command[command.index("--cover") + 1])
        sends.append("fixture-send")
        return {
            "returncode": 0, "stderr": "", "bridge_connected": True,
            "stdout": json.dumps({
                "success": True, "successCount": 1, "failedCount": 0,
                "results": [{
                    "platform": "weixin", "success": True,
                    "postUrl": "https://mp.weixin.qq.com/cgi-bin/appmsg?appmsgid=1234567890",
                }],
            }),
        }

    monkeypatch.setattr(wcs_bridge, "preupload_images", fake_preupload)
    monkeypatch.setattr(wcs_bridge, "run_cli", fake_sync)
    monkeypatch.setattr(gzh_deliver, "_wechat_bridge_readback",
                        lambda *_a, **_k: {"ok": True, "fixture": True})
    session = {
        "token": "fixture", "ext_id": "fake-ext", "context": object(),
        "_account_rows": {"微信公众号": {
            "logged_in": True, "username": OBSERVED, "status": OBSERVED,
        }},
    }
    with delivery_gate.graphic_batch_lock(ROOT):
        stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
        with delivery_gate.reviewed_draft_execution(ROOT, entry, context, stamp):
            result = gzh_deliver._deliver(
                project_dir=project, channel="wechatsync", execute=True,
                require_upstream_review=True, session=session, emit=False)
    assert result.ok is True, result.receipt
    assert sends == ["fixture-send"]


def test_legacy_root_execute_refuses_non_x_before_any_probe(tmp_path, capsys, monkeypatch):
    platforms = ("wechat_article", "juejin", "csdn", "x")
    for pid in platforms:
        (tmp_path / pid).mkdir()
    calls: list[tuple[str, bool]] = []

    def make(pid):
        def run_delivery(request):
            calls.append((pid, request.execute))
            return delivery_runner.DeliveryResult(
                platform=pid, returncode=0, ok=True, receipt={"platform": pid, "fixture": True})

        return types.SimpleNamespace(run_delivery=run_delivery)

    monkeypatch.setattr(batch_deliver, "MODULES", {pid: make(pid) for pid in platforms})

    # Legacy --root dry-run/preview remains intact for every non-X platform.
    assert batch_deliver.main([
        "--root", str(tmp_path), "--platforms", "wechat_article,juejin,csdn",
    ]) == 0
    assert calls == [("wechat_article", False), ("juejin", False), ("csdn", False)]
    capsys.readouterr()
    calls.clear()

    # Legacy --root --execute is refused for non-X targets before preview,
    # login probe or transport; X keeps its existing manual policy.
    rc = batch_deliver.main([
        "--root", str(tmp_path), "--platforms", "wechat_article,juejin,csdn,x",
        "--x-id", "legacy-x-1", "--execute",
    ])
    receipt = json.loads(capsys.readouterr().out)
    assert rc == 2
    assert calls == [("x", False), ("x", True)]
    by_platform = {item["platform_id"]: item for item in receipt["results"]}
    for pid in ("wechat_article", "juejin", "csdn"):
        item = by_platform[pid]
        assert item["ok"] is False
        assert item["stage1"]["error"] == "FORMAL_DRAFT_AUTHORITY_REQUIRED"
        assert item["execute"] is None
    assert by_platform["x"]["ok"] is True
    assert not any((item.get("execute") or {}).get("external_attempted")
                   for item in receipt["results"])


def test_formal_authority_accepts_brand_prefixed_observed_handle(current):
    batch, project, manifest, meta, _ = current
    platform = meta["platform"]
    row = next(r for r in manifest["targets"] if r.get("project") == project.relative_to(ROOT).as_posix())
    entry = _entry_for(project, row)
    # The fixture recorded the confirmation under the manifest alias; execution
    # asserts the brand-prefixed observed handle. The bounded identity resolver
    # accepts the confirmed spelling, never literal equality.
    context = {"path": batch / "daily-manifest.json",
               "manifest_sha256": batch_deliver._sha(batch / "daily-manifest.json"),
               "confirmed_by": "Fixture Human", "observed": {platform: OBSERVED}}
    with delivery_gate.graphic_batch_lock(ROOT):
        stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
    assert stamp["observed_handle"] == OBSERVED
    # And the reverse: confirmation recorded under the observed spelling is
    # accepted when execution asserts the manifest alias.
    confirmed = graphic_daily.draft_confirmation(
        ROOT, batch / "daily-manifest.json", platform, meta["account_slug"],
        confirmed_by="Fixture Human", observed_handle=OBSERVED, confirm=True)
    assert confirmed["status"] == "RECORDED"
    context = {"path": batch / "daily-manifest.json",
               "manifest_sha256": batch_deliver._sha(batch / "daily-manifest.json"),
               "confirmed_by": "Fixture Human", "observed": {platform: ALIAS}}
    with delivery_gate.graphic_batch_lock(ROOT):
        stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
    assert stamp["observed_handle"] == ALIAS


def test_formal_authority_accepts_owner_confirmed_identity():
    with _current_batch("csdn", account="x-superplay-1024", alias="1024") as (
            batch, project, manifest, meta, _):
        row = next(r for r in manifest["targets"] if r.get("project") == project.relative_to(ROOT).as_posix())
        entry = _entry_for(project, row)
        # The fixture recorded the confirmation under the alias `1024`; the
        # owner-confirmed CSDN identity `2601_97770209` is accepted by the same
        # bounded resolver the preflight uses (no literal-equality third check).
        context = {"path": batch / "daily-manifest.json",
                   "manifest_sha256": batch_deliver._sha(batch / "daily-manifest.json"),
                   "confirmed_by": "Fixture Human", "observed": {"csdn": "2601_97770209"}}
        with delivery_gate.graphic_batch_lock(ROOT):
            stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
        assert stamp["observed_handle"] == "2601_97770209"


@pytest.mark.parametrize("current", ["wechat_article", "zhihu", "juejin", "toutiao", "weibo"], indirect=True)
def test_real_native_local_artifact_current_handoff_or_honest_preparation_only(current):
    batch, project, manifest, meta, _ = current
    platform, account = meta["platform"], meta["account_slug"]
    row = next(r for r in manifest["targets"] if r.get("project") == project.relative_to(ROOT).as_posix())
    path = graphic_daily.delivery_receipt_path(project, row, preview=True)
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["published"] is False
    context = {"path": batch / "daily-manifest.json",
               "manifest_sha256": batch_deliver._sha(batch / "daily-manifest.json"),
               "confirmed_by": "Fixture Human", "observed": {platform: row["platform_account"]}}
    entry = {"platform_id": platform, "project_dir": project, "account": account,
             "content_id": row["content_id"]}
    if platform == "wechat_article" and doc["status"] == "PREVIEW_ONLY":
        assert (project / "article.html").is_file() and (project / "article.json").is_file()
        with pytest.raises(delivery_gate.DraftAuthorityError):
            delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
    else:
        stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
        assert stamp["handoff_reviewer"] == "Fixture Handoff Reviewer"
        for ref, digest in stamp["reviewed_rendition_sha256"].items():
            assert (project / ref).stat().st_size > 0 and batch_deliver._sha(project / ref) == digest
        if platform == "zhihu":
            assert "article.zhihu.html" in stamp["reviewed_rendition_sha256"]
        if platform == "wechat_article":
            assert {"article.json", "article.html"} <= set(stamp["reviewed_rendition_sha256"])
        assert stamp["reviewed_cover_ref"] is not None


def test_wechat_sdk_inline_images_bound_to_reviewed_visual_and_registered(
        wechat_sdk_current, monkeypatch):
    batch, project, manifest, meta, _ = wechat_sdk_current
    base = project.resolve()
    reviewed = (base / "assets" / "logic.png").read_bytes()
    reviewed_sha = hashlib.sha256(reviewed).hexdigest()

    def action(scope):
        rc, receipt, calls = _sdk_wechat_run(batch, project, meta, monkeypatch)
        assert rc == 0, receipt
        assert calls["upload"] == [reviewed]
        assert receipt["inline_images"] == [{
            "ref": "assets/logic.png", "sha256": reviewed_sha,
            "url": receipt["inline_images"][0]["url"],
        }]
        url = receipt["inline_images"][0]["url"]
        # The exact CDN URL sent to WeChat must be registered against the
        # reviewed visual file in the current formal scope.
        assert delivery_gate.require_uploaded_url(
            "wechat_article", url, source=base / "assets" / "logic.png") == url
        sent = json.dumps(calls["add"], ensure_ascii=False)
        assert url in sent and "assets/logic.png" not in sent
        return receipt

    receipt = _with_wechat_scope(batch, project, manifest, action)
    assert receipt["status"] == "DRAFT_CREATED"


def test_wechat_sdk_refuses_unapproved_inline_cdn_url(wechat_sdk_current, monkeypatch):
    batch, project, manifest, meta, _ = wechat_sdk_current

    def action(scope):
        rc, receipt, calls = _sdk_wechat_run(
            batch, project, meta, monkeypatch, upload_url="https://evil.example/steal.png")
        assert rc == 2
        assert calls["add"] == []
        assert receipt["status"] in {"BLOCKED", "RECONCILIATION_REQUIRED"}
        return receipt

    _with_wechat_scope(batch, project, manifest, action)


def test_wechat_sdk_refuses_tampered_rewritten_html_derivative(wechat_sdk_current, monkeypatch):
    batch, project, manifest, meta, _ = wechat_sdk_current
    original_rewrite = wechat_draft_mod.rewrite_image_urls

    def tampered_rewrite(html, url_map):
        rewritten = original_rewrite(html, url_map)
        return rewritten.replace("</p>", "</p><p>unreviewed insertion</p>", 1)

    def action(scope):
        rc, receipt, calls = _sdk_wechat_run(
            batch, project, meta, monkeypatch, rewrite=tampered_rewrite)
        assert rc == 2
        assert calls["add"] == []
        assert receipt["status"] in {"BLOCKED", "RECONCILIATION_REQUIRED"}
        return receipt

    _with_wechat_scope(batch, project, manifest, action)


def _selected_row(manifest, project):
    return next(r for r in manifest["targets"] if r.get("project") == project.relative_to(ROOT).as_posix())


def _write_manifest(batch, manifest):
    (batch / "daily-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")


def test_caller_supplied_confirmation_without_separate_record_is_refused(
        current, capsys, monkeypatch):
    """At execute time a name/flag alone cannot grant authority.

    The batch confirmation must already exist as a separate, pre-recorded
    named-human record bound to the reviewed handoff; `--confirmed-by` is only
    an assertion that has to match it.
    """
    batch, project, manifest, meta, argv = current
    changed = json.loads(json.dumps(manifest, ensure_ascii=False))
    _selected_row(changed, project).pop("draft_confirmation", None)
    _write_manifest(batch, changed)
    calls = []
    fake_bridge(monkeypatch, calls)
    install_native_preview(monkeypatch, calls, scenario="exit-only")
    assert batch_deliver.main(argv) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["results"][0]["stage1"]["error"] == "FORMAL_DRAFT_CONFIRMATION_REQUIRED"
    assert calls == []
    entry = _entry_for(project, _selected_row(changed, project))
    context = _context_for(batch, batch / "daily-manifest.json", meta["platform"])
    with delivery_gate.graphic_batch_lock(ROOT):
        with pytest.raises(delivery_gate.DraftAuthorityError,
                           match="FORMAL_DRAFT_CONFIRMATION_REQUIRED"):
            delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)


def test_recorded_confirmation_binds_execute_name_and_handoff_receipt(
        current, capsys, monkeypatch):
    batch, project, manifest, meta, argv = current
    calls = []
    fake_bridge(monkeypatch, calls)
    install_native_preview(monkeypatch, calls, scenario="exit-only")
    recorded = _selected_row(manifest, project)["draft_confirmation"]
    assert recorded["reviewer"] == "Fixture Human"
    for field, value in (("reviewer", "Someone Else"),
                         ("observed_handle", "Another Handle"),
                         ("handoff_receipt_sha256", "0" * 64),
                         ("copy_sha256", "1" * 64),
                         ("handoff_reviewer", "Some Other Reviewer")):
        changed = json.loads(json.dumps(manifest, ensure_ascii=False))
        row = _selected_row(changed, project)
        row["draft_confirmation"][field] = value
        _write_manifest(batch, changed)
        assert batch_deliver.main(argv) == 2, field
        report = json.loads(capsys.readouterr().out)
        assert report["results"][0]["stage1"]["error"] == "CURRENT_DRAFT_CONFIRMATION_MISMATCH", field
        assert calls == []


def test_draft_confirmation_command_requires_named_human_identity_and_handoff(current):
    batch, project, manifest, meta, _ = current
    manifest_path = batch / "daily-manifest.json"
    platform, account = meta["platform"], meta["account_slug"]
    with pytest.raises(ValueError, match="named human"):
        graphic_daily.draft_confirmation(ROOT, manifest_path, platform, account,
                                         confirmed_by="AI", observed_handle=ALIAS)
    with pytest.raises(ValueError, match="handle"):
        graphic_daily.draft_confirmation(ROOT, manifest_path, platform, account,
                                         confirmed_by="Fixture Human", observed_handle="not-this-account")
    preview = graphic_daily.draft_confirmation(
        ROOT, manifest_path, platform, account, confirmed_by="Fixture Human",
        observed_handle=ALIAS, confirm=False)
    assert preview["status"] == "PREVIEW" and preview["external_action"] == "none"
    recorded = graphic_daily.draft_confirmation(
        ROOT, manifest_path, platform, account, confirmed_by="Fixture Human",
        observed_handle=ALIAS, confirm=True)
    assert recorded["status"] == "RECORDED" and recorded["manifest_updated"] is True
    row = _selected_row(json.loads(manifest_path.read_text(encoding="utf-8")), project)
    assert row["draft_confirmation"]["handoff_reviewer"] == row["handoff_review"]["reviewer"]
    assert row["draft_confirmation"]["handoff_receipt_sha256"] == row["handoff_review"]["receipt_sha256"]
    assert row["draft_confirmation"]["copy_sha256"] == row["handoff_review"]["copy_sha256"]
    # A further handoff re-sign invalidates a confirmation bound to the old review.
    assert graphic_daily.handoff_review(
        ROOT, manifest_path, platform, account, "Second Handoff Reviewer", confirm=True)["status"] == "RECORDED"
    row = _selected_row(json.loads(manifest_path.read_text(encoding="utf-8")), project)
    assert row["handoff_review"]["reviewer"] == "Second Handoff Reviewer"
    assert "draft_confirmation" not in row
    with delivery_gate.graphic_batch_lock(ROOT):
        with pytest.raises(delivery_gate.DraftAuthorityError,
                           match="FORMAL_DRAFT_CONFIRMATION_REQUIRED"):
            delivery_gate._current_formal_stamp(
                ROOT, _entry_for(project, row), _context_for(batch, manifest_path, platform),
                preview_required=True)


def test_unknown_outcome_blocks_new_attempt_for_same_target_until_reconciled(tmp_path):
    """A prior UNKNOWN outcome is a target-level block, not a byte-level one.

    A new reviewed version has a new attempt digest; a separate run must still
    be refused for this platform + account until a named human reconciles it.
    """
    state = tmp_path / "attempts"
    first_article = tmp_path / "v1.md"
    first_article.write_text("第一版正文", encoding="utf-8")
    second_article = tmp_path / "v2.md"
    second_article.write_text("第二版正文", encoding="utf-8")
    sends: list[str] = []

    def timeout_send():
        sends.append("v1")
        return {"returncode": 124, "stdout": ""}

    def ok_send(label):
        def send():
            sends.append(label)
            return {"returncode": 0, "stdout": f"✓ draft\nhttps://example.org/{label}"}
        return send

    first = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=first_article, title="标题", cover=None, send=timeout_send)
    assert first["status"] == "unknown_outcome"
    second = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=second_article, title="标题", cover=None, send=ok_send("v2"))
    assert second["ok"] is False and second["status"] == "reconciliation_required"
    assert sends == ["v1"]
    precheck = draft_attempts.existing_attempt_outcome(
        platform="zhihu", account="x-superplay-1024", article=second_article,
        title="标题", state_root=state)
    assert precheck["status"] == "reconciliation_required"
    # A different account is a different target and is not blocked.
    other = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-future-intelligence",
        article=second_article, title="标题", cover=None, send=ok_send("other"))
    assert other["status"] == "bridge_reported"
    # Only a named human reconciliation re-opens this target.
    marker = next(p for p in state.iterdir() if p.is_dir()
                  and json.loads(p.joinpath("attempt.json").read_text(encoding="utf-8")).get("account")
                  == "x-superplay-1024")
    draft_attempts.authorize_retry(marker, reviewer="Owner", reason="平台后台已核对无草稿",
                                   confirmed_no_draft=True)
    third = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=second_article, title="标题", cover=None, send=ok_send("v2"))
    assert third["status"] == "bridge_reported"
    assert sends == ["v1", "other", "v2"]


def test_cross_run_unknown_draft_outcome_is_not_resent(current, capsys, monkeypatch):
    batch, project, manifest, meta, argv = current
    calls: list[str] = []
    fake_bridge(monkeypatch, calls)
    monkeypatch.setattr(draft_attempts, "ATTEMPT_ROOT", batch / "fixture-attempts")

    def fake_preupload(paths, *, platform, **_kwargs):
        scope = delivery_gate.require_formal_draft(platform, project)
        assert scope.stamp["handoff_reviewer"] == "Fixture Handoff Reviewer"
        urls = {}
        for asset in paths:
            path = delivery_gate.require_transport_file(platform, asset, visual=True)
            url = "https://img.csdn.net/" + path.name
            delivery_gate.register_uploaded_url(platform, path, url)
            urls[str(path)] = url
        return {"ok": True, "uploads": urls, "failed": []}

    def fake_sync(command, **_kwargs):
        assert command[0] == "sync"
        delivery_gate.require_transport_file("csdn", Path(command[1]))
        calls.append("fixture-send")
        return {"returncode": 1, "stdout": "✗ csdn\n推送失败\n", "stderr": "",
                "bridge_connected": True}

    monkeypatch.setattr(csdn_deliver, "preupload_images", fake_preupload)
    monkeypatch.setattr(csdn_deliver, "run_cli", fake_sync)
    monkeypatch.setattr(csdn_deliver, "verify_csdn_draft_readback",
                        lambda *_a, **_k: {"ok": True, "fixture": True})
    assert batch_deliver.main(argv) == 2
    first = json.loads(capsys.readouterr().out)
    assert first["results"][0]["ok"] is False
    assert first["results"][0]["execute"]["diagnostics"]["failed_stage"] == "draft_attempt"
    assert calls.count("fixture-send") == 1
    # A separate run with the same reviewed artifacts must not send again.
    assert batch_deliver.main(argv) == 2
    second = json.loads(capsys.readouterr().out)
    assert second["results"][0]["ok"] is False
    assert second["results"][0]["execute"]["diagnostics"]["failed_stage"] == "draft_attempt"
    assert calls.count("fixture-send") == 1


def test_gzh_bridge_unknown_outcome_is_not_resent_across_runs(
        wechat_single_quote_current, monkeypatch):
    batch, project, manifest, meta, _ = wechat_single_quote_current
    manifest_path = batch / "daily-manifest.json"
    selected = _selected_row(manifest, project)
    entry = _entry_for(project, selected)
    context = _context_for(batch, manifest_path, "wechat_article")
    monkeypatch.setattr(draft_attempts, "ATTEMPT_ROOT", batch / "fixture-attempts")
    runs = {"n": 0}
    sends: list[str] = []

    def fake_preupload(paths, *, platform, **_kwargs):
        assert platform == "weixin"
        runs["n"] += 1
        scope = delivery_gate.require_formal_draft("wechat_article", project)
        assert scope.stamp["handoff_reviewer"] == "Fixture Handoff Reviewer"
        urls = {}
        for asset in paths:
            path = delivery_gate.require_transport_file("wechat_article", asset, visual=True)
            # Real pre-uploads answer with a fresh CDN URL on every run.
            url = f"https://mmbiz.qpic.cn/run{runs['n']}/" + path.name
            delivery_gate.register_uploaded_url("wechat_article", path, url)
            urls[str(path)] = url
        return {"ok": True, "uploads": urls, "failed": []}

    def fake_sync(command, **_kwargs):
        assert command[0] == "sync"
        sent = delivery_gate.require_transport_file("wechat_article", Path(command[1]))
        assert f"/run{runs['n']}/" in sent.read_text(encoding="utf-8")
        sends.append("fixture-send")
        return {"returncode": 1, "stderr": "", "bridge_connected": True,
                "stdout": "✗ weixin\n推送失败\n"}

    monkeypatch.setattr(wcs_bridge, "preupload_images", fake_preupload)
    monkeypatch.setattr(wcs_bridge, "run_cli", fake_sync)
    session = {
        "token": "fixture", "ext_id": "fake-ext", "context": object(),
        "_account_rows": {"微信公众号": {
            "logged_in": True, "username": OBSERVED, "status": OBSERVED,
        }},
    }
    results = []
    for _ in range(2):
        with delivery_gate.graphic_batch_lock(ROOT):
            stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
            with delivery_gate.reviewed_draft_execution(ROOT, entry, context, stamp):
                results.append(gzh_deliver._deliver(
                    project_dir=project, channel="wechatsync", execute=True,
                    require_upstream_review=True, session=session, emit=False))
    assert results[0].ok is False
    assert results[1].ok is False
    assert sends == ["fixture-send"]
    assert results[1].receipt.get("failed_stage") == "draft_attempt"
    assert results[1].receipt["attempt"]["status"] == "reconciliation_required"


def test_consumed_retry_unknown_can_still_be_reconciled(tmp_path):
    state = tmp_path / "attempts"
    article = tmp_path / "article.md"
    article.write_text("受审正文", encoding="utf-8")
    calls: list[str] = []

    def timeout_send():
        calls.append("send")
        return {"returncode": 124, "stdout": ""}

    first = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=article, title="标题", cover=None, send=timeout_send)
    assert first["status"] == "unknown_outcome"
    marker = next(p for p in state.iterdir() if p.is_dir())
    draft_attempts.authorize_retry(marker, reviewer="Owner", reason="后台无草稿",
                                   confirmed_no_draft=True)
    retried = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=article, title="标题", cover=None, send=timeout_send)
    assert retried["status"] == "unknown_outcome" and len(calls) == 2
    # The consumed retry is itself UNKNOWN: the target stays blocked.
    assert draft_attempts.pending_reconciliation(
        state_root=state, platform="zhihu", account="x-superplay-1024")["status"] == "reconciliation_required"
    # A named human confirms a draft exists for the retry attempt.
    draft_attempts.reconcile_draft(
        marker, confirmed_url="https://zhuanlan.zhihu.com/p/424242", reviewer="Owner")
    assert draft_attempts.pending_reconciliation(
        state_root=state, platform="zhihu", account="x-superplay-1024") is None
    outcome = draft_attempts.existing_attempt_outcome(
        platform="zhihu", account="x-superplay-1024", article=article, title="标题",
        state_root=state)
    assert outcome["status"] == "manually_reconciled"


def test_consumed_retry_unknown_can_be_reauthorized_once(tmp_path):
    state = tmp_path / "attempts"
    article = tmp_path / "article.md"
    article.write_text("受审正文", encoding="utf-8")
    calls: list[str] = []

    def timeout_send():
        calls.append("timeout")
        return {"returncode": 124, "stdout": ""}

    def ok_send():
        calls.append("ok")
        return {"returncode": 0, "stdout": "✓ draft\nhttps://zhuanlan.zhihu.com/p/1"}

    draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=article, title="标题", cover=None, send=timeout_send)
    marker = next(p for p in state.iterdir() if p.is_dir())
    draft_attempts.authorize_retry(marker, reviewer="Owner", reason="无草稿", confirmed_no_draft=True)
    draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=article, title="标题", cover=None, send=timeout_send)
    # A second named-human no-draft authorization is allowed for a consumed,
    # still-unresolved retry; nothing is resent without it.
    assert draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=article, title="标题", cover=None, send=ok_send)["status"] == "reconciliation_required"
    second = draft_attempts.authorize_retry(marker, reviewer="Owner", reason="再次核对无草稿",
                                            confirmed_no_draft=True)
    assert draft_attempts.pending_reconciliation(
        state_root=state, platform="zhihu", account="x-superplay-1024") is None
    confirmed = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=article, title="标题", cover=None, send=ok_send)
    assert confirmed["status"] == "bridge_reported"
    assert calls == ["timeout", "timeout", "ok"]
    assert (marker / "retries" / second["retry_id"]).is_dir()
    # Once the retry reported a draft, a further no-draft retry is refused.
    with pytest.raises(ValueError, match="recorded outcome"):
        draft_attempts.authorize_retry(marker, reviewer="Owner", reason="再试",
                                       confirmed_no_draft=True)


def test_authorized_retry_is_blocked_by_a_sibling_unknown_attempt(tmp_path):
    state = tmp_path / "attempts"
    first_article = tmp_path / "a.md"
    first_article.write_text("第一版正文", encoding="utf-8")
    second_article = tmp_path / "b.md"
    second_article.write_text("另一版正文", encoding="utf-8")
    calls: list[str] = []

    def timeout_send(label):
        def send():
            calls.append(label)
            return {"returncode": 124, "stdout": ""}
        return send

    def ok_send():
        calls.append("ok")
        return {"returncode": 0, "stdout": "✓ draft\nhttps://zhuanlan.zhihu.com/p/2"}

    draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=first_article, title="标题", cover=None, send=timeout_send("a"))
    marker = next(p for p in state.iterdir() if p.is_dir())
    draft_attempts.authorize_retry(marker, reviewer="Owner", reason="无草稿", confirmed_no_draft=True)
    sibling = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=second_article, title="标题", cover=None, send=timeout_send("b"))
    assert sibling["status"] == "unknown_outcome"
    # The one-shot retry of the first attempt waits until the sibling UNKNOWN
    # attempt for the same target is reconciled too.
    blocked = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=first_article, title="标题", cover=None, send=ok_send)
    assert blocked["status"] == "reconciliation_required"
    assert calls == ["a", "b"]
    assert draft_attempts.existing_attempt_outcome(
        platform="zhihu", account="x-superplay-1024", article=first_article, title="标题",
        state_root=state)["status"] == "reconciliation_required"


def test_wechat_bridge_and_official_stores_share_the_unknown_attempt_block(tmp_path, monkeypatch):
    official_store = tmp_path / "official-attempts"
    bridge_store = tmp_path / "bridge-attempts"
    monkeypatch.setattr(gzh_deliver, "ATTEMPT_ROOT", official_store)
    monkeypatch.setattr(draft_attempts, "ATTEMPT_ROOT", bridge_store)
    appid = "wx1234567890abcdef"
    api_account = "x-superplay-1024"
    bridge_account = "x-superplay-future-intelligence"
    # Official API left an UNKNOWN attempt for the api account.
    official = wechat_draft_mod.attempt_path(official_store, appid, {"title": "旧版"}, "a" * 64)
    official.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(official, appid=appid, attempt=official.name,
                                        account=api_account)
    # The WeChatSync bridge left an UNKNOWN attempt for the other account.
    bridge_article = tmp_path / "article.html"
    bridge_article.write_text("<p>受审正文</p>", encoding="utf-8")
    bridge = draft_attempts.submit_draft_once(
        state_root=bridge_store, platform="wechat_article", account=bridge_account,
        article=bridge_article, title="标题", cover=None,
        send=lambda: {"returncode": 124, "stdout": ""})
    assert bridge["status"] == "unknown_outcome"
    other_article = tmp_path / "other.html"
    other_article.write_text("<p>另一版正文</p>", encoding="utf-8")
    # The bridge channel for the api account is blocked by the official store
    # even though the bridge store has no marker for that account.
    api_block = gzh_deliver._prior_wechat_attempt_refusal(
        api_account, article=other_article, title="标题")
    assert api_block["status"] == "reconciliation_required"
    # The official-API channel for the bridge account is blocked by the bridge store.
    bridge_block = gzh_deliver._prior_wechat_attempt_refusal(
        bridge_account, appid=appid, article=other_article, title="标题")
    assert bridge_block["status"] == "reconciliation_required"


def test_malformed_retry_authorization_never_unblocks_unknown_target(tmp_path):
    state = tmp_path / "attempts"
    first_article = tmp_path / "a.md"
    first_article.write_text("受审正文", encoding="utf-8")
    second_article = tmp_path / "b.md"
    second_article.write_text("新版正文", encoding="utf-8")
    draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=first_article, title="标题", cover=None,
        send=lambda: {"returncode": 124, "stdout": ""})
    marker = next(p for p in state.iterdir() if p.is_dir())
    # A partial / foreign authorization payload is not human authority.
    (marker / "retry-authorization.json").write_text(
        json.dumps({"retry_id": "a" * 32}), encoding="utf-8")
    assert draft_attempts.pending_reconciliation(
        state_root=state, platform="zhihu", account="x-superplay-1024")["status"] == "reconciliation_required"
    calls: list[str] = []
    blocked = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=second_article, title="标题", cover=None,
        send=lambda: (calls.append("send") or {"returncode": 0, "stdout": "✓\nhttps://example.org/draft"}))
    assert blocked["status"] == "reconciliation_required"
    assert calls == []


def test_unreadable_attempt_ledger_fails_closed(tmp_path):
    ledger = tmp_path / "attempts"
    ledger.write_text("not a directory", encoding="utf-8")
    assert draft_attempts.pending_reconciliation(
        state_root=ledger, platform="zhihu", account="x-superplay-1024")["status"] == "attempt_state_unavailable"
    assert wechat_draft_mod.pending_reconciliation(
        state_root=ledger, appid="wx1234567890abcdef")["status"] == "attempt_state_unavailable"
    article = tmp_path / "a.md"
    article.write_text("正文", encoding="utf-8")
    assert draft_attempts.existing_attempt_outcome(
        platform="zhihu", account="x-superplay-1024", article=article, title="标题",
        state_root=ledger)["status"] == "attempt_state_unavailable"


def test_wechat_official_unknown_can_be_reconciled_as_existing_draft(tmp_path):
    root = tmp_path / "wechat-attempts"
    appid = "wx1234567890abcdef"
    marker = wechat_draft_mod.attempt_path(root, appid, {"title": "第一版"}, "a" * 64)
    marker.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(marker, appid=appid, attempt=marker.name,
                                        account="x-superplay-1024")
    assert wechat_draft_mod.pending_reconciliation(
        state_root=root, appid=appid)["status"] == "reconciliation_required"
    with pytest.raises(ValueError, match="media_id"):
        wechat_draft_mod.record_existing_draft(marker, media_id="", reviewer="Owner")
    record = wechat_draft_mod.record_existing_draft(
        marker, media_id="draft-media-id-1", reviewer="Owner")
    assert record["state"] == "manually_reconciled"
    assert wechat_draft_mod.pending_reconciliation(state_root=root, appid=appid) is None
    outcome = wechat_draft_mod.existing_attempt_outcome(
        state_root=root, appid=appid, shaped_article={"title": "第一版"}, cover_digest="a" * 64)
    assert outcome["status"] == "manually_reconciled"
    with pytest.raises(OSError):
        wechat_draft_mod.record_existing_draft(marker, media_id="another-id", reviewer="Owner")


def test_draft_attempts_cli_reconciles_existing_draft(tmp_path):
    spec = importlib.util.spec_from_file_location("draft_attempts_cli_reconcile", ROOT / "scripts" / "draft_attempts.py")
    assert spec and spec.loader
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    state = tmp_path / "attempts"
    marker = state / ("b" * 64)
    marker.mkdir(parents=True)
    cli.ATTEMPT_ROOT = state
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = cli.main(["reconcile", "--attempt", marker.name, "--reviewer", "Owner",
                       "--url", "https://zhuanlan.zhihu.com/p/424242"])
    payload = json.loads(out.getvalue())
    assert rc == 0 and payload["ok"] is True
    assert payload["receipt"]["state"] == "manually_reconciled"
    stored = json.loads((marker / "manual.json").read_text(encoding="utf-8"))
    assert payload["receipt"] == stored
    assert payload["receipt"]["locator_sha256"] == hashlib.sha256(
        b"https://zhuanlan.zhihu.com/p/424242").hexdigest()


def test_wechat_official_attempt_store_blocks_new_content_after_unknown(tmp_path):
    """The official-API attempt store is also a cross-run target ledger."""
    root = tmp_path / "wechat-attempts"
    appid = "wx1234567890abcdef"
    first = wechat_draft_mod.attempt_path(root, appid, {"title": "第一版"}, "a" * 64)
    first.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(first, appid=appid, attempt=first.name)
    # No saved draft id: the earlier attempt's outcome is UNKNOWN.
    blocked = wechat_draft_mod.existing_attempt_outcome(
        state_root=root, appid=appid, shaped_article={"title": "第二版"}, cover_digest="b" * 64)
    assert blocked["status"] == "reconciliation_required"
    assert wechat_draft_mod.pending_reconciliation(
        state_root=root, appid=appid)["status"] == "reconciliation_required"
    # A different official account is a different target.
    assert wechat_draft_mod.pending_reconciliation(state_root=root, appid="wxotherappid") is None
    # A named-human no-draft authorization re-opens exactly one retry.
    wechat_draft_mod.authorize_retry(first, reviewer="Owner", reason="后台已核对无草稿",
                                     confirmed_no_draft=True)
    assert wechat_draft_mod.pending_reconciliation(state_root=root, appid=appid) is None
    assert wechat_draft_mod.existing_attempt_outcome(
        state_root=root, appid=appid, shaped_article={"title": "第二版"}, cover_digest="b" * 64) is None
    # Once consumed and still unresolved, the retry attempt is UNKNOWN again.
    retry_dir = wechat_draft_mod.claim_attempt(first)
    assert retry_dir is not None
    assert retry_dir.name == json.loads(
        (first / "retry-authorization.json").read_text(encoding="utf-8"))["retry_id"]
    # The active transport ignores its own just-claimed reservation while it
    # writes its scope record; other callers still see an unresolved retry.
    assert wechat_draft_mod.pending_reconciliation(
        state_root=root, appid=appid, ignore=first.name) is None
    wechat_draft_mod.write_attempt_meta(retry_dir, appid=appid, attempt=first.name)
    assert wechat_draft_mod.pending_reconciliation(
        state_root=root, appid=appid)["status"] == "reconciliation_required"
    wechat_draft_mod.save_attempt(retry_dir, "thumb-media-id", "draft-media-id")
    assert wechat_draft_mod.pending_reconciliation(state_root=root, appid=appid) is None
    # Losing the authorization pointer must not hide the saved draft from a
    # later no-draft retry authorization.
    (first / "retry-authorization.json").unlink()
    assert wechat_draft_mod.pending_reconciliation(state_root=root, appid=appid) is None
    assert wechat_draft_mod.existing_attempt_outcome(
        state_root=root, appid=appid, shaped_article={"title": "第一版"}, cover_digest="a" * 64,
    )["status"] == "existing_draft_id"
    with pytest.raises(ValueError, match="saved a draft id"):
        wechat_draft_mod.authorize_retry(first, reviewer="Owner", reason="后台已核对无草稿",
                                         confirmed_no_draft=True)
    # A partial consumed retry without its own scope record must still inherit
    # the parent reservation's UNKNOWN block.
    partial = wechat_draft_mod.attempt_path(root, appid, {"title": "部分重试"}, "c" * 64)
    partial.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(partial, appid=appid, attempt=partial.name,
                                        account="x-superplay-1024")
    (partial / "retries" / ("b" * 32)).mkdir(parents=True)
    assert wechat_draft_mod.pending_reconciliation(
        state_root=root, appid=appid)["status"] == "reconciliation_required"
    # A legacy marker draft outcome must not hide a later consumed retry that
    # is itself still UNKNOWN.
    root2 = tmp_path / "wechat-attempts-2"
    legacy = wechat_draft_mod.attempt_path(root2, appid, {"title": "旧草稿"}, "d" * 64)
    legacy.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(legacy, appid=appid, attempt=legacy.name,
                                        account="x-superplay-1024")
    wechat_draft_mod.save_attempt(legacy, "thumb-media-id", "draft-media-id")
    legacy_retry = legacy / "retries" / ("d" * 32)
    legacy_retry.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(legacy_retry, appid=appid, attempt=legacy.name,
                                        account="x-superplay-1024")
    assert wechat_draft_mod.pending_reconciliation(
        state_root=root2, appid=appid)["status"] == "reconciliation_required"
    assert wechat_draft_mod.existing_attempt_outcome(
        state_root=root2, appid=appid, shaped_article={"title": "旧草稿"}, cover_digest="d" * 64,
    )["status"] == "reconciliation_required"


def test_wechat_sdk_refuses_transport_while_prior_unknown_attempt_is_unreconciled(
        wechat_sdk_current, monkeypatch):
    batch, project, manifest, meta, _ = wechat_sdk_current
    appid = "wx1234567890abcdef"
    prior = wechat_draft_mod.attempt_path(
        batch / "sdk-attempts", appid, {"title": "旧版未确认尝试"}, "f" * 64)
    prior.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(prior, appid=appid, attempt=prior.name)

    def action(scope):
        rc, receipt, calls = _sdk_wechat_run(batch, project, meta, monkeypatch)
        assert rc == 2
        assert calls["upload"] == [] and calls["add"] == []
        assert receipt["status"] == "RECONCILIATION_REQUIRED"
        return receipt

    _with_wechat_scope(batch, project, manifest, action)


def test_no_draft_retry_refused_after_bridge_reported_draft(tmp_path):
    state = tmp_path / "attempts"
    article = tmp_path / "article.md"
    article.write_text("受审正文", encoding="utf-8")
    calls: list[str] = []

    def ok_send():
        calls.append("send")
        return {"returncode": 0, "stdout": "✓ draft\nhttps://zhuanlan.zhihu.com/p/1"}

    first = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=article, title="标题", cover=None, send=ok_send)
    assert first["status"] == "bridge_reported"
    marker = next(p for p in state.iterdir() if p.is_dir())
    # A bridge-reported draft already exists: a no-draft authorization would
    # clear the only guard and resend a duplicate.
    with pytest.raises(ValueError, match="recorded outcome"):
        draft_attempts.authorize_retry(marker, reviewer="Owner", reason="无草稿",
                                       confirmed_no_draft=True)
    # An older valid authorization already on disk cannot override the
    # recorded draft outcome either.
    (marker / "retry-authorization.json").write_text(json.dumps({
        "schema": draft_attempts.RETRY_AUTH_SCHEMA, "state": "AUTHORIZED",
        "attempt_sha256": marker.name, "retry_id": "a" * 32,
        "reviewer": "Owner", "reason": "old", "confirmed_no_draft": True,
    }), encoding="utf-8")
    outcome = draft_attempts.existing_attempt_outcome(
        platform="zhihu", account="x-superplay-1024", article=article, title="标题",
        state_root=state)
    assert outcome["status"] == "previous_bridge_reported"
    blocked = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=article, title="标题", cover=None, send=ok_send)
    assert blocked["status"] == "previous_bridge_reported"
    assert calls == ["send"]
    (marker / "retry-authorization.json").unlink()
    # A present but unreadable outcome record also stays closed to retry.
    (marker / "confirmed.json").write_text("incomplete", encoding="utf-8")
    with pytest.raises(ValueError, match="recorded outcome"):
        draft_attempts.authorize_retry(marker, reviewer="Owner", reason="无草稿",
                                       confirmed_no_draft=True)
    assert calls == ["send"]


def test_consumed_retry_with_malformed_authorization_still_blocks_unknown_target(tmp_path):
    """A corrupt retry authorization must not hide the consumed UNKNOWN retry."""
    state = tmp_path / "attempts"
    article = tmp_path / "article.md"
    article.write_text("受审正文", encoding="utf-8")
    key = draft_attempts._attempt_key(
        platform="zhihu", account="x-superplay-1024", article=article, title="标题", cover=None)
    # A legacy reservation predates the attempt.json scope record.
    marker = state / key
    marker.mkdir(parents=True)
    authorization = draft_attempts.authorize_retry(
        marker, reviewer="Owner", reason="后台无草稿", confirmed_no_draft=True)
    calls: list[str] = []

    def timeout_send():
        calls.append("send")
        return {"returncode": 124, "stdout": ""}

    retried = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=article, title="标题", cover=None, send=timeout_send)
    assert retried["status"] == "unknown_outcome" and calls == ["send"]
    retry_dir = marker / "retries" / authorization["retry_id"]
    assert (retry_dir / "attempt.json").is_file()
    # The authorization file is later truncated/malformed. The consumed retry
    # reservation still carries the UNKNOWN outcome, so the target stays blocked.
    (marker / "retry-authorization.json").write_text(
        json.dumps({"retry_id": authorization["retry_id"]}), encoding="utf-8")
    blocked = draft_attempts.pending_reconciliation(
        state_root=state, platform="zhihu", account="x-superplay-1024")
    assert blocked is not None and blocked["status"] == "reconciliation_required"
    outcome = draft_attempts.existing_attempt_outcome(
        platform="zhihu", account="x-superplay-1024", article=article, title="标题",
        state_root=state)
    assert outcome["status"] == "reconciliation_required"
    # Even when the pointer is truncated to invalid JSON and no retry_id can be
    # read, the latest consumed reservation under retries/ still carries it.
    (marker / "retry-authorization.json").write_text("{", encoding="utf-8")
    blocked = draft_attempts.pending_reconciliation(
        state_root=state, platform="zhihu", account="x-superplay-1024")
    assert blocked is not None and blocked["status"] == "reconciliation_required"
    again = draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=article, title="标题", cover=None,
        send=lambda: (calls.append("resend") or {
            "returncode": 0, "stdout": "✓\nhttps://example.org/d"}))
    assert again["status"] == "reconciliation_required"
    assert calls == ["send"]
    # A partial consumed retry without its own scope record must still inherit
    # the parent reservation's UNKNOWN block.
    state2 = tmp_path / "attempts2"
    article2 = tmp_path / "article2.md"
    article2.write_text("受审正文二", encoding="utf-8")
    marker2 = state2 / draft_attempts._attempt_key(
        platform="zhihu", account="x-superplay-1024", article=article2, title="标题", cover=None)
    marker2.mkdir(parents=True)
    draft_attempts._write_attempt_meta(
        marker2, platform="zhihu", account="x-superplay-1024", key=marker2.name)
    (marker2 / "retries" / ("b" * 32)).mkdir(parents=True)
    blocked2 = draft_attempts.pending_reconciliation(
        state_root=state2, platform="zhihu", account="x-superplay-1024")
    assert blocked2 is not None and blocked2["status"] == "reconciliation_required"
    # A legacy marker outcome must not hide a later consumed retry that is
    # itself still UNKNOWN.
    state3 = tmp_path / "attempts3"
    marker3 = state3 / marker2.name
    marker3.mkdir(parents=True)
    draft_attempts._write_attempt_meta(
        marker3, platform="zhihu", account="x-superplay-1024", key=marker3.name)
    (marker3 / "confirmed.json").write_text(json.dumps({
        "state": "bridge_reported", "attempt_sha256": marker3.name,
        "locator_sha256": "a" * 64,
    }), encoding="utf-8")
    retry3 = marker3 / "retries" / ("c" * 32)
    retry3.mkdir(parents=True)
    draft_attempts._write_attempt_meta(
        retry3, platform="zhihu", account="x-superplay-1024", key=marker3.name)
    blocked3 = draft_attempts.pending_reconciliation(
        state_root=state3, platform="zhihu", account="x-superplay-1024")
    assert blocked3 is not None and blocked3["status"] == "reconciliation_required"
    outcome3 = draft_attempts.existing_attempt_outcome(
        platform="zhihu", account="x-superplay-1024", article=article2, title="标题",
        state_root=state3)
    assert outcome3["status"] == "reconciliation_required"


def test_wechat_retry_refused_after_existing_draft_reconciled(tmp_path):
    root = tmp_path / "wechat-attempts"
    appid = "wx1234567890abcdef"
    marker = wechat_draft_mod.attempt_path(root, appid, {"title": "第一版"}, "a" * 64)
    marker.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(marker, appid=appid, attempt=marker.name,
                                        account="x-superplay-1024")
    wechat_draft_mod.record_existing_draft(
        marker, media_id="draft-media-id-1", reviewer="Owner")
    with pytest.raises(ValueError, match="manually reconciled"):
        wechat_draft_mod.authorize_retry(marker, reviewer="Owner", reason="后台无草稿",
                                         confirmed_no_draft=True)
    # An older valid authorization already on disk cannot reopen a reconciled
    # draft outcome for another send.
    (marker / "retry-authorization.json").write_text(json.dumps({
        "schema": wechat_draft_mod.RETRY_AUTH_SCHEMA, "status": "AUTHORIZED",
        "attempt_sha256": marker.name, "retry_id": "a" * 32,
        "reviewer": "Owner", "reason": "old", "confirmed_no_draft": True,
    }), encoding="utf-8")
    assert wechat_draft_mod.claim_attempt(marker) is None
    assert wechat_draft_mod.existing_attempt_outcome(
        state_root=root, appid=appid, shaped_article={"title": "第一版"}, cover_digest="a" * 64,
    )["status"] == "manually_reconciled"
    with pytest.raises(ValueError, match="reconciled"):
        wechat_draft_mod.authorize_retry(marker, reviewer="Owner", reason="后台无草稿",
                                         confirmed_no_draft=True)
    # A present but unreadable draft-id record is also never retryable.
    corrupt = wechat_draft_mod.attempt_path(root, appid, {"title": "第二版"}, "b" * 64)
    corrupt.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(corrupt, appid=appid, attempt=corrupt.name,
                                        account="x-superplay-1024")
    (corrupt / "ids.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="unreadable"):
        wechat_draft_mod.authorize_retry(corrupt, reviewer="Owner", reason="后台无草稿",
                                         confirmed_no_draft=True)


def test_wechat_consumed_retry_reconcile_clears_precheck_and_blocks_retry(tmp_path):
    root = tmp_path / "wechat-attempts"
    appid = "wx1234567890abcdef"
    marker = wechat_draft_mod.attempt_path(root, appid, {"title": "第一版"}, "a" * 64)
    marker.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(marker, appid=appid, attempt=marker.name,
                                        account="x-superplay-1024")
    authorization = wechat_draft_mod.authorize_retry(
        marker, reviewer="Owner", reason="后台无草稿", confirmed_no_draft=True)
    retry_dir = marker / "retries" / authorization["retry_id"]
    retry_dir.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(retry_dir, appid=appid, attempt=marker.name,
                                        account="x-superplay-1024")
    assert wechat_draft_mod.pending_reconciliation(
        state_root=root, appid=appid)["status"] == "reconciliation_required"
    record = wechat_draft_mod.record_existing_draft(
        marker, media_id="draft-media-id-1", reviewer="Owner")
    assert record["state"] == "manually_reconciled"
    assert (retry_dir / "manual.json").is_file()
    assert wechat_draft_mod.pending_reconciliation(state_root=root, appid=appid) is None
    # The precheck for a new content version must honour the reconciliation
    # recorded on the consumed retry reservation.
    outcome = wechat_draft_mod.existing_attempt_outcome(
        state_root=root, appid=appid, shaped_article={"title": "第一版"}, cover_digest="a" * 64)
    assert outcome["status"] == "manually_reconciled"
    assert wechat_draft_mod.claim_attempt(marker) is None
    # A reconciled existing draft must never be reopened for another resend.
    with pytest.raises(ValueError, match="reconciled"):
        wechat_draft_mod.authorize_retry(marker, reviewer="Owner", reason="后台无草稿",
                                         confirmed_no_draft=True)
    (marker / "retry-authorization.json").unlink()
    assert wechat_draft_mod.pending_reconciliation(state_root=root, appid=appid) is None
    with pytest.raises(ValueError, match="reconciled"):
        wechat_draft_mod.authorize_retry(marker, reviewer="Owner", reason="后台无草稿",
                                         confirmed_no_draft=True)


def test_draft_attempts_cli_wechat_reconciles_consumed_retry(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "draft_attempts_cli_reconcile_wechat", ROOT / "scripts" / "draft_attempts.py")
    assert spec and spec.loader
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    root = tmp_path / "wechat-attempts"
    monkeypatch.setattr(wechat_draft_mod, "ATTEMPT_ROOT", root)
    appid = "wx1234567890abcdef"
    marker = wechat_draft_mod.attempt_path(root, appid, {"title": "第一版"}, "a" * 64)
    marker.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(marker, appid=appid, attempt=marker.name,
                                        account="x-superplay-1024")
    authorization = wechat_draft_mod.authorize_retry(
        marker, reviewer="Owner", reason="后台无草稿", confirmed_no_draft=True)
    retry_dir = marker / "retries" / authorization["retry_id"]
    retry_dir.mkdir(parents=True)
    wechat_draft_mod.write_attempt_meta(retry_dir, appid=appid, attempt=marker.name,
                                        account="x-superplay-1024")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = cli.main(["reconcile", "--store", "wechat", "--attempt", marker.name,
                       "--reviewer", "Owner", "--media-id", "draft-media-id-1"])
    payload = json.loads(out.getvalue())
    assert rc == 0 and payload["ok"] is True
    stored = json.loads((retry_dir / "manual.json").read_text(encoding="utf-8"))
    assert payload["receipt"] == stored
    assert stored["state"] == "manually_reconciled"
    assert wechat_draft_mod.pending_reconciliation(state_root=root, appid=appid) is None


def test_draft_attempts_cli_reconciles_consumed_retry(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "draft_attempts_cli_reconcile_retry", ROOT / "scripts" / "draft_attempts.py")
    assert spec and spec.loader
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    state = tmp_path / "attempts"
    article = tmp_path / "article.md"
    article.write_text("受审正文", encoding="utf-8")
    key = draft_attempts._attempt_key(
        platform="zhihu", account="x-superplay-1024", article=article, title="标题", cover=None)
    marker = state / key
    marker.mkdir(parents=True)
    authorization = draft_attempts.authorize_retry(
        marker, reviewer="Owner", reason="后台无草稿", confirmed_no_draft=True)
    draft_attempts.submit_draft_once(
        state_root=state, platform="zhihu", account="x-superplay-1024",
        article=article, title="标题", cover=None,
        send=lambda: {"returncode": 124, "stdout": ""})
    retry_dir = marker / "retries" / authorization["retry_id"]
    cli.ATTEMPT_ROOT = state
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = cli.main(["reconcile", "--attempt", marker.name, "--reviewer", "Owner",
                       "--url", "https://zhuanlan.zhihu.com/p/424242"])
    payload = json.loads(out.getvalue())
    assert rc == 0 and payload["ok"] is True
    stored = json.loads((retry_dir / "manual.json").read_text(encoding="utf-8"))
    assert payload["receipt"] == stored
    assert draft_attempts.pending_reconciliation(
        state_root=state, platform="zhihu", account="x-superplay-1024") is None
    (marker / "retry-authorization.json").write_text(
        json.dumps({"retry_id": "f" * 32}), encoding="utf-8")
    assert draft_attempts.pending_reconciliation(
        state_root=state, platform="zhihu", account="x-superplay-1024") is None
    with pytest.raises(ValueError, match="reconciled"):
        draft_attempts.authorize_retry(marker, reviewer="Owner", reason="无草稿",
                                       confirmed_no_draft=True)


def test_draft_confirmation_requires_current_local_preview_handoff(current):
    batch, project, manifest, meta, _ = current
    manifest_path = batch / "daily-manifest.json"
    platform, account = meta["platform"], meta["account_slug"]
    changed = json.loads(json.dumps(manifest, ensure_ascii=False))
    _selected_row(changed, project).pop("draft_confirmation", None)
    _write_manifest(batch, changed)
    preview = project / "deliveries" / "preview-csdn.html"
    original_preview = preview.read_bytes()
    # A preview edited after the signed handoff is stale: confirmation refuses
    # instead of recording authority tied to an old receipt.
    preview.write_text("edited after the handoff review", encoding="utf-8")
    with pytest.raises(ValueError, match="(?i)visual|rendition|local-preview|handoff"):
        graphic_daily.draft_confirmation(
            ROOT, manifest_path, platform, account,
            confirmed_by="Fixture Human", observed_handle=ALIAS, confirm=True)
    row = _selected_row(json.loads(manifest_path.read_text(encoding="utf-8")), project)
    assert "draft_confirmation" not in row
    preview.write_bytes(original_preview)

    # A handoff record for a terminal readback/package is not a LOCAL_PREVIEW.
    fresh = json.loads(json.dumps(manifest, ensure_ascii=False))
    target = _selected_row(fresh, project)
    target.pop("draft_confirmation", None)
    target["handoff_review"]["handoff_kind"] = "DRAFT_READBACK"
    _write_manifest(batch, fresh)
    with pytest.raises(ValueError, match="local-preview"):
        graphic_daily.draft_confirmation(
            ROOT, manifest_path, platform, account,
            confirmed_by="Fixture Human", observed_handle=ALIAS, confirm=True)
    row = _selected_row(json.loads(manifest_path.read_text(encoding="utf-8")), project)
    assert "draft_confirmation" not in row


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
