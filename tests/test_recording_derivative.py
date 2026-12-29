#!/usr/bin/env python3
"""Offline tests for the recording derivative slice (423-B2).

Everything here is hermetic: no real ffmpeg/ffprobe process, no video bytes
decoded, no network. Media tools are stubbed at the module boundary so the
tests exercise the contract of the derivative pipeline itself.

Run: python tests/test_recording_derivative.py
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from contentops.media import recording_derivative as rd  # noqa: E402
from contentops.media import recording_intake as ri  # noqa: E402
from contentops.media import storyboard_adapter as storyboard  # noqa: E402
from contentops.media import transport  # noqa: E402
from contentops.media import video_qc  # noqa: E402


RAW_BYTES = b"raw-screen-recording-bytes" * 4
DERIVED_BYTES = b"derived-silent-cropped-bytes" * 4
SOURCE_REF = "repo://src/contentops/media/recording_derivative.py"
CLAIM_TEXT = "The recorded screen shows the real operation."


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _expect_error(fn, *, code: str | None = None):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - tests assert failure shape
        if code is not None:
            assert str(exc) == code or code in str(exc), f"expected {code}, got {exc!r}"
        return exc
    raise AssertionError(f"expected failure{f' [{code}]' if code else ''}")


class FakeMedia:
    """Deterministic stand-in for ffprobe/ffmpeg used by recording_derivative."""

    def __init__(self, raw_path: Path):
        self.raw_name = Path(raw_path).name
        self.fps = 10
        self.source_duration_s = 2.0
        self.output_duration_s = 1.0
        self.calls: list[list[str]] = []
        self.ffprobe_input_args: list[tuple[str, ...]] = []
        self.timeline_input_args: list[tuple[str, ...]] = []
        self.chapters: list[dict] = []
        self.output_extra_streams: list[dict] = []
        self.output_format_tags: dict[str, str] = {}
        self.output_stream_tags: dict[str, str] = {}
        self.fail_version = False
        self.fail_transform = False
        self.fail_decode = False
        self.fail_framehash = False
        self.timeline_ok = True
        self.redaction_ymax = 16.0

    def _output_frames(self) -> int:
        return int(round(self.output_duration_s * self.fps))

    def _source_frames(self) -> int:
        return int(round(self.source_duration_s * self.fps))

    def hidden_run(self, cmd, *, timeout=None, **kwargs):
        cmd = [str(part) for part in cmd]
        self.calls.append(cmd)
        if cmd[:2] == ["ffmpeg", "-version"]:
            if self.fail_version:
                return subprocess.CompletedProcess(cmd, 1, "", "unavailable")
            return subprocess.CompletedProcess(cmd, 0, "ffmpeg version 7.0-stub\n", "")
        joined = " ".join(cmd)
        if "framehash" in cmd:
            if self.fail_framehash:
                return subprocess.CompletedProcess(cmd, 1, "", "hash failed")
            lines = [
                f"0, 0, 0, {index + 1}, {100 * (index + 1)}, "
                f"{hashlib.sha256(str(index).encode()).hexdigest()}"
                for index in range(self._output_frames())
            ]
            return subprocess.CompletedProcess(cmd, 0, "\n".join(lines) + "\n", "")
        if cmd[0] == "ffmpeg" and "signalstats" in joined:
            metrics = {
                "YMAX": self.redaction_ymax,
                "UMIN": 128.0,
                "UMAX": 128.0,
                "VMIN": 128.0,
                "VMAX": 128.0,
            }
            lines = []
            for _ in range(self._output_frames()):
                for name, value in metrics.items():
                    lines.append(f"lavfi.signalstats.{name}={value}")
            return subprocess.CompletedProcess(cmd, 0, "\n".join(lines) + "\n", "")
        if cmd[0] == "ffmpeg" and "-f" in cmd and "null" in cmd and cmd[-1] == "-":
            if self.fail_decode:
                return subprocess.CompletedProcess(cmd, 1, "", "decode error")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if cmd[0] == "ffprobe" and "-show_chapters" in cmd:
            return subprocess.CompletedProcess(
                cmd, 0, json.dumps({"chapters": self.chapters}), ""
            )
        if cmd[0] == "ffprobe" and "-show_frames" in cmd and "best_effort_timestamp_time,pts_time" in joined:
            path = Path(cmd[-1])
            count = self._source_frames() if path.name == self.raw_name else self._output_frames()
            frames = [
                {"best_effort_timestamp_time": f"{index / self.fps:.3f}"}
                for index in range(count)
            ]
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"frames": frames}), "")
        if cmd[0] == "ffmpeg" and "-i" in cmd and cmd[-1] != "-":
            if self.fail_transform:
                return subprocess.CompletedProcess(cmd, 1, "", "ffmpeg failed")
            Path(cmd[-1]).write_bytes(DERIVED_BYTES)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        raise AssertionError(f"unexpected hidden_run command: {cmd}")

    def ffprobe_json(self, path, *, input_args=()):
        self.ffprobe_input_args.append(tuple(input_args))
        target = Path(path)
        if target.name == self.raw_name:
            duration = self.source_duration_s
            width, height = 640, 480
            extra_streams: list[dict] = []
            format_tags: dict[str, str] = {}
            stream_tags: dict[str, str] = {}
        else:
            duration = self.output_duration_s
            width, height = 320, 240
            extra_streams = list(self.output_extra_streams)
            format_tags = dict(self.output_format_tags)
            stream_tags = dict(self.output_stream_tags)
        stream = {
            "index": 0,
            "codec_type": "video",
            "codec_name": "h264",
            "width": width,
            "height": height,
            "avg_frame_rate": f"{self.fps}/1",
            "sample_aspect_ratio": "1:1",
            "tags": stream_tags,
            "side_data_list": [],
            "disposition": {},
        }
        return {
            "format": {"duration": str(duration), "tags": format_tags},
            "streams": [stream, *extra_streams],
        }

    def video_timeline_check(self, path, payload, *, input_args=()):
        self.timeline_input_args.append(tuple(input_args))
        target = Path(path)
        if not self.timeline_ok:
            return {"ok": False, "code": "VIDEO_TIMELINE_INCOMPLETE"}
        duration = (
            self.source_duration_s if target.name == self.raw_name else self.output_duration_s
        )
        return {
            "ok": True,
            "code": "VIDEO_COVERS_MEDIA",
            "video_start_s": 0.0,
            "video_end_s": float(duration),
            "media_start_s": 0.0,
            "media_end_s": float(duration),
            "decoded_frames": int(round(duration * self.fps)),
        }


@contextlib.contextmanager
def _patched(media: FakeMedia):
    original = (rd.hidden_run, rd.ffprobe_json, rd.video_timeline_check)
    rd.hidden_run = media.hidden_run
    rd.ffprobe_json = media.ffprobe_json
    rd.video_timeline_check = media.video_timeline_check
    try:
        yield
    finally:
        rd.hidden_run, rd.ffprobe_json, rd.video_timeline_check = original


def _workspace(tmp: Path, *, manual_recording: str = "ALLOWED_CROPPED",
               slug: str = "demo-account") -> tuple[Path, Path, str, Path]:
    root = tmp / "repo"
    (root / "config" / "accounts").mkdir(parents=True, exist_ok=True)
    (root / "projects").mkdir(exist_ok=True)
    _write_json(root / "config" / "accounts" / f"{slug}.json", {
        "schema": "contentops.account-dna/v1",
        "slug": slug,
        "account": slug,
        "evidence": {"mode": "EVIDENCE_LED", "manual_recording": manual_recording},
    })
    project = root / "projects" / "demo"
    (project / "script").mkdir(parents=True, exist_ok=True)
    (project / "project.yaml").write_text(f"account_slug: {slug}\n", encoding="utf-8")
    _write_json(project / "script" / "claim-map.json", {
        "schema": "contentops.claim-map/v1",
        "claims": [{"claim_id": "C01", "text": CLAIM_TEXT}],
    })
    _write_json(project / "script" / "claims.json", {
        "schema": "contentops.claim-ledger/v1",
        "claims": [{"id": "C01", "text": CLAIM_TEXT}],
    })
    raw_path = project / "assets" / "recordings" / "raw.mp4"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_bytes(RAW_BYTES)
    digest = _sha(RAW_BYTES)
    raw_id = "rec-" + digest[:16]
    _write_json(project / "sources" / "assets.json", {
        "schema": "contentops.m5-assets/v1",
        "assets": [{
            "id": raw_id,
            "sha256": digest,
            "type": "recording",
            "origin": "SELF_CAPTURED",
            "permission": "SELF_CAPTURED_CROPPED",
            "usage_scope": "EVIDENCE_REVIEW_REQUIRED",
            "evidence_capable": True,
            "distribution_authorized": False,
            "requires_human_review": True,
            "repo_path": "project://assets/recordings/raw.mp4",
            "source_ref": SOURCE_REF,
            "claim_ids": ["C01"],
            "crop": {"x": 0, "y": 0, "width": 320, "height": 240},
            "trim_ms": [0, 1000],
        }],
    })
    return root, project, raw_id, raw_path


def _prepare(tmp: Path, **media_kwargs):
    root, project, raw_id, raw_path = _workspace(tmp)
    media = FakeMedia(raw_path)
    for key, value in media_kwargs.items():
        setattr(media, key, value)
    with _patched(media):
        prepared = rd.prepare(project, root, raw_id)
    return root, project, raw_id, raw_path, media, prepared


def _write_review(project: Path, prepared: dict, **changes) -> tuple[str, Path]:
    review = json.loads(json.dumps(prepared["unapproved_review_template"]))
    review.update({
        "license_id": "OWNED-BY-OPERATOR",
        "reviewed_by": "Alex Morgan",
        "reviewed_at": date.today().isoformat(),
    })
    for flag in rd.REVIEW_FLAGS:
        review["recording_clip"][flag] = True
    for key, value in changes.items():
        if key == "clip":
            review["recording_clip"].update(value)
        else:
            review[key] = value
    relative = prepared["suggested_review_path"]
    path = project / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")
    return relative, path


def _registered(tmp: Path):
    root, project, raw_id, raw_path = _workspace(tmp)
    media = FakeMedia(raw_path)
    with _patched(media):
        prepared = rd.prepare(project, root, raw_id)
        review_rel, review_path = _write_review(project, prepared)
        result = rd.register_reviewed(project, root, prepared["asset_id"], review_rel)
    manifest = json.loads((project / ri.MANIFEST).read_text(encoding="utf-8"))
    row = next(item for item in manifest["assets"] if item["id"] == prepared["asset_id"])
    return {
        "root": root,
        "project": project,
        "raw_id": raw_id,
        "raw_path": raw_path,
        "media": media,
        "prepared": prepared,
        "review_rel": review_rel,
        "review_path": review_path,
        "result": result,
        "row": row,
    }


# --- local_video_input_args ---------------------------------------------------

def test_local_video_input_args_mp4_mov_m4v_use_mov_demuxer():
    expected = ("-protocol_whitelist", "file,pipe", "-f", "mov", "-enable_drefs", "0")
    for name in ("clip.mp4", "clip.mov", "clip.m4v", "CLIP.MP4"):
        assert ri.local_video_input_args(Path(name)) == expected, name


def test_local_video_input_args_mkv_webm_use_matroska_demuxer():
    expected = ("-protocol_whitelist", "file,pipe", "-f", "matroska")
    for name in ("clip.mkv", "clip.webm", "CLIP.WEBM"):
        assert ri.local_video_input_args(Path(name)) == expected, name


def test_local_video_input_args_rejects_unsupported_suffixes():
    for name in ("clip.avi", "clip.m3u8", "clip.txt", "clip"):
        _expect_error(
            lambda name=name: ri.local_video_input_args(Path(name)),
            code="RECORDING_FILE_UNSUPPORTED",
        )


# --- transport / video_qc input_args pass-through ----------------------------

def test_ffprobe_json_unpacks_input_args_before_path():
    captured: list[list[str]] = []

    def fake_hidden_run(cmd, timeout=None, **kwargs):
        captured.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, '{"format":{},"streams":[]}', "")

    old_hidden = transport.hidden_run
    old_have = transport.HAVE_FFPROBE
    transport.hidden_run = fake_hidden_run
    transport.HAVE_FFPROBE = True
    try:
        args = ("-protocol_whitelist", "file,pipe", "-f", "mov", "-enable_drefs", "0")
        result = transport.ffprobe_json(Path("clip.mp4"), input_args=args)
    finally:
        transport.hidden_run = old_hidden
        transport.HAVE_FFPROBE = old_have
    assert result == {"format": {}, "streams": []}
    command = captured[0]
    start = command.index("-protocol_whitelist")
    assert command[start:start + len(args)] == list(args), command
    assert command[-1] == str(Path("clip.mp4")), command


def test_ffprobe_json_default_input_args_preserve_command():
    captured: list[list[str]] = []

    def fake_hidden_run(cmd, timeout=None, **kwargs):
        captured.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, "{}", "")

    old_hidden = transport.hidden_run
    old_have = transport.HAVE_FFPROBE
    transport.hidden_run = fake_hidden_run
    transport.HAVE_FFPROBE = True
    try:
        transport.ffprobe_json(Path("clip.mp4"))
    finally:
        transport.hidden_run = old_hidden
        transport.HAVE_FFPROBE = old_have
    command = captured[0]
    assert command == [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(Path("clip.mp4")),
    ], command


def test_video_timeline_check_unpacks_input_args_before_path():
    captured: list[list[str]] = []

    def fake_run(cmd, timeout=300, binary=False):
        captured.append(list(cmd))
        frames = [{"best_effort_timestamp": index, "duration": 1} for index in range(10)]
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"frames": frames}), "")

    payload = {
        "format": {"start_time": "0", "duration": "1.0"},
        "streams": [{
            "index": 0, "codec_type": "video", "time_base": "1/10",
            "start_time": "0", "duration": "1.0", "disposition": {},
        }],
    }
    old_run = video_qc._run
    video_qc._run = fake_run
    try:
        args = ("-protocol_whitelist", "file,pipe", "-f", "matroska")
        result = video_qc.video_timeline_check(Path("clip.mkv"), payload, input_args=args)
    finally:
        video_qc._run = old_run
    assert result["ok"] is True, result
    command = captured[0]
    start = command.index("-protocol_whitelist")
    assert command[start:start + len(args)] == list(args), command
    assert command[-1] == str(Path("clip.mkv")), command


def test_video_timeline_check_default_input_args_preserve_command():
    captured: list[list[str]] = []

    def fake_run(cmd, timeout=300, binary=False):
        captured.append(list(cmd))
        frames = [{"best_effort_timestamp": index, "duration": 1} for index in range(10)]
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"frames": frames}), "")

    payload = {
        "format": {"start_time": "0", "duration": "1.0"},
        "streams": [{
            "index": 0, "codec_type": "video", "time_base": "1/10",
            "start_time": "0", "duration": "1.0", "disposition": {},
        }],
    }
    old_run = video_qc._run
    video_qc._run = fake_run
    try:
        video_qc.video_timeline_check(Path("clip.mp4"), payload)
    finally:
        video_qc._run = old_run
    command = captured[0]
    assert command[-1] == str(Path("clip.mp4")), command
    assert command[-2] == "json", command


# --- classification helpers ---------------------------------------------------

def test_raw_recording_classification():
    raw = {
        "origin": "SELF_CAPTURED", "type": "recording",
        "usage_scope": "EVIDENCE_REVIEW_REQUIRED", "permission": "SELF_CAPTURED_CROPPED",
        "distribution_authorized": False, "requires_human_review": True,
    }
    assert rd.raw_recording(raw) is True
    assert rd.raw_recording({**raw, "permission": "OWNED"}) is False
    assert rd.raw_recording({**raw, "distribution_authorized": True}) is False
    assert rd.raw_recording({**raw, "requires_human_review": False}) is False


def test_derivative_recording_classification():
    assert rd.derivative_recording({"origin": rd.ORIGIN}) is True
    assert rd.derivative_recording({"usage_scope": rd.SCOPE}) is True
    assert rd.derivative_recording({"recording_transform": "receipts/x.json"}) is True
    assert rd.derivative_recording({"origin": "SELF_CAPTURED", "type": "recording"}) is False


def test_recording_path_recognizes_recordings_directory():
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        inside = project / "assets" / "recordings" / "raw.mp4"
        inside.parent.mkdir(parents=True)
        inside.write_bytes(b"x")
        outside = project / "assets" / "other" / "raw.mp4"
        outside.parent.mkdir(parents=True)
        outside.write_bytes(b"x")
        assert rd.recording_path(inside, project) is True
        assert rd.recording_path(outside, project) is False


def test_raw_source_digests_excludes_derivatives_and_collects_raw_rows():
    rows = [
        {"origin": "SELF_CAPTURED", "type": "recording", "permission": "SELF_CAPTURED",
         "usage_scope": "EVIDENCE_REVIEW_REQUIRED", "repo_path": "project://assets/recordings/raw.mp4",
         "sha256": "a" * 64},
        {"origin": "SELF_CAPTURED", "type": "recording", "permission": "SELF_CAPTURED",
         "usage_scope": "EVIDENCE_REVIEW_REQUIRED", "repo_path": "assets/recordings/other.mov",
         "sha256": "b" * 64},
        {"origin": rd.ORIGIN, "usage_scope": rd.SCOPE,
         "repo_path": "project://assets/recordings/derived/rec-cut-x.mp4", "sha256": "c" * 64},
        {"origin": "REPO", "type": "document", "repo_path": "docs/a.md", "sha256": "d" * 64},
    ]
    assert rd.raw_source_digests(rows) == {"a" * 64, "b" * 64}


# --- _rect bounds -------------------------------------------------------------

def test_rect_accepts_valid_even_bounds():
    value = {"x": 20, "y": 10, "width": 200, "height": 160}
    assert rd._rect(value, 640, 480) == value


def test_rect_rejects_negative_zero_out_of_frame_non_int_and_bool():
    originals = [
        {"x": -2, "y": 0, "width": 100, "height": 100},
        {"x": 0, "y": 0, "width": 0, "height": 100},
        {"x": 0, "y": 0, "width": 100, "height": 0},
        {"x": 600, "y": 0, "width": 100, "height": 100},
        {"x": 0, "y": 450, "width": 100, "height": 100},
        {"x": "0", "y": 0, "width": 100, "height": 100},
        {"x": 0.0, "y": 0, "width": 100, "height": 100},
        {"x": True, "y": 0, "width": 100, "height": 100},
    ]
    for value in originals:
        exc = _expect_error(lambda value=value: rd._rect(value, 640, 480))
        assert str(exc) == "RECORDING_RECT_OUT_OF_BOUNDS", (value, str(exc))
    _expect_error(lambda: rd._rect({"x": 0, "y": 0, "width": 100}, 640, 480),
                  code="RECORDING_RECT_INVALID")
    _expect_error(lambda: rd._rect("bad", 640, 480), code="RECORDING_RECT_INVALID")


def test_rect_requires_even_pixels_for_privacy_boundary():
    _expect_error(
        lambda: rd._rect({"x": 1, "y": 0, "width": 100, "height": 100}, 640, 480),
        code="RECORDING_RECT_EVEN_PIXELS_REQUIRED",
    )


# --- security / roots ---------------------------------------------------------

def test_project_outside_root_fails_closed():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, _, raw_id, raw_path = _workspace(tmp_path)
        outside = tmp_path / "outside"
        outside.mkdir()
        media = FakeMedia(raw_path)
        with _patched(media):
            _expect_error(
                lambda: rd.prepare(outside, root, raw_id),
                code="RECORDING_PROJECT_OUTSIDE_ROOT",
            )


def test_unsafe_asset_references_rejected():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project, raw_id, raw_path = _workspace(tmp_path)
        manifest_path = project / ri.MANIFEST
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for bad in ("project://../outside.mp4", "project://C:/Windows/win.ini",
                    "project://assets/recordings/../../outside.mp4"):
            altered = json.loads(json.dumps(manifest))
            altered["assets"][0]["repo_path"] = bad
            manifest_path.write_text(json.dumps(altered), encoding="utf-8")
            media = FakeMedia(raw_path)
            with _patched(media):
                _expect_error(lambda: rd.prepare(project, root, raw_id))


def test_linklike_asset_is_rejected():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project, raw_id, raw_path = _workspace(tmp_path)
        media = FakeMedia(raw_path)
        with _patched(media):
            import contentops.easel.path_safety as path_safety
            original = path_safety.is_linklike
            path_safety.is_linklike = lambda path: (
                Path(path).name == "raw.mp4" or original(path)
            )
            try:
                _expect_error(lambda: rd.prepare(project, root, raw_id))
            finally:
                path_safety.is_linklike = original


# --- prepare ------------------------------------------------------------------

def test_prepare_happy_path_writes_silent_derivative_and_receipt():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path, media, prepared = _prepare(Path(tmp))
        assert prepared["state"] == "NEEDS_HUMAN_VISUAL_AND_RIGHTS_REVIEW", prepared
        assert prepared["production_ready"] is False, prepared
        assert prepared["publish_authorized"] is False, prepared
        assert prepared["reused"] is False, prepared
        assert rd.ID_RE.fullmatch(prepared["asset_id"]), prepared["asset_id"]
        target = project / prepared["output_path"].replace("project://", "")
        assert target.resolve() == (project / "assets" / "recordings" / "derived"
                                    / f"{prepared['asset_id']}.mp4").resolve()
        assert target.read_bytes() == DERIVED_BYTES
        assert prepared["output_sha256"] == _sha(DERIVED_BYTES)
        receipt_path = project / prepared["transform_receipt"]
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        assert receipt["schema"] == "contentops.media-transform/v1", receipt
        assert receipt["transform_type"] == rd.TRANSFORM_TYPE, receipt
        assert receipt["parameters"]["audio_policy"] == "MUTE", receipt
        assert receipt["production_ready"] is False, receipt
        assert receipt["publish_authorized"] is False, receipt
        assert receipt["visual_use_authorized"] is False, receipt
        assert receipt["output_sha256"] == prepared["output_sha256"], receipt
        template = prepared["unapproved_review_template"]
        assert template["license_id"] is None, template
        assert template["reviewed_by"] is None, template
        assert all(template["recording_clip"][flag] is False for flag in rd.REVIEW_FLAGS)
        assert media.ffprobe_input_args, "ffprobe must receive demuxer restrictions"
        for args in media.ffprobe_input_args:
            assert args == ("-protocol_whitelist", "file,pipe", "-f", "mov",
                            "-enable_drefs", "0"), args
        transform_commands = [cmd for cmd in media.calls
                              if cmd[0] == "ffmpeg" and "-i" in cmd and cmd[-1] != "-"
                              and "framehash" not in cmd]
        assert transform_commands, media.calls
        command = transform_commands[0]
        input_index = command.index("-i")
        assert Path(command[input_index + 1]).resolve() == raw_path.resolve(), command
        assert "-protocol_whitelist" in command, command
        assert command.index("-protocol_whitelist") < input_index, command


def test_prepare_reuses_matching_existing_derivative():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        with _patched(media):
            first = rd.prepare(project, root, raw_id)
            second = rd.prepare(project, root, raw_id)
        assert first["reused"] is False, first
        assert second["reused"] is True, second
        assert second["asset_id"] == first["asset_id"]
        assert second["output_sha256"] == first["output_sha256"]
        assert second["transform_receipt_sha256"] == first["transform_receipt_sha256"]


def test_prepare_fails_closed_when_ffmpeg_transform_fails():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        media.fail_transform = True
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, raw_id),
                          code="RECORDING_TRANSFORM_FAILED")


def test_prepare_fails_closed_when_version_unavailable():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        media.fail_version = True
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, raw_id),
                          code="RECORDING_TRANSFORM_TOOL_UNAVAILABLE")


def test_prepare_rejects_invalid_or_changed_input():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project, raw_id, raw_path = _workspace(tmp_path)
        media = FakeMedia(raw_path)
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, "not-a-recording-id"),
                          code="RECORDING_RAW_ID_INVALID")
            _expect_error(lambda: rd.prepare(project, root, "rec-" + "0" * 16),
                          code="RECORDING_RAW_INTAKE_REQUIRED")
        raw_path.write_bytes(b"tampered-raw-bytes" * 4)
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, raw_id),
                          code="RECORDING_SOURCE_CHANGED")
        raw_path.unlink()
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, raw_id))


def test_prepare_rejects_unknown_or_empty_claims():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project, raw_id, raw_path = _workspace(tmp_path)
        media = FakeMedia(raw_path)
        with _patched(media):
            _expect_error(
                lambda: rd.prepare(project, root, raw_id, claim_ids=["C99"]),
                code="RECORDING_CLAIM_OUTSIDE_INTAKE_SCOPE",
            )
            _expect_error(
                lambda: rd.prepare(project, root, raw_id, claim_ids=[]),
                code="RECORDING_CLAIM_IDS_REQUIRED",
            )
            _expect_error(
                lambda: rd.prepare(project, root, raw_id, out_ms=1500),
                code="RECORDING_TRIM_EXCEEDS_INTAKE_SCOPE",
            )
            _expect_error(
                lambda: rd.prepare(project, root, raw_id,
                                   crop={"x": 0, "y": 0, "width": 640, "height": 480}),
                code="RECORDING_CROP_EXCEEDS_INTAKE_SCOPE",
            )
        _write_json(project / "script" / "claim-map.json", {
            "schema": "contentops.claim-map/v1",
            "claims": [{"claim_id": "C99", "text": "Some other claim."}],
        })
        with _patched(media):
            _expect_error(
                lambda: rd.prepare(project, root, raw_id),
                code="RECORDING_CLAIM_UNKNOWN",
            )


def test_prepare_rejects_output_with_unexpected_audio_stream():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        media.output_extra_streams = [{"index": 1, "codec_type": "audio", "codec_name": "aac"}]
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, raw_id),
                          code="RECORDING_DERIVATIVE_HIDDEN_STREAM")


def test_prepare_rejects_output_with_leaked_source_metadata():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        media.output_format_tags = {"title": "original-screen-capture"}
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, raw_id),
                          code="RECORDING_DERIVATIVE_METADATA_REMAINS")
        media = FakeMedia(raw_path)
        media.output_stream_tags = {"title": "source-window-name"}
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, raw_id),
                          code="RECORDING_DERIVATIVE_METADATA_REMAINS")


def test_prepare_rejects_output_with_chapters():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        media.chapters = [{"id": 0, "start_time": "0.000", "end_time": "1.000"}]
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, raw_id),
                          code="RECORDING_DERIVATIVE_CHAPTERS_REMAIN")


def test_prepare_rejects_duration_drift_and_decode_failure():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        media.output_duration_s = 1.5
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, raw_id),
                          code="RECORDING_DERIVATIVE_RANGE_MISMATCH")
        media = FakeMedia(raw_path)
        media.fail_decode = True
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, raw_id),
                          code="RECORDING_DERIVATIVE_DECODE_OR_SOURCE_CHANGED")
        media = FakeMedia(raw_path)
        media.timeline_ok = False
        with _patched(media):
            _expect_error(lambda: rd.prepare(project, root, raw_id),
                          code="RECORDING_DISPLAY_TIMELINE_UNVERIFIED")


def test_prepare_verifies_redaction_opacity_every_frame():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        redaction = {"x": 0, "y": 0, "width": 40, "height": 40}
        with _patched(media):
            prepared = rd.prepare(project, root, raw_id, redactions=[redaction])
        receipt = json.loads((project / prepared["transform_receipt"]).read_text(encoding="utf-8"))
        assert receipt["parameters"]["redactions"] == [redaction], receipt

        media = FakeMedia(raw_path)
        media.redaction_ymax = 200.0
        with _patched(media):
            _expect_error(
                lambda: rd.prepare(project, root, raw_id, in_ms=0, out_ms=1000,
                                   redactions=[redaction]),
                code="RECORDING_REDACTION_NOT_OPAQUE_IN_EVERY_FRAME",
            )


# --- register_reviewed --------------------------------------------------------

def test_register_reviewed_binds_named_review_and_verify_registered():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _registered(Path(tmp))
        project, root = ctx["project"], ctx["root"]
        result = ctx["result"]
        assert result["state"] == "REVIEWED_VISUAL_ASSET_REGISTERED", result
        assert result["production_ready"] is False, result
        assert result["publish_authorized"] is False, result
        assert result["authority"]["output_sha256"] == ctx["prepared"]["output_sha256"]
        row = ctx["row"]
        assert row["origin"] == rd.ORIGIN, row
        assert row["usage_scope"] == rd.SCOPE, row
        assert row["visual_use_authorized"] is True, row
        assert row["distribution_authorized"] is False, row
        assert row["requires_human_review"] is True, row
        assert row["rights"]["review_evidence"] == ctx["review_rel"], row
        authority = rd.verify_registered(project, root, row)
        assert authority == result["authority"]
        # Registered metadata cannot be mutated after review.
        tampered = dict(row)
        tampered["duration_s"] = 0.5
        _expect_error(lambda: rd.verify_registered(project, root, tampered),
                      code="RECORDING_REGISTERED_METADATA_CHANGED")


def test_register_reviewed_requires_every_review_flag_true():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        with _patched(media):
            prepared = rd.prepare(project, root, raw_id)
            for flag in rd.REVIEW_FLAGS:
                rel, _ = _write_review(project, prepared, clip={flag: False})
                _expect_error(
                    lambda rel=rel: rd.register_reviewed(project, root,
                                                         prepared["asset_id"], rel),
                    code="RECORDING_NAMED_PRIVACY_AND_RIGHTS_REVIEW_REQUIRED",
                )
            rel, _ = _write_review(project, prepared)
            missing = json.loads((project / rel).read_text(encoding="utf-8"))
            del missing["recording_clip"]["complete_clip_reviewed"]
            (project / rel).write_text(json.dumps(missing), encoding="utf-8")
            _expect_error(
                lambda: rd.register_reviewed(project, root, prepared["asset_id"], rel),
                code="RECORDING_NAMED_PRIVACY_AND_RIGHTS_REVIEW_REQUIRED",
            )


def test_register_reviewed_rejects_invalid_reviewer_and_date():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        with _patched(media):
            prepared = rd.prepare(project, root, raw_id)
            for changes in (
                {"reviewed_by": ""},
                {"reviewed_at": "not-a-date"},
                {"reviewed_at": (date.today() + timedelta(days=2)).isoformat()},
                {"source_url": "repo://different/source"},
            ):
                rel, _ = _write_review(project, prepared, **changes)
                _expect_error(
                    lambda rel=rel: rd.register_reviewed(project, root,
                                                         prepared["asset_id"], rel)
                )
            rel, _ = _write_review(project, prepared, clip={"output_sha256": "0" * 64})
            _expect_error(
                lambda: rd.register_reviewed(project, root, prepared["asset_id"], rel),
                code="RECORDING_NAMED_PRIVACY_AND_RIGHTS_REVIEW_REQUIRED",
            )


def test_register_reviewed_rejects_missing_review_and_drifted_derivative():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        with _patched(media):
            prepared = rd.prepare(project, root, raw_id)
            _expect_error(
                lambda: rd.register_reviewed(
                    project, root, prepared["asset_id"],
                    "receipts/recording-derivatives/missing.review.json",
                )
            )
            _expect_error(
                lambda: rd.register_reviewed(
                    project, root, prepared["asset_id"], "../outside.review.json"
                ),
                code="VIDEO_TRANSACTION_UNSAFE_PATH",
            )
            rel, _ = _write_review(project, prepared)
            target = project / prepared["output_path"].replace("project://", "")
            target.write_bytes(b"drifted-derivative-bytes")
            _expect_error(
                lambda: rd.register_reviewed(project, root, prepared["asset_id"], rel),
                code="RECORDING_TRANSFORM_STALE",
            )


# --- verify_registered / verify_selected_shot ---------------------------------

def test_verify_registered_rejects_raw_unregistered_and_missing_rights():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _registered(Path(tmp))
        project, root = ctx["project"], ctx["root"]
        manifest = json.loads((project / ri.MANIFEST).read_text(encoding="utf-8"))
        raw_row = next(item for item in manifest["assets"] if item["id"] == ctx["raw_id"])
        _expect_error(lambda: rd.verify_registered(project, root, raw_row),
                      code="RECORDING_DERIVATIVE_REVIEW_REQUIRED")
        no_rights = dict(ctx["row"])
        no_rights.pop("rights")
        _expect_error(lambda: rd.verify_registered(project, root, no_rights),
                      code="RECORDING_NAMED_PRIVACY_AND_RIGHTS_REVIEW_REQUIRED")
        unregistered = dict(ctx["row"])
        unregistered["id"] = "rec-cut-" + "f" * 24
        _expect_error(lambda: rd.verify_registered(project, root, unregistered),
                      code="RECORDING_DERIVATIVE_NOT_REGISTERED")


def test_verify_registered_fails_closed_when_source_or_derivative_missing():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _registered(Path(tmp))
        project, root = ctx["project"], ctx["root"]
        target = project / ctx["prepared"]["output_path"].replace("project://", "")
        original = target.read_bytes()
        target.unlink()
        _expect_error(lambda: rd.verify_registered(project, root, ctx["row"]))
        target.write_bytes(original)
        ctx["raw_path"].write_bytes(b"changed-raw-source-bytes")
        _expect_error(lambda: rd.verify_registered(project, root, ctx["row"]),
                      code="RECORDING_SOURCE_CHANGED")


def test_verify_registered_fails_closed_when_receipts_missing_or_tampered():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _registered(Path(tmp))
        project, root = ctx["project"], ctx["root"]
        review = json.loads(ctx["review_path"].read_text(encoding="utf-8"))
        review["reviewed_by"] = "Someone Else"
        ctx["review_path"].write_text(json.dumps(review), encoding="utf-8")
        _expect_error(lambda: rd.verify_registered(project, root, ctx["row"]),
                      code="RECORDING_REGISTERED_METADATA_CHANGED")

    with tempfile.TemporaryDirectory() as tmp:
        ctx = _registered(Path(tmp))
        project, root = ctx["project"], ctx["root"]
        ctx["review_path"].unlink()
        _expect_error(lambda: rd.verify_registered(project, root, ctx["row"]))

    with tempfile.TemporaryDirectory() as tmp:
        ctx = _registered(Path(tmp))
        project, root = ctx["project"], ctx["root"]
        sidecar = project / ctx["prepared"]["transform_receipt"]
        sidecar.unlink()
        _expect_error(lambda: rd.verify_registered(project, root, ctx["row"]))


def test_verify_registered_requires_matching_m5_claim_ledger():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _registered(Path(tmp))
        project, root = ctx["project"], ctx["root"]
        claims_path = project / "script" / "claims.json"
        original = claims_path.read_text(encoding="utf-8")
        claims_path.unlink()
        _expect_error(
            lambda: rd.verify_registered(project, root, ctx["row"], require_ledger=True)
        )
        claims_path.write_text(json.dumps({
            "schema": "contentops.claim-ledger/v1",
            "claims": [{"id": "C01", "text": "Different claim text."}],
        }), encoding="utf-8")
        _expect_error(
            lambda: rd.verify_registered(project, root, ctx["row"], require_ledger=True),
            code="RECORDING_M5_CLAIM_CHANGED",
        )
        claims_path.write_text(original, encoding="utf-8")
        authority = rd.verify_registered(project, root, ctx["row"], require_ledger=True)
        assert authority == ctx["result"]["authority"]


def test_verify_selected_shot_accepts_reviewed_bundle():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _registered(Path(tmp))
        project, root = ctx["project"], ctx["root"]
        label = ctx["prepared"]["output_path"]
        shot = {
            "asset_id": ctx["prepared"]["asset_id"],
            "video": label,
            "source": label,
            "image": None,
            "audio_mode": "dub",
            "motion_mode": "SOURCE",
            "roll": "A_ROLL",
            "claim": "C01",
            "duration": 1.0,
            "duration_s": 1.0,
            "start": 0.0,
            "end": 1.0,
        }
        authority = rd.verify_selected_shot(project, root, shot)
        assert authority == ctx["result"]["authority"]


def test_verify_selected_shot_rejects_raw_alias_and_invalid_path():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _registered(Path(tmp))
        project, root = ctx["project"], ctx["root"]
        raw_label = "project://assets/recordings/raw.mp4"
        raw_shot = {
            "asset_id": ctx["raw_id"],
            "video": raw_label, "source": raw_label,
            "image": None, "audio_mode": "dub", "motion_mode": "SOURCE",
            "roll": "A_ROLL", "claim": "C01", "duration": 1.0, "duration_s": 1.0,
        }
        _expect_error(lambda: rd.verify_selected_shot(project, root, raw_shot),
                      code="RECORDING_RAW_ALIAS_FORBIDDEN")
        bad_shot = {
            "asset_id": ctx["prepared"]["asset_id"],
            "video": "project://../outside.mp4",
            "source": "project://../outside.mp4",
            "image": None, "audio_mode": "dub", "motion_mode": "SOURCE",
            "roll": "A_ROLL", "claim": "C01", "duration": 1.0, "duration_s": 1.0,
        }
        _expect_error(lambda: rd.verify_selected_shot(project, root, bad_shot),
                      code="RECORDING_SELECTED_PATH_INVALID")


def test_verify_selected_shot_rejects_unreviewed_or_malformed_shot():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _registered(Path(tmp))
        project, root = ctx["project"], ctx["root"]
        label = ctx["prepared"]["output_path"]
        base = {
            "asset_id": ctx["prepared"]["asset_id"],
            "video": label, "source": label,
            "image": None, "audio_mode": "dub", "motion_mode": "SOURCE",
            "roll": "A_ROLL", "claim": "C01", "duration": 1.0, "duration_s": 1.0,
        }
        for changes in (
            {"claim": "C99"},
            {"roll": "C_ROLL"},
            {"motion_mode": "GENERATED"},
            {"audio_mode": "KEEP"},
            {"duration": 2.0, "duration_s": 2.0, "start": 0.0, "end": 2.0},
            {"duration": -1.0},
        ):
            shot = {**base, **changes}
            _expect_error(lambda shot=shot: rd.verify_selected_shot(project, root, shot))

        # An unreviewed derivative does not exist in this project: no row, no manifest match.
        unknown = {**base, "asset_id": "rec-cut-" + "a" * 24}
        _expect_error(lambda: rd.verify_selected_shot(project, root, unknown))

        # Non-recording typed shot is not this gate's business.
        assert rd.verify_selected_shot(project, root, {
            "asset_id": "other", "video": None, "duration": 1.0,
        }) is None


def test_verify_selected_shot_rejects_window_exceeding_reviewed_clip():
    with tempfile.TemporaryDirectory() as tmp:
        ctx = _registered(Path(tmp))
        project, root = ctx["project"], ctx["root"]
        label = ctx["prepared"]["output_path"]
        shot = {
            "asset_id": ctx["prepared"]["asset_id"],
            "video": label, "source": label,
            "image": None, "audio_mode": "dub", "motion_mode": "SOURCE",
            "roll": "A_ROLL", "claim": "C01",
            "duration": 1.5, "duration_s": 1.5, "start": 0.0, "end": 1.5,
        }
        _expect_error(lambda: rd.verify_selected_shot(project, root, shot),
                      code="RECORDING_SELECTED_WINDOW_EXCEEDS_REVIEWED_CLIP")


# --- storyboard_adapter.composer_duration ------------------------------------

def test_composer_duration_accepts_valid_forms():
    assert storyboard.composer_duration({"duration": 1.5}) == 1.5
    assert storyboard.composer_duration(
        {"duration": 1.5, "duration_s": 1.5}) == 1.5
    assert storyboard.composer_duration(
        {"duration": 2, "duration_s": 2.0005}) == 2.0
    assert storyboard.composer_duration(
        {"duration": 1.5, "start": 0.0, "end": 1.5}) == 1.5
    assert storyboard.composer_duration(
        {"duration": 2, "duration_s": 2, "start": 0, "end": 2}) == 2.0


def test_composer_duration_rejects_missing_or_mismatched_duration():
    for shot in (
        {},
        {"duration_s": 1.0},
        {"duration": None, "duration_s": 1.0},
        {"duration": 1.0, "duration_s": 1.5},
    ):
        _expect_error(
            lambda shot=shot: storyboard.composer_duration(shot),
            code="AB_ROLL_COMPOSER_DURATION_MISMATCH",
        )


def test_composer_duration_rejects_bool_nan_inf_and_non_positive():
    for bad in (True, float("nan"), float("inf"), float("-inf"), 0, 0.0, -1, -0.5,
                "1.0", None):
        shot = {"duration": bad}
        if bad is None:
            shot["duration"] = None
        _expect_error(
            lambda shot=shot: storyboard.composer_duration(shot),
            code="AB_ROLL_COMPOSER_DURATION_MISMATCH",
        )


def test_composer_duration_rejects_bad_span():
    for shot in (
        {"duration": 1.0, "start": -0.5, "end": 0.5},
        {"duration": 1.0, "start": 0.0, "end": 1.5},
        {"duration": 1.0, "start": 0.0},
        {"duration": 1.0, "end": 1.0},
        {"duration": 1.0, "start": "0", "end": 1.0},
        {"duration": 1.0, "start": 0.0, "end": float("nan")},
        {"duration": 1.0, "start": 0.0, "end": float("inf")},
        {"duration": 1.0, "start": True, "end": 1.0},
    ):
        _expect_error(
            lambda shot=shot: storyboard.composer_duration(shot),
            code="AB_ROLL_COMPOSER_SPAN_MISMATCH",
        )


# --- account_policy fail-closed regression -----------------------------------

def test_account_policy_fails_closed_on_invalid_json_and_unsafe_slug():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root = tmp_path / "repo"
        (root / "config" / "accounts").mkdir(parents=True)
        project = root / "projects" / "demo"
        project.mkdir(parents=True)

        # Invalid JSON in the DNA file -> declared False, never raw ValueError.
        (root / "config" / "accounts" / "demo-account.json").write_text(
            "{not-json", encoding="utf-8")
        (project / "project.yaml").write_text(
            "account_slug: demo-account\n", encoding="utf-8")
        policy = ri.account_policy(project, repo_root=root)
        assert policy["declared"] is False, policy
        assert policy["reason"] == "账号 DNA 不可读: config/accounts/demo-account.json", policy

        # Traversal-style slug must not raise OSError or read outside accounts dir.
        for bad_slug in ("../secret", "..\\secret", "a/b", "a\\b", ".."):
            (project / "project.yaml").write_text(
                f"account_slug: {bad_slug}\n", encoding="utf-8")
            policy = ri.account_policy(project, repo_root=root)
            assert policy["declared"] is False, (bad_slug, policy)

        # A valid DNA still declares normally.
        _write_json(root / "config" / "accounts" / "demo-account.json", {
            "schema": "contentops.account-dna/v1",
            "slug": "demo-account",
            "account": "demo-account",
            "evidence": {"mode": "EVIDENCE_LED", "manual_recording": "ALLOWED"},
        })
        (project / "project.yaml").write_text(
            "account_slug: demo-account\n", encoding="utf-8")
        policy = ri.account_policy(project, repo_root=root)
        assert policy["declared"] is True, policy
        assert policy["manual_recording"] == "ALLOWED", policy


TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
        except Exception as exc:  # noqa: BLE001 - a test runner reports, it does not raise
            failures += 1
            print(f"FAIL {test.__name__}: {type(exc).__name__}: {exc}")
        else:
            print(f"ok   {test.__name__}")
    print(f"{len(TESTS) - failures}/{len(TESTS)} ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
