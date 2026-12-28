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

import m5_production as m5  # noqa: E402
import production_gates as gates  # noqa: E402
import make_content  # noqa: E402
from contentops.media import bgm_library as lib  # noqa: E402
from contentops.media.audio import AudioMeasurements  # noqa: E402
from contentops.paths import relative_label  # noqa: E402
from contentops.workflow import m5_bgm_library_stage as stage_mod  # noqa: E402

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


class StageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.library_root = Path(self.tmp.name) / "library"
        _write_usable_track(self.library_root, "the-king", "The king.mp3")
        self.manifest = Path(self.tmp.name) / "catalog.json"
        self.manifest.write_text(json.dumps({
            "schema": lib.LIBRARY_SCHEMA,
            "local_root": "assert/bgm",
            "max_db_below_voice": 18,
            "tracks": [{"id": "the-king", "title": "The king"}],
        }), encoding="utf-8")
        self.fixture_parent = ROOT / "projects" / "_local"
        self.fixture_parent.mkdir(parents=True, exist_ok=True)
        self.project = self.fixture_parent / f"bgm-library-test-{uuid.uuid4().hex[:10]}"
        (self.project / "sources").mkdir(parents=True)
        (self.project / "script").mkdir(parents=True)
        (self.project / "assets").mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(self.project, ignore_errors=True))
        visual = self.project / "assets" / "support.png"
        visual.write_bytes(b"synthetic-visual-fixture")
        rel_visual = _repo_label(visual, ROOT)
        (self.project / "sources" / "assets.json").write_text(json.dumps({
            "schema": lib.ASSET_MANIFEST_SCHEMA,
            "assets": [{
                "id": "support_visual", "type": "REAL_SCREENSHOT",
                "repo_path": rel_visual, "permission": "CREATED_BY_OWNER",
                "sha256": hashlib.sha256(visual.read_bytes()).hexdigest(),
                "usage_scope": "fixture", "evidence_capable": False,
            }],
        }), encoding="utf-8")

    def _stage(self, config, **kwargs):
        return stage_mod.stage_bgm_library(
            self.project, config, repo_root=ROOT, blocked_error=ValueError,
            write_json=m5._write_json, relative_label=_repo_label,
            library_manifest=self.manifest, library_root=self.library_root,
            **kwargs)

    def _write_narration(self, data=b"synthetic-narration-audio"):
        voice = self.project / "assets" / "voice" / "narration.wav"
        voice.parent.mkdir(parents=True, exist_ok=True)
        voice.write_bytes(data)
        return {"audio": "assets/voice/narration.wav",
                "sha256": hashlib.sha256(data).hexdigest(), "duration_s": 5.0}

    def _mix(self, bgm_library, narration, *, measure=None):
        return stage_mod.stage_bgm_library_mix(
            self.project, {"id": self.project.name},
            bgm_library=bgm_library, narration=narration, repo_root=ROOT,
            blocked_error=ValueError, write_json=m5._write_json,
            measure=measure or _measure_stub())

    def test_stage_writes_receipt_and_narration_gain_drives_storyboard_volume(self):
        config = {"id": self.project.name,
                  "bgm_library": {"enabled": True, "track": "the-king"}}
        result = self._stage(config)
        self.assertEqual(result["state"], "OK")
        bgm = result["audio"]["bgm"]
        self.assertNotIn("volume", bgm)
        self.assertTrue(bgm["repo_path"].endswith("assets/bgm/the-king.mp3"))
        receipt_path = self.project / "receipts" / "bgm-library-stage.json"
        receipt_text = receipt_path.read_text(encoding="utf-8")
        self.assertNotIn(str(Path(self.tmp.name)), receipt_text)
        receipt = json.loads(receipt_text)
        self.assertEqual(receipt["schema"], lib.STAGE_SCHEMA)
        self.assertFalse(receipt["download_attempted"])
        self.assertFalse(receipt["production_ready"])
        self.assertEqual(receipt["human_review"], "PENDING_FOUNDER_REVIEW")
        self.assertEqual(receipt["selected_track"]["id"], "the-king")
        self.assertEqual(receipt["mix_policy"]["max_db_below_voice"], 18.0)
        self.assertNotIn("volume", receipt)

        assets = m5.stage_assets(self.project)
        self.assertIn("bgm-the-king", assets)
        script = {"lines": [{"id": "s1", "asset_id": "support_visual",
                             "narration": "fixture narration", "caption": "fixture",
                             "claim": None}]}
        narration = {"duration_s": 5.0, "lines": [{"start": 0.0, "duration": 5.0}]}
        with self.assertRaises(m5.M5Blocked):
            m5.stage_storyboard(
                self.project, config, script, narration, {"lines": []}, assets,
                media_audio=result["audio"])

        mixed = self._mix(result, self._write_narration(),
                          measure=_measure_stub(track_lufs=-10.0))
        self.assertEqual(mixed["state"], "OK")
        mix = mixed["mix"]
        self.assertEqual(mix["gain_db"], -24.0)
        self.assertAlmostEqual(mix["volume"], 0.06309573, places=6)
        self.assertAlmostEqual(mix["volume"], 10 ** (-24.0 / 20.0), places=8)
        self.assertEqual(mix["measured_margin_db"], 18.0)
        self.assertEqual(mixed["audio"]["bgm"]["volume"], mix["volume"])
        mix_receipt = json.loads(
            (self.project / "receipts" / "bgm-library-mix.json").read_text(encoding="utf-8"))
        self.assertEqual(mix_receipt["schema"], lib.MIX_SCHEMA)
        self.assertEqual(mix_receipt["max_db_below_voice"], 18.0)
        self.assertEqual(mix_receipt["measured_margin_db"], 18.0)
        self.assertEqual(mix_receipt["gain_db"], -24.0)
        self.assertFalse(mix_receipt["production_ready"])
        self.assertEqual(mix_receipt["human_review"], "PENDING_FOUNDER_REVIEW")
        self.assertEqual(
            mix_receipt["enforcement"]["owner_decision"]["state"],
            "REQUIRED_IF_FINAL_MIX_IS_THE_ACCEPTANCE_BAR")
        self.assertFalse(mix_receipt["enforcement"]["final_mix_measured"])

        storyboard = m5.stage_storyboard(
            self.project, config, script, narration, {"lines": []}, assets,
            media_audio=mixed["audio"])["storyboard"]
        self.assertEqual(storyboard["bgm"], bgm["repo_path"])
        self.assertEqual(storyboard["bgm_volume"], mix["volume"])

    def test_mix_uses_measured_loudness_and_refuses_fixed_or_invalid_gain(self):
        config = {"id": self.project.name,
                  "bgm_library": {"enabled": True, "track": "the-king"}}
        result = self._stage(config)
        narration = self._write_narration()
        loud = self._mix(result, narration, measure=_measure_stub(track_lufs=-10.0))
        quiet = self._mix(result, narration, measure=_measure_stub(track_lufs=-25.0))
        self.assertNotEqual(loud["mix"]["volume"], quiet["mix"]["volume"])
        self.assertEqual(quiet["mix"]["gain_db"], -9.0)
        self.assertAlmostEqual(quiet["mix"]["volume"], 0.35481339, places=6)
        self.assertEqual(quiet["mix"]["measured_margin_db"], 18.0)

        # A hot track is clamped by the existing planner true-peak ceiling, which
        # only makes it quieter than the 18 dB target.
        clamped = self._mix(
            result, narration,
            measure=_measure_stub(track_lufs=-40.0, track_true_peak=0.0, track_peak=-0.1))
        self.assertEqual(clamped["mix"]["gain_db"], -1.5)
        self.assertEqual(clamped["mix"]["measured_margin_db"], 25.5)
        self.assertTrue(any("clamped" in c for c in clamped["mix"]["loudness_checks"]))

        failure_cases = {
            "silent voice": _measure_stub(voice_lufs=None),
            "silent track": _measure_stub(track_lufs=-80.0),
            "nan voice": _measure_stub(voice_lufs=math.nan),
            "zero duration": _measure_stub(voice_duration=0.0),
        }
        for label, measure in failure_cases.items():
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    self._mix(result, narration, measure=measure)

        missing = dict(narration, audio="assets/voice/missing.wav")
        with self.assertRaises(ValueError):
            self._mix(result, missing)
        wrong_hash = dict(narration, sha256="0" * 64)
        with self.assertRaises(ValueError):
            self._mix(result, wrong_hash)

        def explode(path):
            raise OSError("meter failed")
        with self.assertRaises(ValueError):
            self._mix(result, narration, measure=explode)

        imported_audio = self.project / "assets" / "bgm" / "the-king.mp3"
        imported_audio.write_bytes(b"unreviewed-replacement-after-import")
        with self.assertRaises(ValueError):
            self._mix(result, narration)

    def test_stage_refuses_conflicts_local_only_flags_and_bad_volume(self):
        with self.assertRaises(ValueError):
            self._stage({"bgm_library": {"enabled": True}},
                        media_audio={"bgm": {"repo_path": "assets/other.mp3"},
                                     "sfx": []})
        with self.assertRaises(ValueError):
            self._stage({"bgm_library": {"enabled": True, "allow_network": True}})
        with self.assertRaises(ValueError):
            self._stage({"bgm_library": {"enabled": True, "volume": 0}})
        with self.assertRaises(ValueError):
            self._stage({"bgm_library": {"enabled": True, "volume": 0.5}})
        with self.assertRaises(ValueError):
            self._stage({"bgm_library": {"enabled": True, "volume": "loud"}})
        self.assertEqual(self._stage({})["state"], "DISABLED")
        self.assertEqual(self._stage({"bgm_library": {"enabled": False}})["state"],
                         "DISABLED")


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

        manual = self._intent(bgm_policy="local-asset", bgm_track=None)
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
        self.assertIn("library", gates.BGM_POLICIES)


class M5BuildIntegrationTests(unittest.TestCase):
    def test_build_runs_library_stage_and_passes_bgm_to_storyboard(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        library_dir = Path(tmp.name) / "library"
        _write_usable_track(library_dir, "the-king", "The king.mp3")
        fixture_parent = ROOT / "projects" / "_local"
        fixture_parent.mkdir(parents=True, exist_ok=True)
        project = fixture_parent / f"bgm-build-test-{uuid.uuid4().hex[:10]}"
        self.addCleanup(lambda: shutil.rmtree(project, ignore_errors=True))
        (project / "sources").mkdir(parents=True)
        (project / "script").mkdir(parents=True)
        (project / "assets").mkdir(parents=True)
        visual = project / "assets" / "support.png"
        visual.write_bytes(b"synthetic-visual-fixture")
        (project / "sources" / "assets.json").write_text(json.dumps({
            "schema": lib.ASSET_MANIFEST_SCHEMA,
            "assets": [{
                "id": "support_visual", "type": "REAL_SCREENSHOT",
                "repo_path": _repo_label(visual, ROOT),
                "permission": "CREATED_BY_OWNER",
                "sha256": hashlib.sha256(visual.read_bytes()).hexdigest(),
                "usage_scope": "fixture", "evidence_capable": False,
            }],
        }), encoding="utf-8")
        (project / "script" / "claims.json").write_text(
            json.dumps({"schema": "contentops.claim-ledger/v1", "claims": []}),
            encoding="utf-8")
        (project / "script" / "script.json").write_text(json.dumps({
            "schema": "contentops.m5-script/v1",
            "lines": [{"id": "s1", "asset_id": "support_visual",
                       "narration": "fixture narration", "caption": "fixture"}],
        }), encoding="utf-8")
        voice = project / "assets" / "voice" / "narration.wav"
        voice.parent.mkdir(parents=True, exist_ok=True)
        narration_bytes = b"synthetic-m5-narration-audio"
        voice.write_bytes(narration_bytes)
        narration_payload = {
            "schema": "contentops.m5-narration/v1",
            "audio": "assets/voice/narration.wav",
            "sha256": hashlib.sha256(narration_bytes).hexdigest(),
            "duration_s": 1.0, "engine": "fixture",
            "lines": [{"line_id": "s1", "start": 0.0, "duration": 1.0}]}
        config = {"id": project.name, "source_refs": [],
                  "bgm_library": {"enabled": True, "track": "the-king"}}
        captured = {}

        def fake_storyboard(project_arg, config_arg, script, narration, subtitles,
                            assets, media_audio=None):
            captured["media_audio"] = media_audio
            captured["assets"] = assets
            return {"shots": len(assets), "storyboard": {}}

        real_stage_mix = stage_mod.stage_bgm_library_mix

        def fake_mix(project_arg, config_arg, *, bgm_library, narration):
            return real_stage_mix(
                project_arg, config_arg, bgm_library=bgm_library, narration=narration,
                repo_root=ROOT, blocked_error=m5.M5Blocked, write_json=m5._write_json,
                measure=_measure_stub(track_lufs=-10.0, voice_duration=1.0))

        originals = (m5._read_yaml, m5.stage_narration, m5.stage_subtitles,
                     m5.stage_storyboard, m5.stage_bgm_library_mix)
        try:
            m5._read_yaml = lambda path: config
            m5.stage_narration = lambda project_arg, script, **kwargs: narration_payload
            m5.stage_subtitles = lambda project_arg, script, narration: {"cues": 0}
            m5.stage_storyboard = fake_storyboard
            m5.stage_bgm_library_mix = fake_mix
            with mock.patch.dict(os.environ, {"CONTENTOPS_BGM_LIBRARY": str(library_dir)}):
                result = m5.build(project, skip_compose=True, require_copy_review=False)
        finally:
            (m5._read_yaml, m5.stage_narration, m5.stage_subtitles,
             m5.stage_storyboard, m5.stage_bgm_library_mix) = originals
        self.assertEqual(result["stages"]["bgm_library"]["state"], "OK")
        self.assertEqual(result["stages"]["bgm_library"]["track"], "the-king")
        self.assertEqual(result["stages"]["bgm_library_mix"]["state"], "OK")
        self.assertEqual(result["stages"]["bgm_library_mix"]["gain_db"], -24.0)
        self.assertAlmostEqual(result["stages"]["bgm_library_mix"]["volume"],
                               0.06309573, places=6)
        self.assertIn("bgm-the-king", captured["assets"])
        bgm = captured["media_audio"]["bgm"]
        self.assertAlmostEqual(bgm["volume"], 0.06309573, places=6)
        self.assertEqual(bgm["volume"], result["stages"]["bgm_library_mix"]["volume"])
        self.assertTrue(bgm["repo_path"].endswith("assets/bgm/the-king.mp3"))
        self.assertTrue((project / "receipts" / "bgm-library-mix.json").is_file())
        self.assertFalse(result["production_ready"])


class ProgramWindowMixTests(unittest.TestCase):
    """Effective window of the pinned Easel BGM placement, not the whole file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.library_root = Path(self.tmp.name) / "library"
        self.manifest = Path(self.tmp.name) / "catalog.json"
        self.manifest.write_text(json.dumps({
            "schema": lib.LIBRARY_SCHEMA,
            "local_root": "assert/bgm",
            "max_db_below_voice": 18,
            "tracks": [{"id": "the-king", "title": "The king"}],
        }), encoding="utf-8")
        parent = ROOT / "projects" / "_local"
        parent.mkdir(parents=True, exist_ok=True)
        self.project = parent / f"bgm-window-test-{uuid.uuid4().hex[:10]}"
        (self.project / "sources").mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(self.project, ignore_errors=True))
        (self.project / "sources" / "assets.json").write_text(
            json.dumps({"schema": lib.ASSET_MANIFEST_SCHEMA, "assets": []}),
            encoding="utf-8")

    def _import_track(self, track_wav: Path):
        self.library_root.mkdir(parents=True, exist_ok=True)
        body = track_wav.read_bytes()
        target = self.library_root / "the-king.wav"
        target.write_bytes(body)
        (self.library_root / "the-king.rights.json").write_text(
            json.dumps(_rights_record(hashlib.sha256(body).hexdigest())),
            encoding="utf-8")
        return stage_mod.stage_bgm_library(
            self.project, {"id": self.project.name,
                           "bgm_library": {"enabled": True, "track": "the-king"}},
            repo_root=ROOT, blocked_error=ValueError,
            write_json=m5._write_json, relative_label=_repo_label,
            library_manifest=self.manifest, library_root=self.library_root)

    def _write_narration(self, seconds: float, *, lines=None, duration_s=None):
        voice = self.project / "assets" / "voice" / "narration.wav"
        voice.parent.mkdir(parents=True, exist_ok=True)
        _write_tone_wav(voice, seconds, 0.2)
        data = voice.read_bytes()
        record = {"audio": "assets/voice/narration.wav",
                  "sha256": hashlib.sha256(data).hexdigest()}
        if duration_s is not None:
            record["duration_s"] = duration_s
        if lines is not None:
            record["lines"] = lines
        return record

    def _mix(self, bgm_library, narration, **kwargs):
        return stage_mod.stage_bgm_library_mix(
            self.project, {"id": self.project.name},
            bgm_library=bgm_library, narration=narration, repo_root=ROOT,
            blocked_error=ValueError, write_json=m5._write_json, **kwargs)

    def _require_ffmpeg(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("ffmpeg and ffprobe are required for the placed-window mix check")

    def _assert_placed_window_margin(self, *, narration_seconds, track_wav,
                                     placed_prefix, expect_looped, expect_mode,
                                     track_source_seconds):
        self._require_ffmpeg()
        bgm_library = self._import_track(track_wav)
        narration = self._write_narration(
            narration_seconds,
            lines=[{"line_id": "s1", "start": 0.0, "duration": narration_seconds}],
            duration_s=narration_seconds)
        mixed = self._mix(bgm_library, narration)
        mix = mixed["mix"]
        receipt = json.loads(
            (self.project / "receipts" / "bgm-library-mix.json").read_text(encoding="utf-8"))
        window = receipt["program_window"]
        self.assertEqual(window["duration_s"], narration_seconds)
        self.assertEqual(window["basis"], "narration_duration_s")
        self.assertEqual(window["track_looped"], expect_looped)
        self.assertEqual(window["track_play_mode"], expect_mode)
        self.assertEqual(window["track_source_duration_s"], track_source_seconds)
        self.assertAlmostEqual(mix["volume"], 10 ** (mix["gain_db"] / 20.0), places=10)

        narration_wav = self.project / "assets" / "voice" / "narration.wav"
        bgm_wav = ROOT / mixed["audio"]["bgm"]["repo_path"]
        voice_lufs = _ebur128_integrated(["-i", str(narration_wav)])
        placed_lufs = _ebur128_integrated(
            [*placed_prefix, str(bgm_wav), "-t", f"{narration_seconds:.3f}"])
        whole_lufs = _ebur128_integrated(["-i", str(bgm_wav)])
        placed_margin = voice_lufs - (placed_lufs + mix["gain_db"])
        # The fixture discriminates: a whole-file measurement derives a gain
        # that misses 18 dB inside the placed program window.
        whole_file_gain = voice_lufs - 18.0 - whole_lufs
        whole_file_placed_margin = voice_lufs - (placed_lufs + whole_file_gain)
        # Green: the placed program window keeps the 18 dB margin.
        self.assertGreaterEqual(placed_margin, 18.0 - 0.05)
        self.assertGreaterEqual(mix["measured_margin_db"], 18.0)
        self.assertLess(whole_file_placed_margin, 17.5)

    def test_loud_prefix_uses_the_placed_prefix_not_the_whole_track(self):
        track = Path(self.tmp.name) / "loud-prefix.wav"
        _write_tone_wav(track, 10.0, lambda t: 0.3 if t < 2.0 else 0.1)
        self._assert_placed_window_margin(
            narration_seconds=2.0, track_wav=track, placed_prefix=["-i"],
            expect_looped=False, expect_mode="truncated", track_source_seconds=10.0)

    def test_short_track_loop_uses_the_looped_and_truncated_window(self):
        track = Path(self.tmp.name) / "short-loop.wav"
        _write_tone_wav(track, 4.0, lambda t: 0.35 if t < 1.0 else 0.12)
        self._assert_placed_window_margin(
            narration_seconds=6.0, track_wav=track,
            placed_prefix=["-stream_loop", "-1", "-i"],
            expect_looped=True, expect_mode="looped_and_truncated",
            track_source_seconds=4.0)

    def test_nonzero_first_start_and_early_last_end_meter_the_entire_storyboard(self):
        from contentops.workflow.m5_storyboard_stage import align_shots_to_narration

        self._require_ffmpeg()
        voice = self.project / "assets" / "voice" / "narration.wav"
        voice.parent.mkdir(parents=True, exist_ok=True)
        # A deliberately nonuniform test waveform (not music). The prior
        # first-to-last cue window would miss the actual tail that plays.
        _write_tone_wav(voice, 3.0, lambda t: 0.15 if t < 2.0 else 0.5)
        data = voice.read_bytes()
        lines = [{"line_id": "s1", "start": 1.0, "duration": 1.0}]
        narration = {"audio": "assets/voice/narration.wav",
                     "sha256": hashlib.sha256(data).hexdigest(),
                     "duration_s": 3.0, "lines": lines}
        aligned = align_shots_to_narration(
            [{"shot_id": "shot-1"}], [dict(line) for line in lines],
            blocked_error=ValueError, duration_s=3.0)
        storyboard_duration = round(
            max(row["end"] for row in aligned) - min(row["start"] for row in aligned), 3)
        self.assertEqual(storyboard_duration, 3.0)

        track = Path(self.tmp.name) / "steady.wav"
        _write_tone_wav(track, 10.0, 0.2)
        bgm_library = self._import_track(track)
        mixed = self._mix(bgm_library, narration)
        receipt = json.loads(
            (self.project / "receipts" / "bgm-library-mix.json").read_text(encoding="utf-8"))
        window = receipt["program_window"]
        self.assertEqual(window["duration_s"], storyboard_duration)
        self.assertEqual(window["source_offset_s"], 0.0)
        self.assertEqual(window["storyboard_first_start_s"], 0.0)
        self.assertEqual(window["first_speech_start_s"], 1.0)
        self.assertEqual(window["basis"], "narration_duration_s")
        self.assertGreaterEqual(mixed["mix"]["measured_margin_db"], 18.0)

        bgm_wav = ROOT / mixed["audio"]["bgm"]["repo_path"]
        full_voice = _ebur128_integrated(["-i", str(voice), "-t", "3.0"])
        old_voice = _ebur128_integrated(["-i", str(voice), "-t", "1.0"])
        self.assertGreater(abs(full_voice - old_voice), 3.0)
        full_track = _ebur128_integrated(["-i", str(bgm_wav), "-t", "3.0"])
        old_track = _ebur128_integrated(["-i", str(bgm_wav), "-t", "1.0"])
        expected_gain = full_voice - 18.0 - full_track
        old_gain = old_voice - 18.0 - old_track
        self.assertAlmostEqual(mixed["mix"]["gain_db"], expected_gain, delta=0.05)
        self.assertGreater(abs(mixed["mix"]["gain_db"] - old_gain), 3.0)

    def test_program_window_uses_measured_total_and_blocks_when_unknown(self):
        track = Path(self.tmp.name) / "tiny.wav"
        track.write_bytes(b"synthetic-track-bytes")
        bgm_library = self._import_track(track)
        narration = self._write_narration(5.0, duration_s=5.0)

        calls = []

        def recording_measure(path, *, window_s=None, loop=False):
            calls.append((path.name, window_s, loop))
            return _measure_stub(track_lufs=-10.0, voice_duration=5.0,
                                 track_duration=30.0)(path, window_s=window_s, loop=loop)

        mixed = self._mix(bgm_library, narration, measure=recording_measure)
        self.assertEqual(calls, [("narration.wav", 5.0, False), ("the-king.wav", 5.0, True)])
        self.assertEqual(mixed["program_window"]["duration_s"], 5.0)
        self.assertEqual(mixed["program_window"]["basis"], "narration_duration_s")

        calls.clear()
        lined = self._write_narration(
            5.0, lines=[{"line_id": "s1", "start": 0.75, "duration": 2.0}], duration_s=5.0)
        lined_mix = self._mix(bgm_library, lined, measure=recording_measure)
        self.assertEqual(calls, [("narration.wav", 5.0, False), ("the-king.wav", 5.0, True)])
        self.assertEqual(lined_mix["program_window"]["duration_s"], 5.0)
        self.assertEqual(lined_mix["program_window"]["basis"], "narration_duration_s")
        self.assertEqual(lined_mix["program_window"]["first_speech_start_s"], 0.75)

        # Unknown or inconsistent windows fail closed instead of guessing.
        no_window = dict(narration)
        no_window.pop("duration_s")
        cue_only = {**no_window, "lines": [{"start":0.75,"duration":2.0}]}
        bad_lines = self._write_narration(
            5.0, lines=[{"line_id": "s1", "start": 0.0, "duration": 0.0}], duration_s=5.0)
        past_duration = self._write_narration(
            5.0, lines=[{"line_id": "s1", "start": 4.0, "duration": 2.0}], duration_s=5.0)
        longer_than_audio = self._write_narration(
            2.0, lines=[{"line_id": "s1", "start": 0.0, "duration": 4.0}], duration_s=4.0)
        shorter_than_audio = self._write_narration(
            5.0, lines=[{"line_id": "s1", "start": 0.0, "duration": 4.0}], duration_s=4.0)
        for label, record, voice_duration in (
                ("no window", no_window, 5.0),
                ("cue only", cue_only, 5.0),
                ("bad lines", bad_lines, 5.0),
                ("past duration", past_duration, 5.0),
                ("longer than audio", longer_than_audio, 2.0),
                ("shorter than audio", shorter_than_audio, 5.0)):
            with self.subTest(label=label):
                # Rewrite the matching waveform for each case so byte mismatch
                # cannot accidentally make a broken window validation pass.
                current = self._write_narration(voice_duration, lines=record.get("lines"),
                                                duration_s=record.get("duration_s"))
                with self.assertRaises(ValueError):
                    self._mix(bgm_library, current, measure=_measure_stub(
                        track_lufs=-10.0, voice_duration=voice_duration,
                        track_duration=10.0))


class NativeTailLibraryCoexistenceTests(unittest.TestCase):
    """#377 native-tail mix and #438 library BGM selection/metering coexist."""

    def setUp(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("ffmpeg and ffprobe are required for native-tail coexistence")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.library_root = Path(self.tmp.name) / "library"
        self.manifest = Path(self.tmp.name) / "catalog.json"
        self.manifest.write_text(json.dumps({
            "schema": lib.LIBRARY_SCHEMA,
            "local_root": "assert/bgm",
            "max_db_below_voice": 18,
            "tracks": [{"id": "the-king", "title": "The king"}],
        }), encoding="utf-8")
        parent = ROOT / "projects" / "_local"
        parent.mkdir(parents=True, exist_ok=True)
        # #442 stages a run-<run_id>-* temp directory under this project; keep the
        # fixture name short so the nested candidate path stays under MAX_PATH.
        self.project = parent / f"bt-{uuid.uuid4().hex[:8]}"
        for name in ("sources", "script", "assets/voice", "final", "receipts"):
            (self.project / name).mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(self.project, ignore_errors=True))
        self.upstream = (Path(self.tmp.name) / "workbench" / "skills" / "builtin"
                         / "example" / "scripts" / "assemble.py")
        self.upstream.parent.mkdir(parents=True)
        self.native = self._clip(self.project / "assets" / "native.mp4", 3.0)
        self.short = self._clip(self.project / "assets" / "native-short.mp4", 2.9)
        self.assets = [
            self._asset_row("native_clip", self.native),
        ]
        (self.project / "sources" / "assets.json").write_text(
            json.dumps({"schema": lib.ASSET_MANIFEST_SCHEMA, "assets": self.assets}),
            encoding="utf-8")

    def _clip(self, path: Path, audio_seconds: float) -> Path:
        from process_utils import hidden_run
        result = hidden_run(
            ["ffmpeg", "-nostdin", "-v", "error",
             "-f", "lavfi", "-i", "testsrc2=size=192x108:rate=30:duration=3",
             "-f", "lavfi", "-i",
             f"sine=frequency=430:sample_rate=48000:duration={audio_seconds}",
             "-af", "volume=3.0", "-c:v", "libx264", "-threads", "2",
             "-c:a", "aac", str(path)], timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return path

    def _asset_row(self, asset_id: str, path: Path, **extra) -> dict:
        return {
            "id": asset_id, "type": "REAL_RECORDING",
            "repo_path": _repo_label(path, ROOT),
            "permission": "CREATED_BY_OWNER",
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "usage_scope": "fixture", "evidence_capable": False,
            **extra,
        }

    def _tone_signal(self, path: Path, frequency: float, start: float,
                     duration: float) -> float:
        from process_utils import hidden_run
        sample = array.array("h")
        with tempfile.TemporaryDirectory() as td:
            pcm = Path(td) / "decoded.pcm"
            result = hidden_run(
                ["ffmpeg", "-nostdin", "-v", "error", "-ss", str(start),
                 "-i", str(path), "-t", str(duration), "-ac", "1", "-ar", "48000",
                 "-f", "s16le", str(pcm)], timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            sample.frombytes(pcm.read_bytes())
        if sys.byteorder != "little":
            sample.byteswap()
        self.assertGreaterEqual(len(sample), 4800)
        step = 2 * math.pi * frequency / 48000
        real = sum(y * math.cos(step * i) for i, y in enumerate(sample))
        imag = sum(y * math.sin(step * i) for i, y in enumerate(sample))
        return 2 * math.hypot(real, imag) / len(sample)

    def _stage_library_and_mix(self):
        track_source = Path(self.tmp.name) / "track-source.wav"
        _write_tone_wav(track_source, 2.0, 0.25)
        _write_usable_track(self.library_root, "the-king", "the-king.wav",
                            data=track_source.read_bytes())
        config = {"id": self.project.name,
                  "bgm_library": {"enabled": True, "track": "the-king"}}
        staged = stage_mod.stage_bgm_library(
            self.project, config, repo_root=ROOT, blocked_error=ValueError,
            write_json=m5._write_json, relative_label=_repo_label,
            library_manifest=self.manifest, library_root=self.library_root)
        self.assertEqual(staged["state"], "OK")
        voice = self.project / "assets" / "voice" / "narration.wav"
        _write_tone_wav(voice, 3.0, 0.6)
        narration = {
            "schema": "contentops.m5-narration/v1",
            "audio": "assets/voice/narration.wav",
            "sha256": hashlib.sha256(voice.read_bytes()).hexdigest(),
            "duration_s": 3.0,
            "lines": [{"line_id": "s1", "start": 0.0, "duration": 3.0}],
        }
        (self.project / "receipts" / "narration.json").write_text(
            json.dumps(narration), encoding="utf-8")
        mixed = stage_mod.stage_bgm_library_mix(
            self.project, config, bgm_library=staged, narration=narration,
            repo_root=ROOT, blocked_error=ValueError, write_json=m5._write_json)
        self.assertEqual(mixed["state"], "OK")
        receipt = json.loads((self.project / "receipts" / "bgm-library-mix.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(receipt["program_window"]["source_offset_s"], 0.0)
        self.assertEqual(receipt["program_window"]["duration_s"], 3.0)
        self.assertGreaterEqual(receipt["measured_margin_db"], 18.0)
        self.assertFalse(receipt["enforcement"]["final_mix_measured"])
        return mixed["audio"]["bgm"], voice

    def _write_board(self, video: Path, bgm: dict, volume: float, *,
                     voice: Path) -> None:
        board = {
            "size": "192x108",
            "shots": [{"video": _repo_label(video, ROOT), "duration": 3,
                       "audio_mode": "native"}],
            "narration": _repo_label(voice, ROOT),
            "bgm": bgm["repo_path"],
            "bgm_volume": volume,
        }
        (self.project / "script" / "storyboard.json").write_text(
            json.dumps(board), encoding="utf-8")

    def _run_adapter(self, *, bed: Path, workbench: bool):
        from types import SimpleNamespace
        from unittest.mock import patch
        import assemble_easel
        calls, seen, active = [], [], {"bed": bed}
        real = assemble_easel.hidden_run

        def engine(argv, **kwargs):
            calls.append(list(argv))
            if any(str(self.upstream) == str(part) for part in argv):
                seen.append(json.loads(Path(
                    argv[argv.index("--storyboard") + 1]).read_text(encoding="utf-8")))
                shutil.copyfile(active["bed"], argv[argv.index("-o") + 1])
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            return real(argv, **kwargs)

        with patch.object(assemble_easel, "_upstream_assemble", return_value=self.upstream), \
                patch.object(assemble_easel, "_engine_block",
                             return_value={"tag": "v0.3.0"}), \
                patch.object(assemble_easel, "hidden_run", side_effect=engine):
            result = assemble_easel.run(
                self.project, out_name="result", workbench_runtime=workbench)
        return result, calls, seen

    def _assert_native_bus_unpadded(self, calls) -> None:
        graphs = [argv[argv.index("-filter_complex") + 1]
                  for argv in calls if "-filter_complex" in argv]
        self.assertTrue(graphs)
        for graph in graphs:
            for chain in graph.split(";"):
                if "apad" in chain:
                    self.assertTrue(chain.startswith("[1:a:0]") and chain.endswith("[key]"),
                                    f"apad applied outside the sidechain key: {chain}")
        return graphs

    def test_measured_library_gain_drives_the_native_tail_mix(self):
        bgm, voice = self._stage_library_and_mix()
        volume = float(bgm["volume"])
        self.assertGreater(volume, 0.0)
        self._write_board(self.native, bgm, volume, voice=voice)
        result, calls, seen = self._run_adapter(bed=self.native, workbench=True)
        self.assertEqual(result["status"], "OK", result)
        self.assertEqual(result["audio_mix"]["samples"], 144000)
        self.assertTrue(result["bgm_timeline"]["ok"])
        self.assertEqual(result["audio_mix"]["timeline"]["code"],
                         result["bgm_timeline"]["code"].replace("BGM_", "MIX_", 1))
        # The pinned composer renders picture/native bed only; #377 mixes after.
        self.assertFalse({"sfx", "narration", "bgm"} & seen[-1].keys())
        graphs = self._assert_native_bus_unpadded(calls)
        music_chains = [chain for graph in graphs for chain in graph.split(";")
                        if chain.endswith("[music]")]
        self.assertTrue(music_chains)
        self.assertIn(f"volume={volume}", music_chains[0])
        output = Path(result["video"])
        self.assertTrue(output.is_file())
        # Native bed and late library music both survive in the mixed output.
        self.assertGreater(self._tone_signal(output, 430, 2.7, 0.15), 200)
        self.assertGreater(self._tone_signal(output, 170, 2.7, 0.15), 30)
        # The candidate receipt records the measured gain, not a fixed percentage.
        receipt = json.loads(Path(result["receipt"]).read_text(encoding="utf-8"))
        self.assertEqual(receipt["status"], "OK")
        self.assertEqual(receipt["audio_mix"]["samples"], 144000)

    def test_short_native_bed_still_fails_closed_with_library_bgm(self):
        bgm, voice = self._stage_library_and_mix()
        volume = float(bgm["volume"])
        previous = self.project / "final" / "result.mp4"
        prior_bytes = b"existing reviewer video"
        previous.write_bytes(prior_bytes)
        self._write_board(self.short, bgm, volume, voice=voice)
        result, calls, _seen = self._run_adapter(bed=self.short, workbench=False)
        self.assertEqual(result["status"], "BLOCKED", result)
        self.assertEqual(result["stage"], "native_tail_mix", result)
        self.assertIn("native bed does not cover the picture",
                      str(result.get("detail", "")))
        self.assertEqual(result["upstream"], str(self.upstream))
        self.assertEqual(previous.read_bytes(), prior_bytes)
        self._assert_native_bus_unpadded(calls)

    def test_library_rights_binding_is_enforced_on_the_candidate_bgm_path(self):
        bgm, voice = self._stage_library_and_mix()
        volume = float(bgm["volume"])
        self._write_board(self.native, bgm, volume, voice=voice)
        # Replacing the imported bytes while keeping the old review record must
        # be refused, even if the manifest digest is updated to match.
        imported = ROOT / bgm["repo_path"]
        imported.write_bytes(b"unreviewed-replacement-audio")
        manifest_path = self.project / "sources" / "assets.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for row in manifest["assets"]:
            if row.get("origin") == "BGM_LIBRARY":
                row["sha256"] = hashlib.sha256(imported.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        result, _calls, _seen = self._run_adapter(bed=self.native, workbench=True)
        self.assertEqual(result["status"], "BLOCKED", result)
        self.assertIn("library rights review does not bind current bytes",
                      str(result.get("reason")))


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
