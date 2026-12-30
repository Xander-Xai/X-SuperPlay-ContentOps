#!/usr/bin/env python3
"""Offline tests for the standalone video rhythm evaluator.

Run standalone: ``python tests/test_video_eval.py``.

The pure aggregation, rubric, verdict and check-mapping tests are offline.
The one end-to-end real-fixture check uses the tracked
``projects/easel-review/final/final.mp4`` and is skipped cleanly when ffmpeg or
ffprobe is unavailable.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from contentops.media import video_eval as ve  # noqa: E402

RUBRIC_PATH = ROOT / "config" / "media" / "video-eval-rubric.json"
FIXTURE_VIDEO = ROOT / "projects" / "easel-review" / "final" / "final.mp4"


def _load_cli():
    spec = importlib.util.spec_from_file_location("video_eval_cli", ROOT / "scripts" / "video_eval.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _motion(ratio: float = 0.4, hold: float = 1.0, *, comparisons: int = 20) -> dict:
    active = int(round(ratio * comparisons))
    return {
        "available": True,
        "sample_fps": 5.0,
        "sample_width": 90,
        "sample_height": 160,
        "sampled_frames": comparisons + 1,
        "active_threshold_mad": 0.35,
        "big_cut_threshold_mad": 10.0,
        "comparisons": comparisons,
        "active_comparisons": active,
        "active_ratio": round(active / comparisons, 4),
        "mean_mad": 0.5,
        "max_mad": 2.0,
        "longest_static_hold_s": hold,
        "longest_static_hold_span_s": [1.0, 1.0 + hold],
        "big_cut_count": 0,
        "big_cuts": [],
    }


def _silence(durations=()) -> dict:
    silences = [
        {"start_s": float(index), "end_s": float(index) + float(duration), "duration_s": float(duration)}
        for index, duration in enumerate(durations)
    ]
    summary = ve.summarize_silences(silences)
    return {
        "present": True,
        "available": True,
        "noise_db": -40.0,
        "min_duration_s": 0.3,
        **summary,
        "silences": silences,
    }


def _metrics(
    *,
    duration: float = 50.0,
    has_audio: bool = True,
    hold: float = 1.0,
    ratio: float = 0.4,
    pauses=(),
    integrated: float = -14.0,
    true_peak: float = -1.0,
    fps: float = 30.0,
    width: int = 1080,
    height: int = 1920,
    pix_fmt: str = "yuv420p",
    color_range: str = "tv",
    color_space: str = "bt709",
    color_primaries: str = "bt709",
    color_transfer: str = "bt709",
) -> dict:
    media = {
        "has_video": True,
        "has_audio": has_audio,
        "container": "mp4",
        "duration_s": duration,
        "width": width,
        "height": height,
        "fps": fps,
        "frame_count": 900,
        "pix_fmt": pix_fmt,
        "color_range": color_range,
        "color_space": color_space,
        "color_primaries": color_primaries,
        "color_transfer": color_transfer,
        "video_codec": "h264",
        "audio_codec": "aac" if has_audio else None,
        "audio_sample_rate_hz": 48000 if has_audio else None,
        "audio_channels": 1 if has_audio else None,
        "full_decode": {"ok": True, "returncode": 0, "detail": ""},
    }
    audio = {
        "present": has_audio,
        "available": has_audio,
        "integrated_lufs": integrated if has_audio else None,
        "true_peak_dbtp": true_peak if has_audio else None,
        "loudness_range_lu": 2.5 if has_audio else None,
    }
    if has_audio:
        silence = _silence(pauses)
    else:
        silence = {
            "present": False,
            "available": False,
            "noise_db": -40.0,
            "min_duration_s": 0.3,
            "count": 0,
            "longest_s": None,
            "total_s": 0.0,
            "shortest_s": None,
            "duration_spread_s": None,
            "uniform_mechanical_pauses": False,
            "silences": [],
        }
    return {
        "media": media,
        "audio": audio,
        "silence": silence,
        "motion": _motion(ratio=ratio, hold=hold),
    }


def _by_id(checks):
    return {row["id"]: row for row in checks}


class RubricTests(unittest.TestCase):
    def test_default_rubric_loads_with_source_and_status_labels(self):
        rubric = ve.load_rubric()
        self.assertEqual(rubric["schema"], ve.RUBRIC_SCHEMA)
        self.assertEqual(rubric["analysis"]["sample_fps"]["value"], 5.0)
        self.assertEqual(rubric["analysis"]["sample_width"]["value"], 90)
        self.assertEqual(rubric["analysis"]["active_frame_mad"]["value"], 0.35)
        # 0.35 comes from the benchmark reporting convention, not account DNA;
        # it is recorded as a suggested threshold.
        self.assertEqual(rubric["analysis"]["active_frame_mad"]["status"], "suggested")
        self.assertEqual(rubric["analysis"]["silence_noise_db"]["value"], -40.0)
        self.assertEqual(rubric["analysis"]["silence_min_duration_s"]["value"], 0.3)

        for section in ("analysis", "thresholds"):
            for key, entry in rubric[section].items():
                self.assertIn(entry["source"], ve.SOURCE_LABELS, f"{section}.{key}")
                self.assertIn(entry["status"], ve.THRESHOLD_STATUSES, f"{section}.{key}")

        thresholds = rubric["thresholds"]
        self.assertEqual(thresholds["duration_range_s"]["source"], "dna")
        self.assertEqual(thresholds["static_hold_limit_s"]["source"], "dna")
        self.assertEqual(thresholds["active_frame_ratio_min"]["status"], "suggested")
        self.assertEqual(thresholds["uniform_pause_rule"]["status"], "suggested")
        self.assertEqual(thresholds["uniform_pause_rule"]["min_count"], 3)
        self.assertEqual(thresholds["uniform_pause_rule"]["max_duration_spread_s"], 0.15)
        self.assertEqual(thresholds["loudness_advisory"]["status"], "suggested")
        self.assertEqual(thresholds["static_hold_limit_s"]["fallback"]["status"], "suggested")
        for key, entry in thresholds.items():
            if entry["status"] == "suggested":
                self.assertEqual(entry["severity"], "advisory", key)

    def test_rubric_validation_rejects_invalid_values(self):
        base = ve.load_rubric()
        mutations = [
            lambda d: d.update(schema="wrong"),
            lambda d: d["analysis"].pop("sample_fps"),
            lambda d: d["analysis"]["sample_fps"].update(value=0),
            lambda d: d["analysis"]["sample_width"].update(value=4),
            lambda d: d["analysis"]["active_frame_mad"].update(value=-0.1),
            lambda d: d["analysis"]["active_frame_mad"].update(source="invented"),
            lambda d: d["analysis"]["active_frame_mad"].update(status="unknown"),
            lambda d: d["thresholds"].pop("uniform_pause_rule"),
            lambda d: d["thresholds"]["active_frame_ratio_min"].update(value=1.5),
            lambda d: d["thresholds"]["uniform_pause_rule"].update(min_count=1),
            lambda d: d["thresholds"]["uniform_pause_rule"].update(max_duration_spread_s=-0.1),
            lambda d: d["thresholds"]["duration_range_s"].update(fallback={"value": 1}),
            lambda d: d["thresholds"]["fps_target"].update(account_key=""),
        ]
        for index, mutate in enumerate(mutations):
            candidate = json.loads(json.dumps(base))
            mutate(candidate)
            with self.subTest(index=index):
                with self.assertRaises(ve.VideoEvalError):
                    ve.validate_rubric(candidate)

    def test_missing_rubric_path_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ve.VideoEvalError):
                ve.load_rubric(Path(tmp) / "absent.json")


class MotionAggregationTests(unittest.TestCase):
    def test_mad_series_produces_active_ratio_static_hold_and_big_cuts(self):
        # 10 comparisons at 5 fps: values >= 0.35 are active; values >= 10 are big cuts.
        series = [0.1, 0.35, 0.34, 10.0, 0.0, 0.0, 0.0, 0.2, 5.0, 12.0]
        summary = ve.summarize_motion(
            series,
            sample_fps=5.0,
            active_threshold_mad=0.35,
            big_cut_threshold_mad=10.0,
        )
        self.assertEqual(summary["comparisons"], 10)
        self.assertEqual(summary["active_comparisons"], 4)
        self.assertEqual(summary["active_ratio"], 0.4)
        self.assertEqual(summary["max_mad"], 12.0)
        self.assertAlmostEqual(summary["mean_mad"], round(sum(series) / len(series), 4))
        # Inactive indices 4,5,6,7 (0.0, 0.0, 0.0, 0.2) are four consecutive
        # comparisons -> 0.8 s spanning sampled frames 4..8.
        self.assertEqual(summary["longest_static_hold_s"], 0.8)
        self.assertEqual(summary["longest_static_hold_span_s"], [0.8, 1.6])
        self.assertEqual(summary["big_cut_count"], 2)
        self.assertEqual(summary["big_cuts"], [
            {"time_s": 0.8, "mad": 10.0},
            {"time_s": 2.0, "mad": 12.0},
        ])

    def test_threshold_boundaries_and_empty_series(self):
        summary = ve.summarize_motion(
            [0.35, 0.349999],
            sample_fps=5.0,
            active_threshold_mad=0.35,
            big_cut_threshold_mad=10.0,
        )
        self.assertEqual(summary["active_comparisons"], 1)
        self.assertEqual(summary["active_ratio"], 0.5)
        self.assertEqual(summary["longest_static_hold_s"], 0.2)
        self.assertEqual(summary["longest_static_hold_span_s"], [0.2, 0.4])
        self.assertEqual(summary["big_cut_count"], 0)

        cuts = ve.summarize_motion(
            [10.0, 9.9999],
            sample_fps=5.0,
            active_threshold_mad=0.35,
            big_cut_threshold_mad=10.0,
        )
        self.assertEqual(cuts["big_cut_count"], 1)
        self.assertEqual(cuts["big_cuts"][0]["time_s"], 0.2)

        empty = ve.summarize_motion(
            [],
            sample_fps=5.0,
            active_threshold_mad=0.35,
            big_cut_threshold_mad=10.0,
        )
        self.assertEqual(empty["comparisons"], 0)
        self.assertIsNone(empty["active_ratio"])
        self.assertIsNone(empty["mean_mad"])
        self.assertIsNone(empty["longest_static_hold_s"])
        self.assertEqual(empty["big_cut_count"], 0)

        active = ve.summarize_motion(
            [1.0, 2.0, 3.0],
            sample_fps=5.0,
            active_threshold_mad=0.35,
            big_cut_threshold_mad=10.0,
        )
        self.assertEqual(active["longest_static_hold_s"], 0.0)
        self.assertIsNone(active["longest_static_hold_span_s"])
        self.assertEqual(active["active_ratio"], 1.0)

        with self.assertRaises(ve.VideoEvalError):
            ve.summarize_motion([0.1], sample_fps=0, active_threshold_mad=0.35, big_cut_threshold_mad=10.0)
        with self.assertRaises(ve.VideoEvalError):
            ve.summarize_motion([-1.0], sample_fps=5.0, active_threshold_mad=0.35, big_cut_threshold_mad=10.0)


class SilenceAggregationTests(unittest.TestCase):
    def test_parse_silencedetect_pairs_and_open_trailing_silence(self):
        text = (
            "[Parsed_silencedetect_0 @ 0x1] silence_start: 1.0\n"
            "[Parsed_silencedetect_0 @ 0x1] silence_end: 1.5 | silence_duration: 0.5\n"
            "[Parsed_silencedetect_0 @ 0x1] silence_start: 3.0\n"
        )
        rows = ve.parse_silencedetect(text, duration_s=4.0)
        self.assertEqual(rows, [
            {"start_s": 1.0, "end_s": 1.5, "duration_s": 0.5},
            {"start_s": 3.0, "end_s": 4.0, "duration_s": 1.0},
        ])

    def test_uniform_mechanical_pause_flag(self):
        uniform = ve.summarize_silences([
            {"duration_s": 0.62},
            {"duration_s": 0.66},
            {"duration_s": 0.67},
        ])
        self.assertEqual(uniform["count"], 3)
        self.assertEqual(uniform["longest_s"], 0.67)
        self.assertEqual(uniform["shortest_s"], 0.62)
        self.assertEqual(uniform["duration_spread_s"], 0.05)
        self.assertTrue(uniform["uniform_mechanical_pauses"])
        self.assertAlmostEqual(uniform["total_s"], 1.95)

        two = ve.summarize_silences([0.6, 0.6])
        self.assertFalse(two["uniform_mechanical_pauses"])

        varied = ve.summarize_silences([0.62, 0.66, 0.78])
        self.assertFalse(varied["uniform_mechanical_pauses"])

        boundary = ve.summarize_silences([0.50, 0.55, 0.65])
        self.assertEqual(boundary["duration_spread_s"], 0.15)
        self.assertTrue(boundary["uniform_mechanical_pauses"])

        plain = ve.summarize_silences([0.62, 0.66, 0.67])
        self.assertTrue(plain["uniform_mechanical_pauses"])

        empty = ve.summarize_silences([])
        self.assertEqual(empty["count"], 0)
        self.assertEqual(empty["longest_s"], 0.0)
        self.assertFalse(empty["uniform_mechanical_pauses"])


class VerdictMappingTests(unittest.TestCase):
    @staticmethod
    def _row(result, severity="hard"):
        return {"result": result, "severity": severity}

    def test_aggregate_verdict_mapping(self):
        self.assertEqual(ve.aggregate_verdict([]), "NOT_RUN")
        self.assertEqual(ve.aggregate_verdict([self._row("NOT_RUN"), self._row("NOT_RUN")]), "NOT_RUN")
        self.assertEqual(
            ve.aggregate_verdict([self._row("PASS"), self._row("PASS", "advisory")]),
            "PASS",
        )
        self.assertEqual(
            ve.aggregate_verdict([self._row("PASS"), self._row("PARTIAL", "advisory")]),
            "PARTIAL",
        )
        self.assertEqual(
            ve.aggregate_verdict([self._row("PASS"), self._row("NOT_RUN", "hard")]),
            "PARTIAL",
        )
        self.assertEqual(
            ve.aggregate_verdict([self._row("PASS"), self._row("FAIL", "hard")]),
            "FAIL",
        )
        self.assertEqual(
            ve.aggregate_verdict([self._row("PARTIAL", "advisory"), self._row("FAIL", "hard")]),
            "FAIL",
        )

    def test_exit_codes(self):
        self.assertEqual(ve.exit_code_for({"verdict": "PASS"}), 0)
        self.assertEqual(ve.exit_code_for({"verdict": "PARTIAL"}), 0)
        self.assertEqual(ve.exit_code_for({"verdict": "FAIL"}), 1)
        self.assertEqual(
            ve.exit_code_for({"verdict": "NOT_RUN", "reason": "MISSING_MEDIA_TOOLS"}),
            2,
        )


class CheckMappingTests(unittest.TestCase):
    def setUp(self):
        self.rubric = ve.load_rubric()
        self.account = ve.resolve_account("1024")

    def test_account_aliases_and_dna_values(self):
        self.assertEqual(self.account["slug"], "x-superplay-1024")
        self.assertEqual(
            ve.resolve_account("future-intelligence")["slug"],
            "x-superplay-future-intelligence",
        )
        self.assertEqual(
            ve.resolve_account("x-superplay-future-intelligence")["slug"],
            "x-superplay-future-intelligence",
        )
        with self.assertRaises(ve.VideoEvalError):
            ve.resolve_account("no-such-account")
        with self.assertRaises(ve.VideoEvalError):
            ve.resolve_account("../escape")

    def test_account_dna_duration_and_static_hold_thresholds(self):
        checks = _by_id(ve.build_checks(_metrics(), self.rubric, account=self.account))
        self.assertEqual(checks["duration_range"]["result"], "PASS")
        self.assertEqual(checks["duration_range"]["threshold"], {"min_s": 45.0, "max_s": 60.0})
        self.assertEqual(checks["duration_range"]["source"], "dna")
        self.assertEqual(checks["duration_range"]["threshold_status"], "active")
        self.assertEqual(checks["static_hold_limit"]["result"], "PASS")
        self.assertEqual(checks["static_hold_limit"]["severity"], "hard")
        self.assertEqual(checks["static_hold_limit"]["source"], "dna")
        self.assertEqual(checks["fps_target"]["result"], "PASS")
        self.assertEqual(checks["canvas_target"]["result"], "PASS")
        self.assertEqual(ve.aggregate_verdict(list(checks.values())), "PASS")

        out_of_range = _by_id(ve.build_checks(_metrics(duration=40.0), self.rubric, account=self.account))
        self.assertEqual(out_of_range["duration_range"]["result"], "FAIL")
        self.assertEqual(out_of_range["duration_range"]["severity"], "hard")
        self.assertEqual(ve.aggregate_verdict(list(out_of_range.values())), "FAIL")

        too_static = _by_id(ve.build_checks(_metrics(hold=11.0), self.rubric, account=self.account))
        self.assertEqual(too_static["static_hold_limit"]["result"], "FAIL")
        self.assertEqual(too_static["static_hold_limit"]["severity"], "hard")
        self.assertEqual(ve.aggregate_verdict(list(too_static.values())), "FAIL")

    def test_suggested_checks_are_advisory_and_cannot_hard_fail(self):
        checks = _by_id(ve.build_checks(_metrics(ratio=0.1), self.rubric, account=self.account))
        self.assertEqual(checks["active_frame_ratio"]["result"], "PARTIAL")
        self.assertEqual(checks["active_frame_ratio"]["severity"], "advisory")
        self.assertEqual(checks["active_frame_ratio"]["source"], "suggested")
        self.assertEqual(checks["active_frame_ratio"]["threshold_status"], "suggested")
        self.assertEqual(ve.aggregate_verdict(list(checks.values())), "PARTIAL")

        pause_checks = _by_id(ve.build_checks(
            _metrics(pauses=[0.62, 0.66, 0.67]),
            self.rubric,
            account=self.account,
        ))
        self.assertEqual(pause_checks["uniform_mechanical_pauses"]["result"], "PARTIAL")
        self.assertEqual(pause_checks["uniform_mechanical_pauses"]["severity"], "advisory")
        self.assertEqual(pause_checks["uniform_mechanical_pauses"]["source"], "suggested")
        self.assertEqual(pause_checks["uniform_mechanical_pauses"]["threshold_status"], "suggested")
        self.assertTrue(
            pause_checks["uniform_mechanical_pauses"]["measured"]["uniform_mechanical_pauses"]
        )

        loud_checks = _by_id(ve.build_checks(
            _metrics(integrated=-23.0),
            self.rubric,
            account=self.account,
        ))
        self.assertEqual(loud_checks["loudness_advisory"]["result"], "PARTIAL")
        self.assertEqual(loud_checks["loudness_advisory"]["severity"], "advisory")
        self.assertEqual(loud_checks["loudness_advisory"]["source"], "benchmark")
        self.assertEqual(loud_checks["loudness_advisory"]["threshold_status"], "suggested")

    def test_without_account_dna_checks_are_not_run_and_hold_fallback_is_suggested(self):
        checks = _by_id(ve.build_checks(_metrics(hold=3.0), self.rubric))
        self.assertEqual(checks["duration_range"]["result"], "NOT_RUN")
        self.assertEqual(checks["fps_target"]["result"], "NOT_RUN")
        self.assertEqual(checks["canvas_target"]["result"], "NOT_RUN")
        self.assertEqual(checks["static_hold_limit"]["result"], "PARTIAL")
        self.assertEqual(checks["static_hold_limit"]["severity"], "advisory")
        self.assertEqual(checks["static_hold_limit"]["source"], "suggested")
        self.assertEqual(checks["static_hold_limit"]["threshold_status"], "suggested")
        self.assertEqual(checks["static_hold_limit"]["threshold"]["max_s"], 2.5)

    def test_missing_audio_fails_audio_presence_and_skips_audio_checks(self):
        checks = _by_id(ve.build_checks(_metrics(has_audio=False), self.rubric, account=self.account))
        self.assertEqual(checks["audio_present"]["result"], "FAIL")
        self.assertEqual(checks["audio_present"]["severity"], "hard")
        self.assertEqual(checks["uniform_mechanical_pauses"]["result"], "NOT_RUN")
        self.assertEqual(checks["audio_loudness"]["result"], "NOT_RUN")
        self.assertEqual(checks["loudness_advisory"]["result"], "NOT_RUN")
        self.assertEqual(ve.aggregate_verdict(list(checks.values())), "FAIL")

    def test_color_metadata_mirrors_qc_classification(self):
        complete = _by_id(ve.build_checks(_metrics(), self.rubric, account=self.account))
        self.assertEqual(complete["color_metadata"]["result"], "PASS")
        self.assertEqual(complete["color_metadata"]["measured"]["code"], "BT709_LIMITED_COMPLETE")

        incomplete = _by_id(ve.build_checks(
            _metrics(color_primaries=None, color_transfer=None),
            self.rubric,
            account=self.account,
        ))
        self.assertEqual(incomplete["color_metadata"]["result"], "PASS")
        self.assertEqual(incomplete["color_metadata"]["measured"]["code"], "BT709_METADATA_INCOMPLETE")

        full_range = _by_id(ve.build_checks(
            _metrics(pix_fmt="yuvj420p", color_range="pc"),
            self.rubric,
            account=self.account,
        ))
        self.assertEqual(full_range["color_metadata"]["result"], "PARTIAL")
        self.assertEqual(full_range["color_metadata"]["measured"]["code"], "FULL_RANGE_OR_YUVJ")


class ToolAndProbeTests(unittest.TestCase):
    def test_missing_media_tools_return_not_run_exit_two_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "placeholder.mp4"
            video.write_bytes(b"not actually decoded")
            with mock.patch.object(ve, "tools_available", return_value={"ffmpeg": False, "ffprobe": False}):
                result = ve.evaluate_video(video)
        self.assertEqual(result["verdict"], "NOT_RUN")
        self.assertEqual(result["reason"], "MISSING_MEDIA_TOOLS")
        self.assertIsNone(result["metrics"])
        self.assertEqual(result["checks"][0]["result"], "NOT_RUN")
        self.assertEqual(ve.exit_code_for(result), 2)

    def test_probe_failure_is_a_hard_fail_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "corrupt.mp4"
            video.write_bytes(b"not a media file")
            with mock.patch.object(ve, "tools_available", return_value={"ffmpeg": True, "ffprobe": True}), \
                 mock.patch.object(ve, "_probe", side_effect=RuntimeError("ffprobe could not read file")):
                result = ve.evaluate_video(video)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertEqual(result["reason"], "MEDIA_PROBE_FAILED")
        self.assertEqual(ve.exit_code_for(result), 1)


class CliTests(unittest.TestCase):
    def test_cli_writes_json_and_returns_verdict_exit_codes(self):
        cli = _load_cli()
        sample = {
            "schema": ve.SCHEMA,
            "verdict": "PARTIAL",
            "account": None,
            "rubric": {"schema": ve.RUBRIC_SCHEMA, "version": "1.0.0", "source": "config/media/video-eval-rubric.json"},
            "input": {"name": "sample.mp4", "sha256": "abc123", "bytes": 10},
            "production_ready": False,
            "publish_authorized": False,
            "metrics": None,
            "checks": [],
        }
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "sample.mp4"
            video.write_bytes(b"placeholder")
            out = Path(tmp) / "eval.json"
            stdout = io.StringIO()
            with mock.patch.object(ve, "evaluate_video", return_value=sample):
                with contextlib.redirect_stdout(stdout):
                    code = cli.main([str(video), "--json", "--out", str(out)])
            self.assertEqual(code, 0)
            printed = json.loads(stdout.getvalue())
            self.assertEqual(printed["verdict"], "PARTIAL")
            self.assertTrue(out.is_file())
            written = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(written["schema"], ve.SCHEMA)

            for verdict, reason, expected_code in (
                ("FAIL", None, 1),
                ("NOT_RUN", "MISSING_MEDIA_TOOLS", 2),
            ):
                payload = dict(sample, verdict=verdict)
                if reason:
                    payload["reason"] = reason
                stdout = io.StringIO()
                with mock.patch.object(ve, "evaluate_video", return_value=payload):
                    with contextlib.redirect_stdout(stdout):
                        code = cli.main([str(video), "--json"])
                self.assertEqual(code, expected_code)

            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                code = cli.main([str(Path(tmp) / "missing.mp4")])
            self.assertEqual(code, 2)
            self.assertIn("video not found", stderr.getvalue())


class RealFixtureTests(unittest.TestCase):
    def test_tracked_fixture_end_to_end(self):
        if not FIXTURE_VIDEO.is_file():
            self.skipTest("tracked fixture video is absent")
        if not all(ve.tools_available().values()):
            self.skipTest("ffmpeg and ffprobe are required for the real-fixture run")

        result = ve.evaluate_video(FIXTURE_VIDEO)
        self.assertEqual(result["schema"], ve.SCHEMA)
        self.assertIn(result["verdict"], ("PASS", "PARTIAL", "FAIL"))
        self.assertNotEqual(result["verdict"], "NOT_RUN")
        self.assertFalse(result["production_ready"])
        self.assertFalse(result["publish_authorized"])
        self.assertFalse(result["metrics"]["media"]["has_audio"] is False)

        media = result["metrics"]["media"]
        self.assertEqual(media["width"], 1080)
        self.assertEqual(media["height"], 1920)
        self.assertGreater(media["duration_s"], 39.0)
        self.assertGreater(media["frame_count"], 0)
        self.assertTrue(media["full_decode"]["ok"])
        self.assertEqual(media["video_codec"], "h264")

        audio = result["metrics"]["audio"]
        self.assertTrue(audio["present"])
        self.assertIsNotNone(audio["integrated_lufs"])
        self.assertIsNotNone(audio["true_peak_dbtp"])

        silence = result["metrics"]["silence"]
        self.assertTrue(silence["available"])
        self.assertEqual(silence["count"], len(silence["silences"]))
        self.assertGreaterEqual(silence["count"], 1)
        self.assertGreater(silence["longest_s"], 0.0)

        motion = result["metrics"]["motion"]
        self.assertTrue(motion["available"])
        self.assertGreater(motion["comparisons"], 50)
        self.assertIsNotNone(motion["active_ratio"])
        self.assertGreaterEqual(motion["longest_static_hold_s"], 0.0)
        self.assertGreaterEqual(motion["big_cut_count"], 0)

        ids = {row["id"] for row in result["checks"]}
        self.assertTrue({
            "full_decode",
            "audio_present",
            "duration_range",
            "static_hold_limit",
            "active_frame_ratio",
            "uniform_mechanical_pauses",
            "audio_loudness",
            "loudness_advisory",
            "color_metadata",
            "fps_target",
            "canvas_target",
        }.issubset(ids))
        # Without --account the fixture decodes and carries audio; any remaining
        # warnings are advisory/partial, not hard failures.
        self.assertIn(result["verdict"], ("PASS", "PARTIAL"))
        self.assertEqual(ve.exit_code_for(result), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
