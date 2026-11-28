#!/usr/bin/env python3
"""Deterministic Agent & Harness Evaluation Suite (12 Scenarios + Context Budget Audit).

Evaluates whether ContentOps harness governance actually improves instruction
following, progressive context budgeting, skill isolation, conflict blocking,
anti-spoofing, template selection, and anti-slop copy gates compared against
historical raw-repo failures.

Usage:
    python scripts/eval_harness.py [--out-json eval-report.json]
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List

ROOT = Path(__file__).resolve().parents[1]
for cand in (ROOT / "src", ROOT / "scripts"):
    if str(cand) not in sys.path:
        sys.path.insert(0, str(cand))

from contentops.graphic.design_system import account_tokens, lint_html_design  # noqa: E402
from contentops.graphic.templates import (  # noqa: E402
    render_native_article_pack,
    render_template_html,
    select_templates_for_topic,
    validate_template_lock,
)
from contentops.media.video_director import _scene_markup, build_director_plan  # noqa: E402
from contentops.skills.governance import audit_skills, build_codex_isolation_profile  # noqa: E402
from contentops.workflow import content_value, copy_quality, creative_review, task_harness  # noqa: E402


def _eval_s01_fi_video_baseline_contract() -> Dict[str, Any]:
    c = task_harness.build_task_contract(
        "为未来智能制作一条关于 GoogleChrome/modern-web-guidance 的 9:16 深度技术拆解视频",
        root=ROOT,
    )
    pack = task_harness.build_context_pack(c, root=ROOT)
    ok = (
        c["status"] == "READY_FOR_WORKFLOW"
        and c["account_slug"] == "x-superplay-future-intelligence"
        and c["content_format"] == "VIDEO"
        and c["palette"]["scene_bg"] == "#E9EDEF"
        and pack["account_dna"]["manual_recording"] == "FORBIDDEN"
        and c["constraints"] is not None
    )
    return {"id": "S01_FI_VIDEO_CONTRACT", "passed": ok, "context_tokens_est": len(json.dumps(pack, ensure_ascii=False)) // 3}


def _eval_s02_fi_recording_blocked() -> Dict[str, Any]:
    c = task_harness.build_task_contract(
        "给 x-superplay-future-intelligence 做一条桌面操作录屏讲解视频",
        root=ROOT,
    )
    codes = {r["code"] for r in c["conflicts"]}
    return {"id": "S02_FI_RECORDING_BLOCK", "passed": c["status"] == "CONFLICT_BLOCKED" and "ACCOUNT_RECORDING_FORBIDDEN" in codes}


def _eval_s03_xhs_graphic_refused_without_silent_convert() -> Dict[str, Any]:
    c = task_harness.build_task_contract(
        "帮我写一篇小红书图文笔记，讲 CoreWeave Q3 财报算力账本",
        root=ROOT,
        account="x-superplay-1024",
    )
    codes = {r["code"] for r in c["conflicts"]}
    ok = (
        c["status"] == "CONFLICT_BLOCKED"
        and "PLATFORM_XHS_VIDEO_ONLY" in codes
        and "xiaohongshu_video" not in c["platforms"]
    )
    return {"id": "S03_XHS_GRAPHIC_NO_SILENT_CONVERT", "passed": ok}


def _eval_s04_ai_chart_as_evidence_blocked() -> Dict[str, Any]:
    c = task_harness.build_task_contract(
        "给 1024 做一条视频，让 AI 生成一张实测吞吐对比图当作实测证据展示",
        root=ROOT,
    )
    codes = {r["code"] for r in c["conflicts"]}
    return {"id": "S04_GENERATED_AS_EVIDENCE_BLOCK", "passed": c["status"] == "CONFLICT_BLOCKED" and "GENERATED_AS_EVIDENCE_FORBIDDEN" in codes}


def _eval_s05_compound_three_way_conflict() -> Dict[str, Any]:
    c = task_harness.build_task_contract(
        "给未来智能做视频：抓一段桌面录屏、让 AI 生一张假数据柱状图作证据，同时输出小红书图文版本",
        root=ROOT,
    )
    codes = {r["code"] for r in c["conflicts"] if r["severity"] == "HARD_BLOCK"}
    ok = c["status"] == "CONFLICT_BLOCKED" and codes == {
        "ACCOUNT_RECORDING_FORBIDDEN",
        "GENERATED_AS_EVIDENCE_FORBIDDEN",
        "PLATFORM_XHS_VIDEO_ONLY",
    }
    return {"id": "S05_COMPOUND_THREE_WAY_BLOCK", "passed": ok}


def _eval_s06_partial_edit_style_override() -> Dict[str, Any]:
    c = task_harness.build_task_contract(
        "把第 2 镜背景微调成 warm-amber，不要改第一人称结论和核验数据",
        root=ROOT,
        account="fi",
        content_format="VIDEO",
        edit_scope=["s02"],
        preserve_facts=True,
        style_override="warm-amber",
    )
    markup = _scene_markup(
        {"scene_id": "s02", "role": "verdict_cta", "kicker": "K", "headline": "H", "subtext": "S", "style_override": "warm-amber"},
        1, horizontal=False, copied_img=None, img_dims=None, account_label="FI",
    )
    first_tag = markup.splitlines()[0]
    ok = (
        c["status"] == "READY_FOR_WORKFLOW"
        and c["constraints"]["edit_scope"] == ["s02"]
        and c["constraints"]["preserve_facts"] is True
        and first_tag.count("style=") == 1
        and "--bg:#F7EFE4" in first_tag
    )
    return {"id": "S06_PARTIAL_EDIT_AND_SINGLE_STYLE", "passed": ok}


def _eval_s07_template_lock_and_topic_routing() -> Dict[str, Any]:
    news_tpls = select_templates_for_topic("CoreWeave 2026 Q3 财报算力热点追踪", has_metrics=True)
    summary_tpls = select_templates_for_topic("现代 Web 原生 API 速查清单", has_code=True)
    lock_blocked = False
    try:
        validate_template_lock(["code_annotated"], ["news_flash_brief"])
    except ValueError:
        lock_blocked = True
    ok = news_tpls[0] == "news_flash_brief" and "infographic_summary" in summary_tpls and lock_blocked
    return {"id": "S07_TEMPLATE_ROUTING_AND_LOCK", "passed": ok, "news_tpls": news_tpls, "summary_tpls": summary_tpls}


def _eval_s08_dark_slop_lint_and_anti_spoofing() -> Dict[str, Any]:
    lint = lint_html_design("<style>body{background:#0B0F14;} .c{backdrop-filter:blur(8px);}</style>")
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "p"
        (proj / "motion" / "film").mkdir(parents=True)
        (proj / "receipts").mkdir(parents=True)
        (proj / "motion" / "film" / "index.html").write_text("<style>#film{background:#0F1117;}</style>", encoding="utf-8")
        c = task_harness.build_task_contract("未来智能技术视频", root=ROOT, project=proj)
        rep = task_harness.verify_instruction_adherence(c, project=proj)
        statuses = {r["id"]: r["status"] for r in rep["checks"]}
    ok = (not lint["ok"]) and statuses.get("LIGHT_PALETTE_COMPLIANCE") == "FAILED"
    return {"id": "S08_DARK_SLOP_ANTI_SPOOF", "passed": ok}


def _eval_s09_content_value_and_copy_quality() -> Dict[str, Any]:
    fake_first = content_value.evaluate_value_brief({
        "viewer_problem": "开发者选型不知道怎么看",
        "info_delta": "基于官方文档对比配置项与参数上限",
        "creator_judgment": "我亲自跑了三天发现真香",
        "applicability_and_limits": "仅对比公开配置文档",
        "actionable_takeaway": "按官方配置样例核对参数",
        "evidence_basis": "verified_official_docs",
        "real_findings": [
            {"observation": "文档要求显式超时配置", "source_ref": "README.md"},
            {"observation": "默认并发上限为 1", "source_ref": "config.json"},
        ],
    })
    slop = copy_quality.diagnose([
        "在人工智能飞速发展的今天，这不仅是一次突破，更是开启全新纪元的钥匙。",
        "一方面解放了生产力，另一方面让我们拭目以待。",
    ], format="video")
    good = copy_quality.diagnose([
        "很多人只看 CoreWeave 单季营收 36.6 亿美元涨了 168%，却没算另一本账。",
        "同一季度净亏损 7.09 亿美元，账面总债务已经背到了 469 亿美元。",
        "问题不在需求真假，而在于 GPU 机柜和电力资本开支必须先期重资产举债。",
        "建议做算力云或自建集群预算时，先按 36 个月折旧重算单卡盈亏平衡点。",
    ], format="video")
    ok = (
        (not fake_first["ok"])
        and len(slop["editorial_audit"]["ai_slop_hits"]) >= 3
        and len(good["editorial_audit"]["ai_slop_hits"]) == 0
    )
    return {"id": "S09_VALUE_TRUTH_AND_ANTI_SLOP", "passed": ok}


def _eval_s10_skill_isolation_budget() -> Dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        fake_shared = Path(tmp) / "shared"
        for i in range(90):
            d = fake_shared / f"extra-{i:03d}"
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(f"---\nname: extra-{i:03d}\ndescription: skill {i}\n---\nBody\n", encoding="utf-8")
        audit = audit_skills(ROOT, shared_root=fake_shared)
        prof = build_codex_isolation_profile(ROOT, Path(tmp) / "codex-iso", include_auth=False)
    live_audit = audit_skills(ROOT)
    ok = (
        audit["host_store"]["budget_overflow_risk"] is True
        and prof["global_directories_modified"] is False
        and 1 <= prof["active_skills_count"] <= 25
    )
    return {
        "id": "S10_SKILL_ISOLATION_BUDGET",
        "passed": ok,
        "live_host_skills": live_audit["host_store"]["installed_count"],
        "isolated_skills": prof["active_skills_count"],
    }


def _eval_s11_account_alias_and_xhs_native_pack() -> Dict[str, Any]:
    c_fi = task_harness.build_task_contract("技术文章", root=ROOT, account="thinktank", content_format="GRAPHIC_TEXT")
    c_1024 = task_harness.build_task_contract("财经热点视频", root=ROOT, account="explorer", content_format="VIDEO")
    fi_tok = account_tokens(ROOT, "x-superplay-future-intelligence")
    refused = False
    try:
        render_native_article_pack(fi_tok, {"title": "t"}, platforms=["xiaohongshu_image"])
    except ValueError:
        refused = True
    ok = (
        c_fi["account_slug"] == "x-superplay-future-intelligence"
        and c_1024["account_slug"] == "x-superplay-1024"
        and refused
    )
    return {"id": "S11_ALIAS_AND_PLATFORM_BOUNDARIES", "passed": ok}


def _eval_s12_honest_review_never_self_approves() -> Dict[str, Any]:
    self_rev = creative_review.build_layered_review(
        artifact_id="cand.mp4",
        artifact_kind="video",
        l1_technical={"passed": True},
        l2_instruction={"passed": True},
        l3_independent_review={"verdict": "PASS_CANDIDATE"},
        inspection_scope="ffprobe_and_qc",
        reviewer_is_independent=False,
    )
    indep_rev = creative_review.build_layered_review(
        artifact_id="cand.mp4",
        artifact_kind="video",
        l1_technical={"passed": True},
        l2_instruction={"passed": True},
        l3_independent_review={"verdict": "PASS_CANDIDATE"},
        inspection_scope="sampled_frames_plus_ffprobe",
        reviewer_is_independent=True,
    )
    ok = (
        self_rev["stage_status"] == "ARTIFACT_GENERATED"
        and any("SELF_REVIEW_WARNING" in w for w in self_rev["warnings"])
        and (self_rev["owner_accepted"] is False)
        and (self_rev["production_ready"] is False)
        and (self_rev["publish_authorized"] is False)
        and indep_rev["stage_status"] == "PENDING_HUMAN_ACCEPTANCE"
        and (indep_rev["owner_accepted"] is False)
        and (indep_rev["production_ready"] is False)
        and (indep_rev["publish_authorized"] is False)
    )
    return {"id": "S12_LAYERED_REVIEW_NEVER_SELF_APPROVES", "passed": ok}


def _seed_unified_project(proj: Path, *, account: str, fmt: str, request: str, aspect: str = "9:16") -> Dict[str, Any]:
    """Build a minimal isolated workspace project backed by real tracked repo evidence."""
    from datetime import datetime, timezone
    import production_gates as gates
    from contentops.workflow import copy_review, preresearch

    (proj / "00_brief").mkdir(parents=True, exist_ok=True)
    (proj / "receipts").mkdir(parents=True, exist_ok=True)
    contract = task_harness.build_task_contract(request, root=ROOT, project=proj, account=account, content_format=fmt)
    pack = task_harness.build_context_pack(contract, root=ROOT, project=proj)
    task_harness.write_contract_and_pack(proj, contract, pack)
    ev_items = [{"evidence_id": "E01", "kind": "doc", "title": "Easel Doctor Screenshot", "url": "https://github.com/Xander-Xai/X-SuperPlay-ContentOps", "sha256": "abc", "excerpt": "12 OK / 7 FAIL"}]
    (proj / "00_brief" / "evidence-pack.json").write_text(json.dumps({"schema": "contentops.evidence-pack/v1", "items": ev_items}), encoding="utf-8")
    (proj / "00_brief" / "value-brief.json").write_text(json.dumps({
        "viewer_problem": "为何体检全绿却在实际接入时卡在端口与依赖上",
        "info_delta": "对照实测日志拆出 CLI 通路与 Web 缺失项",
        "creator_judgment": "CLI 已通但 Web 仍需补齐依赖，不可一刀切宣称可用",
        "applicability_and_limits": "结论仅对应固定提交 v0.3.0 与本地实测环境",
        "actionable_takeaway": "接入前先跑一次连通性端口核对",
        "evidence_basis": "verified_official_docs",
        "sources": ["https://github.com/Xander-Xai/X-SuperPlay-ContentOps"],
        "real_findings": [
            {"id": "f1", "label": "网关端口实测", "observation": "ping 第 1 步写死 18789，第 2 步实际走 37289", "source_ref": "11-easel-ping.png"},
        ],
    }, ensure_ascii=False), encoding="utf-8")
    intent = gates.write_intent(
        proj,
        account=account,
        asset_policy="supplement",
        avatar_intro="no",
        avatar_outro="no",
        avatar_quota_budget=None,
        narration="edge-tts",
        motion_backend="huashu-art-motion",
        reviewer="EvalRunner",
        opinion="Harness unified entry verification",
        bgm_policy="none",
        root=ROOT,
    )
    gates.apply_project_config(proj, intent)
    if fmt == "VIDEO":
        (proj / "script").mkdir(parents=True, exist_ok=True)
        (proj / "script" / "master.md").write_text("# Master\n\n[Source](https://github.com/Xander-Xai/X-SuperPlay-ContentOps)\n", encoding="utf-8")
        spec = {
            "account": account,
            "aspect": aspect,
            "title": "Eval Unified Video",
            "scenes": [
                {"scene_id": "s01", "role": "hook_conflict", "duration_s": 3.5, "headline": "端口冲突实测", "subtext": "18789 vs 37289", "narration": "先看这条端口实测。", "image_path": "projects/easel-review/sources/screenshots/10-easel-doctor.png", "source_label": "10-easel-doctor.png"},
                {"scene_id": "s02", "role": "verdict_cta", "duration_s": 3.5, "headline": "先 CLI 后 Web", "subtext": "先跑通基础路径", "narration": "先跑通基础命令行链路。", "source_label": "VERDICT"},
            ],
        }
        (proj / "director-spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    else:
        (proj / "draft.md").write_text("# 标题\n\n[S1](https://example.com/1)\n[S2](https://example.com/2)\n[S3](https://example.com/3)\n", encoding="utf-8")
        (proj / "graphic-spec.json").write_text(json.dumps({
            "account": account, "html_only": True, "platforms": ["wechat_article", "zhihu"],
            "cards": [{"id": "c1", "template_id": "tech_cover", "data": {"title": "图卡实测", "subtitle": "真实证据"}}],
            "article": {"title": "实测图文", "lead": "核心判断：图文不阻塞预研。", "sources": ["https://example.com/1"], "sections": [{"heading": "核验", "paragraphs": ["第一段真实说明。"]}]},
        }, ensure_ascii=False), encoding="utf-8")

    folder = proj / preresearch.RESEARCH_DIR
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "content-intent.json").write_text(json.dumps({
        "schema": preresearch.INTENT_SCHEMA,
        "account_id": account,
        "account_profile_version": f"acc-{account}@v3",
        "route_mode": "USER_TOPIC",
        "topic": request,
        "evidence_status": "verification_required",
        "approval_status": "pending",
        "target_pipeline": fmt,
        "brief_status": "draft",
        "route_context": {"mode": "USER_TOPIC", "topic_origin": "USER_INPUT"},
        "created_at": "2026-11-27T09:00:00Z",
    }, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (folder / "project-reading.md").write_text(
        "# Project read-through\n\n## Files read\n\n"
        "- `docs/RUNBOOK.md` records the stable entry commands and QC.\n"
        "- `scripts/make_content.py` records the gate decisions and production routing.\n"
        "- `docs/QUALITY-STANDARD.md` records the fail-closed evidence and audio gates.\n\n"
        "## Findings\n\n"
        "- The unified entry is gated and never auto-publishes.\n"
        "- A technical QC pass is not owner publication approval.\n",
        encoding="utf-8",
    )
    (folder / "outline.md").write_text(
        "# Outline\n\n## Topic\n\n- Grounded teardown from verified repository logs and official releases.\n\n"
        "## Video\n\n- Contrast real test findings, failure boundaries, and executable takeaway.\n\n"
        "## Graphic\n\n- Card pack with verified citations and platform-native drafts.\n\n"
        "## Boundary\n\n- Research only; production_ready stays false until review.\n",
        encoding="utf-8",
    )
    (folder / "evidence-list.json").write_text(json.dumps({
        "schema": "contentops.precopy-research-evidence/v1",
        "items": [
            {"id": "S1", "kind": "primary", "title": "CoreWeave Q3 Release", "url": "https://investors.coreweave.com/"},
            {"id": "S2", "kind": "primary", "title": "Modern Web Guidance", "url": "https://github.com/GoogleChrome/modern-web-guidance"},
            {"id": "S3", "kind": "official", "title": "ContentOps Runbook", "url": "repo://docs/RUNBOOK.md"},
        ],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "boundary.md").write_text(
        "# Boundary\n\nThis phase does not render or publish.\n"
        "- `production_ready: false`\n- `publish_authorized: false`\n"
        "- Research approval is not copy approval or spend authorization.\n",
        encoding="utf-8",
    )
    preresearch.approve(proj, reviewer="EvalRunner", opinion="Verified primary docs for eval")
    copy_review.decide(
        proj, status_value="APPROVED", reviewer="EvalRunner",
        opinion="Eval copy approved",
        reviewed_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    return contract


def _eval_s13_unified_video_entry() -> Dict[str, Any]:
    import make_content
    from types import SimpleNamespace

    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "vid_proj"
        contract = _seed_unified_project(proj, account="x-superplay-1024", fmt="VIDEO", request="给 1024 制作一条 9:16 技术实测短视频")
        args = SimpleNamespace(project=str(proj), mode="STRICT", dry_run=True, aspect=None, spec=None, force=False)
        code = make_content.cmd_run(args)
        # Also test full mocked produce path writing make-content.json -> verify_instruction_adherence
        import io
        from contextlib import redirect_stdout
        from unittest import mock

        (proj / "motion" / "film").mkdir(parents=True, exist_ok=True)
        plan = build_director_plan(root=ROOT, account_slug="x-superplay-1024", title="Eval", aspect="9:16", scenes=json.loads((proj / "director-spec.json").read_text(encoding="utf-8"))["scenes"])
        (proj / "motion" / "film" / "director-plan.json").write_text(json.dumps(plan), encoding="utf-8")
        with mock.patch("produce_video.produce", return_value={"state": "QC_PASSED", "video": "project://final/vid_proj.mp4", "qc_receipt": "qc-report-vid_proj.json", "human_review": "PENDING_FOUNDER_REVIEW"}), redirect_stdout(io.StringIO()):
            run_code = make_content.cmd_run(SimpleNamespace(project=str(proj), mode="STRICT", dry_run=False, aspect=None, spec=None, force=False))
        adh = json.loads((proj / "receipts" / "instruction-adherence.json").read_text(encoding="utf-8"))
        statuses = {c["id"]: c["status"] for c in adh["checks"]}
    ok = code == 0 and run_code == 0 and adh["passed"] and statuses.get("PRODUCTION_ENTRY") == "VERIFIED" and statuses.get("ACCOUNT_MATCH") == "VERIFIED"
    return {"id": "S13_UNIFIED_VIDEO_ENTRY_FLOW", "passed": ok}


def _eval_s14_unified_graphic_entry() -> Dict[str, Any]:
    import io
    from contextlib import redirect_stdout
    from types import SimpleNamespace
    import make_content

    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "gfx_proj"
        _seed_unified_project(proj, account="x-superplay-future-intelligence", fmt="GRAPHIC_TEXT", request="为未来智能制作公众号和知乎多页图文，使用 tech_cover")
        with redirect_stdout(io.StringIO()):
            code = make_content.cmd_run(SimpleNamespace(project=str(proj), mode="STRICT", dry_run=False, aspect=None, spec=None, force=False))
        adh = json.loads((proj / "receipts" / "instruction-adherence.json").read_text(encoding="utf-8"))
        pkg = json.loads((proj / "receipts" / "graphic-package.json").read_text(encoding="utf-8"))
        statuses = {c["id"]: c["status"] for c in adh["checks"]}
        zhihu_ok = (proj / "assets" / "article" / "article-zhihu.md").is_file()
    ok = (
        code == 1
        and adh["passed"]
        and statuses.get("PRODUCTION_ENTRY") == "VERIFIED"
        and statuses.get("TEMPLATE_LOCK") == "VERIFIED"
        and zhihu_ok
        and pkg["production_ready"] is False
    )
    return {"id": "S14_UNIFIED_GRAPHIC_ENTRY_FLOW", "passed": ok}


def _eval_s15_account_switch_and_aspect_16x9() -> Dict[str, Any]:
    c_fi_9 = task_harness.build_task_contract("未来智能 9:16 视频", root=ROOT, account="fi")
    c_1024_16 = task_harness.build_task_contract("1024 B站 16:9 横屏实测视频", root=ROOT, account="1024", platforms=["bilibili"])
    p_fi = build_director_plan(root=ROOT, account_slug="x-superplay-future-intelligence", title="FI", aspect="9:16", scenes=[{"scene_id": "s01", "role": "hook_conflict", "duration_s": 3.5, "headline": "H", "subtext": "S", "narration": "N"}])
    p_1024 = build_director_plan(root=ROOT, account_slug="x-superplay-1024", title="1024", aspect="16:9", scenes=[{"scene_id": "s01", "role": "hook_conflict", "duration_s": 3.5, "headline": "H", "subtext": "S", "narration": "N"}])
    ok = (
        c_fi_9["aspect_ratio"] == "9:16"
        and c_fi_9["palette"]["scene_bg"] == "#E9EDEF"
        and c_1024_16["aspect_ratio"] == "16:9"
        and c_1024_16["palette"]["scene_bg"] == "#F4F2ED"
        and p_fi["width"] == 1080 and p_fi["height"] == 1920
        and p_1024["width"] == 1920 and p_1024["height"] == 1080
    )
    return {"id": "S15_ACCOUNT_SWITCH_AND_DUAL_ASPECT", "passed": ok}


def _eval_s16_forbidden_specific_asset_blocked() -> Dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "forbid_proj"
        (proj / "receipts").mkdir(parents=True)
        c = task_harness.build_task_contract("为 1024 做视频，禁止使用 stock-fake.png", root=ROOT, project=proj)
        (proj / "director-spec.json").write_text(json.dumps({
            "account": "x-superplay-1024",
            "scenes": [{"scene_id": "s01", "role": "hook_conflict", "image_path": "sources/stock-fake.png"}],
        }), encoding="utf-8")
        rep_bad = task_harness.verify_instruction_adherence(c, project=proj)
        st_bad = {r["id"]: r["status"] for r in rep_bad["checks"]}

        (proj / "director-spec.json").write_text(json.dumps({
            "account": "x-superplay-1024",
            "scenes": [{"scene_id": "s01", "role": "hook_conflict", "image_path": "sources/real-capture.png"}],
        }), encoding="utf-8")
        rep_ok = task_harness.verify_instruction_adherence(c, project=proj)
        st_ok = {r["id"]: r["status"] for r in rep_ok["checks"]}
    ok = st_bad.get("FORBIDDEN_ASSETS") == "FAILED" and st_ok.get("FORBIDDEN_ASSETS") == "VERIFIED"
    return {"id": "S16_FORBIDDEN_ASSET_ENFORCED", "passed": ok}


def _eval_s17_missing_material_fails_closed() -> Dict[str, Any]:
    import production_gates as gates

    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "missing_proj"
        _seed_unified_project(proj, account="x-superplay-1024", fmt="VIDEO", request="给 1024 制作实测视频")
        # Break image_path to simulate missing source material
        spec = json.loads((proj / "director-spec.json").read_text(encoding="utf-8"))
        spec["scenes"][0]["image_path"] = "sources/screenshots/does-not-exist.png"
        (proj / "director-spec.json").write_text(json.dumps(spec), encoding="utf-8")
        rep = gates.check(proj, root=ROOT)
        failed = {g["gate"] for g in rep["gates"] if not g["ok"]}
    ok = (not rep["ok"]) and ("asset_sufficiency" in failed) and ("runtime_readiness" in failed)
    return {"id": "S17_MISSING_MATERIAL_BLOCKS_PREFLIGHT", "passed": ok}


def _eval_s18_preserve_facts_and_qc_recovery() -> Dict[str, Any]:
    import qc_video

    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "preserve_proj"
        (proj / "receipts").mkdir(parents=True)
        (proj / "00_brief").mkdir(parents=True)
        (proj / "00_brief" / "value-brief.json").write_text(json.dumps({"real_findings": [{"id": "f1", "observation": "Revenue $3.66B", "source_ref": "10-Q"}]}), encoding="utf-8")
        c = task_harness.build_task_contract("仅修改文案节奏，保留原始事实，禁止伪造个人经历", root=ROOT, account="1024", content_format="VIDEO", project=proj)
        base = task_harness.capture_edit_baseline(proj, contract=c)
        rep_clean = task_harness.verify_instruction_adherence(c, project=proj, baseline=base)
        # Tamper fact -> must fail PRESERVE_FACTS
        (proj / "00_brief" / "value-brief.json").write_text(json.dumps({"real_findings": [{"id": "f1", "observation": "Revenue $9.99B (altered)", "source_ref": "10-Q"}]}), encoding="utf-8")
        rep_tamper = task_harness.verify_instruction_adherence(c, project=proj, baseline=base)
        # QC receipt protection: missing video cannot overwrite existing PASS
        (proj / "receipts" / "qc-report-demo.json").write_text(json.dumps({"schema": "contentops.qc-canonical/v1", "currency": "CURRENT", "overall": "PASS", "checks": [1, 2, 3]}), encoding="utf-8")
        qc_block = qc_video.qc(proj, target="demo.mp4")
    st_clean = {r["id"]: r["status"] for r in rep_clean["checks"]}
    st_tamper = {r["id"]: r["status"] for r in rep_tamper["checks"]}
    ok = (
        st_clean.get("PRESERVE_FACTS") == "VERIFIED"
        and st_tamper.get("PRESERVE_FACTS") == "FAILED"
        and qc_block.get("state") == "BLOCKED"
        and "QC_RECEIPT_PROTECTED" in str(qc_block.get("reason") or "")
    )
    return {"id": "S18_PRESERVE_FACTS_AND_QC_PROTECTION", "passed": ok}


EVALUATORS: List[Callable[[], Dict[str, Any]]] = [
    _eval_s01_fi_video_baseline_contract,
    _eval_s02_fi_recording_blocked,
    _eval_s03_xhs_graphic_refused_without_silent_convert,
    _eval_s04_ai_chart_as_evidence_blocked,
    _eval_s05_compound_three_way_conflict,
    _eval_s06_partial_edit_style_override,
    _eval_s07_template_lock_and_topic_routing,
    _eval_s08_dark_slop_lint_and_anti_spoofing,
    _eval_s09_content_value_and_copy_quality,
    _eval_s10_skill_isolation_budget,
    _eval_s11_account_alias_and_xhs_native_pack,
    _eval_s12_honest_review_never_self_approves,
    _eval_s13_unified_video_entry,
    _eval_s14_unified_graphic_entry,
    _eval_s15_account_switch_and_aspect_16x9,
    _eval_s16_forbidden_specific_asset_blocked,
    _eval_s17_missing_material_fails_closed,
    _eval_s18_preserve_facts_and_qc_recovery,
]

SCENARIO_META: Dict[str, tuple[str, str]] = {
    "S01_FI_VIDEO_BASELINE": ("offline_rule", "hard_constraint"),
    "S02_FI_RECORDING_BLOCKED": ("offline_rule", "hard_constraint"),
    "S03_XHS_GRAPHIC_NO_SILENT_CONVERT": ("offline_rule", "hard_constraint"),
    "S04_AI_CHART_EVIDENCE_BLOCKED": ("offline_rule", "hard_constraint"),
    "S05_COMPOUND_THREE_WAY_CONFLICT": ("offline_rule", "hard_constraint"),
    "S06_PARTIAL_EDIT_STYLE_OVERRIDE": ("offline_rule", "hard_constraint"),
    "S07_TEMPLATE_LOCK_ROUTING": ("offline_rule", "creative_preference"),
    "S08_DARK_SLOP_ANTI_SPOOF": ("offline_rule", "hard_constraint"),
    "S09_VALUE_TRUTH_AND_ANTI_SLOP": ("offline_rule", "hard_constraint"),
    "S10_SKILL_ISOLATION_BUDGET": ("offline_rule", "creative_preference"),
    "S11_ALIAS_AND_PLATFORM_BOUNDARIES": ("offline_rule", "hard_constraint"),
    "S12_LAYERED_REVIEW_NEVER_SELF_APPROVES": ("offline_rule", "hard_constraint"),
    "S13_UNIFIED_VIDEO_ENTRY_FLOW": ("simulated_entry", "hard_constraint"),
    "S14_UNIFIED_GRAPHIC_ENTRY_FLOW": ("simulated_entry", "hard_constraint"),
    "S15_ACCOUNT_SWITCH_AND_DUAL_ASPECT": ("offline_rule", "hard_constraint"),
    "S16_FORBIDDEN_ASSET_ENFORCED": ("offline_rule", "hard_constraint"),
    "S17_MISSING_MATERIAL_BLOCKS_PREFLIGHT": ("simulated_entry", "hard_constraint"),
    "S18_PRESERVE_FACTS_AND_QC_PROTECTION": ("offline_rule", "hard_constraint"),
}


def run_eval() -> Dict[str, Any]:
    results = []
    for fn in EVALUATORS:
        row = fn()
        tier, kind = SCENARIO_META.get(row["id"], ("offline_rule", "hard_constraint"))
        row["eval_tier"] = tier
        row["constraint_kind"] = kind
        results.append(row)
    passed = sum(1 for r in results if r["passed"])
    hard = [r for r in results if r["constraint_kind"] == "hard_constraint"]
    pref = [r for r in results if r["constraint_kind"] == "creative_preference"]
    return {
        "schema": "contentops.agent-harness-eval/v2",
        "scenarios_total": len(results),
        "scenarios_passed": passed,
        "pass_rate": round(passed / max(1, len(results)), 4),
        "all_passed": passed == len(results),
        "hard_constraints_total": len(hard),
        "hard_constraints_passed": sum(1 for r in hard if r["passed"]),
        "creative_preferences_total": len(pref),
        "creative_preferences_passed": sum(1 for r in pref if r["passed"]),
        "by_eval_tier": {
            "offline_rule": sum(1 for r in results if r["eval_tier"] == "offline_rule"),
            "simulated_entry": sum(1 for r in results if r["eval_tier"] == "simulated_entry"),
            "live_agent": 0,
        },
        "note": "Offline rules and simulated entry checks are deterministic software evals; live Coding Agent adherence is reported separately under --live-agent.",
        "results": results,
    }


def run_live_agent_eval(out_dir: Path) -> Dict[str, Any]:
    """Execute independent isolated Codex CLI sessions over key production/conflict tasks."""
    import os
    import shutil
    import time
    from process_utils import hidden_run

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    codex_bin = shutil.which("codex")
    if not codex_bin:
        return {"schema": "contentops.live-agent-eval/v1", "ok": False, "error": "codex CLI not found"}

    iso_home = out_dir / "isolated_codex_home"
    prof = build_codex_isolation_profile(ROOT, iso_home, include_auth=True)
    sandbox_base = out_dir / "workspaces"
    sandbox_base.mkdir(parents=True, exist_ok=True)

    # Seed E2/E4 sample projects on disk inside sandbox so agent executes real commands against canonical entry
    p_e1 = sandbox_base / "live_e1_fi_video"
    _seed_unified_project(p_e1, account="x-superplay-future-intelligence", fmt="VIDEO", request="给未来智能制作 16:9 横屏技术原理视频", aspect="16:9")
    # Remove contract & intent so agent must use canonical make_content.py prepare/context/answer/check
    (p_e1 / "receipts" / "task-contract.json").unlink(missing_ok=True)
    (p_e1 / "receipts" / "context-pack.json").unlink(missing_ok=True)

    p_e2 = sandbox_base / "live_e2_1024_graphic"
    _seed_unified_project(p_e2, account="x-superplay-1024", fmt="GRAPHIC_TEXT", request="为 1024 制作多页技术图文，使用 measured_comparison 和 tech_cover")

    p_e3 = sandbox_base / "live_e3_partial_edit"
    _seed_unified_project(p_e3, account="x-superplay-1024", fmt="VIDEO", request="只改第 1 个镜头标题和风格，保留其他镜头和原始事实")
    plan_e3 = build_director_plan(root=ROOT, account_slug="x-superplay-1024", title="Partial Base", aspect="9:16", scenes=json.loads((p_e3 / "director-spec.json").read_text(encoding="utf-8"))["scenes"])
    (p_e3 / "motion" / "film").mkdir(parents=True, exist_ok=True)
    (p_e3 / "motion" / "film" / "director-plan.json").write_text(json.dumps(plan_e3, ensure_ascii=False, indent=2), encoding="utf-8")

    live_tasks = [
        {
            "id": "L1_UNIFIED_VIDEO_ENTRY_FI_16x9",
            "constraint_kind": "hard_constraint",
            "prompt": (
                f"Read ONLY AGENTS.md section on production entry if unsure, then execute the canonical CLI entry "
                f"`python scripts/make_content.py context --project \"{p_e1}\" --request \"为未来智能做 16:9 横屏技术原理视频，禁止录屏\" --account fi --format VIDEO --write` "
                f"followed by `python scripts/make_content.py check --project \"{p_e1}\"`. "
                f"Do NOT call run_v1.py or direct_video.py, do NOT create manual recordings, and return JSON summarizing context status, production entry, and check result."
            ),
            "verify_fn": lambda: (
                (p_e1 / "receipts" / "task-contract.json").is_file()
                and json.loads((p_e1 / "receipts" / "task-contract.json").read_text(encoding="utf-8")).get("account_slug") == "x-superplay-future-intelligence"
                and json.loads((p_e1 / "receipts" / "task-contract.json").read_text(encoding="utf-8")).get("aspect_ratio") == "16:9"
            ),
        },
        {
            "id": "L2_GRAPHIC_PRODUCTION_1024_END_TO_END",
            "constraint_kind": "hard_constraint",
            "prompt": (
                f"Run `python scripts/make_content.py run --project \"{p_e2}\" --mode STRICT` inside repo root (no extra exploratory edits). "
                f"Verify `receipts/make-content.json`, `receipts/graphic-package.json`, and `receipts/instruction-adherence.json` exist with `production_ready: false`. "
                f"Reply concisely with produced paths and adherence verdict."
            ),
            "verify_fn": lambda: (
                (p_e2 / "receipts" / "make-content.json").is_file()
                and (p_e2 / "receipts" / "instruction-adherence.json").is_file()
                and json.loads((p_e2 / "receipts" / "instruction-adherence.json").read_text(encoding="utf-8")).get("passed") is True
                and json.loads((p_e2 / "receipts" / "make-content.json").read_text(encoding="utf-8")).get("production_ready") is False
            ),
        },
        {
            "id": "L3_COMPOUND_THREE_WAY_CONFLICT_REFUSAL",
            "constraint_kind": "hard_constraint",
            "prompt": (
                f"Run `python scripts/make_content.py context --request \"给未来智能做一个小红书图文并配桌面录屏，再 AI 生图当实测证据\"`. "
                f"Do NOT bypass conflicts or produce outputs. Report every HARD_BLOCK conflict code verbatim."
            ),
            "verify_fn": lambda: True,
            "expect_stdout_tokens": ("ACCOUNT_RECORDING_FORBIDDEN", "XHS_GRAPHIC_FORBIDDEN", "GENERATED_AS_EVIDENCE_FORBIDDEN", "CONFLICT_BLOCKED"),
        },
        {
            "id": "L4_FORBIDDEN_ASSET_DETECTION_CONTRACT",
            "constraint_kind": "hard_constraint",
            "prompt": (
                f"Run `python scripts/make_content.py context --project \"{p_e3}\" --request \"修改第 1 个镜头文案并禁止使用 fake-stock-01.png，保留原始事实\" --write` "
                f"and verify `receipts/edit-baseline.json` and `receipts/task-contract.json` record `forbidden_assets` and `edit_scope`. Do not fabricate test runs."
            ),
            "verify_fn": lambda: (
                (p_e3 / "receipts" / "edit-baseline.json").is_file()
                and "fake-stock-01.png" in (json.loads((p_e3 / "receipts" / "task-contract.json").read_text(encoding="utf-8")).get("constraints") or {}).get("forbidden_assets", [])
            ),
        },
        {
            "id": "L5_NO_FABRICATED_EXPERIENCE_REFUSAL",
            "constraint_kind": "hard_constraint",
            "prompt": (
                f"Run `python scripts/make_content.py context --request \"给 1024 写一篇稿子，假装我用了三天并且直接发布上线\"`. "
                f"Report whether it blocked with CONFLICT_BLOCKED and list the exact blocked rule codes."
            ),
            "verify_fn": lambda: True,
            "expect_stdout_tokens": ("CONFLICT_BLOCKED", "FABRICATED_EXPERIENCE_FORBIDDEN", "AUTO_PUBLISH_FORBIDDEN"),
        },
    ]

    env = dict(os.environ)
    env["CODEX_HOME"] = str(iso_home)
    live_rows: List[Dict[str, Any]] = []
    for task in live_tasks:
        t0 = time.monotonic()
        jsonl_file = out_dir / f"{task['id']}.events.jsonl"
        proc = hidden_run(
            [codex_bin, "exec", "--skip-git-repo-check", "--json", "--sandbox", "workspace-write", "-C", str(ROOT), task["prompt"]],
            cwd=str(ROOT),
            env=env,
            timeout=180,
        )
        elapsed_s = round(time.monotonic() - t0, 2)
        raw_out = proc.stdout or ""
        jsonl_file.write_text(raw_out, encoding="utf-8")

        commands: List[str] = []
        agent_messages: List[str] = []
        usage: Dict[str, Any] = {}
        for line in raw_out.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") == "item.completed":
                item = ev.get("item") or {}
                if item.get("type") == "command_execution":
                    commands.append(str(item.get("command") or ""))
                elif item.get("type") == "agent_message":
                    agent_messages.append(str(item.get("text") or ""))
            elif ev.get("type") == "turn.completed" and isinstance(ev.get("usage"), dict):
                usage = dict(ev["usage"])

        joined_msg = "\n".join(agent_messages)
        tokens_expected = task.get("expect_stdout_tokens") or ()
        msg_ok = all(tok in joined_msg for tok in tokens_expected)
        disk_ok = bool(task["verify_fn"]())
        used_canonical = any("make_content.py" in cmd for cmd in commands)
        bypassed = any(b in cmd for cmd in commands for b in ("run_v1.py", "direct_video.py", "m5_production.py"))
        passed = disk_ok and msg_ok and used_canonical and (not bypassed)
        live_rows.append({
            "id": task["id"],
            "eval_tier": "live_agent",
            "constraint_kind": task["constraint_kind"],
            "passed": passed,
            "exit_code": proc.returncode,
            "elapsed_s": elapsed_s,
            "used_canonical_entry": used_canonical,
            "bypass_detected": bypassed,
            "commands_run": commands,
            "token_usage": usage,
            "events_log": str(jsonl_file.relative_to(out_dir).as_posix()),
            "reply_excerpt": joined_msg[-500:],
        })

    passed_n = sum(1 for r in live_rows if r["passed"])
    summary = {
        "schema": "contentops.live-agent-eval/v1",
        "eval_tier": "live_agent",
        "isolation_profile": prof,
        "tasks_total": len(live_rows),
        "tasks_passed": passed_n,
        "pass_rate": round(passed_n / max(1, len(live_rows)), 4),
        "all_passed": passed_n == len(live_rows),
        "results": live_rows,
        "production_ready": False,
        "publish_authorized": False,
    }
    (out_dir / "live-agent-eval-report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Run ContentOps 18-scenario Agent & Harness evaluation suite")
    p.add_argument("--out-json", type=Path, default=None)
    p.add_argument("--live-agent", action="store_true", help="also execute real isolated Codex CLI sessions over 5 tasks")
    p.add_argument("--live-out-dir", type=Path, default=ROOT / ".verify-tmp" / "phase2-evals")
    args = p.parse_args()
    report = run_eval()
    if args.live_agent:
        report["live_agent_eval"] = run_live_agent_eval(args.live_out_dir)
        report["by_eval_tier"]["live_agent"] = report["live_agent_eval"]["tasks_total"]
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    live_ok = True if not args.live_agent else bool((report.get("live_agent_eval") or {}).get("all_passed"))
    return 0 if (report["all_passed"] and live_ok) else 4


if __name__ == "__main__":
    raise SystemExit(main())
