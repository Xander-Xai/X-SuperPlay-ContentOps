"""Regression tests for the unified 7-platform graphic gating & minimal-review fixes."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from workflow_fixtures import legacy_transport_unit_authority  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import copy_review as copy_review_cli  # noqa: E402
import csdn_deliver  # noqa: E402
import graphic_operations  # noqa: E402
import gzh_deliver  # noqa: E402
import juejin_deliver  # noqa: E402
import toutiao_deliver  # noqa: E402
import weibo_deliver  # noqa: E402
import x_deliver  # noqa: E402
import x_post  # noqa: E402
import zhihu_deliver  # noqa: E402
from contentops.platforms import csdn_delivery, delivery_runner, graphic_brief, weibo_draft  # noqa: E402
from contentops.workflow import copy_review, creator_grill, preresearch  # noqa: E402


def _make_png(
    path: Path,
    size: tuple[int, int] = (1600, 900),
    color: tuple[int, int, int] = (15, 17, 23),
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, format="PNG")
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
    receipt = json.loads((wb_dir / "receipts" / "weibo-delivery-receipt-preview.json").read_text(encoding="utf-8"))
    assert isinstance(receipt.get("gate"), dict)
    assert receipt["gate"]["outcome"] == "DRAFT_ONLY"
    assert receipt["upstream_gate"] == "APPROVED"


@legacy_transport_unit_authority("wechat_article")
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
        dry_receipt = json.loads((proj / "gzh-delivery-receipt-preview.json").read_text(encoding="utf-8"))
        assert dry_receipt["status"] == "PREVIEW_ONLY"
        assert dry_receipt["validator_status"] == "MISSING"
        assert dry_receipt["execute_allowed"] is False
        assert "HTML_VALIDATOR_MISSING" in dry_receipt["warnings"]
        assert (proj / "preview.html").is_file()
        assert "HTML_VALIDATOR_MISSING" in (proj / "preview.html").read_text(encoding="utf-8")

        rc_exec = gzh_deliver.main(["--project", str(proj), "--execute"])
        assert rc_exec == 2
        exec_receipt = json.loads((proj / "gzh-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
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
    disk = json.loads((proj / "deliveries" / "20261223-x" / "x-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
    assert str(proj.resolve()) not in json.dumps(disk, ensure_ascii=False)
    assert disk["preview_html"].startswith("project://")


def test_copy_review_cli_accepts_nested_delivery_path() -> None:
    with patch.object(copy_review_cli, "ROOT", ROOT):
        # Verify nested validation rule allows projects/_local/<a>/targets/<b>
        sample = ROOT / "projects" / "_local" / "gaobao-lc-lg-da-20261223" / "targets" / "csdn"
        if sample.is_dir():
            resolved = copy_review_cli._project_path(str(sample), allow_nested_local=True)
            assert resolved == sample.resolve()


def test_graphic_operations_requires_verified_delivery_after_batch_review(tmp_path: Path) -> None:
    research_dir = tmp_path / "projects" / "_local" / "b1" / "research"
    target_dir = tmp_path / "projects" / "_local" / "b1" / "targets" / "csdn"
    _seed_research(research_dir, approve=True)
    _seed_target(target_dir, "csdn", "../../research")
    (target_dir / "csdn-delivery-receipt-preview.json").write_text(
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
    assert wf["stage"] == "AWAITING_DELIVERY", wf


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
    # Explicit historical fixture, not a current visual-evidence approval.
    manifest["required_gates"] = ["creator_grill"]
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
    version = copy_review.delivery_review_status(target_dir, root=tmp_path)
    receipt_path = target_dir / "deliveries" / "20261224-x" / "x-delivery-receipt.json"
    package = target_dir / "receipts" / "x-package-20261224-x.json"
    package.parent.mkdir(exist_ok=True)
    package.write_text(json.dumps({
        "content_id": row["content_id"], "account_slug": row["account"],
        "status": "AWAITING_MANUAL_PUBLISH", "verdict": "READY",
    }), encoding="utf-8")
    receipt = {
        "schema": "contentops.x-deliver/v1", "platform": "x", "content_id": row["content_id"],
        "account_slug": row["account"], "status": "READY", "executed": True, "verdict": "READY",
        "published": False, "publish_authorized": False, "package_receipt": "project://receipts/x-package-20261224-x.json",
        "reviewed_semantic_sha256": version["semantic_sha256"],
    }
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    wf = graphic_operations.target_workflow(
        tmp_path, row, "AWAITING_PUBLICATION_RECORD", {}, None,
        research_project="projects/_local/bx/research",
    )
    assert wf["stage"] == "CONFIRM_HANDOFF_VERSION", wf
    assert wf["copy_sha256"] == version["copy_sha256"], wf
    row["handoff_review"] = {**wf, "reviewer": "FixtureReviewer"}
    wf = graphic_operations.target_workflow(
        tmp_path, row, "AWAITING_PUBLICATION_RECORD", {}, None,
        research_project="projects/_local/bx/research",
    )
    assert wf["stage"] == "AWAITING_MANUAL_PUBLICATION", wf
    assert wf["handoff_source"] == "HANDOFF_REVIEW", wf
    receipt["reviewed_semantic_sha256"] = "a" * 64
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    wf = graphic_operations.target_workflow(
        tmp_path, row, "AWAITING_PUBLICATION_RECORD", {}, None,
        research_project="projects/_local/bx/research",
    )
    assert wf == {"stage": "RECONCILE_DELIVERY", "reasons": ["DELIVERY_COPY_VERSION_MISMATCH"]}



def test_graphic_operations_reconciles_unbound_visual_receipt(tmp_path: Path) -> None:
    import shutil
    from test_graphic_visual_evidence import raster, signed_asset

    shutil.copytree(ROOT / "config" / "accounts", tmp_path / "config" / "accounts")
    research_dir = tmp_path / "projects" / "_local" / "b1" / "research"
    target_dir = tmp_path / "projects" / "_local" / "b1" / "targets" / "csdn"
    r_info = _seed_research(research_dir, approve=True)
    target_dir.mkdir(parents=True)
    cover = raster(target_dir, "cover-16x9.png", "navy")
    diagram = raster(target_dir, "logic.png", "teal")
    doc = {
        "schema": graphic_brief.DELIVERY_BRIEF_SCHEMA,
        "platform": "csdn",
        "account_slug": "x-superplay-future-intelligence",
        "content_id": "20261223-csdn",
        "title": "三层 Agent 工具调用失败后如何恢复",
        "digest": "离线恢复机制示例，非真实发布。",
        "category": "人工智能",
        "tags": ["Agent"],
        "article_path": "article.md",
        "visual_evidence_required": True,
        "cover": "assets/cover-16x9.png",
        "images": [],
        "creator_grill_required": True,
        "upstream_review_required": True,
        "upstream": {"source_project": "../../research"},
    }
    doc["cover_evidence"] = signed_asset(
        target_dir, cover, role="cover", origin="deterministic_raster",
        alt="Recovery mechanism", synthetic=True,
    )
    asset = signed_asset(
        target_dir, diagram, role="diagram", origin="deterministic_raster",
        alt="Flow of retry", synthetic=True,
    )
    asset["placement_anchor"] = "The confirmed result is independent from the next retry."
    doc["images"] = [asset]
    (target_dir / "article.md").write_text(
        "The confirmed result is independent from the next retry.\n\n"
        "![Flow of retry](assets/logic.png)\n",
        encoding="utf-8",
    )
    (target_dir / "brief.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    graphic_brief.record_writing_context(target_dir, doc["account_slug"], "csdn", root=tmp_path)
    copy_review.decide_delivery(
        target_dir,
        status_value="APPROVED",
        reviewer="FixtureReviewer",
        opinion="Verified visual fixture",
        reviewed_at="2026-12-26T00:05:00Z",
        brief=doc,
        research_sha256=r_info["artifacts_sha256"],
    )
    row = {
        "platform": "csdn",
        "account": "x-superplay-future-intelligence",
        "project": "projects/_local/b1/targets/csdn",
        "content_id": "20261223-csdn",
        "status": "READY_TO_BUILD",
    }
    # A local receipt without a reviewed rendition binding is not handoff authority.
    (target_dir / "csdn-delivery-receipt.json").write_text(
        json.dumps({
            "schema": "contentops.csdn-deliver/v1",
            "platform": "csdn",
            "account_slug": doc["account_slug"],
            "content_id": doc["content_id"],
            "status": "DRY_RUN_READY",
            "published": False,
        }),
        encoding="utf-8",
    )
    wf = graphic_operations.target_workflow(
        tmp_path, row, "AWAITING_PUBLICATION_RECORD", {}, None,
        research_project="projects/_local/b1/research",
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


def _make_approved_generated_png(
    path: Path,
    *,
    approve_review: bool = True,
    color: tuple[int, int, int] = (15, 17, 23),
) -> str:
    import hashlib
    from contentops.graphic import image_router

    _make_png(path, (1600, 900), color)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    sidecar = path.with_suffix(path.suffix + ".receipt.json")
    sidecar.write_text(
        json.dumps(
            {
                "schema": image_router.RECEIPT_SCHEMA,
                "ok": True,
                "sha256": digest,
                "provider_used": "html",
                "strategy_id": "editorial-swiss-v1",
                "asset_kind": "diagram",
                "requested_order": ["codex", "minimax", "html"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    if approve_review:
        rev_path = path.with_suffix(path.suffix + f".review-{digest}.json")
        rev_path.write_text(
            json.dumps(
                {
                    "schema": image_router.VISUAL_REVIEW_SCHEMA,
                    "status": "APPROVED",
                    "image_sha256": digest,
                    "reviewer": "FixtureReviewer",
                    "opinion": "Visual review passed",
                    "reviewed_at": "2026-12-26T00:00:00Z",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return digest


def _seed_full_preflight_fixture(base_dir: Path, *, approve_images: bool = True):
    """Build a short-path repo-local fixture safe under Windows 260-char MAX_PATH."""
    import shutil
    import tempfile
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        # Pytest's tmp_path plus `.review-<sha256>.json` can exceed Windows MAX_PATH
        # when %TEMP% is nested; use a short temp root and clean it up automatically.
        with tempfile.TemporaryDirectory(prefix="pf_") as td:
            repo = Path(td) / "r"
            shutil.copytree(ROOT / "config" / "accounts", repo / "config" / "accounts")
            batch = repo / "projects" / "_local" / "b"
            research = batch / "research"
            target = batch / "targets" / "csdn"

            r_info = _seed_research(research, approve=True, grill=True)
            (batch / "shared").mkdir(parents=True, exist_ok=True)
            (batch / "shared" / "master-article.md").write_text(
                "# 三层 Agent 架构工程拆解\n\n参考来源：https://example.com/docs/agent-layers\n",
                encoding="utf-8",
            )

            target.mkdir(parents=True, exist_ok=True)
            _make_approved_generated_png(target / "assets" / "cover-16x9.png", approve_review=approve_images)
            _make_approved_generated_png(target / "assets" / "fig1.png", approve_review=approve_images)

            brief = graphic_brief.build_delivery_brief(
                platform="csdn",
                account_slug="x-superplay-future-intelligence",
                topic="Three-layer Agent architecture",
                pillar="AI 工程拆解",
                title="三层 Agent 架构工程拆解",
                digest="从底层运行时到治理层再到隔离 Harness 的分工。",
                root=repo,
                extra={
                    "category": "人工智能",
                    "tags": ["Agent", "LangGraph"],
                    "cover": "assets/cover-16x9.png",
                    "images": [{"path": "assets/fig1.png", "alt": "三层架构图"}],
                    "upstream": {
                        "source_project": "projects/_local/b/research",
                        "source_project_ref_schema": "repo-relative/v1",
                        "research_artifacts_sha256": r_info["artifacts_sha256"],
                    },
                },
            )
            (target / "brief.json").write_text(
                json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            body = (
                "# 三层 Agent 架构工程拆解\n\n"
                "## 一、底层运行时\n\n"
                + ("显式状态图把控制流和安全拦截固定下来，降低无谓的模型调用并保留审计回执。\n\n" * 16)
                + "![三层架构图](assets/fig1.png)\n\n"
                "## 二、治理与隔离层\n\n"
                + ("通过统一中间件纳管配额，并把高风险工具隔离在最小权限沙箱中确保可恢复。\n\n" * 16)
                + "```python\nstate = 'ok'\n```\n\n"
                + "参考来源：https://example.com/docs/agent-layers\n"
            )
            (target / "article.md").write_text(body, encoding="utf-8")
            graphic_brief.record_writing_context(
                target, "x-superplay-future-intelligence", "csdn", root=repo
            )
            manifest = {
                "schema": "contentops.graphic-daily/v1",
                "required_gates": ["creator_grill", "writing_context"],
                "editorial": {
                    "x-superplay-future-intelligence": {
                        "research_project": "projects/_local/b/research",
                    }
                },
                "targets": [
                    {
                        "platform": "csdn",
                        "account": "x-superplay-future-intelligence",
                        "project": "projects/_local/b/targets/csdn",
                    }
                ],
            }
            (batch / "daily-manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            copy_review.decide_batch(
                batch,
                manifest["targets"],
                status_value="APPROVED",
                reviewer="FixtureReviewer",
                opinion="Verified batch copy",
                reviewed_at="2026-12-26T00:05:00Z",
                research_sha256=r_info["artifacts_sha256"],
                root=repo,
            )
            yield repo, batch, research, target, brief

    return _ctx()


def test_single_pass_evaluate_preflight_and_pure_sanitize_receipt(tmp_path: Path) -> None:
    from collections import Counter
    from contentops.graphic import image_router
    from contentops.platforms import graphic_preflight

    with _seed_full_preflight_fixture(tmp_path) as (repo, _batch, _research, target, brief):
        read_text_counts: Counter[str] = Counter()
        read_bytes_counts: Counter[str] = Counter()
        img_sha_calls: list[Path] = []
        orig_read_text = Path.read_text
        orig_read_bytes = Path.read_bytes
        orig_img_sha = image_router._sha256

        def spy_read_text(self, *args, **kwargs):
            read_text_counts[self.name] += 1
            return orig_read_text(self, *args, **kwargs)

        def spy_read_bytes(self, *args, **kwargs):
            read_bytes_counts[self.name] += 1
            return orig_read_bytes(self, *args, **kwargs)

        def spy_img_sha(p):
            img_sha_calls.append(Path(p))
            return orig_img_sha(p)

        with (
            patch.object(Path, "read_text", spy_read_text),
            patch.object(Path, "read_bytes", spy_read_bytes),
            patch.object(image_router, "_sha256", spy_img_sha),
        ):
            report = graphic_preflight.evaluate_preflight(
                target, "csdn", brief, require_upstream=True, root=repo
            )

        assert report.ok is True, report.blockers
        assert report.validation.ok is True, report.validation.blockers
        assert report.upstream["ok"] is True, report.upstream["blockers"]
        assert report.image_evidence["status"] == "APPROVED"
        assert len(report.image_evidence["images"]) == 2
        assert report.writing_context["status"] == "READY"
        assert report.reference_link_parity["state"] == "CHECKED"
        assert report.reference_link_parity["ok"] is True

        # Single-pass I/O guarantees
        assert read_text_counts["article.md"] == 1, read_text_counts
        assert read_text_counts["article.md"] + read_bytes_counts["article.md"] <= 2
        assert len(img_sha_calls) == 2, f"Expected 1 SHA-256 per generated image, got {len(img_sha_calls)}"
        assert read_text_counts["daily-manifest.json"] + read_bytes_counts["daily-manifest.json"] == 1
        assert read_text_counts["master-article.md"] + read_bytes_counts["master-article.md"] == 1
        assert read_text_counts["creator-grill.md"] + read_bytes_counts["creator-grill.md"] == 1
        for _label, rel in preresearch.ARTIFACTS:
            name = rel.name
            assert read_bytes_counts[name] == 1 and read_text_counts[name] == 0, (
                name, read_bytes_counts[name], read_text_counts[name]
            )

        # sanitize_receipt with preflight performs ZERO disk reads and populates all gate fields
        read_text_counts.clear()
        read_bytes_counts.clear()
        img_sha_calls.clear()
        raw_receipt = {
            "schema": "contentops.csdn-deliver/v1",
            "platform": "csdn",
            "status": "DRY_RUN_READY",
            "article": str(target / "article.md"),
            "repo_ref": str(repo / "config" / "accounts"),
        }
        with (
            patch.object(Path, "read_text", spy_read_text),
            patch.object(Path, "read_bytes", spy_read_bytes),
            patch.object(image_router, "_sha256", spy_img_sha),
        ):
            clean_pf = graphic_brief.sanitize_receipt(raw_receipt, target, root=repo, preflight=report)
            clean_pure = graphic_brief.sanitize_receipt(raw_receipt, target, root=repo, pure=True)
            clean_precomputed = graphic_brief.sanitize_receipt(clean_pf, target, root=repo)

        assert sum(read_text_counts.values()) == 0, read_text_counts
        assert sum(read_bytes_counts.values()) == 0, read_bytes_counts
        assert len(img_sha_calls) == 0
        assert clean_pf["image_review_gate"] == "APPROVED"
        assert len(clean_pf["image_evidence"]) == 2
        assert clean_pf["writing_context_gate"] == "READY"
        assert clean_pf["writing_context_sha256"] == report.writing_context["context_sha256"]
        assert clean_pf["article"] == "project://article.md"
        assert clean_pf["repo_ref"] == "repo://config/accounts"
        assert clean_pure["article"] == "project://article.md"
        assert "image_review_gate" not in clean_pure
        assert clean_precomputed["writing_context_gate"] == "READY"

        # Backward compatibility: legacy call without precomputed fields still populates them
        legacy_clean = graphic_brief.sanitize_receipt(raw_receipt, target, root=repo)
        assert legacy_clean["image_review_gate"] == "APPROVED"
        assert legacy_clean["writing_context_gate"] == "READY"
        assert legacy_clean["writing_context_sha256"] == report.writing_context["context_sha256"]


def test_sanitize_receipt_resolves_root_prefixes_once_per_receipt(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    target = repo / "projects" / "demo"
    target.mkdir(parents=True)
    fixture = {f"field_{i}": f"plain string value {i}" for i in range(40)}
    fixture_small = {"field_0": "plain string value 0"}
    resolve_calls: list[str] = []
    orig_resolve = Path.resolve

    def spy_resolve(self, *args, **kwargs):
        resolve_calls.append(str(self))
        return orig_resolve(self, *args, **kwargs)

    with patch.object(Path, "resolve", spy_resolve):
        assert graphic_brief.sanitize_receipt(
            fixture, target, root=repo, pure=True
        ) == fixture
    many = len(resolve_calls)
    resolve_calls.clear()
    with patch.object(Path, "resolve", spy_resolve):
        assert graphic_brief.sanitize_receipt(
            fixture_small, target, root=repo, pure=True
        ) == fixture_small
    one = len(resolve_calls)

    assert many == one, (
        f"sanitize_receipt resolve count scales with string count: "
        f"1 string={one}, 40 strings={many}"
    )
    assert many <= 4, (
        f"expected at most one resolve per root, got {many}: {resolve_calls}"
    )


def test_build_delivery_brief_reads_writing_context_files_once(tmp_path: Path) -> None:
    import shutil
    from collections import Counter

    repo = tmp_path / "repo"
    shutil.copytree(ROOT / "config" / "accounts", repo / "config" / "accounts")

    reads_by_path: Counter[Path] = Counter()
    orig_read_text = Path.read_text
    orig_read_bytes = Path.read_bytes
    orig_wcp = graphic_brief.writing_context_payload
    wcp_calls = 0

    def spy_read_text(self, *args, **kwargs):
        reads_by_path[self.resolve()] += 1
        return orig_read_text(self, *args, **kwargs)

    def spy_read_bytes(self, *args, **kwargs):
        reads_by_path[self.resolve()] += 1
        return orig_read_bytes(self, *args, **kwargs)

    def spy_wcp(*args, **kwargs):
        nonlocal wcp_calls
        wcp_calls += 1
        return orig_wcp(*args, **kwargs)

    with (
        patch.object(Path, "read_text", spy_read_text),
        patch.object(Path, "read_bytes", spy_read_bytes),
        patch.object(graphic_brief, "writing_context_payload", spy_wcp),
    ):
        brief = graphic_brief.build_delivery_brief(
            platform="csdn",
            account_slug="x-superplay-future-intelligence",
            topic="Single-pass brief build",
            pillar="AI 工程拆解",
            root=repo,
        )

    assert wcp_calls == 1, f"Expected writing_context_payload called once, got {wcp_calls}"
    dupes = {str(p): c for p, c in reads_by_path.items() if c > 1}
    assert not dupes, f"Config/style files were read more than once: {dupes}"
    expected_sha = graphic_brief.writing_context_payload(
        "x-superplay-future-intelligence", "csdn", root=repo
    )["context_sha256"]
    assert brief["writing_context_sha256"] == expected_sha


def test_preresearch_check_single_read_and_historical_fingerprint_parity(tmp_path: Path) -> None:
    import hashlib
    from collections import Counter

    proj = tmp_path / "research-proj"
    _seed_research(proj, approve=True, grill=False)

    # Independent historical framing verification: label\0 + raw_bytes + \0
    h = hashlib.sha256()
    for label, rel in preresearch.ARTIFACTS:
        h.update(label.encode("utf-8") + b"\0")
        h.update((proj / rel).read_bytes())
        h.update(b"\0")
    historical_sha = h.hexdigest()

    read_text_counts: Counter[str] = Counter()
    read_bytes_counts: Counter[str] = Counter()
    orig_read_text = Path.read_text
    orig_read_bytes = Path.read_bytes

    def spy_read_text(self, *args, **kwargs):
        read_text_counts[self.name] += 1
        return orig_read_text(self, *args, **kwargs)

    def spy_read_bytes(self, *args, **kwargs):
        read_bytes_counts[self.name] += 1
        return orig_read_bytes(self, *args, **kwargs)

    with (
        patch.object(Path, "read_text", spy_read_text),
        patch.object(Path, "read_bytes", spy_read_bytes),
    ):
        report = preresearch.check(proj)

    assert report["ok"] is True, report
    assert report["artifacts_sha256"] == historical_sha
    assert preresearch.fingerprint(proj) == historical_sha
    for _label, rel in preresearch.ARTIFACTS:
        assert read_bytes_counts[rel.name] == 1, (rel.name, read_bytes_counts)
        assert read_text_counts[rel.name] == 0, (rel.name, read_text_counts)
    assert read_text_counts["brief.json"] + read_bytes_counts["brief.json"] == 1


def test_creator_grill_single_read_and_reuses_research_sha(tmp_path: Path) -> None:
    from collections import Counter

    proj = tmp_path / "grill-proj"
    r_info = _seed_research(proj, approve=True, grill=True)
    sha = r_info["artifacts_sha256"]

    read_text_counts: Counter[str] = Counter()
    read_bytes_counts: Counter[str] = Counter()
    orig_read_text = Path.read_text
    orig_read_bytes = Path.read_bytes

    def spy_read_text(self, *args, **kwargs):
        read_text_counts[self.name] += 1
        return orig_read_text(self, *args, **kwargs)

    def spy_read_bytes(self, *args, **kwargs):
        read_bytes_counts[self.name] += 1
        return orig_read_bytes(self, *args, **kwargs)

    # Without precomputed sha: must NOT call full preresearch.check(), reads creator-grill.md once as bytes
    with (
        patch.object(preresearch, "check", side_effect=AssertionError("full preresearch.check must not run")),
        patch.object(Path, "read_text", spy_read_text),
        patch.object(Path, "read_bytes", spy_read_bytes),
    ):
        rep1 = creator_grill.check_creator_grill(proj, research_project=proj)

    assert rep1["ok"] is True and rep1["status"] == "CONFIRMED", rep1
    assert read_bytes_counts["creator-grill.md"] == 1
    assert read_text_counts["creator-grill.md"] == 0

    # With precomputed research_sha256: zero reads of 00_preresearch artifacts
    read_text_counts.clear()
    read_bytes_counts.clear()
    with (
        patch.object(preresearch, "check", side_effect=AssertionError("full preresearch.check must not run")),
        patch.object(preresearch, "fingerprint", side_effect=AssertionError("fingerprint must not run when sha given")),
        patch.object(Path, "read_text", spy_read_text),
        patch.object(Path, "read_bytes", spy_read_bytes),
    ):
        rep2 = creator_grill.check_creator_grill(proj, research_project=proj, research_sha256=sha)
        stale_rep = creator_grill.check_creator_grill(proj, research_project=proj, research_sha256="0" * 64)

    assert rep2["ok"] is True and rep2["status"] == "CONFIRMED"
    assert read_bytes_counts["creator-grill.md"] == 2  # once per call
    assert read_text_counts["creator-grill.md"] == 0
    assert stale_rep["ok"] is False and stale_rep["status"] == "STALE"
    assert any("RESEARCH_STALE" in b for b in stale_rep["blockers"])


def test_evaluate_preflight_enforces_all_fail_closed_gates(tmp_path: Path) -> None:
    from contentops.platforms import graphic_preflight

    # 1. IMAGE_VISUAL_REVIEW_REQUIRED
    with _seed_full_preflight_fixture(tmp_path / "case_img", approve_images=False) as (
        repo1, _b1, _r1, target1, brief1
    ):
        rep_img = graphic_preflight.evaluate_preflight(
            target1, "csdn", brief1, require_upstream=True, root=repo1
        )
        assert not rep_img.ok
        assert any(b.startswith("IMAGE_VISUAL_REVIEW_REQUIRED:") for b in rep_img.blockers), rep_img.blockers

    # 2. REFERENCE_LINKS_MISSING
    with _seed_full_preflight_fixture(tmp_path / "case_links") as (
        repo2, _b2, _r2, target2, brief2
    ):
        (target2 / "article.md").write_text(
            (target2 / "article.md").read_text(encoding="utf-8").replace(
                "https://example.com/docs/agent-layers", "removed-url"
            ),
            encoding="utf-8",
        )
        rep_links = graphic_preflight.evaluate_preflight(
            target2, "csdn", brief2, require_upstream=True, root=repo2
        )
        assert not rep_links.ok
        assert any(b.startswith("REFERENCE_LINKS_MISSING:") for b in rep_links.blockers), rep_links.blockers
        assert "COPY_REVIEW_STALE" in rep_links.blockers, rep_links.blockers

    # 3. PRECOPY_RESEARCH_STALE
    with _seed_full_preflight_fixture(tmp_path / "case_res") as (
        repo3, _b3, research3, target3, brief3
    ):
        outline = research3 / "00_preresearch" / "outline.md"
        outline.write_text(outline.read_text(encoding="utf-8") + "\n- Tampered line\n", encoding="utf-8")
        rep_res = graphic_preflight.evaluate_preflight(
            target3, "csdn", brief3, require_upstream=True, root=repo3
        )
        assert not rep_res.ok
        assert "PRECOPY_RESEARCH_STALE" in rep_res.blockers, rep_res.blockers

    # 4. CREATOR_GRILL_REQUIRED (STALE when creator-grill.md tampered)
    with _seed_full_preflight_fixture(tmp_path / "case_grill") as (
        repo4, _b4, research4, target4, brief4
    ):
        grill_md = research4 / creator_grill.GRILL_FILE
        grill_md.write_text(grill_md.read_text(encoding="utf-8") + "\n补充篡改句。\n", encoding="utf-8")
        rep_grill = graphic_preflight.evaluate_preflight(
            target4, "csdn", brief4, require_upstream=True, root=repo4
        )
        assert not rep_grill.ok
        assert "CREATOR_GRILL_REQUIRED:STALE" in rep_grill.blockers, rep_grill.blockers


def test_delivery_runner_preflight_gate_attempt_and_receipt_separation(tmp_path: Path) -> None:
    from collections import Counter
    from contentops.platforms import delivery_runner, draft_attempts

    with _seed_full_preflight_fixture(tmp_path) as (repo, _batch, _research, target, brief):
        outcome = delivery_runner.run_preflight(
            target, "csdn", require_upstream=True, root=repo,
        )
        assert outcome.ok is True, outcome
        assert outcome.report is not None and outcome.report.ok is True
        assert outcome.account_slug == "x-superplay-future-intelligence"
        assert outcome.upstream_gate == "APPROVED"

        allowed_gate = delivery_runner.authorize_delivery(
            "csdn", blockers=[], publish_authorized_claim=False,
        )
        assert allowed_gate.allowed is True
        refused_gate = delivery_runner.authorize_delivery(
            "csdn", blockers=[], publish_authorized_claim=True,
        )
        assert refused_gate.allowed is False

        # Non-regen image check reuses preflight report with zero disk reads
        read_bytes_counts: Counter[str] = Counter()
        read_text_counts: Counter[str] = Counter()
        orig_read_bytes = Path.read_bytes
        orig_read_text = Path.read_text

        def spy_read_bytes(self, *args, **kwargs):
            read_bytes_counts[self.name] += 1
            return orig_read_bytes(self, *args, **kwargs)

        def spy_read_text(self, *args, **kwargs):
            read_text_counts[self.name] += 1
            return orig_read_text(self, *args, **kwargs)

        with (
            patch.object(Path, "read_bytes", spy_read_bytes),
            patch.object(Path, "read_text", spy_read_text),
        ):
            img_cached = delivery_runner.check_regen_image_review(
                target, brief, regenerated=False, preflight=outcome.report, root=repo,
            )
            fail_res = delivery_runner.write_failure_receipt(
                "csdn",
                target,
                schema="contentops.csdn-deliver/v1",
                stage="hard_gate",
                reason="TEST_BLOCK",
                extra={"raw_path": str(target / "article.md")},
                account_slug=outcome.account_slug,
                gate=refused_gate.to_dict(),
                upstream_gate=outcome.upstream_gate,
                preflight=outcome.report,
                root=repo,
                emit=False,
            )
            dry_res = delivery_runner.write_success_receipt(
                "csdn",
                target,
                schema="contentops.csdn-deliver/v1",
                status="DRY_RUN_READY",
                account_slug=outcome.account_slug,
                gate=allowed_gate.to_dict(),
                upstream_gate=outcome.upstream_gate,
                preflight=outcome.report,
                root=repo,
                emit=False,
            )
            verified_res = delivery_runner.write_success_receipt(
                "csdn",
                target,
                schema="contentops.csdn-deliver/v1",
                status="DRAFT_VERIFIED",
                extra={"readback": {"ok": True}},
                account_slug=outcome.account_slug,
                gate=allowed_gate.to_dict(),
                upstream_gate=outcome.upstream_gate,
                preflight=outcome.report,
                root=repo,
                emit=False,
            )

        assert img_cached["ok"] is True and img_cached["status"] == "APPROVED"
        assert sum(read_bytes_counts.values()) == 0, read_bytes_counts
        assert sum(read_text_counts.values()) == 0, read_text_counts

        assert fail_res.returncode == 2 and fail_res.ok is False
        assert fail_res.receipt_path == target / "csdn-delivery-receipt-attempt.json"
        assert fail_res.receipt_path.is_file()
        assert fail_res.receipt["status"] == "BLOCKED"
        assert fail_res.receipt["failed_stage"] == "hard_gate"
        assert fail_res.receipt["raw_path"] == "project://article.md"
        assert fail_res.receipt["image_review_gate"] == "APPROVED"
        assert fail_res.receipt["writing_context_gate"] == "READY"

        assert dry_res.returncode == 0 and dry_res.ok is True
        assert dry_res.receipt_path == target / "csdn-delivery-receipt-preview.json"
        assert dry_res.receipt_path.is_file()

        assert verified_res.returncode == 0 and verified_res.ok is True
        assert verified_res.receipt_path == target / "csdn-delivery-receipt.json"
        assert verified_res.receipt_path.is_file()

        # Regenerated image check re-reads from disk
        img_regen = delivery_runner.check_regen_image_review(
            target, brief, regenerated=True, preflight=outcome.report, root=repo,
        )
        assert img_regen["ok"] is True and img_regen["status"] == "APPROVED"

        # draft_attempts precheck helper
        attempt_store = tmp_path / "attempts"
        article_path = target / "article.md"
        cover_path = target / "assets" / "cover-16x9.png"
        with patch.object(draft_attempts, "ATTEMPT_ROOT", attempt_store):
            assert delivery_runner.check_existing_attempt(
                platform="csdn",
                account=outcome.account_slug,
                title=brief["title"],
                cover=cover_path,
                article=article_path,
            ) is None
            # The production wrapper requires the formal batch scope; this
            # unit double isolates the attempt reservation itself.
            with legacy_transport_unit_authority("csdn"):
                draft_attempts.submit_platform_draft_once(
                    platform="csdn",
                    account=outcome.account_slug,
                    article=article_path,
                    title=brief["title"],
                    cover=cover_path,
                    assets=[],
                    send=lambda: {"returncode": 0, "stdout": "ok"},
                )
            prior = delivery_runner.check_existing_attempt(
                platform="csdn",
                account=outcome.account_slug,
                title=brief["title"],
                cover=cover_path,
                article=article_path,
            )
            assert isinstance(prior, dict) and "attempt_id" in prior


def _seed_gzh_fixture(
    *,
    approve_images: bool = True,
    platform: str = "wechat_article",
    cover_name: str = "cover-235.png",
    extra: dict | None = None,
):
    import shutil
    import tempfile
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        with tempfile.TemporaryDirectory(prefix="gzh_") as td:
            repo = Path(td) / "r"
            shutil.copytree(ROOT / "config" / "accounts", repo / "config" / "accounts")
            batch = repo / "projects" / "_local" / "g"
            research = batch / "research"
            target = batch / "targets" / (platform if platform != "wechat_article" else "gzh")
            r_info = _seed_research(research, approve=True, grill=True)
            (batch / "shared").mkdir(parents=True, exist_ok=True)
            (batch / "shared" / "master-article.md").write_text(
                "# 三层 Agent 架构工程拆解\n\n参考来源：https://example.com/docs/agent-layers\n",
                encoding="utf-8",
            )
            target.mkdir(parents=True, exist_ok=True)
            _make_approved_generated_png(
                target / "assets" / cover_name, approve_review=approve_images
            )
            _make_approved_generated_png(
                target / "assets" / "fig1.png", approve_review=approve_images
            )
            build_extra = {
                "category": "人工智能",
                "tags": ["Agent", "LangGraph"],
                "cover": f"assets/{cover_name}",
                "images": [{"path": "assets/fig1.png", "alt": "三层架构图"}],
                "upstream": {
                    "source_project": "../../research",
                    "source_project_ref_schema": "repo-relative/v1",
                    "research_artifacts_sha256": r_info["artifacts_sha256"],
                },
            }
            if extra:
                build_extra.update(extra)
            brief = graphic_brief.build_delivery_brief(
                platform=platform,
                account_slug="x-superplay-future-intelligence",
                topic="Three-layer Agent architecture",
                pillar="AI 工程拆解",
                title="三层 Agent 架构工程拆解",
                digest="从底层运行时到治理层再到隔离 Harness 的分工。",
                root=repo,
                extra=build_extra,
            )
            (target / "brief.json").write_text(
                json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            body = (
                "# 三层 Agent 架构工程拆解\n\n"
                "## 一、底层运行时\n\n"
                + ("显式状态图把控制流和安全拦截固定下来，降低无谓的模型调用并保留审计回执。\n\n" * 16)
                + "![三层架构图](assets/fig1.png)\n\n"
                "## 二、治理与隔离层\n\n"
                + ("通过统一中间件纳管配额，并把高风险工具隔离在最小权限沙箱中确保可恢复。\n\n" * 16)
                + "```python\nstate = 'ok'\n```\n\n"
                + "参考来源：https://example.com/docs/agent-layers\n"
            )
            (target / "article.md").write_text(body, encoding="utf-8")
            graphic_brief.record_writing_context(
                target, "x-superplay-future-intelligence", platform, root=repo
            )
            copy_review.decide_delivery(
                target,
                status_value="APPROVED",
                reviewer="FixtureReviewer",
                opinion="Verified fixture copy",
                reviewed_at="2026-12-26T00:05:00Z",
                brief=brief,
                research_sha256=r_info["artifacts_sha256"],
            )
            yield repo, batch, research, target, brief

    return _ctx()


def test_gzh_regen_cover_revalidates_upstream_approval_after_asset_mutation() -> None:
    with _seed_gzh_fixture() as (_repo, _batch, _research, target, _brief):
        def _fake_regen_cover(_platform: str, *, cover_path: Path, **_kwargs) -> dict:
            _make_approved_generated_png(
                Path(cover_path), approve_review=True, color=(200, 10, 10)
            )
            return {"ok": True}

        def _never_run(*_args, **_kwargs):
            raise AssertionError("validator/probe/publish must not run after stale approval")

        validator = target / "validate.py"
        validator.write_text("raise SystemExit(0)\n", encoding="utf-8")
        with patch.object(gzh_deliver.image_router, "ensure_cover", _fake_regen_cover), \
             patch.object(gzh_deliver, "VALIDATOR", validator), \
             patch.object(gzh_deliver, "_run_py", _never_run):
            # Direct CLI execute is refused at the formal boundary; the
            # internal runtime still revalidates an approved asset change.
            rc = gzh_deliver._deliver(
                project_dir=target,
                require_upstream_review=True,
                execute=True,
                regen_cover=True,
                emit=False,
            ).returncode

        assert rc == 2
        attempt = target / "gzh-delivery-receipt-attempt.json"
        assert attempt.is_file()
        assert not (target / "gzh-delivery-receipt.json").exists()
        receipt = json.loads(attempt.read_text(encoding="utf-8"))
        assert receipt["failed_stage"] == "upstream_review", receipt
        assert receipt["upstream_gate"] == "BLOCKED", receipt
        assert any("COPY_REVIEW_STALE" in str(b) for b in receipt.get("blockers") or []), receipt
        assert receipt.get("reviewed_semantic_sha256") is None, receipt
        assert receipt["gate"]["outcome"] == "REFUSED", receipt


def test_gzh_custom_cover_outside_brief_cannot_escape_image_review() -> None:
    with _seed_gzh_fixture() as (_repo, _batch, _research, target, _brief):
        custom = target / "assets" / "custom-cover.png"
        _make_approved_generated_png(custom, approve_review=False, color=(10, 200, 10))

        def _never_run(*_args, **_kwargs):
            raise AssertionError("validator/probe/publish must not run for unreviewed custom cover")

        validator = target / "validate.py"
        validator.write_text("raise SystemExit(0)\n", encoding="utf-8")
        with patch.object(gzh_deliver, "VALIDATOR", validator), \
             patch.object(gzh_deliver, "_run_py", _never_run):
            with legacy_transport_unit_authority("wechat_article"):
                rc = gzh_deliver.main([
                    "--project", str(target),
                    "--require-upstream-review",
                    "--execute",
                    "--cover", str(custom),
                ])

        assert rc == 2
        attempt = target / "gzh-delivery-receipt-attempt.json"
        assert attempt.is_file()
        receipt = json.loads(attempt.read_text(encoding="utf-8"))
        assert receipt["failed_stage"] == "image_review", receipt
        assert any(
            "IMAGE_VISUAL_REVIEW_REQUIRED" in str(b) and "custom-cover.png" in str(b)
            for b in receipt.get("blockers") or []
        ), receipt
        assert receipt["upstream_gate"] == "BLOCKED", receipt
        assert receipt["gate"]["outcome"] == "REFUSED", receipt


def test_gzh_custom_cover_binds_copy_review_to_actual_cover_file() -> None:
    with _seed_gzh_fixture() as (_repo, _batch, _research, target, _brief):
        swapped = target / "assets" / "swapped-cover.png"
        _make_png(swapped, (1600, 900), (10, 200, 10))
        validator = target / "validate.py"
        validator.write_text("raise SystemExit(0)\n", encoding="utf-8")
        with patch.object(gzh_deliver, "VALIDATOR", validator), \
             patch.object(gzh_deliver, "_run_py", lambda *a, **k: (0, "{}")):
            rc = gzh_deliver.main([
                "--project", str(target),
                "--require-upstream-review",
                "--cover", str(swapped),
            ])

        assert rc == 2
        attempt = target / "gzh-delivery-receipt-attempt.json"
        assert attempt.is_file()
        assert not (target / "gzh-delivery-receipt-preview.json").exists()
        receipt = json.loads(attempt.read_text(encoding="utf-8"))
        assert receipt["failed_stage"] == "upstream_review", receipt
        assert receipt["upstream_gate"] == "BLOCKED", receipt
        assert any("COPY_REVIEW_STALE" in str(b) for b in receipt.get("blockers") or []), receipt
        assert receipt.get("reviewed_semantic_sha256") is None, receipt
        assert receipt["gate"]["outcome"] == "REFUSED", receipt


def test_gzh_regen_cover_binds_default_cover_when_brief_declares_other_cover() -> None:
    with _seed_gzh_fixture() as (_repo, _batch, _research, target, brief):
        declared_cover = target / "assets" / "cover-main.png"
        _make_approved_generated_png(declared_cover, approve_review=True, color=(20, 30, 40))
        rebrief = {**brief, "cover": "assets/cover-main.png"}
        (target / "brief.json").write_text(
            json.dumps(rebrief, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        copy_review.decide_delivery(
            target,
            status_value="APPROVED",
            reviewer="FixtureReviewer",
            opinion="Verified non-default cover brief",
            reviewed_at="2026-12-26T00:05:00Z",
            brief=rebrief,
            research_sha256=brief["upstream"]["research_artifacts_sha256"],
        )

        def _fake_regen_cover(_platform: str, *, cover_path: Path, **_kwargs) -> dict:
            _make_approved_generated_png(
                Path(cover_path), approve_review=True, color=(200, 10, 10)
            )
            return {"ok": True}

        validator = target / "validate.py"
        validator.write_text("raise SystemExit(0)\n", encoding="utf-8")
        with patch.object(gzh_deliver.image_router, "ensure_cover", _fake_regen_cover), \
             patch.object(gzh_deliver, "VALIDATOR", validator), \
             patch.object(gzh_deliver, "_run_py", lambda *a, **k: (0, "{}")):
            # Direct CLI execute is refused at the formal boundary; the
            # internal runtime still revalidates an approved asset change.
            rc = gzh_deliver._deliver(
                project_dir=target,
                require_upstream_review=True,
                execute=True,
                regen_cover=True,
                emit=False,
            ).returncode

        assert rc == 2
        attempt = target / "gzh-delivery-receipt-attempt.json"
        assert attempt.is_file()
        assert not (target / "gzh-delivery-receipt.json").exists()
        receipt = json.loads(attempt.read_text(encoding="utf-8"))
        assert receipt["failed_stage"] == "upstream_review", receipt
        assert receipt["upstream_gate"] == "BLOCKED", receipt
        assert any("COPY_REVIEW_STALE" in str(b) for b in receipt.get("blockers") or []), receipt
        assert receipt.get("reviewed_semantic_sha256") is None, receipt
        assert receipt["gate"]["outcome"] == "REFUSED", receipt


def test_gzh_escaping_cover_is_refused_before_authorize_delivery() -> None:
    with _seed_gzh_fixture() as (_repo, _batch, _research, target, _brief):
        outside = target.parent / "outside-cover.png"
        _make_png(outside, (1600, 900), (180, 30, 30))
        validator = target / "validate.py"
        validator.write_text("raise SystemExit(0)\n", encoding="utf-8")
        with patch.object(gzh_deliver, "VALIDATOR", validator), \
             patch.object(gzh_deliver, "_run_py", lambda *a, **k: (0, "{}")):
            rc = gzh_deliver.main([
                "--project", str(target),
                "--require-upstream-review",
                "--cover", str(outside),
            ])
        assert rc == 2
        attempt = target / "gzh-delivery-receipt-attempt.json"
        receipt = json.loads(attempt.read_text(encoding="utf-8"))
        assert receipt["failed_stage"] == "brief_check", receipt
        assert any(
            str(b).startswith("REF_ESCAPES_PROJECT:cover:") for b in receipt.get("blockers") or []
        ), receipt
        assert receipt["gate"]["outcome"] == "REFUSED", receipt

        with patch.object(gzh_deliver, "VALIDATOR", validator), \
             patch.object(gzh_deliver, "_run_py", lambda *a, **k: (0, "{}")):
            rc_dir = gzh_deliver.main([
                "--project", str(target),
                "--require-upstream-review",
                "--cover", str(target),
            ])
        assert rc_dir == 2
        receipt_dir = json.loads(attempt.read_text(encoding="utf-8"))
        assert receipt_dir["gate"]["outcome"] == "REFUSED", receipt_dir


def test_sibling_deliverers_revalidate_upstream_after_cover_regen() -> None:
    cases = [
        (zhihu_deliver, "zhihu", "cover-16x9.png", {"ai_assistance": "yes"}, "render_zhihu_preview_html"),
        (
            csdn_deliver,
            "csdn",
            "cover-16x9.png",
            {"evidence": ["repo://scripts/csdn_deliver.py"]},
            "render_csdn_preview_html",
        ),
        (juejin_deliver, "juejin", "cover-16x9.png", {}, "render_juejin_preview_html"),
        (toutiao_deliver, "toutiao", "cover-16x9.png", {}, "render_toutiao_preview_html"),
    ]
    for module, platform, cover_name, extra, render_name in cases:
        with _seed_gzh_fixture(platform=platform, cover_name=cover_name, extra=extra) as (
            _repo, _batch, _research, target, _brief,
        ):
            def _fake_regen_cover(_platform: str, *, cover_path: Path, **_kwargs) -> dict:
                _make_approved_generated_png(
                    Path(cover_path), approve_review=True, color=(200, 10, 10)
                )
                return {"ok": True}

            def _forbidden_preview(*_args, **_kwargs):
                raise AssertionError(
                    f"{platform} must stop before preview after stale upstream approval"
                )

            with patch.object(module.image_router, "ensure_cover", _fake_regen_cover), \
                 patch.object(module, render_name, _forbidden_preview):
                rc = module._deliver(
                    project_dir=target,
                    require_upstream_review=True,
                    execute=True,
                    regen_cover=True,
                    emit=False,
                ).returncode

            assert rc == 2, (platform, rc)
            base = delivery_runner.canonical_receipt_path(platform, target)
            attempt = base.with_name(f"{base.stem}-attempt{base.suffix}")
            assert attempt.is_file(), (platform, attempt)
            assert not base.exists(), (platform, base)
            receipt = json.loads(attempt.read_text(encoding="utf-8"))
            assert receipt["failed_stage"] == "upstream_review", (platform, receipt)
            assert receipt["upstream_gate"] == "BLOCKED", (platform, receipt)
            assert any(
                "COPY_REVIEW_STALE" in str(b) for b in receipt.get("blockers") or []
            ), (platform, receipt)
            assert receipt.get("reviewed_semantic_sha256") is None, (platform, receipt)
            assert receipt["gate"]["outcome"] == "REFUSED", (platform, receipt)


def test_delivery_runner_preflight_hard_blockers_cannot_be_ignored(tmp_path: Path) -> None:
    from contentops.platforms import delivery_runner

    with _seed_full_preflight_fixture(tmp_path) as (repo, _batch, _research, target, brief):
        missing_account = {k: v for k, v in brief.items() if k != "account_slug"}
        outcome = delivery_runner.run_preflight(
            target,
            "csdn",
            brief=missing_account,
            require_upstream=True,
            root=repo,
            ignore_brief_blockers=["ACCOUNT_REQUIRED"],
        )
        assert outcome.ok is False
        assert outcome.error_code == "ACCOUNT_REQUIRED", outcome
        assert any(
            "ACCOUNT_REQUIRED" in str(b) for b in (outcome.extra.get("blockers") or [])
        ), outcome

        claiming = {**brief, "publish_authorized": True}
        outcome2 = delivery_runner.run_preflight(
            target,
            "csdn",
            brief=claiming,
            require_upstream=True,
            root=repo,
            ignore_brief_blockers=["PUBLISH_AUTHORIZED_CLAIM_REFUSED"],
        )
        assert outcome2.ok is False
        assert outcome2.error_code.startswith("PUBLISH_AUTHORIZED_CLAIM_REFUSED"), outcome2

    import tempfile

    with tempfile.TemporaryDirectory(prefix="pf_floor_") as td:
        project = Path(td)
        (project / "article.md").write_text("正文足够长。" * 80, encoding="utf-8")
        legacy_brief = {
            "platform": "csdn",
            "account_slug": "x-superplay-future-intelligence",
            "digest": "摘要",
            "article_path": "article.md",
        }
        outcome3 = delivery_runner.run_preflight(
            project,
            "csdn",
            brief=legacy_brief,
            require_upstream=False,
            root=ROOT,
            ignore_brief_blockers=["TITLE_MISSING"],
        )
        assert outcome3.ok is False
        assert outcome3.report is not None and outcome3.report.ok is False
        assert outcome3.error_code == "TITLE_MISSING", outcome3


def test_graphic_delivery_scripts_consolidate_configure_stdio() -> None:
    scripts = (
        "batch_deliver.py",
        "gzh_deliver.py",
        "zhihu_deliver.py",
        "csdn_deliver.py",
        "juejin_deliver.py",
        "toutiao_deliver.py",
        "weibo_deliver.py",
        "x_deliver.py",
        "wechat_draft.py",
        "platform_delivery.py",
        "gzh_workflow_run.py",
        "gzh_wechat_sdk_adapter.py",
    )
    for name in scripts:
        text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert "def _configure_stdio(" not in text, f"{name} still defines duplicate _configure_stdio()"
        assert "console_io.configure_stdio" in text, f"{name} must use console_io.configure_stdio"


def test_all_seven_deliverers_expose_run_delivery_entrypoint() -> None:
    import batch_deliver

    assert len(batch_deliver.MODULES) == 7
    for platform_id, mod in batch_deliver.MODULES.items():
        assert callable(getattr(mod, "run_delivery", None)), (
            f"{platform_id} module ({mod.__name__}) must expose callable run_delivery(request)"
        )
