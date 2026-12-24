"""Regression tests for the unified 7-platform graphic gating & minimal-review fixes."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import copy_review as copy_review_cli  # noqa: E402
import graphic_operations  # noqa: E402
import gzh_deliver  # noqa: E402
import weibo_deliver  # noqa: E402
import x_deliver  # noqa: E402
import x_post  # noqa: E402
from contentops.platforms import csdn_delivery, graphic_brief, weibo_draft  # noqa: E402
from contentops.workflow import copy_review, creator_grill, preresearch  # noqa: E402


def _make_png(path: Path, size: tuple[int, int] = (1600, 900)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (15, 17, 23)).save(path, format="PNG")
    return path


def _seed_research(research_dir: Path, *, approve: bool = False, grill: bool = True) -> dict:
    (research_dir / "00_preresearch").mkdir(parents=True, exist_ok=True)
    (research_dir / "00_brief").mkdir(parents=True, exist_ok=True)
    intent = {
        "schema": "contentops.content-intent/v1",
        "route_mode": "USER_TOPIC",
        "topic": "Three-layer Agent architecture",
        "account_id": "x-superplay-future-intelligence",
        "account_profile_version": "v2",
        "route_context": {"mode": "USER_TOPIC", "topic_origin": "USER_INPUT"},
    }
    (research_dir / "00_brief" / "brief.json").write_text(
        json.dumps({"schema": "contentops.content-brief/v1", "intent": intent}, ensure_ascii=False),
        encoding="utf-8",
    )
    (research_dir / "00_preresearch" / "content-intent.json").write_text(
        json.dumps(intent, ensure_ascii=False), encoding="utf-8"
    )
    (research_dir / "00_preresearch" / "project-reading.md").write_text(
        "# Reading\n\n"
        + "Read scripts/graphic_daily.py, scripts/copy_review.py, and src/contentops/platforms/graphic_brief.py carefully. " * 4,
        encoding="utf-8",
    )
    (research_dir / "00_preresearch" / "outline.md").write_text(
        "# Outline\n\n- Layer 1 runtime\n- Layer 2 governance\n- Layer 3 harness\n"
        + "Detailed structural notes for verification and review. " * 3,
        encoding="utf-8",
    )
    (research_dir / "00_preresearch" / "evidence-list.json").write_text(
        json.dumps({
            "items": [
                {
                    "title": "Primary repo spec",
                    "url": "repo://src/contentops/platforms/graphic_brief.py",
                    "kind": "primary",
                    "note": "Shared upstream resolution prevents directory deadlock.",
                },
                {
                    "title": "Official docs",
                    "url": "https://example.com/docs",
                    "kind": "official",
                    "note": "Official architecture overview.",
                },
            ]
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    (research_dir / "00_preresearch" / "boundary.md").write_text(
        "# Boundary\n\nproduction_ready: false\npublish_authorized: false\n"
        + "Read-only architecture audit without external publishing. " * 3,
        encoding="utf-8",
    )
    if approve:
        res = preresearch.check(research_dir)
        assert res["state"] == "AWAITING_APPROVAL", res
        receipt = {
            "schema": "contentops.precopy-research/v1",
            "status": "APPROVED",
            "reviewer": "FixtureReviewer",
            "opinion": "Verified evidence and boundaries",
            "approved_at": "2026-12-23T00:00:00Z",
            "artifacts_sha256": res["artifacts_sha256"],
        }
        (research_dir / "receipts").mkdir(parents=True, exist_ok=True)
        (research_dir / "receipts" / "precopy-research.json").write_text(
            json.dumps(receipt, ensure_ascii=False), encoding="utf-8"
        )
    if grill:
        grill_path = research_dir / creator_grill.GRILL_FILE
        grill_path.parent.mkdir(parents=True, exist_ok=True)
        grill_path.write_text(
            "# Creator POV Grill\n\n"
            "## Q1 — stance\n- **问题**：哪条判断最反直觉？\n"
            "- **我的回答**：分层的边界比把所有能力堆进一个代理更重要。\n\n"
            "## Q2 — experience\n- **问题**：实际踩过什么坑？\n"
            "- **我的回答**：我们曾因重试没有边界，排查时发现同一请求重复扣费。\n\n"
            "## Q3 — tradeoff\n- **问题**：什么时候应该劝退？\n"
            "- **我的回答**：固定步骤和不可回滚写操作，我会先用确定性流程。\n",
            encoding="utf-8",
        )
        creator_grill.confirm_creator_grill(
            research_dir, reviewer="FixtureReviewer", opinion="Creator answers confirmed"
        )
    return preresearch.check(research_dir)


def _seed_target(target_dir: Path, platform: str, research_rel: str, *, cover_name: str = "cover-16x9.png") -> Path:
    target_dir.mkdir(parents=True, exist_ok=True)
    _make_png(target_dir / "assets" / cover_name, (1600, 900))
    _make_png(target_dir / "assets" / "fig1.png", (1600, 900))
    brief = {
        "schema": "contentops.graphic-delivery-brief/v1",
        "platform": platform,
        "account_slug": "x-superplay-future-intelligence",
        "creator_grill_required": True,
        "title": "三层 Agent 架构工程拆解",
        "digest": "从底层运行时到治理层再到隔离 Harness 的分工。",
        "category": "人工智能",
        "tags": ["Agent", "LangGraph"],
        "upstream": {"source_project": research_rel},
    }
    if platform == "weibo":
        brief.update({
            "content_id": "20261223-wb",
            "lead": "拆开源码看三层分工，别把框架当成运行时。",
            "feed_post": "三层 Agent 架构源码拆解，清晰边界比堆工具重要。\n#AI开发# #LangGraph#",
            "cover": f"assets/{cover_name}",
            "images": [{"path": "assets/fig1.png", "alt": "三层架构图"}],
        })
    (target_dir / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
    body = (
        "# 三层 Agent 架构工程拆解\n\n"
        "## 一、底层运行时\n\n"
        + ("显式状态图把控制流和安全拦截固定下来，降低无谓的模型调用并保留审计回执。\n\n" * 16)
        + "![三层架构图](assets/fig1.png)\n\n"
        "## 二、治理与隔离层\n\n"
        + ("通过统一中间件纳管配额，并把高风险工具隔离在最小权限沙箱中确保可恢复。\n\n" * 16)
        + "```python\nstate = 'ok'\n```\n"
    )
    (target_dir / "article.md").write_text(body, encoding="utf-8")
    return target_dir


def test_shared_research_and_semantic_fingerprint_and_batch_review(tmp_path: Path) -> None:
    research_dir = tmp_path / "batch" / "research"
    target_dir = tmp_path / "batch" / "targets" / "csdn"
    _seed_research(research_dir, approve=True)
    _seed_target(target_dir, "csdn", "../../research")

    brief = json.loads((target_dir / "brief.json").read_text(encoding="utf-8"))
    # Before copy review: research is resolved from sibling dir, only copy review missing.
    state = graphic_brief.upstream_review_state(target_dir, brief, require=True, root=tmp_path)
    assert not state["ok"]
    assert state["blockers"] == ["COPY_REVIEW_REQUIRED"], state

    # Batch review approves all active targets in one shot.
    r_info = preresearch.check(research_dir)
    copy_review.decide_batch(
        tmp_path / "batch",
        [{"platform": "csdn", "account": "x-superplay-future-intelligence", "project": "batch/targets/csdn"}],
        status_value="APPROVED",
        reviewer="FixtureReviewer",
        opinion="Reviewed master and CSDN diff",
        reviewed_at="2026-12-23T01:00:00Z",
        research_sha256=r_info["artifacts_sha256"],
        root=tmp_path,
    )
    approved = graphic_brief.upstream_review_state(target_dir, brief, require=True, root=tmp_path)
    assert approved["ok"], approved
    assert approved["copy_review"]["scope"] == "batch"

    # Reordering tags / changing JSON formatting does NOT expire semantic approval.
    brief["tags"] = ["LangGraph", "Agent", "Python"]
    (target_dir / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=4), encoding="utf-8")
    still_ok = graphic_brief.upstream_review_state(target_dir, brief, require=True, root=tmp_path)
    assert still_ok["ok"], still_ok

    # Changing the title DOES expire approval.
    brief["title"] = "完全不同的新标题"
    (target_dir / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
    stale = graphic_brief.upstream_review_state(target_dir, brief, require=True, root=tmp_path)
    assert not stale["ok"]
    assert stale["blockers"] == ["COPY_REVIEW_STALE"], stale


def test_upstream_evidence_auto_derived_for_csdn_and_weibo(tmp_path: Path) -> None:
    research_dir = tmp_path / "batch" / "research"
    _seed_research(research_dir, approve=False)

    csdn_dir = _seed_target(tmp_path / "batch" / "targets" / "csdn", "csdn", "../../research")
    csdn_brief = json.loads((csdn_dir / "brief.json").read_text(encoding="utf-8"))
    csdn_res = csdn_delivery.validate_csdn_package(
        project_dir=csdn_dir,
        brief=csdn_brief,
        md_text=(csdn_dir / "article.md").read_text(encoding="utf-8"),
        cover_path=csdn_dir / "assets" / "cover-16x9.png",
    )
    assert csdn_res.ok, csdn_res.blockers
    assert "EVIDENCE_DERIVED_FROM_UPSTREAM" in csdn_res.warnings

    wb_dir = _seed_target(tmp_path / "batch" / "targets" / "weibo", "weibo", "../../research")
    wb_post = weibo_draft.load_weibo_project(wb_dir)
    wb_val = weibo_draft.validate_weibo_post(wb_post, wb_dir)
    assert wb_val.ok, wb_val.as_dict()
    assert any(w.code == "EVIDENCE_DERIVED_FROM_UPSTREAM" for w in wb_val.warnings)


def test_weibo_pack_includes_non_null_gate(tmp_path: Path) -> None:
    research_dir = tmp_path / "batch" / "research"
    _seed_research(research_dir, approve=True)
    wb_dir = _seed_target(tmp_path / "batch" / "targets" / "weibo", "weibo", "../../research")
    copy_review.decide_batch(
        tmp_path / "batch",
        [{"platform": "weibo", "account": "x-superplay-future-intelligence", "project": "targets/weibo"}],
        status_value="APPROVED",
        reviewer="FixtureReviewer",
        opinion="Reviewed Weibo target",
        reviewed_at="2026-12-23T01:00:00Z",
        root=tmp_path / "batch",
    )
    rc = weibo_deliver.main(["pack", "--project", str(wb_dir)])
    assert rc == 0
    receipt = json.loads((wb_dir / "receipts" / "weibo-delivery-receipt.json").read_text(encoding="utf-8"))
    assert isinstance(receipt.get("gate"), dict)
    assert receipt["gate"]["outcome"] == "DRAFT_ONLY"
    assert receipt["upstream_gate"] == "APPROVED"


def test_gzh_missing_validator_allows_preview_but_blocks_execute(tmp_path: Path) -> None:
    proj = tmp_path / "gzh-proj"
    _seed_research(proj, approve=True)
    _seed_target(proj, "wechat_article", "", cover_name="cover-235.png")
    brief = json.loads((proj / "brief.json").read_text(encoding="utf-8"))
    brief.pop("upstream", None)
    (proj / "brief.json").write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")
    copy_review.decide_delivery(
        proj, status_value="APPROVED", reviewer="FixtureReviewer",
        opinion="Reviewed the preview fixture", reviewed_at="2026-12-23T01:00:00Z")

    missing = tmp_path / "does-not-exist" / "validate_gzh_html.py"
    with patch.object(gzh_deliver, "VALIDATOR", missing), patch.object(gzh_deliver, "WRAP_PREVIEW", missing):
        rc_dry = gzh_deliver.main(["--project", str(proj)])
        assert rc_dry == 0
        dry_receipt = json.loads((proj / "gzh-delivery-receipt.json").read_text(encoding="utf-8"))
        assert dry_receipt["status"] == "PREVIEW_ONLY"
        assert dry_receipt["validator_status"] == "MISSING"
        assert dry_receipt["execute_allowed"] is False
        assert "HTML_VALIDATOR_MISSING" in dry_receipt["warnings"]
        assert (proj / "preview.html").is_file()
        assert "HTML_VALIDATOR_MISSING" in (proj / "preview.html").read_text(encoding="utf-8")

        rc_exec = gzh_deliver.main(["--project", str(proj), "--execute"])
        assert rc_exec == 2
        exec_receipt = json.loads((proj / "gzh-delivery-receipt.json").read_text(encoding="utf-8"))
        assert exec_receipt["failed_stage"] == "html_validate"


def test_x_deliver_sanitizes_receipt_and_enforces_flags(tmp_path: Path) -> None:
    research_dir = tmp_path / "research"
    _seed_research(research_dir, approve=False)

    proj = tmp_path / "x-proj"
    proj.mkdir()
    (proj / "project.yaml").write_text("schema: contentops.project/v1\naccount_slug: x-superplay-english\n", encoding="utf-8")
    (proj / "posts").mkdir()
    post = {
        "schema": "contentops.x-post/v1",
        "content_id": "20261223-x",
        "account_slug": "x-superplay-english",
        "language": "en",
        "post_format": "text",
        "mode": "workflow_artifact",
        "topic": "Gates",
        "sources": ["repo://scripts/x_deliver.py"],
        "audience_job": "See why gates work",
        "proof_grade": "P1",
        "unique_artifact_ref": "repo://scripts/x_deliver.py",
        "experiment_variable": "gate",
        "label": "WORKFLOW_ARTIFACT",
        "theses": [
            {"thesis": "T1 alpha beta", "evidence": "E1", "counterexample": "C1", "reader_action": "A1"},
            {"thesis": "T2 gamma delta", "evidence": "E2", "counterexample": "C2", "reader_action": "A2"},
            {"thesis": "T3 epsilon zeta", "evidence": "E3", "counterexample": "C3", "reader_action": "A3"},
        ],
        "red_team": ["R1", "R2", "R3"],
        "post_copy": {"parts": ["Short draft post under 280 chars."]},
        "image_brief": "",
        "image": None,
        "image_status": "missing",
        "alt_text": "",
        "prompt_ref": "post_brief",
        "provenance": None,
        "originality": {
            "purpose": "general_writing",
            "author_input": {"state": "none", "kind": None, "ref": None, "declared_by": None, "declared_at": None},
            "ai_assistance": ["research"],
            "platform_eligibility": "NOT_ASSESSED",
        },
        "source_category": "workflow_artifact",
        "source_angles": ["gates"],
        "review": None,
        "status": "draft",
        "status_url": None,
        "scheduled_for": None,
        "metrics": None,
    }
    (proj / "posts" / "20261223-x.json").write_text(json.dumps(post, ensure_ascii=False), encoding="utf-8")
    _seed_research(proj, approve=True)
    copy_review.decide_delivery(
        proj, status_value="APPROVED", reviewer="FixtureReviewer",
        opinion="Reviewed X post fixture", reviewed_at="2026-12-23T01:00:00Z")

    # --require-upstream-review blocks unapproved research.
    try:
        x_deliver.deliver(proj, "20261223-x", execute=True, require_upstream_review=True, research_project=research_dir)
        raise AssertionError("expected UPSTREAM_REVIEW_BLOCKED")
    except x_post.Refusal as exc:
        assert exc.code == "UPSTREAM_REVIEW_BLOCKED"

    # --require-ready blocks DRAFT posts.
    try:
        x_deliver.deliver(proj, "20261223-x", execute=True, require_ready=True)
        raise AssertionError("expected REVIEW_MISSING")
    except x_post.Refusal as exc:
        assert exc.code == "REVIEW_MISSING"

    # Preview mode writes sanitized receipt with honest DRAFT / MANUAL_ONLY state.
    receipt = x_deliver.deliver(proj, "20261223-x", execute=True)
    assert receipt["status"] == "AWAITING_HUMAN_REVIEW"
    assert receipt["handoff_ready"] is False
    assert receipt["gate"]["outcome"] == "MANUAL_ONLY"
    disk = json.loads((proj / "deliveries" / "20261223-x" / "x-delivery-receipt.json").read_text(encoding="utf-8"))
    assert str(proj.resolve()) not in json.dumps(disk, ensure_ascii=False)
    assert disk["preview_html"].startswith("project://")


def test_copy_review_cli_accepts_nested_delivery_path() -> None:
    with patch.object(copy_review_cli, "ROOT", ROOT):
        # Verify nested validation rule allows projects/_local/<a>/targets/<b>
        sample = ROOT / "projects" / "_local" / "gaobao-lc-lg-da-20261223" / "targets" / "csdn"
        if sample.is_dir():
            resolved = copy_review_cli._project_path(str(sample), allow_nested_local=True)
            assert resolved == sample.resolve()


def test_graphic_operations_does_not_promote_unbound_local_receipt(tmp_path: Path) -> None:
    research_dir = tmp_path / "projects" / "_local" / "b1" / "research"
    target_dir = tmp_path / "projects" / "_local" / "b1" / "targets" / "csdn"
    _seed_research(research_dir, approve=True)
    _seed_target(target_dir, "csdn", "../../research")
    (target_dir / "csdn-delivery-receipt.json").write_text(
        json.dumps({
            "platform": "csdn",
            "account_slug": "x-superplay-future-intelligence",
            "status": "DRY_RUN_READY",
            "published": False,
        }),
        encoding="utf-8",
    )
    copy_review.decide_batch(
        tmp_path / "projects" / "_local" / "b1",
        [{
            "platform": "csdn",
            "account": "x-superplay-future-intelligence",
            "project": "projects/_local/b1/targets/csdn",
        }],
        status_value="APPROVED",
        reviewer="FixtureReviewer",
        opinion="One-shot approval",
        reviewed_at="2026-12-23T01:00:00Z",
        root=tmp_path,
    )
    row = {
        "platform": "csdn",
        "account": "x-superplay-future-intelligence",
        "project": "projects/_local/b1/targets/csdn",
        "content_id": "20261223-csdn",
        "status": "READY_TO_BUILD",
    }
    wf = graphic_operations.target_workflow(
        tmp_path, row, "AWAITING_PUBLICATION_RECORD", {}, None,
        research_project="projects/_local/b1/research",
    )
    assert wf["stage"] == "RECONCILE_DELIVERY", wf
    assert not wf.get("handoff_source"), wf


def test_user_topic_research_co_signs_with_batch_copy_approval(tmp_path: Path) -> None:
    import graphic_daily

    (tmp_path / "scripts").mkdir(parents=True, exist_ok=True)
    for script_name, _ in graphic_daily.PLATFORMS.values():
        (tmp_path / "scripts" / script_name).touch()
    for account in graphic_daily.ACCOUNTS:
        dna_path = tmp_path / "config" / "accounts" / f"{account}.json"
        dna_path.parent.mkdir(parents=True, exist_ok=True)
        dna_path.write_text(json.dumps({
            "slug": account,
            "platform_roles": {
                name.removesuffix("_deliver.py"): {"role": "editorial", "status": "DERIVED"}
                for name, _ in graphic_daily.PLATFORMS.values()
            },
        }), encoding="utf-8")

    research_dir = tmp_path / "projects" / "_local" / "b2" / "research"
    target_dir = tmp_path / "projects" / "_local" / "b2" / "targets" / "csdn"
    # Research is complete/valid, NOT separately approved yet.
    res = _seed_research(research_dir, approve=False)
    assert res["state"] == "AWAITING_APPROVAL"
    assert preresearch.can_co_sign_with_copy(res) is True

    _seed_target(target_dir, "csdn", "../../research")
    brief = json.loads((target_dir / "brief.json").read_text(encoding="utf-8"))
    brief["content_id"] = "20261223-csdn"
    (target_dir / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = graphic_daily.template("2026-12-23")
    manifest["source"] = {"mode": "USER_TOPIC", "reference": "Three-layer Agent architecture"}
    manifest["editorial"]["x-superplay-future-intelligence"] = {
        "topic": "Three-layer Agent architecture",
        "angle": "Layers",
        "research_project": "projects/_local/b2/research",
    }
    manifest["editorial"]["x-superplay-1024"] = {
        "topic": "Other topic",
        "angle": "Other angle",
        "research_project": "",
    }
    for row in manifest["targets"]:
        if row["platform"] == "csdn" and row["account"] == "x-superplay-future-intelligence":
            row["project"] = "projects/_local/b2/targets/csdn"
            row["content_id"] = "20261223-csdn"
        else:
            row["skip_reason"] = "fixture_not_under_test"

    manifest_path = tmp_path / "projects" / "_local" / "b2" / "daily-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    # One single human copy-approval command co-signs BOTH research and batch review.
    with patch.object(copy_review_cli, "ROOT", tmp_path):
        rc_check = copy_review_cli.main(["--batch", str(manifest_path), "--json"])
        assert rc_check == 1  # Still awaiting copy review before approval

        rc_approve = copy_review_cli.main([
            "--batch", str(manifest_path),
            "--approve",
            "--reviewer", "Owner",
            "--opinion", "Copy verified against source",
            "--confirm",
            "--json",
        ])
        assert rc_approve == 0

    after_research = preresearch.check(research_dir)
    assert after_research["ok"] is True
    receipt = json.loads((research_dir / "receipts" / "precopy-research.json").read_text(encoding="utf-8"))
    assert receipt["co_signed_with"] == "batch_review"

    brief = json.loads((target_dir / "brief.json").read_text(encoding="utf-8"))
    upstream = graphic_brief.upstream_review_state(target_dir, brief, require=True, root=tmp_path)
    assert upstream["ok"] is True

    # Incomplete research MUST still block co-signing.
    (research_dir / "00_preresearch" / "evidence-list.json").write_text('{"items": []}', encoding="utf-8")
    broken = preresearch.check(research_dir)
    assert preresearch.can_co_sign_with_copy(broken) is False


def test_local_vs_batch_review_precedence_uses_latest_reviewed_at(tmp_path: Path) -> None:
    research_dir = tmp_path / "batch" / "research"
    target_dir = tmp_path / "batch" / "targets" / "csdn"
    _seed_research(research_dir, approve=True)
    _seed_target(target_dir, "csdn", "../../research")

    # Earlier local approval...
    copy_review.decide_delivery(
        target_dir,
        status_value="APPROVED",
        reviewer="LocalReviewer",
        opinion="Initial pass",
        reviewed_at="2026-12-23T01:00:00Z",
    )
    # ...is overridden by a newer batch CHANGES_REQUESTED (M2).
    copy_review.decide_batch(
        tmp_path / "batch",
        [{"platform": "csdn", "account": "x-superplay-future-intelligence", "project": "batch/targets/csdn"}],
        status_value="CHANGES_REQUESTED",
        reviewer="BatchReviewer",
        opinion="Need tighter lead",
        reviewed_at="2026-12-23T02:00:00Z",
        root=tmp_path,
    )
    st = copy_review.delivery_review_status(target_dir, root=tmp_path)
    assert not st["ok"]
    assert st["state"] == "CHANGES_REQUESTED"
    assert st["scope"] == "batch"

    # A still-newer local APPROVED overrides the older batch CHANGES_REQUESTED.
    copy_review.decide_delivery(
        target_dir,
        status_value="APPROVED",
        reviewer="LocalReviewer",
        opinion="Lead updated and re-checked",
        reviewed_at="2026-12-23T03:00:00Z",
    )
    st2 = copy_review.delivery_review_status(target_dir, root=tmp_path)
    assert st2["ok"] is True
    assert st2["scope"] == "delivery"


def test_graphic_operations_recognizes_x_batch_review_and_unified_fingerprint(tmp_path: Path) -> None:
    research_dir = tmp_path / "projects" / "_local" / "bx" / "research"
    target_dir = tmp_path / "projects" / "_local" / "bx" / "targets" / "x"
    _seed_research(research_dir, approve=True)
    (target_dir / "posts").mkdir(parents=True, exist_ok=True)
    (target_dir / "posts" / "20261224-x.json").write_text(json.dumps({
        "schema": "contentops.x-post/v1",
        "platform": "x",
        "content_id": "20261224-x",
        "account_slug": "x-superplay-future-intelligence",
        "post_copy": {"parts": ["Concise verified X post."]},
    }, ensure_ascii=False), encoding="utf-8")
    (target_dir / "deliveries" / "20261224-x").mkdir(parents=True, exist_ok=True)
    (target_dir / "deliveries" / "20261224-x" / "x-delivery-receipt.json").write_text(json.dumps({
        "schema": "contentops.x-deliver/v1",
        "platform": "x",
        "content_id": "20261224-x",
        "account_slug": "x-superplay-future-intelligence",
        "status": "AWAITING_MANUAL_PUBLISH",
        "executed": True,
        "verdict": "READY",
        "published": False,
    }), encoding="utf-8")
    copy_review.decide_batch(
        tmp_path / "projects" / "_local" / "bx",
        [{
            "platform": "x",
            "account": "x-superplay-future-intelligence",
            "project": "projects/_local/bx/targets/x",
            "content_id": "20261224-x",
        }],
        status_value="APPROVED",
        reviewer="Owner",
        opinion="X post approved in batch",
        reviewed_at="2026-12-23T02:00:00Z",
        root=tmp_path,
    )
    row = {
        "platform": "x",
        "account": "x-superplay-future-intelligence",
        "project": "projects/_local/bx/targets/x",
        "content_id": "20261224-x",
        "status": "READY_TO_BUILD",
    }
    wf = graphic_operations.target_workflow(
        tmp_path, row, "AWAITING_PUBLICATION_RECORD", {}, None,
        research_project="projects/_local/bx/research",
    )
    assert wf["stage"] == "RECONCILE_DELIVERY", wf
    assert not wf.get("handoff_source"), wf


def test_preview_mode_rejects_image_regeneration_across_all_deliverers(tmp_path: Path) -> None:
    import pytest
    import csdn_deliver
    import juejin_deliver
    import toutiao_deliver
    import zhihu_deliver

    cases = [
        (gzh_deliver, ["--project", str(tmp_path), "--regen-cover"]),
        (zhihu_deliver, ["--project", str(tmp_path), "--regen-cover"]),
        (csdn_deliver, ["--project", str(tmp_path), "--regen-images"]),
        (juejin_deliver, ["--project", str(tmp_path), "--regen-cover"]),
        (toutiao_deliver, ["--project", str(tmp_path), "--regen-cover"]),
        (weibo_deliver, ["pack", "--project", str(tmp_path), "--regen-cover"]),
        (weibo_deliver, ["publish", "--project", str(tmp_path), "--regen-cover"]),
        (x_deliver, ["--project", str(tmp_path), "--id", "x1", "--regen-image"]),
    ]
    for mod, argv in cases:
        with pytest.raises(SystemExit) as exc:
            mod.main(argv)
        assert exc.value.code == 2


def test_wechat_store_supersede_authorizes_one_time_retry(tmp_path: Path) -> None:
    import draft_attempts as cli
    from contentops.platforms import wechat_draft

    sha = "a" * 64
    marker = tmp_path / sha
    marker.mkdir()
    (marker / "attempt.json").write_text(json.dumps({"status": "reconciliation_required"}), encoding="utf-8")
    with patch.object(wechat_draft, "ATTEMPT_ROOT", tmp_path):
        rc = cli.main([
            "supersede", "--store", "wechat", "--attempt", sha,
            "--reviewer", "Owner", "--reason", "Verified no draft in WeChat MP", "--confirm-no-draft",
        ])
        assert rc == 0
        claimed = wechat_draft.claim_attempt(marker)
        assert claimed is not None
        # Second claim without another supersede must block.
        assert wechat_draft.claim_attempt(marker) is None


def test_shared_assets_project_configured_without_master_article_blocks(tmp_path: Path) -> None:
    batch = tmp_path / "projects" / "_local" / "b3"
    shared = batch / "shared-assets"
    (shared / "assets").mkdir(parents=True)
    target = batch / "targets" / "csdn"
    research = batch / "research"
    _seed_research(research, approve=True)
    _seed_target(target, "csdn", "../../research")
    (batch / "daily-manifest.json").write_text(json.dumps({
        "schema": "contentops.graphic-daily/v1",
        "shared_assets_project": "projects/_local/b3/shared-assets",
        "editorial": {"x-superplay-future-intelligence": {"research_project": "projects/_local/b3/research"}},
        "targets": [{"platform": "csdn", "account": "x-superplay-future-intelligence", "project": "projects/_local/b3/targets/csdn"}],
    }), encoding="utf-8")
    brief = json.loads((target / "brief.json").read_text(encoding="utf-8"))
    state = graphic_brief.upstream_review_state(target, brief, require=True, root=tmp_path)
    assert not state["ok"]
    assert "SHARED_MASTER_ARTICLE_MISSING" in state["blockers"]


def test_bundle_graphic_handoff_enforces_creator_grill_in_production_gates(tmp_path: Path) -> None:
    import production_gates

    project = tmp_path / "bundle-graphic"
    _seed_research(project, approve=True, grill=False)
    (project / "receipts").mkdir(parents=True, exist_ok=True)
    (project / "receipts" / "bundle-handoff-graphic_text.json").write_text(json.dumps({
        "schema": "contentops.bundle-handoff/v1",
        "content_format": "GRAPHIC_TEXT",
        "required_gates": ["creator_grill"],
        "creator_grill_required": True,
    }), encoding="utf-8")
    intent = {"account": "X超玩·未来智能", "account_slug": "x-superplay-future-intelligence"}
    report = production_gates.check_graphic(project, intent, root=ROOT)
    gates = {g["gate"]: g for g in report["gates"]}
    assert "creator_grill" in gates
    assert gates["creator_grill"]["ok"] is False

    # After creator grill confirmation, the creator_grill gate passes.
    grill_path = project / creator_grill.GRILL_FILE
    grill_path.write_text(
        "# Creator POV Grill\n\n"
        "## Q1 — stance\n- **问题**：哪条判断最反直觉？\n"
        "- **我的回答**：把边界写死在代码里，比把规则写在提示词里更靠谱。\n\n"
        "## Q2 — experience\n- **问题**：实际踩过什么坑？\n"
        "- **我的回答**：我们曾因缺少人工确认闸门，误发过半成品。\n\n"
        "## Q3 — tradeoff\n- **问题**：什么时候应该劝退？\n"
        "- **我的回答**：不可回滚的外部写操作，一律先劝退自动执行。\n",
        encoding="utf-8",
    )
    creator_grill.confirm_creator_grill(project, reviewer="Owner", opinion="Confirmed POV")
    report2 = production_gates.check_graphic(project, intent, root=ROOT)
    gates2 = {g["gate"]: g for g in report2["gates"]}
    assert gates2["creator_grill"]["ok"] is True


def test_wechat_draft_counts_visible_text_not_inline_css() -> None:
    from contentops.platforms import wechat_draft

    # 45k chars of inline CSS around ~6k visible chars must NOT trip 20k body limit.
    html_block = "".join(
        f'<p style="margin:12px 0;padding:0;line-height:1.75;color:#1e293b;font-size:15px;">第{i}段工程说明。</p>'
        for i in range(450)
    )
    assert len(html_block) > 20000
    shaped = wechat_draft.build_articles(
        {"title": "内联样式长度回归测试", "content": html_block, "digest": "测试摘要"},
        {"account": "X超玩·未来智能"},
        thumb_media_id="mid-test",
    )
    assert shaped["state"] == "READY_FOR_DRAFT", shaped["issues"]

    # Over 20,000 visible characters MUST still block.
    too_long = "<p>" + "字" * 20001 + "</p>"
    shaped_long = wechat_draft.build_articles(
        {"title": "超长纯文本测试", "content": too_long, "digest": "摘要"},
        {"account": "X超玩·未来智能"},
        thumb_media_id="mid-test",
    )
    assert shaped_long["state"] == "BLOCKED"
    assert any(i["code"] == "BODY_OVER_HARD_LIMIT" for i in shaped_long["issues"])


def test_body_image_bytes_invalidate_single_and_batch_copy_reviews(tmp_path):
    _seed_target(tmp_path / "projects" / "_local" / "b" / "targets" / "csdn", "csdn", "../../research")
    target = tmp_path / "projects" / "_local" / "b" / "targets" / "csdn"
    inline = target / "assets" / "fig1.png"
    article = target / "article.md"
    article.write_text(article.read_text(encoding="utf-8") + "\n![Only on page](assets/fig1.png)\n", encoding="utf-8")
    original = inline.read_bytes()
    batch = target.parents[1]
    scope = [{"platform": "csdn", "account": "x-superplay-future-intelligence",
              "project": target.relative_to(tmp_path).as_posix()}]
    kwargs = dict(status_value="APPROVED", reviewer="FixtureOwner", opinion="Fixture only",
                  reviewed_at="2026-12-23T01:00:00Z")
    copy_review.decide_batch(batch, scope, root=tmp_path, **kwargs)
    assert copy_review.delivery_review_status(target, root=tmp_path)["ok"]
    inline.write_bytes(original + b"changed")
    assert not copy_review.delivery_review_status(target, root=tmp_path)["ok"]
    inline.write_bytes(original)
    copy_review.decide_delivery(target, **{**kwargs, "reviewed_at": "2026-12-24T01:00:00Z"})
    assert copy_review.delivery_review_status(target, root=tmp_path)["ok"]
    inline.write_bytes(original + b"changed")
    assert not copy_review.delivery_review_status(target, root=tmp_path)["ok"]
