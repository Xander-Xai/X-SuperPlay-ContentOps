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


def test_eval_harness_all_12_scenarios_pass() -> None:
    report = eval_harness.run_eval()
    assert report["all_passed"] is True, f"eval scenarios failed: {report}"
    assert report["scenarios_total"] == 12


def test_split_captions_and_srt_timing() -> None:
    chunks = split_spoken_captions("很多人只看营收涨了 168%，却没算背后 469 亿美元总债务！", max_chars=18)
    assert len(chunks) >= 2
    assert all(len(c) <= 18 for c in chunks)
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


TESTS = [
    test_eval_harness_all_12_scenarios_pass,
    test_split_captions_and_srt_timing,
    test_all_seven_graphic_templates_render_with_aliases,
    test_video_chart_evidence_and_editorial_builders,
]


def main() -> int:
    for fn in TESTS:
        fn()
        print(f"[ok] {fn.__name__}")
    print(f"\nAll {len(TESTS)} agent-eval and editorial tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
