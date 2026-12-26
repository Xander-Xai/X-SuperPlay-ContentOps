"""Formal native draft authority bound to the reviewed batch scope.

All pictures, authors, sources and provider readbacks are fixtures. No real
account, browser session, platform API, publication or paid resource is used.
"""
import base64
import contextlib
import hashlib
import io
import json
import shutil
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
import wechat_draft as wechat_draft_script
from contentops.graphic import visual_evidence
from contentops.platforms import (
    delivery_gate, delivery_runner, draft_attempts, graphic_brief, wcs_bridge,
    wechat_draft as wechat_draft_library,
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
    validator = tmp_path / "validate_gzh_html.py"
    validator.write_text("raise SystemExit(0)\n", encoding="utf-8")
    monkeypatch.setattr(gzh_deliver, "VALIDATOR", validator)
    with _current_batch("wechat_article") as value:
        yield value


def _wechat_sdk_fixture(monkeypatch, tmp_path, project, upload_url):
    calls: list[str] = []
    sent: list[dict] = []
    content_images = project / "assets" / "logic.png"
    cover = project / "assets" / "cover-235.png"

    def upload_image(handle):
        assert handle.read() == content_images.read_bytes()
        calls.append("upload_image")
        return upload_url

    def material_add(**kwargs):
        assert kwargs["media_file"].read() == cover.read_bytes()
        calls.append("material_add")
        return {"media_id": "fixture-cover"}

    def draft_add(**kwargs):
        calls.append("draft_add")
        sent.extend(kwargs["articles"])
        return {"media_id": "fixture-draft"}

    def draft_get(_media_id):
        calls.append("draft_get")
        return {"news_item": sent}

    def client_factory(*_args, **kwargs):
        assert kwargs == {"timeout": 30, "auto_retry": False}
        calls.append("client")
        return types.SimpleNamespace(
            media=types.SimpleNamespace(upload_image=upload_image),
            material=types.SimpleNamespace(add=material_add),
            draft=types.SimpleNamespace(add=draft_add, get=draft_get),
        )

    env_file = tmp_path / "synthetic-wechat.env"
    env_file.write_text(
        "WECHAT_1_APPID=wx1234567890abcdef\n"
        "WECHAT_1_APPSECRET=0123456789abcdef0123456789abcdef\n",
        encoding="utf-8",
    )
    attempts = tmp_path / "sdk-attempts"
    monkeypatch.setattr(wechat_draft_script, "_import_client", lambda: client_factory)
    monkeypatch.setattr(wechat_draft_script, "ATTEMPT_ROOT", attempts)
    monkeypatch.setattr(gzh_deliver, "ATTEMPT_ROOT", attempts)
    monkeypatch.setattr(
        gzh_deliver, "_run_py",
        lambda script, args, *, cwd: (0, json.dumps({"status": "OK"})),
    )
    return calls, sent, env_file


def test_wechat_sdk_inline_rewrite_binds_current_reviewed_source(
        wechat_sdk_current, monkeypatch, tmp_path):
    batch, project, manifest, _, _ = wechat_sdk_current
    manifest_path = batch / "daily-manifest.json"
    row = next(r for r in manifest["targets"] if r.get("project") == project.relative_to(ROOT).as_posix())
    entry = _entry_for(project, row)
    context = _context_for(batch, manifest_path, "wechat_article")
    calls, sent, env_file = _wechat_sdk_fixture(
        monkeypatch, tmp_path, project,
        "http://mmbiz.qpic.cn/mmbiz_png/synthetic-fixture.png")
    normalized_url = "https://mmbiz.qpic.cn/mmbiz_png/synthetic-fixture.png"
    image_path = project / "assets" / "logic.png"
    reviewed_html = (project / "article.html").read_text(encoding="utf-8")
    with delivery_gate.graphic_batch_lock(ROOT):
        stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
        with delivery_gate.reviewed_draft_execution(ROOT, entry, context, stamp):
            result = gzh_deliver._deliver(
                project_dir=project, channel="api", env=str(env_file),
                require_upstream_review=True, execute=True, emit=False)
            delivery_gate.require_uploaded_url(
                "wechat_article", normalized_url, source=image_path)
    assert result.ok is True, result.receipt
    assert calls == ["client", "upload_image", "material_add", "draft_add", "draft_get"]
    content = str(sent[0]["content"])
    expected_content = reviewed_html.replace(
        'src="assets/logic.png"', f'src="{normalized_url}"')
    assert content == expected_content
    assert normalized_url in content and "assets/logic.png" not in content
    assert sent[0]["thumb_media_id"] == "fixture-cover"
    assert (project / "article.html").read_text(encoding="utf-8") == reviewed_html
    receipt = json.loads((project / "publish-receipt.json").read_text(encoding="utf-8"))
    assert receipt["inline_images"] == [{
        "ref": "assets/logic.png",
        "sha256": hashlib.sha256(image_path.read_bytes()).hexdigest(),
        "url": normalized_url,
    }]


@pytest.mark.parametrize("scenario,code", [
    ("foreign_cdn", "FORMAL_DRAFT_UPLOAD_URL_INVALID"),
    ("derivative_changed", "FORMAL_DRAFT_DERIVATIVE_CHANGED"),
])
def test_wechat_sdk_inline_rewrite_refuses_unreviewed_result(
        wechat_sdk_current, monkeypatch, tmp_path, scenario, code):
    batch, project, manifest, _, _ = wechat_sdk_current
    manifest_path = batch / "daily-manifest.json"
    row = next(r for r in manifest["targets"] if r.get("project") == project.relative_to(ROOT).as_posix())
    entry = _entry_for(project, row)
    context = _context_for(batch, manifest_path, "wechat_article")
    upload_url = (
        "https://cdn.example.invalid/synthetic.png" if scenario == "foreign_cdn"
        else "https://mmbiz.qpic.cn/mmbiz_png/synthetic-fixture.png"
    )
    calls, sent, env_file = _wechat_sdk_fixture(monkeypatch, tmp_path, project, upload_url)
    if scenario == "derivative_changed":
        original = wechat_draft_library.rewrite_image_urls
        monkeypatch.setattr(
            wechat_draft_library, "rewrite_image_urls",
            lambda html, url_map: original(html, url_map) + "<p>unreviewed synthetic change</p>",
        )
    with delivery_gate.graphic_batch_lock(ROOT):
        stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
        with delivery_gate.reviewed_draft_execution(ROOT, entry, context, stamp):
            result = gzh_deliver._deliver(
                project_dir=project, channel="api", env=str(env_file),
                require_upstream_review=True, execute=True, emit=False)
    assert result.ok is False
    assert "draft_add" not in calls and sent == []
    receipt = json.loads((project / "publish-receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "RECONCILIATION_REQUIRED"
    assert receipt["reason"] == code


def _fake_ws_preload(path: Path) -> Path:
    path.write_text(
        r'''
"use strict";
const fs = require("fs");
const path = require("path");
const Module = require("module");
const counter = process.env.FAKE_WS_COUNTER;
const mode = process.env.FAKE_WS_MODE || "success";
function record() { if (counter) fs.appendFileSync(counter, "send\n"); }
class FakeWebSocketServer {
  constructor() {
    this.handlers = {};
    setImmediate(() => this.emit("listening"));
  }
  on(event, cb) {
    (this.handlers[event] = this.handlers[event] || []).push(cb);
    if (event === "connection") {
      setImmediate(() => {
        const messageHandlers = [];
        const ws = {
          readyState: 1,
          on(ev, fn) { if (ev === "message") messageHandlers.push(fn); },
          close() {},
          send(text) {
            record();
            const msg = JSON.parse(text);
            const reply = mode === "timeout"
              ? { id: msg.id, error: "UPLOAD_TIMEOUT_uploadImage" }
              : { id: msg.id, result: { url: "https://img.csdn.net/fixture.png" } };
            setImmediate(() => {
              for (const fn of messageHandlers) fn(Buffer.from(JSON.stringify(reply)));
            });
          },
        };
        this.emit("connection", ws, { headers: { origin: "chrome-extension://fixture" } });
      });
    }
    return this;
  }
  emit(event, ...args) { for (const cb of this.handlers[event] || []) cb(...args); }
  close() {}
}
const originalLoad = Module._load;
Module._load = function (request, parent, isMain) {
  if (path.basename(request) === "ws") return { WebSocketServer: FakeWebSocketServer };
  return originalLoad.apply(this, arguments);
};
''', encoding="utf-8")
    return path


def test_node_image_transport_uses_reviewed_bytes_and_never_retries_unknown(
        current, monkeypatch, tmp_path):
    if shutil.which("node") is None:
        pytest.skip("Node unavailable")
    batch, project, manifest, _, _ = current
    manifest_path = batch / "daily-manifest.json"
    row = next(r for r in manifest["targets"] if r.get("project") == project.relative_to(ROOT).as_posix())
    entry = _entry_for(project, row)
    context = _context_for(batch, manifest_path, "csdn")
    image_path = project / "assets" / "logic.png"
    preload = _fake_ws_preload(batch / "fake-ws-preload.cjs")
    monkeypatch.setenv("NODE_OPTIONS", f"--require={preload}")
    monkeypatch.delenv("WECHATSYNC_TOKEN", raising=False)
    with delivery_gate.graphic_batch_lock(ROOT):
        stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
        for mode in ("success", "timeout"):
            counter = batch / f"fake-ws-count-{mode}.txt"
            monkeypatch.setenv("FAKE_WS_COUNTER", str(counter))
            monkeypatch.setenv("FAKE_WS_MODE", mode)
            with delivery_gate.reviewed_draft_execution(ROOT, entry, context, stamp):
                result = wcs_bridge.preupload_images(
                    [image_path], platform="csdn", token="", timeout_ms=5000)
                if mode == "success":
                    url = "https://img.csdn.net/fixture.png"
                    assert result == {
                        "ok": True,
                        "uploads": {str(image_path.resolve()): url},
                        "failed": [],
                    }
                    delivery_gate.require_uploaded_url("csdn", url, source=image_path)
                else:
                    assert result["ok"] is False
                    assert result["uploads"] == {}
                    assert result["failed"] == [{
                        "file": str(image_path.resolve()),
                        "error": "UPLOAD_OUTCOME_UNKNOWN:UPLOAD_TIMEOUT_uploadImage",
                    }]
            assert counter.read_text(encoding="utf-8").splitlines() == ["send"]


def test_node_image_transport_refuses_unreviewed_or_changed_bytes_before_child(current, monkeypatch):
    batch, project, manifest, _, _ = current
    manifest_path = batch / "daily-manifest.json"
    row = next(r for r in manifest["targets"] if r.get("project") == project.relative_to(ROOT).as_posix())
    entry = _entry_for(project, row)
    context = _context_for(batch, manifest_path, "csdn")
    image_path = project / "assets" / "logic.png"
    unreviewed = project / "assets" / "unused.png"
    unreviewed.write_bytes(image_path.read_bytes())

    def forbidden(*_args, **_kwargs):
        raise AssertionError("unreviewed image bytes must not spawn the Node transport")

    monkeypatch.setattr(wcs_bridge, "hidden_run", forbidden)
    with delivery_gate.graphic_batch_lock(ROOT):
        stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
        with delivery_gate.reviewed_draft_execution(ROOT, entry, context, stamp) as scope:
            with pytest.raises(
                    delivery_gate.DraftAuthorityError,
                    match="FORMAL_DRAFT_FILE_NOT_CURRENT_REVIEWED_ARTIFACT"):
                wcs_bridge.preupload_images([unreviewed], platform="csdn", token="")
            node = shutil.which("node")
            if node is not None:
                helper = ROOT / "scripts" / "wcs_upload_images.cjs"
                project_ref = project.resolve().relative_to(ROOT).as_posix()
                scope_ref, scope_nonce = delivery_gate.scope_upload_binding(scope)
                assert scope_ref == project_ref

                def _payload(ref, data, *, nonce=None):
                    return {
                        "schema": "contentops.wcs-upload-batch/v1",
                        "platform": "csdn",
                        "scope_platform": "csdn",
                        "project": project_ref,
                        "scope_nonce": scope_nonce if nonce is None else nonce,
                        "timeout_ms": 5000,
                        "images": [{
                            "ref": ref,
                            "sha256": hashlib.sha256(data).hexdigest(),
                            "data": base64.b64encode(data).decode("ascii"),
                        }],
                    }

                for ref, data, nonce in (
                    ("assets/unused.png", unreviewed.read_bytes(), None),
                    ("assets/logic.png", b"synthetic-unreviewed-bytes", None),
                    ("assets/logic.png", image_path.read_bytes(), "0" * 64),
                ):
                    refused = hidden_run(
                        [node, str(helper), "--internal-batch-stdin"],
                        input=json.dumps(_payload(ref, data, nonce=nonce)),
                        cwd=str(ROOT), timeout=15,
                    )
                    assert refused.returncode == 2, refused
                    doc = json.loads(refused.stdout)
                    expected = (
                        "FORMAL_DRAFT_AUTHORITY_REQUIRED" if nonce is not None
                        else "FORMAL_DRAFT_FILE_NOT_CURRENT_REVIEWED_ARTIFACT"
                    )
                    assert doc["error"] == expected
                    assert doc["uploads"] == {}
            image_path.write_bytes(image_path.read_bytes() + b"changed-after-scope")
            with pytest.raises(delivery_gate.DraftAuthorityError):
                wcs_bridge.preupload_images([image_path], platform="csdn", token="")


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
    context = {"path": batch / "daily-manifest.json",
               "manifest_sha256": batch_deliver._sha(batch / "daily-manifest.json"),
               "confirmed_by": "Fixture Human", "observed": {platform: OBSERVED}}
    with delivery_gate.graphic_batch_lock(ROOT):
        stamp, _ = delivery_gate._current_formal_stamp(ROOT, entry, context, preview_required=True)
    assert stamp["observed_handle"] == OBSERVED


def test_formal_authority_accepts_owner_confirmed_identity():
    with _current_batch("csdn", account="x-superplay-1024", alias="1024") as (
            batch, project, manifest, meta, _):
        row = next(r for r in manifest["targets"] if r.get("project") == project.relative_to(ROOT).as_posix())
        entry = _entry_for(project, row)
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


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
