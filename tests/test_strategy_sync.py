"""Cross-directory consistency gate between strategy/ and ContentOps config/.

Prevents the strategy documentation and the executable account/platform registry
from drifting apart after consolidating X-SuperPlay-Strategy into strategy/.

Run: python tests/test_strategy_sync.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STRATEGY = ROOT / "strategy"


class StrategySyncTests(unittest.TestCase):
    def test_strategy_platform_coverage_passes(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", str(STRATEGY / "scripts" / "check_platform_coverage.py")],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        self.assertIn("20 canonical platforms", proc.stdout)

    def test_strategy_docs_check_passes(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", str(STRATEGY / "scripts" / "check_docs.py")],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)

    def test_platform_status_mirror_strict_matches_in_repo_strategy(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts" / "check_platform_status_sync.py"),
             "--strict"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        self.assertIn("mirror matches Strategy: True", proc.stdout)

    def test_x_account_identities_match_strategy_registry(self) -> None:
        registry_text = (
            STRATEGY / "03-Execution" / "Platform-Repository-Registry.yaml"
        ).read_text(encoding="utf-8")
        acc_1024 = json.loads(
            (ROOT / "config" / "accounts" / "x-superplay-1024.json").read_text(encoding="utf-8")
        )
        acc_fi = json.loads(
            (ROOT / "config" / "accounts" / "x-superplay-future-intelligence.json").read_text(encoding="utf-8")
        )
        acc_en = json.loads(
            (ROOT / "config" / "accounts" / "x-superplay-english.json").read_text(encoding="utf-8")
        )

        self.assertEqual(acc_1024["x_editorial"]["publication"]["handle"], "XanderShi_")
        self.assertEqual(acc_1024["x_editorial"]["default_post_language"], "zh")
        self.assertEqual(acc_fi["x_editorial"]["publication"]["handle"], "Xandersenai")
        self.assertEqual(acc_fi["x_editorial"]["default_post_language"], "en")
        self.assertEqual(acc_en["legacy_alias_of"], "x-superplay-1024")
        self.assertEqual(acc_en["publication"]["handle"], "XanderShi_")

        for expected in (
            "execution_identity: x-superplay-1024",
            "handle: XanderShi_",
            "legacy_alias: x-superplay-english",
            "execution_identity: x-superplay-future-intelligence",
            "handle: Xandersenai",
        ):
            self.assertIn(expected, registry_text)


if __name__ == "__main__":
    unittest.main()
