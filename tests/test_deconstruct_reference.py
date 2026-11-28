#!/usr/bin/env python3
"""Tests for scripts/deconstruct_reference.py (Task 2 reference video deconstruction)."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import deconstruct_reference as dr  # noqa: E402
from process_utils import hidden_run  # noqa: E402


class DeconstructReferenceTests(unittest.TestCase):
    def test_deconstruct_extracts_stats_keyframes_prompt_and_blueprint(self) -> None:
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("ffmpeg/ffprobe unavailable")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            demo = root / "ref-demo.mp4"
            # Synthesize a 4s clip with an explicit color cut at 2s so scene detect finds a real cut
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=white:s=720x1280:d=2",
                "-f", "lavfi", "-i", "color=c=black:s=720x1280:d=2",
                "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
                "-map", "[v]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                str(demo),
            ]
            res = hidden_run(cmd, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)

            work = root / "work"
            out_bp = root / "blueprints" / "ref-demo.blueprint.json"
            rc = dr.main([
                "--video", str(demo),
                "--name", "ref-demo",
                "--work-dir", str(work),
                "--out", str(out_bp),
                "--scene-threshold", "0.2",
                "--json",
            ])
            self.assertEqual(rc, 0)
            self.assertTrue(out_bp.is_file())
            self.assertTrue((work / "multimodal-prompt.json").is_file())

            bp = json.loads(out_bp.read_text(encoding="utf-8"))
            self.assertEqual(bp["schema"], dr.BLUEPRINT_SCHEMA)
            self.assertGreaterEqual(bp["shot_duration_distribution"]["shot_count"], 2)
            self.assertTrue(bp["copyright_guard"]["pixel_reuse_forbidden"])
            self.assertTrue(bp["copyright_guard"]["copy_reuse_forbidden"])
            self.assertLessEqual(bp["caption_profile"]["max_chars_per_line"], 14)

            prompt_pkg = json.loads((work / "multimodal-prompt.json").read_text(encoding="utf-8"))
            self.assertEqual(prompt_pkg["schema"], dr.PROMPT_PACKAGE_SCHEMA)
            self.assertIn("reverse-any-video", prompt_pkg["skills"])
            self.assertIn("style-sampling", prompt_pkg["skills"])
            self.assertGreaterEqual(len(prompt_pkg["keyframes"]), 3)

    def test_missing_video_fails_closed(self) -> None:
        rc = dr.main(["--video", "references/videos/nonexistent.mp4", "--json"])
        self.assertEqual(rc, 4)


if __name__ == "__main__":
    unittest.main()
