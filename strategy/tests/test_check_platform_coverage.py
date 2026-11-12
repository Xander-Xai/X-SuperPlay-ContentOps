"""Tests for scripts/check_platform_coverage.py against fixture strings."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_platform_coverage as coverage  # noqa: E402


def registry(ids):
    lines = ["platform_coverage:", "  canonical_ids:"]
    lines += [f"    - {platform_id}" for platform_id in ids]
    lines.append("  other_field: value")
    return "\n".join(lines)


def portfolio(adopted, candidates):
    lines = ["platforms:"]
    lines += [
        f"  - {{id: {platform_id}, name: {coverage.EXPECTED[platform_id]}, status: Active}}"
        for platform_id in adopted
    ]
    lines.append("candidates:")
    lines += [
        f"  - {{id: {platform_id}, name: {coverage.EXPECTED[platform_id]}, status: Candidate}}"
        for platform_id in candidates
    ]
    return "\n".join(lines)


def matrix(names):
    lines = ["| 平台 | 状态 |", "|---|---|"]
    lines += [f"| {name} | Active |" for name in names]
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
        self.assertTrue(any("portfolio split must be 10 adopted / 4 candidate" in f for f in failures))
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
