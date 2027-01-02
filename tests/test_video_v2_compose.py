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
from contextlib import contextmanager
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
# caption scoping to scene boundaries (#585 defect 1)
# ---------------------------------------------------------------------------

def _scene_bounds(*pairs):
    return [{"id": f"s{i}", "start_s": s, "end_s": e}
            for i, (s, e) in enumerate(pairs)]


class CaptionSceneScopingTests(unittest.TestCase):
    """No caption cue may cross a scene boundary; text is never lost."""

    def _assert_invariants(self, out, scenes):
        cues = out["cues"]
        self.assertEqual(out["cue_count"], len(cues))
        bounds = [(s["start_s"], s["end_s"]) for s in scenes]
        seen_ids = []
        for cue in cues:
            self.assertRegex(cue["id"], r"^cue-\d{3}$")
            seen_ids.append(cue["id"])
            self.assertGreater(cue["end"], cue["start"])
            self.assertTrue(
                any(s <= cue["start"] and cue["end"] <= e for s, e in bounds),
                f"cue {cue} crosses a scene boundary {bounds}")
        self.assertEqual(len(seen_ids), len(set(seen_ids)))
        self.assertEqual(seen_ids,
                         [f"cue-{i:03d}" for i in range(1, len(cues) + 1)])
        for prev, nxt in zip(cues, cues[1:]):
            self.assertGreaterEqual(nxt["start"], prev["end"])

    def test_cue_crossing_scene_boundary_splits_and_conserves_text(self):
        words = [_word("上一镜头尾", 0.6, 1.0), _word("下一镜头头", 1.0, 1.6)]
        raw = ct.build_caption_track(words)
        self.assertEqual(raw["cue_count"], 1)
        original_text = raw["cues"][0]["text"]
        scenes = _scene_bounds((0.0, 1.0), (1.0, 2.0))
        out = vc.scope_caption_track_to_scenes(raw, scenes)
        self.assertGreaterEqual(out["cue_count"], 2)
        self._assert_invariants(out, scenes)
        joined = "".join(c["text"] for c in out["cues"]).replace(" ", "")
        self.assertEqual(joined, original_text.replace(" ", ""))
        texts = [c["text"] for c in out["cues"]]
        self.assertIn("上一镜头尾", texts)
        self.assertIn("下一镜头头", texts)
        # the input track is not mutated
        self.assertEqual(raw["cue_count"], 1)
        self.assertEqual(raw["cues"][0]["text"], original_text)

    def test_min_duration_floor_overflow_is_clamped_into_its_scene(self):
        words = [_word("甲", 0.05, 0.1), _word("乙", 0.95, 0.98)]
        raw = ct.build_caption_track(words)
        self.assertEqual(raw["cue_count"], 2)
        self.assertGreater(raw["cues"][1]["end"], 1.0)  # 0.3s floor spills over
        scenes = _scene_bounds((0.0, 1.0), (1.0, 1.6))
        out = vc.scope_caption_track_to_scenes(raw, scenes)
        self._assert_invariants(out, scenes)
        self.assertLessEqual(out["cues"][-1]["end"], 1.0)
        self.assertEqual("".join(c["text"] for c in out["cues"]), "甲乙")

    def test_short_scene_cues_stay_positive_and_never_overlap(self):
        scenes = _scene_bounds((0.0, 1.0), (1.0, 1.12))
        track = {
            "schema": "contentops.caption-track/v1",
            "clock": {"source": "minimax-asr-1.0", "time_unit": "second"},
            "cue_count": 2,
            "cues": [
                {"id": "x1", "start": 0.8, "end": 1.1, "text": "甲乙",
                 "tokens": [{"text": "甲", "from": 0.8, "to": 0.9},
                            {"text": "乙", "from": 1.0, "to": 1.05}]},
                {"id": "x2", "start": 1.1, "end": 1.4, "text": "丙",
                 "tokens": [{"text": "丙", "from": 1.1, "to": 1.2}]},
            ],
            "layout": {"bottom_px": 680, "font_size_px": 76},
            "render": {"owner": "hyperframes-captions-track"},
        }
        out = vc.scope_caption_track_to_scenes(track, scenes)
        self._assert_invariants(out, scenes)
        self.assertEqual("".join(c["text"] for c in out["cues"]), "甲乙丙")
        self.assertEqual(out["schema"], "contentops.caption-track/v1")
        self.assertEqual(out["layout"], {"bottom_px": 680, "font_size_px": 76})
        self.assertEqual(out["render"], {"owner": "hyperframes-captions-track"})

    def test_collapsed_piece_folds_into_previous_cue_without_text_loss(self):
        scenes = _scene_bounds((0.0, 1.0), (1.0, 1.03))
        track = {
            "layout": {"bottom_px": 680, "font_size_px": 76},
            "cue_count": 2,
            "cues": [
                {"id": "x1", "start": 0.8, "end": 1.05, "text": "甲乙",
                 "tokens": [{"text": "甲", "from": 0.8, "to": 0.9},
                            {"text": "乙", "from": 1.0, "to": 1.02}]},
                {"id": "x2", "start": 1.02, "end": 1.2, "text": "丙",
                 "tokens": [{"text": "丙", "from": 1.02, "to": 1.1}]},
            ],
        }
        out = vc.scope_caption_track_to_scenes(track, scenes)
        self._assert_invariants(out, scenes)
        self.assertEqual("".join(c["text"] for c in out["cues"]), "甲乙丙")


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


@_NEEDS_VENDOR_GSAP
class MediaStageCompositionTests(unittest.TestCase):
    """#585 defect 2: media is shown uncropped above the caption lane on DNA bg."""

    def _compose_media(self, tmp, *, kind="image", dna=None):
        narration = tmp / "narration.mp3"
        narration.write_bytes(b"n")
        media_dir = tmp / "assets"
        media_dir.mkdir(parents=True, exist_ok=True)
        media_name = "still.png" if kind == "image" else "shot.mp4"
        media_file = media_dir / media_name
        media_file.write_bytes(b"fake-media-bytes")
        rows = [{"id": "m1", "narration": "旁白一句话", "caption": "说明",
                 "visual_type": "media", "asset_id": "a1",
                 "camera_move": "hold"}]
        plan = vc.plan_scenes(
            rows, line_slots_s=[3.0],
            assets_by_id={"a1": {"kind": kind, "path": f"assets/{media_name}"}},
            total_duration_s=3.0, account_dna=dna)
        out_dir = tmp / "comp"
        caption = ct.build_caption_track([_word("旁白一句话", 0.1, 1.0)])
        vc.build_composition(
            plan, caption_track=caption, narration_rel=str(narration),
            total_duration_s=3.0, out_dir=out_dir, repo_root=ROOT,
            asset_map={"a1": media_file}, work_assets_src_dir=tmp,
            account_dna=dna)
        return (out_dir / "index.html").read_text(encoding="utf-8")

    @staticmethod
    def _root_tag(html):
        start = html.index('<div id="root"')
        return html[start:html.index(">", start)]

    def test_media_image_is_contained_in_upper_stage_on_dna_background(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            html = self._compose_media(tmp, kind="image", dna=_vertical_pill_dna())
            self.assertIn('<img class="clip" id="img-m1"', html)
            self.assertIn(
                'style="position:absolute;left:0;top:0;width:1080px;height:980px;'
                'object-fit:contain;background:#F4F2ED"', html)
            self.assertNotIn("object-fit:cover", html)
            self.assertIn("background:#F4F2ED", self._root_tag(html))

    def test_media_video_keeps_track_zero_and_contain_stage(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            html = self._compose_media(tmp, kind="video", dna=_vertical_pill_dna())
            self.assertIn('<video id="v-m1"', html)
            self.assertIn("object-fit:contain;background:#F4F2ED", html)
            self.assertIn("height:980px", html)
            self.assertIn('data-track-index="0"', html)
            self.assertNotIn("object-fit:cover", html)

    def test_media_without_dna_uses_default_stage_background(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            html = self._compose_media(tmp, kind="image", dna=None)
            self.assertIn("object-fit:contain;background:#0B0F14", html)
            self.assertIn("background:#0B0F14", self._root_tag(html))


class MediaCalloutDedupTests(unittest.TestCase):
    """#585 defect 3: media callout no longer duplicates the caption text."""

    def test_media_default_callout_label_is_empty(self):
        rows = [{"id": "m1", "narration": "完整旁白句子", "caption": "字幕文案",
                 "visual_type": "media", "asset_id": "v1"}]
        plan = vc.plan_scenes(rows, line_slots_s=[2.0],
                              assets_by_id={"v1": _video_asset()},
                              total_duration_s=2.0)
        scene = plan["scenes"][0]
        self.assertEqual(scene["visual_type"], "media")
        self.assertEqual(scene["overlay_props"]["label"], "")
        self.assertEqual(scene["entry_mode"], "media-callout")

    def test_media_explicit_callout_label_and_override_are_kept(self):
        rows = [
            {"id": "m1", "narration": "旁白一", "caption": "字幕一",
             "visual_type": "media", "asset_id": "v1",
             "callout_label": "顶部标签"},
            {"id": "m2", "narration": "旁白二", "caption": "字幕二",
             "visual_type": "media", "asset_id": "v1",
             "overlay_props": {"label": "覆盖标签"}},
        ]
        plan = vc.plan_scenes(rows, line_slots_s=[2.0, 2.0],
                              assets_by_id={"v1": _video_asset()},
                              total_duration_s=4.0)
        self.assertEqual(plan["scenes"][0]["overlay_props"]["label"],
                         "顶部标签")
        self.assertEqual(plan["scenes"][1]["overlay_props"]["label"],
                         "覆盖标签")

    def test_callout_overlay_uses_palette_surface_and_text_colors(self):
        html, _ = tpl.callout_overlay(
            {"label": "<b>标签</b>", "surface_color": "#FFFFFF",
             "text_color": "#18232B"}, scene_id="m1", start_s=0.0,
            duration_s=2.0)
        self.assertIn("background:#FFFFFF", html)
        self.assertIn("color:#18232B", html)
        self.assertIn("max-width:600px", html)
        self.assertNotIn("rgba(6,10,16,0.62)", html)
        self.assertIn("&lt;b&gt;标签&lt;/b&gt;", html)
        default_html, _ = tpl.callout_overlay(
            {"label": "标签"}, scene_id="m2", start_s=0.0, duration_s=2.0)
        self.assertIn("background:#1B2836", default_html)
        self.assertIn("color:#F4F7FB", default_html)


@_NEEDS_VENDOR_GSAP
class MediaCalloutComposeTests(unittest.TestCase):
    def _compose(self, tmp, rows):
        narration = tmp / "narration.mp3"
        narration.write_bytes(b"n")
        media_dir = tmp / "assets"
        media_dir.mkdir(parents=True, exist_ok=True)
        media_file = media_dir / "still.png"
        media_file.write_bytes(b"fake-media-bytes")
        for row in rows:
            row.setdefault("asset_id", "a1")
            row.setdefault("visual_type", "media")
            row.setdefault("camera_move", "push")
        plan = vc.plan_scenes(
            rows, line_slots_s=[3.0] * len(rows),
            assets_by_id={"a1": {"kind": "image", "path": "assets/still.png"}},
            total_duration_s=3.0 * len(rows), account_dna=_dna_doc())
        out_dir = tmp / "comp"
        caption = ct.build_caption_track([_word("旁白一句话", 0.1, 1.0)])
        vc.build_composition(
            plan, caption_track=caption, narration_rel=str(narration),
            total_duration_s=3.0 * len(rows), out_dir=out_dir, repo_root=ROOT,
            asset_map={"a1": media_file}, work_assets_src_dir=tmp,
            account_dna=_dna_doc())
        return (out_dir / "index.html").read_text(encoding="utf-8")

    def test_media_without_callout_label_renders_media_and_camera_only(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            html = self._compose(tmp, [
                {"id": "m1", "narration": "完整旁白句子", "caption": "字幕文案"}])
            self.assertNotIn('id="overlay-m1"', html)
            self.assertIn('id="img-m1"', html)
            # the camera move keeps the scene dynamic without an overlay layer
            self.assertIn('tl.fromTo("#img-m1"', html)

    def test_media_with_explicit_callout_label_renders_dna_styled_chip(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            html = self._compose(tmp, [
                {"id": "m1", "narration": "完整旁白句子", "caption": "字幕文案",
                 "callout_label": "顶部标签"}])
            self.assertIn('id="overlay-m1"', html)
            start = html.index('id="overlay-m1-chip"')
            chip = html[start:html.index("</div></div>", start)]
            self.assertIn("background:#FFFFFF", chip)
            self.assertIn("color:#18232B", chip)
            self.assertIn("max-width:600px", chip)
            self.assertIn("顶部标签", chip)
            self.assertNotIn("rgba(6,10,16,0.62)", chip)
            self.assertNotIn("color:#FFFFFF", chip)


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

    def test_happy_path_prepares_staging_candidate_and_receipt(self):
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
            original_norm = getattr(vc, "normalize_and_qc_candidate", None)
            try:
                vc.hyperframes_render = SimpleNamespace(
                    run_check=fake_check, render_composition=fake_render)
                vc.normalize_and_qc_candidate = lambda *a, **k: {
                    "state": "PASS", "audio_qc": {}, "delivery_qc": {"state": "PASS"},
                    "visual_qc": {"state": "ADVISORY_FAIL"}}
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
                if original_norm is not None:
                    vc.normalize_and_qc_candidate = original_norm
            candidate = project / "work" / "v2-candidates" / "demo-candidate.mp4"
            self.assertTrue(candidate.is_file())
            self.assertEqual(candidate.read_bytes(), FAKE_MP4)
            self.assertFalse((project / "final").exists())
            self.assertFalse((project / "receipts" / "compose-v2.json").exists())
            self.assertEqual(calls["check"], 1)
            self.assertEqual(calls["render"], 1)
            receipt_doc = receipt
            self.assertEqual(receipt_doc["schema"], "contentops.v2-compose/v1")
            self.assertEqual(receipt_doc["engine"], "hyperframes")
            self.assertEqual(receipt_doc["engine_version"], "0.10.84")
            self.assertIs(receipt_doc["production_ready"], False)
            self.assertIs(receipt_doc["publish_authorized"], False)
            self.assertIs(receipt_doc["easel_used"], False)
            self.assertIs(receipt_doc["ass_subtitle_burn_used"], False)
            self.assertIs(receipt_doc["promoted"], False)
            self.assertEqual(receipt_doc["state"], "CANDIDATE_PREPARED")
            self.assertEqual(receipt_doc["output"],
                             "work/v2-candidates/demo-candidate.mp4")
            self.assertEqual(receipt_doc["candidate_sha256"],
                             vc._sha256_file(candidate))
            self.assertEqual(receipt_doc["output_sha256"],
                             vc._sha256_file(candidate))
            self.assertIn("storyboard", receipt_doc)
            self.assertEqual(receipt_doc["scene_count"], 3)
            self.assertGreaterEqual(receipt_doc["caption_cue_count"], 1)
            self.assertEqual(receipt_doc["duration_s"], 12.0)
            self.assertTrue((project / "work" / "v2-composition" / "index.html").is_file())

    def test_compose_never_creates_or_modifies_final(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            final_dir = project / "final"
            final_dir.mkdir(parents=True)
            (final_dir / "demo.mp4").write_bytes(b"OLD-REVIEWED-FINAL")
            (final_dir / "other.txt").write_bytes(b"KEEP")
            narration = tmp / "narration.mp3"
            narration.write_bytes(b"narration-bytes")
            fake_check, fake_render, calls = self._fake_render_modules()
            original_hr = vc.hyperframes_render
            original_probe = vc._probe_duration
            original_decode = vc._decode_check_ok
            original_facts = vc._probe_media_facts
            original_norm = getattr(vc, "normalize_and_qc_candidate", None)
            try:
                vc.hyperframes_render = SimpleNamespace(
                    run_check=fake_check, render_composition=fake_render)
                vc.normalize_and_qc_candidate = lambda *a, **k: {
                    "state": "PASS", "audio_qc": {}, "delivery_qc": {"state": "PASS"},
                    "visual_qc": {"state": "PASS"}}
                vc._probe_duration = lambda p: 12.0
                vc._decode_check_ok = lambda p: True
                vc._probe_media_facts = lambda p: {
                    "width": 1080, "height": 1920, "duration_s": 12.0,
                    "fps": 30.0, "codec": "h264", "pix_fmt": "yuv420p"}
                receipt = vc.compose_project_v2(
                    project, slug="demo", narration_audio=narration,
                    asr_fn=lambda p: [_word("\u7b2c\u4e00\u53e5\u65c1\u767d", 0.1, 1.2)],
                    allow_unaligned_slots=True, workers=1, quality="draft")
            finally:
                vc.hyperframes_render = original_hr
                vc._probe_duration = original_probe
                vc._decode_check_ok = original_decode
                vc._probe_media_facts = original_facts
                if original_norm is not None:
                    vc.normalize_and_qc_candidate = original_norm
            self.assertEqual(sorted(p.name for p in final_dir.iterdir()),
                             ["demo.mp4", "other.txt"])
            self.assertEqual((final_dir / "demo.mp4").read_bytes(),
                             b"OLD-REVIEWED-FINAL")
            self.assertEqual((final_dir / "other.txt").read_bytes(), b"KEEP")
            self.assertFalse((project / "receipts" / "compose-v2.json").exists())
            self.assertIs(receipt["promoted"], False)
            self.assertEqual(receipt["state"], "CANDIDATE_PREPARED")
            self.assertIs(receipt["production_ready"], False)
            self.assertIs(receipt["publish_authorized"], False)
            self.assertTrue((project / "work" / "v2-candidates" /
                             "demo-candidate.mp4").is_file())
            docstring = vc.compose_project_v2.__doc__ or ""
            self.assertIn("candidate-only", docstring.lower())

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
                        asr_fn=lambda p: [], allow_unaligned_slots=True,
                        workers=1, quality="draft")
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
        self.assertEqual(p["master_chain"]["tts_model"], "speech-2.8-hd")
        self.assertIn("ADR-031", p["decision_refs"])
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
        original_norm = getattr(vc, "normalize_and_qc_candidate", None)
        vc.normalize_and_qc_candidate = lambda *a, **k: {
            "state": "PASS", "audio_qc": {}, "delivery_qc": {"state": "PASS"},
            "visual_qc": {"state": "PASS"}}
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
                allow_unaligned_slots=True, workers=1, quality="draft")
        finally:
            (vc.hyperframes_render, vc._probe_duration, vc._decode_check_ok,
             vc._probe_media_facts) = originals
            if original_norm is not None:
                vc.normalize_and_qc_candidate = original_norm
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


# ---------------------------------------------------------------------------
# Ticket 02 (#576): director vocabulary, beat anchors, formula templates, hl
# ---------------------------------------------------------------------------

import re as _re  # noqa: E402


def _fromto_offsets_for(js_lines, selector_fragment):
    out = []
    for line in js_lines:
        if selector_fragment in line and line.startswith("tl.fromTo("):
            m = _re.search(r", ([0-9.]+)\);\s*$", line)
            assert m, line
            out.append(float(m.group(1)))
    return out


def _assert_window_budget(tc, js_lines, start_s, duration_s):
    budget = start_s + duration_s - 0.05 + 1e-6
    rx = _re.compile(r"tl\.fromTo\([^,]+, \{[^}]+\}, \{[^}]*duration:([0-9.]+)[^}]*\}, ([0-9.]+)\)")
    found = 0
    for line in js_lines:
        for m in rx.finditer(line):
            found += 1
            d, at = float(m.group(1)), float(m.group(2))
            tc.assertLessEqual(at + d, budget, line)
    tc.assertGreater(found, 0)


class FormulaAndDirectorTests(unittest.TestCase):
    def test_measure_text_width_px_uses_pillow_bbox(self):
        w_short = tpl.measure_text_width_px("AAAA", 40)
        w_long = tpl.measure_text_width_px("AAAAAAAAAAAA", 40)
        self.assertGreater(w_short, 0)
        self.assertGreater(w_long, w_short)

    def test_measure_text_width_px_reuses_cached_font_per_size(self):
        first = tpl.measure_text_width_px("中文字幕 Hello", 50)
        second = tpl.measure_text_width_px("中文字幕 Hello", 50)
        self.assertEqual(first, second)
        self.assertGreater(first, 0)
        self.assertEqual(tpl.measure_text_width_px("", 50), 0)
        self.assertIs(tpl._default_font(50), tpl._default_font(50))

    def test_formula_reveal_is_root_clip_beat_aligned_and_safe(self):
        html, js = tpl.formula_reveal(
            {"title": "注意力", "terms": ["Q", "K", "V"], "beat_s": 0.5,
             "highlight_indices": [2]},
            scene_id="f1", start_s=2.0, duration_s=3.0)
        self.assertIn('class="clip"', html)
        self.assertIn('id="f1"', html)
        self.assertIn('data-start="2.0"', html)
        self.assertIn('data-duration="3.0"', html)
        self.assertIn('id="f1-bar-2"', html)
        joined = "\n".join(js)
        for banned in ("gsap.timeline", "__timelines", "Date.now", "Math.random",
                       "setTimeout", "width:", "height:", "top:", "left:",
                       "strokeDashoffset"):
            self.assertNotIn(banned, joined)
        offs = []
        for i in range(3):
            o = _fromto_offsets_for(js, f"#f1-term-{i}")
            self.assertEqual(len(o), 1)
            offs.append(o[0])
        self.assertAlmostEqual(offs[0], 2.0, places=6)
        self.assertAlmostEqual(offs[1], 2.5, places=6)
        self.assertAlmostEqual(offs[2], 3.0, places=6)
        _assert_window_budget(self, js, 2.0, 3.0)

    def test_formula_reveal_escapes_html_and_fits_short_window(self):
        html, js = tpl.formula_reveal(
            {"terms": ["<b>bad</b>", "t2", "t3", "t4", "t5"], "beat_s": 0.5},
            scene_id="f2", start_s=10.0, duration_s=0.9)
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("<b>bad</b>", html)
        self.assertIn("&lt;b&gt;bad&lt;/b&gt;", html)
        _assert_window_budget(self, js, 10.0, 0.9)

    def test_derivation_keeps_shared_anchor_untweened_and_reveals_steps(self):
        html, js = tpl.derivation(
            {"shared": "softmax(QKᵀ/√d)V", "steps": ["<b>S1</b> = QKᵀ/√d", "S2 = softmax(S1)", "Out = S2V"],
             "beat_s": 0.3},
            scene_id="d1", start_s=1.0, duration_s=4.0)
        self.assertIn('id="d1-shared"', html)
        self.assertIn("softmax(QKᵀ/√d)V", html)
        self.assertNotIn("<b>S1</b>", html)
        self.assertIn("&lt;b&gt;S1&lt;/b&gt;", html)
        for line in js:
            self.assertNotIn("#d1-shared", line, "shared anchor must never re-enter")
            for banned in ("width:", "height:", "top:", "left:", "gsap.timeline"):
                self.assertNotIn(banned, line)
        offs = []
        for i in range(3):
            o = _fromto_offsets_for(js, f"#d1-step-{i}")
            self.assertEqual(len(o), 1)
            offs.append(o[0])
        self.assertEqual(offs, sorted(set(offs)))
        _assert_window_budget(self, js, 1.0, 4.0)

    def test_plan_scenes_maps_formula_types_and_camera_rules(self):
        rows = [
            {"id": f"l{i}", "narration": f"第{i}句", "caption": f"第{i}句",
             "visual_type": vt}
            for i, vt in enumerate(("formula_reveal", "math", "formula",
                                    "derivation", "card", "title_card"))
        ]
        rows[0]["terms"] = ["Attention", "=", "softmax"]
        rows[3]["shared_terms"] = ["A", "B"]
        rows[3]["steps"] = ["s1", "s2"]
        rows[4]["camera_move"] = "push"
        plan = vc.plan_scenes(rows, line_slots_s=[2.0] * len(rows), assets_by_id={},
                              total_duration_s=2.0 * len(rows))
        kinds = [s["visual_type"] for s in plan["scenes"]]
        self.assertEqual(kinds[:4],
                         ["formula_reveal", "formula_reveal", "formula_reveal", "derivation"])
        self.assertEqual(plan["scenes"][0]["overlay_props"]["terms"], ["Attention", "=", "softmax"])
        self.assertEqual(plan["scenes"][3]["overlay_props"]["steps"], ["s1", "s2"])
        for scene in plan["scenes"]:
            self.assertIn(scene["camera_move"], ("push", "pull", "pan", "hold"))
            lc = scene["layout_check"]
            self.assertGreater(lc["text_width_px"], 0)
            self.assertIn("safe_width_ok", lc)
        moves = [s["camera_move"] for s in plan["scenes"]]
        for i in range(len(moves) - 2):
            self.assertLess(moves[i:i + 3].count("push"), 3,
                            f"3 consecutive push at {i}: {moves}")

    def test_plan_scenes_blocks_three_consecutive_push_and_invalid_camera(self):
        rows = [_line(f"l{i}", "旁白", "标题", visual_type="title_card") for i in range(6)]
        for r in rows:
            r["camera_move"] = "push"
        plan = vc.plan_scenes(rows, line_slots_s=[1.5] * 6, assets_by_id={}, total_duration_s=9.0)
        moves = [s["camera_move"] for s in plan["scenes"]]
        for i in range(len(moves) - 2):
            self.assertLess(moves[i:i + 3].count("push"), 3, moves)

        bad = [_line("b1", "旁白", "标题", visual_type="title_card")]
        bad[0]["camera_move"] = "teleport"
        with self.assertRaises(ValueError):
            vc.plan_scenes(bad, line_slots_s=[1.5], assets_by_id={}, total_duration_s=1.5)

    def test_plan_scenes_pillow_shrinks_overwide_title_font(self):
        short = [_line("s1", "短标题", "核心结论", visual_type="title_card")]
        p_short = vc.plan_scenes(short, line_slots_s=[2.0], assets_by_id={}, total_duration_s=2.0)
        self.assertIs(p_short["scenes"][0]["layout_check"]["safe_width_ok"], True)

        long_line = [_line("l1", "旁白", "Supercalifragilisticexpialidocious" * 5,
                           visual_type="title_card")]
        p_long = vc.plan_scenes(long_line, line_slots_s=[2.0], assets_by_id={}, total_duration_s=2.0)
        sc = p_long["scenes"][0]
        self.assertLess(sc["overlay_props"]["font_size_px"], 66)
        self.assertEqual(sc["layout_check"]["font_size_px"], sc["overlay_props"]["font_size_px"])

    def test_derivation_steps_spread_across_scene_not_dumped_at_start(self):
        _html, js = tpl.derivation(
            {"shared": "S = QK", "steps": ["step-a", "step-b", "step-c"], "beat_s": 0.3},
            scene_id="ds1", start_s=2.0, duration_s=4.0)
        offs = []
        for i in range(3):
            o = _fromto_offsets_for(js, f"#ds1-step-{i}")
            self.assertEqual(len(o), 1)
            offs.append(o[0])
        self.assertEqual(offs, sorted(set(offs)))
        self.assertGreaterEqual(offs[-1] - offs[0], 4.0 * 0.5)
        _assert_window_budget(self, js, 2.0, 4.0)

    def test_derivation_retain_steps_keeps_shared_label_and_first_row_visible(self):
        # FIFO compare: both examples share request 02 arriving at 1s; request 01
        # is held 4s or 6s, so 02 logically waits 3s or 5s. The display anchors
        # come from caption words at episode 4s and 9s, independent of the copy.
        rows = [
            {"id": "d01", "narration": "引入", "caption": "引入",
             "visual_type": "title_card"},
            {"id": "d02", "narration": "同一到达时间，01 占用越久，02 等待越久",
             "caption": "FIFO 对比", "visual_type": "derivation",
             "shared": "请求 02：1 秒到达",
             "steps": ["01 占用 4 秒 → 02 等待 3 秒",
                       "01 占用 6 秒 → 02 等待 5 秒"],
             "overlay_props": {"retain_steps": True}},
        ]
        caption = {"cues": [{"start": 1.0, "end": 12.0,
                             "tokens": [{"text": "占用4秒", "from": 4.0, "to": 4.5},
                                        {"text": "占用6秒", "from": 9.0, "to": 9.5}]}]}
        plan = vc.plan_scenes(rows, line_slots_s=[1.0, 11.0], assets_by_id={},
                              total_duration_s=12.0, caption_track=caption)
        scene = plan["scenes"][1]
        props = scene["overlay_props"]
        self.assertEqual(scene["visual_type"], "derivation")
        self.assertIs(props.get("retain_steps"), True)
        self.assertEqual((scene["start_s"], scene["duration_s"]), (1.0, 11.0))
        self.assertEqual(props.get("anchor_offsets_s"), [4.0, 9.0])
        html, js = tpl.derivation(
            props, scene_id="d02", start_s=scene["start_s"],
            duration_s=scene["duration_s"])
        for needle in ('id="d02-shared"', "请求 02：1 秒到达", 'data-start="1.0"'):
            self.assertIn(needle, html)
        self.assertFalse(any("#d02-shared" in line for line in js),
                         "shared arrival label stays persistent and untweened")
        self.assertEqual([_fromto_offsets_for(js, f'#d02-step-{i}"') for i in range(2)],
                         [[4.0], [9.0]])
        slots = []
        for i in range(2):
            m = _re.search(rf'<div id="d02-step-{i}" style="([^"]+)"', html)
            self.assertIsNotNone(m, html)
            pos = _re.search(r"position:([a-z]+)", m.group(1))
            top = _re.search(r"top:([^;]+)", m.group(1))
            slots.append((pos.group(1) if pos else "static",
                          top.group(1) if top else None))
        self.assertFalse(slots[0][0] == slots[1][0] == "absolute"
                         and slots[0][1] == slots[1][1],
                         f"comparison rows must occupy separate rows: {slots}")
        self.assertFalse([line for line in js
                          if line.startswith("tl.to(") and '"#d02-step-0"' in line],
                         "first comparison row must stay visible after second enters")
        _assert_window_budget(self, js, scene["start_s"], scene["duration_s"])

    def test_derivation_retain_steps_rejects_non_two_step_counts(self):
        cases = (("zero", []), ("one", ["only-step"]),
                 ("three", ["step-a", "step-b", "step-c"]))
        for label, steps in cases:
            with self.subTest(count=label):
                with self.assertRaisesRegex(
                        ValueError,
                        rf"retain_steps requires exactly two populated steps, "
                        rf"got {len(steps)}"):
                    tpl.derivation(
                        {"shared": "S = QK", "steps": steps,
                         "retain_steps": True},
                        scene_id="dr1", start_s=0.0, duration_s=5.0)

    def test_caption_cue_visibility_hidden_never_blocks_visible_window(self):
        if VENDOR_GSAP is None:
            self.skipTest("pinned hyperframes vendor gsap not installed")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            narration = tmp / "narration.mp3"
            narration.write_bytes(b"n")
            plan = vc.plan_scenes([_line("l1", "旁白", "标题", visual_type="title_card")],
                                  line_slots_s=[3.0], assets_by_id={}, total_duration_s=3.0)
            caption = ct.build_caption_track([_word("测试字幕", 0.4, 2.2)])
            out_dir = tmp / "comp"
            vc.build_composition(plan, caption_track=caption, narration_rel=str(narration),
                                 total_duration_s=3.0, out_dir=out_dir, repo_root=ROOT)
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            start = html.index(".cap {")
            cap_css = html[start:html.index("}", start)]
            self.assertNotIn("visibility:hidden", cap_css)
            cue_id = caption["cues"][0]["id"]
            cue_lines = [ln for ln in html.splitlines()
                         if f"#caption-cue-{cue_id}\"" in ln]
            self.assertGreaterEqual(len(cue_lines), 3)
            self.assertFalse(any('visibility:"hidden"' in ln for ln in cue_lines),
                             "caption cues must be shown via opacity, not hidden by visibility")

    def test_first_scene_hook_visible_at_frame_zero(self):
        html, js = tpl.title_card(
            {"kicker": "开场", "headline": "结果先行", "subline": "副标题", "first_scene": True},
            scene_id="s0", start_s=0.0, duration_s=2.5)
        self.assertIn('id="s0-headline"', html)
        m = _re.search(r'<div id="s0-headline" style="([^"]+)"', html)
        self.assertIsNotNone(m)
        self.assertIn("opacity:1", m.group(1))
        self.assertFalse(any("#s0-headline" in line for line in js),
                         "first-scene hook must not start hidden via fromTo")

    def test_formula_first_scene_term_visible_and_annotation_no_narration_dupe(self):
        html, js = tpl.formula_reveal(
            {"terms": ["Attention", "=", "QK"], "first_scene": True},
            scene_id="fs0", start_s=0.0, duration_s=3.0)
        m = _re.search(r'<span id="fs0-term-0" style="([^"]+)"', html)
        self.assertIsNotNone(m)
        self.assertIn("opacity:1", m.group(1))
        self.assertFalse(any("#fs0-term-0\"" in line for line in js))

        rows = [_line("an1", "这是一句完整旁白内容", "对比结论", visual_type="annotation")]
        rows[0]["left_label"] = "旧方案"
        rows[0]["right_label"] = "新方案"
        plan = vc.plan_scenes(rows, line_slots_s=[3.0], assets_by_id={}, total_duration_s=3.0)
        props = plan["scenes"][0]["overlay_props"]
        self.assertEqual(props["note"], "", "annotation must not duplicate narration by default")
        a_html, a_js = tpl.annotation_card(props, scene_id="an1", start_s=0.0, duration_s=3.0)
        self.assertNotIn("font-size:24px", a_html)
        self.assertNotIn("#an1-note", "\n".join(a_js))

    def test_build_bgm_duck_schedule_ducks_speech_and_restores_gaps(self):
        segs = [{"start": 1.0, "end": 2.0}, {"start": 2.1, "end": 3.0},
                {"start": 4.0, "end": 5.0}]
        sched = vc.build_bgm_duck_schedule(
            segs, 6.0, base_volume=0.2, duck_volume=0.08, min_gap_s=0.35)
        self.assertAlmostEqual(sched[0]["start_s"], 0.0, places=6)
        self.assertAlmostEqual(sched[-1]["end_s"], 6.0, places=6)
        for a, b in zip(sched, sched[1:]):
            self.assertAlmostEqual(a["end_s"], b["start_s"], places=6)

        def vol_at(t):
            row = next(r for r in sched if r["start_s"] <= t < r["end_s"])
            return row["volume"]

        self.assertEqual(vol_at(0.5), 0.2)
        self.assertEqual(vol_at(1.5), 0.08)
        self.assertEqual(vol_at(2.05), 0.08)
        self.assertEqual(vol_at(3.5), 0.2)
        self.assertEqual(vol_at(4.5), 0.08)
        self.assertEqual(sched, vc.build_bgm_duck_schedule(
            segs, 6.0, base_volume=0.2, duck_volume=0.08, min_gap_s=0.35))


@_NEEDS_VENDOR_GSAP
class BuildCompositionT2Tests(unittest.TestCase):
    def test_new_templates_highlights_safe_margins_camera_and_bgm_duck(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            narration = tmp / "narration.mp3"
            narration.write_bytes(b"n")
            bgm = tmp / "bgm.mp3"
            bgm.write_bytes(b"b")
            rows = [
                {"id": "l1", "narration": "先看核心公式", "caption": "核心公式",
                 "visual_type": "formula_reveal", "terms": ["Q", "K", "V"],
                 "beat_s": 0.5, "highlight_indices": [0], "camera_move": "push",
                 "highlight_terms": ["核心"]},
                {"id": "l2", "narration": "再逐步推导", "caption": "推导步骤",
                 "visual_type": "derivation", "shared": "y = f(x)",
                 "steps": ["z = W x", "y = act(z)"], "camera_move": "pull"},
                {"id": "l3", "narration": "看真实证据", "caption": "证据",
                 "visual_type": "media", "asset_id": "v1", "camera_move": "pan",
                 # #585 defect 3: the callout chip needs an explicit label
                 "callout_label": "证据标注"},
            ]
            plan = vc.plan_scenes(rows, line_slots_s=[2.0, 2.0, 2.0],
                                  assets_by_id={"v1": _video_asset()},
                                  total_duration_s=6.0)
            out_dir = tmp / "comp"
            caption = ct.build_caption_track(
                [_word("先看核心公式", 0.1, 1.0), _word("再逐步推导", 2.2, 3.0)],
                bottom_px=680)
            video = tmp / "shot.mp4"
            video.write_bytes(b"video-bytes")
            vc.build_composition(
                plan, caption_track=caption, narration_rel=str(narration),
                total_duration_s=6.0, out_dir=out_dir, repo_root=ROOT,
                bgm_rel=str(bgm), asset_map={"v1": video}, work_assets_src_dir=tmp,
                highlight_terms=["核心", "<script>"])
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn('id="l1-term-0"', html)
            self.assertIn('id="l2-shared"', html)
            self.assertIn('id="l2-step-0"', html)
            self.assertIn("top:300px", html)
            self.assertIn("left:120px;width:656px", html)
            self.assertIn("<span", html)
            self.assertIn("核心</span>", html)
            self.assertEqual(html.count("<script"), 2)
            self.assertIn("scale:1.04", html)
            self.assertIn("volume:0.08", html)
            self.assertIn("volume:0.2", html)
            self.assertEqual(html.count("gsap.timeline("), 1)


# ---------------------------------------------------------------------------
# Ticket 03 (#577): two-pass loudness, container gates, self-written rhythm QC
# ---------------------------------------------------------------------------

import shutil as _shutil  # noqa: E402


class MasterChainQcPureTests(unittest.TestCase):
    def test_parse_loudnorm_measurements_from_ffmpeg_stderr(self):
        from contentops.media import master_chain_qc as mqc
        stderr = (
            "Input #0, mov,mp4,m4a ...\nStream #0:0: Audio: aac ...\n"
            "frame=  300 fps=60 q=28.0 size=  123kB time=00:00:10.0 bitrate=...\n"
            "[Parsed_loudnorm_0 @ 000001f] \n{\n\t\"input_i\" : \"-21.07\",\n"
            "\t\"input_tp\" : \"-4.20\",\n\t\"input_lra\" : \"6.50\",\n"
            "\t\"input_thresh\" : \"-31.50\",\n\t\"output_i\" : \"-14.02\",\n"
            "\t\"output_tp\" : \"-1.70\",\n\t\"output_lra\" : \"6.10\",\n"
            "\t\"output_thresh\" : \"-24.40\",\n\t\"normalization_type\" : \"dynamic\",\n"
            "\t\"target_offset\" : \"0.25\"\n}\n"
        )
        m = mqc.parse_loudnorm_measurements(stderr)
        self.assertAlmostEqual(m["input_i"], -21.07, places=3)
        self.assertAlmostEqual(m["input_tp"], -4.20, places=3)
        self.assertAlmostEqual(m["input_thresh"], -31.50, places=3)
        self.assertAlmostEqual(m["target_offset"], 0.25, places=3)
        with self.assertRaises(mqc.MasterChainQcError) as ctx:
            mqc.parse_loudnorm_measurements("no json here")
        self.assertEqual(ctx.exception.code, "V2_LOUDNESS_MEASURE_FAILED")

    def test_loudnorm_args_two_pass_and_delivery_flags(self):
        from contentops.media import master_chain_profile as mcp
        from contentops.media import master_chain_qc as mqc
        profile = mcp.load_master_chain_profile()
        a1 = mqc.loudnorm_first_pass_args("in.mp4", profile)
        self.assertIn("-vn", a1)
        af1 = a1[a1.index("-af") + 1]
        self.assertIn("I=-14", af1)
        self.assertIn("TP=-1.5", af1)
        self.assertIn("print_format=json", af1)

        m1 = {"input_i": -21.07, "input_tp": -4.2, "input_lra": 6.5,
              "input_thresh": -31.5, "target_offset": 0.25}
        a2 = mqc.loudnorm_delivery_args("in.mp4", "out.mp4", m1, profile)
        joined = " ".join(a2)
        for frag in ("measured_I=-21.07", "measured_TP=-4.2", "measured_LRA=6.5",
                     "measured_thresh=-31.5", "offset=0.25", "linear=true",
                     "I=-14", "TP=-1.9", "yuv420p", "bt709", "+faststart",
                     "libx264", "aac"):
            self.assertIn(frag, joined)

    def test_check_delivery_facts_hard_gates(self):
        from contentops.media import master_chain_profile as mcp
        from contentops.media import master_chain_qc as mqc
        profile = mcp.load_master_chain_profile()
        facts = {"width": 1080, "height": 1920, "duration_s": 12.0, "fps": 30.0,
                 "codec": "h264", "pix_fmt": "yuv420p", "has_audio": True,
                 "audio_codec": "aac", "audio_sample_rate": 48000,
                 "color_space": "bt709", "color_primaries": "bt709", "color_transfer": "bt709"}
        m2 = {"integrated_lufs": -14.1, "true_peak_db": -1.5}
        atoms = {"moov": 100, "mdat": 5000, "faststart": True}
        self.assertEqual(mqc.check_delivery_facts(facts, m2, atoms, profile)["state"], "PASS")
        for bad_m2 in ({"integrated_lufs": -17.5, "true_peak_db": -1.6},
                       {"integrated_lufs": -14.0, "true_peak_db": -1.49},
                       {"integrated_lufs": None, "true_peak_db": -1.6}):
            self.assertEqual(mqc.check_delivery_facts(facts, bad_m2, atoms, profile)["state"], "FAIL")
        for k, v in (("pix_fmt", "yuv444p"), ("color_space", "bt470bg"), ("codec", "hevc")):
            self.assertEqual(
                mqc.check_delivery_facts(dict(facts, **{k: v}), m2, atoms, profile)["state"], "FAIL")
        self.assertEqual(
            mqc.check_delivery_facts(facts, m2, {"moov": 9000, "mdat": 100, "faststart": False},
                                     profile)["state"], "FAIL")
        # 0.0 LUFS is a valid measurement, never treated as falsy-missing
        p0 = json.loads(json.dumps(profile))
        p0["audio"]["integrated_lufs"] = 0.0
        self.assertEqual(mqc.check_delivery_facts(
            facts, {"integrated_lufs": 0.0, "true_peak_db": -1.5}, atoms, p0)["state"], "PASS")

    def test_analyze_frame_series_static_pop_cut_and_blue_purple(self):
        from contentops.media import master_chain_profile as mcp
        from contentops.media import master_chain_qc as mqc
        profile = mcp.load_master_chain_profile()
        w, h = 16, 16
        dark = bytes([40, 40, 40]) * (w * h)
        white = bytes([245, 245, 245]) * (w * h)
        bp = bytes([30, 20, 90]) * (w * h)
        times = [round(i * 0.2, 3) for i in range(20)]

        stat = mqc.analyze_frame_series([dark] * 20, w, h, times, profile)
        self.assertAlmostEqual(stat["metrics"]["max_static_span_s"], 3.8, places=2)
        self.assertEqual(stat["state"], "ADVISORY_FAIL")
        self.assertIs(stat["hard_gate"], False)
        names = {c["name"]: c["state"] for c in stat["checks"]}
        self.assertEqual(names["max_static_span_s"], "ADVISORY_FAIL")

        pop_seq = [dark] * 20
        pop_seq[5] = white
        pop_res = mqc.analyze_frame_series(pop_seq, w, h, times, profile)
        self.assertEqual(pop_res["metrics"]["single_frame_pops"], 1)
        self.assertEqual(pop_res["metrics"]["hard_cuts"], 0)

        cut_seq = [dark] * 10 + [white] * 10
        cut_res = mqc.analyze_frame_series(cut_seq, w, h, times, profile)
        self.assertEqual(cut_res["metrics"]["hard_cuts"], 1)
        self.assertEqual(cut_res["metrics"]["single_frame_pops"], 0)

        bp_res = mqc.analyze_frame_series([bp] * 6, w, h, times[:6], profile)
        self.assertGreater(bp_res["metrics"]["blue_purple_ratio"], 0.9)
        bp_names = {c["name"]: c["state"] for c in bp_res["checks"]}
        self.assertEqual(bp_names["blue_purple_ratio"], "ADVISORY_FAIL")
        self.assertIn("hard_cut_rate_per_min", bp_names)

    def test_analyze_frame_series_infers_grayscale_5arg_call(self):
        from contentops.media import master_chain_profile as mcp
        from contentops.media import master_chain_qc as mqc
        profile = mcp.load_master_chain_profile()
        w, h = 12, 12
        gray = bytes([50]) * (w * h)
        times = [round(i * 0.2, 3) for i in range(8)]
        res = mqc.analyze_frame_series([gray] * 8, w, h, times, profile)
        self.assertIn("metrics", res)
        self.assertEqual(res["metrics"]["blue_purple_ratio"], 0.0)

    def test_candidate_overall_state_never_treats_not_run_as_pass(self):
        audio_ok = {"state": "PASS"}
        deliv_ok = {"state": "PASS"}
        self.assertEqual(vc._overall_candidate_state(
            audio_ok, deliv_ok, {"state": "NOT_RUN", "hard_gate": False}), "FAIL")
        self.assertEqual(vc._overall_candidate_state(
            audio_ok, deliv_ok, {"state": "NOT_RUN", "hard_gate": True}), "FAIL")
        self.assertEqual(vc._overall_candidate_state(
            audio_ok, deliv_ok, {"state": "ADVISORY_FAIL", "hard_gate": False}), "PASS")
        self.assertEqual(vc._overall_candidate_state(
            audio_ok, deliv_ok, {"state": "ADVISORY_FAIL", "hard_gate": True}), "FAIL")
        self.assertEqual(vc._overall_candidate_state(
            audio_ok, deliv_ok, {"state": "PASS", "hard_gate": True}), "PASS")


@unittest.skipUnless(_shutil.which("ffmpeg"), "system ffmpeg required")
class MasterChainQcRealFfmpegTests(unittest.TestCase):
    def test_mp4_atom_offsets_and_real_two_pass_loudnorm_delivery(self):
        from contentops.media import master_chain_profile as mcp
        from contentops.media import master_chain_qc as mqc
        profile = mcp.load_master_chain_profile()
        run = vc._run()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            raw = tmp / "quiet-raw.mp4"
            r = run([
                "ffmpeg", "-y", "-v", "error", "-nostdin",
                "-f", "lavfi", "-i", "testsrc2=s=360x640:r=15:d=6",
                "-f", "lavfi", "-i", "sine=f=300:d=6",
                "-af", "volume=0.06", "-c:v", "libx264", "-preset", "ultrafast",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(raw),
            ], timeout=120)
            self.assertEqual(r.returncode, 0, str(r.stderr)[-500:])

            # Non-faststart control clip vs +faststart control clip
            nofast = tmp / "nofast.mp4"
            fast = tmp / "fast.mp4"
            for out, extra in ((nofast, []), (fast, ["-movflags", "+faststart"])):
                rr = run([
                    "ffmpeg", "-y", "-v", "error", "-nostdin", "-i", str(raw),
                    "-t", "2", "-c", "copy", *extra, str(out)], timeout=60)
                self.assertEqual(rr.returncode, 0, str(rr.stderr)[-300:])
            self.assertIs(mqc.mp4_atom_offsets(fast)["faststart"], True)
            self.assertIs(mqc.mp4_atom_offsets(nofast)["faststart"], False)

            # Real orchestrator normalization + verification (no mocks)
            cand = tmp / "candidate.mp4"
            cand.write_bytes(raw.read_bytes())
            rep = vc.normalize_and_qc_candidate(
                cand, work_dir=tmp / "qcwork", total_duration_s=6.0, profile=profile)
            self.assertEqual(rep["state"], "PASS", json.dumps(rep)[:900])
            self.assertAlmostEqual(rep["audio_qc"]["after"]["integrated_lufs"], -14.0, delta=1.0)
            self.assertLessEqual(rep["audio_qc"]["after"]["true_peak_db"], -1.5)
            self.assertEqual(rep["delivery_qc"]["state"], "PASS")
            self.assertIn("metrics", rep["visual_qc"])
            self.assertIs(rep["visual_qc"]["hard_gate"], False)


@unittest.skipUnless(_shutil.which("ffmpeg"), "system ffmpeg required")
@_NEEDS_VENDOR_GSAP
class ComposeCandidateGateTests(unittest.TestCase):
    def _make_real_wav(self, tmp: Path, dur: float = 6.0) -> Path:
        wav = tmp / "real-narration.wav"
        run = vc._run()
        r = run([
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", f"sine=f=280:d={dur}", "-af", "volume=0.08",
            "-ar", "48000", str(wav)], timeout=60)
        assert r.returncode == 0, r.stderr
        return wav

    def test_compose_project_v2_real_qc_through_adapter_boundary(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            narration = self._make_real_wav(tmp, 6.0)

            def real_fake_render(comp_dir, out_mp4, **kwargs):
                # Mock only the HyperFrames adapter boundary; produce real MP4 bytes
                run = vc._run()
                r = run([
                    "ffmpeg", "-y", "-v", "error", "-nostdin",
                    "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=15:d=6",
                    "-i", str(narration), "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out_mp4),
                ], timeout=120)
                assert r.returncode == 0, str(r.stderr)[-300:]
                return {"output_sha256": vc._sha256_file(Path(out_mp4)),
                        "duration_s": 6.0, "quality": "draft"}

            original_hr = vc.hyperframes_render
            try:
                vc.hyperframes_render = SimpleNamespace(
                    run_check=lambda *a, **k: {"state": "OK", "findings": [], "output_tail": "ok"},
                    render_composition=real_fake_render)
                receipt = vc.compose_project_v2(
                    project, slug="realgate", narration_audio=narration,
                    asr_fn=lambda p: [_word("第一句旁白", 0.1, 1.2), _word("第二句", 1.5, 2.2)],
                    allow_unaligned_slots=True, workers=1, quality="draft")
            finally:
                vc.hyperframes_render = original_hr
            candidate = project / "work" / "v2-candidates" / "realgate-candidate.mp4"
            self.assertTrue(candidate.is_file())
            self.assertFalse((project / "final").exists())
            self.assertFalse((project / "receipts" / "compose-v2.json").exists())
            self.assertEqual(receipt["output"],
                             "work/v2-candidates/realgate-candidate.mp4")
            self.assertEqual(receipt["output_sha256"], vc._sha256_file(candidate))
            self.assertEqual(receipt["candidate_sha256"], vc._sha256_file(candidate))
            self.assertIs(receipt["promoted"], False)
            self.assertEqual(receipt["state"], "CANDIDATE_PREPARED")
            self.assertNotEqual(receipt["render"]["pre_normalization_output_sha256"],
                               receipt["output_sha256"])
            self.assertEqual(receipt["audio_qc"]["state"], "PASS")
            self.assertLessEqual(receipt["audio_qc"]["after"]["true_peak_db"], -1.5)
            self.assertEqual(receipt["delivery_qc"]["state"], "PASS")
            self.assertIn("metrics", receipt["visual_qc"])
            self.assertIs(receipt["production_ready"], False)

    def test_real_decode_failure_preserves_old_final_and_old_compose_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            project = _write_project(Path(td))
            narration = self._make_real_wav(project, 6.0)
            old_final = project / "final" / "existing.mp4"
            old_final.parent.mkdir(parents=True, exist_ok=True)
            old_final.write_bytes(b"OLD-FINAL-BYTES")
            old_rcpt = project / "receipts" / "compose-v2.json"
            old_rcpt.parent.mkdir(parents=True, exist_ok=True)
            old_rcpt.write_text(json.dumps({"output_sha256": "OLD-SHA"}), encoding="utf-8")

            # Adapter writes corrupt non-MP4 candidate; real decode/QC path runs
            original_hr = vc.hyperframes_render
            try:
                vc.hyperframes_render = SimpleNamespace(
                    run_check=lambda *a, **k: {"state": "OK", "findings": [], "output_tail": "ok"},
                    render_composition=lambda comp, out, **k: (
                        Path(out).write_bytes(FAKE_MP4),
                        {"output_sha256": "fake", "duration_s": 12.0})[1])
                with self.assertRaises(Exception):
                    vc.compose_project_v2(
                        project, slug="existing", narration_audio=narration,
                        asr_fn=lambda p: [_word("第一句", 0.1, 1.0)],
                        allow_unaligned_slots=True, workers=1, quality="draft")
            finally:
                vc.hyperframes_render = original_hr
            self.assertEqual(old_final.read_bytes(), b"OLD-FINAL-BYTES")
            self.assertEqual(json.loads(old_rcpt.read_text(encoding="utf-8"))["output_sha256"],
                             "OLD-SHA")
            fail_doc = json.loads((project / "receipts" / "compose-v2-qc-failed.json").read_text(
                encoding="utf-8"))
            self.assertIs(fail_doc["promoted"], False)

    def test_profile_revalidated_before_final_promotion(self):
        from contentops.media import master_chain_profile as mcp
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            narration = self._make_real_wav(tmp, 6.0)
            p1 = mcp.load_master_chain_profile()
            p2 = json.loads(json.dumps(p1))
            p2["contract_version"] = "9.9.9-drifted-mid-run"
            seq = [p1, p2]

            original_hr = vc.hyperframes_render
            original_loader = vc.load_master_chain_profile
            original_norm = vc.normalize_and_qc_candidate
            original_decode = vc._decode_check_ok
            try:
                vc._decode_check_ok = lambda p: True
                vc.load_master_chain_profile = lambda: seq.pop(0)
                vc.hyperframes_render = SimpleNamespace(
                    run_check=lambda *a, **k: {"state": "OK", "findings": [], "output_tail": "ok"},
                    render_composition=lambda comp, out, **k: (
                        Path(out).write_bytes(FAKE_MP4),
                        {"output_sha256": "fake", "duration_s": 6.0})[1])
                vc.normalize_and_qc_candidate = lambda *a, **k: {
                    "state": "PASS", "facts": {
                        "width": 1080, "height": 1920, "duration_s": 6.0,
                        "fps": 30.0, "codec": "h264", "pix_fmt": "yuv420p"},
                    "audio_qc": {}, "delivery_qc": {"state": "PASS"},
                    "visual_qc": {"state": "PASS", "hard_gate": False}}
                with self.assertRaises(Exception) as ctx:
                    vc.compose_project_v2(
                        project, slug="race", narration_audio=narration,
                        asr_fn=lambda p: [_word("测试", 0.1, 0.8)],
                        allow_unaligned_slots=True, workers=1, quality="draft")
                self.assertIn("profile", str(ctx.exception).lower())
            finally:
                vc.hyperframes_render = original_hr
                vc.load_master_chain_profile = original_loader
                vc.normalize_and_qc_candidate = original_norm
                vc._decode_check_ok = original_decode
            self.assertFalse((project / "final" / "race.mp4").exists())


# ---------------------------------------------------------------------------
# Review remediation slice (dual-axis review findings)
# ---------------------------------------------------------------------------


class ReviewRemediationPureTests(unittest.TestCase):
    def test_cjk_width_floor_never_under_measures_chinese(self):
        w = tpl.measure_text_width_px("中文字幕测试内容", 50)
        self.assertGreaterEqual(w, 8 * 50 * 0.95)
        self.assertGreater(tpl.measure_text_width_px("Hello", 50), 0)

    def test_templates_honor_font_size_px_override(self):
        h_f, _ = tpl.formula_reveal({"terms": ["AAAA"], "font_size_px": 40},
                                    scene_id="t1", start_s=0.0, duration_s=2.0)
        self.assertIn("font-size:40px", h_f)
        h_d, _ = tpl.derivation({"shared": "XYZ", "font_size_px": 40, "steps": ["a"]},
                                scene_id="t2", start_s=0.0, duration_s=2.0)
        m = _re.search(r'id="t2-shared" style="([^"]+)"', h_d)
        self.assertIn("font-size:40px", m.group(1))
        h_a, _ = tpl.annotation_card({"title": "标题", "left_label": "A", "right_label": "B",
                                      "note": "n", "font_size_px": 40},
                                     scene_id="t3", start_s=0.0, duration_s=2.0)
        m = _re.search(r'id="t3-title" style="([^"]+)"', h_a)
        self.assertIn("font-size:40px", m.group(1))
        h_c, _ = tpl.callout_overlay({"label": "标签", "font_size_px": 34},
                                     scene_id="t4", start_s=0.0, duration_s=2.0)
        self.assertIn("font-size:34px", h_c)

    def test_highlight_string_not_split_and_scalar_highlight_index(self):
        row = {"id": "h1", "narration": "核心要点", "caption": "核心要点",
               "visual_type": "formula_reveal", "terms": ["A", "B"],
               "highlight_terms": "核心", "highlight_indices": 0}
        plan = vc.plan_scenes([row], line_slots_s=[2.0], assets_by_id={}, total_duration_s=2.0)
        props = plan["scenes"][0]["overlay_props"]
        self.assertEqual(props["highlight_terms"], ["核心"])
        html, _ = tpl.formula_reveal({**props, "highlight_indices": 0},
                                     scene_id="h1", start_s=0.0, duration_s=2.0)
        self.assertIn('id="h1-bar-0"', html)

    def test_anchor_offsets_length_mismatch_raises_instead_of_silent_fallback(self):
        with self.assertRaises(ValueError):
            tpl.formula_reveal({"terms": ["A", "B", "C"], "anchor_offsets_s": [0.2]},
                               scene_id="am1", start_s=0.0, duration_s=3.0)

    def test_plan_scenes_caption_track_word_anchors_and_card_alignment(self):
        rows = [
            {"id": "w1", "narration": "第一", "caption": "公式", "visual_type": "formula_reveal",
             "terms": ["X", "Y"]},
            {"id": "w2", "narration": "第二", "caption": "标题", "visual_type": "title_card"},
        ]
        cap = {
            "cues": [
                {"start": 0.0, "end": 1.0,
                 "tokens": [{"text": "第", "from": 0.2, "to": 0.4},
                            {"text": "一", "from": 0.6, "to": 0.9}]},
                {"start": 1.0, "end": 2.0,
                 "tokens": [{"text": "第", "from": 1.2, "to": 1.4},
                            {"text": "二", "from": 1.7, "to": 1.9}]},
            ]
        }
        plan = vc.plan_scenes(rows, line_slots_s=[1.0, 1.0], assets_by_id={},
                              total_duration_s=2.0, caption_track=cap)
        s0, s1 = plan["scenes"]
        self.assertEqual(s0["timing_source"], "word-anchor")
        self.assertEqual(s0["overlay_props"]["anchor_offsets_s"], [0.2, 0.6])
        self.assertEqual(len(s1["overlay_props"]["anchor_offsets_s"]), 4)

        thtml, tjs = tpl.title_card(
            {"kicker": "K", "headline": "H", "subline": "S",
             "anchor_offsets_s": [1.0, 1.4, 1.8, 2.3], "first_scene": False},
            scene_id="w2", start_s=1.0, duration_s=2.0)
        offs = []
        for frag in ("#w2-kicker\"", "#w2-headline\"", "#w2-bar\"", "#w2-subline\""):
            o = _fromto_offsets_for(tjs, frag)
            self.assertEqual(len(o), 1, (frag, tjs))
            offs.append(round(o[0], 3))
        self.assertEqual(offs, [1.0, 1.4, 1.8, 2.3])

        _ah, ajs = tpl.annotation_card(
            {"title": "T", "left_label": "L", "right_label": "R", "note": "N",
             "anchor_offsets_s": [1.0, 1.3, 1.8, 2.4]},
            scene_id="wa", start_s=1.0, duration_s=2.0)
        aoffs = []
        for frag in ("#wa-title\"", "#wa-left\"", "#wa-right\"", "#wa-note\""):
            o = _fromto_offsets_for(ajs, frag)
            self.assertEqual(len(o), 1, (frag, ajs))
            aoffs.append(round(o[0], 3))
        self.assertEqual(aoffs, [1.0, 1.3, 1.8, 2.4])

    def test_derivation_transform_fades_out_previous_steps_and_keeps_last(self):
        _html, js = tpl.derivation(
            {"shared": "S", "steps": ["s1", "s2", "s3"], "beat_s": 0.3},
            scene_id="tr", start_s=0.0, duration_s=4.0)
        self.assertFalse(any("#tr-shared" in line for line in js))
        enters = {}
        for i in range(3):
            line = next(ln for ln in js if ln.startswith("tl.fromTo(") and f'"#tr-step-{i}"' in ln)
            m = _re.search(r"duration:([0-9.]+)[^}]*\}, ([0-9.]+)\)", line)
            enters[i] = (float(m.group(2)), float(m.group(1)))
        exits = {}
        for line in js:
            if line.startswith("tl.to(") and "#tr-step-" in line:
                idx = int(_re.search(r"#tr-step-(\d+)", line).group(1))
                self.assertIn("opacity:0", line)
                m = _re.search(r"duration:([0-9.]+)[^}]*\}, ([0-9.]+)\)", line)
                exits[idx] = (float(m.group(2)), float(m.group(1)))
        self.assertEqual(set(exits.keys()), {0, 1}, "only non-last steps exit; last step persists")
        for i in (0, 1):
            eat, ed = enters[i]
            xat, xd = exits[i]
            self.assertGreater(xd, 0)
            self.assertLessEqual(eat + ed, xat + 1e-6, "step exit must not overlap its own entrance")
            next_eat = enters[i + 1][0]
            self.assertLessEqual(xat + xd, next_eat + 1e-6)
            self.assertLessEqual(next_eat - (xat + xd), 0.06)
            self.assertLessEqual(xat + xd, 4.0 - 0.05 + 1e-6)

    def test_title_card_plan_does_not_duplicate_kicker_or_subline_narration(self):
        row = {"id": "td1", "narration": "完整旁白句子不重复铺卡片", "caption": "核心标题",
               "visual_type": "title_card"}
        plan = vc.plan_scenes([row], line_slots_s=[2.5], assets_by_id={}, total_duration_s=2.5)
        props = plan["scenes"][0]["overlay_props"]
        self.assertEqual(props["kicker"], "")
        self.assertEqual(props["subline"], "")
        self.assertEqual(props["headline"], "核心标题")
        html, js = tpl.title_card(props, scene_id="td1", start_s=0.0, duration_s=2.5)
        self.assertNotIn("kicker", "\n".join(js))
        self.assertNotIn("subline", "\n".join(js))

    def test_bgm_duck_schedule_unsorted_input_matches_sorted(self):
        a = [{"start": 4.0, "end": 5.0}, {"start": 1.0, "end": 2.0}]
        b = sorted(a, key=lambda s: s["start"])
        self.assertEqual(vc.build_bgm_duck_schedule(a, 6.0),
                         vc.build_bgm_duck_schedule(b, 6.0))


@_NEEDS_VENDOR_GSAP
class ReviewRemediationComposeTests(unittest.TestCase):
    def test_per_scene_highlight_scoped_and_no_private_scene_keys_written(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            narration = tmp / "narration.mp3"
            narration.write_bytes(b"n")
            rows = [
                {"id": "sc1", "narration": "第一段核心", "caption": "核心A",
                 "visual_type": "title_card", "highlight_terms": ["核心"]},
                {"id": "sc2", "narration": "第二段普通", "caption": "普通B",
                 "visual_type": "title_card"},
            ]
            plan = vc.plan_scenes(rows, line_slots_s=[2.0, 2.0], assets_by_id={}, total_duration_s=4.0)
            caption = {
                "layout": {"bottom_px": 680, "font_size_px": 76}, "cue_count": 2,
                "cues": [
                    {"id": "ca", "start": 0.2, "end": 1.4, "text": "核心"},
                    {"id": "cb", "start": 2.2, "end": 3.4, "text": "核心"},
                ],
            }
            out_dir = tmp / "comp"
            vc.build_composition(plan, caption_track=caption, narration_rel=str(narration),
                                 total_duration_s=4.0, out_dir=out_dir, repo_root=ROOT)
            html = (out_dir / "index.html").read_text(encoding="utf-8")

            def cue_block(cid):
                m = _re.search(rf'<div class="cap" id="caption-cue-{cid}">(.*?)</div>', html)
                self.assertIsNotNone(m, cid)
                return m.group(1)

            self.assertIn("<span", cue_block("ca"))
            self.assertNotIn("<span", cue_block("cb"))
            saved = json.loads((out_dir / "scenes.json").read_text(encoding="utf-8"))
            self.assertTrue(all("_media_kind" not in s for s in saved["scenes"]))



# ---------------------------------------------------------------------------
# Ticket #583 (Spec #582 seams #1/#2/#3 + #4 line_timings_s): v2 audio
# pipeline absorption — per-line subscription TTS, authorized word-level ASR,
# exact line durations driving scene boundaries.
# Every test is offline: fake providers/transport openers and fake probes.
# ---------------------------------------------------------------------------

def _t1_audio_module():
    from contentops.media import v2_audio_pipeline as ap
    return ap


class AlignLinesToWordsTests(unittest.TestCase):
    """Seam #3: pure monotonic line<->word alignment (no mocks, no I/O)."""

    def test_mixed_cjk_latin_with_punctuation_aligns_monotonically(self):
        ap = _t1_audio_module()
        lines = [
            {"id": "l1", "narration": "第一句 RAG 检索。"},
            {"id": "l2", "narration": "第二步：成本下降！"},
        ]
        words = [
            {"start": 0.2, "end": 1.0, "text": "第一句"},
            {"start": 1.0, "end": 1.5, "text": "RAG"},
            {"start": 1.5, "end": 2.2, "text": "检索"},
            {"start": 2.2, "end": 2.3, "text": "。"},
            {"start": 2.6, "end": 3.0, "text": "第二步"},
            {"start": 3.0, "end": 3.1, "text": "："},
            {"start": 3.1, "end": 3.6, "text": "成本"},
            {"start": 3.6, "end": 4.2, "text": "下降"},
            {"start": 4.2, "end": 4.3, "text": "！"},
        ]
        timings = ap.align_lines_to_words(lines, words, total_duration_s=5.0)
        self.assertEqual(len(timings), 2)
        self.assertAlmostEqual(timings[0]["start_s"], 0.0, places=3)
        self.assertAlmostEqual(timings[0]["end_s"], 2.4, places=3)
        self.assertAlmostEqual(timings[1]["start_s"], 2.4, places=3)
        self.assertAlmostEqual(timings[1]["end_s"], 5.0, places=3)
        self.assertAlmostEqual(timings[0]["duration_s"], 2.4, places=3)
        self.assertAlmostEqual(timings[1]["duration_s"], 2.6, places=3)

    def test_single_line_ends_at_total_duration(self):
        ap = _t1_audio_module()
        lines = [{"narration": "只有一句。"}]
        words = [{"start": 0.1, "end": 0.4, "text": "只有"},
                 {"start": 0.4, "end": 0.9, "text": "一句"}]
        timings = ap.align_lines_to_words(lines, words, total_duration_s=2.0)
        self.assertEqual(timings, [{"start_s": 0.0, "end_s": 2.0, "duration_s": 2.0}])

    def test_partial_asr_error_above_half_ratio_still_aligns(self):
        ap = _t1_audio_module()
        lines = [{"narration": "第一句旁白。"}]
        words = [{"start": 0.1, "end": 1.2, "text": "第一句旁百"}]  # 4/5 chars match
        timings = ap.align_lines_to_words(lines, words, total_duration_s=1.5)
        self.assertEqual(len(timings), 1)
        self.assertAlmostEqual(timings[0]["start_s"], 0.0, places=3)
        self.assertAlmostEqual(timings[0]["end_s"], 1.5, places=3)

    def test_low_match_ratio_raises_coded_error(self):
        ap = _t1_audio_module()
        lines = [{"narration": "完全无关的一句话"}]
        words = [{"start": 0.0, "end": 1.0, "text": "hello"}]
        with self.assertRaises(Exception) as ctx:
            ap.align_lines_to_words(lines, words, total_duration_s=2.0)
        self.assertEqual(getattr(ctx.exception, "code", None), "V2_ASR_LINE_ALIGN_FAILED")

    def test_non_monotonic_words_raise_coded_error(self):
        ap = _t1_audio_module()
        lines = [{"narration": "第一句"}, {"narration": "第二句"}]
        words = [
            {"start": 2.0, "end": 2.5, "text": "第一句"},
            {"start": 1.0, "end": 1.5, "text": "第二句"},
        ]
        with self.assertRaises(Exception) as ctx:
            ap.align_lines_to_words(lines, words, total_duration_s=3.0)
        self.assertEqual(getattr(ctx.exception, "code", None), "V2_ASR_LINE_ALIGN_FAILED")

    def test_boundary_after_total_raises_coded_error(self):
        ap = _t1_audio_module()
        lines = [{"narration": "第一句"}, {"narration": "第二句"}]
        words = [
            {"start": 0.1, "end": 4.0, "text": "第一句"},
            {"start": 4.0, "end": 4.5, "text": "第二句"},
        ]
        with self.assertRaises(Exception) as ctx:
            ap.align_lines_to_words(lines, words, total_duration_s=2.0)
        self.assertEqual(getattr(ctx.exception, "code", None), "V2_ASR_LINE_ALIGN_FAILED")

    def test_empty_words_fail_closed(self):
        ap = _t1_audio_module()
        with self.assertRaises(Exception) as ctx:
            ap.align_lines_to_words([{"narration": "有字"}], [], total_duration_s=1.0)
        self.assertEqual(getattr(ctx.exception, "code", None), "V2_ASR_LINE_ALIGN_FAILED")


def _t1_wav(tmp: Path, name: str, duration_s: float) -> Path:
    """Real tiny sine WAV through the repo subprocess layer (offline)."""
    path = tmp / name
    run = vc._run()
    result = run([
        "ffmpeg", "-y", "-v", "error", "-nostdin", "-f", "lavfi",
        "-i", f"sine=f=440:d={duration_s}", "-ar", "32000", "-ac", "1",
        "-c:a", "pcm_s16le", str(path)], timeout=60)
    assert result.returncode == 0, result.stderr
    return path


class _T1FakeSpeechProvider:
    """Fake MiniMaxMPlanProvider: records requests, returns pre-built wavs."""

    def __init__(self, audio_paths, *, clones=None, reused=False,
                 billing_verdict="SAFE_INCLUDED_PLAN"):
        self.audio_paths = [Path(p) for p in audio_paths]
        self.clones = clones
        self.reused = reused
        self.billing_verdict = billing_verdict
        self.requests = []
        self.synthesize_calls = 0
        self.clone_list_calls = 0

    def list_cloned_voices(self):
        self.clone_list_calls += 1
        if self.clones is None:
            raise AssertionError("list_cloned_voices must not be called here")
        return list(self.clones)

    def synthesize_speech(self, request):
        self.requests.append(request)
        path = self.audio_paths[self.synthesize_calls]
        self.synthesize_calls += 1
        asset = SimpleNamespace(
            normalized_path=str(path), raw_path=str(path),
            normalized_sha256="sha-" + path.name, duration_s=None,
            voice=request.voice, model=request.model)
        receipt = SimpleNamespace(billing_guard_verdict=self.billing_verdict)
        return SimpleNamespace(asset=asset, receipt=receipt, reused=self.reused)


def _t1_fake_probe(durations: dict, total: float):
    def probe(path):
        return durations.get(Path(path).name, total)
    return probe


class _T1FakeConcat:
    def __init__(self):
        self.calls = []
        self.fail = False

    def __call__(self, wavs, out_path, *, pause_s):
        self.calls.append({"wavs": [Path(w) for w in wavs],
                           "out": Path(out_path), "pause_s": pause_s})
        if self.fail:
            raise RuntimeError("synthetic concat failure")
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"RIFF-fake-concat")
        return Path(out_path)


class DnaVoiceResolutionTests(unittest.TestCase):
    def test_account_dna_voice_alias_and_model_hint(self):
        ap = _t1_audio_module()
        dna = json.loads((ROOT / "config" / "accounts" / "x-superplay-1024.json")
                         .read_text(encoding="utf-8"))
        voice, model = ap.resolve_dna_voice(dna)
        self.assertEqual(voice, "founder_primary_v1")
        self.assertEqual(model, "speech-2.8-hd")

    def test_missing_dna_falls_back_to_founder_and_default_model(self):
        ap = _t1_audio_module()
        self.assertEqual(ap.resolve_dna_voice({}),
                         ("founder_primary_v1", "speech-2.8-hd"))
        self.assertEqual(ap.resolve_dna_voice({}), ("founder_primary_v1", "speech-2.8-hd"))
        self.assertEqual(
            ap.resolve_dna_voice({"audio": {"voice": {
                "provider_hint": "minimax_m_plan/speech-2.6-hd"}}}),
            ("founder_primary_v1", "speech-2.6-hd"))
        self.assertEqual(
            ap.resolve_dna_voice({"audio": {"voice": {
                "voice_alias": "alt_v2", "provider_hint": "speech-2.8-hd"}}}),
            ("alt_v2", "speech-2.8-hd"))


class BuildLineNarrationTests(unittest.TestCase):
    """Seam #1: per-line subscription TTS builder with injected fakes only."""

    def test_passes_voice_and_model_per_line_and_returns_exact_timings(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wavs = [_t1_wav(tmp, f"l{i}.wav", d)
                    for i, d in enumerate((0.9, 1.2, 0.7), start=1)]
            total = round(0.9 + 1.2 + 0.7 + 2 * 0.28, 3)
            provider = _T1FakeSpeechProvider(
                wavs, clones=[{"voice_id": "founder_primary_v1", "status": "active",
                               "created_time": "2026-12-31T00:00:00Z"}])
            concat = _T1FakeConcat()
            probe = _t1_fake_probe({"l1.wav": 0.9, "l2.wav": 1.2, "l3.wav": 0.7}, total)
            lines = [
                {"id": "l1", "narration": "第一句旁白。"},
                {"id": "l2", "narration": "第二句旁白。", "spoken_text": "第二句 旁白"},
                {"id": "l3", "narration": "第三句旁白。"},
            ]
            result = ap.build_line_narration(
                lines, voice="founder_primary_v1", model="speech-2.8-hd",
                work_dir=tmp / "work", pause_s=0.28,
                provider_factory=lambda: provider,
                probe_duration_fn=probe, concat_fn=concat)
            self.assertEqual(provider.clone_list_calls, 1)
            self.assertEqual(len(provider.requests), 3)
            for req, line in zip(provider.requests, lines):
                self.assertEqual(req.voice, "founder_primary_v1")
                self.assertEqual(req.model, "speech-2.8-hd")
                self.assertEqual(req.display_text, line["narration"])
            self.assertEqual(provider.requests[1].spoken_text, "第二句 旁白")
            self.assertIsNone(provider.requests[0].spoken_text)
            self.assertEqual(len(concat.calls), 1)
            self.assertEqual(concat.calls[0]["pause_s"], 0.28)
            self.assertEqual(concat.calls[0]["wavs"], wavs)
            self.assertEqual(Path(result["narration_path"]).name, "narration.wav")
            self.assertAlmostEqual(result["total_duration_s"], total, places=3)
            self.assertEqual(result["line_timings"], [
                {"start_s": 0.0, "end_s": 0.9, "duration_s": 0.9},
                {"start_s": 1.18, "end_s": 2.38, "duration_s": 1.2},
                {"start_s": 2.66, "end_s": 3.36, "duration_s": 0.7},
            ])
            self.assertEqual(result["voice"], "founder_primary_v1")
            self.assertEqual(result["model"], "speech-2.8-hd")
            self.assertEqual(result["source"], "minimax-mplan-per-line")
            self.assertIs(result["temporary_voice"], False)

    def test_clone_voice_unavailable_fails_closed_before_any_synthesis(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wav = _t1_wav(tmp, "l1.wav", 0.8)
            for clones in ([], [{"voice_id": "founder_primary_v1", "status": "expired"}]):
                provider = _T1FakeSpeechProvider([wav], clones=clones)
                with self.assertRaises(Exception) as ctx:
                    ap.build_line_narration(
                        [{"id": "l1", "narration": "旁白。"}],
                        voice="founder_primary_v1", work_dir=tmp / "work",
                        provider_factory=lambda p=provider: p,
                        probe_duration_fn=lambda p: 0.8,
                        concat_fn=_T1FakeConcat())
                self.assertEqual(getattr(ctx.exception, "code", None),
                                 "V2_VOICE_UNAVAILABLE")
                self.assertEqual(provider.synthesize_calls, 0)
                self.assertEqual(provider.clone_list_calls, 1)

    def test_clone_inventory_lister_failure_is_wrapped_as_voice_unavailable(self):
        ap = _t1_audio_module()

        class CloneRefusal(RuntimeError):
            pass

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wav = _t1_wav(tmp, "l1.wav", 0.8)
            provider = _T1FakeSpeechProvider([wav])
            secret = "TOKEN-" + "9" * 12

            def refuse():
                provider.clone_list_calls += 1
                raise CloneRefusal(f"vendor refused clone listing token={secret}")

            provider.list_cloned_voices = refuse
            with self.assertRaises(Exception) as ctx:
                ap.build_line_narration(
                    [{"id": "l1", "narration": "旁白。"}],
                    voice="founder_primary_v1", work_dir=tmp / "work",
                    provider_factory=lambda: provider,
                    probe_duration_fn=lambda p: 0.8, concat_fn=_T1FakeConcat())
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_VOICE_UNAVAILABLE")
            self.assertIsInstance(ctx.exception.__cause__, CloneRefusal)
            self.assertNotIn(secret, str(ctx.exception))
            self.assertEqual(provider.synthesize_calls, 0)
            self.assertEqual(provider.clone_list_calls, 1)

    def test_clone_inventory_created_time_is_validated(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wav = _t1_wav(tmp, "l1.wav", 0.8)
            ok = _T1FakeSpeechProvider(
                [wav], clones=[{"voice_id": "founder_primary_v1",
                                "status": "active",
                                "created_time": 1767225600000}])  # epoch ms
            result = ap.build_line_narration(
                [{"id": "l1", "narration": "旁白。"}],
                voice="founder_primary_v1", work_dir=tmp / "work-ok",
                provider_factory=lambda p=ok: p,
                probe_duration_fn=lambda p: 0.8, concat_fn=_T1FakeConcat())
            self.assertEqual(result["voice"], "founder_primary_v1")
            self.assertEqual(ok.synthesize_calls, 1)
            for created in (None, "not-a-timestamp", ""):
                entry = {"voice_id": "founder_primary_v1", "status": "active"}
                if created is not None:
                    entry["created_time"] = created
                provider = _T1FakeSpeechProvider([wav], clones=[entry])
                with self.assertRaises(Exception) as ctx:
                    ap.build_line_narration(
                        [{"id": "l1", "narration": "旁白。"}],
                        voice="founder_primary_v1",
                        work_dir=tmp / "work-bad",
                        provider_factory=lambda p=provider: p,
                        probe_duration_fn=lambda p: 0.8,
                        concat_fn=_T1FakeConcat())
                self.assertEqual(getattr(ctx.exception, "code", None),
                                 "V2_VOICE_UNAVAILABLE")
                self.assertEqual(provider.synthesize_calls, 0)

    def test_non_clone_voice_requires_temporary_flag_and_reports_temporary_voice(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wav = _t1_wav(tmp, "l1.wav", 0.8)
            factory_calls = {"n": 0}

            def factory():
                factory_calls["n"] += 1
                return _T1FakeSpeechProvider([wav], clones=None)

            with self.assertRaises(Exception) as ctx:
                ap.build_line_narration(
                    [{"id": "l1", "narration": "旁白。"}],
                    voice="Chinese (Mandarin)_Reliable_Executive",
                    work_dir=tmp / "work", provider_factory=factory,
                    probe_duration_fn=lambda p: 0.8, concat_fn=_T1FakeConcat())
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_TEMPORARY_VOICE_REQUIRED")
            self.assertEqual(factory_calls["n"], 0)

            provider = _T1FakeSpeechProvider([wav], clones=None)
            result = ap.build_line_narration(
                [{"id": "l1", "narration": "旁白。"}],
                voice="Chinese (Mandarin)_Reliable_Executive",
                work_dir=tmp / "work2", allow_temporary_voice=True,
                provider_factory=lambda: provider,
                probe_duration_fn=lambda p: 0.8, concat_fn=_T1FakeConcat())
            self.assertIs(result["temporary_voice"], True)
            self.assertEqual(provider.synthesize_calls, 1)
            self.assertEqual(provider.clone_list_calls, 0)

    def test_reused_cache_lines_report_cache_only_billing_without_regeneration(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wav = _t1_wav(tmp, "l1.wav", 0.8)
            provider = _T1FakeSpeechProvider([wav, wav], reused=True, clones=None)
            result = ap.build_line_narration(
                [{"id": "l1", "narration": "第一句。"},
                 {"id": "l2", "narration": "第二句。"}],
                voice="temp_voice", work_dir=tmp / "work",
                allow_temporary_voice=True,
                provider_factory=lambda: provider,
                probe_duration_fn=_t1_fake_probe(
                    {"l1.wav": 0.8, "l2.wav": 0.8}, 1.88),
                concat_fn=_T1FakeConcat())
            self.assertEqual(provider.synthesize_calls, 2)
            self.assertEqual(
                [req.display_text for req in provider.requests],
                ["第一句。", "第二句。"])
            self.assertEqual([line["reused"] for line in result["lines"]],
                             [True, True])
            self.assertEqual(result["reused_line_count"], 2)
            self.assertEqual(result["billing_guard_verdict"],
                             "CACHE_ONLY_NO_NEW_AUTHORIZATION")
            self.assertAlmostEqual(result["total_duration_s"], 1.88, places=3)

    def test_concat_failure_raises_coded_error_without_reporting_timings(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wav = _t1_wav(tmp, "l1.wav", 0.8)
            concat = _T1FakeConcat()
            concat.fail = True
            with self.assertRaises(Exception) as ctx:
                ap.build_line_narration(
                    [{"id": "l1", "narration": "旁白。"}], voice="temp_voice",
                    work_dir=tmp / "work", allow_temporary_voice=True,
                    provider_factory=lambda: _T1FakeSpeechProvider([wav], clones=None),
                    probe_duration_fn=lambda p: 0.8, concat_fn=concat)
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_NARRATION_CONCAT_FAILED")
            self.assertEqual(len(concat.calls), 1)
            self.assertFalse((tmp / "work" / "narration.wav").exists())

    def test_real_ffmpeg_concat_timings_match_measured_total(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            durations = (0.6, 1.1, 0.4)
            wavs = [_t1_wav(tmp, f"line-{i}.wav", d)
                    for i, d in enumerate(durations, start=1)]
            provider = _T1FakeSpeechProvider(wavs, clones=None)
            result = ap.build_line_narration(
                [{"id": f"l{i}", "narration": f"第{i}句。"} for i in range(1, 4)],
                voice="temp_voice", work_dir=tmp / "work",
                allow_temporary_voice=True,
                provider_factory=lambda: provider)
            narration = Path(result["narration_path"])
            self.assertTrue(narration.is_file())
            self.assertEqual(narration.name, "narration.wav")
            expected_total = sum(durations) + 2 * 0.28
            self.assertLessEqual(abs(result["total_duration_s"] - expected_total), 0.05)
            timings = result["line_timings"]
            self.assertEqual(len(timings), 3)
            for prev, nxt in zip(timings, timings[1:]):
                self.assertGreater(nxt["start_s"], prev["start_s"])
                self.assertGreaterEqual(nxt["start_s"], prev["end_s"] - 1e-6)
            self.assertLessEqual(
                abs(timings[-1]["end_s"] - result["total_duration_s"]), 0.05)
            measured = vc._probe_duration(narration)
            self.assertLessEqual(abs(measured - result["total_duration_s"]), 0.05)
            self.assertLessEqual(abs(measured - expected_total), 0.08)

    def test_duration_mismatch_between_timings_and_concat_fails_closed(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wav = _t1_wav(tmp, "l1.wav", 0.8)
            with self.assertRaises(Exception) as ctx:
                ap.build_line_narration(
                    [{"id": "l1", "narration": "旁白。"}], voice="temp_voice",
                    work_dir=tmp / "work", allow_temporary_voice=True,
                    provider_factory=lambda: _T1FakeSpeechProvider([wav], clones=None),
                    probe_duration_fn=_t1_fake_probe({"l1.wav": 0.8}, 2.0),
                    concat_fn=_T1FakeConcat())
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_NARRATION_DURATION_MISMATCH")


def _t1_asr_now():
    from datetime import datetime, timezone
    return datetime(2026, 12, 31, 12, 0, 0, tzinfo=timezone.utc)


def _t1_asr_project(tmp: Path) -> Path:
    project = tmp / "asr-sample"
    (project / "assets" / "voice").mkdir(parents=True, exist_ok=True)
    (project / "receipts").mkdir(parents=True, exist_ok=True)
    (project / "assets" / "voice" / "narration.wav").write_bytes(
        b"RIFF" + b"\0" * 4096)
    return project


def _t1_policy_payload(**overrides):
    from contentops.media import asr_policy
    payload = {
        "schema": asr_policy.POLICY_SCHEMA,
        "processor": "minimax",
        "purpose": "narration-backcheck",
        "reviewer": "Founder",
        "approved_at": "2026-12-31T00:00:00Z",
        "expires_at": "2027-01-31T00:00:00Z",
        "cost_scope": {"max_requests": 5, "max_audio_bytes": 64 * 1024,
                       "max_cost_units": 600.0},
        "note": "synthetic fixture policy for #583",
    }
    payload.update(overrides)
    return payload


def _t1_seed_policy(project: Path, **overrides):
    from contentops.media import asr_policy
    return asr_policy.write_policy(
        project / asr_policy.POLICY_REL, _t1_policy_payload(**overrides),
        now=_t1_asr_now())


def _t1_asr_body(text: str, segments=None, *, duration=12.5, trace_id="trace-583"):
    payload = {"text": text, "duration": duration, "trace_id": trace_id}
    if segments is not None:
        payload["segments"] = segments
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


class _T1CredentialSpy:
    def __init__(self, value: str = "sk-" + "0" * 32):
        self.calls = 0
        self.value = value

    def __call__(self) -> str:
        self.calls += 1
        return self.value


class _T1FakeOpener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.requests = []

    def __call__(self, request, timeout):
        self.calls.append(request.full_url)
        self.requests.append(request)
        response = (self.responses.pop(0)
                    if len(self.responses) > 1 else self.responses[0])
        if isinstance(response, Exception):
            raise response
        return response


class TranscribeWordsAuthorizedTests(unittest.TestCase):
    """Seam #2: policy-authorized word ASR; zero credential/transport on denial."""

    def test_missing_policy_fails_closed_before_credentials_and_transport(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            project = _t1_asr_project(Path(td))
            creds = _T1CredentialSpy()
            opener = _T1FakeOpener([(200, _t1_asr_body("文本", segments=[
                {"start": 0.1, "end": 0.9, "text": "文本"}]))])
            with self.assertRaises(Exception) as ctx:
                ap.transcribe_words_authorized(
                    project, project / "assets" / "voice" / "narration.wav",
                    credential_loader=creds, transport_opener=opener,
                    now=_t1_asr_now())
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_ASR_UNAUTHORIZED")
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])
            self.assertFalse(
                (project / "receipts" / "asr-usage.json").exists())

    def test_expired_policy_fails_closed_before_credentials(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            project = _t1_asr_project(Path(td))
            from datetime import datetime, timezone
            earlier = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
            from contentops.media import asr_policy
            asr_policy.write_policy(
                project / asr_policy.POLICY_REL,
                _t1_policy_payload(approved_at="2026-12-29T00:00:00Z",
                                   expires_at="2026-12-30T00:00:00Z"),
                now=earlier)
            creds = _T1CredentialSpy()
            opener = _T1FakeOpener([(200, _t1_asr_body("文本"))])
            with self.assertRaises(Exception) as ctx:
                ap.transcribe_words_authorized(
                    project, project / "assets" / "voice" / "narration.wav",
                    credential_loader=creds, transport_opener=opener,
                    now=_t1_asr_now())
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_ASR_UNAUTHORIZED")
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])
            self.assertFalse(
                (project / "receipts" / "asr-usage.json").exists())

    def test_invalid_policy_fails_closed_before_credentials(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            project = _t1_asr_project(Path(td))
            (project / "receipts" / "asr-egress-authorization.json").write_text(
                json.dumps({"schema": "wrong/schema"}), encoding="utf-8")
            creds = _T1CredentialSpy()
            opener = _T1FakeOpener([(200, _t1_asr_body("文本"))])
            with self.assertRaises(Exception) as ctx:
                ap.transcribe_words_authorized(
                    project, project / "assets" / "voice" / "narration.wav",
                    credential_loader=creds, transport_opener=opener,
                    now=_t1_asr_now())
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_ASR_UNAUTHORIZED")
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])

    def test_valid_policy_returns_word_seconds_and_writes_usage_ledger(self):
        ap = _t1_audio_module()
        segments = [
            {"id": 0, "start": 0.1, "end": 1.66, "speaker": "S1", "text": "这一集"},
            {"id": 1, "start": 1.7, "end": 3.2, "speaker": "S1", "text": "讲成本"},
        ]
        with tempfile.TemporaryDirectory() as td:
            project = _t1_asr_project(Path(td))
            _t1_seed_policy(project)
            creds = _T1CredentialSpy()
            opener = _T1FakeOpener([(200, _t1_asr_body(
                "这一集 讲成本", segments=segments, duration=42.5))])
            words = ap.transcribe_words_authorized(
                project, project / "assets" / "voice" / "narration.wav",
                credential_loader=creds, transport_opener=opener,
                now=_t1_asr_now())
            # H2: timestamps are seconds with text, returned directly.
            self.assertEqual(words, [
                {"start": 0.1, "end": 1.66, "text": "这一集"},
                {"start": 1.7, "end": 3.2, "text": "讲成本"},
            ])
            self.assertIsInstance(words[0]["start"], float)
            self.assertEqual(creds.calls, 1)
            self.assertEqual(len(opener.calls), 1)
            request = opener.requests[0]
            body = bytes(request.data or b"")
            self.assertIn(b'timestamp_level', body)
            self.assertIn(b'word', body)
            self.assertIn(b'verbose_json', body)
            self.assertIn(b'asr-1.0', body)
            usage = json.loads(
                (project / "receipts" / "asr-usage.json").read_text(
                    encoding="utf-8"))
            self.assertEqual(usage["schema"], "contentops.asr-usage/v1")
            self.assertEqual(len(usage["grants"]), 1)
            entry = next(iter(usage["grants"].values()))
            self.assertEqual(entry["requests_used"], 1)
            self.assertEqual(entry["attempts"], 1)
            self.assertEqual(entry["cost_units_used"], 0.0)
            self.assertEqual(entry["last_outcome"], "SUCCEEDED")

    def test_exhausted_grant_fails_closed_before_credentials(self):
        ap = _t1_audio_module()
        segments = [{"id": 0, "start": 0.1, "end": 0.9, "text": "文本"}]
        with tempfile.TemporaryDirectory() as td:
            project = _t1_asr_project(Path(td))
            _t1_seed_policy(project, cost_scope={
                "max_requests": 1, "max_audio_bytes": 64 * 1024,
                "max_cost_units": 600.0})
            creds1 = _T1CredentialSpy()
            opener1 = _T1FakeOpener([(200, _t1_asr_body("文本", segments=segments))])
            ap.transcribe_words_authorized(
                project, project / "assets" / "voice" / "narration.wav",
                credential_loader=creds1, transport_opener=opener1,
                now=_t1_asr_now())
            self.assertEqual(creds1.calls, 1)
            creds2 = _T1CredentialSpy()
            opener2 = _T1FakeOpener([(200, _t1_asr_body("文本", segments=segments))])
            with self.assertRaises(Exception) as ctx:
                ap.transcribe_words_authorized(
                    project, project / "assets" / "voice" / "narration.wav",
                    credential_loader=creds2, transport_opener=opener2,
                    now=_t1_asr_now())
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_ASR_UNAUTHORIZED")
            self.assertEqual(creds2.calls, 0)
            self.assertEqual(opener2.calls, [])

    def test_unknown_transport_outcome_writes_reconciliation_and_blocks_retry(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            project = _t1_asr_project(Path(td))
            _t1_seed_policy(project)
            creds = _T1CredentialSpy()
            opener = _T1FakeOpener([TimeoutError("synthetic timeout")])
            with self.assertRaises(Exception) as ctx:
                ap.transcribe_words_authorized(
                    project, project / "assets" / "voice" / "narration.wav",
                    credential_loader=creds, transport_opener=opener,
                    now=_t1_asr_now())
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_ASR_TRANSPORT_UNKNOWN")
            self.assertEqual(creds.calls, 1)
            self.assertEqual(len(opener.calls), 1)
            record = json.loads(
                (project / "receipts" / "asr-reconciliation.json").read_text(
                    encoding="utf-8"))
            self.assertEqual(record["schema"],
                             "contentops.asr-reconciliation/v1")
            self.assertEqual(record["state"], "UNKNOWN")
            self.assertIs(record["requires_reconciliation"], True)
            self.assertIs(record["blind_retry_blocked"], True)
            self.assertEqual(record["transport_error"], "UNAVAILABLE")
            usage = json.loads(
                (project / "receipts" / "asr-usage.json").read_text(
                    encoding="utf-8"))
            entry = next(iter(usage["grants"].values()))
            self.assertEqual(entry["requests_used"], 1)
            self.assertEqual(entry["last_outcome"], "TRANSPORT_ATTEMPT")

            # Blind retry is blocked before any credential or transport call.
            with self.assertRaises(Exception) as ctx2:
                ap.transcribe_words_authorized(
                    project, project / "assets" / "voice" / "narration.wav",
                    credential_loader=creds, transport_opener=opener,
                    now=_t1_asr_now())
            self.assertEqual(getattr(ctx2.exception, "code", None),
                             "V2_ASR_RECONCILIATION_REQUIRED")
            self.assertEqual(creds.calls, 1)
            self.assertEqual(len(opener.calls), 1)

    def test_determinate_transport_error_writes_no_reconciliation(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            project = _t1_asr_project(Path(td))
            _t1_seed_policy(project)
            creds = _T1CredentialSpy()
            opener = _T1FakeOpener([(401, b'{"error": "invalid key"}')])
            with self.assertRaises(Exception) as ctx:
                ap.transcribe_words_authorized(
                    project, project / "assets" / "voice" / "narration.wav",
                    credential_loader=creds, transport_opener=opener,
                    now=_t1_asr_now())
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_ASR_TRANSPORT_FAILED")
            self.assertEqual(creds.calls, 1)
            self.assertFalse(
                (project / "receipts" / "asr-reconciliation.json").exists())
            usage = json.loads(
                (project / "receipts" / "asr-usage.json").read_text(
                    encoding="utf-8"))
            entry = next(iter(usage["grants"].values()))
            self.assertEqual(entry["last_outcome"], "TRANSPORT_ATTEMPT")


    def test_live_transport_resolves_default_loader_and_opener_after_authorization(self):
        ap = _t1_audio_module()
        from contentops.media import asr_minimax
        segments = [{"id": 0, "start": 0.1, "end": 0.9, "text": "文本"}]
        with tempfile.TemporaryDirectory() as td:
            project = _t1_asr_project(Path(td))
            _t1_seed_policy(project)
            original_loader = asr_minimax.env_credential_loader
            original_opener = asr_minimax.default_opener
            creds = _T1CredentialSpy()
            opener = _T1FakeOpener([(200, _t1_asr_body("文本", segments=segments))])
            asr_minimax.env_credential_loader = creds
            asr_minimax.default_opener = opener
            try:
                words = ap.transcribe_words_authorized(
                    project, project / "assets" / "voice" / "narration.wav",
                    allow_live_transport=True, now=_t1_asr_now())
            finally:
                asr_minimax.env_credential_loader = original_loader
                asr_minimax.default_opener = original_opener
            self.assertEqual(words, [{"start": 0.1, "end": 0.9, "text": "文本"}])
            self.assertEqual(creds.calls, 1)
            self.assertEqual(len(opener.calls), 1)

    def test_live_transport_without_policy_never_resolves_default_loader_or_opener(self):
        ap = _t1_audio_module()
        from contentops.media import asr_minimax
        with tempfile.TemporaryDirectory() as td:
            project = _t1_asr_project(Path(td))
            original_loader = asr_minimax.env_credential_loader
            original_opener = asr_minimax.default_opener
            creds = _T1CredentialSpy()
            opener = _T1FakeOpener([(200, _t1_asr_body("文本", segments=[
                {"start": 0.1, "end": 0.9, "text": "文本"}]))])
            asr_minimax.env_credential_loader = creds
            asr_minimax.default_opener = opener
            try:
                with self.assertRaises(Exception) as ctx:
                    ap.transcribe_words_authorized(
                        project, project / "assets" / "voice" / "narration.wav",
                        allow_live_transport=True, now=_t1_asr_now())
            finally:
                asr_minimax.env_credential_loader = original_loader
                asr_minimax.default_opener = original_opener
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_ASR_UNAUTHORIZED")
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])


class PlanScenesLineTimingsTests(unittest.TestCase):
    """Seam #4 (line_timings_s part): exact line durations drive scene bounds."""

    def test_line_timings_drive_scene_boundaries_and_timing_source(self):
        lines = [_line("l1", "第一句", "开场"), _line("l2", "第二句", "画面"),
                 _line("l3", "第三句", "对比")]
        timings = [
            {"start_s": 0.0, "end_s": 1.0, "duration_s": 1.0},
            {"start_s": 1.28, "end_s": 2.78, "duration_s": 1.5},
            {"start_s": 3.06, "end_s": 3.86, "duration_s": 0.8},
        ]
        plan = vc.plan_scenes(lines, line_slots_s=None, assets_by_id={},
                              total_duration_s=3.86, line_timings_s=timings)
        scenes = plan["scenes"]
        self.assertEqual(len(scenes), 3)
        for scene, expected in zip(scenes, timings):
            self.assertEqual(scene["start_s"], expected["start_s"])
            self.assertEqual(scene["end_s"], expected["end_s"])
            self.assertEqual(scene["duration_s"], expected["duration_s"])
            self.assertEqual(scene["timing_source"], "line-duration")

    def test_line_timings_total_mismatch_raises(self):
        lines = [_line("l1", "一", "a"), _line("l2", "二", "b")]
        timings = [{"start_s": 0.0, "end_s": 1.0},
                   {"start_s": 1.0, "end_s": 2.0}]
        with self.assertRaises(ValueError) as ctx:
            vc.plan_scenes(lines, line_slots_s=None, assets_by_id={},
                           total_duration_s=6.0, line_timings_s=timings)
        self.assertIn("V2_LINE_TIMINGS_TOTAL_MISMATCH", str(ctx.exception))

    def test_line_timings_overlap_raises(self):
        lines = [_line("l1", "一", "a"), _line("l2", "二", "b")]
        timings = [{"start_s": 0.0, "end_s": 2.0},
                   {"start_s": 1.5, "end_s": 2.6}]
        with self.assertRaises(ValueError) as ctx:
            vc.plan_scenes(lines, line_slots_s=None, assets_by_id={},
                           total_duration_s=2.6, line_timings_s=timings)
        self.assertIn("V2_LINE_TIMINGS_NOT_MONOTONIC", str(ctx.exception))

    def test_line_timings_too_short_raises(self):
        lines = [_line("l1", "一", "a"), _line("l2", "二", "b")]
        timings = [{"start_s": 0.0, "end_s": 0.3},
                   {"start_s": 0.3, "end_s": 2.0}]
        with self.assertRaises(ValueError) as ctx:
            vc.plan_scenes(lines, line_slots_s=None, assets_by_id={},
                           total_duration_s=2.0, line_timings_s=timings)
        self.assertIn("V2_SLOT_TOO_SHORT", str(ctx.exception))

    def test_line_timings_length_mismatch_raises(self):
        lines = [_line("l1", "一", "a"), _line("l2", "二", "b")]
        with self.assertRaises(ValueError) as ctx:
            vc.plan_scenes(lines, line_slots_s=None, assets_by_id={},
                           total_duration_s=1.0,
                           line_timings_s=[{"start_s": 0.0, "end_s": 1.0}])
        self.assertIn("V2_LINE_TIMINGS_LENGTH_MISMATCH", str(ctx.exception))

    def test_line_timings_require_canonical_start_s_end_s_keys(self):
        lines = [_line("l1", "一", "a")]
        with self.assertRaises(ValueError) as ctx:
            vc.plan_scenes(lines, line_slots_s=None, assets_by_id={},
                           total_duration_s=1.0,
                           line_timings_s=[{"start": 0.0, "end": 1.0}])
        self.assertIn("V2_LINE_TIMINGS_INVALID", str(ctx.exception))


@contextmanager
def _t1_vendor_gsap_stub():
    """Return the pinned vendor gsap path, or a stub file when it is absent.

    CI runners do not install the gitignored pinned HyperFrames
    ``node_modules``; the vendor file is therefore missing there. These
    wiring tests never launch a browser and never assert gsap bytes — they
    only need the composition asset copy to resolve, so when the pinned file
    is absent ``_vendor_gsap_path`` is stubbed to a placeholder file.
    """
    if VENDOR_GSAP is not None:
        yield VENDOR_GSAP
        return
    with tempfile.TemporaryDirectory() as td:
        placeholder = Path(td) / "gsap.min.js"
        placeholder.write_text(
            "/* t1 wiring placeholder: pinned vendor gsap not installed */",
            encoding="utf-8")
        original = vc._vendor_gsap_path
        vc._vendor_gsap_path = lambda repo_root: placeholder
        try:
            yield placeholder
        finally:
            vc._vendor_gsap_path = original


@contextmanager
def _t1_fake_compose_runtime():
    originals = (vc.hyperframes_render, vc.normalize_and_qc_candidate,
                 vc._probe_media_facts, vc._probe_duration)
    calls = {"check": 0, "render": 0}

    def fake_check(composition_dir, *, repo_root=None, runner=None):
        calls["check"] += 1
        return {"state": "OK", "findings": [], "output_tail": "ok"}

    def fake_render(composition_dir, output_mp4, **kwargs):
        calls["render"] += 1
        output_mp4 = Path(output_mp4)
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(FAKE_MP4)
        return {"output_sha256": "render-sha", "duration_s": 12.0}

    try:
        vc.hyperframes_render = SimpleNamespace(
            run_check=fake_check, render_composition=fake_render)
        vc.normalize_and_qc_candidate = lambda *a, **k: {
            "state": "PASS", "audio_qc": {}, "delivery_qc": {"state": "PASS"},
            "visual_qc": {"state": "PASS", "hard_gate": False}}
        vc._probe_media_facts = lambda p: {
            "width": 1080, "height": 1920, "duration_s": 12.0,
            "fps": 30.0, "codec": "h264", "pix_fmt": "yuv420p"}
        vc._probe_duration = lambda p: 12.0
        with _t1_vendor_gsap_stub():
            yield calls
    finally:
        (vc.hyperframes_render, vc.normalize_and_qc_candidate,
         vc._probe_media_facts, vc._probe_duration) = originals


@contextmanager
def _t1_patch_audio(attr, replacement):
    ap = _t1_audio_module()
    original = getattr(ap, attr)
    setattr(ap, attr, replacement)
    try:
        yield
    finally:
        setattr(ap, attr, original)


@contextmanager
def _t1_public_compose_runtime():
    """Fake render + candidate QC at public seams only.

    Never patches private ``vc._probe_duration`` / ``vc._probe_media_facts``:
    the real probe measures the real narration WAV and the fake candidate QC
    reports the measured total as its duration fact. When the pinned vendor
    gsap is not installed (CI), only the file-location lookup
    ``_vendor_gsap_path`` is stubbed to a placeholder; no probe is faked.
    """
    originals = (vc.hyperframes_render, vc.normalize_and_qc_candidate)
    calls = {"check": 0, "render": 0}

    def fake_check(composition_dir, *, repo_root=None, runner=None):
        calls["check"] += 1
        return {"state": "OK", "findings": [], "output_tail": "ok"}

    def fake_render(composition_dir, output_mp4, **kwargs):
        calls["render"] += 1
        output_mp4 = Path(output_mp4)
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(FAKE_MP4)
        return {"output_sha256": "render-sha", "duration_s": 12.0}

    def fake_normalize(path, *, work_dir=None, total_duration_s=None, profile=None):
        return {
            "state": "PASS",
            "facts": {"width": 1080, "height": 1920,
                      "duration_s": float(total_duration_s), "fps": 30.0,
                      "codec": "h264", "pix_fmt": "yuv420p"},
            "audio_qc": {}, "delivery_qc": {"state": "PASS"},
            "visual_qc": {"state": "PASS", "hard_gate": False},
        }

    try:
        vc.hyperframes_render = SimpleNamespace(
            run_check=fake_check, render_composition=fake_render)
        vc.normalize_and_qc_candidate = fake_normalize
        with _t1_vendor_gsap_stub():
            yield calls
    finally:
        vc.hyperframes_render, vc.normalize_and_qc_candidate = originals


_T1_WORDS = [
    _word("第一句旁白", 0.1, 1.2), _word("。", 1.2, 1.3),
    _word("第二句旁白", 1.5, 2.6), _word("。", 2.6, 2.7),
    _word("第三句旁白", 3.0, 4.2), _word("。", 4.2, 4.3),
]


class ComposeT1AudioWiringTests(unittest.TestCase):
    """Compose wiring: DNA voice, line_timings plan input, authorized ASR."""

    def test_default_tts_path_uses_dna_voice_and_line_timings(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            (project / "project.yaml").write_text(
                "account_slug: x-superplay-1024\n", encoding="utf-8")
            narration = tmp / "narration.wav"
            narration.write_bytes(b"narration-bytes")
            timings = [
                {"start_s": 0.0, "end_s": 1.35, "duration_s": 1.35},
                {"start_s": 1.35, "end_s": 2.8, "duration_s": 1.45},
                {"start_s": 2.8, "end_s": 12.0, "duration_s": 9.2},
            ]
            captured = {}

            def fake_build(lines, *, voice, model, work_dir,
                           allow_temporary_voice=False, **kwargs):
                captured.update({
                    "lines": list(lines), "voice": voice, "model": model,
                    "allow_temporary_voice": allow_temporary_voice,
                    "work_dir": Path(work_dir)})
                return {
                    "narration_path": narration, "total_duration_s": 12.0,
                    "line_timings": timings, "voice": voice, "model": model,
                    "source": "minimax-mplan-per-line",
                    "temporary_voice": False,
                }

            with _t1_fake_compose_runtime(), \
                    _t1_patch_audio("build_line_narration", fake_build):
                receipt = vc.compose_project_v2(
                    project, slug="dna", asr_fn=lambda p: list(_T1_WORDS),
                    workers=1, quality="draft")
            self.assertEqual(captured["voice"], "founder_primary_v1")
            self.assertEqual(captured["model"], "speech-2.8-hd")
            self.assertIs(captured["allow_temporary_voice"], False)
            self.assertEqual(captured["work_dir"], project / "work" / "narration-v2")
            self.assertEqual(receipt["tts_source"], "minimax-mplan-per-line")
            self.assertEqual(receipt["timing_source"], "line-duration")
            self.assertEqual(receipt["voice"], "founder_primary_v1")
            self.assertEqual(receipt["narration_model"], "speech-2.8-hd")
            self.assertIs(receipt["temporary_voice"], False)
            self.assertEqual(receipt["line_timings_s"], timings)
            self.assertIs(receipt["production_ready"], False)
            self.assertIs(receipt["publish_authorized"], False)
            saved = json.loads((project / "work" / "v2-composition" / "scenes.json")
                               .read_text(encoding="utf-8"))
            for scene, expected in zip(saved["scenes"], timings):
                self.assertEqual(scene["start_s"], expected["start_s"])
                self.assertEqual(scene["end_s"], expected["end_s"])
                self.assertEqual(scene["timing_source"], "line-duration")

    def test_explicit_voice_and_model_override_dna(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            (project / "project.yaml").write_text(
                "account_slug: x-superplay-1024\n", encoding="utf-8")
            narration = tmp / "narration.wav"
            narration.write_bytes(b"narration-bytes")
            timings = [
                {"start_s": 0.0, "end_s": 1.35, "duration_s": 1.35},
                {"start_s": 1.35, "end_s": 2.8, "duration_s": 1.45},
                {"start_s": 2.8, "end_s": 12.0, "duration_s": 9.2},
            ]
            captured = {}

            def fake_build(lines, *, voice, model, work_dir,
                           allow_temporary_voice=False, **kwargs):
                captured.update({"voice": voice, "model": model,
                                 "allow_temporary_voice": allow_temporary_voice})
                return {
                    "narration_path": narration, "total_duration_s": 12.0,
                    "line_timings": timings, "voice": voice, "model": model,
                    "source": "minimax-mplan-per-line",
                    "temporary_voice": voice != "founder_primary_v1",
                }

            with _t1_fake_compose_runtime(), \
                    _t1_patch_audio("build_line_narration", fake_build):
                receipt = vc.compose_project_v2(
                    project, slug="override", voice="temp_clone_voice",
                    narration_model="speech-2.6-hd", allow_temporary_voice=True,
                    asr_fn=lambda p: list(_T1_WORDS), workers=1, quality="draft")
            self.assertEqual(captured["voice"], "temp_clone_voice")
            self.assertEqual(captured["model"], "speech-2.6-hd")
            self.assertIs(captured["allow_temporary_voice"], True)
            self.assertEqual(receipt["voice"], "temp_clone_voice")
            self.assertEqual(receipt["narration_model"], "speech-2.6-hd")
            self.assertIs(receipt["temporary_voice"], True)

    def test_default_asr_path_runs_real_authorized_live_transport_wiring(self):
        # No monkeypatch of transcribe_words_authorized: compose reaches the
        # real seam #2 function, which must allow live transport and use the
        # injected credential loader / transport opener exactly once.
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            _t1_seed_policy(
                project, expires_at="2099-01-01T00:00:00Z",
                cost_scope={"max_requests": 5,
                            "max_audio_bytes": 4 * 1024 * 1024,
                            "max_cost_units": 600.0})
            narration = _t1_wav(tmp, "narration.wav", 6.0)
            creds = _T1CredentialSpy()
            opener = _T1FakeOpener([(200, _t1_asr_body(
                "第一句旁白 第二句旁白 第三句旁白",
                segments=[
                    {"id": 0, "start": 0.1, "end": 1.2, "text": "第一句旁白"},
                    {"id": 1, "start": 1.5, "end": 2.6, "text": "第二句旁白"},
                    {"id": 2, "start": 3.0, "end": 4.2, "text": "第三句旁白"},
                ], duration=6.0))])
            with _t1_public_compose_runtime():
                receipt = vc.compose_project_v2(
                    project, slug="asr-live",
                    narration_fn=lambda lines, work: narration,
                    asr_credential_loader=creds,
                    asr_transport_opener=opener,
                    workers=1, quality="draft")
            self.assertEqual(receipt["asr_source"],
                             "minimax-asr-1.0-policy-authorized")
            self.assertEqual(receipt["tts_source"], "injected")
            self.assertEqual(receipt["timing_source"], "asr-aligned")
            self.assertEqual(receipt["scene_count"], 3)
            self.assertGreater(receipt["caption_cue_count"], 0)
            self.assertIs(receipt["production_ready"], False)
            self.assertIs(receipt["publish_authorized"], False)
            self.assertEqual(creds.calls, 1)
            self.assertEqual(len(opener.calls), 1)
            body = bytes(opener.requests[0].data or b"")
            self.assertIn(b"timestamp_level", body)
            self.assertIn(b"word", body)
            self.assertIn(b"verbose_json", body)
            self.assertIn(b"asr-1.0", body)
            usage = json.loads(
                (project / "receipts" / "asr-usage.json").read_text(
                    encoding="utf-8"))
            self.assertEqual(usage["schema"], "contentops.asr-usage/v1")
            entry = next(iter(usage["grants"].values()))
            self.assertEqual(entry["last_outcome"], "SUCCEEDED")
            self.assertTrue(
                (project / "work" / "v2-candidates" / "asr-live-candidate.mp4").is_file())
            self.assertFalse((project / "final").exists())
            self.assertIs(receipt["promoted"], False)

    def test_default_asr_path_without_policy_never_reads_credentials_or_transport(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            narration = _t1_wav(tmp, "narration.wav", 6.0)
            creds = _T1CredentialSpy()
            opener = _T1FakeOpener([(200, _t1_asr_body(
                "不应到达", segments=[
                    {"start": 0.1, "end": 0.9, "text": "不应到达"}]))])
            with _t1_public_compose_runtime():
                with self.assertRaises(Exception) as ctx:
                    vc.compose_project_v2(
                        project, slug="asr-denied",
                        narration_fn=lambda lines, work: narration,
                        asr_credential_loader=creds,
                        asr_transport_opener=opener,
                        workers=1, quality="draft")
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_ASR_UNAUTHORIZED")
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])
            self.assertFalse((project / "final" / "asr-denied.mp4").exists())

    def test_alignment_failure_raises_unless_allow_unaligned_slots(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            narration = tmp / "narration.wav"
            narration.write_bytes(b"narration-bytes")
            with _t1_fake_compose_runtime():
                with self.assertRaises(Exception) as ctx:
                    vc.compose_project_v2(
                        project, slug="strict", narration_audio=narration,
                        asr_fn=lambda p: [], workers=1, quality="draft")
                self.assertEqual(getattr(ctx.exception, "code", None),
                                 "V2_ASR_LINE_ALIGN_FAILED")
                self.assertFalse((project / "final" / "strict.mp4").exists())
            with _t1_fake_compose_runtime():
                receipt = vc.compose_project_v2(
                    project, slug="fallback", narration_audio=narration,
                    asr_fn=lambda p: [], allow_unaligned_slots=True,
                    workers=1, quality="draft")
            self.assertEqual(receipt["timing_source"], "length-ratio-fallback")
            self.assertEqual(receipt["line_timings_s"], [
                {"start_s": 0.0, "end_s": 4.0, "duration_s": 4.0},
                {"start_s": 4.0, "end_s": 8.0, "duration_s": 4.0},
                {"start_s": 8.0, "end_s": 12.0, "duration_s": 4.0},
            ])


# ---------------------------------------------------------------------------
# Ticket #584 (Spec #582 T2, seams #4/#5): account DNA visual + caption style,
# fail-closed evidence routing, real storyboard provenance.
# Every test is offline: no network, no paid API, no real TTS/ASR/render.
# ---------------------------------------------------------------------------

from contentops.media import real_source_duration as _rsd  # noqa: E402
from contentops.workflow import copy_review as _copy_review  # noqa: E402


def _dna_doc(slug="x-superplay-1024"):
    path = ROOT / "config" / "accounts" / f"{slug}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _vertical_pill_dna(slug="x-superplay-1024"):
    dna = _dna_doc(slug)
    dna.setdefault("render", {})["canvas"] = {
        "width": 1080, "height": 1920, "orientation": "vertical"}
    dna.setdefault("visual", {}).setdefault("caption_style", {})["theme"] = "pill"
    return dna


def _project_with_dna(tmp: Path, slug="x-superplay-1024") -> Path:
    project = _write_project(tmp)
    (project / "project.yaml").write_text(
        f"account_slug: {slug}\n", encoding="utf-8")
    return project


class AccountDnaVisualTests(unittest.TestCase):
    """Seam #4: account DNA palette reaches plan_scenes card props."""

    def test_load_account_dna_for_project_reads_project_yaml_slug(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _project_with_dna(tmp)
            dna = vc.load_account_dna_for_project(project)
            self.assertIsInstance(dna, dict)
            self.assertEqual(dna.get("slug"), "x-superplay-1024")
            palette = dna["visual"]["motion"]["motion_profile"]["palette"]
            self.assertEqual(palette["bg"], "#F4F2ED")

    def test_load_account_dna_for_project_returns_none_without_known_slug(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bare = tmp / "bare"
            bare.mkdir()
            self.assertIsNone(vc.load_account_dna_for_project(bare))
            unknown = tmp / "unknown"
            unknown.mkdir()
            (unknown / "project.yaml").write_text(
                "account_slug: no-such-account\n", encoding="utf-8")
            self.assertIsNone(vc.load_account_dna_for_project(unknown))

    def test_plan_scenes_writes_dna_palette_into_every_card_template(self):
        dna = _dna_doc()
        palette = dna["visual"]["motion"]["motion_profile"]["palette"]
        rows = [
            {"id": "c1", "narration": "标题句", "caption": "标题",
             "visual_type": "title_card"},
            {"id": "c2", "narration": "对比句", "caption": "对比",
             "visual_type": "annotation", "left_label": "旧", "right_label": "新"},
            {"id": "c3", "narration": "公式句", "caption": "公式",
             "visual_type": "formula_reveal", "terms": ["Q", "K"]},
            {"id": "c4", "narration": "推导句", "caption": "推导",
             "visual_type": "derivation", "shared": "y = f(x)",
             "steps": ["z = W x"]},
        ]
        plan = vc.plan_scenes(rows, line_slots_s=[2.0] * 4, assets_by_id={},
                              total_duration_s=8.0, account_dna=dna)
        self.assertEqual([s["visual_type"] for s in plan["scenes"]],
                         ["title_card", "annotation", "formula_reveal",
                          "derivation"])
        for scene in plan["scenes"]:
            props = scene["overlay_props"]
            self.assertEqual(props["bg_color"], palette["bg"])
            self.assertEqual(props["surface_color"], palette["surface"])
            self.assertEqual(props["text_color"], palette["ink"])
            self.assertEqual(props["sub_color"], palette["sub"])
            self.assertEqual(props["accent_color"], palette["accent"])
            self.assertEqual(props["accent2_color"], palette["accent2"])

    def test_explicit_overlay_props_override_still_wins_over_dna(self):
        dna = _dna_doc()
        rows = [{"id": "o1", "narration": "旁白", "caption": "标题",
                 "visual_type": "title_card",
                 "overlay_props": {"bg_color": "#000000",
                                   "accent_color": "#123456"}}]
        plan = vc.plan_scenes(rows, line_slots_s=[2.0], assets_by_id={},
                              total_duration_s=2.0, account_dna=dna)
        props = plan["scenes"][0]["overlay_props"]
        self.assertEqual(props["bg_color"], "#000000")
        self.assertEqual(props["accent_color"], "#123456")
        self.assertEqual(props["text_color"], "#18232B")

    def test_missing_palette_falls_back_to_visual_accent(self):
        dna = {"slug": "synthetic", "visual": {"accent": "#ABCDEF"}}
        rows = [{"id": "a1", "narration": "旁白", "caption": "标题",
                 "visual_type": "title_card"}]
        plan = vc.plan_scenes(rows, line_slots_s=[2.0], assets_by_id={},
                              total_duration_s=2.0, account_dna=dna)
        props = plan["scenes"][0]["overlay_props"]
        self.assertEqual(props["accent_color"], "#ABCDEF")
        self.assertNotIn("bg_color", props)

        dna2 = {"visual": {"accent": "#001122", "motion": {
            "motion_profile": {"palette": {"bg": "#FFFFFF"}}}}}
        plan2 = vc.plan_scenes(rows, line_slots_s=[2.0], assets_by_id={},
                               total_duration_s=2.0, account_dna=dna2)
        props2 = plan2["scenes"][0]["overlay_props"]
        self.assertEqual(props2["bg_color"], "#FFFFFF")
        self.assertEqual(props2["accent_color"], "#001122")



class StrictEvidenceRoutingTests(unittest.TestCase):
    """Seam #4: fail-closed visual types, asset presence and evidence rights."""

    def _real_asset(self, **overrides):
        asset = {"kind": "image", "path": "assets/shot.png",
                 "repo_path": "assets/shot.png", "type": "REAL_SCREENSHOT",
                 "permission": "OWNED", "generated": False}
        asset.update(overrides)
        return asset

    def test_unknown_visual_type_raises_coded_error(self):
        lines = [_line("u1", "旁白", "标题", visual_type="hologram")]
        with self.assertRaises(ValueError) as ctx:
            vc.plan_scenes(lines, line_slots_s=[2.0], assets_by_id={},
                           total_duration_s=2.0)
        self.assertEqual(getattr(ctx.exception, "code", None),
                         "V2_VISUAL_TYPE_INVALID")
        self.assertIn("V2_VISUAL_TYPE_INVALID", str(ctx.exception))

    def test_explicit_media_without_asset_raises_asset_missing_and_never_borrows(self):
        assets = {"v1": _video_asset()}
        cases = [
            _line("m1", "旁白", "画面", asset_id="missing",
                  visual_type="media"),
            _line("m2", "旁白", "画面", visual_type="media"),
            _line("m3", "旁白", "画面", asset_id="v1", visual_type="media"),
        ]
        for row in cases[:2]:
            with self.assertRaises(ValueError) as ctx:
                vc.plan_scenes([row], line_slots_s=[2.0], assets_by_id=assets,
                               total_duration_s=2.0)
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_ASSET_MISSING")
        with self.assertRaises(ValueError) as ctx:
            vc.plan_scenes(cases[2:], line_slots_s=[2.0],
                           assets_by_id={"v1": {"kind": "", "path": "x.txt"}},
                           total_duration_s=2.0)
        self.assertEqual(getattr(ctx.exception, "code", None),
                         "V2_ASSET_MISSING")

    def test_media_with_explicit_asset_stays_media_and_reports_provenance(self):
        lines = [_line("m4", "旁白", "画面", asset_id="v1")]
        plan = vc.plan_scenes(lines, line_slots_s=[2.0],
                              assets_by_id={"v1": _video_asset()},
                              total_duration_s=2.0)
        scene = plan["scenes"][0]
        self.assertEqual(scene["visual_type"], "media")
        self.assertEqual(scene["evidence_need"], "none")
        self.assertIs(scene["generated"], False)
        self.assertIs(scene["evidence_capable"], False)

    def test_direct_observation_with_generated_asset_raises_evidence_required(self):
        assets = {"g1": {"kind": "video", "path": "assets/g.mp4",
                         "type": "GENERATED", "generated": True,
                         "permission": "CREATED_BY_OWNER"}}
        lines = [{"id": "e1", "narration": "旁白", "caption": "画面",
                  "asset_id": "g1", "visual_type": "media",
                  "evidence_need": "direct_observation"}]
        with self.assertRaises(ValueError) as ctx:
            vc.plan_scenes(lines, line_slots_s=[2.0], assets_by_id=assets,
                           total_duration_s=2.0)
        self.assertEqual(getattr(ctx.exception, "code", None),
                         "V2_EVIDENCE_REQUIRED")

    def test_direct_observation_with_unclassified_asset_raises_evidence_required(self):
        lines = [{"id": "e2", "narration": "旁白", "caption": "画面",
                  "asset_id": "v1", "visual_type": "media",
                  "evidence_need": "direct_observation"}]
        with self.assertRaises(ValueError) as ctx:
            vc.plan_scenes(lines, line_slots_s=[2.0],
                           assets_by_id={"v1": _video_asset()},
                           total_duration_s=2.0)
        self.assertEqual(getattr(ctx.exception, "code", None),
                         "V2_EVIDENCE_REQUIRED")

    def test_direct_observation_with_refused_permission_raises_evidence_required(self):
        assets = {"r1": self._real_asset(permission="REVIEW_PENDING")}
        lines = [{"id": "e3", "narration": "旁白", "caption": "画面",
                  "asset_id": "r1", "visual_type": "media",
                  "evidence_need": "direct_observation"}]
        with self.assertRaises(ValueError) as ctx:
            vc.plan_scenes(lines, line_slots_s=[2.0], assets_by_id=assets,
                           total_duration_s=2.0)
        self.assertEqual(getattr(ctx.exception, "code", None),
                         "V2_EVIDENCE_REQUIRED")

    def test_direct_observation_with_usable_rights_is_evidence_capable(self):
        for permission in ("OWNED", "CREATED_BY_OWNER", "LICENSED"):
            assets = {"r1": self._real_asset(permission=permission)}
            lines = [{"id": "e4", "narration": "旁白", "caption": "画面",
                      "asset_id": "r1", "visual_type": "media",
                      "evidence_need": "direct_observation"}]
            plan = vc.plan_scenes(lines, line_slots_s=[2.0],
                                  assets_by_id=assets, total_duration_s=2.0)
            scene = plan["scenes"][0]
            self.assertEqual(scene["visual_type"], "media")
            self.assertEqual(scene["evidence_need"], "direct_observation")
            self.assertIs(scene["generated"], False, permission)
            self.assertIs(scene["evidence_capable"], True, permission)

    def test_direct_observation_on_a_card_visual_raises_evidence_required(self):
        lines = [{"id": "e5", "narration": "旁白", "caption": "标题",
                  "visual_type": "title_card",
                  "evidence_need": "direct_observation"}]
        with self.assertRaises(ValueError) as ctx:
            vc.plan_scenes(lines, line_slots_s=[2.0], assets_by_id={},
                           total_duration_s=2.0)
        self.assertEqual(getattr(ctx.exception, "code", None),
                         "V2_EVIDENCE_REQUIRED")

    def test_cards_are_generated_and_never_evidence(self):
        rows = [
            {"id": "k1", "narration": "一", "caption": "标题",
             "visual_type": "title_card"},
            {"id": "k2", "narration": "二", "caption": "对比",
             "visual_type": "annotation"},
            {"id": "k3", "narration": "三", "caption": "公式",
             "visual_type": "formula_reveal"},
            {"id": "k4", "narration": "四", "caption": "推导",
             "visual_type": "derivation"},
        ]
        plan = vc.plan_scenes(rows, line_slots_s=[2.0] * 4, assets_by_id={},
                              total_duration_s=8.0)
        for scene in plan["scenes"]:
            self.assertIs(scene["generated"], True, scene["id"])
            self.assertIs(scene["evidence_capable"], False, scene["id"])
            self.assertNotEqual(scene["evidence_need"], "direct_observation",
                                scene["id"])
        self.assertEqual(plan["scenes"][0]["evidence_need"], "none")
        self.assertEqual(plan["scenes"][1]["evidence_need"], "explanation")

    def test_generated_media_scene_is_not_marked_as_evidence(self):
        assets = {"g1": {"kind": "video", "path": "assets/g.mp4",
                         "type": "GENERATED", "generated": True,
                         "permission": "CREATED_BY_OWNER"}}
        lines = [_line("g2", "旁白", "画面", asset_id="g1")]
        plan = vc.plan_scenes(lines, line_slots_s=[2.0], assets_by_id=assets,
                              total_duration_s=2.0)
        scene = plan["scenes"][0]
        self.assertEqual(scene["visual_type"], "media")
        self.assertEqual(scene["evidence_need"], "none")
        self.assertIs(scene["generated"], True)
        self.assertIs(scene["evidence_capable"], False)

    def test_title_alias_card_never_borrows_another_scenes_asset(self):
        lines = [{"id": "t1", "narration": "旁白", "caption": "标题",
                  "visual_type": "title"}]
        plan = vc.plan_scenes(lines, line_slots_s=[2.0],
                              assets_by_id={"v1": _video_asset()},
                              total_duration_s=2.0)
        scene = plan["scenes"][0]
        self.assertEqual(scene["visual_type"], "title_card")
        self.assertIsNone(scene["asset"])
        self.assertIs(scene["evidence_capable"], False)

    def test_real_media_without_declared_need_infers_direct_observation(self):
        assets = {"r1": self._real_asset()}
        lines = [_line("i1", "旁白", "画面", asset_id="r1")]
        plan = vc.plan_scenes(lines, line_slots_s=[2.0], assets_by_id=assets,
                              total_duration_s=2.0)
        scene = plan["scenes"][0]
        self.assertEqual(scene["visual_type"], "media")
        self.assertEqual(scene["evidence_need"], "direct_observation")
        self.assertIs(scene["generated"], False)
        self.assertIs(scene["evidence_capable"], True)

    def test_conflicting_type_and_source_type_are_fail_closed_at_plan(self):
        combos = [
            {"type": "GENERATED", "source_type": "real_screenshot"},
            {"type": "real_screenshot", "source_type": "generated"},
        ]
        for combo in combos:
            asset = {"kind": "image", "path": "assets/shot.png",
                     "permission": "OWNED", **combo}
            direct = [{"id": "c1", "narration": "旁白", "caption": "画面",
                       "asset_id": "a1", "visual_type": "media",
                       "evidence_need": "direct_observation"}]
            with self.assertRaises(ValueError) as ctx:
                vc.plan_scenes(direct, line_slots_s=[2.0],
                               assets_by_id={"a1": asset},
                               total_duration_s=2.0)
            self.assertEqual(getattr(ctx.exception, "code", None),
                             "V2_EVIDENCE_REQUIRED", combo)
            media = [{"id": "c2", "narration": "旁白", "caption": "画面",
                      "asset_id": "a1", "visual_type": "media"}]
            plan = vc.plan_scenes(media, line_slots_s=[2.0],
                                  assets_by_id={"a1": asset},
                                  total_duration_s=2.0)
            scene = plan["scenes"][0]
            self.assertIs(scene["generated"], True, combo)
            self.assertIs(scene["evidence_capable"], False, combo)
            self.assertEqual(scene["evidence_need"], "none", combo)
            sb = vc.build_storyboard_from_plan(plan, total_duration_s=2.0)
            shot = sb["shots"][0]
            self.assertNotIn(shot["source_type"], _rsd.REAL_SOURCE_KINDS,
                             combo)
            self.assertIs(shot["generated"], True, combo)
            self.assertIs(shot["evidence_capable"], False, combo)

    def test_unknown_evidence_need_falls_back_to_type_inference(self):
        rows = [
            {"id": "x1", "narration": "旁白", "caption": "画面",
             "asset_id": "r1", "visual_type": "media",
             "evidence_need": "custom_freeform_need"},
            {"id": "x2", "narration": "旁白", "caption": "对比",
             "visual_type": "annotation", "evidence_need": "另一个未知值"},
            {"id": "x3", "narration": "旁白", "caption": "标题",
             "visual_type": "title_card", "evidence_need": "whatever"},
        ]
        plan = vc.plan_scenes(rows, line_slots_s=[2.0] * 3,
                              assets_by_id={"r1": self._real_asset()},
                              total_duration_s=6.0)
        self.assertEqual([s["evidence_need"] for s in plan["scenes"]],
                         ["direct_observation", "explanation", "none"])

    def test_provenance_spellings_agree_with_real_measure(self):
        from contentops.media.claim_coverage import CAPTURE_SPELLINGS
        real_cases = []
        for spelling in sorted(CAPTURE_SPELLINGS):
            real_cases.append({"type": spelling.upper()})
            real_cases.append({"type": spelling.replace("_", "-").upper()})
        non_real_cases = [
            {"type": "SCREENSHOT"},
            {"type": "DOCUMENT"},
            {"type": "CAPTURE"},
            {"type": "GENERATED"},
            {"type": "title_card"},
            {"type": "GENERATED", "source_type": "real_screenshot"},
            {"type": "real_screenshot", "source_type": "generated"},
        ]
        cases = ([(extra, True) for extra in real_cases]
                 + [(extra, False) for extra in non_real_cases])
        for extra, expected_real in cases:
            asset = {"kind": "image", "path": "assets/shot.png",
                     "permission": "OWNED", **extra}
            manifest = {"assets": [
                {"id": "a1", "path": "assets/shot.png",
                 "permission": "OWNED", **extra}]}
            rows = [{"id": "p1", "narration": "画面", "caption": "画面",
                     "asset_id": "a1", "visual_type": "media"}]
            plan = vc.plan_scenes(rows, line_slots_s=[5.0],
                                  assets_by_id={"a1": asset},
                                  total_duration_s=5.0)
            scene = plan["scenes"][0]
            sb = vc.build_storyboard_from_plan(plan, total_duration_s=5.0)
            shot = sb["shots"][0]
            result = _rsd.measure(sb, output_duration_s=5.0,
                                  assets=manifest)
            self.assertNotEqual(result["state"], _rsd.BLOCKED, extra)
            self.assertEqual(
                result["real_seconds"], 5.0 if expected_real else 0.0, extra)
            self.assertIs(scene["evidence_capable"], expected_real, extra)
            self.assertIs(shot["evidence_capable"], expected_real, extra)
            if expected_real:
                self.assertIn(shot["source_type"], _rsd.REAL_SOURCE_KINDS,
                              extra)
            else:
                self.assertNotIn(shot["source_type"], _rsd.REAL_SOURCE_KINDS,
                                 extra)

    def test_lenient_mode_degrades_to_card_without_borrowing_or_raising(self):
        lines = [_line("l1", "旁白", "画面", asset_id="missing",
                       visual_type="media")]
        plan = vc.plan_scenes(lines, line_slots_s=[2.0],
                              assets_by_id={"v1": _video_asset()},
                              total_duration_s=2.0, strict_assets=False)
        scene = plan["scenes"][0]
        self.assertEqual(scene["visual_type"], "title_card")
        self.assertIsNone(scene["asset"])
        unknown = [{"id": "l2", "narration": "旁白", "caption": "标题",
                    "visual_type": "hologram"}]
        plan2 = vc.plan_scenes(unknown, line_slots_s=[2.0], assets_by_id={},
                               total_duration_s=2.0, strict_assets=False)
        self.assertEqual(plan2["scenes"][0]["visual_type"], "title_card")



def _cap_css(html):
    start = html.index(".cap {")
    return html[start:html.index("}", start)]


def _cue_inner(html, cid):
    match = _re.search(rf'<div class="cap" id="caption-cue-{cid}">(.*?)</div>', html)
    if match is None:
        raise AssertionError(f"caption cue {cid} not found")
    return match.group(1)


@_NEEDS_VENDOR_GSAP
class DnaCaptionStyleTests(unittest.TestCase):
    """Seam #4: light-pill captions, contrast-safe highlight, safe wrapping."""

    def _compose(self, tmp, *, dna=None, cues=None, layout=None, rows=None,
                 caption=None):
        if dna is not None and (dna.get("render") or {}).get("canvas", {}).get("orientation") == "horizontal":
            dna = json.loads(json.dumps(dna))
            dna["render"]["canvas"] = {
                "width": 1080, "height": 1920, "orientation": "vertical"}
            dna.setdefault("visual", {}).setdefault("caption_style", {})["theme"] = "pill"
        narration = tmp / "narration.mp3"
        narration.write_bytes(b"n")
        rows = rows or [{"id": "c1", "narration": "旁白句", "caption": "标题",
                         "visual_type": "title_card"}]
        plan = vc.plan_scenes(rows, line_slots_s=[3.0] * len(rows),
                              assets_by_id={}, total_duration_s=3.0 * len(rows),
                              account_dna=dna)
        if caption is None:
            caption = {
                "layout": layout or {"bottom_px": 680, "font_size_px": 76},
                "cue_count": len(cues or []),
                "cues": cues or [
                    {"id": "c1", "start": 0.2, "end": 2.0, "text": "浅底字幕"}],
            }
        out_dir = tmp / "comp"
        vc.build_composition(plan, caption_track=caption,
                             narration_rel=str(narration),
                             total_duration_s=3.0 * len(rows), out_dir=out_dir,
                             repo_root=ROOT, account_dna=dna)
        return (out_dir / "index.html").read_text(encoding="utf-8")

    def test_cap_uses_light_pill_and_dna_ink_not_white_text(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            dna = _dna_doc()
            html = self._compose(tmp, dna=dna)
            css = _cap_css(html)
            self.assertIn("background:rgba(255,255,255,0.92)", css)
            self.assertIn("border-radius:12px", css)
            self.assertIn("color:#18232B", css)
            self.assertNotIn("color:#FFFFFF", css)
            self.assertNotIn("text-shadow", css)
            self.assertIn("left:120px;width:656px", css)
            self.assertNotIn("840px", css)
            self.assertIn("Noto Sans CJK SC", css)
            bottom = int(_re.search(r"bottom:(\d+)px", css).group(1))
            self.assertGreaterEqual(1920 - bottom, 288)
            self.assertLessEqual(1920 - bottom, 1248)
            # the rendered card itself carries the DNA palette, not dark navy
            self.assertIn("background:#F4F2ED", html)
            self.assertIn("color:#18232B", html)
            self.assertNotIn("background:#101822", html)

    def test_rendered_cards_use_dna_palette_colors(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            dna = _dna_doc()
            rows = [
                {"id": "a1", "narration": "对比句", "caption": "对比",
                 "visual_type": "annotation", "left_label": "旧",
                 "right_label": "新", "note": "备注"},
                {"id": "f1", "narration": "公式句", "caption": "标题",
                 "visual_type": "formula_reveal", "terms": ["Q", "K"],
                 "highlight_indices": [0]},
                {"id": "d1", "narration": "推导句", "caption": "推导",
                 "visual_type": "derivation", "shared": "y = f(x)",
                 "steps": ["z = W x"]},
            ]
            html = self._compose(tmp, dna=dna, rows=rows)
            self.assertIn("background:#F4F2ED", html)
            self.assertIn("background:#FFFFFF", html)
            self.assertIn("border-left:8px solid #C4DCE3", html)
            self.assertIn("border-left:8px solid #087FA6", html)
            self.assertIn("border-left:10px solid #087FA6", html)
            self.assertIn("color:#5C6970", html)
            self.assertIn("color:#087FA6", html)
            self.assertIn("color:#18232B", html)
            self.assertNotIn("background:#101822", html)

    def test_caption_without_dna_is_still_legible_on_light_pill(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            html = self._compose(tmp, dna=None)
            css = _cap_css(html)
            self.assertIn("background:rgba(255,255,255,0.92)", css)
            self.assertNotIn("color:#FFFFFF", css)
            color = _re.search(r"color:(#[0-9A-Fa-f]{6})", css).group(1)
            self.assertGreaterEqual(
                vc.wcag_contrast_ratio(color, vc.caption_substrate_hex()), 4.5)
            self.assertIn("left:120px;width:656px", css)
            # independent WCAG reference values
            self.assertAlmostEqual(
                vc.wcag_contrast_ratio("#000000", "#FFFFFF"), 21.0, places=1)
            self.assertAlmostEqual(
                vc.wcag_contrast_ratio("#FFFFFF", "#FFFFFF"), 1.0, places=3)

    def test_caption_highlight_contrast_meets_wcag(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            dna = _dna_doc()
            rows = [{"id": "h1", "narration": "核心要点", "caption": "标题",
                     "visual_type": "title_card", "highlight_terms": ["核心"]}]
            cues = [{"id": "h1", "start": 0.2, "end": 2.0, "text": "核心要点"}]
            html = self._compose(tmp, dna=dna, rows=rows, cues=cues)
            inner = _cue_inner(html, "h1")
            match = _re.search(
                r'<span style="color:(#[0-9A-Fa-f]{6});font-weight:800">核心</span>',
                inner)
            self.assertIsNotNone(match, inner)
            span_color = match.group(1)
            self.assertGreaterEqual(
                vc.wcag_contrast_ratio(span_color, vc.caption_substrate_hex()),
                4.5)
            self.assertNotEqual(span_color.upper(), "#FFFFFF")
            self.assertNotEqual(span_color.upper(), "#38BDF8")
            self.assertNotIn("#38BDF8", html)
            text_color = _re.search(
                r"color:(#[0-9A-Fa-f]{6})", _cap_css(html)).group(1)
            self.assertNotEqual(span_color.upper(), text_color.upper(),
                                "highlight must stay visibly distinct from text")

            dna2 = {"visual": {"caption_style": {
                "highlight": "#0A3D62", "primary": "#111111"},
                "accent": "#38BDF8"}}
            with tempfile.TemporaryDirectory() as td2:
                tmp2 = Path(td2)
                html2 = self._compose(tmp2, dna=dna2, rows=rows, cues=cues)
                inner2 = _cue_inner(html2, "h1")
                self.assertIn("color:#0A3D62", inner2)

    def test_caption_wraps_long_cue_within_chars_and_pixel_budget(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            dna = _dna_doc()
            long_text = "字" * 40
            evil = "前<br>后<script>alert(1)</script>"
            cues = [
                {"id": "long", "start": 0.2, "end": 1.5, "text": long_text},
                {"id": "evil", "start": 1.6, "end": 2.8, "text": evil},
            ]
            html = self._compose(tmp, dna=dna, cues=cues)
            css = _cap_css(html)
            font_px = int(_re.search(r"font-size:(\d+)px", css).group(1))
            inner = _cue_inner(html, "long")
            lines = inner.split("<br>")
            self.assertGreaterEqual(len(lines), 3)
            for line in lines:
                self.assertLessEqual(len(line), 18)
                self.assertLessEqual(
                    tpl.measure_text_width_px(line, font_px), 656)
            self.assertEqual("".join(lines), long_text)

            evil_inner = _cue_inner(html, "evil")
            self.assertNotIn("<script", evil_inner)
            self.assertNotIn("<em>", evil_inner)
            self.assertIn("&lt;br&gt;", evil_inner)
            self.assertIn("&lt;script&gt;", evil_inner)
            evil_lines = evil_inner.split("<br>")
            self.assertEqual(evil_lines[0], "前&lt;br&gt;后",
                             "user text must never inject a line break")
            self.assertEqual(html.count("<script"), 2)

    def test_caption_max_chars_comes_from_dna_caption_style(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            dna = {"visual": {"caption_style": {
                "font": "Noto Sans CJK SC", "max_chars_per_line": 6,
                "primary": "#202B31"}, "accent": "#38BDF8"}}
            cues = [{"id": "c1", "start": 0.2, "end": 2.0, "text": "字" * 20}]
            html = self._compose(tmp, dna=dna, cues=cues)
            lines = _cue_inner(html, "c1").split("<br>")
            self.assertGreaterEqual(len(lines), 4)
            for line in lines:
                self.assertLessEqual(len(line), 6)

    def test_caption_bottom_is_clamped_into_official_safe_zone(self):
        results = {}
        for bottom_in in (100, 1700, 680):
            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                html = self._compose(
                    tmp, dna=_dna_doc(),
                    layout={"bottom_px": bottom_in, "font_size_px": 76})
                css = _cap_css(html)
                bottom = int(_re.search(r"bottom:(\d+)px", css).group(1))
                font_px = int(_re.search(r"font-size:(\d+)px", css).group(1))
                results[bottom_in] = bottom
                self.assertLessEqual(1920 - bottom, 1248, bottom_in)
                top_estimate = 1920 - bottom - (font_px * 1.3 + 20)
                self.assertGreaterEqual(top_estimate, 287.9, bottom_in)
        self.assertGreaterEqual(results[100], 672)
        self.assertLessEqual(results[1700], 1513)

    def test_overwide_caption_font_shrinks_but_never_below_40px(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            html = self._compose(
                tmp, dna=_dna_doc(),
                layout={"bottom_px": 680, "font_size_px": 700},
                cues=[{"id": "c1", "start": 0.2, "end": 2.0, "text": "字"}])
            css = _cap_css(html)
            font_px = int(_re.search(r"font-size:(\d+)px", css).group(1))
            self.assertLess(font_px, 700)
            self.assertGreaterEqual(font_px, 40)
            self.assertLessEqual(
                tpl.measure_text_width_px("字", font_px), 656)



class StoryboardProvenanceTests(unittest.TestCase):
    """Seam #5: storyboard provenance measured by real ``real_source_duration``."""

    TIMINGS_A = [
        {"start_s": 0.0, "end_s": 4.0},
        {"start_s": 4.0, "end_s": 7.0},
        {"start_s": 7.0, "end_s": 10.0},
    ]
    TIMINGS_B = [
        {"start_s": 0.0, "end_s": 4.6},
        {"start_s": 4.6, "end_s": 8.1},
        {"start_s": 8.1, "end_s": 12.5},
    ]

    def _assets(self, **real_overrides):
        real = {"kind": "image", "path": "assets/real-shot.png",
                "repo_path": "assets/real-shot.png",
                "type": "REAL_SCREENSHOT", "permission": "OWNED",
                "generated": False}
        real.update(real_overrides)
        return {
            "real-shot": real,
            "gen-clip": {"kind": "video", "path": "assets/gen-clip.mp4",
                         "repo_path": "assets/gen-clip.mp4",
                         "type": "GENERATED_VIDEO", "generated": True,
                         "permission": "CREATED_BY_OWNER"},
        }

    def _manifest(self, **real_overrides):
        real = {"id": "real-shot", "type": "REAL_SCREENSHOT",
                "repo_path": "assets/real-shot.png", "permission": "OWNED",
                "generated": False}
        real.update(real_overrides)
        return {"assets": [
            real,
            {"id": "gen-clip", "type": "GENERATED_VIDEO",
             "repo_path": "assets/gen-clip.mp4",
             "permission": "CREATED_BY_OWNER", "generated": True},
        ]}

    def _plan(self, timings, **real_overrides):
        rows = [
            {"id": "s1", "narration": "真实画面", "caption": "证据",
             "asset_id": "real-shot", "visual_type": "media"},
            {"id": "s2", "narration": "标题卡", "caption": "标题",
             "visual_type": "title_card"},
            {"id": "s3", "narration": "生成动效", "caption": "生成",
             "asset_id": "gen-clip"},
        ]
        return vc.plan_scenes(rows, line_slots_s=None,
                              assets_by_id=self._assets(**real_overrides),
                              total_duration_s=timings[-1]["end_s"],
                              line_timings_s=timings)

    def _storyboard(self, timings=None, **real_overrides):
        timings = timings or self.TIMINGS_A
        plan = self._plan(timings, **real_overrides)
        return vc.build_storyboard_from_plan(
            plan, account_dna=_dna_doc(),
            total_duration_s=timings[-1]["end_s"],
            narration_rel="assets/voice/narration.wav")

    def test_storyboard_shots_cover_plan_and_real_seconds_are_exact(self):
        sb = self._storyboard()
        self.assertEqual(sb["size"], "1080x1920")
        self.assertEqual(sb["narration"], "assets/voice/narration.wav")
        self.assertEqual(sb["engine"], "hyperframes")
        self.assertEqual(sb["provenance"]["account_slug"], "x-superplay-1024")
        plan = self._plan(self.TIMINGS_A)
        shots = sb["shots"]
        self.assertEqual(len(shots), len(plan["scenes"]))
        self.assertEqual([s["id"] for s in shots], ["s1", "s2", "s3"])
        self.assertEqual([s["shot_id"] for s in shots], ["s1", "s2", "s3"])
        for shot, scene in zip(shots, plan["scenes"]):
            self.assertEqual(shot["start"], scene["start_s"])
            self.assertEqual(shot["end"], scene["end_s"])
            self.assertEqual(shot["duration_s"], scene["duration_s"])
            self.assertNotIn("duration", shot)
            self.assertTrue(shot.get("source"))
        real, card, gen = shots
        self.assertEqual(real["source_type"], "real_screenshot")
        self.assertIn(real["source_type"], _rsd.REAL_SOURCE_KINDS)
        self.assertIs(real["generated"], False)
        self.assertIs(real["evidence_capable"], True)
        self.assertIs(card["generated"], True)
        self.assertIs(card["evidence_capable"], False)
        self.assertIn(card["source_type"], _rsd.NON_REAL_SOURCE_KINDS)
        self.assertIs(gen["generated"], True)
        self.assertIs(gen["evidence_capable"], False)
        self.assertNotIn(gen["source_type"], _rsd.REAL_SOURCE_KINDS)

        result = _rsd.measure(sb, output_duration_s=10.0,
                              assets=self._manifest())
        self.assertEqual(result["state"], _rsd.FAIL)
        self.assertIs(result["ok"], False)
        self.assertEqual(result["real_seconds"], 4.0)
        self.assertEqual(result["real_source_duration_ratio"],
                         round(4.0 / 10.0, 4))
        passing = _rsd.measure(sb, output_duration_s=10.0,
                               assets=self._manifest(), min_ratio=0.4)
        self.assertEqual(passing["state"], _rsd.PASS)
        self.assertIs(passing["ok"], True)
        self.assertEqual(passing["real_seconds"], 4.0)
        reals = [iv for iv in result["intervals"] if iv["real"]]
        self.assertEqual([iv["shot_id"] for iv in reals], ["s1"])

    def test_pure_cards_are_never_counted_as_real(self):
        rows = [
            {"id": "k1", "narration": "一", "caption": "标题",
             "visual_type": "title_card"},
            {"id": "k2", "narration": "二", "caption": "对比",
             "visual_type": "annotation"},
            {"id": "k3", "narration": "三", "caption": "公式",
             "visual_type": "formula_reveal"},
            {"id": "k4", "narration": "四", "caption": "推导",
             "visual_type": "derivation"},
        ]
        timings = [{"start_s": 0.0, "end_s": 2.0}, {"start_s": 2.0, "end_s": 4.0},
                   {"start_s": 4.0, "end_s": 6.0}, {"start_s": 6.0, "end_s": 8.0}]
        plan = vc.plan_scenes(rows, assets_by_id={}, total_duration_s=8.0,
                              line_timings_s=timings)
        sb = vc.build_storyboard_from_plan(plan, account_dna=None,
                                           total_duration_s=8.0)
        self.assertEqual(sb["narration"], "")
        self.assertNotIn("account_slug", sb["provenance"])
        for shot in sb["shots"]:
            self.assertIn(shot["source_type"], _rsd.NON_REAL_SOURCE_KINDS)
            self.assertNotIn(shot["source_type"], _rsd.REAL_SOURCE_KINDS)
            self.assertIs(shot["generated"], True)
            self.assertIs(shot["evidence_capable"], False)
            self.assertTrue(shot["source"])
        result = _rsd.measure(sb, output_duration_s=8.0,
                              assets={"assets": []})
        self.assertEqual(result["real_seconds"], 0.0)
        self.assertEqual(result["real_source_duration_ratio"], 0.0)
        self.assertEqual(result["state"], _rsd.FAIL)
        self.assertFalse(any(iv["real"] for iv in result["intervals"]))

    def test_source_type_is_static_when_measured_timings_change(self):
        first = self._storyboard(self.TIMINGS_A)
        second = self._storyboard(self.TIMINGS_B)
        self.assertEqual(
            [s["source_type"] for s in first["shots"]],
            [s["source_type"] for s in second["shots"]])
        self.assertNotEqual(first["shots"][0]["end"],
                            second["shots"][0]["end"])

    def test_copy_fingerprint_is_stable_when_measured_timings_update(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            (project / "script").mkdir(parents=True)
            board = project / "script" / "storyboard.json"
            board.write_text(json.dumps(self._storyboard(self.TIMINGS_A),
                                        ensure_ascii=False), encoding="utf-8")
            initial = _copy_review.copy_fingerprint(project)
            board.write_text(json.dumps(self._storyboard(self.TIMINGS_B),
                                        ensure_ascii=False), encoding="utf-8")
            updated = _copy_review.copy_fingerprint(project)
            self.assertEqual(initial, updated,
                             "measured start/end updates must not stale copy review")
            tampered = json.loads(board.read_text(encoding="utf-8"))
            card_index = next(i for i, s in enumerate(tampered["shots"])
                              if s["source_type"] in _rsd.NON_REAL_SOURCE_KINDS)
            tampered["shots"][card_index]["source_type"] = "real_screenshot"
            board.write_text(json.dumps(tampered, ensure_ascii=False),
                             encoding="utf-8")
            self.assertNotEqual(updated, _copy_review.copy_fingerprint(project),
                                "provenance edits must invalidate the review")

    def test_licensed_screen_recording_maps_to_capture_spelling(self):
        assets = {"rec": {"kind": "video", "path": "assets/rec.mp4",
                          "repo_path": "assets/rec.mp4",
                          "type": "SCREEN_RECORDING", "permission": "LICENSED",
                          "generated": False}}
        rows = [{"id": "r1", "narration": "录屏", "caption": "录屏",
                 "asset_id": "rec", "visual_type": "media"}]
        plan = vc.plan_scenes(rows, line_slots_s=[5.0], assets_by_id=assets,
                              total_duration_s=5.0)
        sb = vc.build_storyboard_from_plan(plan, total_duration_s=5.0)
        shot = sb["shots"][0]
        self.assertEqual(shot["source_type"], "screen_recording")
        self.assertIn(shot["source_type"], _rsd.REAL_SOURCE_KINDS)
        self.assertIs(shot["generated"], False)
        self.assertIs(shot["evidence_capable"], True)
        manifest = {"assets": [{"id": "rec", "type": "SCREEN_RECORDING",
                                "repo_path": "assets/rec.mp4",
                                "permission": "LICENSED",
                                "generated": False}]}
        result = _rsd.measure(sb, output_duration_s=5.0, assets=manifest)
        self.assertEqual(result["state"], _rsd.PASS)
        self.assertEqual(result["real_seconds"], 5.0)

    def test_real_type_without_usable_rights_is_never_credited(self):
        plan = self._plan(self.TIMINGS_A, permission="REVIEW_PENDING")
        scene = plan["scenes"][0]
        self.assertIs(scene["evidence_capable"], False)
        self.assertNotEqual(scene["evidence_need"], "direct_observation")
        sb = vc.build_storyboard_from_plan(
            plan, total_duration_s=10.0,
            narration_rel="assets/voice/narration.wav")
        self.assertIs(sb["shots"][0]["evidence_capable"], False)
        result = _rsd.measure(sb, output_duration_s=10.0,
                              assets=self._manifest(permission="REVIEW_PENDING"))
        self.assertEqual(result["state"], _rsd.BLOCKED)
        self.assertIs(result["ok"], False)
        self.assertNotIn("real_seconds", result)

    def test_origin_only_asset_manifest_matches_storyboard_source(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            (project / "script").mkdir(parents=True)
            (project / "sources").mkdir(parents=True)
            origin = "projects/demo/assets/real-shot.png"
            assets = {"real-shot": {"kind": "image", "origin": origin,
                                    "type": "REAL_SCREENSHOT",
                                    "permission": "OWNED"}}
            rows = [{"id": "o1", "narration": "真实画面", "caption": "证据",
                     "asset_id": "real-shot", "visual_type": "media"}]
            plan = vc.plan_scenes(rows, line_slots_s=[5.0],
                                  assets_by_id=assets, total_duration_s=5.0)
            sb = vc.build_storyboard_from_plan(plan, total_duration_s=5.0)
            self.assertEqual(sb["shots"][0]["source"], origin)
            (project / "script" / "storyboard.json").write_text(
                json.dumps(sb, ensure_ascii=False), encoding="utf-8")
            manifest = {"assets": [{"id": "real-shot", "origin": origin,
                                    "type": "REAL_SCREENSHOT",
                                    "permission": "OWNED"}]}
            (project / "sources" / "assets.json").write_text(
                json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            result = _rsd.check(project, output_duration_s=5.0)
            self.assertNotEqual(result["state"], _rsd.BLOCKED, result)
            self.assertEqual(result["real_seconds"], 5.0)
            self.assertEqual(result["state"], _rsd.PASS)

    def test_build_storyboard_rejects_empty_or_invalid_input(self):
        with self.assertRaises(ValueError):
            vc.build_storyboard_from_plan({"scenes": []},
                                          total_duration_s=5.0)
        plan = self._plan(self.TIMINGS_A)
        with self.assertRaises(ValueError):
            vc.build_storyboard_from_plan(plan, total_duration_s=0.0)
        with self.assertRaises(ValueError):
            vc.build_storyboard_from_plan(plan, total_duration_s=-1.0)
        with self.assertRaises(ValueError):
            vc.build_storyboard_from_plan("not-a-plan", total_duration_s=5.0)



class DurationPolicyCheckTests(unittest.TestCase):
    """Seam #4: DNA duration target window is reported, never a blocking gate."""

    def test_in_window_is_pass(self):
        result = vc.duration_policy_check(52.0, _dna_doc())
        self.assertEqual(result["target_window_s"], [45, 60])
        self.assertEqual(result["actual_duration_s"], 52.0)
        self.assertEqual(result["duration_policy"], "PER_VIDEO_FLEXIBLE")
        self.assertEqual(result["state"], "PASS")
        self.assertIs(result.get("blocking"), False)

    def test_outside_window_is_advisory_for_flexible_policy(self):
        result = vc.duration_policy_check(12.0, _dna_doc())
        self.assertEqual(result["state"], "ADVISORY")
        self.assertIs(result.get("blocking"), False)
        fi = _dna_doc("x-superplay-future-intelligence")
        inside = vc.duration_policy_check(35.0, fi)
        self.assertEqual(inside["target_window_s"], [30, 300])
        self.assertEqual(inside["duration_policy"], "PER_VIDEO_FLEXIBLE")
        self.assertEqual(inside["state"], "PASS")
        outside = vc.duration_policy_check(400.0, fi)
        self.assertEqual(outside["state"], "ADVISORY")

    def test_missing_window_is_not_declared(self):
        result = vc.duration_policy_check(12.0, None)
        self.assertEqual(result["state"], "NOT_DECLARED")
        self.assertIsNone(result["target_window_s"])
        self.assertEqual(result["actual_duration_s"], 12.0)
        synthetic = {"slug": "x", "narrative": {"mode": "RESULT_FIRST"}}
        self.assertEqual(
            vc.duration_policy_check(12.0, synthetic)["state"], "NOT_DECLARED")


@_NEEDS_VENDOR_GSAP
class ComposeT2DnaWiringTests(unittest.TestCase):
    """Seam #4: compose_project_v2 loads DNA and records duration policy."""

    def test_compose_loads_dna_palette_and_records_duration_policy(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _project_with_dna(tmp)
            narration = _t1_wav(tmp, "narration.wav", 6.0)
            with _t1_public_compose_runtime():
                receipt = vc.compose_project_v2(
                    project, slug="dna-t2", narration_audio=narration,
                    asr_fn=lambda p: list(_T1_WORDS), workers=1, quality="draft")
            policy = receipt["duration_policy_check"]
            self.assertEqual(policy["target_window_s"], [45, 60])
            self.assertEqual(policy["actual_duration_s"],
                             receipt["total_duration_s"])
            self.assertAlmostEqual(receipt["total_duration_s"], 6.0, delta=0.05)
            self.assertEqual(policy["duration_policy"], "PER_VIDEO_FLEXIBLE")
            self.assertEqual(policy["state"], "ADVISORY")
            self.assertIs(policy.get("blocking"), False)
            scenes = json.loads(
                (project / "work" / "v2-composition" / "scenes.json")
                .read_text(encoding="utf-8"))
            by_id = {s["id"]: s for s in scenes["scenes"]}
            for sid in ("l1", "l3"):
                self.assertEqual(by_id[sid]["overlay_props"]["bg_color"],
                                 "#F4F2ED")
                self.assertEqual(by_id[sid]["overlay_props"]["text_color"],
                                 "#18232B")
            media = by_id["l2"]
            self.assertEqual(media["visual_type"], "media")
            self.assertIs(media["generated"], True)
            self.assertIs(media["evidence_capable"], False)
            self.assertEqual(media["asset"].get("repo_path"), "assets/shot.mp4")
            html = (project / "work" / "v2-composition" / "index.html").read_text(
                encoding="utf-8")
            css = _cap_css(html)
            self.assertIn("background:transparent;", css)
            self.assertIn("color:#18232B", css)
            self.assertNotIn("color:#FFFFFF", css)
            self.assertIn('data-width="1920" data-height="1080"', html)
            self.assertIn("background:#F4F2ED", html)
            self.assertTrue(
                (project / "work" / "v2-candidates" / "dna-t2-candidate.mp4").is_file())
            self.assertFalse((project / "final").exists())
            self.assertIs(receipt["promoted"], False)

    def test_compose_without_dna_records_not_declared(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            narration = _t1_wav(tmp, "narration.wav", 6.0)
            with _t1_public_compose_runtime():
                receipt = vc.compose_project_v2(
                    project, slug="no-dna", narration_audio=narration,
                    asr_fn=lambda p: list(_T1_WORDS), workers=1, quality="draft")
            policy = receipt["duration_policy_check"]
            self.assertEqual(policy["state"], "NOT_DECLARED")
            self.assertIsNone(policy["target_window_s"])
            self.assertEqual(policy["actual_duration_s"],
                             receipt["total_duration_s"])
            self.assertAlmostEqual(receipt["total_duration_s"], 6.0, delta=0.05)


@_NEEDS_VENDOR_GSAP
class ComposeCaptionSceneScopingIntegrationTests(unittest.TestCase):
    """#585 defect 1: the composed track is scoped to scene boundaries."""

    def test_composed_caption_track_never_crosses_scene_boundaries(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _write_project(tmp)
            narration = _t1_wav(tmp, "narration.wav", 6.0)
            # No gap and no sentence punctuation between lines 1 and 2, so the
            # unscoped track merges them into one cue that crosses the line
            # (scene) boundary -- the real "串句" defect.
            words = [
                _word("第一句旁白", 0.1, 1.2), _word("第二句旁白", 1.3,2.4),
                _word("第三句旁白", 2.6, 3.8),
            ]
            with _t1_public_compose_runtime():
                receipt = vc.compose_project_v2(
                    project, slug="scoped", narration_audio=narration,
                    asr_fn=lambda p: words, workers=1, quality="draft")
            comp_dir = project / "work" / "v2-composition"
            track = json.loads((comp_dir / "caption-track.json").read_text(
                encoding="utf-8"))
            scenes_doc = json.loads((comp_dir / "scenes.json").read_text(
                encoding="utf-8"))
            scenes = scenes_doc["scenes"]
            bounds = [(s["start_s"], s["end_s"]) for s in scenes]
            raw = ct.build_caption_track(list(words))
            raw_crosses = any(
                not any(a <= c["start"] and c["end"] <= b for a, b in bounds)
                for c in raw["cues"])
            self.assertTrue(raw_crosses,
                            "fixture must exercise an unscoped crossing cue")
            cues = track["cues"]
            self.assertEqual(track["cue_count"], len(cues))
            self.assertEqual(receipt["caption_cue_count"], len(cues))
            for cue in cues:
                self.assertGreater(cue["end"], cue["start"])
                self.assertTrue(
                    any(a <= cue["start"] and cue["end"] <= b
                        for a, b in bounds),
                    f"cue crosses a scene boundary: {cue} / {bounds}")
                self.assertFalse(
                    ("第一句" in cue["text"]) and ("第二句" in cue["text"]),
                    f"caption bleed between scenes: {cue['text']}")
            for prev, nxt in zip(cues, cues[1:]):
                self.assertGreaterEqual(nxt["start"], prev["end"])
            self.assertEqual(
                "".join(c["text"] for c in cues).replace(" ", ""),
                "".join(c["text"] for c in raw["cues"]).replace(" ", ""))
            html = (comp_dir / "index.html").read_text(encoding="utf-8")
            self.assertEqual(html.count('id="caption-cue-'), len(cues))


# ---------------------------------------------------------------------------
# caption font fit, gapped scene attribution and scoping idempotence (#582)
# ---------------------------------------------------------------------------

class CaptionFontFitEquivalenceTests(unittest.TestCase):
    """Unique-character measurement must match the naive per-character scan."""

    @staticmethod
    def _naive_fit(base_font_px, texts):
        font_px = max(vc.CAPTION_MIN_FONT_PX, int(base_font_px))
        while font_px > vc.CAPTION_MIN_FONT_PX:
            widest = 0
            for text in texts:
                for ch in str(text or ""):
                    if ch.isspace():
                        continue
                    widest = max(widest, tpl.measure_text_width_px(ch, font_px))
            if widest <= vc.CAPTION_MAX_TEXT_WIDTH_PX:
                break
            shrunk = int(font_px * vc.CAPTION_MAX_TEXT_WIDTH_PX / max(1, widest))
            font_px = max(vc.CAPTION_MIN_FONT_PX, min(font_px - 1, shrunk))
        return font_px

    def test_unique_character_fit_matches_naive_reference(self):
        import random
        rng = random.Random(20270101)
        alphabet = list("字幕中测试内容标题ABCxyz0123456789,.!?;:-()[]") + [
            " ", "！", "。", "", "\t", "字"]
        for base in (40, 48, 76, 120, 200, 1000):
            for _ in range(10):
                texts = ["".join(rng.choice(alphabet)
                                 for _ in range(rng.randint(0, 14)))
                         for _ in range(rng.randint(0, 5))]
                if rng.random() < 0.2:
                    texts.append(None)
                with self.subTest(base=base, texts=texts):
                    got = vc._fit_caption_font_px(base, texts)
                    want = self._naive_fit(base, texts)
                    self.assertEqual(got, want)
                    self.assertGreaterEqual(got, vc.CAPTION_MIN_FONT_PX)
                    self.assertLessEqual(got, max(vc.CAPTION_MIN_FONT_PX, base))

    def test_empty_whitespace_and_minimum_font_are_stable(self):
        for base in (40, 76, 700):
            self.assertEqual(vc._fit_caption_font_px(base, []),
                             max(vc.CAPTION_MIN_FONT_PX, base))
            self.assertEqual(
                vc._fit_caption_font_px(base, ["", "   ", None, " \t "]),
                max(vc.CAPTION_MIN_FONT_PX, base))
        self.assertEqual(vc._fit_caption_font_px(40, ["字" * 40]),
                         vc.CAPTION_MIN_FONT_PX)
        self.assertEqual(vc._fit_caption_font_px(700, ["字"]),
                         self._naive_fit(700, ["字"]))

    def test_lane_config_font_and_wrapping_match_naive_fit(self):
        cues = [
            {"id": "c1", "text": "超长字幕测试内容AB"},
            {"id": "c2", "text": "短句"},
        ]
        lane = vc._caption_lane_config(None, cues, 76)
        self.assertEqual(lane["font_size_px"],
                         self._naive_fit(76, [c["text"] for c in cues]))
        self.assertIn("c1", lane["wrapped"])
        self.assertIn("c2", lane["wrapped"])
        self.assertEqual("".join(lane["wrapped"]["c1"]), cues[0]["text"])


class CaptionSceneGapScopingTests(unittest.TestCase):
    """Gapped (TTS pause) timelines attribute gap tokens to the preceding scene."""

    def test_token_midpoint_in_gap_attaches_to_preceding_scene(self):
        scenes = _scene_bounds((0.0, 1.0), (1.2, 2.0), (2.2, 3.0))
        track = {
            "schema": "contentops.caption-track/v1",
            "cues": [{
                "id": "c1", "start": 0.0, "end": 1.0, "text": "AB",
                "tokens": [{"text": "A", "from": 0.0, "to": 0.4},
                           {"text": "B", "from": 1.05, "to": 1.25}],
            }],
        }
        out = vc.scope_caption_track_to_scenes(track, scenes)
        self.assertEqual([c["text"] for c in out["cues"]], ["AB"])
        self.assertEqual([(c["start"], c["end"]) for c in out["cues"]],
                         [(0.0, 1.0)])
        self.assertTrue(all(c["end"] <= 1.0 for c in out["cues"]))
        self.assertEqual(
            vc._scene_index_for_time([(0.0, 1.0), (1.2, 2.0), (2.2, 3.0)], 1.1), 0)

    def test_exact_boundary_belongs_to_the_next_scene(self):
        bounds = [(0.0, 1.0), (1.0, 2.0)]
        self.assertEqual(vc._scene_index_for_time(bounds, 1.0), 1)
        self.assertEqual(vc._scene_index_for_time(bounds, 0.999), 0)
        scenes = _scene_bounds((0.0, 1.0), (1.0, 2.0))
        track = {"cues": [{
            "id": "c1", "start": 0.8, "end": 1.2, "text": "甲乙",
            "tokens": [{"text": "甲", "from": 0.8, "to": 0.95},
                       {"text": "乙", "from": 1.0, "to": 1.15}],
        }]}
        out = vc.scope_caption_track_to_scenes(track, scenes)
        self.assertEqual([(c["text"], c["start"], c["end"])
                          for c in out["cues"]],
                         [("甲", 0.8, 1.0), ("乙", 1.0, 1.2)])

    def test_tiny_overlap_keeps_first_match(self):
        bounds = [(0.0, 1.0000005), (1.0, 2.0)]
        self.assertEqual(vc._scene_index_for_time(bounds, 1.0), 0)
        self.assertEqual(vc._scene_index_for_time(bounds, 1.0000005), 1)
        self.assertEqual(vc._scene_index_for_time([(0.0, 1.0)], -1.0), 0)
        self.assertEqual(
            vc._scene_index_for_time([(0.0, 1.0), (2.0, 3.0)], 9.0), 1)

    def test_gap_and_outside_times_never_jump_to_the_final_scene(self):
        bounds = [(0.0, 1.0), (1.2, 2.0), (2.2, 3.0)]
        self.assertEqual(vc._scene_index_for_time(bounds, 1.0), 0)
        self.assertEqual(vc._scene_index_for_time(bounds, 1.1), 0)
        self.assertEqual(vc._scene_index_for_time(bounds, 1.2), 1)
        self.assertEqual(vc._scene_index_for_time(bounds, 2.0), 1)
        self.assertEqual(vc._scene_index_for_time(bounds, 2.1), 1)
        self.assertEqual(vc._scene_index_for_time(bounds, 2.2), 2)
        self.assertEqual(vc._scene_index_for_time(bounds, 5.0), 2)

    def test_randomized_scoping_invariants_and_idempotence(self):
        import random
        rng = random.Random(20270101)
        alphabet = list("一二三四五六七八九十甲乙丙丁ABCDEF")
        for case in range(40):
            gapped = case % 2 == 1
            scenes = []
            cursor = 0.0
            for index in range(rng.randint(1, 5)):
                if gapped and index:
                    cursor = round(cursor + rng.choice([0.05, 0.1, 0.2, 0.3]), 2)
                length = rng.choice([0.3, 0.5, 0.8, 1.0, 1.2, 1.5])
                scenes.append({"id": f"s{index}", "start_s": cursor,
                               "end_s": round(cursor + length, 2)})
                cursor = round(cursor + length, 2)
            total = scenes[-1]["end_s"]
            cues = []
            cursor_time = 0.0
            for cue_index in range(rng.randint(1, 3)):
                remaining = round(total - cursor_time, 2)
                if remaining < 0.25:
                    break
                text = "".join(rng.choice(alphabet)
                               for _ in range(rng.randint(1, 6)))
                cue_start = round(cursor_time, 2)
                cue_end = round(min(total, cue_start + min(
                    remaining, rng.choice([0.3, 0.5, 0.8]))), 2)
                if cue_end <= cue_start:
                    break
                span = (cue_end - cue_start) / len(text)
                tokens = [{"text": ch,
                           "from": round(cue_start + i * span, 3),
                           "to": round(cue_start + (i + 1) * span, 3)}
                          for i, ch in enumerate(text)]
                cues.append({"id": f"c{cue_index}", "start": cue_start,
                             "end": cue_end, "text": text, "tokens": tokens})
                cursor_time = round(
                    cue_end + rng.choice([0.0, 0.05, 0.1, 0.2]), 2)
            track = {"schema": "contentops.caption-track/v1",
                     "layout": {"bottom_px": 680, "font_size_px": 76},
                     "cues": cues}
            with self.subTest(case=case, scenes=scenes, cues=cues):
                first = vc.scope_caption_track_to_scenes(track, scenes)
                bounds = [(s["start_s"], s["end_s"]) for s in scenes]
                self.assertEqual("".join(c["text"] for c in first["cues"]),
                                 "".join(c["text"] for c in cues))
                ids = [c["id"] for c in first["cues"]]
                self.assertEqual(ids,
                                 [f"cue-{i:03d}" for i in range(1, len(ids) + 1)])
                for prev, nxt in zip(first["cues"], first["cues"][1:]):
                    self.assertGreaterEqual(nxt["start"], prev["end"])
                for cue in first["cues"]:
                    self.assertGreater(cue["end"], cue["start"])
                    self.assertTrue(any(s <= cue["start"] and cue["end"] <= e
                                        for s, e in bounds), (cue, bounds))
                second = vc.scope_caption_track_to_scenes(first, scenes)
                self.assertEqual(second, first)

# ---------------------------------------------------------------------------
# T1 (#597): 16:9 canvas unlock + project-local custom_scene injection
# ---------------------------------------------------------------------------

class CanvasAndCustomSceneTests(unittest.TestCase):
    """16:9 canvas precedence and fail-closed project-local custom scenes."""

    @staticmethod
    def _write_scene(project: Path, rel: str, doc: dict) -> None:
        target = project / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(doc, ensure_ascii=False),
                          encoding="utf-8")

    @staticmethod
    def _custom_plan(scene_files, *, slots=None):
        slots = list(slots or [2.0] * len(scene_files))
        rows = [
            {"id": f"s{index + 1}", "narration": f"定制画面{index + 1}",
             "caption": f"定制画面{index + 1}",
             "visual_type": "custom_scene", "scene_file": scene_file}
            for index, scene_file in enumerate(scene_files)
        ]
        return vc.plan_scenes(rows, line_slots_s=slots, assets_by_id={},
                              total_duration_s=round(sum(slots), 3))

    def test_resolve_canvas_defaults_and_precedence(self):
        self.assertEqual(vc.resolve_canvas(), (1080, 1920))
        self.assertEqual(
            vc.resolve_canvas(account_dna={
                "render": {"canvas": {"width": 1920, "height": 1080}}}),
            (1920, 1080))
        self.assertEqual(
            vc.resolve_canvas(
                account_dna={
                    "render": {"canvas": {"width": 1920, "height": 1080}}},
                script_doc={"canvas": "9:16"}),
            (1080, 1920))
        self.assertEqual(
            vc.resolve_canvas(script_doc={"canvas": "16:9"}),
            (1920, 1080))
        with self.assertRaises(vc.V2PlanError) as ctx:
            vc.resolve_canvas(
                script_doc={"canvas": {"width": 800, "height": 600}})
        self.assertEqual(ctx.exception.code, "V2_CANVAS_INVALID")

    def test_horizontal_16x9_plan_storyboard_and_composition(self):
        plan = vc.plan_scenes(
            [{"id": "s1", "narration": "宽屏测试", "caption": "宽屏测试",
              "visual_type": "title_card"}],
            line_slots_s=[4.0], assets_by_id={}, total_duration_s=4.0,
            canvas=(1920, 1080))
        self.assertEqual(
            plan["canvas"],
            {"width": 1920, "height": 1080, "orientation": "horizontal"})
        sb = vc.build_storyboard_from_plan(plan, total_duration_s=4.0)
        self.assertEqual(sb["size"], "1920x1080")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            narration = tmp / "narration.wav"
            narration.write_bytes(b"fake-narration")
            out_dir = tmp / "comp"
            caption = ct.build_caption_track([_word("宽屏", 0.2, 0.8)])
            with _t1_vendor_gsap_stub():
                vc.build_composition(
                    plan, caption_track=caption, narration_rel=str(narration),
                    total_duration_s=4.0, out_dir=out_dir, repo_root=ROOT)
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn('data-width="1920"', html)
            self.assertIn('data-height="1080"', html)
            self.assertIn("width:1920px;height:1080px", html)
            self.assertIn("width:1680px", html)

    def test_custom_scene_plan_and_evidence_fail_closed(self):
        rows = [
            {"id": "s1", "narration": "定制画面一", "caption": "定制一",
             "visual_type": "custom_scene",
             "scene_file": "scenes/intro.json"},
            {"id": "s2", "narration": "定制画面二", "caption": "定制二",
             "visual_type": "custom", "scene_file": "scenes/beat2.html"},
        ]
        plan = vc.plan_scenes(rows, line_slots_s=[2.0, 2.0], assets_by_id={},
                              total_duration_s=4.0)
        scenes = plan["scenes"]
        self.assertEqual([s["visual_type"] for s in scenes],
                         ["custom_scene", "custom_scene"])
        self.assertEqual([s["scene_file"] for s in scenes],
                         ["scenes/intro.json", "scenes/beat2.html"])
        for scene in scenes:
            self.assertIs(scene["generated"], True)
            self.assertIs(scene["evidence_capable"], False)
        sb = vc.build_storyboard_from_plan(plan, total_duration_s=4.0)
        for shot in sb["shots"]:
            self.assertEqual(shot["source_type"], "custom_scene")
            self.assertIs(shot["generated"], True)
            self.assertIs(shot["evidence_capable"], False)
        with self.assertRaises(vc.V2PlanError) as ctx:
            vc.plan_scenes(
                [{"id": "e1", "narration": "证据画面", "caption": "证据",
                  "visual_type": "custom_scene",
                  "scene_file": "scenes/intro.json",
                  "evidence_need": "direct_observation"}],
                line_slots_s=[2.0], assets_by_id={}, total_duration_s=2.0,
                strict_assets=True)
        self.assertEqual(ctx.exception.code, "V2_EVIDENCE_REQUIRED")

    def test_load_custom_scene_templates_json_and_html_fragments(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = tmp / "proj"
            (project / "scenes").mkdir(parents=True)
            (project / "scenes" / "pic.png").write_bytes(b"fake-pic-png")
            self._write_scene(project, "scenes/intro.json", {
                "html": ('<div class="clip" id="{{scene_id}}" '
                         'data-start="{{start_s}}" '
                         'data-duration="{{duration_s}}" '
                         'data-track-index="10">Hello</div>'),
                "js": ['tl.to("#{{scene_id}}", '
                       '{opacity:1, duration:0.3}, {{start_s}});'],
                "css": "#{{scene_id}} { color: #EEF2F6; }",
                "assets": ["scenes/pic.png"],
            })
            (project / "scenes" / "beat2.html").write_text(
                '<div class="clip" id="{{scene_id}}" '
                'data-start="{{start_s}}" data-duration="{{duration_s}}" '
                'data-track-index="11">Beat Two</div>',
                encoding="utf-8")
            (project / "scenes" / "beat2.js").write_text(
                'tl.from("#{{scene_id}}", {opacity:0, duration:0.2}, '
                '{{start_s}});', encoding="utf-8")
            (project / "scenes" / "beat2.css").write_text(
                "#{{scene_id}} { color: #F4F2ED; }", encoding="utf-8")

            plan = self._custom_plan(
                ["scenes/intro.json", "scenes/beat2.html"],
                slots=[2.5, 3.5])
            templates = vc.load_custom_scene_templates(project, plan)
            self.assertEqual(set(templates), {"s1", "s2"})

            intro_tpl = templates["s1"]
            self.assertIn('id="s1"', intro_tpl["html"])
            self.assertIn('data-duration="2.5"', intro_tpl["html"])
            self.assertIn('data-track-index="10"', intro_tpl["html"])
            self.assertIn("Hello", intro_tpl["html"])
            self.assertNotIn("{{", intro_tpl["html"])
            intro_js = "\n".join(intro_tpl["js"])
            self.assertIn('"#s1"', intro_js)
            self.assertIn("opacity:1", intro_js)
            self.assertIn("duration:0.3", intro_js)
            self.assertNotIn("{{", intro_js)
            self.assertIn("#s1 { color: #EEF2F6; }", intro_tpl["css"])
            self.assertNotIn("{{", intro_tpl["css"])
            asset_paths = intro_tpl["asset_paths"]
            self.assertEqual(len(asset_paths), 1)
            self.assertEqual(Path(asset_paths[0]).name, "pic.png")
            self.assertEqual(Path(asset_paths[0]).resolve(),
                             (project / "scenes" / "pic.png").resolve())

            beat2_tpl = templates["s2"]
            self.assertIn('id="s2"', beat2_tpl["html"])
            self.assertIn('data-start="2.5"', beat2_tpl["html"])
            self.assertIn('data-duration="3.5"', beat2_tpl["html"])
            self.assertIn("Beat Two", beat2_tpl["html"])
            self.assertNotIn("{{", beat2_tpl["html"])
            beat2_js = "\n".join(beat2_tpl["js"])
            self.assertIn(
                'tl.from("#s2", {opacity:0, duration:0.2}, 2.5);', beat2_js)
            self.assertNotIn("{{", beat2_js)
            self.assertIn("#s2 { color: #F4F2ED; }", beat2_tpl["css"])
            self.assertNotIn("{{", beat2_tpl["css"])
            self.assertEqual(list(beat2_tpl.get("asset_paths") or []), [])

            narration = tmp / "narration.wav"
            narration.write_bytes(b"fake-narration")
            out_dir = tmp / "comp"
            caption = ct.build_caption_track([_word("定制", 0.2, 0.8)])
            with _t1_vendor_gsap_stub():
                vc.build_composition(
                    plan, caption_track=caption, narration_rel=str(narration),
                    total_duration_s=6.0, out_dir=out_dir, repo_root=ROOT,
                    scene_templates_map=templates)
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn('id="s1"', html)
            self.assertIn("Hello", html)
            self.assertIn('data-track-index="10"', html)
            self.assertIn('tl.to("#s1", {opacity:1, duration:0.3}, ', html)
            self.assertIn("#s1 { color: #EEF2F6; }", html)
            self.assertIn('id="s2"', html)
            self.assertIn("Beat Two", html)
            self.assertIn('data-start="2.5"', html)
            self.assertIn(
                'tl.from("#s2", {opacity:0, duration:0.2}, 2.5);', html)
            self.assertIn("#s2 { color: #F4F2ED; }", html)
            copied = out_dir / "assets" / "pic.png"
            self.assertTrue(copied.is_file())
            self.assertEqual(copied.read_bytes(), b"fake-pic-png")

    def test_load_custom_scene_templates_fail_closed_security(self):
        safe_doc = {
            "html": ('<div class="clip" id="{{scene_id}}" '
                     'data-start="{{start_s}}" '
                     'data-duration="{{duration_s}}" '
                     'data-track-index="10">ok</div>'),
            "js": ['tl.to("#{{scene_id}}", '
                   '{opacity:1, duration:0.3}, {{start_s}});'],
            "css": "#{{scene_id}} { color: #EEF2F6; }",
        }
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = tmp / "proj"
            (project / "scenes").mkdir(parents=True)
            # An existing file outside the project is still refused.
            (tmp / "outside.json").write_text(
                json.dumps(safe_doc, ensure_ascii=False), encoding="utf-8")
            escape_plan = self._custom_plan(["../outside.json"])
            with self.assertRaises(vc.V2PlanError) as ctx:
                vc.load_custom_scene_templates(project, escape_plan)
            self.assertEqual(ctx.exception.code,
                             "V2_CUSTOM_SCENE_PATH_ESCAPE")

            missing_plan = self._custom_plan(["scenes/nope.json"])
            with self.assertRaises(vc.V2PlanError) as ctx:
                vc.load_custom_scene_templates(project, missing_plan)
            self.assertEqual(ctx.exception.code, "V2_CUSTOM_SCENE_MISSING")

            unsafe_cases = [
                ("remote-url", {
                    "html": '<div class="clip" id="{{scene_id}}" '
                            'data-start="{{start_s}}" '
                            'data-duration="{{duration_s}}" '
                            'data-track-index="10">'
                            '<a href="https://cdn.example.com/x.js">x</a>'
                            '</div>'}),
                ("script-tag", {
                    "html": '<div class="clip" id="{{scene_id}}" '
                            'data-start="{{start_s}}" '
                            'data-duration="{{duration_s}}" '
                            'data-track-index="10">'
                            '<script>alert(1)</script></div>'}),
                ("random", {
                    "js": ['tl.to("#{{scene_id}}", '
                           '{opacity: Math.random()}, {{start_s}});']}),
                ("infinite-repeat", {
                    "js": ['tl.to("#{{scene_id}}", '
                           '{opacity:1, repeat: -1}, {{start_s}});']}),
            ]
            for label, override in unsafe_cases:
                with self.subTest(case=label):
                    doc = dict(safe_doc)
                    doc.update(override)
                    self._write_scene(project, "scenes/bad.json", doc)
                    bad_plan = self._custom_plan(["scenes/bad.json"])
                    with self.assertRaises(vc.V2PlanError) as ctx:
                        vc.load_custom_scene_templates(project, bad_plan)
                    self.assertEqual(ctx.exception.code,
                                     "V2_CUSTOM_SCENE_UNSAFE")

    def test_render_v2_candidate_wires_canvas_and_custom_scene(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = tmp / "proj"
            (project / "script").mkdir(parents=True)
            (project / "scenes").mkdir(parents=True)
            (project / "assets").mkdir()
            script = {
                "schema": "contentops.m5-script/v1",
                "language": "zh-CN",
                "canvas": "16:9",
                "lines": [
                    {"id": "s1", "claim": None, "narration": "宽屏旁白",
                     "caption": "宽屏旁白", "visual_type": "custom_scene",
                     "scene_file": "scenes/s1.json"},
                ],
            }
            (project / "script" / "script.json").write_text(
                json.dumps(script, ensure_ascii=False), encoding="utf-8")
            self._write_scene(project, "scenes/s1.json", {
                "html": ('<div class="clip" id="{{scene_id}}" '
                         'data-start="{{start_s}}" '
                         'data-duration="{{duration_s}}" '
                         'data-track-index="10">CUSTOM-SCENE-MARKER</div>'),
                "js": ['tl.to("#{{scene_id}}", '
                       '{opacity:1, duration:0.3}, {{start_s}});'],
                "css": "#{{scene_id}} { color: #EEF2F6; }",
            })
            narration = tmp / "narration.wav"
            narration.write_bytes(b"fake-narration")

            calls = {}

            def fake_check(composition_dir, *, repo_root=None, runner=None):
                calls["check_dir"] = Path(composition_dir)
                return {"state": "OK", "findings": [], "output_tail": "ok"}

            def fake_render(composition_dir, output_mp4, **kwargs):
                output_mp4 = Path(output_mp4)
                output_mp4.parent.mkdir(parents=True, exist_ok=True)
                output_mp4.write_bytes(FAKE_MP4)
                return {"output_sha256": "render-sha", "duration_s": 4.0}

            originals = (vc.hyperframes_render, vc._probe_duration)
            try:
                vc.hyperframes_render = SimpleNamespace(
                    run_check=fake_check, render_composition=fake_render)
                vc._probe_duration = lambda p: 4.0
                with _t1_vendor_gsap_stub():
                    result = vc._render_v2_candidate(
                        project, slug="t1",
                        narration_fn=lambda lines, work: narration,
                        asr_fn=lambda p: [_word("宽屏旁白", 0.2, 2.0)],
                        workers=1, quality="draft")
            finally:
                vc.hyperframes_render, vc._probe_duration = originals

            comp_dir = project / "work" / "v2-composition"
            self.assertEqual(calls["check_dir"], comp_dir)
            self.assertEqual(
                result["plan"]["canvas"],
                {"width": 1920, "height": 1080, "orientation": "horizontal"})
            html = (comp_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn('data-width="1920" data-height="1080"', html)
            self.assertIn("CUSTOM-SCENE-MARKER", html)
            self.assertIn('id="s1"', html)
            self.assertIn('tl.to("#s1", {opacity:1, duration:0.3}, ', html)
            self.assertIn("#s1 { color: #EEF2F6; }", html)
            self.assertTrue(Path(result["candidate"]).is_file())

    def test_review_fixes_asset_rewrite_missing_custom_and_strict_ints(self):
        # 1. Float/bool canvas dimensions fail closed with V2_CANVAS_INVALID.
        for bad in ({"width": 1920.9, "height": 1080},
                    {"width": True, "height": 1080}, [1920.5, 1080]):
            with self.assertRaises(vc.V2PlanError) as ctx:
                vc.resolve_canvas(script_doc={"canvas": bad})
            self.assertEqual(ctx.exception.code, "V2_CANVAS_INVALID")

        # 2. Empty scene_file and missing custom template both fail closed.
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            proj = tmp / "proj"
            (proj / "scenes").mkdir(parents=True)
            empty_plan = vc.plan_scenes(
                [{"id": "s1", "narration": "空定制", "caption": "空定制",
                  "visual_type": "custom_scene"}],
                line_slots_s=[2.0], assets_by_id={}, total_duration_s=2.0)
            with self.assertRaises(vc.V2PlanError) as ctx:
                vc.load_custom_scene_templates(proj, empty_plan)
            self.assertEqual(ctx.exception.code, "V2_CUSTOM_SCENE_MISSING")

            narration = tmp / "narr.wav"
            narration.write_bytes(b"fake")
            cap = ct.build_caption_track([_word("空定制", 0.1, 0.8)])
            with _t1_vendor_gsap_stub():
                with self.assertRaises(vc.V2PlanError) as ctx:
                    vc.build_composition(
                        empty_plan, caption_track=cap,
                        narration_rel=str(narration), total_duration_s=2.0,
                        out_dir=tmp / "comp-miss", repo_root=ROOT)
            self.assertEqual(ctx.exception.code, "V2_CUSTOM_SCENE_MISSING")

            # 3. Declared asset path inside HTML/CSS is rewritten to assets/<copied>.
            (proj / "scenes" / "hero.png").write_bytes(b"png-bytes")
            self._write_scene(proj, "scenes/with_img.json", {
                "html": ('<div class="clip" id="{{scene_id}}" '
                         'data-start="{{start_s}}" '
                         'data-duration="{{duration_s}}" data-track-index="10">'
                         '<img src="scenes/hero.png"></div>'),
                "js": ['tl.to("#{{scene_id}}", {opacity:1}, {{start_s}});'],
                "css": '#{{scene_id}} { background: url("./scenes/hero.png"); }',
                "assets": ["scenes/hero.png"],
            })
            img_plan = self._custom_plan(["scenes/with_img.json"])
            tpls = vc.load_custom_scene_templates(proj, img_plan)
            out_dir = tmp / "comp-img"
            with _t1_vendor_gsap_stub():
                vc.build_composition(
                    img_plan, caption_track=cap, narration_rel=str(narration),
                    total_duration_s=2.0, out_dir=out_dir, repo_root=ROOT,
                    scene_templates_map=tpls)
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn('src="assets/hero.png"', html)
            self.assertIn('url("assets/hero.png")', html)
            self.assertNotIn("scenes/hero.png", html)
            self.assertTrue((out_dir / "assets" / "hero.png").is_file())


# ---------------------------------------------------------------------------
# T2 (#598): virtual camera staging + caption themes
# ---------------------------------------------------------------------------

class VirtualCameraAndCaptionThemeTests(unittest.TestCase):
    """Virtual camera staging, caption themes and fail-closed validation."""

    _PNG = b"\x89PNG\r\n\x1a\nfake"

    @staticmethod
    def _assets(*ids):
        return {aid: {"kind": "image", "path": f"assets/{aid}.png",
                      "type": "REAL_SCREENSHOT", "generated": False,
                      "permission": "OWNED"} for aid in ids}

    @staticmethod
    def _vc_line(vspec, *, visual_type="media", asset_id="a",
                 line_id="s1"):
        row = {"id": line_id, "narration": "看画面内容", "caption": "画面",
               "visual_type": visual_type, "virtual_camera": vspec}
        if asset_id:
            row["asset_id"] = asset_id
        return row

    @staticmethod
    def _tag(html, element_id):
        match = _re.search(
            rf'<[^>]*\bid="{_re.escape(element_id)}"[^>]*>', html)
        return match.group(0) if match else ""

    @staticmethod
    def _tween_lines(html, selector):
        return [line for line in html.splitlines()
                if "tl." in line and selector in line]

    def _compose(self, tmp, *, name="comp", account_dna=None, layout=None,
                 text="原理说明", terms=("原理",)):
        narration = tmp / "narr.wav"
        narration.write_bytes(b"fake")
        plan = vc.plan_scenes(
            [{"id": "s1", "narration": text, "caption": text,
              "visual_type": "title_card"}],
            line_slots_s=[3.0], assets_by_id={}, total_duration_s=3.0,
            canvas=(1920, 1080), account_dna=account_dna)
        caption = ct.build_caption_track([_word(text, 0.2, 2.6)])
        caption["layout"] = {**(caption.get("layout") or {}),
                             **(layout or {})}
        out_dir = tmp / name
        with _t1_vendor_gsap_stub():
            vc.build_composition(
                plan, caption_track=caption, narration_rel=str(narration),
                total_duration_s=3.0, out_dir=out_dir, repo_root=ROOT,
                highlight_terms=list(terms), account_dna=account_dna)
        html = (out_dir / "index.html").read_text(encoding="utf-8")
        track = json.loads((out_dir / "caption-track.json").read_text(
            encoding="utf-8"))
        return html, track

    def test_virtual_camera_zoom_pan_and_focus_boxes_emit_non_clip_tweens(self):
        lines = [{
            "id": "s1", "narration": "看仓库星标", "caption": "看仓库星标",
            "asset_id": "gh", "visual_type": "media",
            "virtual_camera": {
                "stage_style": "dark-3d",
                "steps": [{"at_s": 0.4, "duration_s": 1.2,
                           "zoom_to": 1.35,
                           "pan_to": {"x": -120, "y": -60},
                           "origin": [65, 35], "ease": "power2.inOut"}],
                "focus_boxes": [{"x": 50, "y": 25, "width": 30,
                                 "height": 18, "label": "Stars",
                                 "color": "#FF5A36", "at_s": 0.5,
                                 "duration_s": 1.5}],
            },
        }]
        plan = vc.plan_scenes(lines, line_slots_s=[3.0],
                              assets_by_id=self._assets("gh"),
                              total_duration_s=3.0, canvas=(1920, 1080))
        cam = plan["scenes"][0]["virtual_camera"]
        self.assertEqual(cam["stage_style"], "dark-3d")
        self.assertEqual(len(cam["steps"]), 1)
        self.assertEqual(len(cam["focus_boxes"]), 1)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            png = tmp / "gh.png"
            png.write_bytes(self._PNG)
            wav = tmp / "narr.wav"
            wav.write_bytes(b"fake")
            caption = ct.build_caption_track([_word("看仓库星标", 0.3, 2.6)])
            out_dir = tmp / "comp"
            with _t1_vendor_gsap_stub():
                vc.build_composition(
                    plan, caption_track=caption, narration_rel=str(wav),
                    total_duration_s=3.0, out_dir=out_dir, repo_root=ROOT,
                    asset_map={"gh": png})
            html = (out_dir / "index.html").read_text(encoding="utf-8")

        clip_tag = self._tag(html, "vc-clip-s1")
        self.assertTrue(clip_tag, "outer clip vc-clip-s1 missing")
        self.assertIn('class="clip"', clip_tag)
        self.assertIn("overflow:hidden", clip_tag)
        stage_tag = self._tag(html, "vc-stage-s1")
        self.assertTrue(stage_tag, "inner stage vc-stage-s1 missing")
        self.assertIn("object-fit:contain", stage_tag)

        stage_tweens = self._tween_lines(html, "#vc-stage-s1")
        self.assertTrue(stage_tweens, "no tween targets #vc-stage-s1")
        stage_scope = stage_tag + "\n" + "\n".join(stage_tweens)
        for needle in ("scale:1.35", "x:-120", "y:-60", "65% 35%"):
            self.assertIn(needle, stage_scope)
        all_tweens = [ln for ln in html.splitlines() if "tl." in ln]
        self.assertFalse(any("#vc-clip-s1" in ln for ln in all_tweens),
                         "the outer clip must never be animated")
        self.assertFalse(
            any("#img-s1" in ln for ln in all_tweens),
            "virtual camera must replace the #img-s1 Ken Burns tween")

        self.assertTrue(self._tag(html, "vc-focus-s1-0"),
                        "focus box vc-focus-s1-0 missing")
        self.assertIn("Stars", html)
        self.assertTrue(self._tween_lines(html, "#vc-focus-s1-0"),
                        "focus box needs its own GSAP tween")

    def test_virtual_camera_dual_asset_renders_side_by_side_and_copies_second_asset(self):
        line = {"id": "s1", "narration": "双图对比", "caption": "双图",
                "asset_id": "a", "visual_type": "media",
                "virtual_camera": {"dual_asset_id": "b", "zoom_to": 1.15}}
        plan = vc.plan_scenes([line], line_slots_s=[3.0],
                              assets_by_id=self._assets("a", "b"),
                              total_duration_s=3.0, canvas=(1920, 1080))
        self.assertEqual(plan["scenes"][0]["dual_asset"]["id"], "b")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            a_png = tmp / "a.png"
            a_png.write_bytes(self._PNG + b"-a")
            b_png = tmp / "b.png"
            b_png.write_bytes(self._PNG + b"-b")
            wav = tmp / "narr.wav"
            wav.write_bytes(b"fake")
            caption = ct.build_caption_track([_word("双图对比", 0.3, 2.6)])
            out_dir = tmp / "comp"
            with _t1_vendor_gsap_stub():
                vc.build_composition(
                    plan, caption_track=caption, narration_rel=str(wav),
                    total_duration_s=3.0, out_dir=out_dir, repo_root=ROOT,
                    asset_map={"a": a_png, "b": b_png})
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            for name in ("a.png", "b.png"):
                self.assertTrue((out_dir / "assets" / name).is_file(), name)

        stage_pos = html.find('id="vc-stage-s1"')
        self.assertGreaterEqual(stage_pos, 0,
                                "inner stage vc-stage-s1 missing")
        stage_window = html[stage_pos:stage_pos + 1600]
        for rel in ("assets/a.png", "assets/b.png"):
            self.assertIn(rel, stage_window)
            tag = _re.search(
                rf'<(?:img|video)[^>]*{_re.escape(rel)}[^>]*>',
                stage_window)
            self.assertIsNotNone(tag, rel)
            self.assertIn("object-fit:contain", tag.group(0))

        stage_tweens = "\n".join(self._tween_lines(html, "#vc-stage-s1"))
        self.assertIn("scale:1.15", stage_tweens)

    def test_virtual_camera_validation_fails_closed(self):
        assets = self._assets("a")
        with self.assertRaises(vc.V2PlanError) as ctx:
            vc.plan_scenes(
                [self._vc_line({"zoom_to": 1.2}, visual_type="title_card",
                               asset_id=None)],
                line_slots_s=[3.0], assets_by_id={}, total_duration_s=3.0)
        self.assertEqual(ctx.exception.code, "V2_VIRTUAL_CAMERA_INVALID")

        bad_specs = [
            ("zoom-low", {"zoom_to": 0.5}),
            ("zoom-high", {"zoom_to": 4.0}),
            ("zoom-bool", {"zoom_to": True}),
            ("stage-style", {"stage_style": "neon"}),
            ("focus-negative", {"focus_boxes": [
                {"x": -5, "y": 10, "width": 20, "height": 20}]}),
            ("focus-overflow", {"focus_boxes": [
                {"x": 90, "y": 10, "width": 25, "height": 20}]}),
        ]
        for case, spec in bad_specs:
            with self.subTest(case=case):
                with self.assertRaises(vc.V2PlanError) as ctx:
                    vc.plan_scenes([self._vc_line(spec)],
                                   line_slots_s=[3.0], assets_by_id=assets,
                                   total_duration_s=3.0)
                self.assertEqual(ctx.exception.code,
                                 "V2_VIRTUAL_CAMERA_INVALID")

        with self.assertRaises(vc.V2PlanError) as ctx:
            vc.plan_scenes([self._vc_line({"dual_asset_id": "missing"})],
                           line_slots_s=[3.0], assets_by_id=assets,
                           total_duration_s=3.0)
        self.assertEqual(ctx.exception.code, "V2_ASSET_MISSING")

    def test_resolve_caption_theme_default_and_invalid(self):
        self.assertEqual(vc.resolve_caption_theme(), "pill")
        self.assertEqual(
            vc.resolve_caption_theme(account_dna={
                "visual": {"caption_style": {
                    "theme": "chalkboard-minimal"}}}),
            "chalkboard-minimal")
        self.assertEqual(
            vc.resolve_caption_theme(
                account_dna={"visual": {"caption_style": {
                    "theme": "chalkboard-minimal"}}},
                caption_track={"layout": {
                    "caption_theme": "stroked-clean"}}),
            "stroked-clean")
        with self.assertRaises(ValueError) as ctx:
            vc.resolve_caption_theme(account_dna={
                "visual": {"caption_style": {"theme": "neon-glow"}}})
        self.assertIn("V2_CAPTION_THEME_INVALID", str(ctx.exception))

    def test_stroked_clean_caption_theme_is_borderless_and_wcag_aa(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            html, track = self._compose(
                tmp, name="comp-stroked",
                layout={"caption_theme": "stroked-clean"},
                text="重点在这里", terms=("重点",))
        css = _cap_css(html)
        self.assertIn("background:transparent;", css)
        self.assertIn("text-shadow:", css)
        self.assertNotIn("rgba(255,255,255,0.92)", css)
        text_color = _re.search(
            r"(?<![-\w])color:(#[0-9A-Fa-f]{6})", css).group(1)
        inner = _cue_inner(html, track["cues"][0]["id"])
        span = _re.search(
            r'<span style="color:(#[0-9A-Fa-f]{6});font-weight:800">重点</span>',
            inner)
        self.assertIsNotNone(span, inner)
        self.assertGreaterEqual(
            vc.wcag_contrast_ratio(text_color, "#0B0F14"), 4.5)
        self.assertGreaterEqual(
            vc.wcag_contrast_ratio(span.group(1), "#0B0F14"), 4.5)
        self.assertEqual(track["layout"]["caption_theme"], "stroked-clean")

    def test_chalkboard_minimal_caption_theme_and_light_bg_wcag_aa(self):
        slate_dna = {
            "visual": {
                "palette": {"bg": "#0F172A", "ink": "#18232B",
                            "accent": "#38BDF8"},
                "caption_style": {"theme": "chalkboard-minimal"},
            }}
        light_dna = {
            "visual": {
                "palette": {"bg": "#F8F6F1", "ink": "#18232B",
                            "accent": "#D9462F"},
                "caption_style": {"theme": "stroked-clean"},
            }}
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            html, track = self._compose(
                tmp, name="comp-chalk", account_dna=slate_dna,
                text="原理说明", terms=("原理",))
            light_html, _ = self._compose(
                tmp, name="comp-light", account_dna=light_dna,
                text="重点在这里", terms=("重点",))

        css = _cap_css(html)
        self.assertNotIn("rgba(255,255,255,0.92)", css)
        bg_match = _re.search(
            r"background:(rgba\([^)]*\)|#[0-9A-Fa-f]{6})", css)
        self.assertIsNotNone(bg_match, css)
        cap_bg = bg_match.group(1)
        self.assertTrue(
            cap_bg.startswith("rgba(15,23,42,")
            or cap_bg.upper() == "#0F172A",
            f"chalkboard caption needs a dark slate plate, got {cap_bg}")
        text_color = _re.search(
            r"(?<![-\w])color:(#[0-9A-Fa-f]{6})", css).group(1)
        inner = _cue_inner(html, track["cues"][0]["id"])
        span = _re.search(
            r'<span style="color:(#[0-9A-Fa-f]{6});font-weight:800">原理</span>',
            inner)
        self.assertIsNotNone(span, inner)
        for over in ("#FFFFFF", "#000000"):
            substrate = vc.caption_substrate_hex(cap_bg, over=over)
            self.assertGreaterEqual(
                vc.wcag_contrast_ratio(text_color, substrate), 4.5,
                f"{text_color} on {cap_bg} over {over}")
            self.assertGreaterEqual(
                vc.wcag_contrast_ratio(span.group(1), substrate), 4.5,
                f"{span.group(1)} on {cap_bg} over {over}")
        self.assertEqual(track["layout"]["caption_theme"],
                         "chalkboard-minimal")

        light_css = _cap_css(light_html)
        light_color = _re.search(
            r"(?<![-\w])color:(#[0-9A-Fa-f]{6})", light_css).group(1)
        self.assertGreaterEqual(
            vc.wcag_contrast_ratio(light_color, "#F8F6F1"), 4.5)

    def test_t2_codex_review_fixes_contrast_video_timing_and_focus_bounds(self):
        # 1. Impossible multi-background contrast fails closed.
        with self.assertRaises(ValueError) as ctx:
            vc._pick_contrast_color_for_bg(["#808080"], ["#000000", "#FFFFFF"])
        self.assertIn("V2_CAPTION_CONTRAST_UNREACHABLE", str(ctx.exception))

        # 2. Focus box at_s >= scene duration fails closed.
        with self.assertRaises(vc.V2PlanError) as ctx:
            vc.plan_scenes(
                [self._vc_line({"focus_boxes": [
                    {"x": 10, "y": 10, "width": 20, "height": 20, "at_s": 3.0}]})],
                line_slots_s=[3.0], assets_by_id=self._assets("a"),
                total_duration_s=3.0)
        self.assertEqual(ctx.exception.code, "V2_VIRTUAL_CAMERA_INVALID")

        # 3. Video dual asset carries HyperFrames data-start/data-duration and
        # stroked-clean emits bottom gradient scrim for media legibility.
        assets = {
            "v1": {"kind": "video", "path": "assets/v1.mp4",
                   "type": "SCREEN_RECORDING", "generated": False,
                   "permission": "OWNED"},
            "v2": {"kind": "video", "path": "assets/v2.mp4",
                   "type": "SCREEN_RECORDING", "generated": False,
                   "permission": "OWNED"},
        }
        plan = vc.plan_scenes(
            [{"id": "s1", "narration": "双视频", "caption": "双视频",
              "asset_id": "v1", "visual_type": "media",
              "virtual_camera": {"dual_asset_id": "v2", "zoom_to": 1.1}}],
            line_slots_s=[3.0], assets_by_id=assets, total_duration_s=3.0,
            canvas=(1920, 1080))
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            v1, v2, wav = tmp / "v1.mp4", tmp / "v2.mp4", tmp / "narr.wav"
            v1.write_bytes(b"mp4-1")
            v2.write_bytes(b"mp4-2")
            wav.write_bytes(b"fake")
            cap = ct.build_caption_track([_word("双视频", 0.2, 2.6)])
            cap["layout"] = {"caption_theme": "stroked-clean"}
            out_dir = tmp / "comp"
            with _t1_vendor_gsap_stub():
                vc.build_composition(
                    plan, caption_track=cap, narration_rel=str(wav),
                    total_duration_s=3.0, out_dir=out_dir, repo_root=ROOT,
                    asset_map={"v1": v1, "v2": v2})
            html = (out_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="caption-scrim"', html)
        self.assertIn('src="assets/v1.mp4" muted playsinline data-start="0.0" data-duration="3.0"', html)
        self.assertIn('src="assets/v2.mp4" muted playsinline data-start="0.0" data-duration="3.0"', html)


# ---------------------------------------------------------------------------
# T3 (#599): audio rhythm (tight silence) + deterministic local SFX pack
# ---------------------------------------------------------------------------

def _t3_write_wav(path: Path, segments, *, sample_rate: int = 16000,
                  freq: float = 440.0) -> Path:
    """Write a real PCM16 mono WAV from ``(duration_s, amplitude)`` segments.

    ``amplitude == 0`` emits pure digital silence; any other amplitude emits a
    sine tone of that peak amplitude (16-bit scale, e.g. 12000).
    """
    import math
    import struct
    import wave

    frames = bytearray()
    for duration_s, amplitude in segments:
        count = int(round(float(duration_s) * sample_rate))
        for index in range(count):
            if amplitude:
                value = int(round(
                    amplitude * math.sin(
                        2.0 * math.pi * freq * index / sample_rate)))
            else:
                value = 0
            frames.extend(struct.pack("<h", value))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(frames))
    return path


def _t3_audio_tag(html: str, element_id: str) -> str:
    match = _re.search(
        rf'<audio\b[^>]*\bid="{_re.escape(element_id)}"[^>]*>', html)
    return match.group(0) if match else ""


class AudioRhythmAndSfxTests(unittest.TestCase):
    """T3 (#599): edge-silence trimming, tight line gaps, local SFX cues."""

    def test_trim_wav_edge_silence_removes_dead_air_and_keeps_speech_pad(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            src = _t3_write_wav(
                tmp / "dead-air.wav",
                [(0.50, 0), (0.60, 12000), (0.50, 0)])
            dst = tmp / "out" / "trimmed.wav"
            dst.parent.mkdir(parents=True, exist_ok=True)
            stats = ap.trim_wav_edge_silence(
                src, dst, threshold_db=-42.0, keep_pad_s=0.03)

            self.assertTrue(dst.is_file(), "trimmed WAV was not written")
            self.assertIs(stats["trimmed"], True)
            self.assertLessEqual(
                abs(float(stats["before_duration_s"]) - 1.60), 0.02)
            self.assertGreaterEqual(float(stats["after_duration_s"]), 0.62)
            self.assertLessEqual(float(stats["after_duration_s"]), 0.72)
            self.assertGreaterEqual(float(stats["trimmed_leading_s"]), 0.40)
            self.assertGreaterEqual(float(stats["trimmed_trailing_s"]), 0.40)
            self.assertGreaterEqual(float(stats["trimmed_total_s"]), 0.80)

    def test_build_line_narration_tight_silence_tightens_gaps_and_records_stats(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            segments = [(0.40, 0), (0.50, 12000), (0.40, 0)]
            wav1 = _t3_write_wav(tmp / "l1.wav", segments)
            wav2 = _t3_write_wav(tmp / "l2.wav", segments)
            orig1 = wav1.read_bytes()
            orig2 = wav2.read_bytes()

            result = ap.build_line_narration(
                [{"id": "l1", "narration": "第一句"},
                 {"id": "l2", "narration": "第二句"}],
                voice="temp_voice", work_dir=tmp / "work",
                allow_temporary_voice=True,
                provider_factory=lambda: _T1FakeSpeechProvider(
                    [wav1, wav2], clones=None),
                tight_silence=True, target_pause_s=0.16)

            trim = result["silence_trim"]
            self.assertIs(trim["enabled"], True)
            self.assertEqual(trim["target_pause_s"], 0.16)
            self.assertEqual(trim["lines_trimmed"], 2)
            self.assertGreaterEqual(
                float(trim["before_duration_s"]), 2.5)
            self.assertLess(float(trim["after_duration_s"]), 1.5)
            self.assertGreaterEqual(float(trim["trimmed_s"]), 1.2)

            timings = result["line_timings"]
            gap = timings[1]["start_s"] - timings[0]["end_s"]
            self.assertLessEqual(abs(gap - 0.16), 0.02)
            self.assertLessEqual(gap, 0.20)

            # The per-line TTS sources must never be trimmed in place.
            self.assertEqual(wav1.read_bytes(), orig1)
            self.assertEqual(wav2.read_bytes(), orig2)

    def test_local_sfx_pack_is_deterministic_and_rights_cleared(self):
        import hashlib
        import wave

        from contentops.media import sfx_pack

        self.assertEqual(
            sfx_pack.SFX_CATALOG_NAMES,
            ("whoosh", "pop", "click", "thump", "chime"))
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            d1, d2 = tmp / "pack-a", tmp / "pack-b"
            sfx_pack.ensure_local_sfx_pack(d1)
            sfx_pack.ensure_local_sfx_pack(d2)
            for name in sfx_pack.SFX_CATALOG_NAMES:
                with self.subTest(name=name):
                    p1 = d1 / f"{name}.wav"
                    p2 = d2 / f"{name}.wav"
                    self.assertTrue(p1.is_file(), p1)
                    self.assertTrue(p2.is_file(), p2)
                    with wave.open(str(p1), "rb") as handle:
                        self.assertEqual(handle.getnchannels(), 1)
                        self.assertEqual(handle.getsampwidth(), 2)
                        self.assertGreater(handle.getframerate(), 0)
                        duration = (handle.getnframes()
                                    / float(handle.getframerate()))
                    self.assertGreater(duration, 0.05)
                    self.assertLess(duration, 2.0)
                    digest1 = hashlib.sha256(p1.read_bytes()).hexdigest()
                    digest2 = hashlib.sha256(p2.read_bytes()).hexdigest()
                    self.assertEqual(
                        digest1, digest2,
                        f"{name}.wav must be byte-identical across runs")

    def test_sfx_cues_emit_unique_audio_clips_inside_root(self):
        lines = [
            {"id": "s1", "narration": "开场介绍", "caption": "开场介绍",
             "visual_type": "title_card", "sfx": "whoosh"},
            {"id": "s2", "narration": "细节说明", "caption": "细节说明",
             "visual_type": "title_card",
             "sfx": [{"name": "pop", "at_s": 0.2, "volume": 0.35},
                     {"name": "chime", "at_s": 1.0, "volume": 0.25}]},
        ]
        plan = vc.plan_scenes(
            lines,
            line_timings_s=[{"start_s": 0.0, "end_s": 3.0},
                            {"start_s": 3.0, "end_s": 6.0}],
            assets_by_id={}, total_duration_s=6.0)
        cues0 = plan["scenes"][0]["sfx_cues"]
        self.assertEqual(len(cues0), 1)
        self.assertEqual(cues0[0]["name"], "whoosh")
        self.assertAlmostEqual(float(cues0[0]["at_s"]), 0.0)
        cues1 = plan["scenes"][1]["sfx_cues"]
        self.assertEqual(len(cues1), 2)
        self.assertEqual([c["name"] for c in cues1], ["pop", "chime"])
        self.assertAlmostEqual(float(cues1[0]["at_s"]), 0.2)
        self.assertAlmostEqual(float(cues1[1]["at_s"]), 1.0)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            narration = tmp / "narration.wav"
            narration.write_bytes(b"fake-narration")
            caption = ct.build_caption_track([
                _word("开场介绍", 0.2, 2.0), _word("细节说明", 3.2, 5.0)])
            out_dir = tmp / "comp"
            with _t1_vendor_gsap_stub():
                vc.build_composition(
                    plan, caption_track=caption,
                    narration_rel=str(narration), total_duration_s=6.0,
                    out_dir=out_dir, repo_root=ROOT)
            html = (out_dir / "index.html").read_text(encoding="utf-8")

            expected = (
                ("sfx-s1-0", {"data-start": "0.0"}),
                ("sfx-s2-0", {"data-start": "3.2", "data-volume": "0.35"}),
                ("sfx-s2-1", {"data-start": "4.0", "data-volume": "0.25"}),
            )
            for element_id, attrs in expected:
                tag = _t3_audio_tag(html, element_id)
                self.assertTrue(tag, f"missing <audio id={element_id}>")
                for attr, value in attrs.items():
                    self.assertIn(f'{attr}="{value}"', tag, tag)

            audio_ids = _re.findall(r'<audio\b[^>]*\bid="([^"]+)"', html)
            self.assertEqual(len(audio_ids), len(set(audio_ids)), audio_ids)
            for element_id, _attrs in expected:
                self.assertIn(element_id, audio_ids)
                match = _re.search(
                    rf'<audio\b[^>]*\bid="{_re.escape(element_id)}"[^>]*>',
                    html)
                self.assertGreater(
                    match.start(), html.index('<div id="root"'),
                    f"{element_id} must live inside #root")
                self.assertLess(
                    match.start(), html.index("<script"),
                    f"{element_id} must live inside #root")
                src = _re.search(r'\bsrc="([^"]+)"', match.group(0))
                self.assertIsNotNone(src, match.group(0))
                rel = src.group(1)
                self.assertTrue(rel.startswith("assets/"), rel)
                self.assertTrue(rel.endswith(".wav"), rel)
                self.assertTrue((out_dir / rel).is_file(), rel)

    def test_sfx_validation_fails_closed_on_missing_escape_and_bad_volume(self):
        def plan_with(sfx):
            return vc.plan_scenes(
                [{"id": "s1", "narration": "测试音效", "caption": "测试音效",
                  "visual_type": "title_card", "sfx": sfx}],
                line_slots_s=[3.0], assets_by_id={}, total_duration_s=3.0)

        with self.assertRaises(vc.V2PlanError) as ctx:
            plan_with("laser_beam")
        self.assertEqual(ctx.exception.code, "V2_SFX_MISSING")

        for bad_path in ("../secret.wav", "/etc/passwd"):
            with self.subTest(path=bad_path):
                with self.assertRaises(vc.V2PlanError) as ctx:
                    plan_with({"path": bad_path})
                self.assertEqual(ctx.exception.code, "V2_SFX_PATH_ESCAPE")

        bad_specs = [
            ("volume-zero", [{"name": "pop", "volume": 0.0}]),
            ("volume-high", [{"name": "pop", "volume": 1.5}]),
            ("volume-bool", [{"name": "pop", "volume": True}]),
            ("at-negative", [{"name": "pop", "at_s": -0.1}]),
            ("at-past-scene", [{"name": "pop", "at_s": 3.5}]),
        ]
        for case, sfx in bad_specs:
            with self.subTest(case=case):
                with self.assertRaises(vc.V2PlanError) as ctx:
                    plan_with(sfx)
                self.assertEqual(ctx.exception.code, "V2_SFX_INVALID")

    def test_tight_silence_invalid_target_pause_fails_closed(self):
        ap = _t1_audio_module()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wav = _t1_wav(tmp, "l1.wav", 0.5)
            for bad in (0.5, -0.1):
                with self.subTest(target_pause_s=bad):
                    provider = _T1FakeSpeechProvider([wav], clones=None)
                    with self.assertRaises(ap.V2AudioError) as ctx:
                        ap.build_line_narration(
                            [{"id": "l1", "narration": "第一句"}],
                            voice="temp_voice",
                            work_dir=tmp / f"work-{bad}",
                            allow_temporary_voice=True,
                            provider_factory=lambda p=provider: p,
                            tight_silence=True, target_pause_s=bad)
                    self.assertEqual(
                        ctx.exception.code, "V2_SILENCE_TRIM_INVALID")

    def test_t3_codex_review_fixes_corrupt_wav_hash_and_transition_sfx(self):
        ap = _t1_audio_module()
        from contentops.media import sfx_pack
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # 1. Corrupt RIFF WAV fails closed instead of silent passthrough.
            bad_wav = tmp / "corrupt.wav"
            bad_wav.write_bytes(b"RIFF\x00\x00\x00\x00BAD!")
            with self.assertRaises(ap.V2AudioError) as ctx:
                ap.trim_wav_edge_silence(bad_wav, tmp / "out.wav")
            self.assertEqual(ctx.exception.code, "V2_SILENCE_TRIM_CORRUPT")

            # 2. Corrupt cached SFX file is regenerated cleanly.
            cache_dir = tmp / "sfx"
            cache_dir.mkdir()
            (cache_dir / "pop.wav").write_bytes(b"not-a-wav")
            pack = sfx_pack.ensure_local_sfx_pack(cache_dir)
            self.assertGreater(sfx_pack.sfx_duration_s(pack["pop"]), 0.05)

            # 3. transition_sfx combines with line sfx cues deterministically.
            plan = vc.plan_scenes(
                [{"id": "s1", "narration": "转场", "caption": "转场",
                  "visual_type": "title_card", "transition_sfx": "whoosh",
                  "sfx": {"name": "click", "at_s": 0.5, "volume": 0.3}}],
                line_slots_s=[2.0], assets_by_id={}, total_duration_s=2.0)
            self.assertEqual(
                [c["name"] for c in plan["scenes"][0]["sfx_cues"]],
                ["whoosh", "click"])


# ---------------------------------------------------------------------------
# T4 (#600): starter scene blueprints + reference-plan bridge
# ---------------------------------------------------------------------------

class SceneBlueprintTests(unittest.TestCase):
    """T4 (#600): reusable starter custom_scene blueprints & plan bridge."""

    def test_catalog_contains_explore_hook_and_build_chalkboard(self):
        from contentops.media import scene_blueprints as sb

        self.assertEqual(
            sb.BLUEPRINT_CATALOG,
            ("explore_hook_25d", "build_chalkboard_flow"))
        with self.assertRaises(ValueError) as ctx:
            sb.render_scene_blueprint("unknown_style", {})
        self.assertIn("V2_BLUEPRINT_UNKNOWN", str(ctx.exception))

    def test_explore_hook_25d_materializes_and_loads_through_t1_custom_scene(self):
        from contentops.media import scene_blueprints as sb

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            proj = tmp / "proj"
            (proj / "assets").mkdir(parents=True)
            preview = proj / "assets" / "repo.png"
            preview.write_bytes(b"\x89PNG\r\n\x1a\nfake")
            scene_path = sb.materialize_scene_blueprint(
                proj, "scenes/hook.json", "explore_hook_25d",
                {
                    "badge": "AI 新物种实测",
                    "headline": "单轨 HyperFrames 真能对标头部吗",
                    "subline": "1920x1080 + 真实录屏虚拟镜头",
                    "stamps": ["16:9 原生", "真实证据", "0 AI假界面"],
                    "preview_asset": "assets/repo.png",
                })
            self.assertTrue(scene_path.is_file())
            plan = vc.plan_scenes(
                [{"id": "s1", "narration": "开场钩子", "caption": "开场钩子",
                  "visual_type": "custom_scene",
                  "scene_file": "scenes/hook.json"}],
                line_slots_s=[3.5], assets_by_id={}, total_duration_s=3.5,
                canvas=(1920, 1080))
            templates = vc.load_custom_scene_templates(proj, plan)
            self.assertIn("s1", templates)
            narration = tmp / "narr.wav"
            narration.write_bytes(b"fake")
            cap = ct.build_caption_track([_word("开场钩子", 0.2, 3.0)])
            cap["layout"] = {"caption_theme": "stroked-clean"}
            out_dir = tmp / "comp"
            with _t1_vendor_gsap_stub():
                vc.build_composition(
                    plan, caption_track=cap, narration_rel=str(narration),
                    total_duration_s=3.5, out_dir=out_dir, repo_root=ROOT,
                    scene_templates_map=templates)
            html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("单轨 HyperFrames 真能对标头部吗", html)
            self.assertIn("assets/repo.png", html)
            self.assertTrue((out_dir / "assets" / "repo.png").is_file())

    def test_build_chalkboard_flow_escapes_html_and_rejects_escape_paths(self):
        from contentops.media import scene_blueprints as sb

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            proj = tmp / "proj"
            proj.mkdir()
            with self.assertRaises(ValueError) as ctx:
                sb.materialize_scene_blueprint(
                    proj, "../escape.json", "build_chalkboard_flow", {})
            self.assertIn("V2_BLUEPRINT_PATH_ESCAPE", str(ctx.exception))

            scene_path = sb.materialize_scene_blueprint(
                proj, "scenes/flow.json", "build_chalkboard_flow",
                {
                    "title": "RAG <script>alert(1)</script> 检索链路",
                    "nodes": ["Query", "BM25 + Dense", "Rerank", "Answer"],
                    "takeaway": "召回与精排必须分层验证",
                })
            plan = vc.plan_scenes(
                [{"id": "s1", "narration": "架构链路", "caption": "架构链路",
                  "visual_type": "custom_scene",
                  "scene_file": "scenes/flow.json"}],
                line_slots_s=[4.0], assets_by_id={}, total_duration_s=4.0,
                canvas=(1920, 1080))
            templates = vc.load_custom_scene_templates(proj, plan)
            self.assertNotIn("<script>", templates["s1"]["html"].lower())
            self.assertIn("&lt;script&gt;", templates["s1"]["html"])
            self.assertIn("<svg", templates["s1"]["html"])

    def test_load_blueprint_from_reference_plan_maps_style_without_copying_media(self):
        from contentops.media import scene_blueprints as sb

        explore_req = sb.load_blueprint_from_reference_plan({
            "account_slug": "x-superplay-1024",
            "benchmark": "AI趋势报",
            "beat_role": "hook",
            "headline": "三步拆掉模板味",
            "stamps": ["实测", "对比", "结论"],
            "source_video_path": "/third-party/copyrighted.mp4",
        })
        self.assertEqual(explore_req["blueprint"], "explore_hook_25d")
        self.assertEqual(explore_req["caption_theme"], "stroked-clean")
        self.assertEqual(explore_req["canvas"], (1920, 1080))
        self.assertNotIn("source_video_path", explore_req["params"])

        build_req = sb.load_blueprint_from_reference_plan({
            "account_slug": "x-superplay-future-intelligence",
            "benchmark": "马克的技术工作坊",
            "beat_role": "architecture",
            "title": "Agent 工具调用链路",
            "nodes": ["Plan", "Tool", "Verify"],
        })
        self.assertEqual(build_req["blueprint"], "build_chalkboard_flow")
        self.assertEqual(build_req["caption_theme"], "chalkboard-minimal")
        self.assertEqual(build_req["canvas"], (1920, 1080))


if __name__ == "__main__":
    unittest.main(verbosity=2)
