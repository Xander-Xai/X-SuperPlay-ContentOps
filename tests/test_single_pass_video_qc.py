"""Single-pass FFmpeg QC, audio phase, subtitle coverage and HUD-safe-zone tests.

Standalone (no pytest): python tests/test_single_pass_video_qc.py

All media fixtures are tiny synthetic FFmpeg/Pillow renders under a temporary
directory. Nothing here calls a provider, publishes, or approves a film.
"""

from __future__ import annotations

import json
import math
import shutil
import struct
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

import process_utils  # noqa: E402
from contentops.media.probe import probe_media  # noqa: E402

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def _ffmpeg() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _render(path: Path, args: list[str], timeout: int = 90) -> Path:
    result = process_utils.hidden_run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args, str(path)],
                                      timeout=timeout)
    if result.returncode != 0 or not path.is_file():
        raise AssertionError(f"fixture render failed rc={result.returncode}: {(result.stderr or '')[-400:]}")
    return path


def _video_only(path: Path, source: str = "testsrc2=s=144x256:r=12:d=3") -> Path:
    return _render(path, ["-f", "lavfi", "-i", source, "-an", "-c:v", "libx264",
                          "-threads", "1", "-pix_fmt", "yuv420p"])


def _with_audio(path: Path, kind: str, duration: float = 3.0) -> Path:
    video = f"testsrc2=s=144x256:r=12:d={duration}"
    if kind == "inphase":
        return _render(path, [
            "-f", "lavfi", "-i", video,
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}",
            "-filter_complex", "[1:a]aformat=channel_layouts=stereo[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-threads", "1",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        ])
    if kind == "antiphase":
        return _render(path, [
            "-f", "lavfi", "-i", video,
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}",
            "-filter_complex", "[1:a]aformat=channel_layouts=stereo,pan=stereo|c0=c0|c1=-1*c0[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-threads", "1",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        ])
    if kind == "mono":
        return _render(path, [
            "-f", "lavfi", "-i", video,
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}",
            "-filter_complex", "[1:a]aformat=channel_layouts=mono[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-threads", "1",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        ])
    if kind == "silent":
        return _render(path, [
            "-f", "lavfi", "-i", video,
            "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo:d={duration}",
            "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-threads", "1",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        ])
    if kind == "click":
        return _render(path, [
            "-f", "lavfi", "-i", video,
            "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=44100:duration=0.1",
            "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo:d={duration - 0.1}",
            "-filter_complex",
            "[1:a]aformat=channel_layouts=stereo,pan=stereo|c0=c0|c1=-1*c0[t];"
            "[t][2:a]concat=n=2:v=0:a=1[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-threads", "1",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        ])
    raise ValueError(kind)


def _facts(path: Path) -> dict:
    return probe_media(path).as_dict()


def _ass_bottom_caption() -> str:
    return (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Arial,72,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,"
        "0,0,0,0,100,100,0,0,1,4,0,2,60,60,120,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Dialogue: 0,0:00:00.00,0:00:02.00,Default,,0,0,0,,bottom caption over the platform controls\n"
    )


@test
def test_inphase_stereo_passes_without_mono_cancellation():
    from contentops.media import video_qc
    with tempfile.TemporaryDirectory() as tmp:
        path = _with_audio(Path(tmp) / "inphase.mp4", "inphase")
        diag = video_qc.single_pass_scan(path, facts=_facts(path))
        assert diag.ok, diag
        phase = diag.audio.mono_phase
        assert phase["available"] is True, phase
        assert phase["sustained_loss"] is False, phase
        assert phase["finding"] is None, phase
        assert phase["active_windows"] >= 2, phase
        assert abs(phase["longest_loss_db"] or 0.0) < 1.5, phase
        assert diag.audio.audible is True, diag.audio.as_dict()
    print("[ok] in-phase stereo has ~0 dB mono cancellation loss")


@test
def test_antiphase_stereo_triggers_sustained_mono_cancellation_finding():
    from contentops.media import grade, video_qc
    with tempfile.TemporaryDirectory() as tmp:
        path = _with_audio(Path(tmp) / "antiphase.mp4", "antiphase")
        diag = video_qc.single_pass_scan(path, facts=_facts(path))
        assert diag.ok, diag
        phase = diag.audio.mono_phase
        assert phase["available"] is True, phase
        assert phase["sustained_loss"] is True, phase
        assert phase["finding"] == "sustained_mono_cancellation", phase
        assert (phase["longest_loss_db"] or 0.0) > 6.0, phase
        assert phase["longest_loss_seconds"] >= 2.0, phase
        row = grade.mono_phase_check_row(diag, required=True)
        assert row["id"] == "audio_mono_phase" and row["ok"] is False, row
        assert row["severity"] == "FAIL", row
        print("[ok] anti-phase stereo flags sustained mono cancellation")


@test
def test_silence_only_track_is_not_audible():
    from contentops.media import grade, video_qc
    with tempfile.TemporaryDirectory() as tmp:
        path = _with_audio(Path(tmp) / "silent.mp4", "silent")
        facts = _facts(path)
        diag = video_qc.single_pass_scan(path, facts=facts)
        assert diag.ok, diag
        assert diag.audio.has_audio is True, diag.audio.as_dict()
        assert diag.audio.audible is False, diag.audio.as_dict()
        assert diag.audio.mono_phase["active_windows"] == 0, diag.audio.mono_phase
        assert diag.audio.speech_intervals == [] or (
            sum(end - start for start, end in diag.audio.speech_intervals) < 0.5)
        volume = grade.audio_is_not_silence(path, diagnostics=diag)
        assert volume["ok"] is False, volume
    print("[ok] silence-only track fails the audibility gate")


@test
def test_short_click_does_not_count_as_sustained_cancellation():
    from contentops.media import video_qc
    with tempfile.TemporaryDirectory() as tmp:
        path = _with_audio(Path(tmp) / "click.mp4", "click")
        diag = video_qc.single_pass_scan(path, facts=_facts(path))
        assert diag.ok, diag
        phase = diag.audio.mono_phase
        assert phase["available"] is True, phase
        assert phase["sustained_loss"] is False, phase
        assert phase["longest_loss_seconds"] < 2.0, phase
        assert diag.audio.audible is True, diag.audio.as_dict()
    print("[ok] a brief click is separated from sustained cancellation")


@test
def test_mono_input_is_measured_without_crashing():
    from contentops.media import grade, video_qc
    with tempfile.TemporaryDirectory() as tmp:
        path = _with_audio(Path(tmp) / "mono.mp4", "mono")
        diag = video_qc.single_pass_scan(path, facts=_facts(path))
        assert diag.ok, diag
        assert diag.audio.has_audio is True and diag.audio.audible is True
        phase = diag.audio.mono_phase
        assert phase["available"] is False, phase
        assert phase["reason"] == "mono_input", phase
        assert phase["finding"] is None, phase
        row = grade.mono_phase_check_row(diag, required=True)
        assert row["ok"] is True and row["severity"] == "INFO", row
    print("[ok] mono input is handled without a false phase failure")


@test
def test_single_pass_scan_uses_one_ffmpeg_process_and_packets_for_timeline():
    from contentops.media import video_qc
    with tempfile.TemporaryDirectory() as tmp:
        path = _with_audio(Path(tmp) / "one-pass.mp4", "inphase")
        facts = _facts(path)
        with patch.object(process_utils, "hidden_run", wraps=process_utils.hidden_run) as run:
            diag = video_qc.single_pass_scan(path, facts=facts)
        commands = [call.args[0] for call in run.call_args_list]
        assert len(commands) == 1, commands
        assert commands[0][0] == "ffmpeg" and "-xerror" in commands[0], commands[0]
        graph = commands[0][commands[0].index("-filter_complex") + 1]
        assert "blackdetect" in graph and "freezedetect" in graph, graph
        assert "ebur128=peak=true" in graph and "silencedetect" in graph, graph
        assert "pan=mono|c0=0.5*FL+0.5*FR" in graph, graph
        assert diag.ok

        with patch.object(process_utils, "hidden_run", wraps=process_utils.hidden_run) as run:
            timeline = video_qc.video_timeline_check(path, facts)
        commands = [call.args[0] for call in run.call_args_list]
        assert len(commands) == 1, commands
        assert "-show_packets" in commands[0] and "-show_frames" not in commands[0], commands[0]
        assert timeline["ok"] and timeline["decoded_frames"] == 36, timeline
    print("[ok] one ffmpeg diagnostic pass and packet-only timeline probe")


@test
def test_scan_detects_black_runs_and_open_ended_freezes():
    from contentops.media import video_qc
    with tempfile.TemporaryDirectory() as tmp:
        black = _video_only(Path(tmp) / "black.mp4", "color=c=black:s=144x256:r=12:d=3")
        moving = _video_only(Path(tmp) / "moving.mp4")
        static = _video_only(Path(tmp) / "static.mp4", "color=c=blue:s=144x256:r=12:d=4")
        black_diag = video_qc.single_pass_scan(black, facts=_facts(black))
        assert black_diag.ok and (black_diag.longest_black_run_s or 0) > 0.5, black_diag
        assert black_diag.black_frame_count > 0
        moving_diag = video_qc.single_pass_scan(moving, facts=_facts(moving))
        assert moving_diag.ok and (moving_diag.longest_black_run_s or 0) <= 0.5, moving_diag
        assert (moving_diag.longest_freeze_run_s or 0) <= 1.5, moving_diag
        static_diag = video_qc.single_pass_scan(static, facts=_facts(static))
        assert static_diag.ok and (static_diag.longest_freeze_run_s or 0) > 3.0, static_diag
    print("[ok] black runs and end-of-file freezes are measured in the single pass")


@test
def test_corrupt_media_fails_decode_integrity_without_raising():
    from contentops.media import video_qc
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "corrupt.mp4"
        path.write_bytes(b"not an mp4 at all")
        diag = video_qc.single_pass_scan(path)
        assert diag.ok is False and diag.returncode not in (0, None), diag
        assert diag.audio.has_audio is False
    print("[ok] corrupt media fails closed as a decode error")


@test
def test_warm_white_blank_frame_never_false_passes_subtitle_visibility():
    from contentops.media import grade, subtitles
    # Pure band detector: a flat warm-white band has no stroke structure.
    band_w, band_h = 180, 120
    warm = bytes([250] * (band_w * band_h))
    blank = subtitles.subtitle_band_report(warm, band_w, band_h)
    assert blank["visible"] is False, blank
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        warm_video = _video_only(root / "warm.mp4", "color=c=0xFFF6E5:s=144x256:r=12:d=3")
        burned = _burned_caption_video(root / "burned.mp4")
        storyboard = {"subtitle": "captions.ass"}
        warm_result = grade.subtitles_burned(warm_video, storyboard, _facts(warm_video))
        assert warm_result["ok"] is False, warm_result
        assert warm_result["method"] == "burned_in_scan", warm_result
        burned_result = grade.subtitles_burned(burned, storyboard, _facts(burned))
        assert burned_result["ok"] is True, burned_result
    print("[ok] warm-white blank frames fail and real burned captions pass")


def _burned_caption_video(path: Path) -> Path:
    from PIL import Image, ImageDraw, ImageFont
    with tempfile.TemporaryDirectory() as tmp:
        frames = Path(tmp)
        try:
            font = ImageFont.load_default(size=24)
        except TypeError:  # pragma: no cover - older Pillow
            font = ImageFont.load_default()
        for index in range(36):
            image = Image.new("RGB", (180, 320), (255, 246, 229))
            draw = ImageDraw.Draw(image)
            text = "BURNED CAPTION LINE"
            width = draw.textlength(text, font=font)
            draw.text(((180 - width) / 2, int(320 * 0.86)), text,
                      fill=(25, 25, 25), font=font)
            image.save(frames / f"f{index:03d}.png")
        return _render(path, ["-framerate", "12", "-i", str(frames / "f%03d.png"),
                              "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p"])


@test
def test_interval_union_coverage_counts_overlap_once_and_catches_truncated_cues():
    from contentops.media import subtitles
    speech = [(0.0, 10.0)]
    overlapping = [subtitles.Cue(0.0, 6.0, "第一句"), subtitles.Cue(4.0, 10.0, "第二句")]
    union = subtitles.subtitle_coverage(overlapping, speech)
    assert union["coverage_ratio"] == 1.0, union
    assert union["covered_duration_s"] == 10.0, union
    assert union["ok"] is True, union

    expected = [subtitles.Cue(0.0, 4.0, "one"),
                subtitles.Cue(4.0, 10.0, "two")]
    actual = [subtitles.Cue(0.0, 4.0, "one"),
              subtitles.Cue(4.0, 7.0, "two")]
    truncated = subtitles.subtitle_coverage(actual, speech, expected_cues=expected)
    assert abs(truncated["coverage_ratio"] - 0.7) < 1e-6, truncated
    assert truncated["ok"] is False, truncated
    assert any(item["index"] == 1 and item["reason"] == "ends_before_expected"
               for item in truncated["truncated_cues"]), truncated

    srt = ("1\n00:00:00,000 --> 00:00:04,000\n一\n\n"
           "2\n00:00:04,000 --> 00:00:07,000\n二\n")
    from_srt = subtitles.coverage_from_srt(srt, speech, expected_cues=expected)
    assert abs(from_srt["coverage_ratio"] - 0.7) < 1e-6, from_srt
    assert from_srt["ok"] is False

    empty = subtitles.subtitle_coverage([subtitles.Cue(0.0, 10.0, "   ")], speech)
    assert empty["ok"] is False and empty["nonempty_cues"] == 0, empty
    print("[ok] interval-union coverage counts overlaps once and flags truncated cues")


@test
def test_hud_safe_zone_profiles_are_hypotheses_and_detect_edge_collisions():
    from contentops.media import subtitles
    required = {"douyin", "shipinhao", "xiaohongshu_video", "bilibili_vertical",
                "bilibili_horizontal", "kuaishou", "youtube"}
    assert required <= set(subtitles.HUD_SAFE_ZONE_PROFILES), sorted(subtitles.HUD_SAFE_ZONE_PROFILES)
    for key in required:
        profile = subtitles.HUD_SAFE_ZONE_PROFILES[key]
        assert profile["profile_status"] == "UNVERIFIED_HYPOTHESIS", key
        assert profile["forbidden_regions"], key

    centre = {"cue_id": "centre", "x": 0.25, "y": 0.38, "w": 0.50, "h": 0.12}
    safe = subtitles.check_hud_collisions("douyin", [centre])
    assert safe["safe"] is True and safe["ok"] is True, safe
    assert safe["profile_status"] == "UNVERIFIED_HYPOTHESIS"

    bottom = {"cue_id": "bottom", "box": [0.05, 0.90, 0.95, 0.99]}
    bottom_report = subtitles.check_hud_collisions("douyin", [bottom])
    assert bottom_report["safe"] is False and bottom_report["ok"] is False, bottom_report
    assert "bottom_caption_bar" in {row["region"] for row in bottom_report["collisions"]}, bottom_report

    right = {"cue_id": "right", "x": 0.89, "y": 0.50, "w": 0.10, "h": 0.10}
    right_report = subtitles.check_hud_collisions("douyin", [right])
    assert right_report["safe"] is False, right_report
    assert "right_interaction_rail" in {row["region"] for row in right_report["collisions"]}, right_report

    horizontal = subtitles.check_hud_collisions(
        "bilibili_horizontal", [{"cue_id": "bar", "x": 0.1, "y": 0.94, "w": 0.8, "h": 0.05}])
    assert horizontal["safe"] is False, horizontal

    unknown = subtitles.check_hud_collisions("not_a_platform", [centre])
    assert unknown["safe"] is False and unknown.get("code") == "UNKNOWN_HUD_PROFILE", unknown

    boxes = subtitles.caption_boxes_from_ass(_ass_bottom_caption(), 1080, 1920)
    assert len(boxes) == 1, boxes
    ass_report = subtitles.check_hud_collisions("douyin", boxes)
    assert ass_report["safe"] is False, ass_report
    assert "bottom_caption_bar" in {row["region"] for row in ass_report["collisions"]}, ass_report
    print("[ok] HUD hypotheses detect bottom/right caption collisions")


@test
def test_qc_visual_collapses_sampling_to_at_most_three_subprocesses():
    import qc_visual
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "visual-project"
        (project / "final").mkdir(parents=True)
        video = project / "final" / "demo.mp4"
        _video_only(video, "testsrc2=s=144x256:r=12:d=10")
        with patch.object(process_utils, "hidden_run", wraps=process_utils.hidden_run) as run:
            result = qc_visual.qc_visual(project, "demo.mp4")
        media_calls = [call.args[0] for call in run.call_args_list
                       if call.args and call.args[0] and call.args[0][0] in {"ffmpeg", "ffprobe"}]
        assert 1 <= len(media_calls) <= 3, media_calls
        assert all(argv[0] in {"ffmpeg", "ffprobe"} for argv in media_calls)
        assert result["status"] in {"PASS", "WARN"}, result
        sheet = Path(result["contact_sheet"])
        assert sheet.is_file(), result
        header = sheet.read_bytes()[:24]
        assert header[:8] == b"\x89PNG\r\n\x1a\n", header
        width, height = struct.unpack(">II", header[16:24])
        assert (width, height) == (1600, 1138), (width, height)
        frames = result["frames"]
        assert len(frames) == len(qc_visual.SAMPLE_FRACTIONS) == 10, frames
        assert all("error" not in row and row.get("black_frame") is False for row in frames), frames
        receipt = project / "receipts" / "visual-qc.json"
        assert receipt.is_file()
        saved = json.loads(receipt.read_text(encoding="utf-8"))
        assert saved["status"] == result["status"] and saved["video_sha256"] == result["video_sha256"]
    print(f"[ok] qc_visual sampled 10 frames with {len(media_calls)} subprocesses")


def main() -> int:
    if not _ffmpeg():
        print("[skip] ffmpeg/ffprobe unavailable; single-pass video QC suite NOT_RUN")
        return 0
    try:
        import PIL  # noqa: F401
    except ImportError:
        print("[skip] Pillow unavailable; single-pass video QC suite NOT_RUN")
        return 0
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
    if failures:
        print(f"\n{len(failures)} test(s) failed")
        return 1
    print(f"\nAll {len(TESTS)} single-pass video QC tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
