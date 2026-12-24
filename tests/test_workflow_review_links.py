"""Integration checks for linked daily research, creator POV and delivery review."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import copy_review as review_cli  # noqa: E402
from contentops.workflow import creator_grill, preresearch  # noqa: E402


def test_daily_batch_review_includes_and_binds_x(monkeypatch, tmp_path: Path) -> None:
    root = tmp_path / "repo"
    batch = root / "projects" / "_local" / "20261224"
    research = batch / "research" / "1024"
    target = batch / "targets" / "x"
    research.mkdir(parents=True)
    (target / "posts").mkdir(parents=True)
    post = target / "posts" / "20261224-001.json"
    post.write_text(json.dumps({
        "schema": "contentops.x-post/v1",
        "content_id": "20261224-001",
        "account_slug": "x-superplay-1024",
        "post_copy": {"parts": ["X 的第一段。", "X 的第二段保留来源链接。"]},
    }), encoding="utf-8")
    manifest = batch / "daily-manifest.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({
        "schema": "contentops.graphic-daily/v1",
        "required_gates": ["creator_grill"],
        "editorial": {"x-superplay-1024": {"research_project": str(research.relative_to(root)).replace("\\", "/")}},
        "targets": [{
            "platform": "x", "account": "x-superplay-1024", "content_id": "20261224-001",
            "project": str(target.relative_to(root)).replace("\\", "/"),
        }],
    }), encoding="utf-8")

    monkeypatch.setattr(review_cli, "ROOT", root)
    monkeypatch.setattr(preresearch, "check", lambda _project: {
        "ok": True, "state": "APPROVED", "artifacts_sha256": "a" * 64,
    })
    monkeypatch.setattr(creator_grill, "check_creator_grill", lambda *_args, **_kwargs: {
        "ok": True, "status": "CONFIRMED", "grill_sha256": "b" * 64,
    })

    rc = review_cli.main([
        "--batch", str(manifest), "--approve", "--reviewer", "Reviewer",
        "--opinion", "X copy reviewed", "--confirm", "--json",
    ])

    record = json.loads((batch / "receipts" / "batch-review.json").read_text(encoding="utf-8"))
    assert rc == 0
    assert "x:x-superplay-1024" in record["targets"]
    assert record["targets"]["x:x-superplay-1024"]["copy_sha256"]
    assert record["targets"]["x:x-superplay-1024"]["semantic_sha256"]


def test_daily_batch_without_required_gates_still_enforces_brief_creator_grill(monkeypatch, tmp_path: Path) -> None:
    root = tmp_path / "repo"
    batch = root / "projects" / "_local" / "20261224b"
    research = batch / "research" / "1024"
    target = batch / "targets" / "csdn"
    research.mkdir(parents=True)
    target.mkdir(parents=True)
    (target / "brief.json").write_text(json.dumps({
        "schema": "contentops.graphic-delivery-brief/v1",
        "platform": "csdn",
        "account_slug": "x-superplay-1024",
        "creator_grill_required": True,
        "title": "Legacy manifest with new brief",
    }), encoding="utf-8")
    (target / "article.md").write_text("正文保留来源。", encoding="utf-8")
    manifest = batch / "daily-manifest.json"
    manifest.write_text(json.dumps({
        "schema": "contentops.graphic-daily/v1",
        "editorial": {"x-superplay-1024": {"research_project": str(research.relative_to(root)).replace("\\", "/")}},
        "targets": [{
            "platform": "csdn", "account": "x-superplay-1024", "content_id": "20261224-002",
            "project": str(target.relative_to(root)).replace("\\", "/"),
        }],
    }), encoding="utf-8")

    monkeypatch.setattr(review_cli, "ROOT", root)
    monkeypatch.setattr(preresearch, "check", lambda _project: {
        "ok": True, "state": "APPROVED", "artifacts_sha256": "a" * 64,
    })
    monkeypatch.setattr(creator_grill, "check_creator_grill", lambda *_args, **_kwargs: {
        "ok": False, "status": "MISSING", "blockers": ["GRILL_MISSING"],
    })

    rc = review_cli.main([
        "--batch", str(manifest), "--approve", "--reviewer", "Reviewer",
        "--opinion", "Should block on missing grill", "--confirm", "--json",
    ])
    assert rc == 1
    assert not (batch / "receipts" / "batch-review.json").exists()
