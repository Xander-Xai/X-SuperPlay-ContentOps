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
    assert img.resolve().as_posix() in text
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


def test_sync_x_article_draft_success_readback_and_replay_block(tmp_path: Path, monkeypatch) -> None:
    md_path = tmp_path / "article.md"
    md_path.write_text("## Section 1\n\nDetailed engineering analysis for X Articles.\n", encoding="utf-8")
    state_root = tmp_path / "attempts"
    monkeypatch.setattr(draft_attempts, "ATTEMPT_ROOT", state_root)

    calls: list[list[str]] = []

    def _fake_run_cli(argv, **_kwargs):
        calls.append(list(argv))
        return {
            "returncode": 0,
            "bridge_connected": True,
            "stdout": json.dumps({
                "results": [{
                    "platform": "x",
                    "success": True,
                    "postUrl": "https://x.com/compose/articles/edit/201234567890",
                }]
            }),
            "stderr": "",
        }

    def _fake_readback(_ctx, *, draft_url, expected_title, screenshot_path, expected_images):
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        screenshot_path.write_bytes(b"png")
        return {
            "ok": True,
            "url": draft_url,
            "draft_title": expected_title,
            "title_ok": True,
            "body_chars": 120,
            "img_count": 0,
            "broken_imgs": [],
            "screenshot": str(screenshot_path),
        }

    monkeypatch.setattr(wcs_bridge, "run_cli", _fake_run_cli)
    monkeypatch.setattr(x_article_sync, "readback_x_article_draft", _fake_readback)

    from contentops.platforms import account_profiles

    expected = account_profiles.expected_identity("x-superplay-future-intelligence", "x")
    fake_session = {"token": "tok-test", "context": SimpleNamespace(),
                    "_account_rows": {"X": {"logged_in": True, "username": expected}}}
    first = x_article_sync.sync_x_article_draft(
        project_dir=tmp_path,
        account_slug="x-superplay-future-intelligence",
        title="Agent Architecture Deep Dive",
        markdown_path=md_path,
        session=fake_session,
        readback_screenshot=tmp_path / "readback.png",
    )
    assert first["ok"] is True
    assert first["status"] == "DRAFT_VERIFIED"
    assert first["draft_id"] == "201234567890"
    assert first["draft_url"] == "https://x.com/compose/articles/edit/201234567890"
    assert first["draft_only"] is True
    assert first["published"] is False
    assert first["publish_authorized"] is False
    assert first["production_ready"] is False
    assert "-p" in calls[0] and "x" in calls[0]

    second = x_article_sync.sync_x_article_draft(
        project_dir=tmp_path,
        account_slug="x-superplay-future-intelligence",
        title="Agent Architecture Deep Dive",
        markdown_path=md_path,
        session=fake_session,
        readback_screenshot=tmp_path / "readback.png",
    )
    assert second["ok"] is False
    assert second["failed_stage"] == "draft_attempt"
    assert len(calls) == 1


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


def test_x_deliver_article_mode_and_batch_stage3_routing(tmp_path: Path, monkeypatch) -> None:
    proj = tmp_path / "x"
    proj.mkdir(parents=True)
    _make_png(proj / "assets" / "cover-16x9.png")
    brief = graphic_brief.build_delivery_brief(
        platform="x",
        account_slug="x-superplay-future-intelligence",
        topic="Agent boundaries",
        title="Agent Engineering Boundaries",
        digest="Where orchestration ends and runtime begins.",
        extra={"content_id": "20261224-x-future"},
    )
    (proj / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
    (proj / "receipts").mkdir(parents=True, exist_ok=True)
    wc = graphic_brief.writing_context_payload("x-superplay-future-intelligence", "x")
    (proj / "receipts" / "writing-context.json").write_text(json.dumps(wc, ensure_ascii=False, indent=2), encoding="utf-8")
    (proj / "article.md").write_text(
        "# Agent Engineering Boundaries\n\n"
        + ("Real engineering breakdown with concrete architecture boundaries and code checks. " * 6)
        + "\n",
        encoding="utf-8",
    )
    prepare_research_and_grill(proj, "x-superplay-future-intelligence")
    approve_delivery_copy(proj)

    # Dry-run succeeds offline without booting bridge
    dry = x_deliver.deliver(proj, "20261224-x-future", execute=False, sync_article_draft=True)
    assert dry["status"] == "DRY_RUN_READY"
    assert dry["delivery_mode"] == "wechatsync_article_draft"
    assert dry["gate"]["channel"] == "wechatsync:x"
    assert dry["published"] is False

    # batch_deliver classifies X Article into Stage 3 shared WeChatSync session
    assert batch_deliver._x_uses_wechatsync(proj, "20261224-x-future") is True
    assert batch_deliver._stage_of("x", x_article_sync=True) == "stage3_shared_wechatsync"
    assert batch_deliver._stage_of("x", x_article_sync=False) == "stage2_no_extension"

    # Execute with injected bridge session writes DRAFT_VERIFIED receipt
    monkeypatch.setattr(
        x_article_sync,
        "sync_x_article_draft",
        lambda **kw: {
            "schema": x_article_sync.SCHEMA,
            "ok": True,
            "status": "DRAFT_VERIFIED",
            "platform": "x",
            "channel": "wechatsync:x",
            "account_slug": kw["account_slug"],
            "title": kw["title"],
            "draft_id": "99887766",
            "draft_url": "https://x.com/compose/articles/edit/99887766",
            "readback": {"ok": True, "url": "https://x.com/compose/articles/edit/99887766"},
            "gate": {"platform_id": "x", "outcome": "DRAFT_ONLY", "channel": "wechatsync:x"},
            "draft_only": True,
            "published": False,
            "publish_authorized": False,
            "production_ready": False,
        },
    )
    live = x_deliver.deliver(
        proj, "20261224-x-future", execute=True, sync_article_draft=True,
        session={"token": "tok", "context": None},
    )
    assert live["status"] == "DRAFT_VERIFIED"
    assert live["draft_url"] == "https://x.com/compose/articles/edit/99887766"
    receipt = proj / "deliveries" / "20261224-x-future" / "x-delivery-receipt.json"
    previous = receipt.read_bytes()
    assert live["reviewed_semantic_sha256"]
    x_deliver.deliver(proj, "20261224-x-future", execute=False, sync_article_draft=True)
    assert receipt.read_bytes() == previous


def test_x_deliver_refuses_orphan_historical_sync_markdown_without_receipt(
    tmp_path: Path, monkeypatch
) -> None:
    proj = tmp_path / "x_orphan"
    proj.mkdir(parents=True)
    _make_png(proj / "assets" / "cover-16x9.png")
    brief = graphic_brief.build_delivery_brief(
        platform="x",
        account_slug="x-superplay-future-intelligence",
        topic="Agent boundaries",
        title="Agent Engineering Boundaries",
        digest="Where orchestration ends and runtime begins.",
        extra={"content_id": "20261224-x-orphan"},
    )
    (proj / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
    (proj / "receipts").mkdir(parents=True, exist_ok=True)
    wc = graphic_brief.writing_context_payload("x-superplay-future-intelligence", "x")
    (proj / "receipts" / "writing-context.json").write_text(json.dumps(wc, ensure_ascii=False, indent=2), encoding="utf-8")
    (proj / "article.md").write_text(
        "# Agent Engineering Boundaries\n\n"
        + ("Real engineering breakdown with concrete architecture boundaries and code checks. " * 6)
        + "\n",
        encoding="utf-8",
    )
    prepare_research_and_grill(proj, "x-superplay-future-intelligence")
    approve_delivery_copy(proj)

    deliveries = proj / "deliveries" / "20261224-x-orphan"
    deliveries.mkdir(parents=True)
    historical = deliveries / "x-article-sync.md"
    sentinel = "# Historical interrupted draft source\n\nDo not overwrite.\n"
    historical.write_text(sentinel, encoding="utf-8")
    receipt = deliveries / "x-delivery-receipt.json"

    dry = x_deliver.deliver(proj, "20261224-x-orphan", execute=False, sync_article_draft=True)
    assert dry["status"] == "DRY_RUN_READY"
    assert historical.read_text(encoding="utf-8") == sentinel
    assert not receipt.exists()

    calls: list[dict] = []
    monkeypatch.setattr(
        x_article_sync,
        "sync_x_article_draft",
        lambda **kw: calls.append(kw) or {
            "ok": True,
            "status": "DRAFT_VERIFIED",
            "draft_id": "11223344",
            "draft_url": "https://x.com/compose/articles/edit/11223344",
            "readback": {"ok": True},
            "gate": {"outcome": "DRAFT_ONLY"},
        },
    )
    with pytest.raises(x_post.Refusal) as exc:
        x_deliver.deliver(
            proj, "20261224-x-orphan", execute=True, sync_article_draft=True,
            session={"token": "tok", "context": None},
        )
    assert exc.value.code == "X_PRIOR_DRAFT_RECONCILIATION_REQUIRED"
    assert historical.read_text(encoding="utf-8") == sentinel
    assert not receipt.exists()
    assert calls == []


def test_check_manual_handoff_history_requires_receipt_for_existing_sync_markdown(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    deliveries = project / "deliveries" / "cid"
    deliveries.mkdir(parents=True)
    sync_md = deliveries / "x-article-sync.md"
    sync_md.write_text("# Historical sync source\n", encoding="utf-8")

    orphan = x_article_sync.check_manual_handoff_history(project, "cid")
    assert orphan["ok"] is False
    assert orphan["status"] == "PRIOR_DRAFT_RECONCILIATION_REQUIRED"

    (deliveries / "x-delivery-receipt.json").write_text("{}\n", encoding="utf-8")
    reconciled = x_article_sync.check_manual_handoff_history(project, "cid")
    assert reconciled["ok"] is True


def test_x_deliver_refuses_sync_article_draft_on_short_post_only(tmp_path: Path) -> None:
    proj = tmp_path / "x_short"
    (proj / "posts").mkdir(parents=True)
    (proj / "project.yaml").write_text("schema: contentops.project/v1\naccount_slug: x-superplay-english\n", encoding="utf-8")
    (proj / "posts" / "20261224-short.json").write_text(json.dumps({"content_id": "20261224-short"}), encoding="utf-8")
    with pytest.raises(x_post.Refusal) as exc:
        x_deliver.deliver(proj, "20261224-short", execute=False, sync_article_draft=True)
    assert exc.value.code == "X_ARTICLE_REQUIRED"
