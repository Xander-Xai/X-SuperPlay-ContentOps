#!/usr/bin/env python3
"""Offline regression tests for Phase 1 HyperFrames + MiniMax Audio-First pipeline.

Run: python tests/test_hyperframes_render.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import m5_production  # noqa: E402
import render_hyperframes as rh  # noqa: E402
import run_v1  # noqa: E402
import synthesize_narration as sn  # noqa: E402
from contentops.media.minimax_native_tts import (  # noqa: E402
    build_t2a_payload,
    normalize_word_timestamps,
)


def _write_silent_wav(path: Path, duration_s: float = 10.0, sample_rate: int = 32000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n_samples = int(round(duration_s * sample_rate))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_samples)


class Phase1MiniMaxWordTimestampsTests(unittest.TestCase):
    def test_build_t2a_payload_supports_word_subtitles_and_pause_tags(self) -> None:
        payload = build_t2a_payload(
            text="今天实测一下<#0.4#>这个开源工具。",
            voice_id="moss_audio_test_id",
            model="speech-2.8-hd",
            subtitle_enable=True,
            subtitle_type="word",
        )
        self.assertEqual(payload["model"], "speech-2.8-hd")
        self.assertEqual(payload["voice_setting"]["voice_id"], "moss_audio_test_id")
        self.assertEqual(payload["subtitle_enable"], True)
        self.assertEqual(payload["subtitle_type"], "word")
        self.assertIn("<#0.4#>", payload["text"])

    def test_normalize_word_timestamps_extracts_ms_entries(self) -> None:
        raw = [
            {"word": "今天", "time_begin": 120, "time_end": 410},
            {"word": "实测", "time_begin": 410, "time_end": 830},
            {"word": "对比", "time_begin": 1200, "time_end": 1650},
        ]
        words = normalize_word_timestamps(raw)
        self.assertEqual(len(words), 3)
        self.assertEqual(words[1], {"word": "实测", "start_ms": 410, "end_ms": 830})

    def test_resolve_voice_id_uses_env_and_fails_fast_with_available_list(self) -> None:
        inventory = [{"voice_id": "moss_audio_real_1"}, {"voice_id": "founder_primary_v1"}]
        with mock.patch.dict(os.environ, {"MINIMAX_VOICE_ID": "moss_audio_real_1"}, clear=False):
            chosen = sn.resolve_voice_id(None, cloned_voices=inventory)
        self.assertEqual(chosen, "moss_audio_real_1")

        with mock.patch.dict(os.environ, {"MINIMAX_VOICE_ID": "nonexistent_voice"}, clear=False):
            with self.assertRaises(RuntimeError) as ctx:
                sn.resolve_voice_id(None, cloned_voices=inventory)
        self.assertIn("moss_audio_real_1", str(ctx.exception))

    def test_run_v1_blocks_without_legacy_debug(self) -> None:
        old_argv = sys.argv
        sys.argv = ["run_v1.py", "projects/unused", "--engine", "fallback"]
        try:
            code = run_v1.main()
        finally:
            sys.argv = old_argv
        self.assertEqual(code, 4)

    def test_m5_stage_narration_refuses_sapi(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(m5_production.M5Blocked) as ctx:
                m5_production.stage_narration(
                    Path(td),
                    {"lines": [{"id": "L1", "narration": "测试"}]},
                    provider="sapi",
                )
        self.assertIn("disabled", str(ctx.exception).lower())


class AudioFirstHyperFramesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.wav = self.root / "voice.wav"
        _write_silent_wav(self.wav, duration_s=12.0)
        self.img1 = self.root / "shot1.png"
        self.img2 = self.root / "shot2.png"
        self.img1.write_bytes(b"\x89PNG\r\n\x1a\n")
        self.img2.write_bytes(b"\x89PNG\r\n\x1a\n")
        self.word_timestamps = {
            "schema": "contentops.word-timestamps/v1",
            "duration_ms": 12000,
            "words": [
                {"word": "今天", "start_ms": 0, "end_ms": 350},
                {"word": "实测", "start_ms": 350, "end_ms": 780},
                {"word": "这套", "start_ms": 780, "end_ms": 1150},
                {"word": "新架构，", "start_ms": 1150, "end_ms": 1800},
                {"word": "重点看", "start_ms": 2200, "end_ms": 2800},
                {"word": "截图", "start_ms": 2800, "end_ms": 3350},
                {"word": "和", "start_ms": 3350, "end_ms": 3550},
                {"word": "对比结果。", "start_ms": 3550, "end_ms": 4600},
            ],
        }

    def test_build_timeline_aligns_keywords_and_chunks_captions_under_14_chars(self) -> None:
        plan = {
            "header": {"kicker": "X超玩 · 1024", "episode_tag": "DEMO"},
            "caption_highlights": ["实测", "截图"],
            "beats": [
                {"id": "b1", "slots": {"tag": "实测", "headline": "实测主画布", "media_path": "shot1.png"}},
                {"id": "b2", "trigger_keyword": "对比", "slots": {"tag": "对比", "headline": "结果对比", "media_path": "shot2.png"}},
            ],
            "pips": [
                {"id": "p1", "trigger_keyword": "截图", "duration_ms": 2600, "label": "实测证据", "caption": "终端输出", "media_path": "shot1.png"},
                {"id": "p2", "trigger_keyword": "对比", "duration_ms": 2600, "label": "结构对比", "caption": "旧 vs 新", "media_path": "shot2.png"},
            ],
        }
        tl = rh.build_timeline(
            account_slug="x-superplay-1024",
            template="tech-demo-pip",
            word_timestamps_doc=self.word_timestamps,
            plan_spec=plan,
            audio_path=self.wav,
        )
        self.assertEqual(tl["schema"], rh.TIMELINE_SCHEMA)
        self.assertEqual(tl["meta"]["palette"]["base"].upper(), "#F4F2ED")
        self.assertEqual(tl["meta"]["palette"]["surface"].upper(), "#FFFFFF")
        self.assertEqual(tl["meta"]["palette"]["ink"].upper(), "#18181B")
        self.assertEqual(tl["pips"][0]["start_ms"], 2800)
        self.assertEqual(tl["pips"][1]["start_ms"], 3550)
        self.assertEqual(tl["beats"][1]["start_ms"], 3550)
        for cue in tl["captions"]:
            self.assertLessEqual(rh._visible_char_len(cue["text"]), 14)
        rh.validate_timeline(tl, base_dir=self.root)

    def test_guardrails_reject_overlong_captions_and_forbidden_effects(self) -> None:
        plan = {
            "beats": [{"id": "b1", "slots": {"tag": "实测", "headline": "标题"}}],
            "captions": [{"start_ms": 0, "end_ms": 2000, "text": "这是一句明显超过十四个中文字符的超长字幕"}],
        }
        tl = rh.build_timeline(
            account_slug="x-superplay-1024",
            template="insight-cards",
            word_timestamps_doc=self.word_timestamps,
            plan_spec=plan,
            audio_path=self.wav,
        )
        with self.assertRaises(rh.HyperFramesRenderError) as ctx:
            rh.validate_timeline(tl, base_dir=self.root)
        self.assertIn("14 Chinese chars", str(ctx.exception))

        # V2 allows modern depth/blur/gradients/shadows while blocking security/blink/remote font hazards
        rh.validate_composition_html("<style>.box { backdrop-filter: blur(8px); box-shadow: 0 12px 30px rgba(0,0,0,0.2); }</style>")
        rh.validate_composition_html("<style>.bg { background: linear-gradient(#111, #222); }</style>")

        for unsafe_snippet in (
            "<style>@import url(https://fonts.example.com/foo.css);</style>",
            "<style>.warn { text-decoration: blink; }</style>",
            "<div onclick=\"javascript:alert(1)\">bad</div>",
        ):
            with self.assertRaises(rh.HyperFramesRenderError):
                rh.validate_composition_html(unsafe_snippet)

    def test_both_locked_templates_hydrate_cleanly(self) -> None:
        self.word_timestamps["words"].append({"word": "结尾。", "start_ms": 7200, "end_ms": 7800})
        for template_name, plan_spec in (
            ("tech-demo-pip", {
                "caption_highlights": ["实测", "截图"],
                "beats": [
                    {"id": "b1", "slots": {"tag": "实测", "headline": "主画布", "media_path": "shot1.png"}},
                    {"id": "b2", "trigger_keyword": "结尾", "slots": {"tag": "收尾", "headline": "结尾总结", "media_path": "shot2.png"}},
                ],
                "pips": [
                    {"id": "p1", "trigger_keyword": "截图", "duration_ms": 3000, "media_path": "shot1.png", "media_fit": "cover"},
                ],
            }),
            ("insight-cards", {
                "caption_highlights": ["实测"],
                "beats": [
                    {"id": "c1", "card_type": "hook_cover", "slots": {"tag": "钩子", "title": "标题", "conflict": "冲突"}},
                    {"id": "c2", "card_type": "metric_zoom", "trigger_keyword": "截图", "slots": {"tag": "指标", "value": "19", "unit": "skills", "label": "白名单收敛"}},
                    {"id": "c3", "card_type": "split_compare", "trigger_keyword": "结尾", "slots": {"tag": "对比", "title": "前后对照", "left_points": ["旧"], "right_points": ["新"]}},
                ],
            }),
        ):
            tl = rh.build_timeline(
                account_slug="x-superplay-1024",
                template=template_name,
                word_timestamps_doc=self.word_timestamps,
                plan_spec=plan_spec,
                audio_path=self.wav,
            )
            rh.validate_timeline(tl, base_dir=self.root)
            work = self.root / f"work-{template_name}"
            index_html = rh.hydrate_composition(tl, work_dir=work, asset_base_dir=self.root)
            self.assertTrue(index_html.is_file())
            self.assertTrue((work / "vendor" / "gsap.min.js").is_file())
            html_txt = index_html.read_text(encoding="utf-8")
            self.assertNotIn("__TIMELINE_JSON__", html_txt)
            self.assertNotIn("__DURATION_S__", html_txt)
            self.assertIn('data-duration="12.000"', html_txt)

    def test_validate_timeline_enforces_3s_hook_and_6s_max_static_gap(self) -> None:
        base_tl = {
            "schema": rh.TIMELINE_SCHEMA,
            "meta": {
                "account_slug": "x-superplay-1024",
                "template": "tech-demo-pip",
                "duration_ms": 14000,
                "palette": rh._load_account_palette("x-superplay-1024"),
            },
            "beats": [
                {"id": "b1", "start_ms": 0, "end_ms": 4000, "slots": {"tag": "痛点", "headline": "前4秒", "media_path": "shot1.png"}},
                {"id": "b2", "start_ms": 4000, "end_ms": 14000, "slots": {"tag": "方案", "headline": "静止10秒", "media_path": "shot2.png"}},
            ],
            "pips": [],
            "captions": [],
        }
        with self.assertRaises(rh.HyperFramesRenderError) as ctx1:
            rh.validate_timeline(base_tl, base_dir=self.root)
        self.assertIn("3000ms", str(ctx1.exception))

        base_tl["captions"] = [{"start_ms": 900, "end_ms": 1800, "text": "实测冲突", "highlight": "实测"}]
        with self.assertRaises(rh.HyperFramesRenderError) as ctx2:
            rh.validate_timeline(base_tl, base_dir=self.root)
        self.assertIn("6000ms", str(ctx2.exception))

    def test_tech_demo_pip_real_image_and_muted_mp4_object_fit(self) -> None:
        mp4 = self.root / "clip.mp4"
        mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom")
        plan = {
            "caption_highlights": ["实测", "截图"],
            "beats": [
                {"id": "b1", "media_fit": "contain", "slots": {"tag": "实测", "headline": "混排素材", "media_path": "shot1.png"}},
                {"id": "b2", "trigger_keyword": "对比", "media_fit": "cover", "slots": {"tag": "录屏", "headline": "静音MP4", "media_path": "clip.mp4"}},
            ],
            "pips": [
                {"id": "p1", "trigger_keyword": "截图", "duration_ms": 2400, "media_path": "shot1.png", "media_fit": "cover"},
                {"id": "p2", "trigger_keyword": "对比", "duration_ms": 3000, "media_path": "clip.mp4", "media_fit": "contain"},
            ],
        }
        tl = rh.build_timeline(
            account_slug="x-superplay-1024",
            template="tech-demo-pip",
            word_timestamps_doc=self.word_timestamps,
            plan_spec=plan,
            audio_path=self.wav,
        )
        tl["captions"].append({"start_ms": 7500, "end_ms": 8500, "text": "收尾确认", "highlight": "确认"})
        rh.validate_timeline(tl, base_dir=self.root)
        work = self.root / "work-mixed-media"
        index_html = rh.hydrate_composition(tl, work_dir=work, asset_base_dir=self.root)
        html_txt = index_html.read_text(encoding="utf-8")
        self.assertIn('"media_fit": "cover"', html_txt)
        self.assertIn('setAttribute("muted", "")', html_txt)
        self.assertIn('setAttribute("data-volume", "0")', html_txt)
        self.assertTrue((work / "assets" / "clip.mp4").is_file())
        self.assertTrue((work / "assets" / "shot1.png").is_file())

    def test_captions_keep_english_tokens_intact(self) -> None:
        words = [
            {"word": c, "start_ms": i * 80, "end_ms": (i + 1) * 80}
            for i, c in enumerate("把视频链路彻底收敛为HyperFrames单一引擎。")
        ]
        cues = rh.build_captions_from_words(words, max_chars=14, highlights=["HyperFrames"])
        texts = [c["text"] for c in cues]
        self.assertTrue(any("HyperFrames" in t for t in texts), texts)
        for t in texts:
            self.assertLessEqual(rh._visible_char_len(t), 14)
        for c in cues:
            self.assertTrue(c.get("words"), f"expected word-level timings in cue: {c}")
            for w in c["words"]:
                self.assertLessEqual(w["start_ms"], w["end_ms"])

    def test_procedural_sfx_assets_and_mix_graph(self) -> None:
        sfx_dir = ROOT / "assets" / "sfx"
        for fname in ("whoosh_soft.wav", "pop_crisp.wav", "tick_mech.wav", "thud_low.wav"):
            p = sfx_dir / fname
            self.assertTrue(p.is_file(), f"missing procedural SFX: {p}")
            with wave.open(str(p), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getframerate(), 48000)
                dur_ms = (wf.getnframes() / wf.getframerate()) * 1000.0
                self.assertGreaterEqual(dur_ms, 80.0)
                self.assertLessEqual(dur_ms, 220.0)

        self.word_timestamps["words"].append({"word": "结尾。", "start_ms": 7200, "end_ms": 7800})
        plan = {
            "caption_highlights": ["实测", "截图"],
            "beats": [
                {"id": "b1", "slots": {"tag": "翻车", "status_tone": "problem", "strike_value": "268", "new_value": "19", "headline": "冲突归零"}},
                {"id": "b2", "trigger_keyword": "对比", "slots": {"tag": "收尾", "headline": "单引擎收敛"}},
            ],
            "pips": [
                {"id": "p1", "trigger_keyword": "截图", "duration_ms": 2400, "media_path": "shot1.png",
                 "focus_zoom": {"scale": 1.35, "focus_x": 0.45, "focus_y": 0.35},
                 "highlight_sweep": {"enabled": True, "top_pct": 38, "height_pct": 18}},
            ],
        }
        tl = rh.build_timeline(
            account_slug="x-superplay-1024",
            template="tech-demo-pip",
            word_timestamps_doc=self.word_timestamps,
            plan_spec=plan,
            audio_path=self.wav,
        )
        events = rh.collect_sfx_events(tl, sfx_dir=sfx_dir)
        kinds = {e["sfx"] for e in events}
        self.assertIn("thud_low", kinds)
        self.assertIn("whoosh_soft", kinds)
        self.assertIn("pop_crisp", kinds)
        self.assertIn("tick_mech", kinds)
        for ev in events:
            self.assertGreaterEqual(ev["gain_db"], -18.0)
            self.assertLessEqual(ev["gain_db"], -15.0)
        extra_inputs, graph = rh._build_audio_mix_graph(sfx_events=events, has_bgm=False, bgm_duck_db=5.0)
        self.assertGreaterEqual(len(extra_inputs), 3)
        self.assertIn("adelay=", graph)
        self.assertIn("alimiter=limit=0.841:level=0[aout]", graph)

        work = self.root / "work-kinetic"
        index_html = rh.hydrate_composition(tl, work_dir=work, asset_base_dir=self.root)
        html_txt = index_html.read_text(encoding="utf-8")
        for marker in ("stage-kenburns", "stage-dof", "grain-canvas", "hf-vignette", "cap-word", "hl-sweep", "strike-path"):
            self.assertIn(marker, html_txt)

    def test_build_captions_deduplicates_multisyllable_numeric_tokens(self) -> None:
        words = [
            {"word": "从", "start_ms": 100, "end_ms": 200},
            {"word": "23.15", "start_ms": 200, "end_ms": 300},
            {"word": "23.15", "start_ms": 300, "end_ms": 400},
            {"word": "23.15", "start_ms": 400, "end_ms": 500},
            {"word": "23.15", "start_ms": 500, "end_ms": 600},
            {"word": "压", "start_ms": 600, "end_ms": 700},
            {"word": "到", "start_ms": 700, "end_ms": 800},
            {"word": "1.73", "start_ms": 800, "end_ms": 950},
            {"word": "1.73", "start_ms": 950, "end_ms": 1100},
            {"word": "。", "start_ms": 1100, "end_ms": 1200},
        ]
        cues = rh.build_captions_from_words(words, duration_ms=1200)
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0]["text"], "从23.15压到1.73")
        num_word = next(w for w in cues[0]["words"] if w["word"] == "23.15")
        self.assertEqual((num_word["start_ms"], num_word["end_ms"]), (200, 600))

    def test_v2_theme_support_no_enum_leak_and_narration_pause_compaction(self) -> None:
        tl = rh.build_timeline(
            account_slug="x-superplay-1024",
            template="tech-demo-pip",
            word_timestamps_doc=self.word_timestamps,
            plan_spec={
                "beats": [
                    {"id": "b1", "beat_index": 1, "total_beats": 2, "slots": {"tag": "hook_card", "headline": "音画错拍实测"}},
                    {"id": "b2", "beat_index": 2, "total_beats": 2, "trigger_keyword": "对比", "slots": {"tag": "tech_demo_pip", "headline": "结论", "media_path": "shot1.png"}},
                ],
            },
            audio_path=self.wav,
            theme="dark-studio",
            total_episode_beats=2,
        )
        self.assertEqual(tl["meta"]["theme"], "dark-studio")
        self.assertEqual(tl["meta"]["palette"]["base"].upper(), "#0E1117")
        self.assertEqual(tl["beats"][0]["slots"]["tag"], "实测")
        self.assertEqual(tl["beats"][1]["slots"]["tag"], "实测")
        self.assertEqual(tl["meta"]["total_beats"], 2)

        self.assertLessEqual(m5_production.SILENCE_SECONDS, 0.06)
        speed, target_cps = m5_production._resolve_tts_speed_and_target("x-superplay-1024")
        self.assertGreaterEqual(speed, 1.15)
        self.assertGreaterEqual(target_cps, 5.0)
        self.assertLessEqual(target_cps, 5.8)

        kept = m5_production._build_compacted_segments(4.0, [(1.0, 2.0)])
        new_dur = sum(e - s for s, e in kept)
        self.assertAlmostEqual(new_dur, 3.12, places=2)
        self.assertAlmostEqual(m5_production._remap_timestamp_seconds(2.5, kept), 1.62, places=2)


if __name__ == "__main__":
    unittest.main()
