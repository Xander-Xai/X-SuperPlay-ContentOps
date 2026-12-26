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


if __name__ == "__main__":
    unittest.main()
