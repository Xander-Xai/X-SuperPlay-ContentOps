#!/usr/bin/env python3
"""P1-A regression tests: BaseSceneEngine, compositor, universal QC, word-driven PiP, and 5-card carousel.

Run: python tests/test_p1a_multi_engine_pipeline.py
"""

from __future__ import annotations

import json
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

import m5_production  # noqa: E402
import render_cards as rc  # noqa: E402
import render_hyperframes as rh  # noqa: E402
from contentops.media.scene_engine import (  # noqa: E402
    BeatSpec,
    EngineUnavailableError,
    HyperFramesEngine,
    ManimEngine,
    get_scene_engine,
)
from contentops.media.universal_visual_qc import run_universal_visual_qc  # noqa: E402
from process_utils import hidden_run  # noqa: E402


def _write_tone_wav(path: Path, duration_s: float = 3.0, sr: int = 32000) -> None:
    import math
    import struct

    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(round(duration_s * sr))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            v = int(8000 * math.sin(2.0 * math.pi * 440.0 * i / sr))
            frames.extend(struct.pack("<h", v))
        wf.writeframes(bytes(frames))


class P1ASceneEngineAndCssGuardTests(unittest.TestCase):
    def test_manim_engine_raises_unavailable_error_never_falls_back(self) -> None:
        eng = get_scene_engine("manim")
        self.assertIsInstance(eng, ManimEngine)
        beat = BeatSpec(
            beat_id="b-math",
            start_ms=0,
            end_ms=3000,
            duration_ms=3000,
            beat_type="FORMULA_DERIVATION",
            payload={"latex": "E = mc^2"},
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with mock.patch.object(eng, "probe", return_value={"available": False, "reason": "No module named manim"}):
                with self.assertRaises(EngineUnavailableError):
                    eng.render_beat(beat, {}, work_dir=root / "w", out_path=root / "o.mp4")

    def test_hyperframes_allows_modern_depth_and_blocks_unsafe_tokens(self) -> None:
        for allowed_snippet in (
            "<style>.x { --dof: 8px; filter: blur(var(--dof)); }</style>",
            "<style>.card { box-shadow: 0 20px 40px rgba(0,0,0,0.2); backdrop-filter: blur(12px); }</style>",
            "<style>.bg { background: radial-gradient(circle, #22d3ee, transparent); }</style>",
        ):
            rh.validate_composition_html(allowed_snippet)
        for blocked_snippet in (
            "<style>@import url('https://evil.example.com/font.css');</style>",
            "<style>.flash { animation: blink 1s infinite; }</style>",
            "<a href=\"javascript:void(0)\">x</a>",
        ):
            with self.assertRaises(rh.HyperFramesRenderError):
                rh.validate_composition_html(blocked_snippet)

    def test_word_driven_pip_duration_without_hardcoded_3200_3400(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wav = root / "voice.wav"
            _write_tone_wav(wav, duration_s=8.0)
            shot = root / "demo.png"
            shot.write_bytes(b"\x89PNG\r\n\x1a\n")
            wt = {
                "schema": "contentops.word-timestamps/v1",
                "duration_ms": 8000,
                "words": [
                    {"word": "开场", "start_ms": 0, "end_ms": 400},
                    {"word": "问题", "start_ms": 400, "end_ms": 900},
                    {"word": "看这里", "start_ms": 1100, "end_ms": 1600},
                    {"word": "核心", "start_ms": 1600, "end_ms": 2100},
                    {"word": "代码", "start_ms": 2100, "end_ms": 2650},
                    {"word": "日志", "start_ms": 2650, "end_ms": 3450},
                    {"word": "结束。", "start_ms": 3450, "end_ms": 4200},
                ],
            }
            plan = {
                "beats": [
                    {
                        "id": "b1",
                        "beat_type": "HOOK_FULL",
                        "slots": {"tag": "痛点", "headline": "音画脱节"},
                    },
                    {
                        "id": "b2",
                        "beat_type": "EVIDENCE_STAGE",
                        "trigger_keyword": "看这里",
                        "slots": {
                            "tag": "证据",
                            "headline": "局部放大",
                            "media_path": "demo.png",
                            "focus_zoom": {"trigger_keyword": "代码", "scale": 1.35, "focus_x": 0.4, "focus_y": 0.35},
                            "highlight_box": {"trigger_keyword": "日志", "x_pct": 10, "y_pct": 40, "width_pct": 80, "height_pct": 20},
                        },
                    },
                    {
                        "id": "b3",
                        "beat_type": "CONCEPT_CARD",
                        "trigger_keyword": "结束",
                        "slots": {
                            "tag": "结论",
                            "headline": "两条准则",
                            "points": [
                                {"text": "词级同步", "trigger_keyword": "核心"},
                                {"text": "安全区防遮挡"},
                            ],
                        },
                    },
                ],
                "pips": [
                    {
                        "id": "p-word",
                        "trigger_keyword": "看这里",
                        "end_trigger_keyword": "日志",
                        "label": "WORD_BOUND_PIP",
                        "shape": "circle",
                        "media_path": "demo.png",
                    }
                ],
            }
            tl = rh.build_timeline(
                account_slug="x-superplay-1024",
                template="tech-demo-pip",
                word_timestamps_doc=wt,
                plan_spec=plan,
                audio_path=wav,
            )
            pip0 = tl["pips"][0]
            self.assertEqual(pip0["start_ms"], 1100)
            self.assertEqual(pip0["end_ms"], 3450)  # strictly bound to word span 1100..3450, NOT 3200/3400
            self.assertEqual(pip0["shape"], "circle")
            self.assertEqual(tl["meta"]["safe_zone"]["right_px"], 120)
            self.assertEqual(tl["meta"]["safe_zone"]["subtitle_bottom_px"], 190)
            self.assertEqual(tl["beats"][0]["beat_type"], "HOOK_FULL")
            self.assertEqual(tl["beats"][1]["beat_type"], "EVIDENCE_STAGE")
            self.assertEqual(tl["beats"][2]["beat_type"], "CONCEPT_CARD")
            self.assertGreater(tl["beats"][1]["slots"]["focus_zoom"]["delay_s"], 0.0)


class P1ACompositorAndUniversalQCTests(unittest.TestCase):
    def test_universal_visual_qc_generates_contact_sheet_and_rejects_mock_tts(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as td:
            proj = Path(td)
            (proj / "receipts").mkdir(parents=True)
            (proj / "final").mkdir(parents=True)
            mp4 = proj / "final" / "sample.mp4"
            # Generate 5s video with non-static animated testsrc2 + real audible sine audio via ffmpeg
            proc = hidden_run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-nostdin",
                    "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=30:duration=5",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=5",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(mp4),
                ],
                cwd=str(ROOT),
                timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            (proj / "receipts" / "engine_routing.json").write_text(
                json.dumps({"default_compositor": "hyperframes", "beats": [{"start_ms": 0, "end_ms": 5000, "engine_id": "hyperframes"}]}),
                encoding="utf-8",
            )
            # Case 1: is_mock == True must FAIL
            (proj / "receipts" / "narration.json").write_text(
                json.dumps({"provider": "minimax_native", "engine": "minimax_speech", "is_mock": True, "duration_s": 5.0}),
                encoding="utf-8",
            )
            bad = run_universal_visual_qc(project=proj, slug="sample", video_path=mp4)
            self.assertEqual(bad["state"], "FAIL")
            self.assertIn("narration_minimax_native_real", bad["failures"])

            # Case 2: real minimax_native with is_mock == False must PASS + generate qa_contact_sheet.png
            (proj / "receipts" / "narration.json").write_text(
                json.dumps({"provider": "minimax_native", "engine": "minimax_speech", "is_mock": False, "duration_s": 5.0}),
                encoding="utf-8",
            )
            good = run_universal_visual_qc(project=proj, slug="sample", video_path=mp4)
            self.assertEqual(good["state"], "PASS", good)
            sheet = proj / "receipts" / "qa_contact_sheet.png"
            self.assertTrue(sheet.is_file())
            self.assertEqual(len(good["checks"]["contact_sheet_generated"]["frames"]), 6)


class P1ACarouselFiveTemplatesTests(unittest.TestCase):
    def test_five_core_templates_validate_and_severe_overflow_reports_exact_card(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cards_file = root / "cards.json"
            doc = {
                "schema": "contentops.carousel-cards/v1",
                "account_slug": "x-superplay-1024",
                "skin": "editorial-warm",
                "aspect": "3:4",
                "pages": [
                    {"type": "cover", "title": "五卡封面测试", "subtitle": "设计 Token 统一"},
                    {"type": "compare", "title": "前后对比", "left_tone": "problem", "left_points": ["硬编码 3200ms"], "right_points": ["词级驱动"]},
                    {"type": "flow", "title": "执行流水线", "steps": [{"title": "MiniMax TTS"}, {"title": "EngineRouter"}], "formula": r"E = \frac{1}{N}\sum_{i=1}^{N} x_i"},
                    {"type": "checklist", "title": "避坑清单", "items": [{"pitfall": True, "title": "不要跨边界", "body": "字幕留在安全区上方"}]},
                    {"type": "ending", "quote": "确定性模板一次成型", "interaction_prompt": "欢迎留言实操痛点"},
                ],
            }
            cards_file.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            dry = rc.render_cards_json(cards_json_path=cards_file, out_dir=root / "out", dry_run=True)
            self.assertEqual(dry["status"], "DRY_RUN_VALIDATED")
            self.assertEqual(dry["card_count"], 5)

            # Live Playwright render of the 5 cards + stepped overflow & severe overflow test
            live = rc.render_cards_json(cards_json_path=cards_file, out_dir=root / "out-live")
            self.assertEqual(live["status"], "PASS")
            self.assertEqual(live["card_count"], 5)
            for item in live["cards"]:
                self.assertTrue(Path(item["path"]).is_file())
                self.assertEqual((item["width"], item["height"]), (1080, 1440))

            # Inject severe overflow on card 2 and confirm Exit 4 diagnostic reports exact card & char count
            doc["pages"][1]["left_points"] = ["极其冗长的痛点说明文字重复内容" * 8 for _ in range(8)]
            cards_file.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(rc.CardRenderError) as ctx:
                rc.render_cards_json(cards_json_path=cards_file, out_dir=root / "out-overflow")
            self.assertEqual(ctx.exception.code, "DOM_OVERFLOW_DETECTED")
            self.assertIn("第2张卡", ctx.exception.detail)
            self.assertIn("建议精约" if False else "建议精简", ctx.exception.detail)

    def test_v2_carousel_themes_hydrate_cleanly_without_skin_watermarks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cards_file = root / "cards.json"
            for skin in ("dark-studio", "clean-product", "chalkboard-lab", "pixel-hud"):
                doc = {
                    "schema": "contentops.carousel-cards/v1",
                    "account_slug": "x-superplay-1024",
                    "skin": skin,
                    "aspect": "3:4",
                    "pages": [
                        {"type": "cover", "title": "多主题实测封面", "subtitle": "拒绝单调米白与左边框"},
                        {"type": "compare", "title": "指标对比", "left_points": ["23.15 漂移"], "right_points": ["1.73 收敛"]},
                        {"type": "flow", "title": "三步流水线", "steps": [{"title": "采样"}, {"title": "对齐"}]},
                        {"type": "checklist", "title": "红线自检", "items": [{"pitfall": False, "title": "原子数字防劈裂", "body": "-13.9 LUFS"}]},
                        {"type": "ending", "quote": "高清质感一次交付"},
                    ],
                }
                cards_file.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                dry = rc.render_cards_json(cards_json_path=cards_file, out_dir=root / f"out-{skin}", dry_run=True)
                self.assertEqual(dry["status"], "DRY_RUN_VALIDATED")
                staged_html = (root / f"out-{skin}" / f".staging-{skin}-3x4" / "index.html").read_text(encoding="utf-8")
                self.assertNotIn("border-left: 6px", staged_html)
                self.assertIn("atomic-token", staged_html)


if __name__ == "__main__":
    unittest.main()
