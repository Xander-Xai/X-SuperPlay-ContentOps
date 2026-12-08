#!/usr/bin/env python3
"""Tests for V3-A craft upgrades: backdrops, icons, layout routing, PiP, SFX, BGM dropouts & chapter xfade.

Run: python tests/test_v3a_craft_upgrades.py
"""
from __future__ import annotations

import json
import math
import shutil
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import m5_production  # noqa: E402
import render_hyperframes as rh  # noqa: E402
from contentops.media import bgm_planner as bgm  # noqa: E402
from contentops.media import compositor  # noqa: E402
from contentops.media import icons as icon_lib  # noqa: E402
from contentops.media.engine_router import _resolve_manim_python  # noqa: E402
from process_utils import hidden_run  # noqa: E402


def _write_tone_wav(path: Path, *, duration_s: float = 3.0, freq_hz: float = 220.0, amp: float = 0.25, sr: int = 48000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(round(duration_s * sr))
    frames = bytearray()
    for i in range(n):
        val = int(round(max(-1.0, min(1.0, amp * math.sin(2.0 * math.pi * freq_hz * i / sr))) * 32767.0))
        frames.extend(struct.pack("<h", val))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))
    return path


def _wav_rms(path: Path, start_s: float, end_s: float) -> float:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        i0 = max(0, int(round(start_s * sr)))
        i1 = max(i0 + 1, int(round(end_s * sr)))
        wf.setpos(min(i0, wf.getnframes() - 1))
        raw = wf.readframes(i1 - i0)
    samples = struct.unpack(f"<{len(raw) // 2}h", raw)
    if ch > 1:
        samples = samples[::ch]
    if not samples:
        return 0.0
    sq = sum((s / 32768.0) ** 2 for s in samples)
    return math.sqrt(sq / len(samples))


class V3ABackdropsAndBrandTests(unittest.TestCase):
    def test_prebaked_backdrops_exist_at_1080x1920_and_not_flat(self) -> None:
        required = ("slate-editorial", "obsidian-studio", "warm-paper", "pixel-grid")
        tokens = json.loads((ROOT / "config" / "design_tokens.json").read_text(encoding="utf-8"))
        themes = tokens.get("themes") or {}
        for name in required:
            p = ROOT / "assets" / "backdrops" / f"{name}.png"
            self.assertTrue(p.is_file(), f"missing backdrop {p}")
            with Image.open(p) as im:
                self.assertEqual(im.size, (1080, 1920))
                center = im.getpixel((540, 960))
                corner = im.getpixel((20, 20))
                self.assertNotEqual(center, corner, f"{name}.png should have vignette shading")
            self.assertIn(name, themes)
            self.assertTrue(str(themes[name].get("backdrop") or "").endswith(f"{name}.png"))

    def test_account_brand_short_and_no_truncation_in_engines(self) -> None:
        expected = {
            "x-superplay-future-intelligence": "未来智能",
            "x-superplay-1024": "1024实操",
            "x-superplay-english": "SuperPlay",
        }
        for slug, short in expected.items():
            cfg = json.loads((ROOT / "config" / "accounts" / f"{slug}.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg.get("display_brand_short"), short)
            self.assertEqual(rh._load_account_brand_short(slug), short)

        manim_py, _ = _resolve_manim_python(ROOT, {})
        if manim_py:
            code = (
                "import sys; sys.path.insert(0, 'scripts'); "
                "import manim_scenes as ms; "
                "t = ms.resolve_account_design_tokens('x-superplay-future-intelligence'); "
                "assert t['display_brand_short'] == '未来智能'; "
                "assert t['backdrop'].endswith('slate-editorial.png')"
            )
            proc = hidden_run([manim_py, "-c", code], cwd=str(ROOT), timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stderr)
        manim_src = (ROOT / "scripts" / "manim_scenes.py").read_text(encoding="utf-8")
        self.assertIn("display_brand_short", manim_src)
        self.assertIn("ImageMobject", manim_src)
        self.assertIn("def icon_mobject", manim_src)

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "ep"
            (proj / "script").mkdir(parents=True)
            nar_wav = _write_tone_wav(proj / "assets" / "narration.wav", duration_s=5.0, amp=0.05)
            wt_doc = {
                "duration_ms": 5000,
                "words": [
                    {"word": "每写", "start_ms": 100, "end_ms": 400},
                    {"word": "一个字", "start_ms": 400, "end_ms": 800},
                    {"word": "原声", "start_ms": 1000, "end_ms": 1500},
                    {"word": "同步", "start_ms": 1500, "end_ms": 2200},
                    {"word": "解析", "start_ms": 2200, "end_ms": 3000},
                ],
            }
            beats = [
                {
                    "id": "b1",
                    "beat_type": "hook_card",
                    "visual_beat_template": "HOOK_FULL",
                    "headline": "每写一个字重算一万次？",
                    "hero_stat": "500x",
                    "hero_label": "冗余计算暴增",
                    "icon": "zap",
                    "bullets": ["没有缓存：步步重算", "开启缓存：增量只算新词"],
                    "bars": [{"label": "无缓存", "value": "500,500", "pct": 95}, {"label": "KV Cache", "value": "1,000", "pct": 12}],
                }
            ]
            pips = [
                {
                    "id": "p1",
                    "kind": "audio_badge",
                    "trigger_keyword": "原声",
                    "end_trigger_keyword": "解析",
                    "caption": "原声同步解析",
                    "icon": "brain",
                }
            ]
            tl = rh.build_timeline(
                account_slug="x-superplay-future-intelligence",
                template="tech-demo-pip",
                word_timestamps_doc=wt_doc,
                plan_spec={"episode_tag": "KV CACHE", "beats": beats, "pips": pips},
                audio_path=nar_wav,
                theme="slate-editorial",
                asset_base_dir=proj,
            )
            self.assertEqual(tl["meta"]["display_brand_short"], "未来智能")
            self.assertTrue(tl["meta"]["backdrop"].endswith("slate-editorial.png"))
            self.assertTrue(tl["beats"][0]["slots"]["icon_svg"].startswith("<svg"))
            self.assertEqual(tl["pips"][0]["kind"], "audio_badge")
            rh.validate_timeline(tl, base_dir=proj)

            comp_dir = proj / "comp"
            rh.hydrate_composition(tl, work_dir=comp_dir, asset_base_dir=proj)
            self.assertTrue((comp_dir / "assets" / "slate-editorial.png").is_file())
            html = (comp_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("backdrop-img", html)
            self.assertIn("pip-audio-badge", html)
            self.assertNotIn("X-SUPERPLAY-FUTURE-INTELLIGE", html)


class V3AIconsAndRoutingTests(unittest.TestCase):
    def test_lucide_icons_bundled_and_resolver_works(self) -> None:
        names = icon_lib.list_available_icons()
        self.assertGreaterEqual(len(names), 60)
        for required in ("cpu", "database", "brain", "terminal", "workflow", "zap", "layers"):
            self.assertIn(required, names)
            p = icon_lib.resolve_icon_path(required)
            self.assertIsNotNone(p)
            svg = icon_lib.resolve_icon_svg(required, color="#38BDF8", size=28)
            self.assertIn('width="28"', svg)
            self.assertIn('stroke="#38BDF8"', svg)
        self.assertEqual(icon_lib.infer_icon_for_text("显存容量对比"), "memory-stick")
        self.assertEqual(icon_lib.infer_icon_for_text("unknown fallback", fallback="cpu"), "cpu")

    def test_m5_routing_keeps_hook_full_and_kinetic_callout(self) -> None:
        self.assertEqual(
            m5_production._effective_visual_template({"beat_type": "hook_card", "visual_beat_template": "HOOK_FULL"}),
            "HOOK_FULL",
        )
        self.assertEqual(
            m5_production._effective_visual_template(
                {"beat_type": "insight_cards", "visual_beat_template": "KINETIC_CALLOUT", "counter_to": 500}
            ),
            "KINETIC_CALLOUT",
        )
        self.assertEqual(
            m5_production._effective_visual_template(
                {"beat_type": "insight_cards", "visual_beat_template": "CONCEPT_CARD", "counter_to": 500}
            ),
            "KINETIC_CALLOUT",
        )


class V3AAudioLibraryDropoutAndXfadeTests(unittest.TestCase):
    def test_audio_library_index_rejects_synthetic_and_resolves_6_semantic_sfx(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lib = Path(td) / "audio_library"
            (lib / "bgm").mkdir(parents=True)
            (lib / "sfx").mkdir(parents=True)
            fake_bgm = _write_tone_wav(lib / "bgm" / "fake.wav", duration_s=4.0)
            real_bgm = _write_tone_wav(lib / "bgm" / "real.wav", duration_s=4.0)
            manifest = {
                "bgm_tracks": [
                    {
                        "id": "bgm-synth",
                        "file": "bgm/fake.wav",
                        "rights_state": "CLEARED_LOCAL",
                        "license": "CC0",
                        "synthetic": True,
                        "moods": ["focused"],
                    },
                    {
                        "id": "bgm-real",
                        "file": "bgm/real.wav",
                        "rights_state": "CLEARED_LOCAL",
                        "license": "CC0",
                        "synthetic": False,
                        "moods": ["technical_explainer", "focused"],
                    },
                ]
            }
            (lib / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            _ = (fake_bgm, real_bgm)
            idx = bgm.index_audio_library(
                lib,
                measure=lambda _p: bgm.AudioMeasurements(duration_s=4.0, integrated_lufs=-20.0, true_peak_db=-3.0, peak_db=-4.0, loudness_range_lu=4.0),
            )
            self.assertEqual(idx["usable_count"], 1)
            sel = bgm.select_track(idx, account_slug="x-superplay-future-intelligence")
            self.assertEqual(sel["state"], "SELECTED")
            self.assertEqual(sel["selected"]["asset_id"], "bgm-real")

        for sfx_name in ("camera_whoosh", "card_pop", "node_tick", "alert_buzz", "insight_chime", "counter_rise", "whoosh", "pop", "tick", "success"):
            resolved = bgm.resolve_sfx_asset(sfx_name)
            self.assertIsNotNone(resolved, f"SFX asset missing for {sfx_name}")
            self.assertTrue(resolved.is_file())

    def test_bgm_dropout_filter_and_duration_preserving_chapter_xfade(self) -> None:
        spans = compositor.normalize_bgm_dropouts([{"dropout_ms": 1500, "duration_s": 0.40}], max_duration_s=3.0)
        self.assertEqual(len(spans), 1)
        start_s, end_s = spans[0]
        self.assertAlmostEqual(end_s - start_s, 0.40, places=2)
        flt = compositor.build_bgm_dropout_filter(spans)
        self.assertIn("eval=frame", flt)

        if not shutil.which("ffmpeg"):
            return

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bgm_wav = _write_tone_wav(tmp / "bgm.wav", duration_s=3.0, freq_hz=220.0, amp=0.35)
            out_wav = tmp / "bgm_drop.wav"
            proc = hidden_run(
                ["ffmpeg", "-y", "-hide_banner", "-nostdin", "-i", str(bgm_wav), "-af", flt, str(out_wav)],
                cwd=str(ROOT),
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            rms_pre = _wav_rms(out_wav, 0.25, 0.85)
            rms_drop = _wav_rms(out_wav, start_s + 0.08, end_s - 0.08)
            rms_post = _wav_rms(out_wav, 1.75, 2.50)
            self.assertGreater(rms_pre, 0.10)
            self.assertLess(rms_drop, rms_pre * 0.05)
            self.assertGreater(rms_post, 0.10)

            # Verify <=180ms chapter xfade preserves exact total duration (av_drift_ms ~ 0) across 4 segments
            segs = []
            for idx, col in enumerate(("red", "blue", "green", "gold")):
                seg_p = tmp / f"seg{idx}.mp4"
                p = hidden_run(
                    [
                        "ffmpeg", "-y", "-hide_banner", "-nostdin",
                        "-f", "lavfi", "-i", f"color=c={col}:s=160x284:r=30:d=1.0",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(seg_p),
                    ],
                    cwd=str(ROOT),
                    timeout=30,
                )
                self.assertEqual(p.returncode, 0, p.stderr)
                segs.append((seg_p, 1.0, idx == 2))
            joined = tmp / "joined.mp4"
            stats = compositor._concat_with_cuts(segs, joined, work_dir=tmp / "w")
            self.assertEqual(stats["chapter_transitions"], 1)
            probe = hidden_run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(joined)],
                cwd=str(ROOT),
                timeout=30,
            )
            self.assertEqual(probe.returncode, 0, probe.stderr)
            out_dur = float(probe.stdout.strip())
            self.assertAlmostEqual(out_dur, 4.0, delta=0.05)


if __name__ == "__main__":
    unittest.main(verbosity=2)
