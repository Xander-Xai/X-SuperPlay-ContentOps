"""Offline tests for the operator BGM library, its M5 stage and the gate policy.

Run standalone: ``python tests/test_bgm_library.py``. No ffmpeg, no provider,
no network and no download: all audio bytes are tiny synthetic fixtures.
"""

from __future__ import annotations

import array
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import unittest
import uuid
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import production_gates as gates  # noqa: E402
import make_content  # noqa: E402
from contentops.media import bgm_library as lib  # noqa: E402
from contentops.media.audio import AudioMeasurements  # noqa: E402
from contentops.paths import relative_label  # noqa: E402

MANIFEST = ROOT / "config" / "media" / "bgm-library.json"
FIVE_TITLES = ["The king", "Winning game", "Among the stars", "Lifetime", "Coming days"]
FIVE_IDS = ["the-king", "winning-game", "among-the-stars", "lifetime", "coming-days"]


def _rights_record(audio_sha256=None, **overrides):
    record = {
        "schema": "contentops.media-rights-review/v1",
        "license_id": "OWNED-BY-OPERATOR",
        "source_url": "OWNED",
        "reviewed_by": "fixture-reviewer",
        "reviewed_at": "2026-10-31",
        "attribution": "operator-owned synthetic test track",
        "synthetic": False,
    }
    if audio_sha256 is not None:
        record["audio_sha256"] = audio_sha256
    record.update(overrides)
    return record


def _write_usable_track(root: Path, track_id: str, filename: str,
                        data: bytes | None = None) -> bytes:
    root.mkdir(parents=True, exist_ok=True)
    body = data if data is not None else f"synthetic-{track_id}-audio".encode("utf-8")
    (root / filename).write_bytes(body)
    (root / f"{track_id}.rights.json").write_text(
        json.dumps(_rights_record(hashlib.sha256(body).hexdigest()),
                   ensure_ascii=False, indent=2), encoding="utf-8")
    return body


def _write_tone_wav(path: Path, seconds: float, amplitude, *, sample_rate: int = 48000):
    """Write a mono 16-bit synthetic calibration tone (never music)."""
    def amp_at(t):
        return amplitude(t) if callable(amplitude) else float(amplitude)

    frames = array.array("h", (
        int(max(-1.0, min(1.0, amp_at(i / sample_rate)
                          * math.sin(2 * math.pi * 440.0 * i / sample_rate))) * 32767)
        for i in range(int(round(seconds * sample_rate)))
    ))
    if sys.byteorder == "big":
        frames.byteswap()
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(frames.tobytes())
    return path


def _ebur128_integrated(args, *, timeout: int = 120) -> float:
    """Independent ffmpeg ebur128 reading of the placed window (test oracle)."""
    from process_utils import hidden_run
    result = hidden_run(
        ["ffmpeg", "-hide_banner", "-nostdin", *args,
         "-af", "ebur128=peak=true", "-f", "null", "-"],
        timeout=timeout)
    values = re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", result.stderr or "")
    if result.returncode != 0 or not values:
        raise AssertionError(f"ebur128 did not report loudness: {result.stderr[-300:]}")
    return float(values[-1])


def _measure_stub(voice_lufs=-16.0, track_lufs=-10.0, *,
                  voice_peak=-2.1, track_peak=-3.1,
                  track_true_peak=-3.0, voice_duration=5.0, track_duration=30.0):
    def measure(path, *, window_s=None, loop=False):
        if path.name == "narration.wav":
            duration = voice_duration if window_s is None else min(window_s, voice_duration)
            return AudioMeasurements(
                duration_s=duration, integrated_lufs=voice_lufs,
                true_peak_db=-2.0, peak_db=voice_peak, loudness_range_lu=4.0,
                window_s=window_s, source_duration_s=voice_duration,
                looped=(False if window_s is not None else None))
        if window_s is None:
            duration, looped = track_duration, None
        else:
            duration = window_s if loop else min(window_s, track_duration)
            looped = bool(loop and track_duration < window_s)
        return AudioMeasurements(
            duration_s=duration, integrated_lufs=track_lufs,
            true_peak_db=track_true_peak, peak_db=track_peak, loudness_range_lu=5.0,
            window_s=window_s, source_duration_s=track_duration, looped=looped)
    return measure


def _repo_label(path: Path, repo_root: Path) -> str:
    return relative_label(path, repo_root)


class CatalogTests(unittest.TestCase):
    def test_catalog_declares_the_five_operator_tracks(self):
        catalog = lib.load_library(MANIFEST)
        self.assertEqual(catalog["schema"], lib.LIBRARY_SCHEMA)
        self.assertEqual([row["title"] for row in catalog["tracks"]], FIVE_TITLES)
        self.assertEqual([row["id"] for row in catalog["tracks"]], FIVE_IDS)
        self.assertGreaterEqual(catalog["max_db_below_voice"], 18.0)
        self.assertEqual(catalog["local_root"], "assert/bgm")

    def test_invalid_catalog_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "library.json"
            cases = [
                {"schema": "wrong", "tracks": [{"id": "a", "title": "A"}]},
                {"schema": lib.LIBRARY_SCHEMA, "tracks": []},
                {"schema": lib.LIBRARY_SCHEMA,
                 "tracks": [{"id": "a", "title": "A"}, {"id": "a", "title": "B"}]},
                {"schema": lib.LIBRARY_SCHEMA, "max_db_below_voice": 10,
                 "tracks": [{"id": "a", "title": "A"}]},
                {"schema": lib.LIBRARY_SCHEMA, "default_volume": 0,
                 "tracks": [{"id": "a", "title": "A"}]},
                {"schema": lib.LIBRARY_SCHEMA, "local_root": "../escape",
                 "tracks": [{"id": "a", "title": "A"}]},
            ]
            for payload in cases:
                bad.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(lib.BgmLibraryError):
                    lib.load_library(bad)


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "bgm"
        self.catalog = lib.load_library(MANIFEST)

    def test_title_or_id_match_and_rights_record_make_a_track_usable(self):
        body = _write_usable_track(self.root, "the-king", "The king.mp3")
        _write_usable_track(self.root, "winning-game", "WINNING_GAME.wav")
        resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)
        self.assertEqual(resolved["state"], "READY")
        by_id = {row["id"]: row for row in resolved["tracks"]}
        self.assertEqual(by_id["the-king"]["state"], lib.USABLE)
        self.assertEqual(by_id["the-king"]["file_name"], "The king.mp3")
        self.assertEqual(by_id["the-king"]["sha256"],
                         hashlib.sha256(body).hexdigest())
        self.assertEqual(by_id["the-king"]["rights"]["license_id"], "OWNED-BY-OPERATOR")
        self.assertEqual(by_id["winning-game"]["state"], lib.USABLE)
        self.assertEqual(by_id["lifetime"]["state"], lib.MISSING_FILE)
        self.assertEqual(resolved["usable_count"], 2)

    def test_missing_or_refused_rights_stays_pending(self):
        self.root.mkdir(parents=True)
        (self.root / "lifetime.mp3").write_bytes(b"synthetic-lifetime")
        resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)
        row = next(item for item in resolved["tracks"] if item["id"] == "lifetime")
        self.assertEqual(row["state"], lib.RIGHTS_PENDING)
        self.assertTrue(any("rights record missing" in p for p in row["problems"]))
        # A software licence cannot clear media; fail closed as well.
        (self.root / "lifetime.rights.json").write_text(
            json.dumps(_rights_record(hashlib.sha256(b"synthetic-lifetime").hexdigest(),
                                      license_id="MIT")), encoding="utf-8")
        resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)
        row = next(item for item in resolved["tracks"] if item["id"] == "lifetime")
        self.assertEqual(row["state"], lib.RIGHTS_PENDING)
        self.assertTrue(any("refused" in p for p in row["problems"]))

    def test_rights_record_must_bind_the_current_audio_bytes(self):
        body = _write_usable_track(self.root, "the-king", "The king.mp3")
        self.assertEqual(
            next(item for item in lib.resolve_library(
                self.catalog, ROOT, library_root=self.root)["tracks"]
                 if item["id"] == "the-king")["state"], lib.USABLE)
        # A replacement file with the same name must not reuse the old approval.
        (self.root / "The king.mp3").write_bytes(b"unreviewed-replacement-audio")
        resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)
        row = next(item for item in resolved["tracks"] if item["id"] == "the-king")
        self.assertEqual(row["state"], lib.RIGHTS_PENDING)
        self.assertTrue(any("different audio bytes" in p for p in row["problems"]))
        # Restore the reviewed bytes, then remove the binding field entirely.
        (self.root / "The king.mp3").write_bytes(body)
        (self.root / "the-king.rights.json").write_text(
            json.dumps(_rights_record()), encoding="utf-8")
        resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)
        row = next(item for item in resolved["tracks"] if item["id"] == "the-king")
        self.assertEqual(row["state"], lib.RIGHTS_PENDING)
        self.assertTrue(any("audio_sha256" in p for p in row["problems"]))

    def test_ambiguous_or_missing_files_are_refused(self):
        _write_usable_track(self.root, "the-king", "The king.mp3")
        (self.root / "the-king.wav").write_bytes(b"second-copy")
        resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)
        row = next(item for item in resolved["tracks"] if item["id"] == "the-king")
        self.assertEqual(row["state"], lib.AMBIGUOUS_FILE)
        missing = lib.resolve_library(self.catalog, ROOT,
                                      library_root=Path(self.tmp.name) / "absent")
        self.assertEqual(missing["state"], lib.NO_USABLE_TRACK)
        self.assertFalse(missing["root_exists"])


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "bgm"
        for track_id, filename in (("the-king", "The king.mp3"),
                                   ("lifetime", "Lifetime.mp3"),
                                   ("coming-days", "Coming days.mp3")):
            _write_usable_track(self.root, track_id, filename)
        self.catalog = lib.load_library(MANIFEST)
        self.resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)

    def test_explicit_track_wins_and_unknown_or_unusable_is_refused(self):
        selected = lib.select_track(self.resolved, track_id="lifetime",
                                    selection_key="project-a")
        self.assertEqual(selected["state"], "SELECTED")
        self.assertEqual(selected["selection"], "explicit")
        self.assertEqual(selected["track"]["id"], "lifetime")
        with self.assertRaises(lib.BgmLibraryError) as ctx:
            lib.select_track(self.resolved, track_id="not-a-track")
        self.assertEqual(ctx.exception.code, "BGM_TRACK_UNKNOWN")
        with self.assertRaises(lib.BgmLibraryError) as ctx:
            lib.select_track(self.resolved, track_id="winning-game")
        self.assertEqual(ctx.exception.code, "BGM_TRACK_NOT_USABLE")

    def test_auto_selection_rotates_deterministically_by_project(self):
        first = lib.select_track(self.resolved, selection_key="project-a")["track"]["id"]
        second = lib.select_track(self.resolved, selection_key="project-a")["track"]["id"]
        self.assertEqual(first, second)
        chosen = {lib.select_track(self.resolved, selection_key=f"project-{i}")["track"]["id"]
                  for i in range(30)}
        self.assertGreaterEqual(len(chosen), 2)
        empty = lib.resolve_library(self.catalog, ROOT,
                                    library_root=Path(self.tmp.name) / "empty")
        with self.assertRaises(lib.BgmLibraryError) as ctx:
            lib.select_track(empty)
        self.assertEqual(ctx.exception.code, "BGM_NO_USABLE_TRACK")


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        self.project = self.repo / "projects" / "p1"
        (self.project / "sources").mkdir(parents=True)
        (self.project / "sources" / "assets.json").write_text(
            json.dumps({"schema": lib.ASSET_MANIFEST_SCHEMA, "assets": []}),
            encoding="utf-8")
        self.library_root = self.repo / "assert" / "bgm"
        _write_usable_track(self.library_root, "the-king", "The king.mp3")
        _write_usable_track(self.library_root, "lifetime", "Lifetime.mp3")
        self.catalog = lib.load_library(MANIFEST)
        resolved = lib.resolve_library(self.catalog, self.repo,
                                       library_root=self.library_root)
        self.resolve = {row["id"]: row for row in resolved["tracks"]}

    def _import(self, track_id):
        return lib.import_track(self.project, self.resolve[track_id], self.library_root,
                                repo_root=self.repo, relative_label=_repo_label)

    def test_import_copies_bytes_and_registers_a_rights_checked_asset(self):
        result = self._import("the-king")
        row = result["asset"]
        self.assertEqual(row["id"], "bgm-the-king")
        self.assertEqual(row["type"], "BGM")
        self.assertEqual(row["origin"], "BGM_LIBRARY")
        self.assertEqual(row["repo_path"], "projects/p1/assets/bgm/the-king.mp3")
        self.assertEqual(row["rights"]["review_evidence"],
                         "assets/bgm/the-king.rights.json")
        self.assertTrue((self.project / "assets" / "bgm" / "the-king.mp3").is_file())
        self.assertTrue((self.project / "assets" / "bgm" / "the-king.rights.json").is_file())
        manifest = json.loads(
            (self.project / "sources" / "assets.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["assets"]), 1)
        from contentops.media.rights_gate import validate_declared_asset
        validate_declared_asset(manifest["assets"][0], self.project)

    def test_import_is_idempotent_and_replaces_an_older_library_choice(self):
        self._import("the-king")
        self._import("the-king")
        manifest = json.loads(
            (self.project / "sources" / "assets.json").read_text(encoding="utf-8"))
        self.assertEqual([r["id"] for r in manifest["assets"]], ["bgm-the-king"])
        self._import("lifetime")
        manifest = json.loads(
            (self.project / "sources" / "assets.json").read_text(encoding="utf-8"))
        self.assertEqual([r["id"] for r in manifest["assets"]], ["bgm-lifetime"])

    def test_non_library_bgm_declaration_conflicts(self):
        manifest_path = self.project / "sources" / "assets.json"
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        payload["assets"].append({"id": "manual-bed", "type": "BGM",
                                  "repo_path": "projects/p1/assets/bed.mp3",
                                  "sha256": "0" * 64, "permission": "OWNED"})
        manifest_path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(lib.BgmLibraryError) as ctx:
            self._import("the-king")
        self.assertEqual(ctx.exception.code, "BGM_SOURCE_CONFLICT")

    def test_library_audio_changed_after_resolution_is_refused(self):
        (self.library_root / "The king.mp3").write_bytes(b"different-bytes")
        with self.assertRaises(lib.BgmLibraryError) as ctx:
            self._import("the-king")
        self.assertEqual(ctx.exception.code, "BGM_SOURCE_CHANGED")

    def test_import_refuses_a_sidecar_that_stopped_binding_the_audio(self):
        (self.library_root / "the-king.rights.json").write_text(
            json.dumps(_rights_record("a" * 64)), encoding="utf-8")
        with self.assertRaises(lib.BgmLibraryError) as ctx:
            self._import("the-king")
        self.assertEqual(ctx.exception.code, "BGM_RIGHTS_UNBOUND")


class MixMathTests(unittest.TestCase):
    def test_gain_comes_from_measured_lufs_and_the_18_db_margin(self):
        voice = AudioMeasurements(integrated_lufs=-16.0, true_peak_db=-2.0, duration_s=5.0)
        loud = AudioMeasurements(integrated_lufs=-10.0, true_peak_db=-3.0, duration_s=30.0)
        quiet = AudioMeasurements(integrated_lufs=-25.0, true_peak_db=-4.0, duration_s=30.0)
        loud_mix = lib.compute_voice_margin_mix(
            voice, loud, max_db_below_voice=18.0, blocked_error=ValueError)
        quiet_mix = lib.compute_voice_margin_mix(
            voice, quiet, max_db_below_voice=18.0, blocked_error=ValueError)
        self.assertEqual(loud_mix["target_track_lufs"], -34.0)
        self.assertEqual(loud_mix["gain_db"], -24.0)
        self.assertEqual(quiet_mix["gain_db"], -9.0)
        self.assertAlmostEqual(loud_mix["volume"], 0.06309573, places=6)
        self.assertAlmostEqual(quiet_mix["volume"], 10 ** (-9.0 / 20.0), places=8)
        self.assertNotEqual(loud_mix["volume"], quiet_mix["volume"])
        self.assertEqual(loud_mix["measured_margin_db"], 18.0)
        self.assertEqual(quiet_mix["measured_margin_db"], 18.0)

    def test_margin_below_18_db_and_unmeasured_audio_fail_closed(self):
        voice = AudioMeasurements(integrated_lufs=-16.0, true_peak_db=-2.0, duration_s=5.0)
        track = AudioMeasurements(integrated_lufs=-10.0, true_peak_db=-3.0, duration_s=30.0)
        with self.assertRaises(ValueError):
            lib.compute_voice_margin_mix(
                voice, track, max_db_below_voice=12.0, blocked_error=ValueError)
        for label, bad_voice, bad_track in (
                ("missing voice lufs", AudioMeasurements(integrated_lufs=None),
                 track),
                ("silent track", voice,
                 AudioMeasurements(integrated_lufs=-75.0, duration_s=30.0, peak_db=-60.0)),
                ("nan track", voice,
                 AudioMeasurements(integrated_lufs=math.nan, duration_s=30.0)),
                ("missing track duration", voice,
                 AudioMeasurements(integrated_lufs=-10.0, duration_s=None)),
                # Planner gain rounds to 0.01 dB: the raw margin is 17.996 dB and
                # must fail closed rather than display as rounded 18.0.
                ("rounded gain shortfall", AudioMeasurements(
                    integrated_lufs=-16.004, true_peak_db=-2.0, duration_s=5.0),
                 track)):
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    lib.compute_voice_margin_mix(
                        bad_voice, bad_track, max_db_below_voice=18.0,
                        blocked_error=ValueError)
        # Exact 18.0 dB still passes.
        exact = lib.compute_voice_margin_mix(
            voice, track, max_db_below_voice=18.0, blocked_error=ValueError)
        self.assertEqual(exact["measured_margin_db"], 18.0)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name) / "project"
        self.project.mkdir()

    def _intent(self, **overrides):
        kw = {
            "account": "explorer", "asset_policy": "supplement",
            "avatar_intro": "no", "avatar_outro": "no", "avatar_quota_budget": None,
            "narration": "sapi", "motion_backend": "none",
            "reviewer": "Fixture Reviewer", "opinion": "fixture intent",
            "bgm_policy": "library", "bgm_track": "lifetime",
            "root": ROOT,
        }
        kw.update(overrides)
        return gates.write_intent(self.project, **kw)

    def test_answer_records_library_policy_and_writes_project_block(self):
        intent = self._intent()
        self.assertEqual(intent["bgm_policy"], "library")
        self.assertEqual(intent["bgm_track"], "lifetime")
        gates.apply_project_config(self.project, intent)
        text = (self.project / "project.yaml").read_text(encoding="utf-8")
        self.assertIn("bgm_library:", text)
        self.assertIn("track: lifetime", text)
        gates.apply_project_config(self.project, intent)
        self.assertEqual((self.project / "project.yaml").read_text(encoding="utf-8"), text)

    def test_reanswer_refreshes_track_and_disables_library_for_none_or_local_asset(self):
        first = self._intent(bgm_track="lifetime")
        gates.apply_project_config(self.project, first)
        text = (self.project / "project.yaml").read_text(encoding="utf-8")
        self.assertEqual(text.count("bgm_library:"), 1)
        self.assertIn("enabled: true", text)
        self.assertIn("track: lifetime", text)

        second = self._intent(bgm_track="the-king")
        gates.apply_project_config(self.project, second)
        text = (self.project / "project.yaml").read_text(encoding="utf-8")
        self.assertEqual(text.count("bgm_library:"), 1)
        self.assertIn("track: the-king", text)
        self.assertNotIn("track: lifetime", text)

        off = self._intent(bgm_policy="none", bgm_track=None)
        gates.apply_project_config(self.project, off)
        text = (self.project / "project.yaml").read_text(encoding="utf-8")
        self.assertEqual(text.count("bgm_library:"), 1)
        self.assertIn("bgm_library:\n  enabled: false", text)
        self.assertNotIn("enabled: true", text)
        gates.apply_project_config(self.project, off)
        self.assertEqual((self.project / "project.yaml").read_text(encoding="utf-8"), text)

        manual = self._intent(bgm_policy="local-asset", bgm_track=None,
                               bgm_audio="assets/bgm/bed.mp3")
        gates.apply_project_config(self.project, manual)
        text = (self.project / "project.yaml").read_text(encoding="utf-8")
        self.assertEqual(text.count("bgm_library:"), 1)
        self.assertIn("bgm_library:\n  enabled: false", text)

    def test_interactive_default_keeps_previous_none_policy(self):
        args = SimpleNamespace(
            interactive=True, account="explorer", asset_policy="supplement",
            avatar_intro="no", avatar_outro="no", avatar_quota_budget=None,
            narration="sapi", motion="none", bgm=None, bgm_track=None,
            reviewer="Fixture Reviewer", opinion="fixture intent")
        prompts = []

        def fake_ask(prompt, choices, default=""):
            prompts.append((prompt, choices, default))
            return default

        with mock.patch.object(make_content, "_ask", side_effect=fake_ask):
            answers = make_content._answers_from_args(args, self.project)
        self.assertEqual(answers["bgm_policy"], "none")
        self.assertEqual(len(prompts), 1)
        self.assertEqual(prompts[0][2], "none")

    def test_track_option_requires_library_policy_and_known_id(self):
        with self.assertRaises(gates.GateError) as ctx:
            self._intent(bgm_policy="none", bgm_track="lifetime")
        self.assertEqual(ctx.exception.code, "BGM_TRACK_POLICY_CONFLICT")
        with self.assertRaises(gates.GateError) as ctx:
            self._intent(bgm_track="not-a-track")
        self.assertEqual(ctx.exception.code, "BGM_TRACK_UNKNOWN")

    def test_runtime_readiness_requires_a_usable_local_track(self):
        root = Path(self.tmp.name) / "repo"
        (root / "config" / "media").mkdir(parents=True)
        (root / "config" / "media" / "bgm-library.json").write_text(json.dumps({
            "schema": lib.LIBRARY_SCHEMA,
            "local_root": "assert/bgm",
            "max_db_below_voice": 18,
            "tracks": [{"id": "the-king", "title": "The king"}],
        }), encoding="utf-8")
        (self.project / "project.yaml").write_text(
            "id: fixture\nbgm_library:\n  enabled: true\n  track: auto\n",
            encoding="utf-8")
        (root / "script").mkdir(parents=True)
        (root / "sources").mkdir(parents=True)
        (root / "script" / "script.json").write_text('{"lines": []}', encoding="utf-8")
        (root / "script" / "claims.json").write_text('{"claims": []}', encoding="utf-8")
        (root / "sources" / "assets.json").write_text('{"assets": []}', encoding="utf-8")
        (self.project / "script").mkdir()
        (self.project / "sources").mkdir()
        (self.project / "script" / "script.json").write_text('{"lines": []}', encoding="utf-8")
        (self.project / "script" / "claims.json").write_text('{"claims": []}', encoding="utf-8")
        (self.project / "sources" / "assets.json").write_text('{"assets": []}', encoding="utf-8")
        library_dir = Path(self.tmp.name) / "library"
        library_dir.mkdir()
        intent = {"bgm_policy": "library", "bgm_track": "auto",
                  "narration": "sapi", "motion_backend": "none"}
        with mock.patch.dict(os.environ, {"CONTENTOPS_BGM_LIBRARY": str(library_dir)}):
            report = gates.runtime_readiness(self.project, intent, root=root)
            self.assertTrue(any("bgm=library" in item for item in report["problems"]))
            _write_usable_track(library_dir, "the-king", "The king.mp3")
            report = gates.runtime_readiness(self.project, intent, root=root)
            self.assertFalse(any("bgm=library" in item for item in report["problems"]))
        (self.project / "project.yaml").write_text(
            "id: fixture\nbgm_library:\n  enabled: false\n", encoding="utf-8")
        report = gates.runtime_readiness(self.project, intent, root=root)
        self.assertTrue(any("disabled" in item for item in report["problems"]))
        (self.project / "project.yaml").write_text(
            "id: fixture\nbgm_library:\n  enabled: true\n  track: auto\n",
            encoding="utf-8")
        for policy in ("none", "local-asset"):
            report = gates.runtime_readiness(
                self.project, dict(intent, bgm_policy=policy), root=root)
            self.assertTrue(any("bgm_library is enabled" in item
                                for item in report["problems"]))
        (self.project / "project.yaml").write_text("id: fixture\n", encoding="utf-8")
        report = gates.runtime_readiness(self.project, intent, root=root)
        self.assertTrue(any("no bgm_library block" in item
                            for item in report["problems"]))

    def test_make_content_accepts_bgm_track_argument(self):
        parser = make_content.build_parser()
        args = parser.parse_args(["answer", "--project", "projects/x",
                                  "--bgm", "library", "--bgm-track", "lifetime"])
        self.assertEqual(args.bgm, "library")
        self.assertEqual(args.bgm_track, "lifetime")
        self.assertIsNone(args.bgm_audio)
        self.assertIn("library", gates.BGM_POLICIES)

    def test_make_content_accepts_bgm_audio_argument(self):
        parser = make_content.build_parser()
        args = parser.parse_args(["answer", "--project", "projects/x",
                                  "--bgm", "local-asset", "--bgm-audio",
                                  "assets/bgm/bed.wav"])
        self.assertEqual(args.bgm, "local-asset")
        self.assertEqual(args.bgm_audio, "assets/bgm/bed.wav")
        self.assertIn("local-asset", gates.BGM_POLICIES)

    def test_write_intent_records_bgm_audio_only_for_local_asset(self):
        intent = self._intent(bgm_policy="local-asset", bgm_track=None,
                              bgm_audio="assets/bgm/bed.mp3")
        self.assertEqual(intent["bgm_audio"], "assets/bgm/bed.mp3")
        stored = gates.load_intent(self.project)
        self.assertEqual(stored["bgm_policy"], "local-asset")
        self.assertEqual(stored["bgm_audio"], "assets/bgm/bed.mp3")
        # A recorded local-asset answer without a path is never accepted.
        with self.assertRaises(gates.GateError) as ctx:
            self._intent(bgm_policy="local-asset", bgm_track=None)
        self.assertEqual(ctx.exception.code, "BGM_AUDIO_REQUIRED")
        # bgm_audio is only valid for local-asset, never for none/library.
        for policy, track in (("none", None), ("library", "lifetime")):
            with self.subTest(policy=policy), \
                    self.assertRaises(gates.GateError) as ctx:
                self._intent(bgm_policy=policy, bgm_track=track,
                             bgm_audio="assets/bgm/bed.mp3")
            self.assertEqual(ctx.exception.code, "BGM_AUDIO_UNEXPECTED")
        with self.assertRaises(gates.GateError) as ctx:
            self._intent(bgm_policy="local-asset", bgm_track=None, bgm_audio=123)
        self.assertEqual(ctx.exception.code, "BGM_AUDIO_INVALID")
        # Non-local-asset intents keep no bgm_audio key (legacy intents stay valid).
        for policy, track in (("none", None), ("library", "lifetime")):
            other = self._intent(bgm_policy=policy, bgm_track=track)
            self.assertNotIn("bgm_audio", other)


class ResolveBgmTests(unittest.TestCase):
    """One fail-closed resolver decides BGM for the gate report and the run entry."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        self.project = self.root / "projects" / "demo"
        for folder in ("receipts", "sources", "script"):
            (self.project / folder).mkdir(parents=True, exist_ok=True)
        (self.project / "project.yaml").write_text(
            "id: fixture\ntitle: Fixture\nstatus: initialized\n", encoding="utf-8")
        (self.root / "config" / "media").mkdir(parents=True)
        shutil.copyfile(MANIFEST, self.root / "config" / "media" / "bgm-library.json")
        self.library_dir = Path(self.tmp.name) / "library"
        self.library_dir.mkdir()

    def _library_env(self):
        return mock.patch.dict(
            os.environ, {"CONTENTOPS_BGM_LIBRARY": str(self.library_dir)}, clear=False)

    def _lock(self) -> Path:
        lock = Path(self.tmp.name) / "runtime.lock"
        lock.write_text("{}", encoding="utf-8")
        return lock

    def test_none_policy_returns_none_and_refuses_library_enabled_block(self):
        self.assertIsNone(gates.resolve_bgm(
            self.project, {"bgm_policy": "none"}, root=self.root))
        # Intents recorded before bgm_policy existed resolve like none.
        self.assertIsNone(gates.resolve_bgm(self.project, {}, root=self.root))
        with self.assertRaises(gates.GateError) as ctx:
            gates.resolve_bgm(self.project, {"bgm_policy": "cassette"}, root=self.root)
        self.assertEqual(ctx.exception.code, "BGM_POLICY_INVALID")
        with self.assertRaises(gates.GateError) as ctx:
            gates.resolve_bgm(self.project, {"bgm_policy": "none",
                                             "bgm_audio": "assets/bgm/bed.wav"},
                              root=self.root)
        self.assertEqual(ctx.exception.code, "BGM_AUDIO_UNEXPECTED")
        with self.assertRaises(gates.GateError) as ctx:
            gates.resolve_bgm(self.project, {"bgm_policy": "none", "bgm_audio": 7},
                              root=self.root)
        self.assertEqual(ctx.exception.code, "BGM_AUDIO_INVALID")
        (self.project / "project.yaml").write_text(
            "id: fixture\nbgm_library:\n  enabled: true\n  track: auto\n",
            encoding="utf-8")
        with self.assertRaises(gates.GateError) as ctx:
            gates.resolve_bgm(self.project, {"bgm_policy": "none"}, root=self.root)
        self.assertEqual(ctx.exception.code, "BGM_LIBRARY_CONFLICT")
        self.assertIn("bgm_library is enabled", ctx.exception.detail)

    def test_library_explicit_track_resolves_the_library_audio_file(self):
        body = _write_usable_track(self.library_dir, "lifetime", "Lifetime.mp3")
        (self.project / "project.yaml").write_text(
            "id: fixture\nbgm_library:\n  enabled: true\n  track: lifetime\n",
            encoding="utf-8")
        with self._library_env():
            result = gates.resolve_bgm(
                self.project, {"bgm_policy": "library", "bgm_track": "lifetime"},
                root=self.root)
        self.assertEqual(result["policy"], "library")
        self.assertEqual(result["source"], "library")
        self.assertEqual(result["audio"], (self.library_dir / "Lifetime.mp3").resolve())
        self.assertEqual(result["track_id"], "lifetime")
        self.assertEqual(result["title"], "Lifetime")
        self.assertEqual(result["selection"], "explicit")
        self.assertEqual(result["sha256"], hashlib.sha256(body).hexdigest())
        self.assertEqual(result["recorded"], "Lifetime.mp3")
        self.assertEqual(result["library_root"], "<CONTENTOPS_BGM_LIBRARY>")
        self.assertNotIn(str(self.library_dir), result["library_root"])
        self.assertNotIn(str(self.library_dir), result["recorded"])
        with self._library_env(), self.assertRaises(gates.GateError) as ctx:
            gates.resolve_bgm(
                self.project, {"bgm_policy": "library", "bgm_track": "lifetime",
                               "bgm_audio": "assets/bgm/bed.wav"},
                root=self.root)
        self.assertEqual(ctx.exception.code, "BGM_AUDIO_UNEXPECTED")

    def test_library_auto_uses_project_id_selection_key(self):
        _write_usable_track(self.library_dir, "the-king", "The king.mp3")
        _write_usable_track(self.library_dir, "lifetime", "Lifetime.mp3")
        (self.project / "project.yaml").write_text(
            "id: fixture\nbgm_library:\n  enabled: true\n  track: auto\n",
            encoding="utf-8")
        catalog = lib.load_library(MANIFEST)
        resolved = lib.resolve_library(catalog, self.root, library_root=self.library_dir)
        expected = lib.select_track(resolved, selection_key="fixture")["track"]
        with self._library_env():
            result = gates.resolve_bgm(
                self.project, {"bgm_policy": "library", "bgm_track": "auto"},
                root=self.root)
        self.assertEqual(result["track_id"], expected["id"])
        self.assertEqual(result["selection"], "deterministic_rotation")
        self.assertEqual(result["audio"],
                         (self.library_dir / expected["file_name"]).resolve())
        # Different project ids rotate through the usable tracks deterministically.
        chosen = set()
        with self._library_env():
            for index in range(30):
                (self.project / "project.yaml").write_text(
                    "id: fixture-%d\nbgm_library:\n  enabled: true\n  track: auto\n"
                    % index, encoding="utf-8")
                chosen.add(gates.resolve_bgm(
                    self.project, {"bgm_policy": "library", "bgm_track": "auto"},
                    root=self.root)["track_id"])
        self.assertGreaterEqual(len(chosen), 2)
        self.assertTrue(chosen <= {"the-king", "lifetime"})

    def test_library_fails_closed_when_disabled_missing_or_no_usable_track(self):
        intent = {"bgm_policy": "library", "bgm_track": "auto"}
        with self._library_env():
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(self.project, intent, root=self.root)
            self.assertEqual(ctx.exception.code, "BGM_LIBRARY_NOT_CONFIGURED")
            self.assertIn("no bgm_library block", ctx.exception.detail)
            (self.project / "project.yaml").write_text(
                "id: fixture\nbgm_library:\n  enabled: false\n", encoding="utf-8")
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(self.project, intent, root=self.root)
            self.assertEqual(ctx.exception.code, "BGM_LIBRARY_DISABLED")
            self.assertIn("disabled", ctx.exception.detail)
            (self.project / "project.yaml").write_text(
                "id: fixture\nbgm_library:\n  enabled: true\n  track: auto\n",
                encoding="utf-8")
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(self.project, intent, root=self.root)
            self.assertEqual(ctx.exception.code, "BGM_NO_USABLE_TRACK")
            self.assertIn("bgm=library", ctx.exception.detail)
            _write_usable_track(self.library_dir, "lifetime", "Lifetime.mp3")
            (self.project / "project.yaml").write_text(
                "id: fixture\nbgm_library:\n  enabled: true\n  track: not-a-track\n",
                encoding="utf-8")
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(self.project, intent, root=self.root)
            self.assertEqual(ctx.exception.code, "BGM_TRACK_UNKNOWN")
            self.assertIn("bgm=library", ctx.exception.detail)

    def test_library_re_resolves_after_audio_or_rights_change(self):
        _write_usable_track(self.library_dir, "lifetime", "Lifetime.mp3")
        (self.project / "project.yaml").write_text(
            "id: fixture\nbgm_library:\n  enabled: true\n  track: lifetime\n",
            encoding="utf-8")
        intent = {"bgm_policy": "library", "bgm_track": "lifetime"}
        with self._library_env():
            first = gates.resolve_bgm(self.project, intent, root=self.root)
            self.assertEqual(first["track_id"], "lifetime")
            (self.library_dir / "Lifetime.mp3").write_bytes(b"replaced-bytes")
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(self.project, intent, root=self.root)
        self.assertEqual(ctx.exception.code, "BGM_TRACK_NOT_USABLE")
        self.assertIn("bgm=library", ctx.exception.detail)

    def test_library_symlinked_track_file_is_refused_with_source_missing(self):
        _write_usable_track(self.library_dir, "lifetime", "Lifetime.mp3")
        (self.project / "project.yaml").write_text(
            "id: fixture\nbgm_library:\n  enabled: true\n  track: lifetime\n",
            encoding="utf-8")
        intent = {"bgm_policy": "library", "bgm_track": "lifetime"}
        outside = Path(self.tmp.name) / "outside-lifetime.mp3"
        outside.write_bytes((self.library_dir / "Lifetime.mp3").read_bytes())
        real_select = lib.select_track

        def select_then_swap(resolved, **kwargs):
            selection = real_select(resolved, **kwargs)
            target = self.library_dir / selection["track"]["file_name"]
            target.unlink()
            try:
                target.symlink_to(outside)
            except OSError as exc:  # unprivileged host cannot create symlinks
                self.skipTest(f"symlink creation unavailable: {exc}")
            return selection

        with self._library_env():
            # A regular library file resolves unchanged.
            normal = gates.resolve_bgm(self.project, intent, root=self.root)
            self.assertEqual(normal["audio"],
                             (self.library_dir / "Lifetime.mp3").resolve())
            # A symlink swapped in after resolution is refused, never followed.
            with mock.patch.object(lib, "select_track", side_effect=select_then_swap):
                with self.assertRaises(gates.GateError) as ctx:
                    gates.resolve_bgm(self.project, intent, root=self.root)
            self.assertEqual(ctx.exception.code, "BGM_SOURCE_MISSING")
            # A symlink already present in the library root is refused by resolve_track.
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(self.project, intent, root=self.root)
        self.assertEqual(ctx.exception.code, "BGM_TRACK_NOT_USABLE")

    def test_local_asset_requires_lock_recorded_file_and_project_containment(self):
        intent = {"bgm_policy": "local-asset", "bgm_audio": "assets/bgm/bed.wav"}
        lock = self._lock()
        no_lock = {key: value for key, value in os.environ.items()
                   if key != "CONTENTOPS_MEDIA_USE_RUNTIME_LOCK"}
        with mock.patch.dict(os.environ, no_lock, clear=True):
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(self.project, intent, root=self.root)
        self.assertEqual(ctx.exception.code, "BGM_RUNTIME_LOCK_REQUIRED")
        self.assertIn("CONTENTOPS_MEDIA_USE_RUNTIME_LOCK", ctx.exception.detail)
        with mock.patch.dict(os.environ,
                             {"CONTENTOPS_MEDIA_USE_RUNTIME_LOCK": str(lock)},
                             clear=False):
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(self.project, {"bgm_policy": "local-asset"},
                                  root=self.root)
            self.assertEqual(ctx.exception.code, "BGM_AUDIO_REQUIRED")
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(self.project,
                                  {"bgm_policy": "local-asset", "bgm_audio": 5},
                                  root=self.root)
            self.assertEqual(ctx.exception.code, "BGM_AUDIO_INVALID")
            # Recorded but missing on disk.
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(self.project, intent, root=self.root)
            self.assertEqual(ctx.exception.code, "BGM_AUDIO_INVALID")
            self.assertIn("missing", ctx.exception.detail)
            bed = self.project / "assets" / "bgm" / "bed.wav"
            bed.parent.mkdir(parents=True)
            bed.write_bytes(b"RIFF....bed")
            # Unsupported suffix.
            notes = self.project / "assets" / "bgm" / "notes.txt"
            notes.write_text("not audio", encoding="utf-8")
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(
                    self.project, {"bgm_policy": "local-asset",
                                   "bgm_audio": "assets/bgm/notes.txt"},
                    root=self.root)
            self.assertEqual(ctx.exception.code, "BGM_AUDIO_INVALID")
            self.assertIn("unsupported suffix", ctx.exception.detail)
            # Traversal outside the project and absolute paths are refused.
            escape = self.root / "projects" / "escape.wav"
            escape.write_bytes(b"RIFF....escape")
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(
                    self.project, {"bgm_policy": "local-asset",
                                   "bgm_audio": "../escape.wav"},
                    root=self.root)
            self.assertEqual(ctx.exception.code, "BGM_AUDIO_INVALID")
            self.assertIn("inside the project", ctx.exception.detail)
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(
                    self.project, {"bgm_policy": "local-asset",
                                   "bgm_audio": str(bed)},
                    root=self.root)
            self.assertEqual(ctx.exception.code, "BGM_AUDIO_INVALID")
            result = gates.resolve_bgm(self.project, intent, root=self.root)
        self.assertEqual(result["policy"], "local-asset")
        self.assertEqual(result["source"], "local-asset")
        self.assertEqual(result["audio"], bed.resolve())
        self.assertIsNone(result["track_id"])
        self.assertIsNone(result["title"])
        self.assertIsNone(result["selection"])
        self.assertIsNone(result["library_root"])
        self.assertEqual(result["recorded"], "assets/bgm/bed.wav")
        self.assertEqual(result["sha256"], hashlib.sha256(b"RIFF....bed").hexdigest())

    def test_local_asset_conflict_with_enabled_library_is_reported_first(self):
        (self.project / "project.yaml").write_text(
            "id: fixture\nbgm_library:\n  enabled: true\n  track: auto\n",
            encoding="utf-8")
        no_lock = {key: value for key, value in os.environ.items()
                   if key != "CONTENTOPS_MEDIA_USE_RUNTIME_LOCK"}
        with mock.patch.dict(os.environ, no_lock, clear=True):
            with self.assertRaises(gates.GateError) as ctx:
                gates.resolve_bgm(self.project, {"bgm_policy": "local-asset"},
                                  root=self.root)
        self.assertEqual(ctx.exception.code, "BGM_LIBRARY_CONFLICT")
        self.assertIn("bgm_library is enabled", ctx.exception.detail)

    def test_runtime_readiness_local_asset_with_lock_and_file_passes_bgm_checks(self):
        for rel, body in (("script/script.json", '{"lines": []}'),
                          ("script/claims.json", '{"claims": []}'),
                          ("sources/assets.json", '{"assets": []}')):
            target = self.project / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")
        lock = self._lock()
        bed = self.project / "assets" / "bgm" / "bed.wav"
        bed.parent.mkdir(parents=True)
        bed.write_bytes(b"RIFF....")
        intent = {"bgm_policy": "local-asset", "bgm_audio": "assets/bgm/bed.wav",
                  "narration": "sapi", "motion_backend": "none"}
        no_lock = {key: value for key, value in os.environ.items()
                   if key != "CONTENTOPS_MEDIA_USE_RUNTIME_LOCK"}
        with mock.patch.dict(os.environ, no_lock, clear=True):
            report = gates.runtime_readiness(self.project, intent, root=self.root)
        self.assertTrue(any("BGM_RUNTIME_LOCK_REQUIRED" in item
                            for item in report["problems"]), report["problems"])
        with mock.patch.dict(os.environ,
                             {"CONTENTOPS_MEDIA_USE_RUNTIME_LOCK": str(lock)},
                             clear=False):
            report = gates.runtime_readiness(self.project, intent, root=self.root)
        self.assertFalse(any("bgm" in item.casefold() for item in report["problems"]),
                         report["problems"])
        # A recorded path that is removed fails closed again.
        bed.unlink()
        with mock.patch.dict(os.environ,
                             {"CONTENTOPS_MEDIA_USE_RUNTIME_LOCK": str(lock)},
                             clear=False):
            report = gates.runtime_readiness(self.project, intent, root=self.root)
        self.assertTrue(any("BGM_AUDIO_INVALID" in item
                            for item in report["problems"]), report["problems"])


class WindowedMeasureFailureTests(unittest.TestCase):
    """Windowed meters fail closed on a nonzero ffmpeg exit."""

    def _run(self, path, *, window_s=None, loop=False, side_effect=None):
        from contentops.media import audio as audio_mod
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            return side_effect(len(calls), cmd)

        with mock.patch.object(audio_mod, "_tools_available",
                               return_value={"ffmpeg": True, "ffprobe": False}), \
                mock.patch.object(audio_mod, "hidden_run", side_effect=fake_run):
            return audio_mod.measure_audio(
                path, window_s=window_s, loop=loop), calls

    def test_nonzero_exit_with_partial_loudness_fails_closed_for_windowed_callers(self):
        partial = ("I: -23.9 LUFS\nPeak: -1.5 dBFS\nLRA: 5.4 LU\n"
                   "max_volume: -1.0 dB\nmean_volume: -20.0 dB\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.wav"
            path.write_bytes(b"synthetic-audio-bytes")

            def fail(_index, _cmd):
                return SimpleNamespace(returncode=1, stdout="", stderr=partial)

            with self.assertRaises(RuntimeError):
                self._run(path, window_s=2.0, side_effect=fail)
            with self.assertRaises(RuntimeError):
                self._run(path, window_s=2.0, loop=True, side_effect=fail)

            # Second meter (volumedetect) failing after ebur128 succeeded fails closed.
            def fail_second(index, _cmd):
                return SimpleNamespace(returncode=0 if index == 1 else 1,
                                       stdout="", stderr=partial)

            with self.assertRaises(RuntimeError):
                self._run(path, window_s=2.0, side_effect=fail_second)

            # Existing non-windowed callers keep their partial-measurement behaviour.
            legacy, calls = self._run(path, side_effect=fail)
            self.assertEqual(legacy.integrated_lufs, -23.9)
            self.assertEqual(legacy.peak_db, -1.0)
            self.assertEqual(len(calls), 2)

    def test_windowed_meter_trims_before_ebur128_and_volumedetect(self):
        stderr = "I: -23.9 LUFS\nPeak: -1.5 dBFS\nLRA: 5.4 LU\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.wav"
            path.write_bytes(b"synthetic-audio-bytes")
            measured, calls = self._run(
                path, window_s=2.0,
                side_effect=lambda _i, _c: SimpleNamespace(
                    returncode=0, stdout="", stderr=stderr))
        self.assertEqual(measured.integrated_lufs, -23.9)
        self.assertEqual(len(calls), 2)
        for cmd in calls:
            filters = cmd[cmd.index("-af") + 1]
            self.assertTrue(filters.startswith(
                "atrim=start=0.000:end=2.000,asetpts=PTS-STARTPTS,"), filters)
        self.assertIn("ebur128=peak=true", calls[0][calls[0].index("-af") + 1])
        self.assertIn("volumedetect", calls[1][calls[1].index("-af") + 1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
