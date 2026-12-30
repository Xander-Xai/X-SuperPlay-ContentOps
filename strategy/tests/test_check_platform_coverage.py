"""Tests for scripts/check_platform_coverage.py against fixture strings."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_platform_coverage as coverage  # noqa: E402


BOUND_REPOS = {
    "douyin": "Xander-Xai/ContentOps",
    "xiaohongshu": "Xander-Xai/ContentOps",
    "bilibili": "Xander-Xai/ContentOps",
    "wechat_channels": "Xander-Xai/ContentOps",
    "wechat_official_account": "Xander-Xai/gzh-Future-Intelligence",
    "x": "Xander-Xai/ContentOps",
}


def registry(ids):
    lines = ["platform_coverage:", "  canonical_ids:"]
    lines += [f"    - {platform_id}" for platform_id in ids]
    lines.append("  other_field: value")
    lines.append("platform_repositories:")
    for platform_id, repo in BOUND_REPOS.items():
        lines.append(f"  {platform_id}:")
        lines.append(f"    repo: {repo}")
    lines.append("unbound_strategy_platforms:")
    lines.append("  - platform: zhihu")
    lines.append("    execution_repo: null")
    return "\n".join(lines)


def portfolio(adopted, candidates):
    lines = ["platforms:"]
    lines += [
        f"  - {{id: {platform_id}, name: {coverage.EXPECTED[platform_id]}, status: Active, "
        f"execution_repo: {BOUND_REPOS.get(platform_id, 'null')}}}"
        for platform_id in adopted
    ]
    lines.append("candidates:")
    lines += [
        f"  - {{id: {platform_id}, name: {coverage.EXPECTED[platform_id]}, status: Candidate, "
        f"execution_repo: null}}"
        for platform_id in candidates
    ]
    return "\n".join(lines)


def matrix(names):
    lines = ["| 平台 | 状态 |", "|---|---|"]
    lines += [f"| {name} | Active |" for name in names]
    return "\n".join(lines)


def registry_with_repos(repos):
    """Registry text where each platform_repositories entry carries a repo."""
    lines = ["platform_repositories:"]
    for platform_id, repo in repos.items():
        lines.append(f"  {platform_id}:")
        lines.append(f"    repo: {repo}")
    lines.append("unbound_strategy_platforms:")
    lines.append("  - platform: zhihu")
    lines.append("    execution_repo: null")
    return "\n".join(lines)


def portfolio_with_repos(adopted, candidates, repos):
    lines = ["platforms:"]
    for platform_id in adopted:
        repo = repos.get(platform_id, "null")
        lines.append(
            f"  - {{id: {platform_id}, name: {coverage.EXPECTED[platform_id]}, "
            f"status: Active, execution_repo: {repo}}}"
        )
    lines.append("candidates:")
    for platform_id in candidates:
        lines.append(
            f"  - {{id: {platform_id}, name: {coverage.EXPECTED[platform_id]}, "
            f"status: Candidate, execution_repo: null}}"
        )
    return "\n".join(lines)


def fixture(registry_ids=None, adopted=None, candidates=None, matrix_names=None):
    registry_ids = registry_ids if registry_ids is not None else list(coverage.EXPECTED)
    adopted = adopted if adopted is not None else list(coverage.ADOPTED)
    candidates = candidates if candidates is not None else list(coverage.CANDIDATES)
    matrix_names = (
        matrix_names if matrix_names is not None else list(coverage.EXPECTED.values())
    )
    return registry(registry_ids), portfolio(adopted, candidates), matrix(matrix_names)


class CompareTest(unittest.TestCase):
    def test_canonical_fixture_passes(self):
        self.assertEqual(coverage.compare(*fixture()), [])

    def test_registry_and_portfolio_disagree_on_execution_repo_fails(self):
        reg = registry_with_repos(BOUND_REPOS)
        port = portfolio_with_repos(
            list(coverage.ADOPTED), list(coverage.CANDIDATES), BOUND_REPOS
        )
        port = port.replace(
            "{id: douyin, name: 抖音, status: Active, execution_repo: Xander-Xai/ContentOps}",
            "{id: douyin, name: 抖音, status: Active, execution_repo: Xander-Xai/Other}",
        )
        failures = coverage.compare(reg, port, matrix(list(coverage.EXPECTED.values())))
        self.assertTrue(any("execution repo" in failure for failure in failures))

    def test_matching_execution_repos_pass(self):
        reg = registry_with_repos(BOUND_REPOS)
        port = portfolio_with_repos(
            list(coverage.ADOPTED), list(coverage.CANDIDATES), BOUND_REPOS
        )
        failures = coverage.compare(reg, port, matrix(list(coverage.EXPECTED.values())))
        self.assertEqual([f for f in failures if "execution repo" in f], [])

    def test_portfolio_repo_without_registry_binding_fails(self):
        repos = dict(BOUND_REPOS)
        repos["zhihu"] = "Xander-Xai/SomeRepo"
        port = portfolio_with_repos(
            list(coverage.ADOPTED), list(coverage.CANDIDATES), repos
        )
        failures = coverage.compare(
            registry_with_repos(BOUND_REPOS),
            port,
            matrix(list(coverage.EXPECTED.values())),
        )
        self.assertTrue(any("zhihu" in failure and "unbound" in failure for failure in failures))

    def test_missing_registry_id_fails(self):
        ids = [platform_id for platform_id in coverage.EXPECTED if platform_id != "x"]
        failures = coverage.compare(*fixture(registry_ids=ids))
        self.assertTrue(any("registry canonical_ids: missing=['x']" in f for f in failures))

    def test_extra_registry_id_fails(self):
        ids = list(coverage.EXPECTED) + ["mastodon"]
        failures = coverage.compare(*fixture(registry_ids=ids))
        self.assertTrue(any("unexpected=['mastodon']" in f for f in failures))

    def test_duplicate_registry_id_fails(self):
        ids = list(coverage.EXPECTED) + ["x"]
        failures = coverage.compare(*fixture(registry_ids=ids))
        self.assertTrue(any("duplicate entries" in f for f in failures))

    def test_wrong_split_fails(self):
        adopted = list(coverage.ADOPTED) + ["juejin"]
        candidates = [candidate for candidate in coverage.CANDIDATES if candidate != "juejin"]
        failures = coverage.compare(*fixture(adopted=adopted, candidates=candidates))
        self.assertTrue(any("portfolio split must be 10 adopted / 10 candidate" in f for f in failures))
        self.assertTrue(any("portfolio platforms:" in f and "unexpected=['juejin']" in f for f in failures))

    def test_missing_matrix_name_fails(self):
        names = [name for name in coverage.EXPECTED.values() if name != "LinkedIn"]
        failures = coverage.compare(*fixture(matrix_names=names))
        self.assertTrue(any("matrix platform names" in f and "LinkedIn" in f for f in failures))

    def test_missing_candidates_block_is_readable_failure(self):
        reg, _, mat = fixture()
        broken = portfolio(list(coverage.ADOPTED), []).split("candidates:")[0]
        failures = coverage.compare(reg, broken, mat)
        self.assertTrue(any("no candidates: block" in f for f in failures))

    def test_missing_registry_block_is_readable_failure(self):
        _, port, mat = fixture()
        failures = coverage.compare("platform_coverage:\n", port, mat)
        self.assertTrue(any("canonical_ids block" in f for f in failures))


if __name__ == "__main__":
    unittest.main()
