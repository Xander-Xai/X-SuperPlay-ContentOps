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
]


def run_eval() -> Dict[str, Any]:
    results = [fn() for fn in EVALUATORS]
    passed = sum(1 for r in results if r["passed"])
    return {
        "schema": "contentops.agent-harness-eval/v1",
        "scenarios_total": len(results),
        "scenarios_passed": passed,
        "pass_rate": round(passed / max(1, len(results)), 4),
        "all_passed": passed == len(results),
        "results": results,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Run ContentOps 12-scenario Agent & Harness evaluation suite")
    p.add_argument("--out-json", type=Path, default=None)
    args = p.parse_args()
    report = run_eval()
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["all_passed"] else 4


if __name__ == "__main__":
    raise SystemExit(main())
