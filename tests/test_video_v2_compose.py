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
                workers=1, quality="draft")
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
                                    "derivation", "push_card", "title_card"))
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
                 "visual_type": "media", "asset_id": "v1", "camera_move": "pan"},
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
                    workers=1, quality="draft")
            finally:
                vc.hyperframes_render = original_hr
            final = project / "final" / "realgate.mp4"
            self.assertTrue(final.is_file())
            self.assertEqual(receipt["output_sha256"], vc._sha256_file(final))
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
                        asr_fn=lambda p: [_word("第一句", 0.1, 1.0)], workers=1, quality="draft")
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
                        asr_fn=lambda p: [_word("测试", 0.1, 0.8)], workers=1, quality="draft")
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
