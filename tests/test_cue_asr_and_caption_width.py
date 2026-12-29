"""Offline tests for cue-level ASR ordered comparison and single-line width preflight.

Slice 423-C2. Pure string/geometry functions only; no audio, network or ASR model.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for item in (ROOT / "src", ROOT / "scripts"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

from contentops.media import asr_backcheck as ab  # noqa: E402
from contentops.workflow import m5_subtitles_stage as subs  # noqa: E402


class OrderedTokenSimilarityTest(unittest.TestCase):
    def test_exact_and_order_difference(self) -> None:
        self.assertEqual(ab.ordered_token_similarity("这一行 Git 2.56", "这一行 Git 2.56"), 1.0)
        forward = ab.ordered_token_similarity("alpha beta gamma", "alpha beta gamma")
        reordered = ab.ordered_token_similarity("alpha beta gamma", "gamma beta alpha")
        self.assertGreater(forward, reordered)
        self.assertEqual(ab.ordered_token_similarity("", "anything"), 0.0)


class CompareCueWindowsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.script = {"lines": [
            {"id": "l1", "narration": "Alpha beta"},
            {"id": "l2", "narration": "Gamma delta"},
        ]}
        self.timing = [{"start": 0.0, "duration": 1.0}, {"start": 1.0, "duration": 1.0}]

    def _status(self, segments):
        rows = ab.compare_cue_windows(self.script, self.timing, segments)
        self.assertEqual(len(rows), 2)
        return rows

    def test_plausible_cue_alignment(self) -> None:
        rows = self._status([
            {"start_ms": 10, "end_ms": 900, "text": "Alpha beta"},
            {"start_ms": 1010, "end_ms": 1950, "text": "Gamma delta"},
        ])
        self.assertEqual(rows[0]["status"], "TEXT_TIMING_PLAUSIBLE")
        self.assertEqual(rows[1]["status"], "TEXT_TIMING_PLAUSIBLE")
        self.assertEqual(rows[0]["line_id"], "l1")
        self.assertEqual(rows[0]["start_ms"], 0)
        self.assertEqual(rows[0]["end_ms"], 1000)

    def test_no_cue_transcript(self) -> None:
        rows = self._status([{"start_ms": 1010, "end_ms": 1950, "text": "Gamma delta"}])
        self.assertEqual(rows[0]["status"], "NO_CUE_TRANSCRIPT")
        self.assertEqual(rows[0]["coverage"], 0.0)
        self.assertEqual(rows[0]["ordered_similarity"], 0.0)

    def test_cross_cue_segment_is_ambiguous_not_apportioned(self) -> None:
        rows = self._status([
            {"start_ms": 0, "end_ms": 1800, "text": "Alpha beta Gamma delta"},
        ])
        self.assertEqual(rows[0]["status"], "AMBIGUOUS_CROSS_CUE")
        self.assertEqual(rows[1]["status"], "AMBIGUOUS_CROSS_CUE")

    def test_word_mismatch_within_cue_flagged(self) -> None:
        rows = self._status([
            {"start_ms": 0, "end_ms": 950, "text": "Wrong words entirely"},
            {"start_ms": 1010, "end_ms": 1950, "text": "Gamma delta"},
        ])
        self.assertEqual(rows[0]["status"], "POSSIBLE_CUE_WORD_OR_ORDER_MISMATCH")
        self.assertEqual(rows[1]["status"], "TEXT_TIMING_PLAUSIBLE")

    def test_detector_never_sets_production_ready(self) -> None:
        rows = self._status([])
        self.assertTrue(all("production_ready" not in r for r in rows))
        self.assertIn("compare_cue_windows", ab.__all__)
        self.assertIn("ordered_token_similarity", ab.__all__)


class SingleLineWidthTest(unittest.TestCase):
    def test_cjk_and_ascii_advance_estimate(self) -> None:
        self.assertTrue(subs.single_line_fits("短行", 390, 19))
        self.assertFalse(subs.single_line_fits("这是一段非常非常长而且绝对不可能在窄屏单行内放下的中文句子", 360, 18))

    def test_validate_caption_width_rows(self) -> None:
        subs.validate_caption_width(None, 360, 640)
        subs.validate_caption_width([{"combined": "短 / Short"}], 390, 844)
        with self.assertRaisesRegex(ValueError, "SINGLE_LINE_CAPTION_TOO_WIDE"):
            subs.validate_caption_width([{"combined": "超长中文句子" * 20 + " / Way too long English line for narrow viewport"}], 360, 640)


if __name__ == "__main__":
    unittest.main()
