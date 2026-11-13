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
        self.assertIn("V1.2", sop)
        self.assertIn("100", sop)
        self.assertIn("10", sop)
        self.assertIn("人工", sop)
        self.assertIn("不", sop)
        principle = read(PRINCIPLE)
        self.assertIn("A25 + B25 + C50", principle)
        self.assertIn("中文 6 + 英文 4", principle)
        self.assertIn("不是 X 官方发送配额", principle)
        self.assertIn("允许减少", read("README.md") + read("AGENTS.md") + principle)

    def test_weekly_review_does_not_describe_v11_as_current_x_sop(self):
        weekly = read("90-Templates/weekly-contentops-review.md")
        self.assertIn("X V1.2", weekly)
        self.assertIn("PAUSED", weekly)
        self.assertIn("人工审核", weekly)

    def test_accepted_decision_is_recorded(self):
        self.assertIn("DECISION-20261113-001",
                      read("00-Governance/decision-log.md"))


if __name__ == "__main__":
    unittest.main()
