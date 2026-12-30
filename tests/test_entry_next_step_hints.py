#!/usr/bin/env python3
"""produce_video.py blockers keep their reason codes and add a next-step hint.

The hint is the exact read-only ``scripts/contentops.py next`` command. These
tests are offline: no render, no provider, no network and no file writes inside
the repository.

Run standalone: python tests/test_entry_next_step_hints.py
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import produce_video  # noqa: E402


def _run(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = produce_video.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class ProduceVideoNextStepHintTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.project = Path(self._tmp.name) / "demo"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _assert_next_step(self, payload, project):
        hint = payload.get("next_step")
        self.assertIsInstance(hint, str)
        self.assertTrue(
            hint.startswith("python scripts/contentops.py next --project "), hint
        )
        self.assertIn(project.name, hint)

    def test_strict_required_keeps_reason_code_and_adds_next_step(self):
        code, _stdout, stderr = _run(
            ["--project", str(self.project), "--mode", "AUTO"]
        )
        self.assertEqual(code, 4)
        payload = json.loads(stderr)
        self.assertEqual(payload["state"], "BLOCKED")
        self.assertEqual(payload["reason_code"], "STRICT_REQUIRED")
        self._assert_next_step(payload, self.project)

    def test_missing_intent_keeps_reason_code_and_adds_next_step(self):
        code, _stdout, stderr = _run(
            ["--project", str(self.project), "--mode", "STRICT"]
        )
        self.assertEqual(code, 4)
        payload = json.loads(stderr)
        self.assertEqual(payload["state"], "BLOCKED")
        self.assertEqual(payload["reason_code"], "PRODUCTION_INTENT_MISSING")
        self._assert_next_step(payload, self.project)

    def test_next_step_quotes_a_project_path_with_spaces(self):
        spaced = Path(self._tmp.name) / "my project"
        spaced.mkdir()
        code, _stdout, stderr = _run(
            ["--project", str(spaced), "--mode", "AUTO"]
        )
        self.assertEqual(code, 4)
        payload = json.loads(stderr)
        self.assertEqual(payload["reason_code"], "STRICT_REQUIRED")
        hint = payload["next_step"]
        self.assertIn('"', hint)
        self.assertIn("my project", hint)


if __name__ == "__main__":
    unittest.main(verbosity=2)
