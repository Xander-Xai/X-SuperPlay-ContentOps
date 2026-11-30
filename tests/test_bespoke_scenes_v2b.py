"""V2-B bespoke project-level scene channel, TinyTeX probe, and hero-content protection tests.

Run: python tests/test_bespoke_scenes_v2b.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.media.engine_router import (  # noqa: E402
    EngineRouteError,
    EngineRouter,
    _resolve_manim_tex_bins,
    discover_project_scenes,
)
from contentops.media.scene_engine import (  # noqa: E402
    BeatSpec,
    HyperFramesEngine,
    ManimEngine,
)


def _sample_words() -> dict:
    return {
        "schema": "contentops.word-timestamps/v1",
        "duration_ms": 8000,
        "words": [
            {"word": "公式", "start_ms": 300, "end_ms": 900},
            {"word": "预填充", "start_ms": 1400, "end_ms": 2200},
            {"word": "你", "start_ms": 3000, "end_ms": 3400},
            {"word": "好", "start_ms": 3600, "end_ms": 4000},
        ],
    }


class BespokeScenesV2BTests(unittest.TestCase):
    def test_discover_and_resolve_bespoke_scenes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            (proj / "scenes" / "hf_demo").mkdir(parents=True)
            (proj / "scenes" / "hf_demo" / "index.html").write_text(
                "<!doctype html><html><body>demo</body></html>", encoding="utf-8"
            )
            (proj / "scenes" / "manim_demo.py").write_text(
                "from manim_scenes import TokenizedScene\n"
                "class DemoScene(TokenizedScene):\n"
                "    pass\n",
                encoding="utf-8",
            )

            discovered = discover_project_scenes(proj)
            self.assertIn("hf_demo", discovered)
            self.assertIn("manim_demo", discovered)
            self.assertNotIn("demo", discovered)  # ambiguous short alias is omitted cleanly

    def test_discover_unique_and_ambiguous_aliases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            (proj / "scenes" / "hf_kv").mkdir(parents=True)
            (proj / "scenes" / "hf_kv" / "index.html").write_text("<html></html>", encoding="utf-8")
            (proj / "scenes" / "manim_qkv.py").write_text(
                "from manim_scenes import TokenizedScene\n"
                "class QKVScene(TokenizedScene):\n"
                "    pass\n",
                encoding="utf-8",
            )
            discovered = discover_project_scenes(proj)
            self.assertEqual(discovered["kv"]["registry_key"], "hf_kv")
            self.assertEqual(discovered["qkv"]["registry_key"], "manim_qkv")
            self.assertEqual(discovered["manim_qkv"]["default_scene_class"], "QKVScene")

            router = EngineRouter(root=ROOT)
            hf_info = router.resolve_bespoke_scene(
                proj, "hf_kv", account_or_dna="x-superplay-future-intelligence", beat_type="ui_callout"
            )
            self.assertEqual(hf_info["engine_id"], "hyperframes")

            manim_info = router.resolve_bespoke_scene(
                proj, "manim_qkv", account_or_dna="x-superplay-future-intelligence", beat_type="formula_derivation"
            )
            self.assertEqual(manim_info["engine_id"], "manim")

            with self.assertRaises(EngineRouteError) as ctx_path:
                router.resolve_bespoke_scene(proj, "../hf_kv")
            self.assertEqual(ctx_path.exception.code, "BESPOKE_SCENE_PATH")

            with self.assertRaises(EngineRouteError) as ctx_conflict:
                router.resolve_bespoke_scene(
                    proj, "manim_qkv", account_or_dna="x-superplay-future-intelligence", beat_type="ui_callout"
                )
            self.assertEqual(ctx_conflict.exception.code, "BESPOKE_POLICY_CONFLICT")

    def test_resolve_manim_tex_bins_prefers_tinytex(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_root = Path(tmp)
            bin_dir = fake_root / ".runtime" / "tinytex" / "bin" / "windows"
            bin_dir.mkdir(parents=True)
            for tool in ("latex", "xelatex", "dvisvgm"):
                (bin_dir / (f"{tool}.exe" if os.name == "nt" else tool)).write_bytes(b"")
            info = _resolve_manim_tex_bins(
                fake_root,
                {"tex_bin_candidates": [".runtime/tinytex/bin/windows"]},
            )
            self.assertTrue(info["mathtex_latex_available"])
            self.assertEqual(info["source"], "tinytex:.runtime/tinytex/bin/windows")

    def test_hyperframes_bespoke_hydration_and_hero_data_not_overridden(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            scene_dir = proj / "scenes" / "hf_custom"
            scene_dir.mkdir(parents=True)
            (scene_dir / "index.html").write_text(
                '<!doctype html><html><body><div id="root" data-duration="__DURATION_S__"></div>'
                '<script id="timeline-data" type="application/json">__TIMELINE_JSON__</script></body></html>',
                encoding="utf-8",
            )
            tokens = json.loads((ROOT / "config" / "design_tokens.json").read_text(encoding="utf-8"))
            engine = HyperFramesEngine()

            # 1) Bespoke custom_scene hydrates project scene + word_timestamps.json
            work_bespoke = proj / "work" / "hf_b3"
            beat_bespoke = BeatSpec(
                beat_id="b3",
                start_ms=0,
                end_ms=6000,
                duration_ms=6000,
                beat_type="ui_callout",
                payload={"headline": "状态机", "custom_scene": "hf_custom"},
            )
            res_b = engine.render_beat(
                beat_bespoke,
                tokens,
                work_dir=work_bespoke,
                out_path=proj / "out" / "b3.mp4",
                context={
                    "project": proj,
                    "account_slug": "x-superplay-future-intelligence",
                    "theme": "chalkboard-lab",
                    "word_timestamps_doc": _sample_words(),
                    "skip_render": True,
                },
            )
            self.assertEqual(res_b.metadata["custom_scene"], "hf_custom")
            self.assertTrue((work_bespoke / "word_timestamps.json").is_file())
            tl_b = json.loads((work_bespoke / "timeline.json").read_text(encoding="utf-8"))
            self.assertEqual(tl_b["meta"]["custom_scene"], "hf_custom")

            # 2) Hero data beat (counter_to + points) must NOT be overridden by motion-pack
            work_hero = proj / "work" / "hf_b4"
            beat_hero = BeatSpec(
                beat_id="b4",
                start_ms=0,
                end_ms=5000,
                duration_ms=5000,
                beat_type="insight_cards",
                payload={"headline": "权衡", "counter_to": 500, "points": [{"text": "Prefill"}]},
            )
            res_h = engine.render_beat(
                beat_hero,
                tokens,
                work_dir=work_hero,
                out_path=proj / "out" / "b4.mp4",
                context={
                    "project": proj,
                    "account_slug": "x-superplay-future-intelligence",
                    "theme": "chalkboard-lab",
                    "template_pack": "xsp-fi-two-column",
                    "word_timestamps_doc": _sample_words(),
                    "skip_render": True,
                },
            )
            self.assertEqual(res_h.metadata["template"], "tech-demo-pip")
            self.assertNotIn("template_pack", res_h.metadata)

    def test_manim_bespoke_spec_allows_long_beat_without_sub_beats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            (proj / "scenes").mkdir(parents=True)
            (proj / "scenes" / "manim_qkv.py").write_text(
                "from manim_scenes import TokenizedScene\n"
                "class KVCacheScene(TokenizedScene):\n"
                "    pass\n",
                encoding="utf-8",
            )
            tokens = json.loads((ROOT / "config" / "design_tokens.json").read_text(encoding="utf-8"))
            engine = ManimEngine()
            work_dir = proj / "work" / "manim_b2"
            beat = BeatSpec(
                beat_id="b2",
                start_ms=0,
                end_ms=12000,
                duration_ms=12000,
                beat_type="formula_derivation",
                payload={"title": "KV Cache", "custom_scene": "manim_qkv"},
            )
            res = engine.render_beat(
                beat,
                tokens,
                work_dir=work_dir,
                out_path=proj / "out" / "b2.mp4",
                context={
                    "project": proj,
                    "account_slug": "x-superplay-future-intelligence",
                    "theme": "chalkboard-lab",
                    "word_timestamps_doc": _sample_words(),
                    "skip_render": True,
                },
            )
            self.assertEqual(res.target_duration_ms, 12000)
            spec = json.loads((work_dir / "b2.manim.json").read_text(encoding="utf-8"))
            self.assertEqual(spec["custom_scene"], "manim_qkv")
            self.assertEqual(spec["scene_class"], "KVCacheScene")
            self.assertTrue(len(spec.get("word_timestamps") or []) >= 4)


if __name__ == "__main__":
    unittest.main()
