#!/usr/bin/env python3
"""Tests for personal style-sample store, CLI collector, and unified copy-style audit."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.platforms import platform_audit  # noqa: E402
from contentops.workflow import style_samples  # noqa: E402


class StyleSamplesTests(unittest.TestCase):
    def test_tracked_account_baselines_load_cleanly(self) -> None:
        for slug in ("x-superplay-1024", "x-superplay-future-intelligence"):
            doc = style_samples.load_style_samples(slug, root=ROOT)
            self.assertEqual(doc["schema"], style_samples.SCHEMA)
            self.assertEqual(doc["account_slug"], slug)
            self.assertTrue(doc["cadence_rules"])
            self.assertIn("赋能", style_samples.banned_phrases(slug, root=ROOT))

    def test_add_sample_defaults_to_local_and_merges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            target = style_samples.add_sample(
                "x-superplay-1024",
                "openings",
                "实测跑完才发现，真正卡住的不是模型，而是这一步。",
                root=repo,
            )
            self.assertIn(".local", target.parts)
            self.assertTrue(target.is_file())
            # Duplicate text is ignored idempotently.
            style_samples.add_sample(
                "x-superplay-1024",
                "openings",
                "实测跑完才发现，真正卡住的不是模型，而是这一步。",
                root=repo,
            )
            doc = style_samples.load_style_samples("x-superplay-1024", root=repo)
            self.assertEqual(len(doc["samples"]["openings"]), 1)
            block = style_samples.render_prompt_block("x-superplay-1024", root=repo)
            self.assertIn("开头切入样本", block)
            self.assertIn("真正卡住的不是模型", block)

    def test_invalid_category_or_empty_text_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            with self.assertRaises(style_samples.StyleSampleError):
                style_samples.add_sample("x-superplay-1024", "unknown_cat", "hi", root=repo)
            with self.assertRaises(style_samples.StyleSampleError):
                style_samples.add_sample("x-superplay-1024", "verdicts", "   ", root=repo)

    def test_audit_copy_style_combines_cliches_banned_tones_and_copy_quality(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            style_samples.add_sample(
                "x-superplay-1024",
                "banned_tones",
                "毋庸置疑",
                root=repo,
            )
            report = platform_audit.audit_copy_style(
                "今天我们来聊聊这个话题。\n综上所述，毋庸置疑这是赋能行业的关键一步。\n",
                account_slug="x-superplay-1024",
                root=repo,
            )
            self.assertEqual(report["schema"], "contentops.copy-style-audit/v1")
            self.assertIn("综上所述", report["cliche_hits"])
            self.assertIn("毋庸置疑", report["cliche_hits"])
            self.assertFalse(report["production_ready"])
            self.assertIsInstance(report["copy_quality_score"], int)

    def test_track_separated_prompt_block_and_graphic_context(self) -> None:
        from contentops.platforms import graphic_brief

        g_block = style_samples.render_prompt_block(
            "x-superplay-future-intelligence", track="graphic", max_per_category=3, root=ROOT
        )
        v_block = style_samples.render_prompt_block(
            "x-superplay-future-intelligence", track="video", max_per_category=3, root=ROOT
        )
        self.assertIn("图文精炼轨", g_block)
        self.assertNotIn("视频口语轨", g_block)
        self.assertIn("视频口语轨", v_block)
        self.assertNotIn("图文精炼轨", v_block)

        ctx = graphic_brief.render_writing_brief_context(
            "x-superplay-future-intelligence", "juejin", root=ROOT
        )
        self.assertIn("图文母稿写作 Prompt", ctx)
        self.assertIn("`juejin`", ctx)
        self.assertIn("图文精炼轨", ctx)
        self.assertNotIn("easel.yaml", ctx)


if __name__ == "__main__":
    unittest.main()
