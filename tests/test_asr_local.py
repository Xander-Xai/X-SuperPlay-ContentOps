"""Offline tests for the local explicit whisper.cpp detector slice (Issue #423).

Every test uses synthetic local bytes, temporary directories and an injected
stub runner. No real detector binary, model, audio file, provider credential
or network call is used.
"""

from __future__ import annotations

import copy
import hashlib
import io
import json
import math
import os
import sys
import tempfile
import unittest
import wave
from array import array
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for item in (ROOT / "src", ROOT / "scripts"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

from contentops.easel import path_safety  # noqa: E402
from contentops.media import asr_local as asr  # noqa: E402
from contentops.media.media_paths import checked_asset_path  # noqa: E402
from contentops.workflow import m5_subtitles_stage as subtitles  # noqa: E402
from contentops.workflow.m5_pronunciation import digest, text_digest  # noqa: E402

ACCOUNT = "acct-synthetic"
SCRIPT = {
    "lines": [
        {"id": "l1", "narration": "第一行本地检测"},
        {"id": "l2", "narration": "第二行本地检测"},
    ]
}
TIMINGS = [
    {"start": 0.0, "duration": 0.9, "line_id": "l1"},
    {"start": 1.0, "duration": 0.9, "line_id": "l2"},
]
DURATION_S = 2.0


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _recent_iso() -> str:
    return _iso(datetime.now(timezone.utc) - timedelta(days=1))


def _wav_bytes(duration: float = DURATION_S, *, rate: int = 16000, amplitude: int = 8000) -> bytes:
    buffer = io.BytesIO()
    frames = int(round(rate * duration))
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        samples = array("h", (int(amplitude * math.sin(2 * math.pi * 440 * i / rate)) for i in range(frames)))
        if sys.byteorder != "little":
            samples.byteswap()
        writer.writeframes(samples.tobytes())
    return buffer.getvalue()


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _make_runtime(base: Path):
    home = base / ".runtime" / "local-asr"
    bindir = home / "bin"
    bindir.mkdir(parents=True)
    binary_name = "whisper-cli.exe" if os.name == "nt" else "whisper-cli"
    binary = bindir / binary_name
    binary.write_bytes(b"synthetic pinned whisper binary\n")
    model = home / asr.MODEL_NAME
    model.write_bytes(b"synthetic pinned ggml small model\n")
    tools = base / "tools"
    tools.mkdir(parents=True)
    ffmpeg = tools / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    ffmpeg.write_bytes(b"synthetic shared ffmpeg\n")
    model_sha = _sha_bytes(model.read_bytes())
    doc = {
        "schema": asr.SCHEMA,
        "version": asr.VERSION,
        "source_revision": asr.SOURCE_REVISION,
        "license": "MIT",
        "offline_only": True,
        "reviewed_by": "Synthetic Reviewer",
        "reviewed_at": _recent_iso(),
        "bin_sha256": {binary_name: _sha_bytes(binary.read_bytes())},
        "model_sha256": model_sha,
        "ffmpeg_sha256": _sha_bytes(ffmpeg.read_bytes()),
    }
    manifest = home / "runtime.json"
    _write_json(manifest, doc)
    return SimpleNamespace(
        root=base, home=home, manifest=manifest, doc=doc, binary=binary,
        model=model, ffmpeg=ffmpeg, model_sha=model_sha,
    )


def _runtime_patches(rt) -> ExitStack:
    stack = ExitStack()
    stack.enter_context(mock.patch.object(asr, "MODEL_SHA256", rt.model_sha))
    stack.enter_context(mock.patch.object(asr.shutil, "which", return_value=str(rt.ffmpeg)))
    return stack


def _reviewed_doc(
    audio_path: Path,
    script: dict,
    timings: list[dict],
    *,
    account: str = ACCOUNT,
    approval_overrides: dict | None = None,
) -> dict:
    audio_hash = _sha_bytes(audio_path.read_bytes())
    approval = {
        "scope": "LOCAL_ASR_DETECTOR_ONLY",
        "account_slug": account,
        "local_analysis": True,
        "work_use": True,
        "track_role": "DUB_NARRATION",
        "language": "zh",
        "source_type": "OWNER_ORIGINAL_NARRATION",
        "rights_basis": "Synthetic test narration recorded by the owner.",
        "rights_evidence": None,
        "rights_evidence_sha256": None,
        "reviewer": "Synthetic Reviewer",
        "reviewed_at": _recent_iso(),
        "audio_sha256": audio_hash,
        "text_sha256": text_digest(script),
        "timings_sha256": digest(timings),
    }
    if approval_overrides:
        approval.update(approval_overrides)
    return {
        "sha256": audio_hash,
        "text_sha256": text_digest(script),
        "lines": copy.deepcopy(timings),
        "local_asr_authorization": approval,
    }


def _make_project(
    base: Path,
    *,
    script: dict | None = None,
    timings: list[dict] | None = None,
    account: str = ACCOUNT,
    approval_overrides: dict | None = None,
) -> Path:
    script = copy.deepcopy(script or SCRIPT)
    timings = copy.deepcopy(timings or TIMINGS)
    project = base / "project"
    audio_dir = project / "assets" / "voice"
    receipts = project / "receipts"
    audio_dir.mkdir(parents=True)
    receipts.mkdir(parents=True)
    wav = _wav_bytes(DURATION_S)
    (audio_dir / "reviewed-input.wav").write_bytes(wav)
    (audio_dir / "narration.wav").write_bytes(wav)
    _write_json(
        receipts / "reviewed-narration.json",
        _reviewed_doc(audio_dir / "reviewed-input.wav", script, timings,
                      account=account, approval_overrides=approval_overrides),
    )
    return project


def _cue_findings(timings: list[dict]) -> list[dict]:
    findings = []
    for timing in timings:
        start_ms = round(timing["start"] * 1000)
        findings.append({
            "line_id": timing["line_id"],
            "start_ms": start_ms,
            "end_ms": start_ms + round(timing["duration"] * 1000),
            "status": "TEXT_TIMING_PLAUSIBLE",
            "coverage": 0.95,
            "ordered_similarity": 0.95,
        })
    return findings


def _current_receipt(project: Path, source: dict, timings: list[dict]) -> dict:
    audio = project / "assets" / "voice" / "narration.wav"
    narration_raw = (project / "receipts" / "narration.json").read_bytes()
    return {
        "schema": "contentops.asr-backcheck/v1",
        "provider": "whisper.cpp-local",
        "model": asr.MODEL_NAME,
        "role": "DETECTOR_ONLY",
        "audio": "project://assets/voice/narration.wav",
        "audio_bytes": audio.stat().st_size,
        "audio_sha256": source["audio_sha256"],
        "expected_sha256": source["expected_sha256"],
        "narration_receipt_sha256": _sha_bytes(narration_raw),
        "can_approve_quality": False,
        "manual_listening_required": True,
        "production_ready": False,
        "publish_authorized": False,
        "account_bound": True,
        "detector_execution": "LOCAL_DETECTOR_EXECUTED",
        "status": "NO_PROBLEM_DETECTED",
        "network_called": False,
        "blocks_human_review": False,
        "capabilities": {
            "text": True, "timestamps": True, "language": True,
            "phoneme_detection": False, "voice_quality": False,
        },
        "coverage": 0.95,
        "issues": [],
        "cue_findings": _cue_findings(timings),
        "local_detector": {
            "execution": "LOCAL_DETECTOR_EXECUTED",
            "source": copy.deepcopy(source),
            "network_called": False,
            "duration_s": source["duration_s"],
            "runtime": {
                "version": asr.VERSION,
                "source_revision": asr.SOURCE_REVISION,
                "model": asr.MODEL_NAME,
                "model_sha256": asr.MODEL_SHA256,
                "binary_sha256": "a" * 64,
                "inventory_sha256": "b" * 64,
                "ffmpeg_sha256": "c" * 64,
                "runtime_review_sha256": "d" * 64,
            },
            "normalized_sha256": "e" * 64,
            "output_sha256": "f" * 64,
            "transcript_sha256": "0" * 64,
            "segments_sha256": "1" * 64,
        },
    }


def _write_current_bundle(base: Path, *, script: dict | None = None,
                          timings: list[dict] | None = None):
    script = copy.deepcopy(script or SCRIPT)
    timings = copy.deepcopy(timings or TIMINGS)
    project = _make_project(base, script=script, timings=timings)
    source = asr.source_authority(project, script, ACCOUNT)
    narration = {
        "voice_provider": "existing",
        "sha256": source["audio_sha256"],
        "text_sha256": source["expected_sha256"],
        "lines": copy.deepcopy(timings),
    }
    _write_json(project / "receipts" / "narration.json", narration)
    receipt = _current_receipt(project, source, timings)
    _write_json(project / "receipts" / "asr-backcheck.json", receipt)
    return project, script, source, narration, receipt


class CheckedAssetPathTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.root = base / "repo"
        self.project = self.root / "projects" / "demo"
        (self.project / "assets").mkdir(parents=True)
        (self.project / "assets" / "clip.txt").write_text("x", encoding="utf-8")
        (self.root / "sub").mkdir()
        (self.root / "sub" / "nested.txt").write_text("z", encoding="utf-8")
        (self.root / "shared.txt").write_text("y", encoding="utf-8")
        (base / "outside.txt").write_text("outside", encoding="utf-8")

    def test_resolves_project_repo_and_repo_relative_paths(self):
        project_target = checked_asset_path(
            "project://assets/clip.txt", repo_root=self.root, project_root=self.project)
        self.assertEqual(project_target.resolve(), (self.project / "assets" / "clip.txt").resolve())
        repo_target = checked_asset_path("repo://shared.txt", repo_root=self.root)
        self.assertEqual(repo_target.resolve(), (self.root / "shared.txt").resolve())
        relative_target = checked_asset_path("sub/nested.txt", repo_root=self.root)
        self.assertEqual(relative_target.resolve(), (self.root / "sub" / "nested.txt").resolve())

    def test_rejects_bad_references(self):
        cases = [
            ("empty", ""),
            ("nul", "shared\x00.txt"),
            ("parent traversal", "../outside.txt"),
            ("nested traversal", "sub/../../outside.txt"),
            ("absolute", str(self.root / "shared.txt")),
            ("windows drive", "C:/Users/secret.txt"),
            ("colon", "shared.txt:stream"),
            ("missing file", "missing.txt"),
        ]
        for name, reference in cases:
            with self.subTest(case=name):
                with self.assertRaises(ValueError):
                    checked_asset_path(reference, repo_root=self.root)

    def test_rejects_rooted_paths_without_drive_letters(self):
        same_drive_rooted = (
            str((self.root / "shared.txt").resolve())
            .replace("\\", "/")
            .split(":", 1)[-1]
        )
        cases = [
            ("posix root", "/etc/passwd"),
            ("windows rooted", "\\\\Windows\\\\win.ini"),
            ("same-drive rooted", same_drive_rooted),
            ("rooted project scheme", "project:///assets/clip.txt"),
            ("empty project scheme", "project://"),
            ("empty repo scheme", "repo://"),
        ]
        for name, reference in cases:
            with self.subTest(case=name):
                with self.assertRaises(ValueError) as ctx:
                    checked_asset_path(
                        reference, repo_root=self.root, project_root=self.project
                    )
                self.assertIn("unsafe asset reference", str(ctx.exception))

    def test_rooted_path_never_probes_linklike_outside_root(self):
        with mock.patch.object(path_safety, "is_linklike") as probe:
            for reference in ("/Windows/win.ini", "\\\\Windows\\\\win.ini"):
                with self.subTest(case=reference):
                    with self.assertRaises(ValueError):
                        checked_asset_path(reference, repo_root=self.root)
        probe.assert_not_called()

    def test_rejects_project_reference_without_project_root(self):
        with self.assertRaises(ValueError):
            checked_asset_path("project://assets/clip.txt", repo_root=self.root)

    def test_rejects_linklike_asset_path_deterministically(self):
        with mock.patch.object(path_safety, "is_linklike",
                               side_effect=lambda path: Path(path).name == "clip.txt"):
            with self.assertRaises(ValueError) as ctx:
                checked_asset_path("project://assets/clip.txt",
                                   repo_root=self.root, project_root=self.project)
        self.assertIn("linked asset reference", str(ctx.exception))


class ValidateTimingsTests(unittest.TestCase):
    @staticmethod
    def _script(ids=("l1", "l2")):
        return {"lines": [{"id": cue, "narration": f"line {cue}"} for cue in ids]}

    @staticmethod
    def _timings(*, ids=("l1", "l2")):
        return [
            {"start": 0.0, "duration": 0.9, "line_id": ids[0]},
            {"start": 1.0, "duration": 0.9, "line_id": ids[1]},
        ]

    def assertTimelineRejected(self, script, narration, *, require_ids=False, fragment="NARRATION_CUE"):
        with self.assertRaises(ValueError) as ctx:
            subtitles.validate_timings(script, narration, blocked_error=ValueError,
                                       require_ids=require_ids)
        self.assertIn(fragment, str(ctx.exception))

    def test_accepts_valid_timings_with_and_without_line_ids(self):
        subtitles.validate_timings(
            self._script(), {"lines": self._timings(), "duration_s": 2.0},
            blocked_error=ValueError, require_ids=True)
        no_ids = [{"start": 0.0, "duration": 0.9}, {"start": 1.0, "duration": 0.9}]
        subtitles.validate_timings(
            self._script(), {"lines": no_ids, "duration_s": 2.0},
            blocked_error=ValueError, require_ids=False)

    def test_rejects_empty_or_mismatched_lines(self):
        self.assertTimelineRejected(
            {"lines": []}, {"lines": [], "duration_s": 2.0})
        self.assertTimelineRejected(
            self._script(), {"lines": [], "duration_s": 2.0})
        self.assertTimelineRejected(
            self._script(), {"lines": self._timings()[:1], "duration_s": 2.0})

    def test_rejects_bool_nan_inf_negative_and_zero_duration(self):
        base = self._timings()
        bad_values = [
            {"start": True},
            {"start": float("nan")},
            {"duration": float("inf")},
            {"start": -0.1},
            {"duration": 0.0},
            {"duration": True},
        ]
        for overrides in bad_values:
            with self.subTest(overrides=overrides):
                rows = copy.deepcopy(base)
                rows[0].update(overrides)
                self.assertTimelineRejected(
                    self._script(), {"lines": rows, "duration_s": 2.0}, require_ids=True)

    def test_rejects_overlap_past_end_and_submillisecond_cue(self):
        overlap = [
            {"start": 0.0, "duration": 1.0, "line_id": "l1"},
            {"start": 0.5, "duration": 0.5, "line_id": "l2"},
        ]
        self.assertTimelineRejected(
            self._script(), {"lines": overlap, "duration_s": 2.0}, require_ids=True)

        past_end = [
            {"start": 0.0, "duration": 0.9, "line_id": "l1"},
            {"start": 1.5, "duration": 1.0, "line_id": "l2"},
        ]
        self.assertTimelineRejected(
            self._script(), {"lines": past_end, "duration_s": 2.0}, require_ids=True)

        tiny = [{"start": 0.0, "duration": 0.0001, "line_id": "l1"}]
        self.assertTimelineRejected(
            {"lines": [{"id": "l1", "narration": "x"}]},
            {"lines": tiny, "duration_s": 2.0}, require_ids=True)

    def test_rejects_mismatched_duplicate_and_blank_line_ids(self):
        mismatch = [
            {"start": 0.0, "duration": 0.9, "line_id": "l1"},
            {"start": 1.0, "duration": 0.9, "line_id": "wrong"},
        ]
        self.assertTimelineRejected(
            self._script(), {"lines": mismatch, "duration_s": 2.0},
            require_ids=True, fragment="NARRATION_CUE_ID_MISMATCH")

        missing_ids = [
            {"start": 0.0, "duration": 0.9},
            {"start": 1.0, "duration": 0.9},
        ]
        self.assertTimelineRejected(
            self._script(), {"lines": missing_ids, "duration_s": 2.0},
            require_ids=True, fragment="NARRATION_CUE_ID_MISMATCH")

        duplicate_script = self._script(("l1", "l1"))
        self.assertTimelineRejected(
            duplicate_script, {"lines": self._timings(ids=("l1", "l1")), "duration_s": 2.0},
            require_ids=True, fragment="NARRATION_CUE_ID_MISMATCH")

        blank_script = self._script(("l1", "  "))
        self.assertTimelineRejected(
            blank_script,
            {"lines": self._timings(ids=("l1", "  ")), "duration_s": 2.0},
            require_ids=True, fragment="NARRATION_CUE_ID_MISMATCH")


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def assertRuntimeBlocked(self, rt, fragment):
        with _runtime_patches(rt):
            with self.assertRaises(asr.LocalAsrBlocked) as ctx:
                asr.load_runtime(rt.root)
        self.assertIn(fragment, str(ctx.exception))

    def test_load_runtime_accepts_verified_pinned_install(self):
        rt = _make_runtime(self.base / "ok")
        with _runtime_patches(rt):
            runtime = asr.load_runtime(rt.root)
        self.assertEqual(runtime.binary.resolve(), rt.binary.resolve())
        self.assertEqual(runtime.model.resolve(), rt.model.resolve())
        self.assertEqual(runtime.ffmpeg.resolve(), rt.ffmpeg.resolve())
        authority = runtime.authority
        self.assertEqual(authority["version"], asr.VERSION)
        self.assertEqual(authority["source_revision"], asr.SOURCE_REVISION)
        self.assertEqual(authority["model"], asr.MODEL_NAME)
        self.assertEqual(authority["model_sha256"], rt.model_sha)
        self.assertEqual(authority["binary_sha256"], rt.doc["bin_sha256"][rt.binary.name])
        self.assertEqual(authority["ffmpeg_sha256"], rt.doc["ffmpeg_sha256"])
        self.assertEqual(authority["inventory_sha256"], digest(rt.doc["bin_sha256"]))
        self.assertEqual(authority["runtime_review_sha256"],
                         _sha_bytes(rt.manifest.read_bytes()))

    def test_load_runtime_rejects_missing_or_invalid_manifest(self):
        empty = self.base / "empty"
        empty.mkdir()
        with self.assertRaises(asr.LocalAsrBlocked) as ctx:
            asr.load_runtime(empty)
        self.assertIn("LOCAL_ASR_RUNTIME_REQUIRED", str(ctx.exception))

        invalid = _make_runtime(self.base / "invalid")
        invalid.manifest.write_text("{not json", encoding="utf-8")
        self.assertRuntimeBlocked(invalid, "LOCAL_ASR_RUNTIME_REQUIRED")

    def test_load_runtime_rejects_wrong_review_fields(self):
        mutations = [
            ("schema", {"schema": "wrong"}),
            ("version", {"version": "0.0.0"}),
            ("revision", {"source_revision": "0" * 40}),
            ("license", {"license": "Apache-2.0"}),
            ("offline", {"offline_only": False}),
            ("reviewer", {"reviewed_by": ""}),
            ("future reviewed_at", {"reviewed_at": _iso(datetime.now(timezone.utc) + timedelta(days=1))}),
            ("bad reviewed_at", {"reviewed_at": "not-a-date"}),
            ("naive reviewed_at", {"reviewed_at": "2026-12-28T12:00:00"}),
        ]
        for index, (name, change) in enumerate(mutations):
            with self.subTest(case=name):
                rt = _make_runtime(self.base / f"review-{index}")
                rt.doc.update(change)
                _write_json(rt.manifest, rt.doc)
                self.assertRuntimeBlocked(rt, "LOCAL_ASR_RUNTIME_REVIEW_REQUIRED")

    def test_load_runtime_rejects_wrong_model_sha(self):
        rt = _make_runtime(self.base / "model-doc")
        rt.doc["model_sha256"] = "0" * 64
        _write_json(rt.manifest, rt.doc)
        self.assertRuntimeBlocked(rt, "LOCAL_ASR_MODEL_CHANGED")

        rt = _make_runtime(self.base / "model-bytes")
        rt.model.write_bytes(rt.model.read_bytes() + b"tampered")
        self.assertRuntimeBlocked(rt, "LOCAL_ASR_MODEL_CHANGED")

    def test_load_runtime_rejects_missing_extra_and_linked_binary(self):
        missing = _make_runtime(self.base / "missing")
        missing.binary.unlink()
        self.assertRuntimeBlocked(missing, "LOCAL_ASR_RUNTIME_INVENTORY_CHANGED")

        extra = _make_runtime(self.base / "extra")
        (extra.binary.parent / "unexpected.dll").write_bytes(b"extra")
        self.assertRuntimeBlocked(extra, "LOCAL_ASR_RUNTIME_INVENTORY_CHANGED")

        uninventoried = _make_runtime(self.base / "uninventoried")
        uninventoried.doc["bin_sha256"] = {}
        _write_json(uninventoried.manifest, uninventoried.doc)
        self.assertRuntimeBlocked(uninventoried, "LOCAL_ASR_RUNTIME_INVENTORY_REQUIRED")

        linked = _make_runtime(self.base / "linked")
        binary_name = linked.binary.name
        selector = lambda path: Path(path).name == binary_name  # noqa: E731
        with mock.patch.object(asr, "MODEL_SHA256", linked.model_sha), \
                mock.patch.object(asr.shutil, "which", return_value=str(linked.ffmpeg)), \
                mock.patch.object(asr, "is_linklike", side_effect=selector), \
                mock.patch.object(path_safety, "is_linklike", side_effect=selector):
            with self.assertRaises(asr.LocalAsrBlocked) as ctx:
                asr.load_runtime(linked.root)
        self.assertIn("LOCAL_ASR_RUNTIME_FILES_MISSING_OR_UNSAFE", str(ctx.exception))


class ParseOutputTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.model = Path(self._tmp.name) / asr.MODEL_NAME
        self.model.write_bytes(b"synthetic model")

    def _payload(self, language="zh"):
        return {
            "params": {"translate": False, "language": language, "model": str(self.model)},
            "result": {"language": language},
            "model": {"multilingual": True, "type": "small"},
            "transcription": [
                {"offsets": {"from": 0, "to": 900}, "text": "第一行" if language == "zh" else "first line"},
                {"offsets": {"from": 900, "to": 1800}, "text": "第二行" if language == "zh" else "second line"},
            ],
        }

    def assertParseRejected(self, payload, fragment, *, language="zh", duration_s=2.0):
        with self.assertRaises(asr.LocalAsrBlocked) as ctx:
            asr.parse_output(payload, language=language, duration_s=duration_s, model=self.model)
        self.assertIn(fragment, str(ctx.exception))

    def test_accepts_valid_multilingual_segments(self):
        for language, expected_text in (("zh", "第一行 第二行"), ("en", "first line second line")):
            with self.subTest(language=language):
                text, segments = asr.parse_output(
                    self._payload(language), language=language, duration_s=2.0, model=self.model)
                self.assertEqual(text, expected_text)
                self.assertEqual(segments, [
                    {"start_ms": 0, "end_ms": 900, "text": "第一行" if language == "zh" else "first line"},
                    {"start_ms": 900, "end_ms": 1800,
                     "text": "第二行" if language == "zh" else "second line"},
                ])

    def test_rejects_wrong_language_translation_and_model(self):
        payload = self._payload()
        payload["params"]["language"] = "en"
        self.assertParseRejected(payload, "LOCAL_ASR_OUTPUT_WRONG_MODEL_LANGUAGE_OR_TRANSLATION")

        payload = self._payload()
        payload["result"]["language"] = "en"
        self.assertParseRejected(payload, "LOCAL_ASR_OUTPUT_WRONG_MODEL_LANGUAGE_OR_TRANSLATION")

        payload = self._payload()
        payload["params"]["translate"] = True
        self.assertParseRejected(payload, "LOCAL_ASR_OUTPUT_WRONG_MODEL_LANGUAGE_OR_TRANSLATION")

        payload = self._payload()
        payload["params"]["model"] = str(self.model.parent / "other.bin")
        self.assertParseRejected(payload, "LOCAL_ASR_OUTPUT_WRONG_MODEL_LANGUAGE_OR_TRANSLATION")

        payload = self._payload()
        payload["model"]["multilingual"] = False
        self.assertParseRejected(payload, "LOCAL_ASR_OUTPUT_WRONG_MODEL_LANGUAGE_OR_TRANSLATION")

        payload = self._payload()
        payload["model"]["type"] = "base"
        self.assertParseRejected(payload, "LOCAL_ASR_OUTPUT_WRONG_MODEL_LANGUAGE_OR_TRANSLATION")

        payload = self._payload()
        payload["model"] = None
        self.assertParseRejected(payload, "LOCAL_ASR_OUTPUT_WRONG_MODEL_LANGUAGE_OR_TRANSLATION")

    def test_rejects_missing_invalid_or_out_of_range_timestamps(self):
        empty = self._payload()
        empty["transcription"] = []
        self.assertParseRejected(empty, "LOCAL_ASR_OUTPUT_EMPTY")

        missing_offsets = self._payload()
        missing_offsets["transcription"][0].pop("offsets")
        self.assertParseRejected(missing_offsets, "LOCAL_ASR_OUTPUT_TIMESTAMPS_REQUIRED")

        non_int = self._payload()
        non_int["transcription"][0]["offsets"]["from"] = 0.0
        self.assertParseRejected(non_int, "LOCAL_ASR_OUTPUT_TIMESTAMPS_INVALID")

        for name, offsets in (
            ("nan", {"from": float("nan"), "to": 100}),
            ("inf", {"from": 0, "to": float("inf")}),
            ("negative start", {"from": -1, "to": 100}),
            ("inverted", {"from": 500, "to": 100}),
            ("zero length", {"from": 100, "to": 100}),
        ):
            with self.subTest(case=name):
                payload = self._payload()
                payload["transcription"][0]["offsets"] = offsets
                self.assertParseRejected(payload, "LOCAL_ASR_OUTPUT_TIMESTAMPS_INVALID")

        decreasing = self._payload()
        decreasing["transcription"][1]["offsets"] = {"from": 500, "to": 1000}
        self.assertParseRejected(decreasing, "LOCAL_ASR_OUTPUT_TIMESTAMPS_INVALID")

        past_duration = self._payload()
        past_duration["transcription"][1]["offsets"]["to"] = 2500
        self.assertParseRejected(past_duration, "LOCAL_ASR_OUTPUT_TIMESTAMPS_INVALID",
                                 duration_s=1.0)

    def test_rejects_empty_marker_and_oversized_text(self):
        for name, text in (("blank", "   "), ("marker", "[BLANK_AUDIO]")):
            with self.subTest(case=name):
                payload = self._payload()
                payload["transcription"] = [{"offsets": {"from": 0, "to": 500}, "text": text}]
                self.assertParseRejected(payload, "LOCAL_ASR_OUTPUT_EMPTY")

        oversized = self._payload()
        oversized["transcription"] = [{"offsets": {"from": 0, "to": 500}, "text": "a" * 10001}]
        self.assertParseRejected(oversized, "LOCAL_ASR_OUTPUT_OVERSIZED")


class SourceReviewTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def assertBlocked(self, fragment, callable_obj, *args, **kwargs):
        with self.assertRaises(asr.LocalAsrBlocked) as ctx:
            callable_obj(*args, **kwargs)
        self.assertIn(fragment, str(ctx.exception))

    def test_source_review_material_accepts_canonical_unsigned_material(self):
        project = _make_project(self.base / "ok")
        audio = project / "assets" / "voice" / "reviewed-input.wav"
        receipt = project / "receipts" / "reviewed-narration.json"
        material = asr.source_review_material(project, SCRIPT, ACCOUNT, audio=audio, receipt=receipt)
        self.assertEqual(material["scope"], asr.SCOPE)
        self.assertEqual(material["account_slug"], ACCOUNT)
        self.assertEqual(material["track_role"], "DUB_NARRATION")
        self.assertIsNone(material["language"])
        self.assertIsNone(material["source_type"])
        self.assertFalse(material["local_analysis"])
        self.assertFalse(material["work_use"])
        self.assertIsNone(material["reviewer"])
        self.assertIsNone(material["reviewed_at"])
        self.assertEqual(material["audio_sha256"], _sha_bytes(audio.read_bytes()))
        self.assertEqual(material["text_sha256"], text_digest(SCRIPT))
        self.assertEqual(material["timings_sha256"], digest(TIMINGS))

    def test_source_review_material_rejects_noncanonical_and_missing_receipt(self):
        project = _make_project(self.base / "case")
        audio = project / "assets" / "voice" / "reviewed-input.wav"
        receipt = project / "receipts" / "reviewed-narration.json"
        other_audio = project / "assets" / "voice" / "other.wav"
        other_audio.write_bytes(audio.read_bytes())
        self.assertBlocked("LOCAL_ASR_SOURCE_NOT_CANONICAL",
                           asr.source_review_material, project, SCRIPT, ACCOUNT,
                           audio=other_audio, receipt=receipt)
        other_receipt = project / "receipts" / "other.json"
        other_receipt.write_bytes(receipt.read_bytes())
        self.assertBlocked("LOCAL_ASR_SOURCE_NOT_CANONICAL",
                           asr.source_review_material, project, SCRIPT, ACCOUNT,
                           audio=audio, receipt=other_receipt)
        receipt.unlink()
        self.assertBlocked("LOCAL_ASR_PROJECT_INPUT_MISSING_OR_UNSAFE",
                           asr.source_review_material, project, SCRIPT, ACCOUNT,
                           audio=audio, receipt=receipt)

    def test_source_review_material_rejects_linked_asset_and_invalid_timings(self):
        project = _make_project(self.base / "linked")
        audio = project / "assets" / "voice" / "reviewed-input.wav"
        receipt = project / "receipts" / "reviewed-narration.json"
        with mock.patch.object(path_safety, "is_linklike",
                               side_effect=lambda path: Path(path).name == "reviewed-input.wav"):
            self.assertBlocked("LOCAL_ASR_PROJECT_INPUT_MISSING_OR_UNSAFE",
                               asr.source_review_material, project, SCRIPT, ACCOUNT,
                               audio=audio, receipt=receipt)

        overlap = [
            {"start": 0.0, "duration": 1.2, "line_id": "l1"},
            {"start": 1.0, "duration": 0.5, "line_id": "l2"},
        ]
        bad_project = _make_project(self.base / "bad-timings", timings=overlap)
        bad_audio = bad_project / "assets" / "voice" / "reviewed-input.wav"
        bad_receipt = bad_project / "receipts" / "reviewed-narration.json"
        self.assertBlocked("NARRATION_CUE_TIMELINE_INVALID",
                           asr.source_review_material, bad_project, SCRIPT, ACCOUNT,
                           audio=bad_audio, receipt=bad_receipt)

    def test_source_authority_accepts_valid_reviewed_bundle(self):
        project = _make_project(self.base / "ok")
        audio = project / "assets" / "voice" / "reviewed-input.wav"
        receipt_path = project / "receipts" / "reviewed-narration.json"
        authority = asr.source_authority(project, SCRIPT, ACCOUNT,
                                         source=audio, receipt=receipt_path)
        doc = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(authority["source_receipt_sha256"], _sha_bytes(receipt_path.read_bytes()))
        self.assertEqual(authority["audio_sha256"], _sha_bytes(audio.read_bytes()))
        self.assertEqual(authority["expected_sha256"], text_digest(SCRIPT))
        self.assertEqual(authority["timings_sha256"], digest(TIMINGS))
        self.assertEqual(authority["authorization_sha256"],
                         digest(doc["local_asr_authorization"]))
        self.assertEqual(authority["language"], "zh")
        self.assertEqual(authority["source_type"], "OWNER_ORIGINAL_NARRATION")
        self.assertIsNone(authority["rights_evidence_sha256"])
        self.assertAlmostEqual(authority["duration_s"], DURATION_S, places=3)

    def test_source_authority_rejects_noncanonical_paths_and_missing_receipt(self):
        project = _make_project(self.base / "case")
        audio = project / "assets" / "voice" / "reviewed-input.wav"
        receipt = project / "receipts" / "reviewed-narration.json"
        other_audio = project / "assets" / "voice" / "other.wav"
        other_audio.write_bytes(audio.read_bytes())
        self.assertBlocked("LOCAL_ASR_SOURCE_NOT_CANONICAL",
                           asr.source_authority, project, SCRIPT, ACCOUNT,
                           source=other_audio, receipt=receipt)
        other_receipt = project / "receipts" / "other.json"
        other_receipt.write_bytes(receipt.read_bytes())
        self.assertBlocked("LOCAL_ASR_SOURCE_RECEIPT_NOT_CANONICAL",
                           asr.source_authority, project, SCRIPT, ACCOUNT,
                           source=audio, receipt=other_receipt)
        receipt.unlink()
        self.assertBlocked("LOCAL_ASR_PROJECT_INPUT_MISSING_OR_UNSAFE",
                           asr.source_authority, project, SCRIPT, ACCOUNT)

    def test_source_authority_rejects_invalid_reviewer_date_and_approval(self):
        future = _iso(datetime.now(timezone.utc) + timedelta(days=1))
        invalid_approvals = [
            {"reviewer": ""},
            {"reviewer": "   "},
            {"reviewed_at": future},
            {"reviewed_at": "not-a-date"},
            {"reviewed_at": "2026-12-28T12:00:00"},
            {"local_analysis": False},
            {"work_use": False},
            {"scope": "OTHER_SCOPE"},
            {"language": "fr"},
            {"source_type": "UNKNOWN_SOURCE"},
            {"account_slug": "other-account"},
            {"rights_basis": ""},
        ]
        for index, overrides in enumerate(invalid_approvals):
            with self.subTest(case=sorted(overrides.items())[0]):
                project = _make_project(self.base / f"approval-{index}",
                                        approval_overrides=overrides)
                self.assertBlocked("LOCAL_ASR_SOURCE_RIGHTS_REQUIRED",
                                   asr.source_authority, project, SCRIPT, ACCOUNT)

        missing = _make_project(self.base / "missing-approval")
        receipt = missing / "receipts" / "reviewed-narration.json"
        doc = json.loads(receipt.read_text(encoding="utf-8"))
        doc.pop("local_asr_authorization")
        _write_json(receipt, doc)
        self.assertBlocked("LOCAL_ASR_SOURCE_RIGHTS_REQUIRED",
                           asr.source_authority, missing, SCRIPT, ACCOUNT)

    def test_source_authority_requires_external_narrator_rights_evidence(self):
        project = _make_project(self.base / "rights")
        receipt = project / "receipts" / "reviewed-narration.json"
        audio = project / "assets" / "voice" / "reviewed-input.wav"
        consent = project / "receipts" / "narrator-consent.txt"
        consent.write_text("synthetic narrator consent\n", encoding="utf-8")
        consent_sha = _sha_bytes(consent.read_bytes())

        bad = _reviewed_doc(audio, SCRIPT, TIMINGS, approval_overrides={
            "source_type": "AUTHORIZED_NARRATOR",
            "rights_evidence": "receipts/narrator-consent.txt",
            "rights_evidence_sha256": consent_sha,
        })
        _write_json(receipt, bad)
        self.assertBlocked("LOCAL_ASR_NARRATOR_RIGHTS_EVIDENCE_REQUIRED",
                           asr.source_authority, project, SCRIPT, ACCOUNT)

        changed = _reviewed_doc(audio, SCRIPT, TIMINGS, approval_overrides={
            "source_type": "AUTHORIZED_NARRATOR",
            "rights_evidence": "project://receipts/narrator-consent.txt",
            "rights_evidence_sha256": "0" * 64,
        })
        _write_json(receipt, changed)
        self.assertBlocked("LOCAL_ASR_NARRATOR_RIGHTS_EVIDENCE_CHANGED",
                           asr.source_authority, project, SCRIPT, ACCOUNT)

        good = _reviewed_doc(audio, SCRIPT, TIMINGS, approval_overrides={
            "source_type": "AUTHORIZED_NARRATOR",
            "rights_evidence": "project://receipts/narrator-consent.txt",
            "rights_evidence_sha256": consent_sha,
        })
        _write_json(receipt, good)
        authority = asr.source_authority(project, SCRIPT, ACCOUNT)
        self.assertEqual(authority["source_type"], "AUTHORIZED_NARRATOR")
        self.assertEqual(authority["rights_evidence_sha256"], consent_sha)

    def test_source_authority_rejects_mismatched_script_audio_and_timings(self):
        project = _make_project(self.base / "script")
        other_script = copy.deepcopy(SCRIPT)
        other_script["lines"][0]["narration"] = "改了文本"
        self.assertBlocked("LOCAL_ASR_SOURCE_AUTHORIZATION_STALE",
                           asr.source_authority, project, other_script, ACCOUNT)

        project = _make_project(self.base / "audio")
        (project / "assets" / "voice" / "reviewed-input.wav").write_bytes(
            _wav_bytes(DURATION_S, amplitude=4000))
        self.assertBlocked("LOCAL_ASR_SOURCE_AUTHORIZATION_STALE",
                           asr.source_authority, project, SCRIPT, ACCOUNT)

        overlap = [
            {"start": 0.0, "duration": 1.2, "line_id": "l1"},
            {"start": 1.0, "duration": 0.5, "line_id": "l2"},
        ]
        project = _make_project(self.base / "timings", timings=overlap)
        self.assertBlocked("NARRATION_CUE_TIMELINE_INVALID",
                           asr.source_authority, project, SCRIPT, ACCOUNT)


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def assertBlocked(self, fragment, callable_obj, *args, **kwargs):
        with self.assertRaises(asr.LocalAsrBlocked) as ctx:
            callable_obj(*args, **kwargs)
        self.assertIn(fragment, str(ctx.exception))

    def test_require_preflight_passes_with_valid_runtime_and_source(self):
        rt = _make_runtime(self.base / "ok")
        project = _make_project(self.base / "ok")
        audio = project / "assets" / "voice" / "reviewed-input.wav"
        receipt = project / "receipts" / "reviewed-narration.json"
        with _runtime_patches(rt):
            result = asr.require_preflight(project, rt.root, SCRIPT, ACCOUNT,
                                           "existing", audio, receipt)
        self.assertEqual(result["runtime"]["version"], asr.VERSION)
        self.assertEqual(result["runtime"]["model"], asr.MODEL_NAME)
        self.assertEqual(result["source"]["audio_sha256"], _sha_bytes(audio.read_bytes()))
        self.assertEqual(result["source"]["expected_sha256"], text_digest(SCRIPT))

    def test_require_preflight_blocks_wrong_provider_missing_inputs_and_bad_runtime(self):
        rt = _make_runtime(self.base / "ok")
        project = _make_project(self.base / "ok")
        audio = project / "assets" / "voice" / "reviewed-input.wav"
        receipt = project / "receipts" / "reviewed-narration.json"
        with _runtime_patches(rt):
            self.assertBlocked("ONLINE_ASR_BLOCKED",
                               asr.require_preflight, project, rt.root, SCRIPT, ACCOUNT,
                               "siliconflow", audio, receipt)
            self.assertBlocked("ONLINE_ASR_BLOCKED",
                               asr.require_preflight, project, rt.root, SCRIPT, ACCOUNT,
                               None, audio, receipt)
            self.assertBlocked("LOCAL_ASR_AUTHORIZED_EXISTING_NARRATION_REQUIRED",
                               asr.require_preflight, project, rt.root, SCRIPT, ACCOUNT,
                               "existing", None, receipt)
            self.assertBlocked("LOCAL_ASR_AUTHORIZED_EXISTING_NARRATION_REQUIRED",
                               asr.require_preflight, project, rt.root, SCRIPT, ACCOUNT,
                               "existing", audio, None)

        missing_root = self.base / "missing-runtime"
        missing_root.mkdir()
        self.assertBlocked("LOCAL_ASR_RUNTIME_REQUIRED",
                           asr.require_preflight, project, missing_root, SCRIPT, ACCOUNT,
                           "existing", audio, receipt)

        bad_source = _make_project(self.base / "bad-source",
                                   approval_overrides={"local_analysis": False})
        bad_audio = bad_source / "assets" / "voice" / "reviewed-input.wav"
        bad_receipt = bad_source / "receipts" / "reviewed-narration.json"
        with _runtime_patches(rt):
            self.assertBlocked("LOCAL_ASR_SOURCE_RIGHTS_REQUIRED",
                               asr.require_preflight, bad_source, rt.root, SCRIPT, ACCOUNT,
                               "existing", bad_audio, bad_receipt)


class _StubRunner:
    def __init__(self, runtime, *, normalized_wav: bytes, result_payload: dict,
                 version_stdout: str | None = None, convert_rc: int = 0):
        self.runtime = runtime
        self.normalized_wav = normalized_wav
        self.result_payload = result_payload
        self.version_stdout = version_stdout if version_stdout is not None else (
            f"whisper.cpp version: {asr.VERSION}\n")
        self.convert_rc = convert_rc
        self.calls: list[tuple[list[str], dict]] = []

    def __call__(self, cmd, **kwargs):
        self.calls.append((list(cmd), kwargs))
        executable = Path(cmd[0]).resolve()
        if executable == self.runtime.binary.resolve():
            if "--version" in cmd:
                return SimpleNamespace(returncode=0, stdout=self.version_stdout, stderr="")
            stem = Path(cmd[cmd.index("-of") + 1])
            stem.with_suffix(".json").write_text(
                json.dumps(self.result_payload, ensure_ascii=False), encoding="utf-8")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        if executable == self.runtime.ffmpeg.resolve():
            Path(cmd[-1]).write_bytes(self.normalized_wav)
            return SimpleNamespace(returncode=self.convert_rc, stdout="", stderr="")
        raise AssertionError(f"unexpected process command: {cmd!r}")


class TranscribeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def _setup(self, name: str):
        rt = _make_runtime(self.base / name)
        project = _make_project(self.base / name)
        return rt, project

    @staticmethod
    def _narration(project: Path, script: dict, timings: list[dict]) -> dict:
        narration_audio = project / "assets" / "voice" / "narration.wav"
        return {
            "voice_provider": "existing",
            "sha256": _sha_bytes(narration_audio.read_bytes()),
            "text_sha256": text_digest(script),
            "lines": copy.deepcopy(timings),
        }

    def _result_payload(self, rt, language="zh") -> dict:
        return {
            "params": {"translate": False, "language": language, "model": str(rt.model)},
            "result": {"language": language},
            "model": {"multilingual": True, "type": "small"},
            "transcription": [
                {"offsets": {"from": 0, "to": 900}, "text": "本地校验完成"},
            ],
        }

    def _runner(self, rt, **kwargs) -> _StubRunner:
        return _StubRunner(
            rt,
            normalized_wav=_wav_bytes(DURATION_S),
            result_payload=self._result_payload(rt),
            **kwargs,
        )

    def test_transcribe_with_stub_runner_marks_test_only_and_uses_no_network(self):
        rt, project = self._setup("ok")
        audio = project / "assets" / "voice" / "narration.wav"
        narration = self._narration(project, SCRIPT, TIMINGS)
        runner = self._runner(rt)
        with _runtime_patches(rt):
            result = asr.transcribe(
                project, rt.root, SCRIPT, ACCOUNT,
                narration_audio=audio, narration=narration, run=runner)
        self.assertEqual(result.text, "本地校验完成")
        self.assertEqual(result.model, asr.MODEL_NAME)
        self.assertEqual(result.segments, [
            {"start_ms": 0, "end_ms": 900, "text": "本地校验完成"},
        ])
        self.assertEqual(result.capabilities, {
            "text": True, "timestamps": True, "language": True,
            "phoneme_detection": False, "voice_quality": False,
        })
        self.assertEqual(result.evidence["execution"], "TEST_ONLY")
        self.assertFalse(result.evidence["network_called"])
        self.assertEqual(result.evidence["source"]["audio_sha256"], _sha_bytes(audio.read_bytes()))
        self.assertEqual(result.evidence["runtime"]["model"], asr.MODEL_NAME)
        self.assertAlmostEqual(result.evidence["duration_s"], DURATION_S, places=3)
        for key in ("normalized_sha256", "output_sha256", "transcript_sha256", "segments_sha256"):
            self.assertRegex(result.evidence[key], r"^[0-9a-f]{64}$")
        self.assertEqual(len(runner.calls), 3)
        self.assertEqual(runner.calls[0][0][1], "--version")
        self.assertFalse(result.evidence["network_called"])

    def test_transcribe_rejects_unreviewed_input_before_runner(self):
        rt, project = self._setup("unreviewed")
        receipt = project / "receipts" / "reviewed-narration.json"
        doc = json.loads(receipt.read_text(encoding="utf-8"))
        doc.pop("local_asr_authorization")
        _write_json(receipt, doc)
        audio = project / "assets" / "voice" / "narration.wav"
        narration = self._narration(project, SCRIPT, TIMINGS)
        runner = self._runner(rt)
        with _runtime_patches(rt):
            with self.assertRaises(asr.LocalAsrBlocked) as ctx:
                asr.transcribe(project, rt.root, SCRIPT, ACCOUNT,
                               narration_audio=audio, narration=narration, run=runner)
        self.assertIn("LOCAL_ASR_SOURCE_RIGHTS_REQUIRED", str(ctx.exception))
        self.assertEqual(runner.calls, [])

    def test_transcribe_rejects_bad_and_oversized_wav(self):
        rt, project = self._setup("bad-wav")
        (project / "assets" / "voice" / "reviewed-input.wav").write_bytes(b"not a wav file")
        audio = project / "assets" / "voice" / "narration.wav"
        narration = self._narration(project, SCRIPT, TIMINGS)
        runner = self._runner(rt)
        with _runtime_patches(rt):
            with self.assertRaises(asr.LocalAsrBlocked) as ctx:
                asr.transcribe(project, rt.root, SCRIPT, ACCOUNT,
                               narration_audio=audio, narration=narration, run=runner)
        self.assertIn("LOCAL_ASR_AUDIO_FORMAT_UNSUPPORTED", str(ctx.exception))
        self.assertEqual(runner.calls, [])

        rt, project = self._setup("oversized")
        audio = project / "assets" / "voice" / "narration.wav"
        narration = self._narration(project, SCRIPT, TIMINGS)
        runner = self._runner(rt)
        with _runtime_patches(rt), mock.patch.object(asr, "MAX_SECONDS", 1.0):
            with self.assertRaises(asr.LocalAsrBlocked) as ctx:
                asr.transcribe(project, rt.root, SCRIPT, ACCOUNT,
                               narration_audio=audio, narration=narration, run=runner)
        self.assertIn("LOCAL_ASR_AUDIO_FORMAT_UNSUPPORTED", str(ctx.exception))
        self.assertEqual(runner.calls, [])

    def test_transcribe_rejects_changed_narration_and_wrong_version(self):
        rt, project = self._setup("changed")
        audio = project / "assets" / "voice" / "narration.wav"
        narration = self._narration(project, SCRIPT, TIMINGS)
        narration["voice_provider"] = "siliconflow"
        runner = self._runner(rt)
        with _runtime_patches(rt):
            with self.assertRaises(asr.LocalAsrBlocked) as ctx:
                asr.transcribe(project, rt.root, SCRIPT, ACCOUNT,
                               narration_audio=audio, narration=narration, run=runner)
        self.assertIn("LOCAL_ASR_CURRENT_NARRATION_CHANGED", str(ctx.exception))
        self.assertEqual(runner.calls, [])

        good_narration = self._narration(project, SCRIPT, TIMINGS)
        bad_runner = self._runner(rt, version_stdout="whisper.cpp version: 0.0.0\n")
        with _runtime_patches(rt):
            with self.assertRaises(asr.LocalAsrBlocked) as ctx:
                asr.transcribe(project, rt.root, SCRIPT, ACCOUNT,
                               narration_audio=audio, narration=good_narration, run=bad_runner)
        self.assertIn("LOCAL_ASR_RUNTIME_VERSION_MISMATCH", str(ctx.exception))


class CurrentAuthorityTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def assertBlocked(self, fragment, callable_obj, *args, **kwargs):
        with self.assertRaises(asr.LocalAsrBlocked) as ctx:
            callable_obj(*args, **kwargs)
        self.assertIn(fragment, str(ctx.exception))

    def test_current_authority_accepts_valid_fully_bound_bundle(self):
        project, script, source, _, _ = _write_current_bundle(self.base / "ok")
        authority = asr.current_authority(project, script, ACCOUNT)
        receipt = json.loads(
            (project / "receipts" / "asr-backcheck.json").read_text(encoding="utf-8"))
        narration_path = project / "receipts" / "narration.json"
        self.assertEqual(authority["state"], "CURRENT")
        self.assertEqual(authority["status"], "NO_PROBLEM_DETECTED")
        self.assertEqual(authority["receipt_sha256"],
                         _sha_bytes((project / "receipts" / "asr-backcheck.json").read_bytes()))
        self.assertEqual(authority["narration_receipt_sha256"],
                         _sha_bytes(narration_path.read_bytes()))
        self.assertEqual(authority["source"], source)
        self.assertEqual(authority["runtime"], receipt["local_detector"]["runtime"])

    def test_current_authority_fails_closed_on_missing_or_invalid_receipts(self):
        project, script, _, _, _ = _write_current_bundle(self.base / "missing")
        (project / "receipts" / "asr-backcheck.json").unlink()
        self.assertBlocked("LOCAL_ASR_PROJECT_INPUT_MISSING_OR_UNSAFE",
                           asr.current_authority, project, script, ACCOUNT)

        project, script, _, _, _ = _write_current_bundle(self.base / "invalid-json")
        (project / "receipts" / "asr-backcheck.json").write_text("{broken", encoding="utf-8")
        self.assertBlocked("CURRENT_LOCAL_ASR_REQUIRED",
                           asr.current_authority, project, script, ACCOUNT)

        project, script, _, _, _ = _write_current_bundle(self.base / "invalid-narration")
        (project / "receipts" / "narration.json").write_text("{broken", encoding="utf-8")
        self.assertBlocked("CURRENT_LOCAL_ASR_REQUIRED",
                           asr.current_authority, project, script, ACCOUNT)

    def test_current_authority_fails_closed_on_tampered_receipt(self):
        cases = [
            ("production_ready", lambda receipt: receipt.update({"production_ready": True})),
            ("detector_execution", lambda receipt: receipt.update({"detector_execution": "TEST_ONLY"})),
            ("capabilities", lambda receipt: receipt["capabilities"].update({"voice_quality": True})),
            ("cue_findings", lambda receipt: receipt["cue_findings"].append(
                copy.deepcopy(receipt["cue_findings"][0]))),
            ("nested_execution", lambda receipt: receipt["local_detector"].update(
                {"execution": "EXTERNAL"})),
        ]
        for name, tamper in cases:
            with self.subTest(case=name):
                project, script, _, _, receipt = _write_current_bundle(self.base / f"tamper-{name}")
                tamper(receipt)
                _write_json(project / "receipts" / "asr-backcheck.json", receipt)
                self.assertBlocked("CURRENT_LOCAL_ASR_REQUIRED",
                                   asr.current_authority, project, script, ACCOUNT)

    def test_current_authority_fails_closed_when_stale_against_script(self):
        project, script, _, _, _ = _write_current_bundle(self.base / "stale-script")
        stale_script = copy.deepcopy(script)
        stale_script["lines"][1]["narration"] = "脚本改了"
        reviewed_path = project / "receipts" / "reviewed-narration.json"
        reviewed = json.loads(reviewed_path.read_text(encoding="utf-8"))
        new_text_sha = text_digest(stale_script)
        reviewed["text_sha256"] = new_text_sha
        reviewed["local_asr_authorization"]["text_sha256"] = new_text_sha
        _write_json(reviewed_path, reviewed)
        self.assertBlocked("CURRENT_LOCAL_ASR_REQUIRED",
                           asr.current_authority, project, stale_script, ACCOUNT)

    def test_current_authority_fails_closed_when_stale_against_audio_sha(self):
        project, script, source, _, _ = _write_current_bundle(self.base / "stale-audio")
        (project / "assets" / "voice" / "narration.wav").write_bytes(
            _wav_bytes(DURATION_S, amplitude=4000))
        self.assertBlocked("CURRENT_LOCAL_ASR_REQUIRED",
                           asr.current_authority, project, script, ACCOUNT)

        project, script, source, _, receipt = _write_current_bundle(self.base / "stale-sha-receipt")
        receipt["audio_sha256"] = "0" * 64
        _write_json(project / "receipts" / "asr-backcheck.json", receipt)
        self.assertBlocked("CURRENT_LOCAL_ASR_REQUIRED",
                           asr.current_authority, project, script, ACCOUNT)

        project, script, source, _, _ = _write_current_bundle(self.base / "stale-input")
        (project / "assets" / "voice" / "reviewed-input.wav").write_bytes(
            _wav_bytes(DURATION_S, amplitude=4000))
        self.assertBlocked("LOCAL_ASR_SOURCE_AUTHORIZATION_STALE",
                           asr.current_authority, project, script, ACCOUNT)


if __name__ == "__main__":
    unittest.main(verbosity=2)
