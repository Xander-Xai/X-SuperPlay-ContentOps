#!/usr/bin/env python3
"""Tests for scripts/lint_copy.py and copy_lint gate integration."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import copy_review as copy_review_cli  # noqa: E402
import lint_copy as lc  # noqa: E402
import render_hyperframes as rh  # noqa: E402


def _write_wav(path: Path, duration_s: float = 12.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sr = 16000
    nframes = int(sr * duration_s)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * nframes)


class CopyLintTests(unittest.TestCase):
    def test_blocks_banned_ai_cliches_with_exact_line_and_token(self) -> None:
        bad = (
            "第一行正常口播。\n"
            "在这个快节奏的时代，我们不仅如此，还要赋能团队实现降本增效。\n"
            "总而言之，这一点毋庸置疑。\n"
        )
        res = lc.lint_copy(bad, mode="video")
        self.assertFalse(res["ok"])
        tokens = {(v["line"], v["token"]) for v in res["violations"]}
        self.assertIn((2, "在这个快节奏的时代"), tokens)
        self.assertIn((2, "不仅如此"), tokens)
        self.assertIn((2, "赋能"), tokens)
        self.assertIn((3, "总而言之"), tokens)

    def test_blocks_buzzword_stacking_parallelism_and_long_clauses(self) -> None:
        bad_parallel = (
            "第一，先拆解现状。\n"
            "第二，再对齐目标。\n"
            "第三，推进闭环实施。\n"
            "第四，持续复盘优化。\n"
        )
        res1 = lc.lint_copy(bad_parallel, mode="video")
        self.assertFalse(res1["ok"])
        self.assertTrue(any(v["rule"] == "EXCESS_PARALLELISM" for v in res1["violations"]))

        bad_buzz = "这套方法论必须找准抓手并且彻底打通底层逻辑完成全部业务闭环和多维度痛点覆盖。\n"
        res2 = lc.lint_copy(bad_buzz, mode="video")
        self.assertFalse(res2["ok"])
        self.assertTrue(any(v["rule"] == "BUZZWORD_STACKING" for v in res2["violations"]))
        self.assertTrue(any(v["rule"] == "SPOKEN_CLAUSE_TOO_LONG" for v in res2["violations"]))

    def test_natural_sample_with_cues_compiles_to_valid_paced_timeline(self) -> None:
        sample = (ROOT / "config" / "voice_samples" / "video_narration_sample.md").read_text(encoding="utf-8")
        res = lc.lint_copy(sample, mode="video")
        self.assertTrue(res["ok"], res["violations"])
        self.assertIn("<#0.4#>", res["clean_tts_text"])
        self.assertNotIn("[CUE:", res["clean_tts_text"])

        parsed = lc.parse_narration_script(sample)
        with self.assertRaises(ValueError):
            lc.cues_to_plan_spec(parsed, account_slug="x-superplay-1024", template="tech-demo-pip")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wav = root / "voice.wav"
            _write_wav(wav, duration_s=11.0)
            shot = root / "shot.png"
            shot.write_bytes(b"\x89PNG\r\n\x1a\n")
            plan_spec = lc.cues_to_plan_spec(
                parsed,
                account_slug="x-superplay-1024",
                template="tech-demo-pip",
                default_media=str(shot),
            )
            wt_doc = {
                "schema": "contentops.word-timestamps/v1",
                "duration_ms": 11000,
                "words": [
                    {"word": "实测", "start_ms": 500, "end_ms": 1100},
                    {"word": "收敛", "start_ms": 2400, "end_ms": 3200},
                    {"word": "词级时间戳", "start_ms": 5600, "end_ms": 6700},
                    {"word": "全绿", "start_ms": 8400, "end_ms": 9100},
                ],
            }
            tl = rh.build_timeline(
                account_slug="x-superplay-1024",
                template="tech-demo-pip",
                word_timestamps_doc=wt_doc,
                plan_spec=plan_spec,
                audio_path=wav,
            )
            rh.validate_timeline(tl, base_dir=root, enforce_pacing=True)
            self.assertEqual(tl["pips"][0]["trigger_keyword"], "词级时间戳")
            self.assertEqual(tl["pips"][0]["start_ms"], 5600)

    def test_cli_blocks_exit_4_and_copy_review_refuses_ai_cliche(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad_file = Path(td) / "bad.md"
            bad_file.write_text("归根结底我们要赋能闭环抓手矩阵。\n", encoding="utf-8")
            self.assertEqual(lc.main(["--file", str(bad_file), "--type", "video", "--json"]), 4)

            proj = ROOT / "projects" / "_local" / f"lint-check-{os.getpid()}"
            try:
                (proj / "00_brief").mkdir(parents=True, exist_ok=True)
                (proj / "draft.md").write_text(
                    "总而言之，这是一个赋能闭环痛点维度的文章。[ref](https://example.com)\n",
                    encoding="utf-8",
                )
                (proj / "graphic-input.json").write_text(
                    json.dumps({"account": "x-superplay-1024", "draft": "draft.md", "images": []}),
                    encoding="utf-8",
                )
                rc = copy_review_cli.main([
                    f"projects/_local/{proj.name}",
                    "--approve", "--reviewer", "Tester", "--opinion", "Attempt", "--confirm", "--json",
                ])
                self.assertEqual(rc, 1)
            finally:
                import shutil
                shutil.rmtree(proj, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
