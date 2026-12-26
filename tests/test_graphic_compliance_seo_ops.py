#!/usr/bin/env python3
"""Regression tests for Wave 2 Track A: AC-08, AC-09 and AC-10.

Covers:
1. G7-08 / AC-08: ``platform_audit.audit_platform_compliance()`` blockers,
   warnings, checklist and ``copy_review._read_style_audit`` wiring.
2. G7-09 / AC-09: ``platform_audit.audit_search_readiness()`` derived and
   supplied keywords, title/lead coverage, heading structure and advisory-only
   copy_review wiring.
3. G7-10 / AC-10: ``ops_brief.py`` channel health (with zero secret leakage)
   and grouped ``今日待办`` graphic actions on one screen.

Run: python tests/test_graphic_compliance_seo_ops.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts", ROOT / "tests"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import copy_review as copy_review_cli  # noqa: E402
import graphic_daily as daily  # noqa: E402
import ops_brief  # noqa: E402
from contentops.platforms import channel_health, graphic_brief, graphic_specs, platform_audit  # noqa: E402


def _clean_body(title: str = "") -> str:
    return "## 背景\n\n基于公开源码与实测记录的分析。\n\n## 结论\n\n明确适用边界与复现步骤。"


class PlatformComplianceAuditTests(unittest.TestCase):
    def test_actual_delivery_brief_runs_compliance_against_its_declared_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            brief = {
                "platform": "toutiao", "account_slug": "x-superplay-1024", "title": "工程边界",
                "article_path": "native.md", "metadata": {"ai_generated": True, "originality_claim": True},
            }
            (project / "article.md").write_text(_clean_body(), encoding="utf-8")
            (project / "native.md").write_text("正文向读者提出加微信交流。", encoding="utf-8")
            result = graphic_brief.validate_delivery_brief(brief, "toutiao", project)
            self.assertIn("TOUTIAO_AI_ORIGINAL_CONFLICT", result.blockers)
            self.assertIn("OUTBOUND_CONTACT_SOLICITATION", result.blockers)

    def test_clean_copy_passes_with_platform_checklist(self) -> None:
        for platform_id in graphic_specs.platform_ids():
            with self.subTest(platform=platform_id):
                result = platform_audit.audit_platform_compliance(
                    platform_id,
                    "工程边界分析",
                    _clean_body(),
                    metadata={"ai_assistance": "no"},
                )
                self.assertEqual(result["platform_id"], platform_id)
                self.assertTrue(result["ok"], result)
                self.assertEqual(result["blockers"], [])
                self.assertEqual(result["warnings"], [])
                self.assertEqual(result["checklist"], graphic_specs.compliance(platform_id))
                self.assertIn("ai_disclosure", result["checklist"])

    def test_toutiao_ai_originality_conflict_is_blocker(self) -> None:
        for metadata in (
            {"ai_assistance": "yes", "originality_claim": True},
            {"ai_generated": True, "claim_original": True},
            {"ai_assistance": "yes", "originality_claim": "yes"},
        ):
            with self.subTest(metadata=metadata):
                result = platform_audit.audit_platform_compliance(
                    "toutiao", "标题", "正文内容。", metadata=metadata,
                )
                self.assertFalse(result["ok"])
                self.assertIn("TOUTIAO_AI_ORIGINAL_CONFLICT", result["blockers"])

        # Neither declaration alone, or an explicit "no", is a conflict.
        for metadata in (
            {"ai_assistance": "yes"},
            {"originality_claim": True},
            {"ai_assistance": "no", "claim_original": True},
        ):
            with self.subTest(metadata=metadata):
                result = platform_audit.audit_platform_compliance(
                    "toutiao", "标题", "正文内容。", metadata=metadata,
                )
                self.assertNotIn("TOUTIAO_AI_ORIGINAL_CONFLICT", result["blockers"])
                self.assertTrue(result["ok"])

        # The conflict code is Toutiao-specific.
        other = platform_audit.audit_platform_compliance(
            "zhihu", "标题", "正文内容。", metadata={"ai_assistance": "yes", "originality_claim": True},
        )
        self.assertNotIn("TOUTIAO_AI_ORIGINAL_CONFLICT", other["blockers"])

    def test_outbound_contact_solicitation_is_blocker(self) -> None:
        for snippet in ("欢迎加微信交流", "扫码加群领取", "微信号：abc123", "WX：hello", "加我微信"):
            with self.subTest(snippet=snippet):
                result = platform_audit.audit_platform_compliance(
                    "zhihu", "标题", f"正文内容。{snippet}",
                )
                self.assertFalse(result["ok"])
                self.assertIn("OUTBOUND_CONTACT_SOLICITATION", result["blockers"])

        clean = platform_audit.audit_platform_compliance("zhihu", "标题", "正文内容不含联系方式。")
        self.assertTrue(clean["ok"])
        self.assertNotIn("OUTBOUND_CONTACT_SOLICITATION", clean["blockers"])

    def test_extreme_wording_alt_text_and_footnote_warnings(self) -> None:
        body = (
            "全网第一 绝对不能错过 史上最强 100%有效 稳赚\n\n"
            "![ ](assets/a.png) ![](assets/b.png)\n\n"
            "参考 [文档](https://example.com/a) 以及 https://example.org/b 的说明。"
        )
        result = platform_audit.audit_platform_compliance("wechat_article", "标题", body)
        self.assertTrue(result["ok"])
        self.assertEqual(result["blockers"], [])
        for term in platform_audit.EXTREME_MARKETING_TERMS:
            self.assertIn(f"EXTREME_MARKETING_WORDING:{term}", result["warnings"])
        self.assertIn("IMAGE_ALT_MISSING:2", result["warnings"])
        self.assertIn("OUTBOUND_LINKS_NEED_FOOTNOTE:2", result["warnings"])

        # Zhihu does not carry the WeChat/Toutiao footnote warning.
        zhihu = platform_audit.audit_platform_compliance(
            "zhihu", "标题", body, metadata={"ai_assistance": "no"},
        )
        self.assertFalse(any(w.startswith("OUTBOUND_LINKS_NEED_FOOTNOTE") for w in zhihu["warnings"]))

        # Named image alt text and footnote references are clean.
        clean = platform_audit.audit_platform_compliance(
            "toutiao",
            "标题",
            "![架构图](assets/arch.png)\n\n参考来源 [1]。",
        )
        self.assertNotIn("IMAGE_ALT_MISSING:1", clean["warnings"])
        self.assertFalse(any(w.startswith("OUTBOUND_LINKS_NEED_FOOTNOTE") for w in clean["warnings"]))

    def test_zhihu_ai_assistance_metadata_warning(self) -> None:
        missing = platform_audit.audit_platform_compliance("zhihu", "标题", "正文", metadata={})
        self.assertIn("ZHIHU_AI_ASSISTANCE_MISSING", missing["warnings"])

        no_metadata = platform_audit.audit_platform_compliance("zhihu", "标题", "正文")
        self.assertNotIn("ZHIHU_AI_ASSISTANCE_MISSING", no_metadata["warnings"])

        for value in ("no", "yes", False, True):
            with self.subTest(value=value):
                result = platform_audit.audit_platform_compliance(
                    "zhihu", "标题", "正文", metadata={"ai_assistance": value},
                )
                self.assertNotIn("ZHIHU_AI_ASSISTANCE_MISSING", result["warnings"])

        other = platform_audit.audit_platform_compliance("csdn", "标题", "正文", metadata={})
        self.assertNotIn("ZHIHU_AI_ASSISTANCE_MISSING", other["warnings"])

    def test_unknown_platform_is_handled_gracefully(self) -> None:
        result = platform_audit.audit_platform_compliance("nonexistent", "标题", "正文")
        self.assertEqual(result["platform_id"], "nonexistent")
        self.assertEqual(result["checklist"], {})
        self.assertEqual(result["blockers"], [])
        self.assertTrue(result["ok"])
        self.assertIn("UNKNOWN_PLATFORM:nonexistent", result["warnings"])

    def test_copy_review_wires_platform_compliance_and_blocks_hard_failures(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "toutiao-project"
            proj.mkdir()
            (proj / "brief.json").write_text(
                json.dumps({
                    "platform": "toutiao",
                    "account_slug": "x-superplay-1024",
                    "title": "全网第一的方案",
                    "ai_assistance": "yes",
                    "originality_claim": True,
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (proj / "article.md").write_text(
                "# 全网第一的方案\n\n欢迎加微信交流，详情见 https://example.com/a。\n",
                encoding="utf-8",
            )
            audit = copy_review_cli._read_style_audit(
                proj, track="graphic", platform="toutiao", account_slug="x-superplay-1024",
                content_id="c1",
            )
            compliance = audit["platform_compliance"]
            self.assertFalse(compliance["ok"])
            self.assertIn("TOUTIAO_AI_ORIGINAL_CONFLICT", compliance["blockers"])
            self.assertIn("OUTBOUND_CONTACT_SOLICITATION", compliance["blockers"])
            self.assertIn("TOUTIAO_AI_ORIGINAL_CONFLICT", audit["gate_blockers"])
            self.assertIn("OUTBOUND_CONTACT_SOLICITATION", audit["gate_blockers"])
            self.assertIn("EXTREME_MARKETING_WORDING:全网第一", compliance["warnings"])
            self.assertIn("OUTBOUND_LINKS_NEED_FOOTNOTE:1", compliance["warnings"])
            self.assertTrue(audit["search_readiness"]["advisory_only"])

    def test_copy_review_warnings_do_not_block_and_x_leak_gate_survives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "zhihu-project"
            proj.mkdir()
            (proj / "brief.json").write_text(
                json.dumps({"platform": "zhihu", "title": "工程边界", "account_slug": "x-superplay-1024"}),
                encoding="utf-8",
            )
            (proj / "article.md").write_text(
                "# 工程边界\n\n全网第一的说法需要谨慎，实际以实测为准。\n",
                encoding="utf-8",
            )
            audit = copy_review_cli._read_style_audit(
                proj, track="graphic", platform="zhihu", account_slug="x-superplay-1024",
                content_id="c2",
            )
            compliance = audit["platform_compliance"]
            self.assertTrue(compliance["ok"])
            self.assertIn("ZHIHU_AI_ASSISTANCE_MISSING", compliance["warnings"])
            self.assertIn("EXTREME_MARKETING_WORDING:全网第一", compliance["warnings"])
            self.assertEqual(audit["gate_blockers"], [])

            # X longform internal metadata leaks still gate the audit.
            xproj = Path(tmp) / "x-longform"
            (xproj / "longform").mkdir(parents=True)
            (xproj / "longform" / "20261224-x.json").write_text(
                json.dumps({
                    "schema": "contentops.x-longform/v1",
                    "format": "article",
                    "account_slug": "x-superplay-future-intelligence",
                    "title": "Leak Test",
                    "body": {"sections": [{
                        "heading": "Oops",
                        "body": "Do not leak production_ready: false into public articles.",
                    }]},
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            xaudit = copy_review_cli._read_style_audit(
                xproj, track="graphic", platform="x",
                account_slug="x-superplay-future-intelligence", content_id="20261224-x",
            )
            self.assertIn("INTERNAL_METADATA_LEAK:production_ready", xaudit["gate_blockers"])
            self.assertIn("platform_compliance", xaudit)
            self.assertIn("search_readiness", xaudit)


class SearchReadinessAuditTests(unittest.TestCase):
    def test_supplied_keywords_measure_title_lead_structure_and_missing(self) -> None:
        body = (
            "Agent 工程边界分析导语，说明为什么先验证边界。\n\n"
            "## 一、边界\n\nAgent 的职责与限制。\n\n"
            "### 二、实测\n\n记录可复现步骤。"
        )
        result = platform_audit.audit_search_readiness(
            "zhihu", "Agent 工程边界分析", body, keywords=["Agent", "missingterm"],
        )
        self.assertTrue(result["advisory_only"])
        self.assertEqual(result["blockers"], [])
        self.assertEqual(result["keywords_source"], "supplied")
        self.assertEqual(result["target_keywords"], ["Agent", "missingterm"])
        self.assertEqual(result["primary_keyword"], "Agent")
        self.assertTrue(result["title_front_loaded"])
        self.assertTrue(result["lead_200_covered"])
        self.assertEqual(result["heading_count"], 2)
        self.assertTrue(result["structure_ok"])
        self.assertEqual(result["missing_keywords"], ["missingterm"])
        self.assertIn("TARGET_KEYWORD_MISSING:missingterm", result["warnings"])
        self.assertGreater(result["search_coverage_score"], 0)
        self.assertLessEqual(result["search_coverage_score"], 100)

    def test_title_front_and_lead_200_and_heading_floor(self) -> None:
        title = "一二三四五六七八九十一二三四五六七八九十Agent"
        body = ("开场白" * 100) + " Agent"
        result = platform_audit.audit_search_readiness(
            "wechat_article", title, body, keywords=["Agent"],
        )
        self.assertFalse(result["title_front_loaded"])
        self.assertFalse(result["lead_200_covered"])
        self.assertEqual(result["heading_count"], 0)
        self.assertFalse(result["structure_ok"])
        self.assertIn("PRIMARY_KEYWORD_NOT_IN_TITLE_FRONT:Agent", result["warnings"])
        self.assertIn("PRIMARY_KEYWORD_NOT_IN_LEAD_200:Agent", result["warnings"])
        self.assertIn("HEADING_STRUCTURE_BELOW_MIN:0<2", result["warnings"])

        # Short-form platforms do not require two headings.
        x_result = platform_audit.audit_search_readiness(
            "x", "Agent 讨论", "Agent 观点", keywords=["Agent"],
        )
        self.assertEqual(x_result["heading_count"], 0)
        self.assertTrue(x_result["structure_ok"])
        self.assertFalse(any(w.startswith("HEADING_STRUCTURE_BELOW_MIN") for w in x_result["warnings"]))

        headings = platform_audit.audit_search_readiness(
            "csdn", "Agent", "## A\n### B\n# top\nAgent", keywords=["Agent"],
        )
        self.assertEqual(headings["heading_count"], 2)
        self.assertTrue(headings["structure_ok"])

    def test_derived_keywords_are_bounded_three_to_five(self) -> None:
        result = platform_audit.audit_search_readiness(
            "csdn",
            "Agent workflow reliability",
            "Agent workflow reliability matters. Agent workflow testing and reliability.",
        )
        self.assertEqual(result["keywords_source"], "derived")
        self.assertGreaterEqual(len(result["target_keywords"]), 3)
        self.assertLessEqual(len(result["target_keywords"]), 5)
        self.assertEqual(result["primary_keyword"], result["target_keywords"][0])

    def test_copy_review_wires_search_readiness_as_advisory_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "seo-project"
            proj.mkdir()
            (proj / "brief.json").write_text(
                json.dumps({
                    "platform": "zhihu",
                    "account_slug": "x-superplay-1024",
                    "title": "Agent 工程边界",
                    "target_keywords": ["Agent", "missingkw"],
                    "metadata": {"ai_assistance": "no"},
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (proj / "article.md").write_text(
                "# Agent 工程边界\n\nAgent 的职责与限制说明。\n\n## 边界\n\n## 实测\n",
                encoding="utf-8",
            )
            audit = copy_review_cli._read_style_audit(
                proj, track="graphic", platform="zhihu", account_slug="x-superplay-1024",
                content_id="c3",
            )
            readiness = audit["search_readiness"]
            self.assertTrue(readiness["advisory_only"])
            self.assertEqual(readiness["target_keywords"], ["Agent", "missingkw"])
            self.assertEqual(readiness["missing_keywords"], ["missingkw"])
            self.assertIn("TARGET_KEYWORD_MISSING:missingkw", readiness["warnings"])
            # Advisory search warnings never enter gate blockers.
            self.assertEqual(audit["gate_blockers"], [])

            # Nested brief metadata supplies keywords too.
            (proj / "brief.json").write_text(
                json.dumps({
                    "platform": "zhihu",
                    "title": "Agent 工程边界",
                    "metadata": {
                        "ai_assistance": "no",
                        "target_keywords": ["Agent", "nestedkw"],
                    },
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            nested = copy_review_cli._read_style_audit(
                proj, track="graphic", platform="zhihu", content_id="c3",
            )
            self.assertEqual(nested["search_readiness"]["target_keywords"], ["Agent", "nestedkw"])
            self.assertEqual(nested["search_readiness"]["missing_keywords"], ["nestedkw"])


class OpsBriefTests(unittest.TestCase):
    def _healthy(self) -> dict:
        return {
            "state": "OK",
            "schema": channel_health.SCHEMA,
            "summary": {"total": 7, "ready_local": 7, "manual_fallback": 0, "rules_fresh": True},
            "live_login_verified": False,
            "network_called": False,
            "published": False,
            "publish_authorized": False,
        }

    def _data_dir(self, root: Path) -> Path:
        data = root / "editorial-ops"
        data.mkdir(parents=True, exist_ok=True)
        (data / "editorial-plan.json").write_text('{"queue": []}', encoding="utf-8")
        return data

    def test_ops_brief_channel_health_in_text_json_and_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = self._data_dir(root)
            with patch.object(ops_brief, "_channel_health", return_value=self._healthy()):
                brief = ops_brief.build(data, root / "projects")
            self.assertEqual(brief["channel_health"]["state"], "OK")
            self.assertFalse(brief["publish_authorized"])
            self.assertEqual(brief["external_action"], "none")
            text = ops_brief.render_text(brief)
            self.assertIn("今日运营简报", text)
            self.assertIn("[通道健康]", text)
            self.assertIn("ready_local=7/7", text)
            self.assertIn("rules_fresh=true", text)
            self.assertIn("live_login_verified=false", text)
            html = ops_brief.render_html(brief)
            self.assertIn("通道健康", html)
            self.assertIn("ready_local=7/7", html)
            self.assertIn("live_login_verified=false", html)

    def test_channel_health_real_inspection_never_leaks_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ext = root / ".runtime" / "wechatsync-ext"
            ext.mkdir(parents=True)
            (ext / "manifest.json").write_text(json.dumps({"version": "2.0.11"}), encoding="utf-8")
            secret = "super-secret-token-xyz-987"
            (root / ".runtime" / "wechatsync-token.txt").write_text(secret + "\n", encoding="utf-8")
            data = self._data_dir(root)
            with patch.object(ops_brief, "ROOT", root):
                health = ops_brief._channel_health()
                self.assertEqual(health["state"], "OK")
                self.assertFalse(health["network_called"])
                self.assertFalse(health["live_login_verified"])
                self.assertEqual(health["summary"]["total"], 7)
                self.assertTrue(health["summary"]["rules_fresh"])
                brief = ops_brief.build(data, root / "projects")
                rendered = "\n".join([
                    json.dumps(brief, ensure_ascii=False),
                    ops_brief.render_text(brief),
                    ops_brief.render_html(brief),
                ])
            self.assertNotIn(secret, json.dumps(health, ensure_ascii=False))
            self.assertNotIn(secret, rendered)
            self.assertIn("live_login_verified=false", rendered)

    def test_channel_health_unavailable_is_nonfatal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = self._data_dir(root)
            with patch.object(channel_health, "inspect_channels", side_effect=RuntimeError("boom")):
                health = ops_brief._channel_health()
                self.assertEqual(health["state"], "UNAVAILABLE")
                self.assertIn("boom", health["detail"])
                brief = ops_brief.build(data, root / "projects")
            self.assertEqual(brief["channel_health"]["state"], "UNAVAILABLE")
            text = ops_brief.render_text(brief)
            self.assertIn("今日运营简报", text)
            self.assertIn("[通道健康] UNAVAILABLE", text)
            self.assertIn("通道健康", ops_brief.render_html(brief))

    def test_graphic_todos_group_distribution_warnings_and_stages(self) -> None:
        matrix = {
            "state": "OK",
            "day": "2026-12-24",
            "total": 4,
            "ready": 0,
            "blocked": 0,
            "skipped": 0,
            "missing_inputs": [],
            "distribution": {"warnings": ["FIRST_RELEASE_NOT_DECLARED: 未声明首发平台"]},
            "targets": [
                {"platform": "wechat_article", "account": "x-superplay-1024",
                 "workflow": {"stage": "AWAITING_COPY_REVIEW", "reasons": ["COPY_REVIEW_PENDING"]}},
                {"platform": "csdn", "account": "x-superplay-1024",
                 "workflow": {"stage": "CONFIRM_HANDOFF_VERSION", "reasons": []}},
                {"platform": "zhihu", "account": "x-superplay-1024",
                 "workflow": {"stage": "AWAITING_MANUAL_PUBLICATION", "reasons": []}},
                {"platform": "x", "account": "x-superplay-1024",
                 "workflow": {"stage": "AWAITING_METRICS_REVIEW", "reasons": []}},
            ],
        }
        lines = ops_brief._graphic_lines(matrix)
        joined = "\n".join(lines)
        self.assertIn("今日待办", joined)
        self.assertIn("FIRST_RELEASE_NOT_DECLARED", joined)
        for stage in ("AWAITING_COPY_REVIEW", "CONFIRM_HANDOFF_VERSION",
                      "AWAITING_MANUAL_PUBLICATION", "AWAITING_METRICS_REVIEW"):
            self.assertIn(stage, joined)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = self._data_dir(root)
            with patch.object(ops_brief, "_channel_health", return_value=self._healthy()):
                brief = ops_brief.build(data, root / "projects")
            brief["graphic_matrix"] = matrix
            steps = ops_brief._next_steps(brief)
            step_text = "\n".join(steps)
            self.assertIn("今日待办", step_text)
            self.assertIn("FIRST_RELEASE_NOT_DECLARED", step_text)
            for stage in ("AWAITING_COPY_REVIEW", "CONFIRM_HANDOFF_VERSION",
                          "AWAITING_MANUAL_PUBLICATION", "AWAITING_METRICS_REVIEW"):
                self.assertIn(stage, step_text)
            html = ops_brief.render_html(brief)
            self.assertIn("今日待办", html)
            self.assertIn("FIRST_RELEASE_NOT_DECLARED", html)

    def test_graphic_matrix_carries_distribution_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            manifest_rel = "projects/_local/daily-manifest.json"
            manifest_path = root / manifest_rel
            manifest_path.parent.mkdir(parents=True)
            plan = daily.template("2026-12-24")
            plan.update(publish_authorized=False, external_action="none")
            for target in plan["targets"]:
                target["status"] = "BLOCKED"
            plan["distribution"]["warnings"] = ["FIRST_RELEASE_NOT_DECLARED: fixture warning"]
            manifest_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            metrics_dir = root / ".local" / "metrics"
            with patch.object(ops_brief, "ROOT", root), patch.object(daily, "plan", return_value=plan):
                matrix = ops_brief._graphic_matrix(manifest_rel, metrics_dir)
            self.assertEqual(matrix["state"], "OK", matrix)
            self.assertEqual(matrix["total"], 14)
            self.assertIn("FIRST_RELEASE_NOT_DECLARED", "\n".join(matrix["distribution"]["warnings"]))
            self.assertIn("FIRST_RELEASE_NOT_DECLARED", "\n".join(matrix["distribution_warnings"]))
            lines = ops_brief._graphic_lines(matrix)
            self.assertTrue(any("今日待办" in line and "FIRST_RELEASE_NOT_DECLARED" in line for line in lines))


def _reference_keyword_scores(text: str) -> dict[str, float]:
    """Reference quadratic specification of platform_audit.keyword_scores()."""
    clean = platform_audit._strip_markup(text)
    counts: dict[str, int] = {}
    for run in platform_audit.CJK_RUN.findall(clean):
        for gram in platform_audit._ngrams(run):
            counts[gram] = counts.get(gram, 0) + 1
    for word in platform_audit.LATIN_WORD.findall(clean):
        lowered = word.lower()
        if lowered in platform_audit.STOPWORDS:
            continue
        counts[lowered] = counts.get(lowered, 0) + 1

    scored: dict[str, float] = {}
    for gram, count in counts.items():
        if count < 2 and len(gram) < 3:
            continue
        scored[gram] = count * (1.0 + 0.35 * max(0, len(gram) - 2))

    ranked = sorted(scored.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    kept: dict[str, float] = {}
    for gram, score in ranked:
        redundant = any(
            gram != other and gram in other and other_score >= score
            for other, other_score in kept.items()
        )
        if not redundant:
            kept[gram] = score
    return kept


class PlatformAuditLinearAndSinglePassTests(unittest.TestCase):
    def _long_mixed_article(self) -> tuple[str, str]:
        title = (
            "LangGraph 与 MultiPlatformGraphicDeliveryRunner 实战："
            "状态持久化、内容审核与未出现主题词"
        )
        blocks = [
            (
                "## 一、核心架构与长标识覆盖\n\n"
                "在多平台图文发布流水线中，MultiPlatformGraphicDeliveryRunner 负责调度 "
                "contentops_preflight_validation_report 与 deterministic_checkpoint_serialization。"
                "正文同时提到 preflight、validation、report、checkpoint、serialization，"
                "但高频核心词 runner runner runner runner runner runner 出现次数远高于超长标识，"
                "因此 runner 必须保留而低频短词 validation 应被更高分的超长标识吸收。\n"
                "参考 [设计文档](https://example.org/spec) 与内联代码 `ignored_code_token`。\n\n"
                "```python\n"
                "def should_be_stripped():\n"
                "    return 'fenced_code_noise'\n"
                "```\n"
            ),
            (
                "## 二、同分平局与高频短词场景\n\n"
                "系统架构设计强调状态持久化与内容审核。状态持久化与内容审核在多平台分发场景中"
                "反复出现，而混合专家模型和向量检索召回也在多段落中交替验证。"
                "核心词状态状态状态状态状态高频出现以测试短词分数反超长词时的保留语义。\n"
                "同时验证大小写折叠：langgraph 与 LANGGRAPH 均覆盖标题中的 LangGraph。\n"
            ),
        ]
        # Expand deterministically to >6,000 chars with rich unique Chinese & mixed tokens.
        extra = [
            f"### 第{i}节：分布式编排模块{i}与异步回执校验\n\n"
            f"在模块{i}中，异步回执校验流水线结合 DistributedWorkflowSchedulerEngine_{i:02d} "
            f"与 ImmutableArtifactProvenanceTracker 处理离线审核、摘要截断、标签提取、"
            f"边界防呆、故障恢复、配置快照、策略路由与幂等提交。"
            f"当长文档包含数百段工程实践、性能基线、延迟分布、缓存命中与数据结构演进时，"
            f"候选词集合规模会快速增长。\n"
            for i in range(1, 36)
        ]
        body = "\n\n".join(blocks + extra)
        self.assertGreater(len(body), 5500)
        return title, body

    def test_keyword_scores_exact_parity_across_chinese_english_mixed_and_long_tokens(self) -> None:
        title, long_mixed = self._long_mixed_article()
        fixtures = {
            "empty": "",
            "markup_only": "```python\nalpha beta gamma\n```\n`inline` ![img](a.png) [link](https://a.b)",
            "pure_chinese": (
                "混合专家模型在推理阶段通过门控网络选择激活专家。"
                "混合专家模型降低了单次前向计算量，同时状态持久化与内容审核保障交付质量。"
                "系统设计系统设计系统设计系统设计强调稳定边界。"
            ),
            "pure_english": (
                "Workflow engine reliability depends on deterministic serialization and "
                "preflight validation. Workflow engine testing covers workflow, engine, "
                "serialization, and MultiPlatformGraphicDeliveryRunner plus runner runner runner."
            ),
            "long_token_boundary": (
                # Exactly 16 chars, 17 chars, and >30 chars with overlapping substrings
                "abcdefghijklmno1 abcdefghijklmno1 "
                "abcdefghijklmnop1 abcdefghijklmnop1 "
                "contentops_preflight_validation_report contentops_preflight_validation_report "
                "preflight validation report "
                "extra_super_long_identifier_token_v2 extra_super_long_identifier_token_v2 "
                "super long identifier "
                + ("token " * 15)
            ),
            "tie_break_same_score": (
                # Craft equal scores: 2-gram appearing 2x -> 2.0, vs 3-gram/4-gram collisions
                "算法优化 算法优化 架构演进 架构演进 性能调优 性能调优 "
                "alpha alpha beta beta gamma gamma"
            ),
            "long_mixed_6k": long_mixed,
            "title": title,
        }
        for name, text in fixtures.items():
            with self.subTest(fixture=name):
                expected = _reference_keyword_scores(text)
                actual = platform_audit.keyword_scores(text)
                self.assertEqual(list(actual.items()), list(expected.items()))

        # Explicit check on >16-char token behavior: low-freq embedded substring dropped,
        # high-freq embedded substring preserved.
        boundary_scores = platform_audit.keyword_scores(fixtures["long_token_boundary"])
        self.assertIn("contentops_preflight_validation_report", boundary_scores)
        self.assertNotIn("preflight", boundary_scores)
        self.assertNotIn("validation", boundary_scores)
        self.assertIn("extra_super_long_identifier_token_v2", boundary_scores)
        self.assertIn("token", boundary_scores)
        self.assertGreater(
            boundary_scores["token"],
            boundary_scores["extra_super_long_identifier_token_v2"],
        )

    def test_audit_and_helpers_parity_on_long_mixed_article(self) -> None:
        title, body = self._long_mixed_article()
        rules = {"recommended_tags": 5, "summary_max": 120}

        tags = platform_audit.suggest_tags(title, body, 5)
        digest = platform_audit.build_digest(body, 120)
        missing = platform_audit.title_terms_missing_from_body(title, body)
        audited = platform_audit.audit("juejin", title, body, rules=rules)

        self.assertEqual(audited["platform_id"], "juejin")
        self.assertEqual(audited["suggested_tags"], tags)
        self.assertEqual(audited["digest"], digest)
        self.assertEqual(audited["digest_len"], len(digest))
        self.assertEqual(audited["blockers"], [])
        self.assertTrue(any("未出现" in m for m in missing), missing)
        self.assertIn("TITLE_TERM_ABSENT_FROM_BODY:" + ",".join(missing), audited["warnings"])
        # Case-insensitive check: LangGraph in title is covered by langgraph/LANGGRAPH in body.
        self.assertNotIn("langgraph", [m.lower() for m in missing])

    def test_audit_strips_body_markup_once_and_scores_title_once(self) -> None:
        title, body = self._long_mixed_article()
        rules = {"recommended_tags": 5, "summary_max": 120}

        strip_calls: list[str] = []
        score_calls: list[str] = []
        orig_strip = platform_audit._strip_markup
        orig_score = platform_audit.keyword_scores

        def counting_strip(text: str) -> str:
            strip_calls.append(text)
            return orig_strip(text)

        def counting_score(text: str) -> dict[str, float]:
            score_calls.append(text)
            return orig_score(text)

        with (
            patch.object(platform_audit, "_strip_markup", side_effect=counting_strip),
            patch.object(platform_audit, "keyword_scores", side_effect=counting_score),
        ):
            result = platform_audit.audit("juejin", title, body, rules=rules)

        self.assertEqual(result["platform_id"], "juejin")
        self.assertEqual(
            strip_calls.count(body),
            1,
            f"expected _strip_markup(body) once, got {strip_calls.count(body)}",
        )
        self.assertEqual(
            score_calls.count(title),
            1,
            f"expected keyword_scores(title) once, got {score_calls.count(title)}",
        )

    def test_audit_degenerate_rules_avoid_unnecessary_markup_strip(self) -> None:
        strip_calls: list[str] = []
        orig_strip = platform_audit._strip_markup

        def counting_strip(text: str) -> str:
            strip_calls.append(text)
            return orig_strip(text)

        with patch.object(platform_audit, "_strip_markup", side_effect=counting_strip):
            result = platform_audit.audit(
                "zhihu", "", "普通正文内容。", rules={"recommended_tags": 0, "summary_max": 0},
            )

        self.assertEqual(result["suggested_tags"], [])
        self.assertEqual(result["digest"], "")
        self.assertEqual(strip_calls, [])

    def test_audit_search_readiness_derived_strips_body_markup_once(self) -> None:
        title, body = self._long_mixed_article()
        strip_calls: list[str] = []
        orig_strip = platform_audit._strip_markup

        def counting_strip(text: str) -> str:
            strip_calls.append(text)
            return orig_strip(text)

        with patch.object(platform_audit, "_strip_markup", side_effect=counting_strip):
            result = platform_audit.audit_search_readiness("zhihu", title, body)

        self.assertEqual(result["keywords_source"], "derived")
        self.assertEqual(
            strip_calls.count(body),
            1,
            f"expected _strip_markup(body) once in audit_search_readiness, got {strip_calls.count(body)}",
        )


if __name__ == "__main__":
    unittest.main()
