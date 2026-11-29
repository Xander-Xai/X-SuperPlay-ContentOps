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

    def test_p2_ai_cliche_vs_real_pitfall_streak_hook_brief_and_pre_tts_gate(self) -> None:
        from unittest import mock

        import m5_production
        from contentops.routing.brief import validate_brief_materials

        ai_slop = (
            "随着人工智能的飞速发展，这个话题越来越受到关注。\n"
            "在当今时代，大家都希望把事情做得更好。\n"
            "每个团队都在寻找新的突破方向。\n"
            "不得不说，总而言之这是一个值得注意的问题。\n"
        )
        bad_res = lc.lint_copy(ai_slop, mode="video")
        self.assertFalse(bad_res["ok"])
        rules_hit = {v["rule"] for v in bad_res["violations"]}
        self.assertIn("BANNED_AI_CLICHE", rules_hit)
        self.assertIn("NO_CONCRETE_ENTITIES_STREAK", rules_hit)
        self.assertIn("MISSING_OPENING_HOOK", rules_hit)
        self.assertTrue(all(v.get("suggestion") for v in bad_res["violations"]))

        real_pitfall = (
            "实测跑了 3 次全都报错，真凶居然是色彩空间没锁。\n"
            "HyperFrames 输出是 bt709，Manim 默认却走了 bt601。\n"
            "结果双引擎拼接一到第 5 秒，底色直接偏移 23 个色差。\n"
            "我们在 compositor 统一锁死 tv 范围后，色差压到了 1.7。\n"
        )
        good_res = lc.lint_copy(real_pitfall, mode="video")
        self.assertTrue(good_res["ok"], good_res["violations"])

        # Raw-material brief.json validation
        bad_brief = {"topic": "只有标题", "core_thesis": "太短"}
        b_fail = validate_brief_materials(bad_brief)
        self.assertFalse(b_fail["ok"])
        self.assertIn("real_evidence", b_fail["missing"])
        self.assertIn("local_assets", b_fail["missing"])
        self.assertIn("target_pain", b_fail["missing"])

        good_brief = {
            "core_thesis": "双引擎底色跳变的真凶不是调色盘，而是 bt601 与暗角叠加。",
            "real_evidence": [
                "ffprobe 实测 scene-b1 为 bt709 而 scene-b2 无色彩空间标签",
                "visual-gate.json 实测跨引擎色差从 23.15 降到 1.73",
            ],
            "local_assets": ["assets/anchors/qc-compare.png"],
            "target_pain": "多引擎混排时出现肉眼可见背景闪色",
        }
        self.assertTrue(validate_brief_materials(good_brief)["ok"])

        # STRICT mode blocks BEFORE MiniMax TTS stage_narration is ever called
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td)
            for d in ("00_brief", "script", "sources", "receipts"):
                (proj / d).mkdir(parents=True)
            (proj / "project.yaml").write_text("id: demo\naccount_slug: x-superplay-1024\n", encoding="utf-8")
            (proj / "00_brief" / "brief.json").write_text(json.dumps(good_brief, ensure_ascii=False), encoding="utf-8")
            import hashlib
            runbook_sha = hashlib.sha256((ROOT / "docs" / "RUNBOOK.md").read_bytes()).hexdigest()
            (proj / "sources" / "assets.json").write_text(
                json.dumps({"assets": [{"id": "shot_a", "sha256": runbook_sha, "type": "REAL_DOCUMENT", "permission": "CREATED_BY_OWNER", "qc_status": "LEGIBLE", "repo_path": "docs/RUNBOOK.md"}]}),
                encoding="utf-8",
            )
            (proj / "sources" / "source-refs.json").write_text(
                json.dumps({"schema": "contentops.m5-source-refs/v1", "refs": []}),
                encoding="utf-8",
            )
            (proj / "script" / "claims.json").write_text(
                json.dumps({"schema": "contentops.claim-ledger/v1", "claims": []}),
                encoding="utf-8",
            )
            (proj / "script" / "script.json").write_text(
                json.dumps({
                    "schema": "contentops.m5-script/v1",
                    "language": "zh-CN",
                    "title": "套话拦截测试",
                    "lines": [{"id": "l1", "narration": ai_slop, "caption": "套话测试", "asset_id": "shot_a"}],
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            with mock.patch.object(m5_production, "_guard_checkout"), \
                 mock.patch.object(m5_production, "stage_narration") as tts_mock:
                with self.assertRaises(m5_production.M5Blocked) as ctx:
                    m5_production.build(proj, require_copy_review=False, mode="STRICT", narration_provider="minimax_native")
                tts_mock.assert_not_called()
                self.assertIn("STRICT copy_lint blocked MiniMax TTS", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
