#!/usr/bin/env python3
"""Founder-adopted E10 rhythm checks wired into the main QC report.

Run standalone: ``python tests/test_qc_rhythm_checks.py``.

Offline unit tests patch the ``video_eval`` measurement helpers; one optional
smoke test builds a tiny synthetic clip with local ffmpeg and skips cleanly
when ffmpeg/ffprobe are absent.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path
from unittest import mock

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

import qc_video  # noqa: E402
from contentops.media import video_eval as ve  # noqa: E402

TESTS = []
RHYTHM_IDS = (
    "rhythm_active_frame_ratio",
    "rhythm_static_hold",
    "rhythm_pause_uniformity",
    "rhythm_total_silence",
)
VIDEO_META = {"index": 0, "width": 1080, "height": 1920}


def test(fn):
    TESTS.append(fn)
    return fn


def _by_id(checks):
    return {row["id"]: row for row in checks}


def _motion(ratio: float = 0.8, hold: float = 1.0, comparisons: int = 20) -> dict:
    return {
        "available": True,
        "sample_fps": 5.0,
        "sample_width": 90,
        "sample_height": 160,
        "sampled_frames": comparisons + 1,
        "active_threshold_mad": 0.35,
        "big_cut_threshold_mad": 10.0,
        "comparisons": comparisons,
        "active_comparisons": int(round(ratio * comparisons)),
        "active_ratio": ratio,
        "mean_mad": 0.5,
        "max_mad": 2.0,
        "longest_static_hold_s": hold,
        "longest_static_hold_span_s": [1.0, 1.0 + hold],
        "big_cut_count": 0,
        "big_cuts": [],
    }


def _silence(durations=()) -> dict:
    silences = [
        {"start_s": float(index), "end_s": float(index) + float(d), "duration_s": float(d)}
        for index, d in enumerate(durations)
    ]
    return {
        "available": True,
        "noise_db": -40.0,
        "min_duration_s": 0.30,
        **ve.summarize_silences(silences),
        "silences": silences,
    }


def _run_checks(project: Path, *, duration: float = 40.0, has_audio: bool = True,
                motion: dict | None = None, silence: dict | None = None) -> list[dict]:
    motion = motion if motion is not None else _motion()
    silence = silence if silence is not None else _silence()
    with mock.patch.object(ve, "tools_available",
                           return_value={"ffmpeg": True, "ffprobe": True}), \
            mock.patch.object(ve, "measure_motion", return_value=motion) as measure_motion, \
            mock.patch.object(ve, "measure_silences", return_value=silence):
        checks = qc_video.rhythm_checks(
            project / "final" / "easel.mp4", project, duration, VIDEO_META, has_audio)
    if not has_audio:
        measure_motion.assert_called_once()
    return checks


@test
def test_rubric_carries_founder_adopted_thresholds():
    rubric = ve.load_rubric()
    assert "founder_adopted" in ve.SOURCE_LABELS
    thresholds = rubric["thresholds"]
    for key in RHYTHM_IDS:
        entry = thresholds[key]
        assert entry["source"] == "founder_adopted", key
        assert entry["status"] == "active", key
        assert isinstance(entry["enforced"], bool), key
        assert entry["adopted_on"] == "2026-12-30", key
    assert thresholds["rhythm_active_frame_ratio"]["value"] == 0.50
    # The 3 s / 2 fps qc fixture measures 0.357, so this check reports WARN.
    assert thresholds["rhythm_active_frame_ratio"]["enforced"] is False
    assert thresholds["rhythm_static_hold"]["account_key"] == "retention.max_static_hold_s"
    assert thresholds["rhythm_static_hold"]["enforced"] is True
    assert thresholds["rhythm_pause_uniformity"]["min_count"] == 3
    assert thresholds["rhythm_pause_uniformity"]["max_duration_spread_s"] == 0.15
    assert thresholds["rhythm_pause_uniformity"]["enforced"] is True
    assert thresholds["rhythm_total_silence"]["value"] == 0.15
    assert thresholds["rhythm_total_silence"]["enforced"] is True
    analysis = rubric["analysis"]
    assert analysis["sample_fps"]["value"] == 5.0
    assert analysis["sample_width"]["value"] == 90
    assert analysis["active_frame_mad"]["value"] == 0.35
    assert analysis["big_cut_mad"]["value"] == 10.0
    assert analysis["silence_noise_db"]["value"] == -40.0
    assert analysis["silence_min_duration_s"]["value"] == 0.3

    _, configured = qc_video._rhythm_config()
    assert set(configured) == set(RHYTHM_IDS)
    assert configured["rhythm_active_frame_ratio"]["enforced"] is False
    assert configured["rhythm_total_silence"]["enforced"] is True


@test
def test_missing_media_tools_report_not_run_without_failing():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        with mock.patch.object(ve, "tools_available",
                               return_value={"ffmpeg": False, "ffprobe": True}), \
                mock.patch.object(ve, "measure_motion",
                                  side_effect=AssertionError("must not measure")), \
                mock.patch.object(ve, "measure_silences",
                                  side_effect=AssertionError("must not measure")):
            checks = qc_video.rhythm_checks(
                project / "x.mp4", project, 40.0, VIDEO_META, True)
        assert [row["id"] for row in checks] == list(RHYTHM_IDS)
        for row in checks:
            assert row["state"] == "NOT_RUN", row
            assert row["severity"] == "INFO", row
            assert row["ok"] is False, row
            assert "missing media tools" in row["reason"], row


@test
def test_passing_metrics_map_to_pass_with_account_dna_limit():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "project.yaml").write_text(
            "account_slug: x-superplay-1024\n", encoding="utf-8")
        checks = _by_id(_run_checks(
            project,
            motion=_motion(ratio=0.75, hold=2.0),
            silence=_silence([0.5, 1.2, 0.4]),
        ))
        active = checks["rhythm_active_frame_ratio"]
        assert active["ok"] is True and active["severity"] == "PASS", active
        assert active["value"] == 0.75 and active["min"] == 0.50, active
        assert active["source"] == "founder_adopted", active
        hold = checks["rhythm_static_hold"]
        assert hold["ok"] is True and hold["severity"] == "PASS", hold
        assert hold["value"] == 2.0 and hold["max"] == 2.5, hold
        assert hold["account"] == "x-superplay-1024", hold
        pause = checks["rhythm_pause_uniformity"]
        assert pause["ok"] is True and pause["severity"] == "PASS", pause
        assert pause["uniform_mechanical_pauses"] is False, pause
        silence = checks["rhythm_total_silence"]
        assert silence["ok"] is True and silence["severity"] == "PASS", silence
        assert silence["value"] == round(2.1 / 40.0, 4), silence
        assert silence["duration_s"] == 40.0, silence


@test
def test_violations_respect_enforced_flag_and_contribute_to_overall():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "project.yaml").write_text(
            "account_slug: 1024\n", encoding="utf-8")
        checks = _run_checks(
            project,
            duration=10.0,
            motion=_motion(ratio=0.30, hold=12.0),
            silence=_silence([0.62, 0.66, 0.67]),
        )
        by_id = _by_id(checks)
        active = by_id["rhythm_active_frame_ratio"]
        # Founder threshold is 0.50 and this is 0.30, but enforced=false in the
        # rubric after the qc fixture conflict: WARN, not FAIL.
        assert active["ok"] is False, active
        assert active["severity"] == "WARN", active
        assert active["enforced"] is False, active
        hold = by_id["rhythm_static_hold"]
        assert hold["ok"] is False and hold["severity"] == "FAIL", hold
        assert hold["max"] == 2.5 and hold["value"] == 12.0, hold
        pause = by_id["rhythm_pause_uniformity"]
        assert pause["ok"] is False and pause["severity"] == "FAIL", pause
        assert pause["uniform_mechanical_pauses"] is True, pause
        assert pause["pause_count"] == 3 and pause["duration_spread_s"] == 0.05, pause
        silence = by_id["rhythm_total_silence"]
        assert silence["ok"] is False and silence["severity"] == "FAIL", silence
        assert silence["value"] == round(1.95 / 10.0, 4), silence
        assert silence["max"] == 0.15, silence

        video = project / "final" / "easel.mp4"
        video.parent.mkdir(parents=True)
        video.write_bytes(b"receipt fixture")
        emitted = qc_video._emit(
            project,
            [{"id": "_video", "ok": True, "severity": "INFO", "path": str(video)}, *checks],
            graded_video_sha256="0" * 64,
        )
        assert emitted["overall"] == "FAIL", emitted["overall"]

        # Same violations with only the non-enforced check failing stay WARN.
        warn_checks = qc_video._emit(
            project,
            [{"id": "_video", "ok": True, "severity": "INFO", "path": str(video)},
             active],
            graded_video_sha256="0" * 64,
        )
        assert warn_checks["overall"] == "WARN", warn_checks["overall"]


@test
def test_static_hold_requires_account_dna_and_total_silence_uses_duration():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        checks = _by_id(_run_checks(
            project,
            duration=40.0,
            motion=_motion(hold=50.0),
            silence=_silence([3.0, 3.0]),
        ))
        hold = checks["rhythm_static_hold"]
        assert hold["state"] == "NOT_RUN", hold
        assert hold["severity"] == "INFO", hold
        assert "account_slug" in hold["reason"], hold
        silence = checks["rhythm_total_silence"]
        assert silence["ok"] is True and silence["value"] == 0.15, silence
        # Same silence over shorter video exceeds the 15% ceiling.
        shorter = _by_id(_run_checks(
            project,
            duration=30.0,
            motion=_motion(hold=50.0),
            silence=_silence([3.0, 3.0]),
        ))
        assert shorter["rhythm_total_silence"]["ok"] is False, shorter
        # Diagnostic projects without account_slug get WARN, not FAIL.
        assert shorter["rhythm_total_silence"]["severity"] == "WARN", shorter
        # Account-bound projects enforce it as FAIL.
        with tempfile.TemporaryDirectory() as temp2:
            acct = Path(temp2)
            (acct / "project.yaml").write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
            acct_checks = _by_id(_run_checks(
                acct,
                duration=30.0,
                motion=_motion(hold=1.0),
                silence=_silence([3.0, 3.0]),
            ))
            assert acct_checks["rhythm_total_silence"]["ok"] is False, acct_checks["rhythm_total_silence"]
            assert acct_checks["rhythm_total_silence"]["severity"] == "FAIL", acct_checks["rhythm_total_silence"]


@test
def test_missing_audio_skips_silence_checks_but_keeps_motion_checks():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        checks = _by_id(_run_checks(
            project, has_audio=False, motion=_motion(ratio=0.90, hold=1.0)))
        assert "NOT_RUN" not in checks["rhythm_active_frame_ratio"].get("state", "")
        assert checks["rhythm_active_frame_ratio"]["ok"] is True
        assert checks["rhythm_pause_uniformity"]["state"] == "NOT_RUN"
        assert checks["rhythm_total_silence"]["state"] == "NOT_RUN"
        assert checks["rhythm_pause_uniformity"]["severity"] == "INFO"
        assert "no audio stream" in checks["rhythm_pause_uniformity"]["reason"]


@test
def test_qc_report_includes_rhythm_checks_from_real_fixture():
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("[skip] rhythm qc integration fixture (ffmpeg/ffprobe unavailable)")
        return
    from process_utils import hidden_run

    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp) / "rhythm-qc"
        video = project / "final" / "easel.mp4"
        video.parent.mkdir(parents=True)
        built = hidden_run(
            ["ffmpeg", "-nostdin", "-y", "-v", "error",
             "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=25:d=3",
             "-f", "lavfi", "-i", "aevalsrc=0.3*sin(2*PI*375*t):s=16000:d=3",
             "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
             "-c:a", "aac", str(video)],
            timeout=120,
        )
        assert built.returncode == 0, built.stderr
        (project / "project.yaml").write_text("id: rhythm-qc\n", encoding="utf-8")
        report = qc_video._qc(project, video, project / "receipts", diagnostic=True)
        by_id = _by_id(report["checks"])
        for check_id in RHYTHM_IDS:
            assert check_id in by_id, check_id
            assert by_id[check_id]["source"] == "founder_adopted", check_id
        assert by_id["rhythm_active_frame_ratio"]["ok"] is True, by_id["rhythm_active_frame_ratio"]
        assert by_id["rhythm_static_hold"]["state"] == "NOT_RUN"
        assert by_id["rhythm_total_silence"]["ok"] is True, by_id["rhythm_total_silence"]


def main() -> int:
    failures = []
    for fn in TESTS:
        try:
            fn()
        except AssertionError as exc:
            failures.append((fn.__name__, str(exc)))
            print(f"[FAIL] {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append((fn.__name__, repr(exc)))
            print(f"[ERR ] {fn.__name__}: {exc!r}")
        else:
            print(f"[ok] {fn.__name__}")
    if failures:
        print(f"\n{len(failures)} test(s) failed")
        return 1
    print(f"\nAll {len(TESTS)} QC rhythm tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
