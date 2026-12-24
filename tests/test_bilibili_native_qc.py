#!/usr/bin/env python3
"""Offline native-canvas QC tests: dimensions are not publication or layout proof."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import qc_video  # noqa: E402


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_legacy_default_stays_vertical() -> None:
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        assert qc_video._expected_canvas(project) == (1080, 1920, "9:16")
        _write(project / "project.yaml", "id: sample\ntarget:\n  resolution: 1080x1920\n")
        assert qc_video._expected_canvas(project) == (1080, 1920, "9:16")


def test_horizontal_requires_explicit_native_target_and_storyboard() -> None:
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        _write(project / "project.yaml",
               "id: sample\ntarget:\n  resolution: 1920x1080\n")
        try:
            qc_video._expected_canvas(project)
        except ValueError as exc:
            assert "target.platform=bilibili" in str(exc)
        else:
            raise AssertionError("horizontal resolution alone must not authorize native QC")
        _write(project / "project.yaml",
               "id: sample\ntarget:\n  resolution: 1920x1080\n"
               "  platform: bilibili\n  native_relayout: true\n")
        _write(project / "script" / "storyboard.json", '{"size":"1080x1920"}')
        try:
            qc_video._expected_canvas(project)
        except ValueError as exc:
            assert "storyboard must declare" in str(exc)
        else:
            raise AssertionError("vertical storyboard cannot pass native acceptance")
        _write(project / "script" / "storyboard.json", '{"size":"1920x1080"}')
        assert qc_video._expected_canvas(project) == (1920, 1080, "16:9")


def test_geometry_checks_are_orientation_specific() -> None:
    vertical = qc_video._canvas_checks(1080, 1920, 1080, 1920, "9:16")
    assert all(row["ok"] for row in vertical)
    assert vertical[1]["id"] == "aspect_ratio_9_16"
    native = qc_video._canvas_checks(1920, 1080, 1920, 1080, "16:9")
    assert all(row["ok"] for row in native)
    assert native[1]["id"] == "aspect_ratio_16_9"
    recycled = qc_video._canvas_checks(1080, 1920, 1920, 1080, "16:9")
    assert all(not row["ok"] for row in recycled)
    wrong_resolution = qc_video._canvas_checks(1280, 720, 1920, 1080, "16:9")
    assert not wrong_resolution[0]["ok"] and wrong_resolution[1]["ok"]


def test_native_source_geometry_requires_every_shot_to_be_landscape():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        wide = project / "wide.png"
        portrait = project / "portrait.png"
        wide.write_bytes(b"fixture")
        portrait.write_bytes(b"fixture")
        metadata = {
            str(wide): {"streams": [{"codec_type": "video", "width": 1920, "height": 1080}]},
            str(portrait): {"streams": [{"codec_type": "video", "width": 1080, "height": 1920}]},
        }
        storyboard = {"shots": [{"image": str(wide)}, {"video": str(portrait)}]}
        with mock.patch.object(qc_video, "ffprobe_meta", side_effect=lambda p: metadata[str(p)]):
            result = qc_video._native_source_geometry_check(project, storyboard)
        assert result["ok"] is False
        assert result["failed_shot_indices"] == [1]


def test_display_geometry_honours_rotation_and_pixel_aspect():
    rotate = {"width": 1920, "height": 1080, "side_data_list": [{"rotation": 90}]}
    assert qc_video.display_geometry(rotate) == (1080, 1920)
    assert qc_video.display_geometry({"width": 1920, "height": 1080,
                                      "tags": {"rotate": "-90"}}) == (1080, 1920)
    assert qc_video.display_geometry({"width": 720, "height": 576,
                                      "sample_aspect_ratio": "64:45"}) == (1024, 576)
    assert qc_video.display_geometry({"width": 1280, "height": 720,
                                      "sample_aspect_ratio": "0:1"}) == (1280, 720)


def test_native_source_geometry_rejects_rotated_portrait_as_landscape():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        rotated = project / "rotated.mp4"
        rotated.write_bytes(b"fixture")
        stream = {"codec_type": "video", "width": 1920, "height": 1080,
                  "side_data_list": [{"rotation": 90}]}
        with mock.patch.object(qc_video, "ffprobe_meta",
                               side_effect=lambda p: {"streams": [stream]}):
            result = qc_video._native_source_geometry_check(
                project, {"shots": [{"video": str(rotated)}]})
        assert result["ok"] is False
        assert result["failed_shot_indices"] == [0]


def test_native_source_geometry_rejects_unverifiable_shots():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        storyboard = {"shots": [{"caption": "missing media source"}]}
        result = qc_video._native_source_geometry_check(project, storyboard)
        assert result["ok"] is False
        assert result["failed_shot_indices"] == [0]


def test_engineering_sample_visuals_are_generated_not_evidence():
    project = ROOT / "projects" / "e2e-p2-bilibili-169-sample"
    storyboard = json.loads((project / "script" / "storyboard.json").read_text(encoding="utf-8"))
    manifest = json.loads((project / "sources" / "assets.json").read_text(encoding="utf-8"))
    assert storyboard["shots"]
    assert all(shot["source_type"] == "generated"
               and shot["generated"] is True
               and shot["evidence_capable"] is False
               for shot in storyboard["shots"])
    assert all(asset["type"] == "generated_image"
               and asset["generated"] is True
               and asset["evidence_capable"] is False
               for asset in manifest["assets"])


def test_native_full_decode_checks_real_bytes():
    # Tiny generated technical fixture, never an account or production video.
    import shutil
    if shutil.which("ffmpeg") is None:
        raise AssertionError("ffmpeg is required for native decode regression")
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "fixture.mp4"
        result = qc_video.hidden_run(
            ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
             "color=c=black:s=64x64:r=10:d=0.5", "-c:v", "mpeg4", "-y", str(path)],
            capture_output=True, timeout=30)
        assert result.returncode == 0, result.returncode
        sha = qc_video._file_sha256(path)
        good = qc_video._native_full_decode(path, sha)
        assert good["ok"] and good["sha256"] == sha, good
        changed = qc_video._native_full_decode(path, "0" * 64)
        assert changed["code"] == "MEDIA_CHANGED_BEFORE_DECODE", changed
        path.write_bytes(b"not an mp4")
        corrupt = qc_video._native_full_decode(path, qc_video._file_sha256(path))
        assert not corrupt["ok"] and corrupt["severity"] == "FAIL", corrupt


def test_native_full_decode_detects_mutation():
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "fixture.mp4"
        path.write_bytes(b"before")
        sha = qc_video._file_sha256(path)
        def mutate(*args, **kwargs):
            path.write_bytes(b"after")
            return mock.Mock(returncode=0)
        with mock.patch.object(qc_video, "hidden_run", side_effect=mutate):
            result = qc_video._native_full_decode(path, sha)
        assert result["code"] == "MEDIA_CHANGED_DURING_DECODE", result


def test_actual_picture_timeline_and_offset_in_both_container_types():
    from contentops.media.video_qc import video_timeline_check, measure_video
    from video_deliver import _probe

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "中文 校验"
        project.mkdir()
        for ext in ("mp4", "mkv"):
            for start in (0, 5):
                path = project / f"offset-{start}.{ext}"
                proc = qc_video.hidden_run(
                    ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                     "testsrc2=s=144x96:r=24:d=2", "-an", "-c:v", "libx264", "-threads", "1",
                     "-output_ts_offset", str(start), str(path)], timeout=30)
                assert proc.returncode == 0, proc.stderr
                timeline = video_timeline_check(path, qc_video.ffprobe_meta(path))
                assert timeline["ok"] and timeline["decoded_frames"] == 48, timeline
                assert abs(timeline["media_start_s"] - start) <= 0.01
                measured = measure_video(path)
                assert measured.video_timeline["ok"] and abs(measured.duration_s - 2) <= 0.01
                delivery = _probe(path)
                assert delivery["video_timeline"]["ok"] and abs(delivery["duration_s"] - 2) <= 0.01


def test_short_primary_track_not_an_entire_program_and_preserves_reviewed_output():
    import os
    from contentops.media.video_qc import video_timeline_check, measure_video
    from video_deliver import _probe, DeliverySelectionError
    from assemble_easel import _promote_render

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        bad = folder / "short-picture.mp4"
        # Silent, two picture tracks. An otherwise-long container is not
        # evidence that the selected display stream covers the full programme.
        fixture = qc_video.hidden_run(
            ["ffmpeg", "-nostdin", "-v", "error",
             "-f", "lavfi", "-i", "testsrc2=s=144x96:r=24:d=0.25",
             "-f", "lavfi", "-i", "testsrc2=s=144x96:r=24:d=2",
             "-map", "0:v", "-map", "1:v", "-an", "-c:v", "libx264", "-threads", "1", str(bad)],
            timeout=30)
        assert fixture.returncode == 0, fixture.stderr
        facts = video_timeline_check(bad, qc_video.ffprobe_meta(bad))
        assert facts["code"] == "VIDEO_TIMELINE_INCOMPLETE", facts
        assert facts["uncovered_tail_s"] > 1.7, facts
        assert not measure_video(bad).approved
        # The same QC entry point used by M5 must record the failing check.
        final = folder / "final"
        final.mkdir()
        import shutil
        shutil.copyfile(bad, final / "clip.mp4")
        report = qc_video.qc(folder, "clip.mp4")
        assert any(row["id"] == "video_timeline_coverage" and not row["ok"]
                   for row in report["checks"]), report
        try:
            _probe(bad)
        except DeliverySelectionError as exc:
            assert "VIDEO_TIMELINE_INCOMPLETE" in str(exc)
        else:
            raise AssertionError("pack cannot treat container duration as picture duration")
        approved = folder / "approved.mp4"
        approved.write_bytes(b"previous reviewed fixture")
        old = approved.read_bytes()
        outcome = _promote_render(bad, approved, env=dict(os.environ))
        assert outcome["reason"] == "VIDEO_TIMELINE_INCOMPLETE", outcome
        assert approved.read_bytes() == old and bad.is_file()


def test_required_audio_span_rejects_absent_actual_track_and_preserves_previous():
    import os
    from assemble_easel import _promote_render, _declared_audio_span

    assert not _declared_audio_span({"bgm": "muted", "bgm_volume": 0})
    assert not _declared_audio_span({"narration": "intentional short voice"})
    assert _declared_audio_span({"bgm": "requires authorized media"})
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        candidate, approved = root / "silent.mp4", root / "prior.mp4"
        result = qc_video.hidden_run(
            ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
             "testsrc2=s=144x96:r=24:d=1", "-an", "-c:v", "libx264", "-threads", "1", str(candidate)],
            timeout=30)
        assert result.returncode == 0, result.stderr
        original = b"previous reviewed fixture"
        approved.write_bytes(original)
        rejected = _promote_render(candidate, approved, env=dict(os.environ), require_audio_span=True)
        assert rejected["reason"] == "BGM_AUDIO_STREAM_MISSING", rejected
        assert approved.read_bytes() == original
        measured = {}
        assert _promote_render(candidate, approved, env=dict(os.environ), measured=measured) is None
        assert measured["video_timeline"]["ok"] and approved.read_bytes() != original


def test_declared_audio_coverage_decisions_on_mocked_pts_only():
    # No audio file, sound synthesis, device, or provider participates here.
    # Test the response to declared timeline metadata versus decoded-frame evidence.
    from types import SimpleNamespace
    from assemble_easel import _looped_bgm_span, _needs_native_tail_mix

    metadata = {"streams": [
        {"index": 0, "codec_type": "video", "start_time": "0", "duration": "8"},
        {"index": 1, "codec_type": "audio", "start_time": "0", "duration": "8",
         "time_base": "1/48000", "sample_rate": "48000"}]}
    selected = {"shots": [{"duration": 8, "audio_mode": "native"}],
                "narration": "previously provided", "sfx": [{"file": "existing effect"}]}
    assert _needs_native_tail_mix(selected, True)
    assert not _needs_native_tail_mix(selected, False)
    assert not _needs_native_tail_mix({**selected, "sfx": []}, True)
    for points, expected in ((range(8), "BGM_AUDIO_SPAN_OK"),
                             (range(5), "BGM_AUDIO_SPAN_INCOMPLETE"),
                             ([0, 1, 4, 5, 6, 7], "BGM_AUDIO_SPAN_INCOMPLETE")):
        frames = {"frames": [{"best_effort_timestamp": i * 48000, "nb_samples": 48000}
                             for i in points]}
        results = [SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(x))
                   for x in (metadata, frames)]
        with mock.patch("assemble_easel.hidden_run", side_effect=results):
            info = _looped_bgm_span(Path("metadata-fixture-only.mp4"), env={},
                                    picture={"ok": True, "video_start_s": 0, "video_end_s": 8})
        assert info["code"] == expected and info["ok"] == (expected == "BGM_AUDIO_SPAN_OK"), info


def main() -> int:
    tests = (test_legacy_default_stays_vertical,
             test_horizontal_requires_explicit_native_target_and_storyboard,
             test_geometry_checks_are_orientation_specific,
             test_native_source_geometry_requires_every_shot_to_be_landscape,
             test_native_source_geometry_rejects_unverifiable_shots,
             test_engineering_sample_visuals_are_generated_not_evidence,
             test_native_full_decode_checks_real_bytes,
             test_native_full_decode_detects_mutation,
             test_display_geometry_honours_rotation_and_pixel_aspect,
             test_native_source_geometry_rejects_rotated_portrait_as_landscape,
             test_actual_picture_timeline_and_offset_in_both_container_types,
             test_short_primary_track_not_an_entire_program_and_preserves_reviewed_output,
             test_required_audio_span_rejects_absent_actual_track_and_preserves_previous,
             test_declared_audio_coverage_decisions_on_mocked_pts_only)
    for run in tests:
        run()
        print("PASS", run.__name__)
    print(f"{len(tests)}/{len(tests)} native QC contract tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
