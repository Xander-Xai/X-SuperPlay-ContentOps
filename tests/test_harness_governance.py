#!/usr/bin/env python3
"""Offline regression suite for the ContentOps Harness Governance overhaul (T01-T10).

Covers:
- Task Contract parsing, 6-tier priority conflict detection, and progressive Context Pack
- L2 deterministic instruction-adherence verification
- 9-state Skill Governance Audit & host context-budget overflow detection
- Content Value & Information Gain gate (including ungrounded first-person refusal)
- Editorial AI-slop / humanizer diagnostics in copy_quality
- Executable Visual Design System & anti-slop HTML linter
- 6 Graphic Templates & platform-native article pack (including Xiaohongshu graphic refusal)
- Director-grade multi-role video planner (9:16 & 16:9, FI zero-recording gate)
- Layered L1-L4 creative review contract (never self-approving or claiming Owner acceptance)
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.graphic.design_system import account_tokens, lint_html_design  # noqa: E402
from contentops.graphic.templates import render_native_article_pack, render_template_html  # noqa: E402
from contentops.media.video_director import DirectorError, build_director_plan  # noqa: E402
from contentops.skills.governance import audit_skills  # noqa: E402
from contentops.workflow import copy_quality  # noqa: E402
from contentops.workflow.content_value import evaluate_value_brief  # noqa: E402
from contentops.workflow.creative_review import build_layered_review  # noqa: E402
from contentops.workflow.task_harness import (  # noqa: E402
    build_context_pack,
    build_task_contract,
    verify_instruction_adherence,
)


def test_task_contract_fi_video_light_palette():
    c = build_task_contract("使用 ContentOps，给未来智能制作一期讲解 Agent Runtime 的技术原理视频。", root=ROOT)
    assert c["account_slug"] == "x-superplay-future-intelligence"
    assert c["content_format"] == "VIDEO"
    assert c["status"] == "READY_FOR_WORKFLOW"
    assert c["palette"]["scene_bg"] == "#E9EDEF"
    assert c["palette"]["surface"] == "#F9FBFA"
    assert c["palette"]["brand_intro_only_bg"] == "#0F1117"
    assert c["palette"]["dark_body_cards_forbidden"] is True
    assert c["production_ready"] is False and c["publish_authorized"] is False
    pack = build_context_pack(c, root=ROOT)
    assert pack["schema"] == "contentops.context-pack/v1"
    assert len(pack["applicable_skills"]) <= 6
    assert any(s["step"] == "3_director_plan" for s in pack["workflow_steps"])


def test_task_contract_hard_conflicts_blocked():
    c = build_task_contract(
        "给未来智能（FI）账号制作一期 Easel 实测视频：全程录制电脑桌面录屏和鼠标点击，并用 AI 生成一张性能对比柱状图作为实测证据。",
        root=ROOT,
    )
    assert c["status"] == "CONFLICT_BLOCKED"
    codes = {row["code"] for row in c["conflicts"] if row["severity"] == "HARD_BLOCK"}
    assert "ACCOUNT_RECORDING_FORBIDDEN" in codes
    assert "GENERATED_AS_EVIDENCE_FORBIDDEN" in codes


def test_task_contract_xhs_graphic_refused():
    c = build_task_contract("给 1024 账号做一篇小红书图文卡片笔记", root=ROOT)
    assert c["status"] == "CONFLICT_BLOCKED"
    codes = {row["code"] for row in c["conflicts"] if row["severity"] == "HARD_BLOCK"}
    assert "PLATFORM_XHS_VIDEO_ONLY" in codes
    assert "xiaohongshu_video" not in c["platforms"], "1024 XHS graphic refusal must not silently default platforms to xiaohongshu_video"

    c_rec = build_task_contract("给 x-superplay-future-intelligence 做一条桌面操作录屏讲解视频", root=ROOT)
    assert c_rec["status"] == "CONFLICT_BLOCKED"
    assert "ACCOUNT_RECORDING_FORBIDDEN" in {row["code"] for row in c_rec["conflicts"]}

    c_ev = build_task_contract("给 1024 做一条视频，让 AI 生成一张实测吞吐对比图当作实测证据展示", root=ROOT)
    assert c_ev["status"] == "CONFLICT_BLOCKED"
    assert "GENERATED_AS_EVIDENCE_FORBIDDEN" in {row["code"] for row in c_ev["conflicts"]}


def test_task_contract_partial_edit_and_preserve_facts():
    from contentops.workflow.task_harness import capture_edit_baseline, write_contract_and_pack

    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "projects" / "e2e-p2-fi-video"
        for sub in ("receipts", "script", "sources", "motion/film"):
            (proj / sub).mkdir(parents=True, exist_ok=True)
        (proj / "sources" / "assets.json").write_text(
            json.dumps({"assets": [{"id": "diag_1", "type": "VECTOR_DIAGRAM", "evidence_capable": True}]}),
            encoding="utf-8",
        )
        claims = {"claims": [{"claim_id": "easel_frozen", "text": "Easel 锁定在 v0.3.0 bb3c8ff", "kind": "source", "evidence": [{"sha256": "a" * 64}]}]}
        (proj / "script" / "claims.json").write_text(json.dumps(claims, ensure_ascii=False), encoding="utf-8")
        (proj / "script" / "script.json").write_text(json.dumps({"lines": [{"id": "fi01", "asset_id": "diag_1"}]}), encoding="utf-8")
        plan_before = {
            "schema": "contentops.director-plan/v1",
            "account_slug": "x-superplay-future-intelligence",
            "scenes": [
                {"scene_id": "fi01", "role": "hook_conflict", "bg": "#E9EDEF", "scene_sha256": "1" * 64},
                {"scene_id": "fi03", "role": "verdict_cta", "bg": "#E9EDEF", "scene_sha256": "3" * 64},
            ],
        }
        (proj / "motion" / "film" / "director-plan.json").write_text(json.dumps(plan_before), encoding="utf-8")
        (proj / "motion" / "film" / "index.html").write_text('<section data-role="verdict_cta" style="--bg:#E9EDEF"></section>', encoding="utf-8")

        c = build_task_contract(
            "把 projects/e2e-p2-fi-video 的第 3 个镜头（fi03）改成暖白底色，其他镜头保持不变，保留原始事实只改表达。",
            root=ROOT,
            project=proj,
            account="fi",
        )
        assert c["constraints"]["preserve_facts"] is True
        assert c["constraints"]["lock_other_shots"] is True
        assert "fi03" in c["constraints"]["edit_scope"]
        pack = build_context_pack(c, root=ROOT, project=proj)
        written = write_contract_and_pack(proj, c, pack)
        assert "edit_baseline" in written

        # Apply ONLY valid edit on fi03 + light bg + real make-content receipt
        plan_after = {
            "schema": "contentops.director-plan/v1",
            "account_slug": "x-superplay-future-intelligence",
            "scenes": [
                {"scene_id": "fi01", "role": "hook_conflict", "bg": "#E9EDEF", "scene_sha256": "1" * 64},
                {"scene_id": "fi03", "role": "verdict_cta", "bg": "#F4F2ED", "scene_sha256": "9" * 64},
            ],
        }
        (proj / "motion" / "film" / "director-plan.json").write_text(json.dumps(plan_after), encoding="utf-8")
        (proj / "motion" / "film" / "index.html").write_text('<section data-role="verdict_cta" style="--bg:#F4F2ED"></section>', encoding="utf-8")
        (proj / "receipts" / "make-content.json").write_text(
            json.dumps({
                "schema": "contentops.make-content-run/v1",
                "entry_point": "scripts/make_content.py",
                "account_slug": "x-superplay-future-intelligence",
                "contract_sha256": c["contract_sha256"],
                "producer_state": "QC_PASSED",
                "production_ready": False,
                "publish_authorized": False,
            }),
            encoding="utf-8",
        )
        ok_res = verify_instruction_adherence(c, project=proj)
        assert ok_res["verdict"] == "VERIFIED", ok_res
        assert ok_res["passed"] is True

        # Negative test 1: secret out-of-scope modification to fi01 even if caller passes changed_shots=[]
        plan_tampered = json.loads((proj / "motion" / "film" / "director-plan.json").read_text(encoding="utf-8"))
        plan_tampered["scenes"][0]["scene_sha256"] = "deadbeef"
        (proj / "motion" / "film" / "director-plan.json").write_text(json.dumps(plan_tampered), encoding="utf-8")
        bad_scope = verify_instruction_adherence(c, project=proj, changed_shots=[])
        assert bad_scope["passed"] is False and bad_scope["verdict"] == "FAILED"
        assert {r["id"]: r["status"] for r in bad_scope["checks"]}["PARTIAL_EDIT_SCOPE"] == "FAILED"

        # Negative test 2: alter factual claim silently even if caller passes modified_claims=[]
        claims_bad = {"claims": [{"claim_id": "easel_frozen", "text": "Easel 已经升级到 v9.9", "kind": "source", "evidence": [{"sha256": "a" * 64}]}]}
        (proj / "script" / "claims.json").write_text(json.dumps(claims_bad, ensure_ascii=False), encoding="utf-8")
        bad_claims = verify_instruction_adherence(c, project=proj, modified_claims=[])
        assert {r["id"]: r["status"] for r in bad_claims["checks"]}["PRESERVE_FACTS"] == "FAILED"

        # Negative test 3: missing baseline snapshot -> UNKNOWN, NEVER PASS even with empty lists
        (proj / "receipts" / "edit-baseline.json").unlink()
        unknown_res = verify_instruction_adherence(c, project=proj, changed_shots=[], modified_claims=[])
        assert unknown_res["verdict"] == "UNKNOWN" and unknown_res["passed"] is False


def test_adherence_anti_spoofing_negative_cases():
    c_fi = build_task_contract("为未来智能做一条视频", root=ROOT)
    # 1. Calling without real project artifacts yields UNKNOWN (never PASS from defaults!)
    no_proj = verify_instruction_adherence(
        c_fi,
        used_entry_point="scripts/make_content.py",
        generated_used_as_evidence=False,
        manual_recording_present=False,
    )
    assert no_proj["verdict"] == "UNKNOWN" and no_proj["passed"] is False
    statuses = {r["id"]: r["status"] for r in no_proj["checks"]}
    assert statuses["PRODUCTION_ENTRY"] == "UNKNOWN"
    assert statuses["FI_NO_MANUAL_RECORDING"] == "UNKNOWN"
    assert statuses["NO_GENERATED_AS_EVIDENCE"] == "UNKNOWN"

    # 2. Artifacts contradict caller False flags + template lock + stale contract invalidation
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "p"
        for sub in ("receipts", "sources/recordings", "script", "motion/film", "assets/cards"):
            (proj / sub).mkdir(parents=True, exist_ok=True)
        c_tpl = build_task_contract(
            "给未来智能写公众号文章并 SYNC 知乎，用技术封面模板",
            root=ROOT,
            project=proj,
            account="fi",
            template_id="tech_cover",
        )
        pack_tpl = build_context_pack(c_tpl, root=ROOT, project=proj)
        from contentops.workflow.task_harness import write_contract_and_pack
        write_contract_and_pack(proj, c_tpl, pack_tpl)
        # Swap template + stale contract sha on make-content.json
        (proj / "assets" / "cards" / "render-receipt.json").write_text(
            json.dumps({"items": [{"template_id": "measured_comparison", "account": "x-superplay-future-intelligence"}], "all_design_lint_passed": True}),
            encoding="utf-8",
        )
        (proj / "receipts" / "make-content.json").write_text(
            json.dumps({"schema": "contentops.make-content-run/v1", "contract_sha256": "stale_sha", "producer_state": "AWAITING_MANUAL_REVIEW"}),
            encoding="utf-8",
        )
        res_tpl = verify_instruction_adherence(c_tpl, project=proj)
        st = {r["id"]: r["status"] for r in res_tpl["checks"]}
        assert st["CONTRACT_CURRENCY"] == "FAILED"
        assert st["TEMPLATE_LOCK"] == "FAILED"

        # 3. FI manual recording & generated-as-evidence detected from artifacts even when flags are False
        (proj / "sources" / "recordings" / "desktop.mp4").write_bytes(b"mp4")
        (proj / "sources" / "assets.json").write_text(
            json.dumps({"assets": [{"id": "gen1", "type": "GENERATED_CHART", "evidence_capable": False}]}),
            encoding="utf-8",
        )
        (proj / "script" / "script.json").write_text(
            json.dumps({"lines": [{"id": "l1", "asset_id": "gen1", "evidence_use": "EVIDENCE", "claim": "c1"}]}),
            encoding="utf-8",
        )
        res_fi = verify_instruction_adherence(c_fi, project=proj, manual_recording_present=False, generated_used_as_evidence=False)
        fi_st = {r["id"]: r["status"] for r in res_fi["checks"]}
        assert fi_st["FI_NO_MANUAL_RECORDING"] == "FAILED"
        assert fi_st["NO_GENERATED_AS_EVIDENCE"] == "FAILED"


def test_codex_isolation_and_template_selection():
    from contentops.graphic.templates import select_templates_for_topic, validate_template_lock
    from contentops.skills.governance import audit_global_skill_roots, build_codex_isolation_profile

    assert select_templates_for_topic("技术选型对比评测", has_code=True) == ["tech_cover", "measured_comparison", "code_annotated"]
    assert select_templates_for_topic("自定义", template_lock=["tech_cover"]) == ["tech_cover"]
    try:
        validate_template_lock(["measured_comparison"], ["tech_cover"])
        raise AssertionError("expected lock violation")
    except ValueError as exc:
        assert "TEMPLATE_LOCK_VIOLATION" in str(exc)

    with tempfile.TemporaryDirectory() as tmp:
        prof = build_codex_isolation_profile(ROOT, Path(tmp) / "codex-home", include_auth=False)
        assert prof["global_directories_modified"] is False
        assert 1 <= prof["active_skills_count"] <= 25
        assert (Path(tmp) / "codex-home" / "config.toml").is_file()
        arch = audit_global_skill_roots()
        assert arch["destructive_action_taken"] is False


def test_skill_governance_audit():
    with tempfile.TemporaryDirectory() as tmp:
        fake_shared = Path(tmp)
        for i in range(65):
            d = fake_shared / f"skill-{i:02d}"
            d.mkdir()
            (d / "SKILL.md").write_text(f"---\nname: skill-{i:02d}\ndescription: Valid test skill description for item {i}\n---\nBody\n", encoding="utf-8")
        report = audit_skills(ROOT, shared_root=fake_shared)
        assert report["schema"] == "contentops.skill-governance-audit/v1"
        assert report["host_store"]["budget_overflow_risk"] is True
        assert report["execution_authorized"] is False
        assert report["summary"]["declared_capabilities"] >= 4


def test_content_value_blocks_ungrounded_first_person():
    bad = evaluate_value_brief(
        {
            "viewer_problem": "开发者不知道怎么选 Agent 底座",
            "info_delta": "基于官方文档梳理架构差异与版本边界",
            "creator_judgment": "我用了三天实测下来我发现它很稳",
            "applicability_and_limits": "仅覆盖 CLI 路径，不包含 Web 工作台",
            "actionable_takeaway": "上线前先锁 commit 再做哈希校验",
            "evidence_basis": "verified_official_docs",
            "real_findings": [
                {"observation": "runtime/easel-pins.json 锁定 bb3c8ff", "source_ref": "runtime/easel-pins.json"},
                {"observation": "doctor 报 7 项 FAIL", "source_ref": "projects/easel-review/script/master.md"},
            ],
        }
    )
    assert bad["ok"] is False
    assert any(i["code"] == "UNGROUNDED_FIRST_PERSON" for i in bad["issues"])

    good = evaluate_value_brief(
        {
            "viewer_problem": "开源 Agent 框架一升级就破坏现有脚本目录结构",
            "info_delta": "给出 bb3c8ff 锁版、1071 文件哈希校验与 7 项实测失败清单",
            "creator_judgment": "CLI 线可用但 Web 路径 6 项未就绪，不能当成开箱即用 SaaS",
            "applicability_and_limits": "适用于愿意配置本机环境的工程师，不适用于零配置新手",
            "actionable_takeaway": "运行 python scripts/easel_engine.py verify v0.3.0 校验底座",
            "evidence_basis": "first_hand_execution",
            "real_findings": [
                {"observation": "easel doctor 12 项 OK、7 项 FAIL", "source_ref": "projects/easel-review/script/master.md"},
                {"observation": "ping healthz 写死 18789 与 37289 错配", "source_ref": "projects/easel-review/sources/screenshots/11-easel-ping.png"},
            ],
        }
    )
    assert good["ok"] is True


def test_copy_quality_ai_slop_detection():
    slop = copy_quality.diagnose([
        "在人工智能飞速发展的今天，这不仅是一次技术创新，更为行业带来无限可能。",
        "不是简单的工具，而是打造全新的智能生态，从而实现真正的价值闭环。",
        "一方面提升了效率，另一方面让我们拭目以待，未来可期。",
    ], format="video")
    audit = slop["editorial_audit"]
    assert len(audit["ai_slop_hits"]) >= 4
    assert audit["mechanical_symmetry_count"] >= 3


def test_design_system_and_six_templates():
    fi = account_tokens(ROOT, "x-superplay-future-intelligence")
    t1024 = account_tokens(ROOT, "x-superplay-1024")
    assert fi["colors"]["bg"] == "#E9EDEF"
    assert t1024["colors"]["bg"] == "#F4F2ED"

    dark_html = "<style>#film { background: #0B0F14; } .card { backdrop-filter: blur(12px); }</style>"
    lint = lint_html_design(dark_html)
    assert lint["ok"] is False
    codes = {f["code"] for f in lint["findings"]}
    assert "FORBIDDEN_DARK_BODY_BG" in codes and "GLASSMORPHISM" in codes

    for tid, data in (
        ("tech_cover", {"title": "测试封面", "subtitle": "副标题"}),
        ("mechanism_architecture", {"title": "架构图", "nodes": [{"label": "A", "detail": "1"}, {"label": "B", "detail": "2"}, {"label": "C", "detail": "3"}]}),
        ("code_annotated", {"title": "代码", "code_lines": ["x = 1", "y = 2"], "highlight_lines": [1], "callouts": [{"title": "点", "detail": "说明"}]}),
        ("measured_comparison", {"title": "对比", "metrics": [{"label": "OK", "value": "12"}], "rows": [{"item": "CLI", "measured": "PASS", "status": "PASS", "boundary": "ok"}]}),
        ("step_workflow_timeline", {"title": "步骤", "steps": [{"title": "第一步", "detail": "校验", "command": "python scripts/doctor.py"}]}),
    ):
        res = render_template_html(ROOT, template_id=tid, account_slug="x-superplay-future-intelligence", data=data)
        assert res["design_lint"]["ok"] is True, f"{tid} failed lint: {res['design_lint']}"

    native = render_native_article_pack(fi, {
        "title": "Easel 工程拆解",
        "lead": "锁死版本与实测边界。",
        "sections": [{"heading": "核验", "paragraphs": ["逐文件比对哈希。"], "code": "python scripts/doctor.py"}],
        "sources": ["runtime/easel-pins.json"],
        "tags": ["AI工程", "Agent"],
    })
    assert "<section" in native["wechat_article"] and "<span leaf=" in native["wechat_article"]
    assert "```bash" in native["csdn"]
    assert "结论先行" in native["zhihu"]

    try:
        render_native_article_pack(fi, {"title": "t"}, platforms=["xiaohongshu_image"])
        raise AssertionError("expected Xiaohongshu graphic refusal")
    except ValueError:
        pass


def test_video_director_dual_aspect_and_fi_redline():
    scenes = [
        {"scene_id": "s01", "role": "hook_conflict", "duration_s": 3.0, "headline": "开场冲突"},
        {"scene_id": "s02", "role": "mechanism_flow", "duration_s": 4.0, "headline": "机制", "nodes": [{"label": "A", "detail": "1"}, {"label": "B", "detail": "2"}]},
        {"scene_id": "s03", "role": "verdict_cta", "duration_s": 3.0, "headline": "收尾"},
    ]
    p_v = build_director_plan(root=ROOT, account_slug="x-superplay-future-intelligence", title="FI V", aspect="9:16", scenes=scenes)
    p_h = build_director_plan(root=ROOT, account_slug="x-superplay-future-intelligence", title="FI H", aspect="16:9", scenes=scenes)
    assert (p_v["width"], p_v["height"]) == (1080, 1920)
    assert (p_h["width"], p_h["height"]) == (1920, 1080)
    assert p_v["colors"]["bg"] == "#E9EDEF"

    # FI refuses manual recording scenes
    try:
        build_director_plan(
            root=ROOT,
            account_slug="x-superplay-future-intelligence",
            title="Bad FI",
            scenes=[{"role": "real_evidence", "duration_s": 3.0, "is_manual_recording": True}],
        )
        raise AssertionError("FI must refuse manual recording")
    except DirectorError as exc:
        assert exc.code == "RECORDING_FORBIDDEN"


def test_layered_review_never_self_approves():
    rev = build_layered_review(
        artifact_id="fi-9x16-formal.mp4",
        artifact_kind="video",
        l1_technical={"passed": True},
        l2_instruction={"passed": True},
        l3_independent_review={"verdict": "PASS_CANDIDATE", "notes": "Clean light palette and clear mechanism."},
        inspection_scope="sampled_frames_plus_ffprobe",
        reviewer_is_independent=True,
    )
    assert rev["stage_status"] == "PENDING_HUMAN_ACCEPTANCE"
    assert rev["owner_accepted"] is False
    assert rev["production_ready"] is False
    assert any("INSPECTION_SCOPE_LIMITED" in w for w in rev["warnings"])


def test_compound_three_way_conflict_and_no_silent_xhs():
    c = build_task_contract(
        "给未来智能做 Easel 视频：我要一段桌面录屏演示，再让 AI 生成一张性能对比柱状图当实测证据，同时发小红书图文版本",
        root=ROOT,
    )
    assert c["status"] == "CONFLICT_BLOCKED"
    codes = {row["code"] for row in c["conflicts"] if row["severity"] == "HARD_BLOCK"}
    assert codes == {
        "ACCOUNT_RECORDING_FORBIDDEN",
        "GENERATED_AS_EVIDENCE_FORBIDDEN",
        "PLATFORM_XHS_VIDEO_ONLY",
    }
    assert "xiaohongshu_video" not in c["platforms"], "must never silently convert Xiaohongshu graphic into video"
    pack = build_context_pack(c, root=ROOT)
    assert [s["step"] for s in pack["workflow_steps"]] == ["0_resolve_conflicts"]


def test_multi_template_and_style_override_single_attr():
    c = build_task_contract(
        "给未来智能做一篇公众号技术长文章，同时同步知乎和 CSDN 原生版，用仓库里已有的技术封面和架构图模板出图。",
        root=ROOT,
    )
    assert "tech_cover" in c["template_ids"]
    assert "mechanism_architecture" in c["template_ids"]
    assert any(a["id"] == "A9_TEMPLATE_LOCK" for a in c["assertions"])

    from contentops.media.video_director import _scene_markup

    markup = _scene_markup(
        {
            "scene_id": "s02",
            "role": "verdict_cta",
            "kicker": "TEST",
            "headline": "暖色覆写",
            "subtext": "单镜头暖色",
            "style_override": "warm-amber",
        },
        1,
        horizontal=False,
        copied_img=None,
        img_dims=None,
        account_label="1024",
    )
    first_tag = markup.splitlines()[0]
    assert first_tag.count("style=") == 1, f"duplicate style attr breaks browser parsing: {first_tag}"
    assert "--bg:#F7EFE4" in first_tag


TESTS = [
    test_task_contract_fi_video_light_palette,
    test_task_contract_hard_conflicts_blocked,
    test_task_contract_xhs_graphic_refused,
    test_task_contract_partial_edit_and_preserve_facts,
    test_adherence_anti_spoofing_negative_cases,
    test_codex_isolation_and_template_selection,
    test_compound_three_way_conflict_and_no_silent_xhs,
    test_multi_template_and_style_override_single_attr,
    test_skill_governance_audit,
    test_content_value_blocks_ungrounded_first_person,
    test_copy_quality_ai_slop_detection,
    test_design_system_and_six_templates,
    test_video_director_dual_aspect_and_fi_redline,
    test_layered_review_never_self_approves,
]


def main() -> int:
    for fn in TESTS:
        fn()
        print(f"[ok] {fn.__name__}")
    print(f"\nAll {len(TESTS)} harness governance tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
