"""Offline tests for WeChatSync X Articles draft-only sync (wechatsync:x)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts", ROOT / "tests"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import batch_deliver  # noqa: E402
import x_deliver  # noqa: E402
import x_post  # noqa: E402
from contentops.platforms import draft_attempts, graphic_brief, wcs_bridge, x_article_sync  # noqa: E402
from workflow_fixtures import approve_delivery_copy, prepare_research_and_grill  # noqa: E402


def _make_png(path: Path, size: tuple[int, int] = (1600, 900)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color=(248, 250, 252)).save(path, format="PNG")
    return path


def test_prepare_x_article_markdown_dedups_h1_linearizes_tables_and_resolves_images(tmp_path: Path) -> None:
    img = _make_png(tmp_path / "assets" / "arch.png")
    md = (
        "# Build Reliable Agents\n\n"
        "Intro paragraph.\n\n"
        "| Layer | Role |\n"
        "| --- | --- |\n"
        "| LangChain | Runtime primitives |\n"
        "| LangGraph | State machine |\n\n"
        "![Architecture](assets/arch.png)\n"
    )
    out, assets = x_article_sync.prepare_x_article_markdown(
        title="Build Reliable Agents",
        subtitle="Real source breakdown",
        markdown_text=md,
        project_dir=tmp_path,
        out_path=tmp_path / "deliveries" / "sync.md",
    )
    text = out.read_text(encoding="utf-8")
    assert not text.lstrip().startswith("# Build Reliable Agents")
    assert "> Real source breakdown" in text
    assert "| --- | --- |" not in text
    assert "**Layer: LangChain**" in text
    assert "- Role: Runtime primitives" in text
    assert "![Architecture](../assets/arch.png)" in text
    assert img.resolve().as_posix() not in text
    assert (out.parent / "../assets/arch.png").resolve() == img.resolve()
    assert assets == [img.resolve()]


def test_prepare_x_article_markdown_rejects_path_escape(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    proj.mkdir()
    outside = _make_png(tmp_path / "secret.png")
    with pytest.raises(ValueError, match="IMAGE_OUTSIDE_PROJECT"):
        x_article_sync.prepare_x_article_markdown(
            title="Escape",
            markdown_text=f"![bad]({outside.as_posix()})",
            project_dir=proj,
            out_path=proj / "out.md",
        )


def test_render_longform_article_markdown_refuses_longer_post(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="X_ARTICLE_FORMAT_REQUIRED"):
        x_article_sync.render_longform_article_markdown(
            {"format": "longer_post", "title": "Not an article"},
            project_dir=tmp_path,
            out_path=tmp_path / "out.md",
        )



def test_x_policy_blocks_direct_transport_and_persistent_attempt_before_any_io(tmp_path: Path, monkeypatch) -> None:
    from contentops.platforms import delivery_gate
    calls = []
    def forbidden(*args, **kwargs):
        calls.append("unexpected")
        raise AssertionError("X policy must stop before any external action")
    monkeypatch.setattr(wcs_bridge, "run_cli", forbidden)
    monkeypatch.setattr(x_article_sync, "readback_x_article_draft", forbidden)
    state_root = tmp_path / "attempt-state"
    monkeypatch.setattr(draft_attempts, "ATTEMPT_ROOT", state_root)
    res = x_article_sync.sync_x_article_draft(
        project_dir=tmp_path, account_slug="x-superplay-future-intelligence",
        title="Offline blocked attempt", markdown_path=tmp_path / "not-read.md",
        session={"token":"unused", "context":SimpleNamespace()},
        readback_screenshot=tmp_path / "unused.png",
    )
    assert not res["ok"] and res["failed_stage"] == "delivery_gate"
    assert "X_NON_API_AUTOMATION_BLOCKED" in res["reason"]
    assert not state_root.exists()
    for entry in (draft_attempts.submit_draft_once, draft_attempts.submit_platform_draft_once):
        result = entry(state_root=state_root, platform="x", article=tmp_path/"not-read.md",
                       title="Fixture", cover=None, account="fixture", send=forbidden)
        assert result["status"] == "platform_policy_refused"
    assert not state_root.exists() and not calls
    assert not delivery_gate.authorize_delivery("x", mode="draft").allowed


def test_x_bridge_low_level_refuses_direct_multi_and_implicit_targets(tmp_path, monkeypatch):
    from contentops.platforms import delivery_gate
    calls = []
    def fake_hidden_run(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0, stdout='{"ok":true}', stderr="")
    monkeypatch.setattr(wcs_bridge, "hidden_run", fake_hidden_run)
    for args in (["sync", "fixture.md", "-p", "x"],
                 ["sync", "fixture.md", "--platforms", "csdn,x"],
                 ["sync", "fixture.md", "-p", "csdn", "--platforms=x"],
                 ["sync", "fixture.md", "--title", "implicit target"],
                 ["auth", "x"], ["auth"], ["upload", "x"]):
        with pytest.raises(wcs_bridge.BridgeError):
            wcs_bridge.run_cli(args, token="not-accessed")
    blocked = wcs_bridge.preupload_images([tmp_path/"nonexistent.png"], platform="x")
    assert not blocked["ok"] and "X_NON_API_AUTOMATION_BLOCKED" in blocked["failed"][0]["error"]
    with pytest.raises(wcs_bridge.BridgeError, match="X_NON_API_AUTOMATION_BLOCKED"):
        with wcs_bridge.bridge_session(SimpleNamespace(), open_url="https://www.x.com/compose/articles"):
            raise AssertionError("no session")
    with pytest.raises(wcs_bridge.BridgeError, match="X_NON_API_AUTOMATION_BLOCKED"):
        x_article_sync.readback_x_article_draft(SimpleNamespace(), draft_url="https://x.com/compose/articles/edit/fixture",
                                                expected_title="Fixture", screenshot_path=tmp_path/"none.png")
    assert not calls
    # A title containing X is data, not a target. The adapter still needs the
    # formal batch authority; this transport-only assertion uses an explicit
    # gate fixture (the production gate itself is tested by the batch suite).
    seen = []
    def authority_fixture(platform, project=None):
        assert platform == "csdn"
        seen.append(platform)
    monkeypatch.setattr(delivery_gate, "require_formal_draft", authority_fixture)
    def file_fixture(platform, path, *, visual=False):
        assert platform == "csdn" and path == Path("fixture.md") and not visual
    monkeypatch.setattr(delivery_gate, "require_transport_file", file_fixture)
    def title_fixture(platform, title):
        assert platform == "csdn" and title == "x"
    monkeypatch.setattr(delivery_gate, "require_transport_title", title_fixture)
    def cover_fixture(platform, cover):
        assert platform == "csdn" and cover == "fixture.png"
    monkeypatch.setattr(delivery_gate, "require_cover_file", cover_fixture)
    out = wcs_bridge.run_cli(["sync","fixture.md","-p","csdn","--title","x","--cover","fixture.png"], token="fake")
    assert out["returncode"] == 0 and len(calls) == 1 and seen == ["csdn"]


def test_x_diagnostic_and_node_entry_refuse_without_loading_external_runtime(tmp_path):
    import shutil
    import subprocess
    for script, argv in [
        ("platform_delivery.py", ["auth","--platforms","x"]),
        ("graphic_deliver.py", ["login","--platforms","x"]),
        ("graphic_deliver.py", ["bridge","--open-url","https://x.com/compose/articles","--","platforms"]),
    ]:
        result = subprocess.run([sys.executable, str(ROOT/"scripts"/script), *argv], capture_output=True, text=True, timeout=20)
        assert "X_NON_API_AUTOMATION_BLOCKED" in result.stdout+result.stderr, result
        assert "TOKEN" not in result.stdout+result.stderr
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js unavailable for direct helper verification")
    result = subprocess.run([node, str(ROOT/"scripts/wcs_upload_images.cjs"), "--platform", "x", str(tmp_path/"unread.png")],
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 2 and "X_NON_API_AUTOMATION_BLOCKED" in result.stdout


def test_x_health_and_specs_never_make_the_bridge_ready(tmp_path, monkeypatch):
    from contentops.platforms import channel_health, graphic_specs
    monkeypatch.setattr(channel_health,"_probe_wechatsync",lambda root:{"ok":True,"blockers":[]})
    monkeypatch.setattr(channel_health,"_probe_wechat_api",lambda root:{"ok":True,"blockers":[]})
    monkeypatch.setattr(channel_health,"_probe_juejin_playwright",lambda root:{"ok":True,"blockers":[]})
    report = channel_health.inspect_channels(root=tmp_path, platforms=["x","csdn"], as_of="2026-12-25")
    rows = {r["platform_id"]:r for r in report["channels"]}
    assert rows["x"]["status"]=="MANUAL_FALLBACK" and rows["x"]["channel"]=="manual_native_editor"
    assert rows["csdn"]["status"]=="READY_LOCAL"
    assert not any(ch.get("draft_only") for ch in graphic_specs.channels("x"))
    assert graphic_specs.primary_channel("x")=="manual_native_editor"


def test_sync_x_article_draft_refuses_publish_authorized_claim(tmp_path: Path) -> None:
    md_path = tmp_path / "article.md"
    md_path.write_text("Body text.\n", encoding="utf-8")
    res = x_article_sync.sync_x_article_draft(
        project_dir=tmp_path,
        account_slug="x-superplay-future-intelligence",
        title="Title",
        markdown_path=md_path,
        publish_authorized_claim=True,
        session={"token": "tok", "context": None},
    )
    assert res["ok"] is False
    assert res["failed_stage"] == "delivery_gate"


def test_x_article_manual_local_cli_and_batch_do_not_boot_bridge(tmp_path: Path, monkeypatch, capsys) -> None:
    import subprocess
    import x_longform
    from contentops.graphic import visual_evidence
    from test_graphic_visual_evidence import signed_asset, raster
    from contentops.platforms import delivery_gate

    proj = tmp_path / "x"
    proj.mkdir(parents=True)
    cover = raster(proj, "cover-16x9.png", "navy")
    brief = graphic_brief.build_delivery_brief(
        platform="x", account_slug="x-superplay-future-intelligence", topic="Agent boundaries",
        title="Agent Engineering Boundaries", digest="Where orchestration ends and runtime begins.",
        extra={"content_id":"20261224-x-future", "cover":"assets/cover-16x9.png"},
    )
    brief["cover_evidence"] = signed_asset(proj, cover, role="cover", origin="deterministic_raster", alt="Fixture cover", synthetic=True)
    (proj / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
    (proj / "receipts").mkdir(parents=True, exist_ok=True)
    wc = graphic_brief.writing_context_payload("x-superplay-future-intelligence", "x")
    (proj / "receipts" / "writing-context.json").write_text(json.dumps(wc, ensure_ascii=False, indent=2), encoding="utf-8")
    (proj / "article.md").write_text("# Agent Engineering Boundaries\n\n"
          + ("Real engineering breakdown with concrete architecture boundaries and code checks. " * 6)
          + "\n", encoding="utf-8")
    prepare_research_and_grill(proj, "x-superplay-future-intelligence")
    approve_delivery_copy(proj)
    def forbidden(*a, **k):
        raise AssertionError("manual packaging must not touch a bridge")
    monkeypatch.setattr(x_article_sync,"sync_x_article_draft",forbidden)
    monkeypatch.setattr(wcs_bridge,"bridge_session",forbidden)
    dry = x_deliver.deliver(proj,"20261224-x-future",execute=False,sync_article_draft=True)
    assert dry["status"]=="DRY_RUN_READY" and dry["delivery_mode"]=="manual_article"
    assert dry["gate"]["channel"]=="manual_native_editor"
    assert not dry["handoff_ready"] and not dry["published"]
    assert dry["external_gate"]["outcome"]=="REFUSED"
    with pytest.raises(x_post.Refusal) as exc:
        x_deliver.deliver(proj,"20261224-x-future",execute=True,sync_article_draft=True)
    assert exc.value.code==delivery_gate.X_NON_API_AUTOMATION_BLOCKED
    with pytest.raises(x_post.Refusal) as exc:
        x_longform.action_sync_draft(proj,{},"20261224-x-future",session={"token":"unused"})
    assert exc.value.code==delivery_gate.X_NON_API_AUTOMATION_BLOCKED
    assert not batch_deliver._x_uses_wechatsync(proj,"20261224-x-future")
    assert batch_deliver._stage_of("x", x_article_sync=True)=="stage2_no_extension"

    # Run the real local CLI entry (no injected bridge) and open its artifact.
    result = subprocess.run([sys.executable,str(ROOT/"scripts/x_deliver.py"),"--project",str(proj),
                    "--id","20261224-x-future","--execute","--require-ready"],
                    capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stdout+result.stderr
    receipt_path=proj/"deliveries"/"20261224-x-future"/"x-delivery-receipt.json"
    receipt=json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["status"]=="READY" and receipt["handoff_ready"]
    assert receipt["real_platform_draft"] is False and receipt["external_action"]=="none"
    assert not receipt["published"] and not receipt.get("draft_url")
    manual=proj/receipt["manual_copy"].removeprefix("project://")
    assert "Real engineering breakdown" in manual.read_text(encoding="utf-8")
    row={"platform":"x","account":brief["account_slug"],"content_id":brief["content_id"]}
    assert visual_evidence.current_receipt_kind(proj,brief,receipt,row)=="MANUAL_PACKAGE"
    assert batch_deliver.main(["--root",str(tmp_path),"--platforms","x","--x-id","20261224-x-future","--execute"])==0
    batch=json.loads((tmp_path/"batch-delivery-receipt.json").read_text(encoding="utf-8"))
    assert batch["bridge_sessions_opened"]==0 and batch["results"][0]["execute"]["stage"]=="stage2_no_extension"

    # Old real/unknown draft results are history, never overwritten or retried.
    old={"delivery_mode":"wechatsync_article_draft", "status":"DRAFT_VERIFIED",
         "draft_url":"https://x.com/compose/articles/edit/fixture", "account_slug":brief["account_slug"],
         "content_id":brief["content_id"],"published":False}
    receipt_path.write_text(json.dumps(old),encoding="utf-8")
    raw=receipt_path.read_bytes()
    with pytest.raises(x_post.Refusal) as exc:
        x_deliver.deliver(proj,"20261224-x-future",execute=True)
    assert exc.value.code=="X_PRIOR_DRAFT_RECONCILIATION_REQUIRED" and receipt_path.read_bytes()==raw
    assert visual_evidence.receipt_kind(old) is None
    # Simulate the historical source remaining after a crash before the
    # project delivery receipt was created. It is not proof no draft exists.
    receipt_path.unlink()
    old_source=receipt_path.parent/"x-article-sync.md"
    old_source.write_text("historical sync source; could be dry-run or interrupted send", encoding="utf-8")
    assert x_deliver.deliver(proj,"20261224-x-future",execute=False)["status"]=="DRY_RUN_READY"
    with pytest.raises(x_post.Refusal) as exc:
        x_deliver.deliver(proj,"20261224-x-future",execute=True)
    assert exc.value.code=="X_PRIOR_DRAFT_RECONCILIATION_REQUIRED"
    assert not receipt_path.exists() and old_source.read_text(encoding="utf-8").startswith("historical sync source")

def test_x_deliver_refuses_sync_article_draft_on_short_post_only(tmp_path: Path) -> None:
    proj = tmp_path / "x_short"
    (proj / "posts").mkdir(parents=True)
    (proj / "project.yaml").write_text("schema: contentops.project/v1\naccount_slug: x-superplay-english\n", encoding="utf-8")
    (proj / "posts" / "20261224-short.json").write_text(json.dumps({"content_id": "20261224-short"}), encoding="utf-8")
    with pytest.raises(x_post.Refusal) as exc:
        x_deliver.deliver(proj, "20261224-short", execute=False, sync_article_draft=True)
    assert exc.value.code == "X_ARTICLE_REQUIRED"


def test_native_longform_manual_preserves_actual_prose_and_portable_assets(monkeypatch, tmp_path):
    import zipfile
    import test_x_longform as native
    from contentops.graphic import image_router, visual_evidence

    for fmt in ("article","longer_post"):
        base=native.Base()
        base.setUp()
        try:
            project=base.project
            record=base.article() if fmt=="article" else base.longer_post()
            record["visual_evidence_required"]=True
            for item in record["media"]:
                item["aigc"] = item.get("production")=="generated_support"
                image_router.record_visual_review(project/item["path"],reviewer="SyntheticFixture",
                                                 opinion="Offline example bytes only; not production visual approval")
            base._bind_review(record)
            (project/"longform").mkdir()
            (project/"longform"/f"{record['content_id']}.json").write_text(json.dumps(record),encoding="utf-8")
            approve_delivery_copy(project)
            monkeypatch.setattr(x_deliver.x_post,"account_for", lambda project: native.account_dna())
            receipt=x_deliver.deliver(project,record["content_id"],execute=True,require_ready=True)
            assert receipt["status"]=="READY" and receipt["handoff_ready"] and receipt["external_action"]=="none"
            copy_path=project/receipt["manual_copy"].removeprefix("project://")
            portable=project/receipt["portable_path"].removeprefix("project://")
            txt=copy_path.read_text(encoding="utf-8")
            assert str(project) not in txt
            assert "$2.50 per 1M tokens" in txt
            if fmt=="article":
                assert "The dashboard reports a monthly total." in txt
                assert "![Bar chart of output price](../../assets/price.png)" in txt
                assert txt.index("The rate") < txt.index("Bar chart") < txt.index("What the bill shows")
                assert (copy_path.parent/"../../assets/price.png").resolve().is_file()
            else:
                assert receipt["delivery_mode"]=="manual_longer_post" and not receipt["inline_images"]
            with zipfile.ZipFile(portable) as archive:
                assert archive.testzip() is None
                assert ("article.md" if fmt=="article" else "post.txt") in archive.namelist()
            row={"platform":"x","account":record["account_slug"],"content_id":record["content_id"]}
            assert visual_evidence.current_receipt_kind(project,record,receipt,row)=="MANUAL_PACKAGE"
            copy_path.write_text(txt+"\nchanged",encoding="utf-8")
            assert visual_evidence.current_receipt_kind(project,record,receipt,row) is None
        finally:
            base.doCleanups()


def test_x_manual_markdown_keeps_code_examples_literal_and_rejects_remote(tmp_path):
    out=tmp_path/"manual.md"
    img=_make_png(tmp_path/"assets"/"photo.png")
    md="Test `![literal](missing.png)`.\n\n~~~markdown\n![literal](also-missing.png)\n| A | B |\n~~~\n\n![Actual](assets/photo.png)\n"
    _, assets=x_article_sync.prepare_x_article_markdown(title="Fixture",markdown_text=md,project_dir=tmp_path,out_path=out)
    txt=out.read_text(encoding="utf-8")
    assert "![literal](missing.png)" in txt and "![literal](also-missing.png)" in txt and "| A | B |" in txt
    assert "![Actual](assets/photo.png)" in txt and assets==[img.resolve()]
    with pytest.raises(ValueError,match="X_ARTICLE_IMAGE_MUST_BE_REVIEWED_LOCAL"):
        x_article_sync.prepare_x_article_markdown(title="Fixture",markdown_text="![remote](https://example.org/p.png)",
                                                  project_dir=tmp_path,out_path=out)
