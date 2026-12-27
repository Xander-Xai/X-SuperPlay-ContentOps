"""Offline tests for pure BGM dropout, chapter xfade and procedural SFX helpers.

Run: python tests/test_bgm_dropout_sfx.py

No ffmpeg, no committed audio, no network: procedural SFX fixtures are
generated in a temporary directory and loudness measurements are injected.
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.media.audio import AudioMeasurements  # noqa: E402
from contentops.media import bgm_planner as bgm  # noqa: E402


def _measure(path=None):
    return AudioMeasurements(duration_s=30.0, integrated_lufs=-20.0,
                             true_peak_db=-3.0, peak_db=-4.0,
                             loudness_range_lu=5.0)


def _tiny_wav(path, frames=4800):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(48000)
        wf.writeframes(b"\x00\x00" * frames)
    return path


class DropoutTests(unittest.TestCase):
    def test_dropouts_are_sorted_merged_and_clamped_to_the_timeline(self):
        spans = bgm.normalize_bgm_dropouts([
            {"dropout_ms": 3000, "duration_s": 0.40},
            {"dropout_ms": 1750, "duration_s": 0.40},
            {"dropout_ms": 1500, "duration_s": 0.40},
        ], max_duration_s=2.9)
        self.assertEqual(spans, [(1.1, 1.75), (2.6, 2.9)])

    def test_dropout_duration_bounds_and_anchor_forms(self):
        self.assertEqual(bgm.normalize_bgm_dropouts([{"at": 2.0}]), [(1.6, 2.0)])
        self.assertEqual(
            bgm.normalize_bgm_dropouts([{"at_ms": 2000, "duration_s": 2.0}]),
            [(1.55, 2.0)])
        self.assertEqual(
            bgm.normalize_bgm_dropouts([{"at_ms": 2000, "duration_s": 0.01}]),
            [(1.65, 2.0)])
        self.assertEqual(
            bgm.normalize_bgm_dropouts([{"at": 1.5, "duration_ms": 500}]),
            [(1.05, 1.5)])

    def test_invalid_empty_and_out_of_range_dropouts_are_ignored(self):
        self.assertEqual(bgm.normalize_bgm_dropouts([]), [])
        self.assertEqual(bgm.normalize_bgm_dropouts([
            None, "x", 42, {},
            {"dropout_ms": "abc"},
            {"dropout_ms": float("nan")},
            {"at_ms": -500},
            {"at": -1.0},
            {"dropout_ms": 1000, "duration_s": float("inf")},
            {"dropout_ms": 1000, "duration_s": "long"},
        ]), [])
        self.assertEqual(bgm.normalize_bgm_dropouts(
            [{"dropout_ms": 1000, "duration_s": 0.40}], max_duration_s=0.75), [])
        self.assertEqual(bgm.normalize_bgm_dropouts(
            [{"dropout_ms": 5000, "duration_s": 0.40}], max_duration_s=3.0), [])

    def test_zero_negative_or_non_finite_max_duration_yields_no_spans(self):
        cue = [{"dropout_ms": 1000, "duration_s": 0.40}]
        for bad in (0.0, 0, -3.0, float("nan"), float("inf"), float("-inf")):
            with self.subTest(max_duration_s=bad):
                self.assertEqual(
                    bgm.normalize_bgm_dropouts(cue, max_duration_s=bad), [])
        self.assertEqual(
            bgm.normalize_bgm_dropouts(cue, max_duration_s=None),
            [(0.6, 1.0)])

    def test_build_bgm_dropout_filter_is_exact_and_empty_without_dropouts(self):
        self.assertEqual(bgm.build_bgm_dropout_filter([]), "")
        self.assertEqual(
            bgm.build_bgm_dropout_filter([(1.2, 1.2), (2.0, 1.9)]), "")
        single = bgm.build_bgm_dropout_filter([(1.1, 1.5)])
        self.assertEqual(
            single,
            "asetnsamples=n=480:p=0,volume='if(between(t,1.1000,1.5000),"
            "if(lt(t,1.1450),max(0.005,1-(t-1.1000)/0.0450),"
            "if(lt(t,1.4350),0.005,max(0.005,min(1,(t-1.4350)/0.0650)))),1)':eval=frame",
        )
        forward = bgm.build_bgm_dropout_filter([(1.1, 1.5), (2.6, 3.0)])
        reversed_spans = bgm.build_bgm_dropout_filter([(2.6, 3.0), (1.1, 1.5)])
        self.assertEqual(forward, reversed_spans)
        self.assertTrue(forward.startswith(
            "asetnsamples=n=480:p=0,volume='if(between(t,1.1000,1.5000),"))
        self.assertIn("if(between(t,2.6000,3.0000),", forward)

    def test_negative_and_inverted_spans_are_rejected_or_clamped(self):
        self.assertEqual(bgm.build_bgm_dropout_filter([(-2.0, -1.0)]), "")
        self.assertEqual(
            bgm.build_bgm_dropout_filter([(-3.0, -1.0), (2.0, 2.0), (3.0, 2.0)]), "")
        partial = bgm.build_bgm_dropout_filter([(-0.5, 0.5)])
        self.assertNotEqual(partial, "")
        self.assertIn("between(t,0.0000,0.5000)", partial)
        self.assertNotIn("-0.5000", partial)


class ChapterTransitionTests(unittest.TestCase):
    XFADE_SEGMENTS = [
        ("s0", 1.0, False), ("s1", 1.0, False), ("s2", 1.0, True),
        ("s3", 1.0, False), ("s4", 1.0, False), ("s5", 1.0, False),
    ]

    def test_chapter_xfade_plan_preserves_duration_and_keeps_hard_cuts_dominant(self):
        plan = bgm.plan_chapter_transitions(self.XFADE_SEGMENTS)
        self.assertEqual(plan["state"], "PLANNED")
        self.assertEqual(plan["cuts_total"], 5)
        self.assertEqual(plan["fade_flags"], [False, True, False, False, False])
        self.assertEqual(plan["chapter_transitions"], 1)
        self.assertEqual(plan["hard_cuts"], 4)
        self.assertEqual(plan["hard_cut_ratio"], 0.8)
        self.assertGreaterEqual(plan["hard_cut_ratio"], bgm.MIN_HARD_CUT_RATIO)
        self.assertEqual(plan["offsets_s"], [2.0])
        self.assertEqual(plan["transition_s"], bgm.MAX_CHAPTER_TRANSITION_S)
        self.assertEqual(plan["pad_s"], plan["overlap_s"])
        self.assertLessEqual(plan["transition_s"], 0.18)
        self.assertEqual(plan["duration_s"], 6.0)
        self.assertEqual(plan["duration_delta_s"], 0.0)
        self.assertTrue(plan["duration_preserved"])
        self.assertAlmostEqual(
            sum(d for _, d, _ in self.XFADE_SEGMENTS)
            + plan["chapter_transitions"] * plan["pad_s"]
            - plan["chapter_transitions"] * plan["overlap_s"],
            plan["duration_s"], places=4)

    def test_long_timeline_keeps_at_least_80_percent_hard_cuts(self):
        segments = [(f"s{i}", 1.0, True) for i in range(10)]
        plan = bgm.plan_chapter_transitions(segments)
        self.assertEqual(plan["cuts_total"], 9)
        self.assertEqual(plan["chapter_transitions"], 1)
        self.assertEqual(plan["hard_cuts"], 8)
        self.assertGreaterEqual(
            plan["hard_cuts"] / plan["cuts_total"], bgm.MIN_HARD_CUT_RATIO)
        self.assertEqual(plan["offsets_s"], [1.0])
        self.assertEqual(plan["duration_s"], 10.0)

    def test_short_timeline_stays_all_hard_cuts(self):
        plan = bgm.plan_chapter_transitions([
            ("s0", 1.0, False), ("s1", 1.0, False),
            ("s2", 1.0, True), ("s3", 1.0, False)])
        self.assertEqual(plan["fade_flags"], [False, False, False])
        self.assertEqual(plan["chapter_transitions"], 0)
        self.assertEqual(plan["hard_cuts"], 3)
        self.assertEqual(plan["hard_cut_ratio"], 1.0)
        self.assertEqual(plan["duration_s"], 4.0)

    def test_short_adjacent_segment_disables_the_xfade(self):
        plan = bgm.plan_chapter_transitions([
            ("s0", 1.0, False), ("s1", 1.0, False),
            ("s2", 0.10, True), ("s3", 1.0, False),
            ("s4", 1.0, False), ("s5", 1.0, False)])
        self.assertEqual(plan["chapter_transitions"], 0)
        self.assertEqual(plan["hard_cut_ratio"], 1.0)
        self.assertEqual(plan["duration_delta_s"], 0.0)
        self.assertTrue(plan["duration_preserved"])

    def test_short_chapter_boundary_and_edge_cases(self):
        two = bgm.plan_chapter_transitions([("a", 1.0, False), ("b", 1.0, True)])
        self.assertEqual(two["fade_flags"], [False])
        self.assertEqual(two["chapter_transitions"], 0)
        self.assertEqual(two["hard_cut_ratio"], 1.0)
        empty = bgm.plan_chapter_transitions([])
        self.assertEqual(empty["cuts_total"], 0)
        self.assertEqual(empty["chapter_transitions"], 0)
        self.assertEqual(empty["duration_s"], 0.0)
        self.assertEqual(empty["hard_cut_ratio"], 1.0)
        single = bgm.plan_chapter_transitions([("only", 2.5, True)])
        self.assertEqual(single["cuts_total"], 0)
        self.assertEqual(single["duration_s"], 2.5)
        clamped = bgm.plan_chapter_transitions(
            self.XFADE_SEGMENTS, transition_s=1.0)
        self.assertEqual(clamped["transition_s"], bgm.MAX_CHAPTER_TRANSITION_S)
        self.assertEqual(clamped["pad_s"], bgm.MAX_CHAPTER_TRANSITION_S)
        self.assertEqual(clamped["chapter_transitions"], 1)
        disabled = bgm.plan_chapter_transitions(
            self.XFADE_SEGMENTS, transition_s=0.0)
        self.assertEqual(disabled["chapter_transitions"], 0)
        self.assertEqual(disabled["hard_cut_ratio"], 1.0)
        with self.assertRaises(ValueError):
            bgm.plan_chapter_transitions([("bad", -1.0, False)])
        with self.assertRaises(ValueError):
            bgm.plan_chapter_transitions(
                self.XFADE_SEGMENTS, min_hard_cut_ratio=1.5)

    def test_xfade_offsets_and_expected_duration_come_from_the_real_chain(self):
        segments = [(f"s{i}", 1.0, i in (2, 11)) for i in range(12)]
        plan = bgm.plan_chapter_transitions(segments)
        self.assertEqual(plan["chapter_transitions"], 2)
        self.assertEqual(plan["segment_boundaries_s"], [2.0, 11.0])
        self.assertEqual(plan["xfade_offsets_s"], [1.82, 10.82])
        self.assertEqual(plan["offsets_s"], plan["segment_boundaries_s"])
        self.assertNotEqual(plan["xfade_offsets_s"], plan["segment_boundaries_s"])
        self.assertEqual(plan["expected_output_duration_s"], 12.0)
        self.assertEqual(plan["duration_s"], 12.0)
        self.assertEqual(plan["duration_delta_s"], 0.0)
        self.assertTrue(plan["duration_preserved"])
        self.assertAlmostEqual(
            plan["xfade_offsets_s"][-1]
            + segments[-1][1] + plan["pad_s"],
            plan["expected_output_duration_s"], places=4)

    def test_hard_cut_floor_choice_and_unmeasured_duration_are_explicit(self):
        plan = bgm.plan_chapter_transitions(self.XFADE_SEGMENTS)
        self.assertEqual(plan["short_chapter_exception"], "NOT_APPLIED")
        self.assertEqual(
            plan["duration_basis"],
            "planner_simulation_from_declared_segment_durations")
        self.assertEqual(plan["measured_output_duration_s"], "NOT_RUN")
        # The archived #238 short-chapter exception (one micro-transition on a
        # 3-4 cut timeline) is deliberately not applied: the 80% hard-cut floor
        # holds on every timeline, including short ones.
        short = bgm.plan_chapter_transitions([
            ("s0", 1.0, False), ("s1", 1.0, False),
            ("s2", 1.0, True), ("s3", 1.0, False)])
        self.assertEqual(short["chapter_transitions"], 0)
        self.assertEqual(short["hard_cut_ratio"], 1.0)
        self.assertGreaterEqual(
            short["hard_cut_ratio"], bgm.MIN_HARD_CUT_RATIO)
        self.assertEqual(short["short_chapter_exception"], "NOT_APPLIED")
        self.assertEqual(short["measured_output_duration_s"], "NOT_RUN")
        self.assertEqual(plan["measured_output_duration_s"], "NOT_RUN")

    def test_fractional_segment_durations_keep_the_chain_duration_preserved(self):
        segments = [(f"s{i}", 0.28571, i == 2) for i in range(6)]
        plan = bgm.plan_chapter_transitions(segments)
        self.assertEqual(plan["chapter_transitions"], 1)
        self.assertEqual(plan["duration_delta_s"], 0.0)
        self.assertTrue(plan["duration_preserved"])
        self.assertEqual(plan["expected_output_duration_s"], 1.7143)


class ProceduralSfxTests(unittest.TestCase):
    EXPECTED_NAMES = (
        "whoosh_soft", "pop_crisp", "tick_mech", "thud_low",
        "camera_whoosh", "card_pop", "node_tick", "alert_buzz",
        "insight_chime", "counter_rise",
    )
    EXPECTED_MS = {
        "whoosh_soft": 190, "pop_crisp": 95, "tick_mech": 85, "thud_low": 180,
        "camera_whoosh": 180, "card_pop": 90, "node_tick": 75, "alert_buzz": 190,
        "insight_chime": 210, "counter_rise": 200,
    }

    def test_generates_ten_hermetic_mono_48k_wavs_deterministically(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "sfx"
            written = bgm.generate_procedural_sfx(out)
            self.assertEqual([p.name for p in written],
                             [f"{name}.wav" for name in self.EXPECTED_NAMES])
            for path in written:
                name = path.stem
                with wave.open(str(path), "rb") as wf:
                    self.assertEqual(wf.getnchannels(), 1)
                    self.assertEqual(wf.getsampwidth(), 2)
                    self.assertEqual(wf.getframerate(), 48000)
                    frames = wf.getnframes()
                self.assertEqual(
                    frames, int(48000 * self.EXPECTED_MS[name] / 1000.0))
                self.assertGreater(path.stat().st_size, 1000)
            second = Path(td) / "sfx2"
            bgm.generate_procedural_sfx(second)
            for name in self.EXPECTED_NAMES:
                self.assertEqual(
                    (out / f"{name}.wav").read_bytes(),
                    (second / f"{name}.wav").read_bytes())
        with self.assertRaises(ValueError):
            bgm.procedural_sfx_samples("not_a_cue")


class SfxResolutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.sfx_dir = self.root / "sfx"
        bgm.generate_procedural_sfx(self.sfx_dir)

    def test_semantic_aliases_and_legacy_fallback_resolve_inside_explicit_root(self):
        resolve = bgm.resolve_sfx_asset
        self.assertEqual(
            resolve("camera_whoosh", fallback_sfx_dir=self.sfx_dir),
            (self.sfx_dir / "camera_whoosh.wav").resolve())
        self.assertEqual(
            resolve("whoosh", fallback_sfx_dir=self.sfx_dir),
            (self.sfx_dir / "camera_whoosh.wav").resolve())
        self.assertEqual(
            resolve("success", fallback_sfx_dir=self.sfx_dir),
            (self.sfx_dir / "insight_chime.wav").resolve())
        self.assertEqual(
            resolve("POP", fallback_sfx_dir=self.sfx_dir),
            (self.sfx_dir / "card_pop.wav").resolve())
        self.assertEqual(
            resolve("tick_mech", fallback_sfx_dir=self.sfx_dir),
            (self.sfx_dir / "tick_mech.wav").resolve())
        legacy_only = self.root / "legacy_only"
        legacy_only.mkdir()
        (legacy_only / "whoosh_soft.wav").write_bytes(
            (self.sfx_dir / "whoosh_soft.wav").read_bytes())
        self.assertEqual(
            resolve("camera_whoosh", fallback_sfx_dir=legacy_only),
            (legacy_only / "whoosh_soft.wav").resolve())
        lib_only = self.root / "lib_only"
        (lib_only / "sfx").mkdir(parents=True)
        (lib_only / "sfx" / "card_pop.wav").write_bytes(
            (self.sfx_dir / "card_pop.wav").read_bytes())
        self.assertEqual(
            resolve("card_pop", library_dir=lib_only),
            (lib_only / "sfx" / "card_pop.wav").resolve())

    def test_manifest_sfx_map_resolves_and_refuses_path_escape(self):
        lib = self.root / "lib"
        target = lib / "custom" / "swoosh.wav"
        _tiny_wav(target)
        _tiny_wav(self.root / "outside.wav")
        (lib / "manifest.json").write_text(json.dumps({
            "sfx": {
                "camera_whoosh": {"file": "custom/swoosh.wav"},
                "alert_buzz": {"file": "../outside.wav"},
            },
        }), encoding="utf-8")
        self.assertEqual(
            bgm.resolve_sfx_asset("camera_whoosh", library_dir=lib),
            target.resolve())
        empty = self.root / "empty"
        empty.mkdir()
        self.assertIsNone(bgm.resolve_sfx_asset(
            "alert_buzz", library_dir=lib, fallback_sfx_dir=empty))

    def test_primary_library_mp3_beats_fallback_wav(self):
        lib = self.root / "precedence_lib"
        (lib / "sfx").mkdir(parents=True)
        primary = lib / "sfx" / "card_pop.mp3"
        primary.write_bytes(b"primary-mp3-fixture")
        fallback = self.root / "precedence_fallback"
        fallback.mkdir()
        (fallback / "card_pop.wav").write_bytes(b"fallback-wav-fixture")
        self.assertEqual(
            bgm.resolve_sfx_asset(
                "card_pop", library_dir=lib, fallback_sfx_dir=fallback),
            primary.resolve())

    def test_unsafe_names_and_missing_cues_return_none(self):
        empty = self.root / "empty"
        empty.mkdir()
        for bad in ("", "   ", "../outside", "../../etc/passwd",
                    "camera/whoosh", "whoosh.wav"):
            with self.subTest(name=bad):
                self.assertIsNone(bgm.resolve_sfx_asset(
                    bad, library_dir=empty, fallback_sfx_dir=empty))
        self.assertIsNone(bgm.resolve_sfx_asset(
            "alert_buzz", library_dir=empty, fallback_sfx_dir=empty))
        self.assertIsNone(bgm.resolve_sfx_asset(
            "totally_unknown", fallback_sfx_dir=empty))
        bad_manifest = self.root / "bad_manifest"
        bad_manifest.mkdir()
        (bad_manifest / "manifest.json").write_text("{not json", encoding="utf-8")
        self.assertIsNone(bgm.resolve_sfx_asset(
            "card_pop", library_dir=bad_manifest, fallback_sfx_dir=empty))

    def _malformed_manifests(self):
        return {
            "invalid utf-8": b"\xff\xfe\x00",
            "invalid json": b"{not json",
            "root is list": b"[]",
            "sfx is not object": json.dumps(
                {"sfx": ["camera_whoosh"]}).encode("utf-8"),
            "sfx entry is not object": json.dumps(
                {"sfx": {"camera_whoosh": "custom/swoosh.wav"}}).encode(
                    "utf-8"),
            "sfx file is not string": json.dumps(
                {"sfx": {"camera_whoosh": {"file": 7}}}).encode("utf-8"),
        }

    def test_malformed_manifest_fails_closed_with_the_index_classification(self):
        lib = self.root / "malformed_lib"
        (lib / "sfx").mkdir(parents=True)
        (lib / "sfx" / "card_pop.wav").write_bytes(
            (self.sfx_dir / "card_pop.wav").read_bytes())
        fallback = self.root / "malformed_fallback"
        fallback.mkdir()
        (fallback / "card_pop.wav").write_bytes(
            (self.sfx_dir / "card_pop.wav").read_bytes())
        for label, payload in self._malformed_manifests().items():
            with self.subTest(case=label):
                (lib / "manifest.json").write_bytes(payload)
                # The cue files exist in both roots, yet a malformed manifest
                # fails closed instead of silently falling through to them.
                self.assertIsNone(bgm.resolve_sfx_asset(
                    "card_pop", library_dir=lib, fallback_sfx_dir=fallback))
                report = bgm.resolve_sfx_asset_report(
                    "card_pop", library_dir=lib, fallback_sfx_dir=fallback)
                self.assertEqual(report["schema"], bgm.SCHEMA)
                self.assertEqual(report["state"], "INVALID_MANIFEST")
                self.assertIsNone(report["path"])
                self.assertTrue(report["reason"])
                if label in ("invalid utf-8", "invalid json", "root is list"):
                    # Manifest-level malformations share one classification and
                    # one reason with index_audio_library.
                    index = bgm.index_audio_library(lib, measure=_measure)
                    self.assertEqual(index["state"], "INVALID_MANIFEST")
                    self.assertEqual(report["reason"], index["reason"])

    def test_valid_manifest_without_sfx_map_still_allows_directory_resolution(self):
        lib = self.root / "plain_lib"
        (lib / "sfx").mkdir(parents=True)
        (lib / "sfx" / "card_pop.wav").write_bytes(
            (self.sfx_dir / "card_pop.wav").read_bytes())
        (lib / "manifest.json").write_text("{}", encoding="utf-8")
        report = bgm.resolve_sfx_asset_report("card_pop", library_dir=lib)
        self.assertEqual(report["state"], "RESOLVED")
        self.assertEqual(report["source"], "library_dir/sfx")
        self.assertEqual(Path(report["path"]),
                         (lib / "sfx" / "card_pop.wav").resolve())

    def test_resolution_report_states_source_and_not_found_reason(self):
        lib = self.root / "report_lib"
        target = lib / "custom" / "swoosh.wav"
        _tiny_wav(target)
        (lib / "manifest.json").write_text(json.dumps(
            {"sfx": {"camera_whoosh": {"file": "custom/swoosh.wav"}}}),
            encoding="utf-8")
        report = bgm.resolve_sfx_asset_report("camera_whoosh", library_dir=lib)
        self.assertEqual(report["state"], "RESOLVED")
        self.assertEqual(report["source"], "manifest")
        self.assertEqual(Path(report["path"]), target.resolve())
        fallback = bgm.resolve_sfx_asset_report(
            "whoosh", fallback_sfx_dir=self.sfx_dir)
        self.assertEqual(fallback["state"], "RESOLVED")
        self.assertEqual(fallback["source"], "fallback_sfx_dir")
        self.assertEqual(Path(fallback["path"]),
                         (self.sfx_dir / "camera_whoosh.wav").resolve())
        empty = self.root / "report_empty"
        empty.mkdir()
        missing = bgm.resolve_sfx_asset_report(
            "alert_buzz", library_dir=empty, fallback_sfx_dir=empty)
        self.assertEqual(missing["state"], "NOT_FOUND")
        self.assertIsNone(missing["path"])
        self.assertTrue(missing["reason"])
        unsafe = bgm.resolve_sfx_asset_report(
            "../outside", fallback_sfx_dir=empty)
        self.assertEqual(unsafe["state"], "NOT_FOUND")
        self.assertIsNone(unsafe["path"])

    def test_manifest_shape_errors_are_reported_identically_by_index_and_sfx(self):
        lib = self.root / "cross_lib"
        (lib / "sfx").mkdir(parents=True)
        (lib / "sfx" / "card_pop.wav").write_bytes(
            (self.sfx_dir / "card_pop.wav").read_bytes())
        payloads = {
            "bgm_tracks is not a list": json.dumps(
                {"bgm_tracks": 5}).encode("utf-8"),
            "bgm_tracks row is not object": json.dumps(
                {"bgm_tracks": ["bgm/real.wav"]}).encode("utf-8"),
            "sfx is not object": json.dumps(
                {"sfx": ["camera_whoosh"]}).encode("utf-8"),
            "sfx entry is not object": json.dumps(
                {"sfx": {"camera_whoosh": "custom.wav"}}).encode("utf-8"),
            "sfx file is not string": json.dumps(
                {"sfx": {"camera_whoosh": {"file": 7}}}).encode("utf-8"),
        }
        for label, payload in payloads.items():
            with self.subTest(case=label):
                (lib / "manifest.json").write_bytes(payload)
                index = bgm.index_audio_library(lib, measure=_measure)
                report = bgm.resolve_sfx_asset_report("card_pop", library_dir=lib)
                self.assertEqual(index["state"], "INVALID_MANIFEST")
                self.assertEqual(report["state"], "INVALID_MANIFEST")
                self.assertEqual(report["reason"], index["reason"])
                self.assertIsNone(report["path"])
                self.assertIsNone(bgm.resolve_sfx_asset(
                    "card_pop", library_dir=lib))

    def test_manifest_sfx_entries_that_cannot_be_used_are_reported(self):
        lib = self.root / "entries_lib"
        (lib / "sfx").mkdir(parents=True)
        _tiny_wav(lib / "custom" / "good.wav")
        _tiny_wav(self.root / "entries_outside.wav")
        empty = self.root / "entries_empty"
        empty.mkdir()
        (lib / "manifest.json").write_text(json.dumps({
            "sfx": {
                "camera_whoosh": {"file": "custom/good.wav"},
                "alert_buzz": {"file": "../entries_outside.wav"},
                "card_pop": {"file": "custom/missing.wav"},
                "node_tick": {},
                "counter_rise": {"file": "manifest.json"},
                "Insight_Chime": {"file": "custom/good.wav"},
            },
        }), encoding="utf-8")
        report = bgm.resolve_sfx_asset_report(
            "alert_buzz", library_dir=lib, fallback_sfx_dir=empty)
        self.assertEqual(report["state"], "NOT_FOUND")
        self.assertIsNone(report["path"])
        rejected = report["rejected_manifest_entries"]
        self.assertEqual([entry["cue"] for entry in rejected],
                         ["alert_buzz", "card_pop", "node_tick", "counter_rise"])
        self.assertEqual([entry["file"] for entry in rejected],
                         ["../entries_outside.wav", "custom/missing.wav", None,
                          "manifest.json"])
        self.assertIn("escapes", rejected[0]["reason"])
        self.assertIn("does not exist", rejected[1]["reason"])
        self.assertIn("no file", rejected[2]["reason"])
        self.assertIn("audio suffix", rejected[3]["reason"])
        self.assertIn("escapes", report["reason"])
        resolved = bgm.resolve_sfx_asset_report(
            "camera_whoosh", library_dir=lib)
        self.assertEqual(resolved["state"], "RESOLVED")
        self.assertEqual(resolved["source"], "manifest")
        self.assertEqual(len(resolved["rejected_manifest_entries"]), 4)
        mixed_case = bgm.resolve_sfx_asset_report(
            "insight_chime", library_dir=lib)
        self.assertEqual(mixed_case["state"], "RESOLVED")
        self.assertEqual(mixed_case["source"], "manifest")
        self.assertEqual(Path(mixed_case["path"]),
                         (lib / "custom" / "good.wav").resolve())
        fallback_resolved = bgm.resolve_sfx_asset_report(
            "card_pop", library_dir=lib, fallback_sfx_dir=self.sfx_dir)
        self.assertEqual(fallback_resolved["state"], "RESOLVED")
        self.assertEqual(fallback_resolved["source"], "fallback_sfx_dir")
        self.assertEqual(
            [entry["cue"]
             for entry in fallback_resolved["rejected_manifest_entries"]],
            ["alert_buzz", "card_pop", "node_tick", "counter_rise"])


class AudioLibraryIndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.lib = self.root / "audio_library"
        (self.lib / "bgm").mkdir(parents=True)

    def _write_rights_record(self, name, *, license_id, synthetic):
        rights_dir = self.lib / "rights"
        rights_dir.mkdir(exist_ok=True)
        (rights_dir / name).write_text(json.dumps({
            "schema": "contentops.media-rights-review/v1",
            "license_id": license_id,
            "source_url": "local-generated",
            "reviewed_by": "Founder",
            "reviewed_at": "2026-10-31",
            "attribution": "",
            "synthetic": synthetic,
        }), encoding="utf-8")
        return f"rights/{name}"

    def _write_manifest(self, rows):
        (self.lib / "manifest.json").write_text(
            json.dumps({"bgm_tracks": rows}), encoding="utf-8")

    def test_evidence_only_rights_disposition_is_not_usable(self):
        _tiny_wav(self.lib / "bgm" / "doc.wav")
        _tiny_wav(self.lib / "bgm" / "owned.wav")
        doc_digest = hashlib.sha256(
            (self.lib / "bgm" / "doc.wav").read_bytes()).hexdigest()
        owned_digest = hashlib.sha256(
            (self.lib / "bgm" / "owned.wav").read_bytes()).hexdigest()
        self._write_manifest([
            {"id": "bgm-evidence", "file": "bgm/doc.wav", "sha256": doc_digest,
             "type": "REAL_DOCUMENT", "evidence_use": "CLAIM_VERIFICATION",
             "usage_scope": "CLAIM_VERIFICATION_ONLY",
             "evidence_capable": True, "moods": ["focused"]},
            {"id": "bgm-owned", "file": "bgm/owned.wav", "sha256": owned_digest,
             "permission": "OWNED", "license": "OWNED-BY-OPERATOR",
             "moods": ["focused"]},
        ])
        index = bgm.index_audio_library(self.lib, measure=_measure)
        self.assertEqual(index["state"], "READY")
        self.assertEqual(index["usable_count"], 1)
        self.assertEqual(index["total_count"], 2)
        by_id = {row["asset_id"]: row for row in index["tracks"]}
        self.assertEqual(by_id["bgm-evidence"]["rights_state"], "EVIDENCE_ONLY")
        self.assertFalse(by_id["bgm-evidence"]["usable"])
        self.assertTrue(any(
            "evidence-only" in reason
            for reason in by_id["bgm-evidence"]["reasons"]))
        self.assertEqual(by_id["bgm-owned"]["rights_state"], "CLEARED_LOCAL")
        self.assertTrue(by_id["bgm-owned"]["usable"])
        selection = bgm.select_track(index, account_slug="x-superplay-1024")
        self.assertEqual(selection["state"], "SELECTED")
        self.assertEqual(selection["selected"]["asset_id"], "bgm-owned")

    def test_canonical_synthetic_rights_metadata_is_rejected(self):
        _tiny_wav(self.lib / "bgm" / "generated.wav")
        digest = hashlib.sha256(
            (self.lib / "bgm" / "generated.wav").read_bytes()).hexdigest()
        synthetic_evidence = self._write_rights_record(
            "synthetic-true.rights.json",
            license_id="OWNED-GENERATED-LOCAL", synthetic=True)
        generated_evidence = self._write_rights_record(
            "synthetic-false.rights.json",
            license_id="OWNED-GENERATED-LOCAL", synthetic=False)
        self._write_manifest([
            {"id": "bgm-declared-synthetic", "file": "bgm/generated.wav",
             "sha256": digest, "moods": ["focused"],
             "rights": {"schema": "contentops.media-rights/v1",
                        "license_id": "OWNED-GENERATED-LOCAL",
                        "review_evidence": synthetic_evidence,
                        "source_url": "local-generated",
                        "reviewed_by": "Founder",
                        "reviewed_at": "2026-10-31",
                        "synthetic": True}},
            {"id": "bgm-generated-license", "file": "bgm/generated.wav",
             "sha256": digest, "moods": ["focused"],
             "rights": {"schema": "contentops.media-rights/v1",
                        "license_id": "OWNED-GENERATED-LOCAL",
                        "review_evidence": generated_evidence,
                        "source_url": "local-generated",
                        "reviewed_by": "Founder",
                        "reviewed_at": "2026-10-31",
                        "synthetic": False}},
        ])
        index = bgm.index_audio_library(self.lib, measure=_measure)
        self.assertEqual(index["state"], "NO_LICENSED_TRACK")
        self.assertEqual(index["usable_count"], 0)
        by_id = {row["asset_id"]: row for row in index["tracks"]}
        for asset_id in ("bgm-declared-synthetic", "bgm-generated-license"):
            with self.subTest(asset_id=asset_id):
                self.assertEqual(by_id[asset_id]["rights_state"],
                                 "REJECTED_SYNTHETIC")
                self.assertFalse(by_id[asset_id]["usable"])

    def test_malformed_manifests_fail_closed_in_structured_form(self):
        cases = {
            "invalid utf-8": b"\xff\xfe\x00",
            "invalid json": b"{not json",
            "root is list": b"[]",
            "root is string": b'"tracks"',
            "entry is not object": json.dumps(
                {"bgm_tracks": ["bgm/real.wav"]}).encode("utf-8"),
            "path is not string": json.dumps({"bgm_tracks": [
                {"file": 7, "moods": ["focused"]}]}).encode("utf-8"),
            "permission is not string": json.dumps({"bgm_tracks": [
                {"file": "bgm/real.wav", "permission": 7}]}).encode("utf-8"),
            "license is not string": json.dumps({"bgm_tracks": [
                {"file": "bgm/real.wav", "license": 7}]}).encode("utf-8"),
            "synthetic is not boolean": json.dumps({"bgm_tracks": [
                {"file": "bgm/real.wav", "synthetic": "false"}]}).encode(
                    "utf-8"),
            "moods is not string or list": json.dumps({"bgm_tracks": [
                {"file": "bgm/real.wav", "moods": 5}]}).encode("utf-8"),
            "moods entry is not string": json.dumps({"bgm_tracks": [
                {"file": "bgm/real.wav", "moods": [5]}]}).encode("utf-8"),
            "rights is not object": json.dumps({"bgm_tracks": [
                {"file": "bgm/real.wav", "rights": "approved"}]}).encode(
                    "utf-8"),
            "rights field is not string": json.dumps({"bgm_tracks": [
                {"file": "bgm/real.wav",
                 "rights": {"license_id": 7}}]}).encode("utf-8"),
        }
        for label, payload in cases.items():
            with self.subTest(case=label):
                (self.lib / "manifest.json").write_bytes(payload)
                index = bgm.index_audio_library(self.lib, measure=_measure)
                self.assertEqual(index["schema"], bgm.SCHEMA)
                self.assertEqual(index["state"], "INVALID_MANIFEST")
                self.assertEqual(index["tracks"], [])
                self.assertEqual(index["usable_count"], 0)
                self.assertEqual(index["total_count"], 0)
                self.assertTrue(index["reason"])

    def test_index_rejects_synthetic_pending_missing_and_sha_mismatch(self):
        _tiny_wav(self.lib / "bgm" / "real.wav")
        _tiny_wav(self.lib / "bgm" / "fake.wav")
        _tiny_wav(self.lib / "bgm" / "pending.wav")
        _tiny_wav(self.lib / "bgm" / "mismatch.wav")
        real_bytes = (self.lib / "bgm" / "real.wav").read_bytes()
        self._write_manifest([
            {"id": "bgm-synth", "file": "bgm/fake.wav",
             "rights_state": "CLEARED_LOCAL", "license": "CC0",
             "synthetic": True, "moods": ["focused"]},
            {"id": "bgm-real", "file": "bgm/real.wav",
             "rights_state": "CLEARED_LOCAL", "license": "CC0",
             "permission": "OWNED",
             "synthetic": False, "moods": ["focused"],
             "sha256": hashlib.sha256(real_bytes).hexdigest()},
            {"id": "bgm-pending", "file": "bgm/pending.wav",
             "rights_state": "PENDING_HUMAN_REVIEW", "license": "CC0",
             "moods": ["focused"]},
            {"id": "bgm-missing", "file": "bgm/missing.wav",
             "rights_state": "CLEARED_LOCAL", "license": "CC0",
             "moods": ["focused"]},
            {"id": "bgm-mismatch", "file": "bgm/mismatch.wav",
             "rights_state": "CLEARED_LOCAL", "license": "CC0",
             "sha256": "0" * 64, "moods": ["focused"]},
            {"id": "bgm-nolicense", "file": "bgm/real.wav",
             "rights_state": "CLEARED_LOCAL", "moods": ["focused"],
             "sha256": hashlib.sha256(real_bytes).hexdigest()},
        ])
        index = bgm.index_audio_library(self.lib, measure=_measure)
        self.assertEqual(index["schema"], bgm.SCHEMA)
        self.assertEqual(index["state"], "READY")
        self.assertEqual(index["usable_count"], 1)
        self.assertEqual(index["total_count"], 6)
        by_id = {row["asset_id"]: row for row in index["tracks"]}
        self.assertEqual(by_id["bgm-synth"]["rights_state"], "REJECTED_SYNTHETIC")
        self.assertFalse(by_id["bgm-synth"]["usable"])
        self.assertTrue(by_id["bgm-real"]["usable"])
        self.assertEqual(by_id["bgm-real"]["integrated_lufs"], -20.0)
        self.assertFalse(by_id["bgm-pending"]["usable"])
        self.assertFalse(by_id["bgm-missing"]["usable"])
        self.assertFalse(by_id["bgm-mismatch"]["usable"])
        self.assertTrue(any("sha256" in r for r in by_id["bgm-mismatch"]["reasons"]))
        self.assertEqual(by_id["bgm-nolicense"]["rights_state"], "PENDING_HUMAN_REVIEW")
        self.assertFalse(by_id["bgm-nolicense"]["usable"])
        selection = bgm.select_track(
            index, account_slug="x-superplay-future-intelligence")
        self.assertEqual(selection["state"], "SELECTED")
        self.assertEqual(selection["selected"]["asset_id"], "bgm-real")

    def test_index_marks_missing_sha256_as_pending_human_review(self):
        _tiny_wav(self.lib / "bgm" / "nosha.wav")
        self._write_manifest([
            {"id": "bgm-nosha", "file": "bgm/nosha.wav",
             "rights_state": "CLEARED_LOCAL", "license": "CC0",
             "moods": ["focused"]},
        ])
        index = bgm.index_audio_library(self.lib, measure=_measure)
        self.assertEqual(index["state"], "NO_LICENSED_TRACK")
        self.assertEqual(index["usable_count"], 0)
        row = index["tracks"][0]
        self.assertEqual(row["asset_id"], "bgm-nosha")
        self.assertEqual(row["rights_state"], "PENDING_HUMAN_REVIEW")
        self.assertFalse(row["usable"])
        self.assertTrue(any("sha256" in r for r in row["reasons"]))

    def test_self_declared_rights_state_without_canonical_clearance_fails_closed(self):
        data = _tiny_wav(self.lib / "bgm" / "self.wav").read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        self._write_manifest([
            {"id": "bgm-self", "file": "bgm/self.wav",
             "rights_state": "CLEARED_LOCAL", "license": "CC0",
             "sha256": digest, "moods": ["focused"]},
            {"id": "bgm-arbitrary", "file": "bgm/self.wav",
             "rights_state": "TOTALLY_APPROVED", "license": "CC0",
             "sha256": digest, "moods": ["focused"]},
        ])
        index = bgm.index_audio_library(self.lib, measure=_measure)
        self.assertEqual(index["state"], "NO_LICENSED_TRACK")
        self.assertEqual(index["usable_count"], 0)
        by_id = {row["asset_id"]: row for row in index["tracks"]}
        for asset_id in ("bgm-self", "bgm-arbitrary"):
            with self.subTest(asset_id=asset_id):
                self.assertEqual(by_id[asset_id]["rights_state"],
                                 "PENDING_HUMAN_REVIEW")
                self.assertFalse(by_id[asset_id]["usable"])
        selection = bgm.select_track(
            index, account_slug="x-superplay-future-intelligence")
        self.assertEqual(selection["state"], "NO_LICENSED_TRACK")
        self.assertIsNone(selection["selected"])
        self._write_manifest([
            {"id": "bgm-canonical", "file": "bgm/self.wav",
             "rights_state": "TOTALLY_APPROVED", "license": "OWNED-BY-OPERATOR",
             "permission": "OWNED", "sha256": digest, "moods": ["focused"]},
        ])
        canonical = bgm.index_audio_library(self.lib, measure=_measure)
        self.assertEqual(canonical["state"], "READY")
        self.assertEqual(canonical["tracks"][0]["rights_state"],
                         "CLEARED_LOCAL")

    def test_non_list_bgm_tracks_fails_closed(self):
        for bad in (5, {}, "tracks", True):
            with self.subTest(bgm_tracks=bad):
                (self.lib / "manifest.json").write_text(
                    json.dumps({"bgm_tracks": bad}), encoding="utf-8")
                index = bgm.index_audio_library(self.lib, measure=_measure)
                self.assertEqual(index["state"], "INVALID_MANIFEST")
                self.assertEqual(index["usable_count"], 0)
                self.assertEqual(index["tracks"], [])
                self.assertIn("bgm_tracks", index["reason"])

    def test_index_refuses_path_escape_and_requires_explicit_root(self):
        outside = _tiny_wav(self.root / "outside.wav")
        self._write_manifest([
            {"id": "escape-rel", "file": "../outside.wav",
             "rights_state": "CLEARED_LOCAL", "license": "CC0",
             "moods": ["focused"]},
            {"id": "escape-abs", "file": str(outside),
             "rights_state": "CLEARED_LOCAL", "license": "CC0",
             "moods": ["focused"]},
        ])
        index = bgm.index_audio_library(self.lib, measure=_measure)
        self.assertEqual(index["state"], "NO_LICENSED_TRACK")
        self.assertEqual(index["usable_count"], 0)
        self.assertEqual(index["tracks"], [])
        self.assertNotIn("contentops.audio-library/v1", json.dumps(index))
        empty = self.root / "empty"
        empty.mkdir()
        missing = bgm.index_audio_library(empty, measure=_measure)
        self.assertEqual(missing["state"], "NO_LOCAL_TRACKS")
        self.assertEqual(missing["usable_count"], 0)
        with self.assertRaises(TypeError):
            bgm.index_audio_library()

    def test_invalid_rows_are_reported_not_silently_dropped(self):
        good_bytes = _tiny_wav(self.lib / "bgm" / "good.wav").read_bytes()
        outside = _tiny_wav(self.root / "outside.wav")
        self._write_manifest([
            {"id": "bgm-good", "file": "bgm/good.wav", "permission": "OWNED",
             "license": "OWNED-BY-OPERATOR", "moods": ["focused"],
             "sha256": hashlib.sha256(good_bytes).hexdigest()},
            {"id": "bgm-no-file", "moods": ["focused"]},
            {"id": "bgm-non-audio", "file": "bgm/notes.txt",
             "moods": ["focused"]},
            {"id": "bgm-escape-rel", "file": "../outside.wav",
             "moods": ["focused"]},
            {"id": "bgm-escape-abs", "file": str(outside),
             "moods": ["focused"]},
        ])
        index = bgm.index_audio_library(self.lib, measure=_measure)
        self.assertEqual(index["state"], "READY")
        self.assertEqual(index["usable_count"], 1)
        self.assertEqual(index["total_count"], 1)
        self.assertEqual([row["asset_id"] for row in index["tracks"]],
                         ["bgm-good"])
        self.assertEqual(index["invalid_count"], 4)
        self.assertEqual(
            [row["row_index"] for row in index["invalid_rows"]], [1, 2, 3, 4])
        self.assertEqual(
            [row["asset_id"] for row in index["invalid_rows"]],
            ["bgm-no-file", "bgm-non-audio", "bgm-escape-rel",
             "bgm-escape-abs"])
        self.assertEqual(
            [row["file"] for row in index["invalid_rows"]],
            [None, "bgm/notes.txt", "../outside.wav", str(outside)])
        reasons = [row["reason"] for row in index["invalid_rows"]]
        self.assertIn("no path or file", reasons[0])
        self.assertIn("audio suffix", reasons[1])
        self.assertIn("escapes", reasons[2])
        self.assertIn("escapes", reasons[3])
        self.assertNotIn("bgm-no-file",
                         [row["asset_id"] for row in index["tracks"]])

    def test_unrecognized_rights_disposition_fails_closed(self):
        data = _tiny_wav(self.lib / "bgm" / "unshaped.wav").read_bytes()
        self._write_manifest([
            {"id": "bgm-unshaped", "file": "bgm/unshaped.wav",
             "permission": "OWNED", "license": "OWNED-BY-OPERATOR",
             "moods": ["focused"],
             "sha256": hashlib.sha256(data).hexdigest()},
        ])
        with mock.patch.object(
                bgm, "validate_declared_asset",
                return_value={"schema": "contentops.media-rights-claim/v1"}):
            index = bgm.index_audio_library(self.lib, measure=_measure)
        self.assertEqual(index["state"], "NO_LICENSED_TRACK")
        self.assertEqual(index["usable_count"], 0)
        row = index["tracks"][0]
        self.assertEqual(row["rights_state"], "PENDING_HUMAN_REVIEW")
        self.assertFalse(row["usable"])
        self.assertTrue(any("does not authorize" in reason
                            for reason in row["reasons"]))

    def test_only_invalid_rows_are_reported_without_becoming_tracks(self):
        self._write_manifest([
            {"id": "bgm-blank", "file": "   "},
            {"id": "bgm-text", "file": "bgm/readme.md"},
        ])
        index = bgm.index_audio_library(self.lib, measure=_measure)
        self.assertEqual(index["state"], "NO_LICENSED_TRACK")
        self.assertEqual(index["tracks"], [])
        self.assertEqual(index["usable_count"], 0)
        self.assertEqual(index["total_count"], 0)
        self.assertEqual(index["invalid_count"], 2)
        self.assertEqual(
            [row["row_index"] for row in index["invalid_rows"]], [0, 1])
        self.assertIsNone(index["invalid_rows"][0]["file"])
        self.assertEqual(index["invalid_rows"][1]["file"], "bgm/readme.md")
        empty = self.root / "empty"
        empty.mkdir()
        missing = bgm.index_audio_library(empty, measure=_measure)
        self.assertEqual(missing["invalid_rows"], [])
        self.assertEqual(missing["invalid_count"], 0)


class LocalTrackIndexShareTests(unittest.TestCase):
    """index_local_tracks shares _assess_local_track with the audio library."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name) / "repo" / "projects" / "p1"
        (self.project / "assets" / "bgm").mkdir(parents=True)
        self.manifest = self.project / "sources" / "assets.json"

    def _row(self, name, data, **extra):
        row = {
            "id": f"bgm-{name}", "type": "BGM", "permission": "OWNED",
            "license": "OWNED-BY-OPERATOR", "author": "Founder",
            "source_url": "",
            "sha256": hashlib.sha256(data).hexdigest(),
            "repo_relative_path": f"assets/bgm/{name}.wav",
            "moods": ["focused"],
        }
        row.update(extra)
        return row

    def test_shared_assessment_rejects_synthetic_and_evidence_only_rows(self):
        owned = b"RIFF-WAVE-owned"
        synth = b"RIFF-WAVE-synth"
        generated = b"RIFF-WAVE-generated"
        document = b"RIFF-WAVE-doc"
        for name, data in (("owned", owned), ("synth", synth),
                           ("generated", generated), ("doc", document)):
            (self.project / "assets" / "bgm" / f"{name}.wav").write_bytes(data)
        rows = [
            self._row("owned", owned),
            self._row("synth", synth, synthetic=True),
            self._row("generated", generated,
                      license="OWNED-GENERATED-LOCAL"),
            {"id": "bgm-doc-evidence", "type": "REAL_DOCUMENT",
             "evidence_use": "CLAIM_VERIFICATION",
             "usage_scope": "CLAIM_VERIFICATION_ONLY",
             "evidence_capable": True,
             "repo_relative_path": "assets/bgm/doc.wav",
             "sha256": hashlib.sha256(document).hexdigest(),
             "moods": ["focused"]},
        ]
        self.manifest.parent.mkdir(parents=True, exist_ok=True)
        self.manifest.write_text(json.dumps(
            {"schema": bgm.MANIFEST_SCHEMA, "assets": rows}), encoding="utf-8")
        index = bgm.index_local_tracks(self.project, measure=_measure)
        self.assertEqual(index["state"], "READY")
        self.assertEqual(index["usable_count"], 1)
        by_id = {row["asset_id"]: row for row in index["tracks"]}
        self.assertEqual(by_id["bgm-owned"]["rights_state"], "CLEARED_LOCAL")
        self.assertTrue(by_id["bgm-owned"]["usable"])
        self.assertEqual(by_id["bgm-synth"]["rights_state"],
                         "REJECTED_SYNTHETIC")
        self.assertFalse(by_id["bgm-synth"]["usable"])
        self.assertEqual(by_id["bgm-generated"]["rights_state"],
                         "REJECTED_SYNTHETIC")
        self.assertFalse(by_id["bgm-generated"]["usable"])
        self.assertEqual(by_id["bgm-doc-evidence"]["rights_state"],
                         "EVIDENCE_ONLY")
        self.assertFalse(by_id["bgm-doc-evidence"]["usable"])


class CatalogNonInterferenceTests(unittest.TestCase):
    def test_bgm_planner_declares_no_second_audio_library_catalog(self):
        source = Path(bgm.__file__).read_text(encoding="utf-8")
        self.assertNotIn("contentops.audio-library/v1", source)
        self.assertFalse(hasattr(bgm, "AUDIO_LIB_SCHEMA"))
        catalog = json.loads(
            (ROOT / "config" / "media" / "bgm-library.json").read_text(
                encoding="utf-8"))
        self.assertEqual(catalog["schema"], "contentops.bgm-library/v1")
        self.assertEqual(
            [track["id"] for track in catalog["tracks"]],
            ["the-king", "winning-game", "among-the-stars", "lifetime",
             "coming-days"])
        self.assertFalse(
            (ROOT / "assets" / "audio_library" / "manifest.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
