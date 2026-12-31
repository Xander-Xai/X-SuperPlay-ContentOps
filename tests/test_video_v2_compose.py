"""Offline tests for the HyperFrames + Remotion master render chain v2 (ticket W2).

Every test is pure offline: no network, no paid API, no real TTS/ASR/render
runner. All runners are injected fakes. The real subscription smoke is NOT
part of this suite (it lives in the ticket's manual smoke stage).

Run: python tests/test_video_v2_compose.py
"""

from __future__ import annotations

import inspect
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
for _item in (ROOT / "src", ROOT / "scripts"):
    if str(_item) not in sys.path:
        sys.path.insert(0, str(_item))

from contentops.media import caption_track as ct  # noqa: E402
from contentops.media import hf_scene_templates as tpl  # noqa: E402
from contentops.media import hyperframes_render as hr  # noqa: E402
from contentops.workflow import video_v2_compose as vc  # noqa: E402

FAKE_MP4 = b"fake-mp4-v2-payload-" + b"y" * 20000  # > MIN_CANDIDATE_BYTES


def _probe_json(*, width=1080, height=1920, duration="12.0", fps="30/1",
                codec="h264", pix_fmt="yuv420p"):
    return json.dumps({
        "streams": [{"codec_type": "video", "codec_name": codec,
                     "pix_fmt": pix_fmt, "width": width, "height": height,
                     "avg_frame_rate": fps},
                    {"codec_type": "audio", "codec_name": "aac"}],
        "format": {"duration": duration},
    })


# ---------------------------------------------------------------------------
# caption_track.build_caption_track
# ---------------------------------------------------------------------------

def _word(text, start, end):
    return {"id": f"w{start}", "start": start, "end": end, "speaker": "", "text": text}


class CaptionTrackTests(unittest.TestCase):
    def test_empty_input_returns_no_cues(self):
        out = ct.build_caption_track([])
        self.assertEqual(out["cues"], [])
        self.assertEqual(out["cue_count"], 0)
        self.assertEqual(out["schema"], "contentops.caption-track/v1")
        self.assertEqual(out["render"]["owner"], "hyperframes-captions-track")

    def test_schema_clock_and_layout_fields(self):
        out = ct.build_caption_track([_word("测试", 0.5, 0.9)])
        self.assertEqual(out["clock"], {"source": "minimax-asr-1.0",
                                        "time_unit": "second"})
        self.assertEqual(out["layout"], {"bottom_px": 680, "font_size_px": 76})
        cue = out["cues"][0]
        self.assertEqual(cue["id"], "cue-001")
        self.assertEqual(list(cue["tokens"][0].keys()), ["text", "from", "to"])

    def test_punctuation_merges_into_text_not_timed_item(self):
        words = [_word("画面", 0.2, 0.6), _word("。", 0.6, 0.65),
                 _word("继续", 0.7, 1.1), _word("！", 1.1, 1.15)]
        out = ct.build_caption_track(words)
        self.assertEqual(out["cue_count"], 2)
        self.assertEqual(out["cues"][0]["text"], "画面。")
        self.assertEqual(out["cues"][1]["text"], "继续！")
        # punctuation tokens never appear as timing items
        for cue in out["cues"]:
            for tok in cue["tokens"]:
                self.assertTrue(tok["text"] not in ("。", "！"))

    def test_dangling_leading_punctuation_dropped(self):
        out = ct.build_caption_track([_word("。", 0.0, 0.1), _word("好", 0.2, 0.6)])
        self.assertEqual(out["cue_count"], 1)
        self.assertEqual(out["cues"][0]["text"], "好")

    def test_gap_break_splits_cues(self):
        words = [_word("上半句", 0.2, 0.8), _word("下半句", 1.05, 1.5)]
        out = ct.build_caption_track(words, gap_break_s=0.15)
        self.assertEqual(out["cue_count"], 2)
        # a smaller gap stays one group
        words2 = [_word("上半句", 0.2, 0.8), _word("下半句", 0.9, 1.3)]
        out2 = ct.build_caption_track(words2, gap_break_s=0.15)
        self.assertEqual(out2["cue_count"], 1)

    def test_max_chars_per_line_split(self):
        tokens = [_word(f"字{i}", 0.2 + i * 0.1, 0.25 + i * 0.1) for i in range(10)]
        out = ct.build_caption_track(tokens, max_chars_per_line=14)
        for cue in out["cues"]:
            self.assertLessEqual(len(cue["text"]), 14)
        self.assertGreater(out["cue_count"], 1)

    def test_first_cue_not_glued_to_zero(self):
        out = ct.build_caption_track([_word("开头", 0.0, 0.4)])
        self.assertGreaterEqual(out["cues"][0]["start"], 0.05)

    def test_adjacent_cues_strictly_non_overlapping(self):
        words = ([_word("第一句内容", 0.05, 0.55), _word("第二句内容", 0.75, 1.2),
                  _word("第三句很长很长很长需要切分", 1.35, 2.6),
                  _word("第四句", 3.4, 3.9)])
        out = ct.build_caption_track(words)
        cues = out["cues"]
        self.assertGreaterEqual(len(cues), 3)
        for prev, nxt in zip(cues, cues[1:]):
            self.assertGreaterEqual(nxt["start"], prev["end"])
            self.assertGreaterEqual(prev["end"], prev["start"] + 0.05)
        self.assertLessEqual(cues[-1]["end"], 4.5)


# ---------------------------------------------------------------------------
# plan_scenes
# ---------------------------------------------------------------------------

def _line(lid, narration, caption, asset_id=None, visual_type=None):
    row = {"id": lid, "narration": narration, "caption": caption}
    if asset_id is not None:
        row["asset_id"] = asset_id
    if visual_type is not None:
        row["visual_type"] = visual_type
    return row


def _video_asset():
    return {"kind": "video", "path": "assets/demo.mp4"}


class PlanScenesTests(unittest.TestCase):
    def test_last_scene_end_equals_total(self):
        lines = [_line("l1", "一", "a"), _line("l2", "二", "b"), _line("l3", "三", "c")]
        plan = vc.plan_scenes(lines, line_slots_s=[3.33, 4.17, 2.5],
                              assets_by_id={}, total_duration_s=10.0)
        scenes = plan["scenes"]
        self.assertEqual(scenes[-1]["end_s"], 10.0)
        self.assertEqual(scenes[0]["start_s"], 0.0)
        self.assertEqual(scenes[0]["end_s"], round(3.33, 3))

    def test_slots_length_mismatch_raises(self):
        lines = [_line("l1", "一", "a"), _line("l2", "二", "b")]
        with self.assertRaises(ValueError):
            vc.plan_scenes(lines, line_slots_s=[1.0], assets_by_id={},
                           total_duration_s=2.0)

    def test_non_positive_or_small_slot_raises(self):
        lines = [_line("l1", "一", "a"), _line("l2", "二", "b")]
        with self.assertRaises(ValueError):
            vc.plan_scenes(lines, line_slots_s=[0.3, 1.0], assets_by_id={},
                           total_duration_s=1.3)
        with self.assertRaises(ValueError):
            vc.plan_scenes(lines, line_slots_s=[0.5, -1.0], assets_by_id={},
                           total_duration_s=1.5)

    def test_scene_times_within_total(self):
        lines = [_line("l1", "一", "a"), _line("l2", "二", "b"), _line("l3", "三", "c")]
        plan = vc.plan_scenes(lines, line_slots_s=[1.2, 2.4, 0.9],
                              assets_by_id={}, total_duration_s=4.5)
        for scene in plan["scenes"]:
            self.assertGreaterEqual(scene["start_s"], 0.0)
            self.assertLessEqual(scene["end_s"], 4.5)
            self.assertGreater(scene["duration_s"], 0.0)

    def test_visual_type_rules_media_vs_title(self):
        lines = [
            _line("l1", "一句", "a", asset_id="v1"),
            _line("l2", "二句", "b"),
            _line("l3", "三句", "c", asset_id="v1", visual_type="title_card"),
        ]
        assets = {"v1": _video_asset()}
        plan = vc.plan_scenes(lines, line_slots_s=[1.0, 1.0, 1.0],
                              assets_by_id=assets, total_duration_s=3.0)
        kinds = [s["visual_type"] for s in plan["scenes"]]
        self.assertEqual(kinds, ["media", "title_card", "title_card"])
        # every media scene carries a dynamic overlay
        for scene in plan["scenes"]:
            if scene["visual_type"] == "media":
                self.assertIn("label", scene["overlay_props"])

    def test_media_without_asset_falls_back_to_title(self):
        lines = [_line("l1", "一句", "a", asset_id="missing")]
        plan = vc.plan_scenes(lines, line_slots_s=[1.0], assets_by_id={},
                              total_duration_s=1.0)
        self.assertEqual(plan["scenes"][0]["visual_type"], "title_card")

    def test_explicit_visual_type_wins_over_asset(self):
        lines = [_line("l1", "一句", "a", asset_id="v1", visual_type="annotation")]
        assets = {"v1": _video_asset()}
        plan = vc.plan_scenes(lines, line_slots_s=[1.0], assets_by_id=assets,
                              total_duration_s=1.0)
        self.assertEqual(plan["scenes"][0]["visual_type"], "annotation")

    def test_adjacent_scenes_do_not_repeat_identical_pattern(self):
        lines = [_line(f"l{i}", f"第{i}句", f"c{i}") for i in range(1, 5)]
        plan = vc.plan_scenes(lines, line_slots_s=[1.0, 1.0, 1.0, 1.0],
                              assets_by_id={}, total_duration_s=4.0,
                              transition_style="alternate")
        modes = [s.get("entry_mode") or s["visual_type"] for s in plan["scenes"]]
        # at least two distinct patterns appear across the plan
        self.assertGreaterEqual(len(set(modes)), 2)


# ---------------------------------------------------------------------------
# hf_scene_templates
# ---------------------------------------------------------------------------

class TemplatesTests(unittest.TestCase):
    def test_title_card_html_is_root_clip_with_timing(self):
        html, js = tpl.title_card({"kicker": "开场", "headline": "主标题",
                                   "subline": "副标题"},
                                  scene_id="s1", start_s=2.0, duration_s=3.0)
        self.assertIn('class="clip"', html)
        self.assertIn('id="s1"', html)
        self.assertIn('data-start="2.0"', html)
        self.assertIn('data-duration="3.0"', html)
        self.assertIn('data-track-index="20"', html)

    def test_title_card_escapes_html(self):
        evil = "<script>alert(1)</script>"
        html, _ = tpl.title_card({"headline": evil}, scene_id="s1",
                                 start_s=0.0, duration_s=3.0)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_template_ids_are_unique_across_calls(self):
        html1, _ = tpl.title_card({}, scene_id="a", start_s=0.0, duration_s=3.0)
        html2, _ = tpl.title_card({}, scene_id="b", start_s=4.0, duration_s=3.0)
        self.assertNotEqual(html1, html2)
        self.assertIn('id="a"', html1)
        self.assertNotIn('id="a"', html2)

    def test_js_lines_are_tl_statements_with_absolute_seconds(self):
        html, js = tpl.title_card({"headline": "标题"}, scene_id="s1",
                                  start_s=2.0, duration_s=3.0)
        self.assertGreater(len(js), 0)
        joined = "\n".join(js)
        self.assertNotIn("gsap.timeline", joined)
        self.assertNotIn("__timelines", joined)
        for line in js:
            self.assertTrue(line.startswith("tl."))
            self.assertTrue(line.rstrip().endswith(";"))

    def test_js_lines_deterministic_and_whitelisted(self):
        html, js = tpl.title_card({"headline": "标题"}, scene_id="s1",
                                  start_s=0.0, duration_s=5.0)
        html2, js2 = tpl.annotation_card({"title": "对比", "left_label": "A",
                                          "right_label": "B", "note": "注"},
                                         scene_id="s2", start_s=5.0,
                                         duration_s=5.0)
        joined = "\n".join(js + js2)
        for banned in ("Date.now", "Math.random", "requestAnimationFrame",
                       "setTimeout", "repeat:-1", "repeat: -1"):
            self.assertNotIn(banned, joined)
        # tween property whitelist: never width/height/top/left
        for banned_prop in ("width:", "height:", "top:", "left:",
                            "width :", "height :", "top :", "left :"):
            self.assertNotIn(banned_prop, joined)
        # two distinct entry modes: vertical (y) for title, horizontal (x) for annotation
        self.assertIn("y:", "\n".join(js))
        self.assertIn("x:", "\n".join(js2))

    def test_short_duration_clamps_tweens_inside_scene(self):
        html, js = tpl.title_card({"headline": "标题"}, scene_id="s1",
                                  start_s=10.0, duration_s=0.9)
        budget = 10.0 + 0.9 - 0.05
        import re
        for line in js:
            nums = [float(x) for x in re.findall(r"(?<![a-zA-Z_])\d+\.\d+", line)]
            # the trailing absolute offset is the last bare number in the call
            self.assertTrue(nums, line)
        # every fromTo duration must fit: duration+offset <= budget
        from_re = re.compile(r"tl\.fromTo\([^,]+, \{[^}]+\}, \{[^}]*duration:([\d.]+)[^}]*\}, ([\d.]+)\)")
        for match in from_re.finditer("\n".join(js)):
            duration, offset = float(match.group(1)), float(match.group(2))
            self.assertLessEqual(offset + duration, budget + 1e-9)

    def test_annotation_card_structure(self):
        html, js = tpl.annotation_card({"title": "对比", "left_label": "方案 A",
                                        "right_label": "方案 B", "note": "结论"},
                                       scene_id="s3", start_s=4.0, duration_s=4.0)
        self.assertIn('class="clip"', html)
        self.assertIn('data-start="4.0"', html)
        self.assertIn('data-duration="4.0"', html)
        self.assertIn('id="s3"', html)
        joined = "\n".join(js)
        # second card delayed by 0.4s (mode 2 stagger)
        self.assertIn("4.4", joined)

    def test_callout_overlay_is_root_clip(self):
        html, js = tpl.callout_overlay({"label": "关键标签"}, scene_id="m1",
                                       start_s=1.0, duration_s=2.0)
        self.assertIn('class="clip"', html)
        self.assertIn('id="overlay-m1"', html)
        self.assertIn('data-track-index="15"', html)
        self.assertIn("pointer-events:none", html)
        self.assertIn('data-start="1.0"', html)
        self.assertIn('data-duration="2.0"', html)


# ---------------------------------------------------------------------------
# build_composition
# ---------------------------------------------------------------------------

_VENDOR_GSAP = sorted((ROOT / "extensions" / "hyperframes-composer" /
                      "node_modules" / "hyperframes" / "dist" / "vendor" / "npm").glob(
    "gsap@*/dist/gsap.min.js"))
VENDOR_GSAP = _VENDOR_GSAP[-1] if _VENDOR_GSAP else None
_NEEDS_VENDOR_GSAP = unittest.skipUnless(
    VENDOR_GSAP is not None,
    "pinned hyperframes vendor gsap not installed "
    "(extensions/hyperframes-composer/node_modules is gitignored)")


@_NEEDS_VENDOR_GSAP
class BuildCompositionTests(unittest.TestCase):
    def _make_media(self, tmp: Path):
        media = tmp / "media-src"
        media.mkdir(parents=True, exist_ok=True)
        video = media / "shot.mp4"
        video.write_bytes(b"fake-video-bytes")
        image = media / "still.png"
        image.write_bytes(b"fake-image-bytes")
        return video, image

    def _plan(self, *, video=True):
        scenes = []
        assets = {}
        if video:
            assets["v1"] = {"kind": "video", "path": "assets/shot.mp4"}
        rows = [
            _line("l1", "第一句", "标题", asset_id="v1"),
            _line("l2", "第二句", "对比", visual_type="annotation"),
            _line("l3", "第三句", "收尾"),
        ]
        plan = vc.plan_scenes(rows, line_slots_s=[2.0, 2.0, 2.0],
                              assets_by_id=assets, total_duration_s=6.0)
        return plan

    def test_outputs_and_copied_assets(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            video, image = self._make_media(tmp)
            narration = tmp / "narration.mp3"
            narration.write_bytes(b"fake-narration-bytes")
            out_dir = tmp / "work" / "v2-composition"
            plan = self._plan()
            caption = ct.build_caption_track([_word("第一句", 0.1, 1.0),
                                             _word("第二句", 1.2, 2.0)])
            result = vc.build_composition(
                plan, caption_track=caption, narration_rel=str(narration),
                total_duration_s=6.0, out_dir=out_dir, repo_root=ROOT,
                asset_map={"v1": video},
                work_assets_src_dir=tmp,
            )
            self.assertEqual(result, out_dir / "index.html")
            self.assertTrue((out_dir / "index.html").is_file())
            gsap = out_dir / "assets" / "gsap.min.js"
            self.assertTrue(gsap.is_file())
            self.assertGreater(gsap.stat().st_size, 1000)
            self.assertEqual(gsap.read_bytes()[:20], VENDOR_GSAP.read_bytes()[:20])
            copied = list((out_dir / "assets").glob("shot.mp4"))
            self.assertEqual(len(copied), 1)
            self.assertTrue((out_dir / "caption-track.json").is_file())
            self.assertTrue((out_dir / "scenes.json").is_file())

    def test_index_html_master_chain_contract(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            video, _ = self._make_media(tmp)
            narration = tmp / "narration.mp3"
            narration.write_bytes(b"n")
            out_dir = tmp / "comp"
            caption = ct.build_caption_track([_word("第一句", 0.1, 1.0),
                                             _word("第二句", 1.2, 2.0)])
            vc.build_composition(self._plan(), caption_track=caption,
                                 narration_rel=str(narration),
                                 total_duration_s=6.0, out_dir=out_dir,
                                 repo_root=ROOT, asset_map={"v1": video},
                                 work_assets_src_dir=tmp)
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn('data-composition-id="episode"', html)
            self.assertIn('data-width="1080"', html)
            self.assertIn('data-height="1920"', html)
            self.assertEqual(html.count("gsap.timeline("), 1)
            self.assertIn('window.__timelines["episode"]', html)
            self.assertIn("./assets/gsap.min.js", html)
            self.assertNotIn("https://cdn.jsdelivr", html)
            self.assertNotIn("remotion", html.lower())
            self.assertNotIn("easel", html.lower())
            self.assertIn("<audio", html)
            self.assertIn('id="vo-narration"', html)
            self.assertIn('data-track-kind="captions"', html)
            self.assertIn("<video", html)
            self.assertIn("muted", html)
            self.assertIn("playsinline", html)
            # continuous image motion on the media scene
            self.assertIn("tl.fromTo(", html)
            # exactly one timeline handle registered
            self.assertEqual(html.count('window.__timelines["episode"]'), 1)

    def test_index_html_escapes_injected_caption_text(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            narration = tmp / "narration.mp3"
            narration.write_bytes(b"n")
            out_dir = tmp / "comp"
            evil_caption = "标题<script>alert(1)</script>尾"
            rows = [_line("l1", "旁白", evil_caption, visual_type="title_card")]
            plan = vc.plan_scenes(rows, line_slots_s=[2.0], assets_by_id={},
                                  total_duration_s=2.0)
            caption = ct.build_caption_track([_word("旁白", 0.1, 1.0)])
            vc.build_composition(plan, caption_track=caption,
                                 narration_rel=str(narration),
                                 total_duration_s=2.0, out_dir=out_dir,
                                 repo_root=ROOT)
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("<script>alert(1)</script>", html)
            self.assertIn("&lt;script&gt;", html)
            # only the two legitimate script tags exist (vendor + timeline)
            self.assertEqual(html.count("<script"), 2)

    def test_asset_basename_collision_normalized(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            dir_a = tmp / "a"
            dir_b = tmp / "b"
            dir_a.mkdir()
            dir_b.mkdir()
            f1 = dir_a / "same.mp4"
            f2 = dir_b / "same.mp4"
            f1.write_bytes(b"AAA")
            f2.write_bytes(b"BBB")
            narration = tmp / "narration.mp3"
            narration.write_bytes(b"n")
            rows = [
                _line("l1", "一", "a", asset_id="f1"),
                _line("l2", "二", "b", asset_id="f2"),
            ]
            plan = vc.plan_scenes(rows, line_slots_s=[1.0, 1.0],
                                  assets_by_id={"f1": _video_asset(),
                                                "f2": _video_asset()},
                                  total_duration_s=2.0)
            out_dir = tmp / "comp"
            caption = ct.build_caption_track([_word("一", 0.1, 0.5)])
            vc.build_composition(plan, caption_track=caption,
                                 narration_rel=str(narration),
                                 total_duration_s=2.0, out_dir=out_dir,
                                 repo_root=ROOT, asset_map={"f1": f1, "f2": f2},
                                 work_assets_src_dir=tmp)
            refs = sorted(p.name for p in (out_dir / "assets").glob("*.mp4"))
            self.assertEqual(len(refs), 2)
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            for name in refs:
                self.assertIn(f"assets/{name}", html)


# ---------------------------------------------------------------------------
# compose_project_v2 (fully faked runners)
# ---------------------------------------------------------------------------

def _write_project(tmp: Path) -> Path:
    project = tmp / "proj"
    script_dir = project / "script"
    script_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = project / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    (assets_dir / "shot.mp4").write_bytes(b"video-bytes")
    script = {
        "schema": "contentops.m5-script/v1",
        "language": "zh-CN",
        "lines": [
            {"id": "l1", "claim": None, "narration": "第一句旁白。",
             "caption": "开场", "asset_id": "shot", "visual_type": "title_card"},
            {"id": "l2", "claim": None, "narration": "第二句旁白。",
             "caption": "画面", "asset_id": "shot"},
            {"id": "l3", "claim": None, "narration": "第三句旁白。",
             "caption": "对比", "visual_type": "annotation"},
        ],
    }
    (script_dir / "script.json").write_text(
        json.dumps(script, ensure_ascii=False), encoding="utf-8")
    (project / "sources").mkdir(exist_ok=True)
    assets_doc = {
        "schema": "contentops.m5-assets/v1",
        "assets": [{"id": "shot", "type": "GENERATED",
                    "repo_path": "assets/shot.mp4", "origin": "test",
                    "permission": "CREATED_BY_OWNER"}],
    }
    (project / "sources" / "assets.json").write_text(
        json.dumps(assets_doc, ensure_ascii=False), encoding="utf-8")
    return project


@_NEEDS_VENDOR_GSAP
class ComposeProjectV2Tests(unittest.TestCase):
    def _fake_render_modules(self, *, check_state="OK", render_ok=True):
        calls = {"check": 0, "render": 0}

        def fake_run_check(composition_dir, *, repo_root=None, runner=None):
            calls["check"] += 1
            return {"state": check_state, "output_tail": "ok" if check_state == "OK"
                    else "BLOCKED: contrast",
                    "findings": [] if check_state == "OK" else ["contrast"]}

        def fake_render_composition(composition_dir, output_mp4, *, repo_root=None,
                                    fps=30, quality="looks", workers=1,
                                    allow_final=False, timeout=1200, **kwargs):
            calls["render"] += 1
            output_mp4 = Path(output_mp4)
            output_mp4.parent.mkdir(parents=True, exist_ok=True)
            output_mp4.write_bytes(FAKE_MP4)
            return {"output_sha256": "render-sha", "duration_s": 12.0,
                    "width": 1080, "height": 1920, "state": "OK" if render_ok else "FAIL"}

        return fake_run_check, fake_render_composition, calls

    def test_happy_path_produces_final_and_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            narration = tmp / "narration.mp3"
            narration.write_bytes(b"narration-bytes")
            fake_check, fake_render, calls = self._fake_render_modules()
            original_hr = vc.hyperframes_render
            original_probe = vc._probe_duration
            original_decode = vc._decode_check_ok
            original_facts = vc._probe_media_facts
            try:
                vc.hyperframes_render = SimpleNamespace(
                    run_check=fake_check, render_composition=fake_render)
                vc._probe_duration = lambda p: 12.0
                vc._decode_check_ok = lambda p: True
                vc._probe_media_facts = lambda p: {
                    "width": 1080, "height": 1920, "duration_s": 12.0,
                    "fps": 30.0, "codec": "h264", "pix_fmt": "yuv420p"}
                asr_segments = [
                    _word("第一句旁白", 0.1, 1.2), _word("。", 1.2, 1.3),
                    _word("第二句旁白", 1.5, 2.6), _word("。", 2.6, 2.7),
                    _word("第三句旁白", 3.0, 4.2), _word("。", 4.2, 4.3),
                ]
                receipt = vc.compose_project_v2(
                    project, slug="demo", narration_audio=narration,
                    asr_fn=lambda p: asr_segments, workers=2, quality="draft")
            finally:
                vc.hyperframes_render = original_hr
                vc._probe_duration = original_probe
                vc._decode_check_ok = original_decode
                vc._probe_media_facts = original_facts
            final = project / "final" / "demo.mp4"
            self.assertTrue(final.is_file())
            self.assertEqual(final.read_bytes(), FAKE_MP4)
            self.assertEqual(calls["check"], 1)
            self.assertEqual(calls["render"], 1)
            receipt_doc = json.loads(
                (project / "receipts" / "compose-v2.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt_doc["schema"], "contentops.v2-compose/v1")
            self.assertEqual(receipt_doc["engine"], "hyperframes")
            self.assertEqual(receipt_doc["engine_version"], "0.10.84")
            self.assertIs(receipt_doc["production_ready"], False)
            self.assertIs(receipt_doc["publish_authorized"], False)
            self.assertIs(receipt_doc["easel_used"], False)
            self.assertIs(receipt_doc["ass_subtitle_burn_used"], False)
            self.assertEqual(receipt_doc["output_sha256"],
                             vc._sha256_file(final))
            self.assertEqual(receipt_doc["scene_count"], 3)
            self.assertGreaterEqual(receipt_doc["caption_cue_count"], 1)
            self.assertEqual(receipt_doc["duration_s"], 12.0)
            self.assertTrue((project / "work" / "v2-composition" / "index.html").is_file())

    def test_check_blocked_raises_and_writes_no_final(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            narration = tmp / "narration.mp3"
            narration.write_bytes(b"narration-bytes")
            fake_check, fake_render, calls = self._fake_render_modules(
                check_state="BLOCKED")
            original_hr = vc.hyperframes_render
            original_probe = vc._probe_duration
            try:
                vc.hyperframes_render = SimpleNamespace(
                    run_check=fake_check, render_composition=fake_render)
                vc._probe_duration = lambda p: 12.0
                with self.assertRaises(RuntimeError) as ctx:
                    vc.compose_project_v2(
                        project, slug="demo", narration_audio=narration,
                        asr_fn=lambda p: [], workers=1, quality="draft")
            finally:
                vc.hyperframes_render = original_hr
                vc._probe_duration = original_probe
            self.assertIn("HF_CHECK_BLOCKED", str(ctx.exception))
            check_receipt = json.loads(
                (project / "receipts" / "compose-v2-check.json").read_text(
                    encoding="utf-8"))
            self.assertEqual(check_receipt["state"], "BLOCKED")
            self.assertFalse((project / "final").exists())
            self.assertEqual(calls["render"], 0)

    def test_module_never_wires_easel_or_ass_burn(self):
        source = inspect.getsource(vc)
        self.assertNotIn("assemble_easel", source)
        self.assertNotIn("assemble.py", source)
        self.assertNotIn(".ass", source)
        for module_name in ("contentops.workflow.m5_compose",
                            "contentops.media.qc_video"):
            pass  # documented boundary: receipt flags assert non-usage


# ---------------------------------------------------------------------------
# Ticket 01 (#575): master-chain capability profile + off-chain engine guard
# ---------------------------------------------------------------------------

from contentops.media import hyperframes_runtime as hrt  # noqa: E402


class MasterChainProfileTests(unittest.TestCase):
    def test_default_profile_loads_and_matches_runtime_and_package_pins(self):
        from contentops.media import master_chain_profile as mcp
        p = mcp.load_master_chain_profile()
        self.assertEqual(p["schema"], "contentops.video-master-chain/v1")
        self.assertEqual(p["master_chain"]["renderer"], "hyperframes")
        self.assertEqual(p["master_chain"]["hyperframes_version"], hrt.VERSION)
        self.assertEqual(p["visual_qc"]["source"], "suggested")
        self.assertIs(p["visual_qc"]["hard_gate"], False)
        self.assertEqual(p["audio"]["integrated_lufs"], -14.0)
        self.assertEqual(p["delivery"]["pix_fmt"], "yuv420p")
        self.assertEqual(p["delivery"]["color_space"], "bt709")
        self.assertIs(p["delivery"]["faststart"], True)

    def test_profile_sha256_is_canonical_and_sensitive_to_edits(self):
        import copy
        from contentops.media import master_chain_profile as mcp
        p1 = mcp.load_master_chain_profile()
        p2 = dict(reversed(list(p1.items())))
        self.assertEqual(mcp.profile_sha256(p1), mcp.profile_sha256(p2))
        edited = copy.deepcopy(p1)
        edited["audio"]["integrated_lufs"] = -16.0
        self.assertNotEqual(mcp.profile_sha256(p1), mcp.profile_sha256(edited))

    def test_profile_rejects_pin_drift_bad_schema_and_bad_json(self):
        from contentops.media import master_chain_profile as mcp
        base = mcp.load_master_chain_profile()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            drift = json.loads(json.dumps(base))
            drift["master_chain"]["hyperframes_version"] = "0.10.75"
            f1 = tmp / "drift.json"
            f1.write_text(json.dumps(drift), encoding="utf-8")
            with self.assertRaises(mcp.MasterChainProfileError):
                mcp.load_master_chain_profile(f1)

            bad_schema = json.loads(json.dumps(base))
            bad_schema["schema"] = "contentops.wrong/v9"
            f2 = tmp / "schema.json"
            f2.write_text(json.dumps(bad_schema), encoding="utf-8")
            with self.assertRaises(mcp.MasterChainProfileError):
                mcp.load_master_chain_profile(f2)

            f3 = tmp / "broken.json"
            f3.write_text("{not json", encoding="utf-8")
            with self.assertRaises(mcp.MasterChainProfileError):
                mcp.load_master_chain_profile(f3)

    def test_package_json_pin_drift_is_rejected_against_repo_root(self):
        import shutil
        from contentops.media import master_chain_profile as mcp
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            pkg_dir = tmp / "extensions" / "hyperframes-composer"
            pkg_dir.mkdir(parents=True)
            pkg = {"dependencies": {"hyperframes": "0.10.75"}}
            (pkg_dir / "package.json").write_text(json.dumps(pkg), encoding="utf-8")
            cfg_dir = tmp / "config" / "media"
            cfg_dir.mkdir(parents=True)
            shutil.copy2(mcp.DEFAULT_PROFILE_PATH, cfg_dir / "video-master-chain.json")
            with self.assertRaises(mcp.MasterChainProfileError):
                mcp.load_master_chain_profile(repo_root=tmp)

    def test_assert_master_chain_backend_blocks_every_off_chain_engine(self):
        from contentops.media import master_chain_profile as mcp
        self.assertEqual(mcp.assert_master_chain_backend("hyperframes"), "hyperframes")
        for bad in ("manim", "motion-canvas", "huashu-art-motion", "huashu-motion",
                    "remotion", "easel", "pillow-ffmpeg", "something-new", ""):
            with self.assertRaises(mcp.MasterChainProfileError) as ctx:
                mcp.assert_master_chain_backend(bad)
            self.assertEqual(ctx.exception.code, "OFF_MAIN_CHAIN_ENGINE")
        with self.assertRaises(mcp.MasterChainProfileError) as ctx:
            mcp.assert_master_chain_backend("hyperframes", version="0.10.75")
        self.assertEqual(ctx.exception.code, "OFF_MAIN_CHAIN_ENGINE")


@_NEEDS_VENDOR_GSAP
class MasterChainComposeReceiptTests(unittest.TestCase):
    def _run_compose(self, project: Path, narration: Path, profile_loader):
        fake_render = SimpleNamespace(
            run_check=lambda *a, **k: {"state": "OK", "findings": [], "output_tail": "ok"},
            render_composition=lambda comp, out, **k: (
                Path(out).write_bytes(FAKE_MP4), {"output_sha256": "r", "duration_s": 12.0}
            )[1],
        )
        originals = (vc.hyperframes_render, vc._probe_duration, vc._decode_check_ok,
                     vc._probe_media_facts)
        try:
            vc.hyperframes_render = fake_render
            vc._probe_duration = lambda p: 12.0
            vc._decode_check_ok = lambda p: True
            vc._probe_media_facts = lambda p: {
                "width": 1080, "height": 1920, "duration_s": 12.0,
                "fps": 30.0, "codec": "h264", "pix_fmt": "yuv420p"}
            if profile_loader is not None:
                original_loader = vc.load_master_chain_profile
                vc.load_master_chain_profile = profile_loader
            else:
                original_loader = None
            return vc.compose_project_v2(
                project, slug="demo", narration_audio=narration,
                asr_fn=lambda p: [_word("第一句旁白", 0.1, 1.2), _word("第二句旁白", 1.5, 2.6)],
                workers=1, quality="draft")
        finally:
            (vc.hyperframes_render, vc._probe_duration, vc._decode_check_ok,
             vc._probe_media_facts) = originals
            if profile_loader is not None:
                vc.load_master_chain_profile = original_loader

    def test_compose_receipt_binds_master_chain_profile_sha256(self):
        from contentops.media import master_chain_profile as mcp
        with tempfile.TemporaryDirectory() as td:
            project = _write_project(Path(td))
            narration = project / "narration.mp3"
            narration.write_bytes(b"narration-bytes")
            receipt = self._run_compose(project, narration, None)
            self.assertEqual(receipt["master_chain_profile_sha256"],
                             mcp.profile_sha256(mcp.load_master_chain_profile()))
            self.assertEqual(receipt["engine"], "hyperframes")
            self.assertEqual(receipt["engine_version"], "0.10.84")
            self.assertIs(receipt["production_ready"], False)
            self.assertIs(receipt["publish_authorized"], False)

    def test_profile_load_failure_writes_no_final(self):
        from contentops.media import master_chain_profile as mcp
        with tempfile.TemporaryDirectory() as td:
            project = _write_project(Path(td))
            narration = project / "narration.mp3"
            narration.write_bytes(b"narration-bytes")

            def bad_loader():
                raise mcp.MasterChainProfileError("MASTER_CHAIN_PROFILE_INVALID", "tampered")

            with self.assertRaises(mcp.MasterChainProfileError):
                self._run_compose(project, narration, bad_loader)
            self.assertFalse((project / "final").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
