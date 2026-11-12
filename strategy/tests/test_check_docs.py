"""Tests for scripts/check_docs.py using temporary fixture trees."""
from pathlib import Path
import contextlib
import io
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_docs  # noqa: E402


class CheckDocsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for required in check_docs.REQUIRED:
            path = self.root / required
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# placeholder\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_local_links_pass(self):
        (self.root / "target.md").write_text("# 目标\n", encoding="utf-8")
        (self.root / "README.md").write_text(
            "[相对](target.md) [目录](00-Governance/) [编码](t%20arget.md)\n",
            encoding="utf-8",
        )
        (self.root / "t arget.md").write_text("# 空格\n", encoding="utf-8")
        errors, _ = check_docs.check(self.root)
        self.assertEqual(errors, [])

    def test_missing_local_link_fails(self):
        (self.root / "README.md").write_text("[断链](missing.md)\n", encoding="utf-8")
        errors, _ = check_docs.check(self.root)
        self.assertTrue(any("missing.md" in error for error in errors))

    def test_external_and_mailto_links_are_skipped(self):
        (self.root / "README.md").write_text(
            "[官网](https://example.com/x) [邮件](mailto:a@example.com)\n",
            encoding="utf-8",
        )
        errors, _ = check_docs.check(self.root)
        self.assertEqual(errors, [])

    def test_existing_heading_anchor_passes(self):
        (self.root / "README.md").write_text(
            "# 占位\n\n[本节](#占位) [跨文件](target.md#目标章节)\n", encoding="utf-8"
        )
        (self.root / "target.md").write_text("# 目标章节\n", encoding="utf-8")
        errors, _ = check_docs.check(self.root)
        self.assertEqual(errors, [])

    def test_missing_same_page_anchor_fails(self):
        (self.root / "README.md").write_text("# 占位\n\n[错锚](#不存在)\n", encoding="utf-8")
        errors, _ = check_docs.check(self.root)
        self.assertTrue(any("anchor not found" in error and "不存在" in error for error in errors))

    def test_missing_cross_file_anchor_fails(self):
        (self.root / "target.md").write_text("# 别的标题\n", encoding="utf-8")
        (self.root / "README.md").write_text("[跨文件](target.md#目标)\n", encoding="utf-8")
        errors, _ = check_docs.check(self.root)
        self.assertTrue(any("anchor not found" in error for error in errors))

    def test_duplicate_heading_gets_suffix_anchor(self):
        self.assertEqual(
            check_docs.heading_anchors("# 标题\n\n## 标题\n\n### 标题\n"),
            {"标题", "标题-1", "标题-2"},
        )

    def test_links_in_fenced_code_are_skipped(self):
        (self.root / "README.md").write_text(
            "```text\n[示例](not-a-real-file.md)\n```\n", encoding="utf-8"
        )
        errors, _ = check_docs.check(self.root)
        self.assertEqual(errors, [])

    def test_reference_style_link_is_checked(self):
        (self.root / "README.md").write_text(
            "[引用][ref]\n\n[ref]: reference-target.md\n", encoding="utf-8"
        )
        errors, _ = check_docs.check(self.root)
        self.assertTrue(any("reference-target.md" in error for error in errors))

    def test_missing_required_entry_point_fails(self):
        (self.root / "90-Templates/README.md").unlink()
        errors, _ = check_docs.check(self.root)
        self.assertTrue(any("90-Templates/README.md" in error for error in errors))

    def test_required_list_covers_documented_entry_points(self):
        for entry in (
            "README.md",
            "00-Governance/README.md",
            "03-Execution/README.md",
            "03-Execution/Platform-Verification-Register.yaml",
            "04-Research/README.md",
            "90-Templates/README.md",
            "scripts/check_docs.py",
            "scripts/check_platform_coverage.py",
            "scripts/check_external_links.py",
            "scripts/check_repo_refs.py",
        ):
            self.assertIn(entry, check_docs.REQUIRED)

    def test_main_returns_zero_for_valid_tree(self):
        with unittest.mock.patch.object(check_docs, "ROOT", self.root), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_docs.main(), 0)

    def test_main_returns_nonzero_for_broken_link(self):
        (self.root / "README.md").write_text("[断链](missing.md)\n", encoding="utf-8")
        with unittest.mock.patch.object(check_docs, "ROOT", self.root), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_docs.main(), 1)


if __name__ == "__main__":
    unittest.main()
