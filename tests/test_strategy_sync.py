"""Cross-directory consistency gate between strategy/ and ContentOps config/.

Prevents the strategy documentation and the executable account/platform registry
from drifting apart after consolidating X-SuperPlay-Strategy into strategy/.

Run: python tests/test_strategy_sync.py
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from process_utils import hidden_run  # noqa: E402

STRATEGY = ROOT / "strategy"


class StrategySyncTests(unittest.TestCase):
    def test_strategy_platform_coverage_passes(self) -> None:
        proc = hidden_run(
            [sys.executable, "-B", str(STRATEGY / "scripts" / "check_platform_coverage.py")],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        self.assertIn("20 canonical platforms", proc.stdout)

    def test_strategy_docs_check_passes(self) -> None:
        proc = hidden_run(
            [sys.executable, "-B", str(STRATEGY / "scripts" / "check_docs.py")],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)

    def test_strategy_unit_tests_pass(self) -> None:
        proc = hidden_run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(STRATEGY / "tests"), "-q"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        self.assertIn("OK", proc.stderr + proc.stdout)

    def test_platform_status_mirror_strict_matches_in_repo_strategy(self) -> None:
        proc = hidden_run(
            [sys.executable, "-B", str(ROOT / "scripts" / "check_platform_status_sync.py"),
             "--strict"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        self.assertIn("mirror matches Strategy: True", proc.stdout)

    def test_x_account_identities_match_strategy_registry(self) -> None:
        registry_path = STRATEGY / "03-Execution" / "Platform-Repository-Registry.yaml"
        registry = yaml.safe_load(registry_path.read_text(encoding="utf-8"))
        x_scope = {
            entry["execution_identity"]: entry
            for entry in registry["platform_repositories"]["x"]["account_scope"]
        }

        acc_1024 = json.loads(
            (ROOT / "config" / "accounts" / "x-superplay-1024.json").read_text(encoding="utf-8")
        )
        acc_fi = json.loads(
            (ROOT / "config" / "accounts" / "x-superplay-future-intelligence.json").read_text(encoding="utf-8")
        )
        acc_en = json.loads(
            (ROOT / "config" / "accounts" / "x-superplay-english.json").read_text(encoding="utf-8")
        )

        self.assertEqual(set(x_scope), {"x-superplay-1024", "x-superplay-future-intelligence"})

        for acc in (acc_1024, acc_fi):
            slug = acc["slug"]
            reg = x_scope[slug]
            cfg = acc["x_editorial"]
            self.assertEqual(reg["handle"], cfg["publication"]["handle"])
            self.assertEqual(reg["language"], cfg["default_post_language"])

        alias_target = acc_en["legacy_alias_of"]
        self.assertEqual(x_scope[alias_target].get("legacy_alias"), acc_en["slug"])
        self.assertEqual(
            acc_en["publication"]["handle"],
            x_scope[alias_target]["handle"],
        )
        for slug, reg in x_scope.items():
            if slug != alias_target:
                self.assertIsNone(reg.get("legacy_alias"))


if __name__ == "__main__":
    unittest.main()
