"""Honest test/check reporting regressions for Issue #258 AC3/AC4.

A skipped check is not a passed check. A suite that executed nothing must not
claim "All N passed", and dev_check must classify reproducible repository checks
apart from host-specific or environment-blocked ones. These tests pin the
reporting contract for the shared test harness and dev_check summary.
"""

from __future__ import annotations

import contextlib
import io
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import dev_check  # noqa: E402
import test_harness  # noqa: E402


class TestHarnessReportingTests(unittest.TestCase):
    def _run(self, tests, label="demo"):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = test_harness.run_suite(tests, label)
        return code, buf.getvalue()

    def test_skip_is_counted_separately_and_never_inflates_pass(self) -> None:
        def skipped():
            print("[skip] 1. needs ffmpeg")

        def passed():
            print("[ok] 2. works")

        code, out = self._run([skipped, passed])
        summary = test_harness.run_tests([skipped, passed], "demo", stream=io.StringIO())
        self.assertEqual(code, 0)
        self.assertEqual(summary.total, 2)
        self.assertEqual(summary.passed, 1)
        self.assertEqual(summary.skipped, 1)
        self.assertEqual(summary.executed, 1)
        self.assertEqual(summary.failed, 0)
        self.assertIn("1 passed", out)
        self.assertIn("1 skipped", out)
        self.assertNotIn("All 2", out)
        self.assertNotIn("All 1", out)

    def test_zero_executed_all_skipped_is_not_an_all_passed_claim(self) -> None:
        def skipped_one():
            print("[skip] 1. needs a browser")

        def skipped_two():
            print("SKIP 2. needs ffmpeg")

        code, out = self._run([skipped_one, skipped_two])
        summary = test_harness.run_tests([skipped_one, skipped_two], "demo",
                                         stream=io.StringIO())
        self.assertEqual(code, 0)
        self.assertEqual(summary.executed, 0)
        self.assertEqual(summary.passed, 0)
        self.assertEqual(summary.skipped, 2)
        self.assertIn("NOT_RUN", out)
        self.assertIn("0 executed", out)
        self.assertIn("2 skipped", out)
        self.assertNotIn("All 2", out)
        self.assertNotIn("All 0", out)

    def test_failure_is_nonzero_and_never_a_pass(self) -> None:
        def fails():
            assert False, "boom"

        code, out = self._run([fails])
        self.assertEqual(code, 1)
        self.assertIn("1 of 1 demo tests failed", out)
        self.assertIn("1 of 1 executed", out)
        self.assertNotIn("All 1", out)

    def test_unittest_skiptest_is_counted_as_skipped(self) -> None:
        def skipped():
            raise unittest.SkipTest("host runtime absent")

        summary = test_harness.run_tests([skipped], "demo", stream=io.StringIO())
        self.assertEqual(summary.skipped, 1)
        self.assertEqual(summary.executed, 0)
        self.assertEqual(summary.failed, 0)
        self.assertIn("NOT_RUN", test_harness.render_summary(summary))

    def test_clean_full_execution_reports_counts_explicitly(self) -> None:
        def one():
            print("[ok] 1. fine")

        def two():
            print("[ok] 2. fine")

        code, out = self._run([one, two])
        self.assertEqual(code, 0)
        self.assertIn("All 2 demo tests passed", out)
        self.assertIn("2/2 executed", out)
        self.assertIn("0 skipped", out)

    def test_declared_zero_tests_never_passes(self) -> None:
        code, out = self._run([])
        self.assertEqual(code, 1)
        self.assertIn("NOT_RUN", out)
        self.assertNotIn("All 0", out)

    def test_tuple_named_tests_are_supported(self) -> None:
        seen = []

        def body():
            seen.append(True)

        summary = test_harness.run_tests([("named", body)], "demo",
                                         stream=io.StringIO())
        self.assertEqual(summary.total, 1)
        self.assertEqual(summary.passed, 1)
        self.assertEqual(seen, [True])


class DevCheckClassificationTests(unittest.TestCase):
    def test_every_catalog_check_is_classified(self) -> None:
        checks = dev_check.build_checks(quick=False)
        names = [check["name"] for check in checks]
        self.assertGreaterEqual(len(names), 10)
        self.assertEqual(len(names), len(set(names)))
        for check in checks:
            self.assertIn(check["classification"], ("repo", "host_specific"))
        quick_names = [check["name"] for check in dev_check.build_checks(quick=True)]
        self.assertNotIn("repo_policy", quick_names)
        self.assertEqual(quick_names, names[1:] if names[0] == "repo_policy" else [n for n in names if n != "repo_policy"])

    def test_repo_check_pass_has_explicit_executed_counts(self) -> None:
        result = dev_check.build_result(
            "docs_check", "repo", 0, stdout="All docs ok\n", stderr="")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["skipped_parts"], [])
        self.assertTrue(result["executed"])
        rendered = dev_check.render_results([result])
        self.assertIn("ALL CHECKS PASSED", rendered)
        self.assertIn("1 passed", rendered)
        self.assertIn("0 skipped", rendered)

    def test_host_part_skip_is_reported_not_silently_passed(self) -> None:
        result = dev_check.build_result(
            "skill_references", "host_specific", 0,
            stdout="[SKIP] host skill store scan: store not present\n", stderr="")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["classification"], "host_specific")
        self.assertTrue(result["skipped_parts"])
        summary = dev_check.summarize_results([result])
        self.assertEqual(summary["passed"], 1)
        self.assertEqual(summary["skipped"], 0)
        self.assertEqual(summary["with_skipped_parts"], 1)
        rendered = dev_check.render_results([result])
        self.assertNotIn("ALL CHECKS PASSED", rendered)
        self.assertIn("SKIPPED", rendered)
        self.assertIn("not counted", rendered)

    def test_environment_blocked_check_is_skip_not_pass(self) -> None:
        result = dev_check.build_result(
            "host_probe", "host_specific", 0,
            stdout="[ENVIRONMENT_BLOCKED] runtime not installed\n", stderr="")
        self.assertEqual(result["status"], "SKIP")
        self.assertFalse(result["executed"])
        summary = dev_check.summarize_results([result])
        self.assertEqual(summary["passed"], 0)
        self.assertEqual(summary["skipped"], 1)
        rendered = dev_check.render_results([result])
        self.assertNotIn("ALL CHECKS PASSED", rendered)
        self.assertIn("SKIPPED", rendered)
        self.assertIn("not counted as passes", rendered)

    def test_failure_dominates_and_counts_are_explicit(self) -> None:
        fail = dev_check.build_result("docs_check", "repo", 1, stdout="", stderr="bad")
        ok = dev_check.build_result("i18n_check", "repo", 0, stdout="", stderr="")
        summary = dev_check.summarize_results([fail, ok])
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(summary["passed"], 1)
        rendered = dev_check.render_results([fail, ok])
        self.assertIn("SOME CHECKS FAILED", rendered)
        self.assertIn("1 of 2", rendered)

    def test_dev_check_output_lists_class_and_skip_marker(self) -> None:
        result = dev_check.build_result(
            "skill_references", "host_specific", 0,
            stdout="[SKIP] host skill store scan: store not present\n", stderr="")
        line = dev_check.render_result_line(result)
        self.assertIn("[PASS]", line)
        self.assertIn("host_specific", line)
        self.assertIn("SKIP", line)


class HonestReportingMigrationTests(unittest.TestCase):
    MIGRATED_SUITES = (
        "tests/test_account_dna.py",
        "tests/test_checkout_guard.py",
        "tests/test_easel_bootstrap_guard.py",
        "tests/test_manim_integration.py",
        "tests/test_m5_compose_recovery.py",
        "tests/test_easel_pins.py",
        "tests/test_enhanced_golden.py",
        "tests/test_gitignore_evidence_policy.py",
        "tests/test_golden_variant_ab.py",
        "tests/test_locked_input_reproducibility.py",
        "tests/test_m5_evidence.py",
        "tests/test_media_convergence.py",
        "tests/test_media_use_adapter.py",
        "tests/test_minimax_h3.py",
        "tests/test_minimax_image.py",
        "tests/test_minimax_speech.py",
        "tests/test_minimax_voice_clone.py",
        "tests/test_render_cards.py",
        "tests/test_video_platforms.py",
        "tests/test_windows_paths.py",
        "tests/test_windows_subprocess.py",
        "tests/test_x_path_safety.py",
        "tests/test_x_post.py",
    )

    def test_migrated_skip_capable_suites_use_the_shared_harness(self) -> None:
        for rel in self.MIGRATED_SUITES:
            source = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("test_harness", source, f"{rel} must use the shared harness")
            self.assertIsNone(
                re.search(r'print\(f?"\\n?All \{len\(', source),
                f"{rel} still prints an unconditional All N passed line",
            )

    def test_newly_migrated_suites_detect_their_environment_skips(self) -> None:
        checks = {
            "tests/test_account_dna.py": (
                "[skip] Easel catalog absent",
                'print("Easel catalog absent',
            ),
            "tests/test_m5_compose_recovery.py": (
                "[skip] ffmpeg unavailable",
                "All {len(TESTS)}",
            ),
            "tests/test_easel_bootstrap_guard.py": (
                "[skip] native syntax parse",
                "SKIPPED (neither bash nor PowerShell available)",
            ),
            "tests/test_manim_integration.py": (
                "[skip]",
                "availability] manim real render BLOCKED",
            ),
        }
        for rel, (required, forbidden) in checks.items():
            source = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(required, source, f"{rel} must emit a harness-visible skip marker")
            self.assertNotIn(forbidden, source, f"{rel} still hides/skips without the harness contract")

    def test_migrated_skip_capable_suites_report_honest_summaries(self) -> None:
        from process_utils import hidden_run, python_executable

        for rel in (
            "tests/test_account_dna.py",
            "tests/test_m5_compose_recovery.py",
            "tests/test_easel_bootstrap_guard.py",
            "tests/test_manim_integration.py",
        ):
            result = hidden_run(
                [python_executable(), rel], cwd=str(ROOT), timeout=300,
            )
            self.assertEqual(result.returncode, 0, f"{rel}: {result.stderr}")
            summary_line = (result.stdout or "").strip().splitlines()[-1]
            self.assertNotIn("All account DNA tests passed.", summary_line)
            self.assertRegex(
                summary_line,
                r"(?:passed|skipped|failed|NOT_RUN|executed)",
                f"{rel} did not print an honest harness summary: {summary_line}",
            )
            if summary_line.startswith("All "):
                self.assertIn("0 skipped", summary_line, summary_line)
                self.assertIn("executed", summary_line, summary_line)
            else:
                self.assertNotIn("All ", summary_line)

    def test_english_docs_use_clean_em_dash_and_current_state_names_main(self) -> None:
        for rel in (
            "README.en.md",
            "docs/ARCHITECTURE.md",
            "docs/CONTENT-LIFECYCLE-STAGES.md",
            "docs/DEVELOPMENT-PLAN.md",
            "docs/PRD.md",
        ):
            source = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn(") ? ", source, f"{rel} has a mojibake em dash")
            self.assertIn(") \u2014 ", source, f"{rel} lost the #258 em-dash line")
        for rel in ("docs/CURRENT-STATE.md", "docs/CURRENT-STATE.zh-CN.md"):
            source = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("d631ab4e", source, f"{rel} must record main @ d631ab4e")
            baseline = source.split("2026-12-27", 1)[1][:600]
            self.assertIn("d631ab4e", baseline, f"{rel} 2026-12-27 baseline SHA is stale")

    def test_render_cards_node_skip_returns_before_the_live_render(self) -> None:
        source = (ROOT / "tests" / "test_render_cards.py").read_text(encoding="utf-8")
        marker = 'if shutil.which("node") is None:'
        self.assertIn(marker, source)
        block = source.split(marker, 1)[1][:160]
        self.assertIn("return", block, "node skip must stop before live rendering")

    def test_test_basic_reports_executed_and_skipped_counts(self) -> None:
        source = (ROOT / "scripts" / "test_basic.py").read_text(encoding="utf-8")
        self.assertIn("test_harness", source)
        self.assertIn("run_suite(", source)
        self.assertNotIn('print("\\nAll tests passed.")', source)


if __name__ == "__main__":
    unittest.main()
