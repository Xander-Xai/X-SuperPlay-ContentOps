"""Regression checks for the single source of truth and startup reminders.

These tests prevent silently removing the sustainable-creation entry points.
They do not claim to certify platform compliance, growth, or live X activity.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PRINCIPLE = "01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md"
REMINDER = "守规则、做原创、稳节奏、重反馈、持续迭代"
SOP = "01-Strategy/X-Original-Content-Rewards-Growth-V1.md"


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class SustainableStrategyTest(unittest.TestCase):
    def test_single_canonical_principle_has_quality_safety_and_learning(self):
        body = read(PRINCIPLE)
        for phrase in (REMINDER, "平台", "原创", "人工", "复盘", "降量", "不保证"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, body)

    def test_all_interactive_entrypoints_point_to_one_principle(self):
        for path in ("README.md", "AGENTS.md", "CLAUDE.md",
                     ".github/copilot-instructions.md",
                     "01-Strategy/README.md",
                     "03-Execution/Platforms/X.md",
                     "90-Templates/weekly-contentops-review.md"):
            with self.subTest(path=path):
                self.assertIn("Sustainable-Creation-and-Platform-Compliance-20261113.md",
                              read(path))

    def test_agent_entrypoints_request_a_reminder_not_only_a_link(self):
        for path in ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md"):
            with self.subTest(path=path):
                self.assertIn(REMINDER, read(path))

    def test_current_x_target_is_not_an_automatic_or_guaranteed_quota(self):
        sop = read(SOP)
        self.assertTrue(sop.startswith("# X（Twitter）商业化增长 SOP V2.0-R1"))
        self.assertIn("实验参数", sop)
        self.assertIn("0–3", sop)
        self.assertIn("≤120", sop)
        self.assertIn("人工", sop)
        self.assertIn("不", sop)
        principle = read(PRINCIPLE)
        self.assertIn("实验目标 2 条", principle)
        self.assertIn("0–3", principle)
        self.assertIn("120", principle)
        self.assertIn("不是 X 官方发送配额", principle)
        self.assertIn("允许减少", read("README.md") + read("AGENTS.md") + principle)

    def test_x_uses_two_registered_accounts_split_by_attribute_and_language(self):
        sop = read(SOP)
        self.assertIn("x-superplay-1024", sop)
        self.assertIn("x-superplay-future-intelligence", sop)
        self.assertIn("language: zh", sop)
        self.assertIn("language: en", sop)
        for marker in ("Explore", "Build", "MANUAL_ONLY", "不存在第三个 X 账号"):
            with self.subTest(marker=marker):
                self.assertIn(marker, sop)
        for path in (
            "03-Execution/Platforms/X.md",
            "03-Execution/X-Inspiration-vs-Timeline-Growth-Experiment-20261113.md",
            "01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md",
            "90-Templates/x-original-rewards-daily-review.md",
        ):
            with self.subTest(path=path):
                body = read(path)
                self.assertIn("2 条", body)
                self.assertTrue(any(word in body for word in
                    ("两个账号", "两个已登记", "1024", "未来智能", "x-superplay-1024")))

    def test_x_active_execution_docs_do_not_require_a_second_chinese_account(self):
        for path in (
            SOP,
            "03-Execution/Platforms/X.md",
            "03-Execution/X-Inspiration-vs-Timeline-Growth-Experiment-20261113.md",
            "03-Execution/Cross-Platform-Cold-Start-Distribution-SOP.md",
            "90-Templates/x-original-rewards-daily-review.md",
        ):
            with self.subTest(path=path):
                body = read(path)
                for stale in ("中文账号尚未绑定", "中文账号尚需确认",
                              "中文账号未绑定时", "每天最多4条英文原创"):
                    self.assertNotIn(stale, body)


    def test_entrypoints_and_registry_preserve_one_bilingual_x_identity(self):
        governance = read("00-Governance/decision-log.md")
        self.assertIn("DECISION-20261113-004", governance)
        self.assertIn("DECISION-20261207-005", governance)
        for path in ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md",
                     "01-Strategy/README.md", "03-Execution/Platforms/README.md",
                     "03-Execution/Platform-Repository-Registry.yaml"):
            with self.subTest(path=path):
                body = read(path)
                self.assertTrue(any(s in body for s in
                    ("x-superplay-1024", "x-superplay-future-intelligence",
                     "两个已登记", "two-account", "TWO")),
                    path)
        agents = read("AGENTS.md")
        self.assertNotIn("中文账号/语言路由要独立确认", agents)
        self.assertNotIn("英文已注册账号每天最多4条英文原创", agents)
        registry = read("03-Execution/Platform-Repository-Registry.yaml")
        self.assertIn("V2.0-R1", registry)


    def test_v2_experiment_parameters_and_record_templates(self):
        # Experimental parameters, not fixed per-platform posting permissions.
        target = 2
        low, high = 0, 3
        self.assertTrue(low <= target <= high)
        self.assertLessEqual(25, 120)

        playbook = read("03-Execution/Platforms/X.md")
        experiment = read("03-Execution/X-Inspiration-vs-Timeline-Growth-Experiment-20261113.md")
        daily = read("90-Templates/x-original-rewards-daily-review.md")
        runbook = read("03-Execution/ContentOps-Lifecycle-Operations-Runbook.md")
        for path, body in (
            ("Playbook", playbook), ("Experiment", experiment),
            ("Daily", daily), ("Runbook", runbook)
        ):
            with self.subTest(path=path):
                self.assertIn("2 条", body)
                self.assertIn("120", body)
        for v in ("| 原创主帖（`zh`/`en` 分列） | 2（0–3） |",
                  "| 时间线互动 | 约 25 分钟（5–15 次） |",
                  "| **全部人工合计（上限）** | **≤120 分钟** |"):
            self.assertIn(v, daily)
        self.assertIn("DECISION-20261207-005", read("00-Governance/decision-log.md"))
        self.assertIn("V2.0-R1", read("AGENTS.md"))
        registry = read("03-Execution/Platform-Repository-Registry.yaml")
        self.assertIn("V2.0-R1", registry)
        self.assertIn("0-3", registry)


    def test_v2_text_and_media_rules_plus_general_interest_scores(self):
        sop = read(SOP)
        playbook = read("03-Execution/Platforms/X.md")
        daily = read("90-Templates/x-original-rewards-daily-review.md")
        self.assertIn("纯文字", sop)
        self.assertIn("真实截图", sop)
        for label in ("post_format=text", "post_format=image",
                      "language: zh|en", "≤120"):
            self.assertIn(label, sop)
        for marker in ("post_format=text", "post_format=image"):
            self.assertIn(marker, playbook)
        for marker in ("post_format=text|image", "language=zh|en",
                       "平均人工分钟"):
            self.assertIn(marker, daily)


    def test_current_entrypoint_counts_and_historical_decision_states(self):
        # Guard the public homepage too: an older test missed its platform matrix.
        homepage = read("README.md")
        self.assertIn("V2.0-R1", homepage)
        self.assertIn("0–3", homepage)
        self.assertIn("≤120", homepage)
        current_paths = (
            "README.md", "AGENTS.md", "CLAUDE.md",
            ".github/copilot-instructions.md",
            "01-Strategy/README.md", "03-Execution/README.md",
            "03-Execution/Platforms/README.md",
            "03-Execution/Platform-Repository-Registry.yaml",
        )
        for path in current_paths:
            with self.subTest(path=path):
                content = read(path)
                for old in ("zh6/en4", "A25/B25/C50", "100+10"):
                    self.assertNotIn(old, content)

        decisions = read("00-Governance/decision-log.md")
        def section(decision_id):
            start = decisions.index("## " + decision_id + "｜")
            end = decisions.find("\\n## ", start + 3)
            return decisions[start:end if end >= 0 else None]

        current = section("DECISION-20261207-005")
        self.assertIn("status: accepted", current)
        self.assertIn("0–3", current)
        old_quota = section("DECISION-20261113-002")
        self.assertIn("status: superseded", old_quota)
        self.assertIn("superseded_by: DECISION-20261113-004", old_quota)
        identity = section("DECISION-20261113-003")
        self.assertIn("active_scope: account_identity_only", identity)
        self.assertIn("daily_quantity_status: superseded", identity)
        self.assertIn("quantity_superseded_by: DECISION-20261113-004", identity)
        superseded_quantity = section("DECISION-20261113-004")
        self.assertIn("已被005取代", superseded_quantity)

    def test_weekly_review_does_not_describe_v11_as_current_x_sop(self):
        weekly = read("90-Templates/weekly-contentops-review.md")
        self.assertIn("X V2.0-R1", weekly)
        self.assertIn("PAUSED", weekly)
        self.assertIn("人工审核", weekly)

    def test_accepted_decision_is_recorded(self):
        self.assertIn("DECISION-20261113-001",
                      read("00-Governance/decision-log.md"))

    def test_v14_case_is_marked_unverified_and_all_active_entrypoints_agree(self):
        """Prevent green CI while X readers are still routed to superseded SOP labels."""
        case = read("04-Research/X-22-Day-Creator-Case-Review-20261114.md")
        self.assertIn("UNVERIFIED_ANECDOTE", case)
        self.assertIn("500+", case)
        sop = read(SOP)
        self.assertIn("## 13. F01–F18 纠错落实", sop)
        for marker in ("2 条", "0–3", "≤120", "V1.4"):
            with self.subTest(marker=marker):
                self.assertIn(marker, sop)
        for path in (
            "README.md", "AGENTS.md", "CLAUDE.md",
            ".github/copilot-instructions.md",
            "01-Strategy/README.md", "03-Execution/README.md",
            "03-Execution/Platforms/README.md",
            "03-Execution/Platforms/X.md",
            "03-Execution/ContentOps-Lifecycle-Operations-Runbook.md",
            "03-Execution/ContentOps-42-Day-Growth-Sprint.md",
            "03-Execution/Cross-Platform-Cold-Start-Distribution-SOP.md",
            "03-Execution/X-Inspiration-vs-Timeline-Growth-Experiment-20261113.md",
            "90-Templates/weekly-contentops-review.md",
            "90-Templates/x-original-rewards-daily-review.md",
        ):
            with self.subTest(path=path):
                self.assertIn("V2.0-R1", read(path))
        self.assertIn("V2.0-R1", read("03-Execution/Platform-Repository-Registry.yaml"))
        self.assertIn("X-22-Day-Creator-Case-Review-20261114.md", read("04-Research/README.md"))
        self.assertIn("SOP V2.0-R1", read("00-Governance/decision-log.md"))
        self.assertIn("2026-12-07", read("01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md"))


if __name__ == "__main__":
    unittest.main()
