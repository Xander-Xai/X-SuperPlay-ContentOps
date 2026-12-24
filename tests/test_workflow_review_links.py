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


def _seed_full_manifest(root: Path, batch: Path, *, active_row: dict, required_gates: list[str] | None = None) -> Path:
    import graphic_daily

    (root / "scripts").mkdir(parents=True, exist_ok=True)
    for script_name, _ in graphic_daily.PLATFORMS.values():
        (root / "scripts" / script_name).touch()
    for account in graphic_daily.ACCOUNTS:
        dna_path = root / "config" / "accounts" / f"{account}.json"
        dna_path.parent.mkdir(parents=True, exist_ok=True)
        dna_path.write_text(json.dumps({
            "slug": account,
            "platform_roles": {
                name.removesuffix("_deliver.py"): {"role": "editorial", "status": "DERIVED"}
                for name, _ in graphic_daily.PLATFORMS.values()
            },
        }), encoding="utf-8")
    manifest = graphic_daily.template("2026-12-24")
    if required_gates is not None:
        manifest["required_gates"] = required_gates
    manifest["source"]["reference"] = "owner-picked topic"
    for idx, account in enumerate(graphic_daily.ACCOUNTS):
        research = batch / "research" / account
        research.mkdir(parents=True, exist_ok=True)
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
            json.dumps({"items": [{"title": "src", "url": "https://example.com/a"}]}),
            encoding="utf-8",
        )
    for row in manifest["targets"]:
        if row["platform"] == active_row["platform"] and row["account"] == active_row["account"]:
            row.update(active_row)
        else:
            row["skip_reason"] = "fixture_not_under_test"
    manifest_path = batch / "daily-manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return manifest_path


def test_daily_batch_review_includes_and_binds_x(monkeypatch, tmp_path: Path) -> None:
    root = tmp_path / "repo"
    batch = root / "projects" / "_local" / "20261224"
    target = batch / "targets" / "x" / "x-superplay-1024"
    (target / "posts").mkdir(parents=True)
    post = target / "posts" / "20261224-x-1024.json"
    post.write_text(json.dumps({
        "schema": "contentops.x-post/v1",
        "content_id": "20261224-x-1024",
        "account_slug": "x-superplay-1024",
        "post_copy": {"parts": ["X 的第一段。", "X 的第二段保留来源链接。"]},
    }), encoding="utf-8")
    manifest = _seed_full_manifest(
        root,
        batch,
        active_row={
            "platform": "x",
            "account": "x-superplay-1024",
            "content_id": "20261224-x-1024",
            "project": target.relative_to(root).as_posix(),
        },
        required_gates=["creator_grill"],
    )

    monkeypatch.setattr(review_cli, "ROOT", root)
    monkeypatch.setattr(preresearch, "check", lambda _project: {
        "ok": True, "state": "APPROVED", "intent_bound_to_brief": True, "artifacts_sha256": "a" * 64,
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
    target = batch / "targets" / "csdn" / "x-superplay-1024"
    target.mkdir(parents=True)
    (target / "brief.json").write_text(json.dumps({
        "schema": "contentops.graphic-delivery-brief/v1",
        "platform": "csdn",
        "account_slug": "x-superplay-1024",
        "content_id": "20261224-csdn-1024",
        "creator_grill_required": True,
        "title": "Legacy manifest with new brief",
    }), encoding="utf-8")
    (target / "article.md").write_text("正文保留来源。", encoding="utf-8")
    manifest = _seed_full_manifest(
        root,
        batch,
        active_row={
            "platform": "csdn",
            "account": "x-superplay-1024",
            "content_id": "20261224-csdn-1024",
            "project": target.relative_to(root).as_posix(),
        },
        required_gates=[],
    )

    monkeypatch.setattr(review_cli, "ROOT", root)
    monkeypatch.setattr(preresearch, "check", lambda _project: {
        "ok": True, "state": "APPROVED", "intent_bound_to_brief": True, "artifacts_sha256": "a" * 64,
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
