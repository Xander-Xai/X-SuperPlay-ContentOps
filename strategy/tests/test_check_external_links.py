"""Tests for scripts/check_external_links.py without network access."""
from pathlib import Path
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_external_links as links  # noqa: E402


class ClassifyTest(unittest.TestCase):
    def test_success_is_ok(self):
        self.assertEqual(links.classify("https://example.com/a", 200, "HEAD"), "ok")
        self.assertEqual(links.classify("https://example.com/a", 301, "HEAD"), "ok")

    def test_blocked_status_is_unverified(self):
        for status in (401, 403, 405, 429, 502):
            self.assertEqual(links.classify("https://example.com/a", status, "GET"), "unverified")

    def test_github_404_is_unverified_due_to_private_repos(self):
        self.assertEqual(
            links.classify("https://github.com/owner/private-repo", 404, "GET"), "unverified"
        )

    def test_other_404_is_broken(self):
        self.assertEqual(links.classify("https://example.com/gone", 404, "GET"), "broken")

    def test_not_found_is_broken(self):
        self.assertEqual(links.classify("https://example.com/a", 410, "GET"), "broken")

    def test_transport_failure_is_unreachable(self):
        self.assertEqual(links.classify("https://example.com/a", None, "dns error"), "unreachable")


class ExternalTargetsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_http_links_deduped_and_code_skipped(self):
        (self.root / "README.md").write_text(
            "[一](https://example.com/a) [重复](https://example.com/a)\n"
            "[本地](other.md) [锚点](#x)\n```\n[示例](https://example.com/code)\n```\n",
            encoding="utf-8",
        )
        self.assertEqual(links.external_targets(self.root), ["https://example.com/a"])


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "README.md").write_text(
            "[好](https://ok.test) [坏](https://broken.test) [堵](https://blocked.test)\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def fake_status(self, url, timeout):
        return {
            "https://ok.test": (200, "HEAD"),
            "https://broken.test": (404, "GET"),
            "https://blocked.test": (403, "HEAD"),
        }[url]

    def test_report_classifies_each_link(self):
        with unittest.mock.patch.object(links, "http_status", self.fake_status):
            report = links.check(self.root, workers=1)
        verdicts = {url: verdict for url, _, _, verdict in report}
        self.assertEqual(verdicts["https://ok.test"], "ok")
        self.assertEqual(verdicts["https://broken.test"], "broken")
        self.assertEqual(verdicts["https://blocked.test"], "unverified")


if __name__ == "__main__":
    unittest.main()
