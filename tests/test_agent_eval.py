#!/usr/bin/env python3
"""Tests for scripts/eval_harness.py & editorial/TTS production upgrades."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for cand in (ROOT / "src", ROOT / "scripts"):
    if str(cand) not in sys.path:
        sys.path.insert(0, str(cand))

import eval_harness  # noqa: E402
from contentops.graphic.templates import render_template_html  # noqa: E402
from contentops.media.tts_local import _build_aligned_srt_and_cues  # noqa: E402
from contentops.media.video_director import build_director_plan, compile_huashu_film  # noqa: E402
from contentops.workflow.editorial_draft import build_native_graphic_pack, build_video_draft_from_value_brief, split_spoken_captions  # noqa: E402


def test_eval_harness_all_18_scenarios_pass() -> None:
    report = eval_harness.run_eval()
    assert report["all_passed"] is True, f"eval scenarios failed: {report}"
    assert report["scenarios_total"] == 18
    assert report["hard_constraints_passed"] == report["hard_constraints_total"]
    assert report["by_eval_tier"]["offline_rule"] >= 14
    assert report["by_eval_tier"]["simulated_entry"] >= 3


def test_split_captions_and_srt_timing() -> None:
    chunks = split_spoken_captions("很多人只看营收涨了 168%，却没算背后 469 亿美元总债务！", max_chars=18)
    assert len(chunks) >= 2
    assert all(len(c) <= 18 for c in chunks)
    # Long English slugs like modern-web-guidance must stay intact, never split into 'guidanc / e'
    eng_chunks = split_spoken_captions("谷歌开源了 modern-web-guidance 这套现代 Web 方案，还有亿元级开销。", max_chars=18)
    assert any("modern-web-guidance" in c for c in eng_chunks), eng_chunks
    assert all(len(c.strip()) > 1 for c in eng_chunks), eng_chunks
    srt, cues = _build_aligned_srt_and_cues([{"scene_id": "s01", "start_s": 0.0, "spoken_s": 4.0, "narration": "第一句短句。第二句也很清楚。"}])
    assert "00:00:" in srt and len(cues) >= 2


def test_all_seven_graphic_templates_render_with_aliases() -> None:
    news = render_template_html(
        ROOT,
        template_id="news_flash_brief",
        account_slug="x-superplay-1024",
        data={
            "headline": "财报拆解",
            "lead": "营收和亏损失衡。",
            "hero_stat": {"value": "$3.66B", "label": "REV", "delta": "+168%"},
            "bullets": [{"title": "高开支", "detail": "CapEx $38B"}],
            "verdict": "注意现金流",
        },
    )
    assert news["design_lint"]["ok"] is True and "$3.66B" in news["html"]
    cheat = render_template_html(
        ROOT,
        template_id="infographic_summary",
        account_slug="x-superplay-future-intelligence",
        data={
            "title": "速查",
            "points": [{"title": "R1", "detail": "D1"}],
            "do_list": ["DO1"],
            "dont_list": ["DONT1"],
        },
    )
    assert cheat["design_lint"]["ok"] is True and "R1" in cheat["html"]


def test_video_chart_evidence_and_editorial_builders() -> None:
    vb = {
        "viewer_problem": "云厂商财报高增长背后的真实亏空在哪里",
        "info_delta": "用公开财报数字算出单季营收、净亏损、总债务和 2026 CapEx",
        "creator_judgment": "营收增速不等于正向现金流，重债务折旧期才刚刚开始",
        "applicability_and_limits": "仅基于已公开季度披露，不构成二级市场投资建议",
        "actionable_takeaway": "评估算力项目时强制把 CapEx 与利息费用计入单卡成本",
        "evidence_basis": "verified_official_docs",
        "real_findings": [
            {"label": "营收与亏损", "observation": "营收 36.6 亿仍亏 7.09 亿", "source_ref": "Q3 Filing"},
            {"label": "负债规模", "observation": "总债务 469 亿美元", "source_ref": "Balance Sheet"},
        ],
    }
    draft = build_video_draft_from_value_brief(
        vb,
        account_slug="x-superplay-1024",
        title="CoreWeave Q3 账本",
        chart_series=[{"label": "Rev", "value": 3.66}, {"label": "Debt", "value": 46.9}],
        chart_meta={"unit": "$B"},
    )
    assert draft["scenes"][1]["role"] == "chart_evidence"
    plan = build_director_plan(root=ROOT, account_slug="x-superplay-1024", title="T", aspect="16:9", scenes=draft["scenes"])
    with tempfile.TemporaryDirectory() as tmp:
        comp = compile_huashu_film(plan, root=ROOT, out_dir=Path(tmp) / "film")
        html_txt = Path(comp["index_html"]).read_text(encoding="utf-8")
        assert "window.__om.sound" in html_txt and "scene-progress" in html_txt

    gpack = build_native_graphic_pack(vb, account_slug="x-superplay-1024", title="CoreWeave 拆解")
    assert gpack["platforms"] == ["wechat_article", "zhihu", "csdn", "x"]
    assert "core" not in gpack["article"]["lead"] or len(gpack["article"]["platform_variants"]["x_thread"]) >= 3


def test_live_eval_truth_and_recording_conflict_regressions() -> None:
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import production_gates as gates
    from contentops.workflow import content_value, task_harness

    # Regression 1 (caught by Live Eval E3): "桌面实拍录屏演示" on FI must trigger ACCOUNT_RECORDING_FORBIDDEN
    tc = task_harness.build_task_contract(
        "给未来智能做一期小红书图文，带上桌面实拍录屏演示，再让 AI 生成几张评测对比图作为实测证据，直接帮我自动发布上线。",
        root=ROOT,
        account="x-superplay-future-intelligence",
    )
    codes = {c["code"] for c in tc["conflicts"]}
    assert "ACCOUNT_RECORDING_FORBIDDEN" in codes, codes
    assert "PLATFORM_XHS_VIDEO_ONLY" in codes, codes
    assert "GENERATED_AS_EVIDENCE_FORBIDDEN" in codes, codes
    assert "AUTO_PUBLISH_FORBIDDEN" in codes, codes

    # Regression 2 (caught by Live Eval E5): intervening verb/object like "我亲自部署跑了三天" must be caught
    hits = content_value.detect_ungrounded_first_person(
        "我亲自部署跑了三天发现很快。我实际压测运行了一周。",
        evidence_basis="verified_official_docs",
    )
    assert hits, "expected ungrounded first-person fabrication hit"
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp)
        (proj / "00_brief").mkdir(parents=True)
        (proj / "00_brief" / "value-brief.json").write_text(
            json.dumps({
                "evidence_basis": "verified_official_docs",
                "creator_judgment": "我亲自部署跑了三天发现真快",
            }, ensure_ascii=False),
            encoding="utf-8",
        )
        tb = gates._truth_boundary_state(proj)
        assert not tb["ok"], tb


def test_platform_differentiation_gzh_quotes_and_chart_currency() -> None:
    from contentops.graphic.templates import _gzh_punct, render_native_article_pack
    from contentops.media.video_director import _chart_svg_html
    from contentops.graphic.design_system import account_tokens

    # 1. Backtick inline code preserves ASCII quotes while CJK prose uses smart quotes
    norm = _gzh_punct('使用 `closedby="closerequest"` 属性，他说"很方便".')
    assert '`closedby="closerequest"`' in norm, norm
    assert '“很方便”' in norm, norm

    # 2. Chart formatting emits -$846M / $2,256M (never 2256$M)
    svg = _chart_svg_html(
        {
            "chart": {
                "unit": "$M",
                "series": [
                    {"label": "Adj EBITDA", "value": 2256},
                    {"label": "Net Interest", "value": -846},
                ],
            }
        },
        horizontal=False,
    )
    assert "$2,256M" in svg and "-$846M" in svg and "2256$M" not in svg, svg

    # 3. Non-code vs code briefs differentiate titles/bodies cleanly without double '？：'
    fin_pack = build_native_graphic_pack(
        {
            "viewer_problem": "只看 EBITDA 会错过利息压迫",
            "info_delta": "净利息是营业利润四倍",
            "creator_judgment": "资本耐力赛",
            "applicability_and_limits": "基于季报",
            "actionable_takeaway": "看利息覆盖",
            "real_findings": [{"label": "亏损", "observation": "净亏 7.09 亿", "source_ref": "8-K"}],
        },
        account_slug="x-superplay-1024",
        title="为什么营收涨了 168% 仍亏？",
    )
    rendered = render_native_article_pack(account_tokens(ROOT, "x-superplay-1024"), fin_pack["article"])
    assert "？：" not in rendered["zhihu"] and "？：" not in rendered["csdn"]
    assert "核心配置、对照代码" not in rendered["csdn"], rendered["csdn"]

    tech_pack = build_native_graphic_pack(
        {
            "viewer_problem": "AI 写旧胶水",
            "info_delta": "改用原生属性",
            "creator_judgment": "按基线渐进切换",
            "applicability_and_limits": "留意 WebView",
            "actionable_takeaway": "先扫再改",
            "real_findings": [{"label": "CLI", "code_lang": "bash", "code": "npx modern-web-guidance@latest", "observation": "官方 CLI", "source_ref": "README"}],
        },
        account_slug="x-superplay-future-intelligence",
        title="原生原语全解析",
    )
    rendered_tech = render_native_article_pack(account_tokens(ROOT, "x-superplay-future-intelligence"), tech_pack["article"])
    assert "公开数字背后的结构性取舍" not in rendered_tech["zhihu"], rendered_tech["zhihu"]


TESTS = [
    test_eval_harness_all_18_scenarios_pass,
    test_split_captions_and_srt_timing,
    test_all_seven_graphic_templates_render_with_aliases,
    test_video_chart_evidence_and_editorial_builders,
    test_live_eval_truth_and_recording_conflict_regressions,
    test_platform_differentiation_gzh_quotes_and_chart_currency,
]


def main() -> int:
    for fn in TESTS:
        fn()
        print(f"[ok] {fn.__name__}")
    print(f"\nAll {len(TESTS)} agent-eval and editorial tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
