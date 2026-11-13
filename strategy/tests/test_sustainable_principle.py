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
        self.assertTrue(sop.startswith("# X（Twitter）账号运营增长 SOP V1.4"))
        self.assertIn("160", sop)
        self.assertIn("24", sop)
        self.assertIn("人工", sop)
        self.assertIn("不", sop)
        principle = read(PRINCIPLE)
        self.assertIn("A40 + B40 + C80", principle)
        self.assertIn("中文 20 + 英文 4", principle)
        self.assertIn("不是 X 官方发送配额", principle)
        self.assertIn("允许减少", read("README.md") + read("AGENTS.md") + principle)

    def test_x_uses_one_account_for_both_languages_and_all_reply_groups(self):
        sop = read(SOP)
        self.assertIn("X 仅有一个已接入的账号", sop)
        self.assertIn("account_slug: x-superplay-english", sop)
        self.assertIn("language:multi", sop)
        for marker in ("A40+B40+C80=160", "中文20", "英文4", "同一个X账号"):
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
                self.assertIn("160", body)
                self.assertTrue(any(word in body for word in ("同一账号", "同一个X账号", "唯一X账号", "唯一双语X账号", "唯一已接入X账号")))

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
        for path in ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md",
                     "01-Strategy/README.md", "03-Execution/Platforms/README.md",
                     "03-Execution/Platform-Repository-Registry.yaml"):
            with self.subTest(path=path):
                body = read(path)
                self.assertTrue(any(s in body for s in
                    ("唯一", "ONE", "同一X账号", "同一个X账号", "same-account")),
                    path)
        agents = read("AGENTS.md")
        self.assertNotIn("中文账号/语言路由要独立确认", agents)
        self.assertNotIn("英文已注册账号每天最多4条英文原创", agents)
        registry = read("03-Execution/Platform-Repository-Registry.yaml")
        self.assertIn("A40/B40/C80=160", registry)


    def test_v13_reply_and_original_arithmetic_and_record_templates(self):
        # Fixed daily account-level targets, not per-platform posting permissions.
        replies = (40, 40, 80)
        originals = (20, 4)
        self.assertEqual(sum(replies), 160)
        self.assertEqual([n / 160 for n in replies], [0.25, 0.25, 0.5])
        self.assertEqual(sum(originals), 24)
        self.assertEqual(sum(originals) * 7, 168)

        playbook = read("03-Execution/Platforms/X.md")
        experiment = read("03-Execution/X-Inspiration-vs-Timeline-Growth-Experiment-20261113.md")
        daily = read("90-Templates/x-original-rewards-daily-review.md")
        runbook = read("03-Execution/ContentOps-Lifecycle-Operations-Runbook.md")
        for path, body in (
            ("Playbook", playbook), ("Experiment", experiment),
            ("Daily", daily), ("Runbook", runbook)
        ):
            with self.subTest(path=path):
                self.assertIn("160", body)
                self.assertIn("24", body)
                self.assertIn("40", body)
                self.assertIn("80", body)
        for v in ("| A · 灵感泛娱乐回复 | 40 |", "| B · 灵感 AI/科技回复 | 40 |",
                  "| C · 时间线 AI/科技回复 | 80 |",
                  "| 中文原创（同一账号，`zh`） | 20 |",
                  "| 英文原创（同一账号，`en`） | 4 |",
                  "| **合计** | **184** |"):
            self.assertIn(v, daily)
        self.assertIn("DECISION-20261113-004", read("00-Governance/decision-log.md"))
        self.assertIn("V1.4", read("AGENTS.md"))
        self.assertIn("zh20/en4", read("03-Execution/Platform-Repository-Registry.yaml"))


    def test_v13_text_and_media_rules_plus_general_interest_scores(self):
        sop = read(SOP)
        playbook = read("03-Execution/Platforms/X.md")
        daily = read("90-Templates/x-original-rewards-daily-review.md")
        self.assertIn("| 中文原创 | **20 条主帖** |", sop)
        self.assertNotIn("| 中文原创 | **6 条主帖** |", sop)
        for label in ("post_format=text", "post_format=image", "ORIGINAL_OBSERVATION",
                      "general_interest", "≥4"):
            self.assertIn(label, sop)
        for marker in ("post_format=text", "post_format=image"):
            self.assertIn(marker, playbook)
        for marker in ("post_format=text|image", "mode=general_interest",
                       "平均人工分钟"):
            self.assertIn(marker, daily)


    def test_current_entrypoint_counts_and_historical_decision_states(self):
        # Guard the public homepage too: an older test missed its platform matrix.
        homepage = read("README.md")
        self.assertIn("zh20/en4", homepage)
        self.assertIn("A40/B40/C80", homepage)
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

        current = section("DECISION-20261113-004")
        self.assertIn("status: accepted", current)
        self.assertIn("A", current)
        old_quota = section("DECISION-20261113-002")
        self.assertIn("status: superseded", old_quota)
        self.assertIn("superseded_by: DECISION-20261113-004", old_quota)
        identity = section("DECISION-20261113-003")
        self.assertIn("active_scope: account_identity_only", identity)
        self.assertIn("daily_quantity_status: superseded", identity)
        self.assertIn("quantity_superseded_by: DECISION-20261113-004", identity)


    def test_weekly_review_does_not_describe_v11_as_current_x_sop(self):
        weekly = read("90-Templates/weekly-contentops-review.md")
        self.assertIn("X V1.4", weekly)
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
        self.assertIn("## 十三、外部「22 天通关」经验的受控吸收", sop)
        for marker in ("160", "中文20", "英文4", "不新增 D 组", "7/14 天"):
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
                self.assertIn("V1.4", read(path))
        self.assertIn("V1.4", read("03-Execution/Platform-Repository-Registry.yaml"))
        self.assertIn("X-22-Day-Creator-Case-Review-20261114.md", read("04-Research/README.md"))
        self.assertIn("SOP V1.4", read("00-Governance/decision-log.md"))
        self.assertIn("2026-11-14", read("01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md"))


if __name__ == "__main__":
    unittest.main()
