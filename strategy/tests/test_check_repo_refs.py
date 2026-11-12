"""Tests for scripts/check_repo_refs.py without network access."""
from pathlib import Path
import sys
import tempfile
import unittest
import unittest.mock
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_repo_refs as refs  # noqa: E402


class RegistryReposTest(unittest.TestCase):
    def test_extracts_unique_repos_and_ignores_null(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "registry.yaml"
            path.write_text(
                "  repo: Xander-Xai/One\n"
                "    repo: Xander-Xai/Two\n"
                "  repo: Xander-Xai/One\n"
                "  execution_repo: null\n",
                encoding="utf-8",
            )
            self.assertEqual(refs.registry_repos(path), ["Xander-Xai/One", "Xander-Xai/Two"])


class FetchRepoTest(unittest.TestCase):
    def test_404_is_unverified_not_broken(self):
        error = HTTPError("https://api.github.com/x", 404, "Not Found", {}, None)
        with unittest.mock.patch.object(refs, "urlopen", side_effect=error):
            result = refs.fetch_repo("Xander-Xai/Private")
        self.assertEqual(result["verdict"], "unverified")

    def test_500_is_api_error(self):
        error = HTTPError("https://api.github.com/x", 500, "Server Error", {}, None)
        with unittest.mock.patch.object(refs, "urlopen", side_effect=error):
            result = refs.fetch_repo("Xander-Xai/Any")
        self.assertEqual(result["verdict"], "api_error")

    def test_transport_failure_is_api_error(self):
        with unittest.mock.patch.object(refs, "urlopen", side_effect=URLError("no route")):
            result = refs.fetch_repo("Xander-Xai/Any")
        self.assertEqual(result["verdict"], "api_error")

    def test_success_reports_metadata(self):
        response = unittest.mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = (
            b'{"private": true, "default_branch": "main", "pushed_at": "2026-11-12T00:00:00Z"}'
        )
        with unittest.mock.patch.object(refs, "urlopen", return_value=response):
            result = refs.fetch_repo("Xander-Xai/Any")
        self.assertEqual(result["verdict"], "exists")
        self.assertIn("main", result["detail"])


class CheckTest(unittest.TestCase):
    def test_check_uses_injected_results(self):
        with unittest.mock.patch.object(
            refs, "fetch_repo", side_effect=lambda repo, token: {"repo": repo, "verdict": "exists", "detail": ""}
        ):
            results = refs.check(repos=["A/B", "C/D"], workers=1)
        self.assertEqual([item["repo"] for item in results], ["A/B", "C/D"])


if __name__ == "__main__":
    unittest.main()
