#!/usr/bin/env python3
"""P1-B regression tests: isolated Manim runtime, TokenizedScene, unified ASS subtitles, and multi-engine QC.

Run: python tests/test_p1b_manim_dual_engine.py
"""

from __future__ import annotations

import json
import math
import os
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for cand in (ROOT / "src", ROOT / "scripts"):
    if str(cand) not in sys.path:
        sys.path.insert(0, str(cand))

from contentops.media.compositor import build_word_ass_subtitles, compose_episode  # noqa: E402
from contentops.media.engine_router import _resolve_manim_python, probe_active_engines  # noqa: E402
from contentops.media.scene_engine import BeatSpec, ManimEngine, get_scene_engine  # noqa: E402
from contentops.media.universal_visual_qc import run_universal_visual_qc  # noqa: E402
from process_utils import hidden_run  # noqa: E402


def _write_tone_wav(path: Path, duration_s: float = 4.0, sr: int = 32000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(round(duration_s * sr))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            v = int(9000 * math.sin(2.0 * math.pi * 440.0 * i / sr))
            frames.extend(struct.pack("<h", v))
        wf.writeframes(bytes(frames))


def _make_colored_moving_mp4(path: Path, bg_hex: str, duration_s: float = 2.0, w: int = 1080, h: int = 1920) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Animated moving bar on top of solid design-token background so freezedetect sees motion
    # while outer margins stay pure bg_hex.
    vf = f"drawbox=x='mod(t*220,{w-240})+120':y={h//2-40}:w=120:h=80:color=#157F8B@1:t=fill"
    proc = hidden_run(
        [
            "ffmpeg", "-y", "-hide_banner", "-nostdin",
            "-f", "lavfi", "-i", f"color=c={bg_hex}:s={w}x{h}:r=30:d={duration_s:.3f}",
            "-vf", vf,
            "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p", "-r", "30", "-an",
            str(path),
        ],
        cwd=str(ROOT),
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr)


class ManimIsolationAndTokenTests(unittest.TestCase):
    def test_manim_python_resolution_priority_env_lock_venv_current(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake_root = Path(td)
            venv_py = fake_root / ".venv-manim" / "Scripts" / "python.exe"
            venv_py.parent.mkdir(parents=True, exist_ok=True)
            venv_py.write_text("", encoding="utf-8")

            lock_py = fake_root / "custom-lock-py.exe"
            lock_py.write_text("", encoding="utf-8")
            (fake_root / "runtime").mkdir()
            (fake_root / "runtime" / "manim.lock.json").write_text(
                json.dumps({"backend": "manim", "venv_python": str(lock_py)}),
                encoding="utf-8",
            )

            env_py = fake_root / "env-py.exe"
            env_py.write_text("", encoding="utf-8")

            cfg = {
                "env_var": "CONTENTOPS_MANIM_PYTHON",
                "lock_file": "runtime/manim.lock.json",
                "venv_candidates": [".venv-manim/Scripts/python.exe", ".venv-manim/bin/python"],
            }

            with mock.patch.dict(os.environ, {"CONTENTOPS_MANIM_PYTHON": str(env_py)}, clear=False):
                p, src = _resolve_manim_python(fake_root, cfg)
                self.assertEqual(p, env_py)
                self.assertEqual(src, "env:CONTENTOPS_MANIM_PYTHON")

            with mock.patch.dict(os.environ, {"CONTENTOPS_MANIM_PYTHON": ""}, clear=False):
                p2, src2 = _resolve_manim_python(fake_root, cfg)
                self.assertEqual(p2, lock_py)
                self.assertTrue(src2.startswith("lock:"))

                # Stale lock falls through cleanly to .venv-manim
                lock_py.unlink()
                p3, src3 = _resolve_manim_python(fake_root, cfg)
                self.assertEqual(p3, venv_py)
                self.assertEqual(src3, "venv:.venv-manim")

                # Missing .venv-manim falls back to sys.executable
                venv_py.unlink()
                p4, src4 = _resolve_manim_python(fake_root, cfg)
                self.assertEqual(p4, Path(sys.executable))
                self.assertEqual(src4, "current_python")

    def test_tokenized_scene_loads_account_tokens_and_blocks_black_bg(self) -> None:
        venv_py = ROOT / ".venv-manim" / "Scripts" / "python.exe"
        if not venv_py.is_file():
            # Fallback to verifying via design_tokens.json directly in CI without manim installed
            dt = json.loads((ROOT / "config" / "design_tokens.json").read_text(encoding="utf-8"))
            self.assertEqual(dt["account_overrides"]["x-superplay-future-intelligence"]["palette"]["background"], "#E9EDEF")
            return

        code = (
            "import sys; sys.path.insert(0, 'scripts'); "
            "import manim_scenes as ms; "
            "t = ms.resolve_account_design_tokens('x-superplay-future-intelligence'); "
            "assert t['palette']['bg'] == '#E9EDEF', t; "
            "assert t['palette']['accent'] == '#157F8B', t; "
            "assert t['safe_zone']['right_px'] == 160, t; "
            "print('OK')"
        )
        proc = hidden_run([str(venv_py), "-c", code], cwd=str(ROOT), timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

        # Reject pure black background even if smuggled in props
        bad_code = "\n".join([
            "import sys",
            "from unittest import mock",
            "sys.path.insert(0, 'scripts')",
            "import manim_scenes as ms",
            "with mock.patch.object(ms, 'ACCOUNTS_DIR', ms.ROOT / 'nonexistent'), \\",
            "     mock.patch.object(ms, 'DESIGN_TOKENS_PATH', ms.ROOT / 'nonexistent'):",
            "    ms.resolve_account_design_tokens('x', {'palette': {'bg': '#000000'}})",
        ])
        bad_proc = hidden_run([str(venv_py), "-c", bad_code], cwd=str(ROOT), timeout=30)
        self.assertNotEqual(bad_proc.returncode, 0)
        self.assertIn("forbidden pure-black background", bad_proc.stderr + bad_proc.stdout)

    def test_manim_engine_real_formula_render_locks_duration_and_bg(self) -> None:
        eng = get_scene_engine("manim")
        self.assertIsInstance(eng, ManimEngine)
        probe = eng.probe()
        if not probe.get("available"):
            self.skipTest(f"isolated .venv-manim unavailable in this environment: {probe.get('reason')}")

        dt = json.loads((ROOT / "config" / "design_tokens.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as td:
            proj = Path(td)
            beat = BeatSpec(
                beat_id="b-formula",
                start_ms=0,
                end_ms=3000,
                duration_ms=3000,
                beat_type="formula_derivation",
                payload={
                    "tag": "FORMULA",
                    "headline": "缩放点积注意力",
                    "steps": [
                        {"expr": "Score = Q · Kᵀ / √dₖ", "note": "归一化点积"},
                        {"expr": "Attn = softmax(Score) · V", "note": "权重聚合"},
                    ],
                },
            )
            out_mp4 = proj / "assets" / "generated" / "manim" / "b-formula.mp4"
            clip = eng.render_beat(
                beat,
                dt,
                work_dir=proj / "work" / "manim" / "b-formula",
                out_path=out_mp4,
                context={"project": proj, "account_slug": "x-superplay-future-intelligence", "purpose": "test"},
            )
            self.assertTrue(clip.clip_path.is_file())
            self.assertEqual((clip.width, clip.height), (1080, 1920))
            self.assertEqual(clip.fps, 30)
            self.assertLessEqual(abs(clip.drift_ms), 35)


class DualEngineCompositorAndQCTests(unittest.TestCase):
    def test_unified_ass_subtitles_and_multi_engine_qc_pass_and_catch_black_splice(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as td:
            proj = Path(td)
            (proj / "receipts").mkdir(parents=True)
            (proj / "assets" / "voice").mkdir(parents=True)
            (proj / "final").mkdir(parents=True)

            wav = proj / "assets" / "voice" / "narration.wav"
            _write_tone_wav(wav, duration_s=4.0)
            wt = {
                "schema": "contentops.word-timestamps/v1",
                "duration_ms": 4000,
                "words": [
                    {"word": "双", "start_ms": 50, "end_ms": 300},
                    {"word": "引擎", "start_ms": 300, "end_ms": 800},
                    {"word": "统一", "start_ms": 900, "end_ms": 1400},
                    {"word": "Token", "start_ms": 1400, "end_ms": 2000},
                    {"word": "无", "start_ms": 2100, "end_ms": 2500},
                    {"word": "黑底", "start_ms": 2500, "end_ms": 3100},
                    {"word": "拼接。", "start_ms": 3100, "end_ms": 3900},
                ],
            }
            wt_path = proj / "assets" / "voice" / "word_timestamps.json"
            wt_path.write_text(json.dumps(wt, ensure_ascii=False), encoding="utf-8")

            ass_out = build_word_ass_subtitles(
                wt,
                proj / "work" / "test.ass",
                primary_hex="#18181B",
                highlight_hex="#157F8B",
                bg_hex="#E9EDEF",
                highlights=["Token", "黑底"],
            )
            ass_text = ass_out.read_text(encoding="utf-8")
            self.assertIn("PlayResX: 1080", ass_text)
            self.assertIn("Dialogue:", ass_text)
            self.assertIn("\\kf", ass_text)

            hf_clip = proj / "assets" / "generated" / "hyperframes" / "b1.mp4"
            manim_clip = proj / "assets" / "generated" / "manim" / "b2.mp4"
            _make_colored_moving_mp4(hf_clip, "#E9EDEF", duration_s=2.0)
            _make_colored_moving_mp4(manim_clip, "#E9EDEF", duration_s=2.0)

            routing_doc = {
                "schema": "contentops.engine-routing/v1",
                "account_slug": "x-superplay-future-intelligence",
                "default_compositor": "hyperframes",
                "primary_engine": "manim",
                "engines_used": ["hyperframes", "manim"],
                "beats": [
                    {"beat_id": "b1", "engine_id": "hyperframes", "start_ms": 0, "end_ms": 2000, "clip_path": "project://assets/generated/hyperframes/b1.mp4"},
                    {"beat_id": "b2", "engine_id": "manim", "start_ms": 2000, "end_ms": 4000, "clip_path": "project://assets/generated/manim/b2.mp4"},
                ],
            }
            (proj / "receipts" / "engine_routing.json").write_text(json.dumps(routing_doc), encoding="utf-8")
            (proj / "receipts" / "narration.json").write_text(
                json.dumps({"provider": "minimax_native", "engine": "minimax_speech", "is_mock": False, "duration_s": 4.0}),
                encoding="utf-8",
            )

            storyboard = {
                "narration": "assets/voice/narration.wav",
                "shots": [
                    {"shot_id": "b1", "duration": 2.0, "source": "assets/generated/hyperframes/b1.mp4"},
                    {"shot_id": "b2", "duration": 2.0, "source": "assets/generated/manim/b2.mp4"},
                ],
            }
            final_mp4 = proj / "final" / "dual.mp4"
            res = compose_episode(
                project=proj,
                storyboard=storyboard,
                out_mp4=final_mp4,
                routed_clips=routing_doc["beats"],
                bg_hex="#E9EDEF",
                word_timestamps_path=wt_path,
                subtitle_style={"highlights": ["Token"]},
            )
            self.assertTrue(res["subtitles_burned"])
            self.assertEqual(res["subtitle_mode"], "unified_word_ass")

            qc_pass = run_universal_visual_qc(project=proj, slug="dual", video_path=final_mp4)
            self.assertEqual(qc_pass["state"], "PASS", qc_pass)
            self.assertTrue(qc_pass["checks"]["multi_engine_consistency"]["pass"])
            self.assertEqual(len(qc_pass["checks"]["multi_engine_consistency"]["adjacent_transitions"]), 1)

            # Replace Manim clip with a jarring pure-black background clip -> multi_engine_consistency MUST FAIL
            _make_colored_moving_mp4(manim_clip, "#000000", duration_s=2.0)
            qc_fail = run_universal_visual_qc(project=proj, slug="dual", video_path=final_mp4)
            self.assertEqual(qc_fail["state"], "FAIL")
            self.assertIn("multi_engine_consistency", qc_fail["failures"])

    def test_p2_two_pass_loudnorm_bt709_lock_cropped_freeze_and_manim_sub_beats(self) -> None:
        from contentops.media.scene_engine import EngineRenderError, build_manim_sub_beats

        # 1. ManimEngine > 4.0s MUST enforce time-anchored sub_beats
        eng = ManimEngine()
        dt = json.loads((ROOT / "config" / "design_tokens.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as td:
            proj = Path(td)
            (proj / "receipts").mkdir(parents=True)
            (proj / "assets" / "voice").mkdir(parents=True)
            (proj / "final").mkdir(parents=True)

            long_beat_no_sub = BeatSpec(
                beat_id="b-long-bad",
                start_ms=0,
                end_ms=6500,
                duration_ms=6500,
                beat_type="formula_derivation",
                payload={"headline": "无子步骤长镜头"},
            )
            with self.assertRaises(EngineRenderError):
                eng.render_beat(
                    long_beat_no_sub,
                    dt,
                    work_dir=proj / "work" / "bad",
                    out_path=proj / "bad.mp4",
                    context={"project": proj, "skip_render": True},
                )

            sub_beats = build_manim_sub_beats(6500, {"steps": ["第一步", "第二步", "第三步"]})
            self.assertGreaterEqual(len(sub_beats), 2)
            long_beat_ok = BeatSpec(
                beat_id="b-long-ok",
                start_ms=0,
                end_ms=6500,
                duration_ms=6500,
                beat_type="formula_derivation",
                payload={"headline": "带子步骤长镜头", "sub_beats": sub_beats},
            )
            dry_clip = eng.render_beat(
                long_beat_ok,
                dt,
                work_dir=proj / "work" / "ok",
                out_path=proj / "ok.mp4",
                context={"project": proj, "skip_render": True},
            )
            self.assertEqual(dry_clip.target_duration_ms, 6500)

            # 2. Two-pass loudnorm hits -14.0 ± 0.5 LUFS and BT.709 tv range is locked
            wav = proj / "assets" / "voice" / "narration.wav"
            _write_tone_wav(wav, duration_s=4.0)
            clip_a = proj / "assets" / "generated" / "hyperframes" / "a.mp4"
            _make_colored_moving_mp4(clip_a, "#E9EDEF", duration_s=4.0)
            (proj / "receipts" / "narration.json").write_text(
                json.dumps({"provider": "minimax_native", "engine": "minimax_speech", "is_mock": False, "duration_s": 4.0}),
                encoding="utf-8",
            )
            final_mp4 = proj / "final" / "p2-polish.mp4"
            comp = compose_episode(
                project=proj,
                storyboard={"narration": "assets/voice/narration.wav", "shots": [{"shot_id": "a", "duration": 4.0, "source": "assets/generated/hyperframes/a.mp4"}]},
                out_mp4=final_mp4,
                bg_hex="#E9EDEF",
            )
            v_lufs = float(comp["audio_stats"]["voice_lufs"])
            self.assertGreaterEqual(v_lufs, -14.5, comp["audio_stats"])
            self.assertLessEqual(v_lufs, -13.5, comp["audio_stats"])
            self.assertTrue(comp["audio_stats"]["voice_loudnorm_two_pass"])

            probe = hidden_run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=color_space,color_primaries,color_transfer,color_range",
                 "-of", "json", str(final_mp4)],
                cwd=str(ROOT),
                timeout=60,
            )
            stream0 = (json.loads(probe.stdout or "{}").get("streams") or [{}])[0]
            self.assertEqual(stream0.get("color_space"), "bt709")
            self.assertEqual(stream0.get("color_range"), "tv")

            # 3. Cropped freezedetect MUST catch a video whose ONLY motion is a top progress bar
            fake_bar_mp4 = proj / "final" / "fake-bar.mp4"
            bar_proc = hidden_run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-nostdin",
                    "-f", "lavfi", "-i", "color=c=#E9EDEF:s=360x640:r=30:d=5.5",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=5.5",
                    "-vf", "drawbox=x=0:y=16:w='min(360,max(4,t*65))':h=6:color=#157F8B@1:t=fill",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(fake_bar_mp4),
                ],
                cwd=str(ROOT),
                timeout=120,
            )
            self.assertEqual(bar_proc.returncode, 0, bar_proc.stderr)
            (proj / "receipts" / "narration.json").write_text(
                json.dumps({"provider": "minimax_native", "engine": "minimax_speech", "is_mock": False, "duration_s": 5.5}),
                encoding="utf-8",
            )
            qc_bar = run_universal_visual_qc(project=proj, slug="fake-bar", video_path=fake_bar_mp4)
            self.assertEqual(qc_bar["state"], "FAIL", qc_bar)
            self.assertIn("no_static_shot_over_4s", qc_bar["failures"])
            self.assertGreater(qc_bar["checks"]["no_static_shot_over_4s"]["max_freeze_s"], 4.0)


if __name__ == "__main__":
    unittest.main()
