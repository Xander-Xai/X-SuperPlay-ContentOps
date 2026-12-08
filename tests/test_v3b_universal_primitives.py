#!/usr/bin/env python3
"""Tests for V3-B: MovingCameraScene + 4 data-driven universal primitives + 2 craft skills.

Run: python tests/test_v3b_universal_primitives.py
"""
from __future__ import annotations

import json
import math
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
import skill_route as sr  # noqa: E402
from contentops.media.engine_router import EngineRouter  # noqa: E402
from contentops.media.scene_engine import BeatSpec, ManimEngine, get_scene_engine  # noqa: E402


def _write_tone_wav(path: Path, *, duration_s: float = 6.0, sr: int = 32000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(round(duration_s * sr))
    frames = bytearray()
    for i in range(n):
        val = int(round(0.15 * math.sin(2.0 * math.pi * 220.0 * i / sr) * 32767.0))
        frames.extend(struct.pack("<h", val))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))
    return path


def _sample_words() -> dict:
    return {
        "schema": "contentops.word-timestamps/v1",
        "duration_ms": 6000,
        "words": [
            {"word": "第一轮", "start_ms": 200, "end_ms": 700},
            {"word": "正常", "start_ms": 700, "end_ms": 1100},
            {"word": "报错", "start_ms": 1300, "end_ms": 1800},
            {"word": "塞进", "start_ms": 2000, "end_ms": 2500},
            {"word": "槽位", "start_ms": 2600, "end_ms": 3100},
            {"word": "直接", "start_ms": 3300, "end_ms": 3800},
            {"word": "溢出", "start_ms": 3900, "end_ms": 4500},
            {"word": "账单", "start_ms": 4600, "end_ms": 5200},
            {"word": "飙升", "start_ms": 5200, "end_ms": 5800},
        ],
    }


class V3BEngineRoutingAndSkillsTests(unittest.TestCase):
    def test_engine_registry_and_accounts_route_all_four_primitives(self) -> None:
        router = EngineRouter(root=ROOT)
        self.assertEqual(router.resolve_engine("x-superplay-future-intelligence", beat_type="cycle_graph")["engine_id"], "manim")
        self.assertEqual(router.resolve_engine("x-superplay-future-intelligence", beat_type="formula_derivation")["engine_id"], "manim")
        self.assertEqual(router.resolve_engine("x-superplay-future-intelligence", beat_type="slot_matrix")["engine_id"], "hyperframes")
        self.assertEqual(router.resolve_engine("x-superplay-1024", beat_type="live_workflow")["engine_id"], "hyperframes")
        self.assertEqual(router.resolve_engine("x-superplay-1024", beat_type="slot_matrix")["engine_id"], "hyperframes")
        self.assertEqual(router.resolve_engine("x-superplay-1024", beat_type="cycle_graph")["engine_id"], "manim")

    def test_m5_effective_visual_template_preserves_new_primitives(self) -> None:
        self.assertEqual(
            m5_production._effective_visual_template({"slot_matrix": {"items": []}}, beat_type="slot_matrix"),
            "SLOT_MATRIX",
        )
        self.assertEqual(
            m5_production._effective_visual_template({"live_workflow": {"hud": {}}}, beat_type="live_workflow"),
            "LIVE_WORKFLOW",
        )

    def test_craft_skills_exist_and_are_cataloged(self) -> None:
        skills, _ = sr.catalog()
        names = {item["name"] for item in skills}
        for req in ("mechanism-choreographer", "visual-craft-director"):
            self.assertIn(req, names)
            skill_md = ROOT / "skills" / req / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"missing {skill_md}")
            text = skill_md.read_text(encoding="utf-8")
            self.assertGreater(len(text), 400)


class V3BHyperFramesPrimitivesTests(unittest.TestCase):
    def test_slot_matrix_and_live_workflow_timeline_and_hydration(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "ep"
            (proj / "assets").mkdir(parents=True)
            nar_wav = _write_tone_wav(proj / "assets" / "narration.wav", duration_s=6.0)
            shot_png = proj / "assets" / "ui.png"
            Image.new("RGB", (1280, 720), color=(24, 33, 52)).save(shot_png)
            wt_doc = _sample_words()

            beats = [
                {
                    "id": "b-sm",
                    "beat_type": "SLOT_MATRIX",
                    "slots": {
                        "tag": "上下文膨胀",
                        "headline": "每轮报错都被塞进 Context Window",
                        "slot_matrix": {
                            "left_title": "Agent 循环输出",
                            "right_title": "Context Window 槽位",
                            "phases": [
                                {"name": "1. 正常调用", "desc": "写入初始提示词", "trigger_keyword": "正常"},
                                {"name": "2. 报错回灌", "desc": "异常栈不断占满上下文", "tone": "problem", "trigger_keyword": "报错"},
                            ],
                            "items": [
                                {
                                    "left_label": "Prompt",
                                    "left_sub": "init",
                                    "slot_id": "S0",
                                    "blocks": [{"text": "System", "tone": "accent2"}],
                                    "badge": "已写入",
                                    "tone": "accent2",
                                    "trigger_keyword": "第一轮",
                                },
                                {
                                    "left_label": "Err #1",
                                    "left_sub": "+6.2K",
                                    "slot_id": "S1",
                                    "blocks": [{"text": "Trace #1", "tone": "problem"}],
                                    "badge": "追加",
                                    "tone": "problem",
                                    "trigger_keyword": "报错",
                                },
                                {
                                    "left_label": "Err #2",
                                    "left_sub": "+18K",
                                    "slot_id": "S2",
                                    "blocks": [{"text": "Trace #2", "tone": "problem"}],
                                    "badge": "告警",
                                    "tone": "problem",
                                    "trigger_keyword": "槽位",
                                },
                            ],
                            "overflow_alert": {"label": "CONTEXT OVERFLOW", "code": "128K FULL", "trigger_keyword": "溢出"},
                            "counter_from": 4000,
                            "counter_to": 128000,
                            "counter_unit": "Tokens",
                            "counter_tone": "problem",
                            "counter_trigger_keyword": "账单",
                            "metric_caption": "上下文窗口占满",
                            "metric_sub": "Token 账单失控",
                        },
                    },
                },
                {
                    "id": "b-lw",
                    "beat_type": "LIVE_WORKFLOW",
                    "trigger_keyword": "账单",
                    "slots": {
                        "tag": "实操验证",
                        "headline": "限制最大步数与幂等哈希拦截",
                        "live_workflow": {
                            "viewport_title": "Agent Guardrail",
                            "hud": {"label": "MAX_STEPS = 5"},
                            "pages": [
                                {"title": "Trace", "media_path": "assets/ui.png", "trigger_keyword": "账单"},
                            ],
                            "cursor_steps": [
                                {"x_pct": 42, "y_pct": 48, "width_pct": 50, "height_pct": 24, "zoom": 1.25, "trigger_keyword": "账单"},
                            ],
                            "terminal_lines": [
                                {"prompt": "$ ", "text": "agent run --max-steps 5", "tone": "cmd", "trigger_keyword": "账单"},
                                {"prompt": "> ", "text": "ABORTED: duplicate tool hash", "tone": "err", "trigger_keyword": "飙升"},
                            ],
                        },
                    },
                },
            ]

            tl = rh.build_timeline(
                account_slug="x-superplay-1024",
                template="tech-demo-pip",
                word_timestamps_doc=wt_doc,
                plan_spec={"episode_tag": "AGENT LOOP", "beats": beats, "pips": []},
                audio_path=nar_wav,
                theme="obsidian-studio",
                asset_base_dir=proj,
            )
            self.assertEqual(tl["beats"][0]["beat_type"], "SLOT_MATRIX")
            self.assertEqual(tl["beats"][1]["beat_type"], "LIVE_WORKFLOW")
            sm_items = tl["beats"][0]["slots"]["slot_matrix"]["items"]
            self.assertTrue(sm_items[0]["icon_svg"].startswith("<svg"))
            self.assertEqual(sm_items[1]["reveal_at_ms"], 1300)
            self.assertEqual(tl["beats"][0]["slots"]["slot_matrix"]["overflow_alert"]["at_ms"], 3900)
            self.assertEqual(tl["beats"][1]["slots"]["live_workflow"]["cursor_steps"][0]["at_ms"], 4600)
            rh.validate_timeline(tl, base_dir=proj)

            comp_dir = proj / "comp"
            rh.hydrate_composition(tl, work_dir=comp_dir, asset_base_dir=proj)
            html = (comp_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("sm-board", html)
            self.assertIn("lw-viewport-card", html)
            self.assertTrue((comp_dir / "assets" / "ui.png").is_file())


class V3BManimMovingCameraPrimitivesTests(unittest.TestCase):
    def test_manim_cycle_graph_and_formula_focus_real_render_when_available(self) -> None:
        manim_src = (ROOT / "scripts" / "manim_scenes.py").read_text(encoding="utf-8")
        self.assertIn("class TokenizedScene(MovingCameraScene)", manim_src)
        for sym in ("def camera_focus_on", "def camera_pan_to", "def camera_reset", "class CycleGraphScene", "class FormulaFocusScene"):
            self.assertIn(sym, manim_src)

        eng = get_scene_engine("manim")
        self.assertIsInstance(eng, ManimEngine)
        probe = eng.probe()
        if not probe.get("available"):
            self.skipTest(f"isolated .venv-manim unavailable: {probe.get('reason')}")

        dt = json.loads((ROOT / "config" / "design_tokens.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as td:
            proj = Path(td)
            beat_cycle = BeatSpec(
                beat_id="b-cycle",
                start_ms=0,
                end_ms=4500,
                duration_ms=4500,
                beat_type="cycle_graph",
                payload={
                    "tag": "REACT LOOP",
                    "headline": "ReAct 死循环闭环",
                    "nodes": [
                        {"id": "think", "label": "Think 推理", "icon": "brain", "tone": "accent2"},
                        {"id": "call", "label": "Call Tool", "icon": "terminal", "tone": "accent"},
                        {"id": "observe", "label": "Observe 观测", "icon": "search", "tone": "accent2"},
                        {"id": "error", "label": "Error 报错", "icon": "alert-triangle", "tone": "problem"},
                    ],
                    "edges": [
                        {"from": "think", "to": "call", "kind": "forward"},
                        {"from": "call", "to": "observe", "kind": "forward"},
                        {"from": "observe", "to": "error", "kind": "forward", "tone": "problem"},
                        {"from": "error", "to": "think", "kind": "feedback", "label": "Retry", "tone": "problem"},
                    ],
                    "events": [
                        {"at_ms": 900, "edge": "think->call", "node": "call", "status": "active"},
                        {"at_ms": 2000, "edge": "error->think", "node": "error", "status": "overflow_red", "camera": "focus", "callout": "死循环回边"},
                    ],
                    "sub_beats": [
                        {"id": "sb-1", "at_ms": 900, "action": "trace", "target_index": 0},
                        {"id": "sb-2", "at_ms": 2400, "action": "focus", "target_index": 1},
                    ],
                },
            )
            out_cycle = proj / "assets" / "generated" / "manim" / "b-cycle.mp4"
            clip_cycle = eng.render_beat(
                beat_cycle,
                dt,
                work_dir=proj / "work" / "manim" / "b-cycle",
                out_path=out_cycle,
                context={"project": proj, "account_slug": "x-superplay-future-intelligence", "theme": "slate-editorial", "purpose": "test"},
            )
            self.assertTrue(clip_cycle.clip_path.is_file())
            self.assertEqual((clip_cycle.width, clip_cycle.height), (1080, 1920))
            self.assertLessEqual(abs(clip_cycle.drift_ms), 35)


if __name__ == "__main__":
    unittest.main(verbosity=2)
