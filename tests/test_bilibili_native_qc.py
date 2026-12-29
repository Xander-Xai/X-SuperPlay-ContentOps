#!/usr/bin/env python3
"""Offline native-canvas QC tests: dimensions are not publication or layout proof."""
from __future__ import annotations

import json
import os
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



def test_picture_timeline_matches_actual_media_for_both_qc_paths():
    from contentops.media.video_qc import measure_video, technical_video_qc, video_timeline_check

    with tempfile.TemporaryDirectory(prefix="画轨 qc ") as temp:
        project = Path(temp)
        folder = project / "final"
        folder.mkdir()
        base = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
        enc = ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "2", "-pix_fmt", "yuv420p"]

        def ff(args):
            result = qc_video.hidden_run(base + args, capture_output=True, timeout=50)
            assert result.returncode == 0, result.stderr

        def measures(target):
            info = qc_video.ffprobe_meta(target)
            return video_timeline_check(target, info)

        def compose(name, video, sound=None, options=()):
            target = folder / name
            args = ["-f", "lavfi", "-i", video]
            if sound:
                args += ["-f", "lavfi", "-i", "sine=frequency=440:duration=" + str(sound)]
            ff(args + list(options) + enc + (["-c:a", "aac"] if sound else []) + [str(target)])
            return target

        # Decode short picture honestly rather than infer from 24.4s AAC.
        short = compose("short.mp4", "testsrc2=s=192x108:r=30:d=0.13333", 24.4)
        before = qc_video._file_sha256(short)
        iv = technical_video_qc(short)
        assert not iv.approved, iv.as_dict()
        assert iv.video_timeline["decoded_frames"] == 4, iv.as_dict()
        assert iv.video_timeline["uncovered_tail_s"] > 24.0, iv.as_dict()
        assert iv.video_timeline["code"] == "VIDEO_TIMELINE_INCOMPLETE"
        # Windows CI may pipe the child through a legacy code page. Force
        # that starting condition even on UTF-8 hosts; JSON must still be UTF-8.
        env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
        cmd = qc_video.hidden_run([sys.executable, str(ROOT / "scripts" / "qc_video.py"),
                                  str(project), "--video", short.name],
                                 capture_output=True, encoding="utf-8", errors="strict",
                                 timeout=45, env=env)
        assert cmd.returncode == 1 and cmd.stdout.strip() and "Traceback" not in cmd.stderr, cmd.stderr
        formal = json.loads(cmd.stdout)
        assert project.name in formal["project"], formal["project"]
        item = next(row for row in formal["checks"] if row["id"] == "video_timeline_coverage")
        assert item == iv.video_timeline and formal["overall"] == "FAIL", formal
        assert qc_video._file_sha256(short) == before

        # Baked stills may be valid picture coverage, even if a separate
        # generated-video freeze or correctness rule has other feedback.
        hold = compose("hold.mp4", "color=blue:s=192x108:r=1/2:d=2", 2.0)
        hc = measures(hold)
        assert hc["ok"] and hc["decoded_frames"] == 1 and hc["video_end_s"] >= 2, hc

        # MKV has no stream.duration here. Sparse, deliberately irregular
        # frame times must use the decoded PTS and decoded sample duration.
        vfr = compose("vfr.mkv", "testsrc2=s=320x180:r=24:d=2", 2.0,
                      ("-vf", r"select=not(mod(n\,3))+not(mod(n\,7))+eq(n\,47)", "-fps_mode", "vfr"))
        vc = measures(vfr)
        assert vc["ok"] and 2 < vc["decoded_frames"] < 30, vc

        late = compose("late.mp4", "testsrc2=s=192x108:r=24:d=1.5", 2.5,
                       ("-vf", "setpts=PTS+1/TB", "-fps_mode", "passthrough"))
        lc = measures(late)
        assert not lc["ok"] and lc["uncovered_head_s"] >= .9, lc

        # An actual attached cover is not a presentation stream. It must
        # neither satisfy a cover-only file nor steal a normal video selection.
        cover = folder / "cover.jpg"
        ff(["-f", "lavfi", "-i", "color=red:s=240x320:d=1",
            "-frames:v", "1", "-c:v", "mjpeg", "-threads", "1", str(cover)])
        cover_only = folder / "cover-only.mp4"
        ff(["-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-i", str(cover),
            "-map", "0:a", "-map", "1:v", "-c:a", "aac", "-c:v", "copy",
            "-disposition:v:0", "attached_pic", str(cover_only)])
        assert measures(cover_only)["code"] == "NO_DISPLAY_VIDEO"
        assert not measure_video(cover_only).approved

        normal = compose("normal.mp4", "testsrc2=s=320x180:r=30:d=3", 3.02)
        with_cover = folder / "with-cover.mp4"
        ff(["-i", str(normal), "-i", str(cover), "-map", "1:v", "-map", "0:v",
            "-map", "0:a", "-c", "copy", "-disposition:v:0", "attached_pic", str(with_cover)])
        wc = measures(with_cover)
        assert wc["ok"] and wc["decoded_frames"] == 90 and wc["uncovered_tail_s"] < .12, wc
        approved = technical_video_qc(with_cover)
        assert approved.approved, approved.as_dict()



def main() -> int:
    tests = (test_legacy_default_stays_vertical,
             test_horizontal_requires_explicit_native_target_and_storyboard,
             test_geometry_checks_are_orientation_specific,
             test_native_source_geometry_requires_every_shot_to_be_landscape,
             test_display_geometry_honours_rotation_and_pixel_aspect,
             test_native_source_geometry_rejects_rotated_portrait_as_landscape,
             test_native_source_geometry_rejects_unverifiable_shots,
             test_engineering_sample_visuals_are_generated_not_evidence,
             test_native_full_decode_checks_real_bytes,
             test_native_full_decode_detects_mutation,
             test_picture_timeline_matches_actual_media_for_both_qc_paths)
    for run in tests:
        run()
        print("PASS", run.__name__)
    print(f"{len(tests)}/{len(tests)} native QC contract tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
