"""Offline tests for local BGM rights, mood selection and loudness-aware mixing.

CI runs this file directly: ``python tests/test_bgm_planner.py``. No ffmpeg,
no audio vendor, no paid call: loudness measurements are injected.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.media.audio import AudioMeasurements  # noqa: E402
from contentops.media import bgm_planner as bgm  # noqa: E402


def _measure(path=None):
    return AudioMeasurements(duration_s=30.0, integrated_lufs=-20.0,
                             true_peak_db=-3.0, peak_db=-4.0,
                             loudness_range_lu=5.0)


def _track_row(name, data, *, moods, permission="OWNED", with_rights=False):
    row = {
        "id": f"bgm-{name}", "type": "BGM", "permission": permission,
        "license": "OWNED-BY-OPERATOR", "author": "Founder",
        "source_url": "", "sha256": hashlib.sha256(data).hexdigest(),
        "repo_relative_path": f"assets/bgm/{name}.wav", "moods": moods,
    }
    if with_rights:
        row["rights"] = {}
    return row


def _manifest(project, rows):
    path = project / "sources" / "assets.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": bgm.MANIFEST_SCHEMA, "assets": rows},
                               ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _tiny_wav(path, frames=4800):
    """Write a tiny mono 48 kHz PCM WAV and return its path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(48000)
        wf.writeframes(b"\x00\x00" * frames)
    return path


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name) / "repo" / "projects" / "p1"
        (self.project / "assets" / "bgm").mkdir(parents=True)

    def test_no_manifest_means_no_bgm_and_no_download(self):
        index = bgm.index_local_tracks(self.project, measure=_measure)
        self.assertEqual(index["state"], "NO_LOCAL_TRACKS")
        selection = bgm.select_track(index, account_slug="x-superplay-1024")
        self.assertEqual(selection["state"], "NO_LICENSED_TRACK")
        plan = bgm.no_bgm_plan(selection["reason"])
        self.assertEqual(plan["state"], "NO_BGM")
        self.assertFalse(plan["download_attempted"])
        self.assertEqual(bgm.attribution_manifest(selection)["items"], [])

    def test_hash_mismatch_and_pending_rights_are_refused(self):
        good = b"RIFF-WAVE-calm"
        bad = b"RIFF-WAVE-changed"
        (self.project / "assets" / "bgm" / "calm.wav").write_bytes(bad)
        (self.project / "assets" / "bgm" / "pending.wav").write_bytes(good)
        _manifest(self.project, [
            _track_row("calm", good, moods=["calm"]),
            _track_row("pending", good, moods=["calm"], permission="LICENSED"),
        ])
        index = bgm.index_local_tracks(self.project, measure=_measure)
        self.assertEqual(index["state"], "NO_LICENSED_TRACK")
        by_id = {row["asset_id"]: row for row in index["tracks"]}
        self.assertFalse(by_id["bgm-calm"]["usable"])
        self.assertTrue(any("sha256" in r for r in by_id["bgm-calm"]["reasons"]))
        self.assertEqual(by_id["bgm-pending"]["rights_state"], "PENDING_HUMAN_REVIEW")
        self.assertFalse(by_id["bgm-pending"]["usable"])

    def test_owned_hash_verified_track_is_indexed_with_loudness(self):
        data = b"RIFF-WAVE-calm"
        (self.project / "assets" / "bgm" / "calm.wav").write_bytes(data)
        (self.project / "assets" / "bgm" / "energetic.wav").write_bytes(b"RIFF-WAVE-fast")
        _manifest(self.project, [
            _track_row("calm", data, moods=["calm", "focused"]),
            _track_row("energetic", b"RIFF-WAVE-fast", moods=["energetic"]),
        ])
        index = bgm.index_local_tracks(self.project, measure=_measure)
        self.assertEqual(index["state"], "READY")
        self.assertEqual(index["usable_count"], 2)
        row = index["tracks"][0]
        self.assertEqual(row["integrated_lufs"], -20.0)
        self.assertEqual(row["true_peak_db"], -3.0)
        self.assertEqual(row["rights_state"], "CLEARED_LOCAL")


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.index = {
            "schema": bgm.SCHEMA, "state": "READY",
            "tracks": [
                {"asset_id": "calm", "path": "calm.wav", "sha256": "a" * 64,
                 "license_id": "OWNED-BY-OPERATOR", "author": "Founder",
                 "moods": ["calm"], "duration_s": 30.0,
                 "integrated_lufs": -20.0, "true_peak_db": -3.0,
                 "rights_state": "CLEARED_LOCAL", "usable": True},
                {"asset_id": "energetic", "path": "energetic.wav", "sha256": "b" * 64,
                 "license_id": "OWNED-BY-OPERATOR", "author": "Founder",
                 "moods": ["energetic"], "duration_s": 30.0,
                 "integrated_lufs": -14.0, "true_peak_db": -3.0,
                 "rights_state": "CLEARED_LOCAL", "usable": True},
            ],
        }

    def test_account_dna_and_content_type_pick_the_matching_mood(self):
        engineering = bgm.select_track(
            self.index, account_slug="x-superplay-future-intelligence",
            content_type="engineering_deep_dive")
        self.assertEqual(engineering["selected"]["asset_id"], "calm")
        demo = bgm.select_track(
            self.index, account_slug="x-superplay-1024",
            content_type="product_demo")
        self.assertEqual(demo["selected"]["asset_id"], "energetic")
        self.assertTrue(engineering["rejected"])

    def test_attribution_manifest_is_generated_from_real_metadata(self):
        selection = bgm.select_track(self.index,
                                     account_slug="x-superplay-future-intelligence")
        manifest = bgm.attribution_manifest(selection)
        self.assertEqual(manifest["state"], "REQUIRED")
        self.assertEqual(len(manifest["items"]), 1)
        self.assertIn("Founder", manifest["credits_text"])
        self.assertEqual(manifest["items"][0]["license_id"], "OWNED-BY-OPERATOR")


class MixPlanTests(unittest.TestCase):
    def test_gain_is_derived_from_measured_lufs_not_a_fixed_percentage(self):
        voice = AudioMeasurements(integrated_lufs=-16.0, true_peak_db=-2.0,
                                  loudness_range_lu=4.0, duration_s=65.9)
        quiet = AudioMeasurements(integrated_lufs=-25.0, true_peak_db=-6.0, duration_s=90.0)
        loud = AudioMeasurements(integrated_lufs=-14.0, true_peak_db=-2.0, duration_s=90.0)
        quiet_plan = bgm.build_mix_plan(voice, quiet, target_duration_s=65.9)
        loud_plan = bgm.build_mix_plan(voice, loud, target_duration_s=65.9)
        self.assertEqual(quiet_plan["state"], "PLANNED")
        self.assertEqual(quiet_plan["target_track_lufs"], -34.0)
        self.assertEqual(quiet_plan["gain_db"], -9.0)
        self.assertEqual(loud_plan["gain_db"], -20.0)
        self.assertNotEqual(quiet_plan["gain_db"], loud_plan["gain_db"])
        self.assertNotEqual(quiet_plan["duck"]["makeup_db"], loud_plan["duck"]["makeup_db"])
        self.assertIn("measured", quiet_plan["gain_basis"])

    def test_unmeasured_audio_refuses_to_guess_a_volume(self):
        voice = AudioMeasurements(integrated_lufs=None)
        track = AudioMeasurements(integrated_lufs=None)
        plan = bgm.build_mix_plan(voice, track, target_duration_s=30.0)
        self.assertEqual(plan["state"], "UNMEASURED_AUDIO")
        self.assertFalse(plan["bgm_enabled"])
        self.assertIn("no fixed volume fallback", plan["reason"])

    def test_true_peak_ceiling_clamps_gain_and_short_track_loops_at_input(self):
        voice = AudioMeasurements(integrated_lufs=-16.0, true_peak_db=-2.0)
        hot = AudioMeasurements(integrated_lufs=-50.0, true_peak_db=0.0,
                                duration_s=8.0)
        plan = bgm.build_mix_plan(voice, hot, target_duration_s=65.9)
        self.assertTrue(any("clamped" in c for c in plan["loudness_checks"]))
        self.assertEqual(plan["input"]["stream_loop"], -1)
        self.assertTrue(plan["duration"]["loop"])
        self.assertIn("sidechaincompress", plan["ffmpeg_filter_complex"])
        self.assertIn("afade=t=in", plan["ffmpeg_filter_complex"])
        self.assertIn("atrim", plan["ffmpeg_filter_complex"])

    def test_duck_threshold_follows_the_voice_loudness(self):
        quiet_voice = AudioMeasurements(integrated_lufs=-22.0, true_peak_db=-4.0)
        loud_voice = AudioMeasurements(integrated_lufs=-14.0, true_peak_db=-2.0)
        track = AudioMeasurements(integrated_lufs=-20.0, true_peak_db=-3.0, duration_s=90.0)
        self.assertLess(
            bgm.build_mix_plan(quiet_voice, track, target_duration_s=30.0)["duck"]["threshold_db"],
            bgm.build_mix_plan(loud_voice, track, target_duration_s=30.0)["duck"]["threshold_db"])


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
        # A clamped span shorter than 0.20 s is dropped.
        self.assertEqual(bgm.normalize_bgm_dropouts(
            [{"dropout_ms": 1000, "duration_s": 0.40}], max_duration_s=0.75), [])
        # A span starting at or after the timeline end is dropped.
        self.assertEqual(bgm.normalize_bgm_dropouts(
            [{"dropout_ms": 5000, "duration_s": 0.40}], max_duration_s=3.0), [])

    def test_zero_negative_or_non_finite_max_duration_yields_no_spans(self):
        cue = [{"dropout_ms": 1000, "duration_s": 0.40}]
        self.assertEqual(bgm.normalize_bgm_dropouts(cue, max_duration_s=0.0), [])
        self.assertEqual(bgm.normalize_bgm_dropouts(cue, max_duration_s=0), [])
        self.assertEqual(bgm.normalize_bgm_dropouts(cue, max_duration_s=-3.0), [])
        self.assertEqual(
            bgm.normalize_bgm_dropouts(cue, max_duration_s=float("nan")), [])
        self.assertEqual(
            bgm.normalize_bgm_dropouts(cue, max_duration_s=float("inf")), [])
        self.assertEqual(
            bgm.normalize_bgm_dropouts(cue, max_duration_s=float("-inf")), [])
        # An explicit None still means "no timeline clamp".
        self.assertEqual(bgm.normalize_bgm_dropouts(cue, max_duration_s=None),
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
        self.assertTrue(
            forward.startswith(
                "asetnsamples=n=480:p=0,volume='if(between(t,1.1000,1.5000),"))
        self.assertIn("if(between(t,2.6000,3.0000),", forward)


class ChapterTransitionTests(unittest.TestCase):
    XFADE_SEGMENTS = [
        ("s0", 1.0, False), ("s1", 1.0, False), ("s2", 1.0, True),
        ("s3", 1.0, False), ("s4", 1.0, False), ("s5", 1.0, False),
    ]

    def test_chapter_xfade_plan_preserves_duration_and_keeps_hard_cuts_dominant(self):
        segments = self.XFADE_SEGMENTS
        plan = bgm.plan_chapter_transitions(segments)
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
            sum(d for _, d, _ in segments)
            + plan["chapter_transitions"] * plan["pad_s"]
            - plan["chapter_transitions"] * plan["overlap_s"],
            plan["duration_s"],
            places=4,
        )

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
            self.assertEqual(
                [p.name for p in written],
                [f"{name}.wav" for name in self.EXPECTED_NAMES])
            for path in written:
                name = path.stem
                with wave.open(str(path), "rb") as wf:
                    self.assertEqual(wf.getnchannels(), 1)
                    self.assertEqual(wf.getsampwidth(), 2)
                    self.assertEqual(wf.getframerate(), 48000)
                    frames = wf.getnframes()
                expected_ms = self.EXPECTED_MS[name]
                self.assertEqual(frames, int(48000 * expected_ms / 1000.0))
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

    def test_unsafe_names_and_missing_cues_return_none(self):
        empty = self.root / "empty"
        empty.mkdir()
        for bad in ("", "   ", "../outside", "../../etc/passwd",
                    "camera/whoosh", "whoosh.wav"):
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


class AudioLibraryIndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.lib = self.root / "audio_library"
        (self.lib / "bgm").mkdir(parents=True)

    def _write_manifest(self, rows):
        (self.lib / "manifest.json").write_text(
            json.dumps({"bgm_tracks": rows}), encoding="utf-8")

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
             "rights_state": "CLEARED_LOCAL", "moods": ["focused"]},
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


class CatalogNonInterferenceTests(unittest.TestCase):
    def test_bgm_planner_declares_no_second_audio_library_catalog(self):
        source = Path(bgm.__file__).read_text(encoding="utf-8")
        self.assertNotIn("contentops.audio-library/v1", source)
        self.assertFalse(hasattr(bgm, "AUDIO_LIB_SCHEMA"))
        catalog = json.loads(
            (ROOT / "config" / "media" / "bgm-library.json").read_text(encoding="utf-8"))
        self.assertEqual(catalog["schema"], "contentops.bgm-library/v1")
        self.assertEqual(
            [track["id"] for track in catalog["tracks"]],
            ["the-king", "winning-game", "among-the-stars", "lifetime", "coming-days"])
        self.assertFalse((ROOT / "assets" / "audio_library" / "manifest.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
