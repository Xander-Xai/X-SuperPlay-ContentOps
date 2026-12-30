#!/usr/bin/env python3
"""Offline tests for scripts/prepare_recording_derivative.py.

It covers the thin CLI wiring only: argument parsing, exit codes, JSON/human
rendering, dry-run no-write and the register round-trip against the module.
Media tools are stubbed at the recording_derivative module boundary, exactly as
in tests/test_recording_derivative.py, so nothing invokes real ffmpeg/ffprobe,
decodes video or touches the network.

Run: python tests/test_prepare_recording_derivative_cli.py
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from contentops.media import recording_derivative as rd  # noqa: E402
from contentops.media import recording_intake as ri  # noqa: E402
from process_utils import hidden_run, python_executable  # noqa: E402
import prepare_recording_derivative as cli  # noqa: E402

RAW_BYTES = b"raw-screen-recording-bytes" * 4
DERIVED_BYTES = b"derived-silent-cropped-bytes" * 4
SOURCE_REF = "repo://src/contentops/media/recording_derivative.py"
CLAIM_TEXT = "The recorded screen shows the real operation."
CLI_PATH = ROOT / "scripts" / "prepare_recording_derivative.py"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


class FakeMedia:
    """Deterministic stand-in for ffprobe/ffmpeg used by recording_derivative."""

    def __init__(self, raw_path: Path):
        self.raw_name = Path(raw_path).name
        self.fps = 10
        self.source_duration_s = 2.0
        self.output_duration_s = 1.0
        self.calls: list[list[str]] = []

    def _output_frames(self) -> int:
        return int(round(self.output_duration_s * self.fps))

    def _source_frames(self) -> int:
        return int(round(self.source_duration_s * self.fps))

    def hidden_run(self, cmd, *, timeout=None, **kwargs):
        cmd = [str(part) for part in cmd]
        self.calls.append(cmd)
        if cmd[:2] == ["ffmpeg", "-version"]:
            return subprocess.CompletedProcess(cmd, 0, "ffmpeg version 7.0-stub\n", "")
        joined = " ".join(cmd)
        if "framehash" in cmd:
            lines = [
                f"0, 0, 0, {index + 1}, {100 * (index + 1)}, "
                f"{hashlib.sha256(str(index).encode()).hexdigest()}"
                for index in range(self._output_frames())
            ]
            return subprocess.CompletedProcess(cmd, 0, "\n".join(lines) + "\n", "")
        if cmd[0] == "ffmpeg" and "signalstats" in joined:
            metrics = {"YMAX": 16.0, "UMIN": 128.0, "UMAX": 128.0,
                       "VMIN": 128.0, "VMAX": 128.0}
            lines = []
            for _ in range(self._output_frames()):
                for name, value in metrics.items():
                    lines.append(f"lavfi.signalstats.{name}={value}")
            return subprocess.CompletedProcess(cmd, 0, "\n".join(lines) + "\n", "")
        if cmd[0] == "ffmpeg" and "-f" in cmd and "null" in cmd and cmd[-1] == "-":
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if cmd[0] == "ffprobe" and "-show_chapters" in cmd:
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"chapters": []}), "")
        if (cmd[0] == "ffprobe" and "-show_frames" in cmd
                and "best_effort_timestamp_time,pts_time" in joined):
            path = Path(cmd[-1])
            count = self._source_frames() if path.name == self.raw_name else self._output_frames()
            frames = [{"best_effort_timestamp_time": f"{index / self.fps:.3f}"}
                      for index in range(count)]
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"frames": frames}), "")
        if cmd[0] == "ffmpeg" and "-i" in cmd and cmd[-1] != "-":
            Path(cmd[-1]).write_bytes(DERIVED_BYTES)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        raise AssertionError(f"unexpected hidden_run command: {cmd}")

    def ffprobe_json(self, path, *, input_args=()):
        target = Path(path)
        if target.name == self.raw_name:
            duration, width, height = self.source_duration_s, 640, 480
        else:
            duration, width, height = self.output_duration_s, 320, 240
        stream = {
            "index": 0, "codec_type": "video", "codec_name": "h264",
            "width": width, "height": height, "avg_frame_rate": f"{self.fps}/1",
            "sample_aspect_ratio": "1:1", "tags": {}, "side_data_list": [],
            "disposition": {},
        }
        return {"format": {"duration": str(duration), "tags": {}}, "streams": [stream]}

    def video_timeline_check(self, path, payload, *, input_args=()):
        target = Path(path)
        duration = (self.source_duration_s if target.name == self.raw_name
                    else self.output_duration_s)
        return {
            "ok": True, "code": "VIDEO_COVERS_MEDIA",
            "video_start_s": 0.0, "video_end_s": float(duration),
            "media_start_s": 0.0, "media_end_s": float(duration),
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
               slug: str = "demo-account",
               claim_ids: list[str] | None = None) -> tuple[Path, Path, str, Path]:
    claims = claim_ids or ["C01"]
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
        "claims": [{"claim_id": item, "text": CLAIM_TEXT} for item in claims],
    })
    _write_json(project / "script" / "claims.json", {
        "schema": "contentops.claim-ledger/v1",
        "claims": [{"id": item, "text": CLAIM_TEXT} for item in claims],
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
            "claim_ids": list(claims),
            "crop": {"x": 0, "y": 0, "width": 320, "height": 240},
            "trim_ms": [0, 1000],
        }],
    })
    return root, project, raw_id, raw_path


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 2
    return code, out.getvalue(), err.getvalue()


def _base(project: Path, root: Path) -> list[str]:
    return ["--project", str(project), "--root", str(root)]


def _write_review(project: Path, prepared: dict, **changes) -> str:
    review = json.loads(json.dumps(prepared["unapproved_review_template"]))
    review.update({
        "license_id": "OWNED-BY-OPERATOR",
        "reviewed_by": "Alex Morgan",
        "reviewed_at": date.today().isoformat(),
    })
    for flag in rd.REVIEW_FLAGS:
        review["recording_clip"][flag] = True
    review.update({key: value for key, value in changes.items() if key != "clip"})
    if "clip" in changes:
        review["recording_clip"].update(changes["clip"])
    relative = prepared["suggested_review_path"]
    path = project / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")
    return relative


# --- prepare ------------------------------------------------------------------

def test_prepare_cli_json_happy_path_writes_derivative_and_receipt():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        with _patched(media):
            code, out, err = _run(_base(project, root) + [
                "--raw-id", raw_id, "--crop", "0,0,320,240",
                "--in-ms", "0", "--out-ms", "1000",
                "--redaction", "0,0,40,40", "--claim", "C01", "--json"])
        assert code == 0, (code, err)
        payload = json.loads(out)
        assert payload["state"] == "NEEDS_HUMAN_VISUAL_AND_RIGHTS_REVIEW", payload
        assert payload["production_ready"] is False, payload
        assert payload["publish_authorized"] is False, payload
        assert payload["reused"] is False, payload
        assert rd.ID_RE.fullmatch(payload["asset_id"]), payload["asset_id"]
        assert "state: NEEDS_HUMAN_VISUAL_AND_RIGHTS_REVIEW" in err, err
        target = project / payload["output_path"].replace("project://", "")
        assert target.read_bytes() == DERIVED_BYTES
        receipt = json.loads((project / payload["transform_receipt"]).read_text(encoding="utf-8"))
        assert receipt["parameters"]["crop"] == {"x": 0, "y": 0, "width": 320, "height": 240}
        assert receipt["parameters"]["redactions"] == [{"x": 0, "y": 0, "width": 40, "height": 40}]
        assert receipt["parameters"]["claims"] == ["C01"]
        assert receipt["parameters"]["source_time_range_ms"] == [0, 1000]


def test_prepare_cli_omitted_options_use_intake_defaults_and_human_output():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        with _patched(media):
            code, out, err = _run(_base(project, root) + ["--raw-id", raw_id])
            assert code == 0, (code, err)
        sidecar = next((project / "receipts" / "recording-derivatives").glob("*.json"))
        receipt = json.loads(sidecar.read_text(encoding="utf-8"))
        assert "state: NEEDS_HUMAN_VISUAL_AND_RIGHTS_REVIEW" in out, out
        assert "asset_id: " in out, out
        assert "output_path: " in out, out
        assert err.strip() == "state: NEEDS_HUMAN_VISUAL_AND_RIGHTS_REVIEW", err
        assert receipt["parameters"]["crop"] == {"x": 0, "y": 0, "width": 320, "height": 240}
        assert receipt["parameters"]["claims"] == ["C01"]


def test_prepare_cli_repeatable_redactions_and_claims():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(
            Path(tmp), claim_ids=["C01", "C02"])
        media = FakeMedia(raw_path)
        with _patched(media):
            code, out, err = _run(_base(project, root) + [
                "--raw-id", raw_id, "--claim", "C01", "--claim", "C02",
                "--redaction", "0,0,20,20", "--redaction", "40,40,30,30", "--json"])
        assert code == 0, (code, err)
        payload = json.loads(out)
        receipt = json.loads((project / payload["transform_receipt"]).read_text(encoding="utf-8"))
        assert receipt["parameters"]["claims"] == ["C01", "C02"]
        assert receipt["parameters"]["redactions"] == [
            {"x": 0, "y": 0, "width": 20, "height": 20},
            {"x": 40, "y": 40, "width": 30, "height": 30},
        ]


def test_prepare_cli_refusal_renders_module_error_and_exits_1():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        with _patched(media):
            code, out, err = _run(_base(project, root) + [
                "--raw-id", "not-a-recording-id", "--json"])
            assert code == 1, (code, err)
            payload = json.loads(out)
            assert payload["state"] == "REFUSED", payload
            assert payload["error"] == "RECORDING_RAW_ID_INVALID", payload
            assert payload["production_ready"] is False, payload
            assert payload["publish_authorized"] is False, payload
            assert "refused: RECORDING_RAW_ID_INVALID" in err, err

            code, out, err = _run(_base(project, root) + [
                "--raw-id", raw_id, "--crop", "0,0,640,480", "--json"])
            assert code == 1, (code, err)
            assert json.loads(out)["error"] == "RECORDING_CROP_EXCEEDS_INTAKE_SCOPE"

            code, out, err = _run(_base(project, root) + [
                "--raw-id", raw_id, "--claim", "C99"])
            assert code == 1, (code, err)
            assert "state: REFUSED" in out, out
            assert "RECORDING_CLAIM_OUTSIDE_INTAKE_SCOPE" in out, out


def test_prepare_cli_usage_errors_exit_2():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, _ = _workspace(Path(tmp))
        cases = [
            _base(project, root),
            _base(project, root) + ["--register", "--review-ref", "x.json"],
            _base(project, root) + ["--register", "--asset-id", "rec-cut-" + "a" * 24],
            _base(project, root) + ["--register", "--raw-id", raw_id,
                                    "--asset-id", "rec-cut-" + "a" * 24,
                                    "--review-ref", "x.json"],
            _base(project, root) + ["--raw-id", raw_id,
                                    "--asset-id", "rec-cut-" + "a" * 24],
            _base(project, root) + ["--raw-id", raw_id, "--review-ref", "x.json"],
            _base(project, root) + ["--raw-id", raw_id, "--crop", "1,2,3"],
            _base(project, root) + ["--raw-id", raw_id, "--redaction", "x"],
            ["--project", str(Path(tmp) / "missing"), "--root", str(root),
             "--raw-id", raw_id],
            ["--project", str(project), "--root", str(Path(tmp) / "missing-root"),
             "--raw-id", raw_id],
        ]
        for argv in cases:
            code, out, err = _run(argv)
            assert code == 2, (argv, code, out, err)


# --- dry-run ------------------------------------------------------------------

def test_dry_run_prepare_validates_and_writes_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        manifest_before = (project / ri.MANIFEST).read_bytes()
        with _patched(media):
            code, out, err = _run(_base(project, root) + [
                "--raw-id", raw_id, "--crop", "0,0,320,240",
                "--redaction", "0,0,40,40", "--claim", "C01",
                "--dry-run", "--json"])
        assert code == 0, (code, err)
        payload = json.loads(out)
        assert payload["state"] == "DRY_RUN_ARGUMENTS_VALIDATED", payload
        assert payload["operation"] == "prepare", payload
        assert payload["module_dry_run_supported"] is False, payload
        assert payload["wrote"] is False, payload
        assert payload["production_ready"] is False, payload
        assert payload["publish_authorized"] is False, payload
        assert payload["planned"]["crop"] == {"x": 0, "y": 0, "width": 320, "height": 240}
        assert not (project / "assets" / "recordings" / "derived").exists()
        assert not (project / "receipts" / "recording-derivatives").exists()
        assert (project / ri.MANIFEST).read_bytes() == manifest_before
        assert media.calls == [], "dry-run must not call ffmpeg/ffprobe"


def test_dry_run_register_requires_pairing_and_writes_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, _, _ = _workspace(Path(tmp))
        manifest_before = (project / ri.MANIFEST).read_bytes()
        code, out, err = _run(_base(project, root) + [
            "--register", "--asset-id", "rec-cut-" + "a" * 24,
            "--review-ref", "receipts/recording-derivatives/x.review.json",
            "--dry-run", "--json"])
        assert code == 0, (code, err)
        payload = json.loads(out)
        assert payload["operation"] == "register", payload
        assert payload["planned"]["asset_id"] == "rec-cut-" + "a" * 24
        assert payload["wrote"] is False, payload
        assert (project / ri.MANIFEST).read_bytes() == manifest_before


def test_dry_run_project_outside_root_refused_exit_1():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, _, raw_id, _ = _workspace(tmp_path)
        outside = tmp_path / "outside"
        outside.mkdir()
        code, out, err = _run(["--project", str(outside), "--root", str(root),
                               "--raw-id", raw_id, "--dry-run", "--json"])
        assert code == 1, (code, out, err)
        payload = json.loads(out)
        assert payload["state"] == "REFUSED", payload
        assert payload["error"] == "RECORDING_PROJECT_OUTSIDE_ROOT", payload
        assert payload["dry_run"] is True, payload


# --- register -----------------------------------------------------------------

def test_register_cli_round_trip_with_prepare():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        with _patched(media):
            code, out, err = _run(_base(project, root) + ["--raw-id", raw_id, "--json"])
            assert code == 0, (code, err)
            prepared = json.loads(out)
            review_rel = _write_review(project, prepared)
            code, out, err = _run(_base(project, root) + [
                "--register", "--asset-id", prepared["asset_id"],
                "--review-ref", review_rel, "--json"])
            assert code == 0, (code, err)
            result = json.loads(out)
            assert result["state"] == "REVIEWED_VISUAL_ASSET_REGISTERED", result
            assert result["production_ready"] is False, result
            assert result["publish_authorized"] is False, result
            assert result["authority"]["output_sha256"] == prepared["output_sha256"]
            assert "state: REVIEWED_VISUAL_ASSET_REGISTERED" in err, err

            # Re-running without --json is idempotent and renders a human summary.
            code, out, err = _run(_base(project, root) + [
                "--register", "--asset-id", prepared["asset_id"],
                "--review-ref", review_rel])
            assert code == 0, (code, err)
            assert "state: REVIEWED_VISUAL_ASSET_REGISTERED" in out, out
            assert f"asset_id: {prepared['asset_id']}" in out, out
        manifest = json.loads((project / ri.MANIFEST).read_text(encoding="utf-8"))
        row = next(item for item in manifest["assets"] if item["id"] == prepared["asset_id"])
        assert row["origin"] == rd.ORIGIN, row
        assert row["usage_scope"] == rd.SCOPE, row
        assert row["visual_use_authorized"] is True, row
        assert row["distribution_authorized"] is False, row
        assert row["rights"]["review_evidence"] == review_rel, row


def test_register_cli_refusal_exits_1_when_review_incomplete():
    with tempfile.TemporaryDirectory() as tmp:
        root, project, raw_id, raw_path = _workspace(Path(tmp))
        media = FakeMedia(raw_path)
        with _patched(media):
            code, out, err = _run(_base(project, root) + ["--raw-id", raw_id, "--json"])
            assert code == 0, (code, err)
            prepared = json.loads(out)
            review_rel = _write_review(
                project, prepared, clip={"complete_clip_reviewed": False})
            code, out, err = _run(_base(project, root) + [
                "--register", "--asset-id", prepared["asset_id"],
                "--review-ref", review_rel, "--json"])
            assert code == 1, (code, out, err)
            payload = json.loads(out)
            assert payload["state"] == "REFUSED", payload
            assert payload["error"] == "RECORDING_NAMED_PRIVACY_AND_RIGHTS_REVIEW_REQUIRED", payload
            manifest = json.loads((project / ri.MANIFEST).read_text(encoding="utf-8"))
            assert all(item["id"] != prepared["asset_id"] for item in manifest["assets"])


# --- subprocess smoke (no media) ---------------------------------------------

def test_cli_subprocess_help_and_usage_offline():
    python = python_executable()
    help_run = hidden_run([python, str(CLI_PATH), "--help"], timeout=120)
    assert help_run.returncode == 0, help_run.stderr
    for flag in ("--project", "--raw-id", "--crop", "--redaction", "--claim",
                 "--register", "--asset-id", "--review-ref", "--dry-run", "--json"):
        assert flag in help_run.stdout, (flag, help_run.stdout)

    usage = hidden_run([python, str(CLI_PATH), "--project", "x"], timeout=120)
    assert usage.returncode == 2, (usage.returncode, usage.stderr)
    missing = hidden_run([python, str(CLI_PATH), "--project", str(ROOT / "no-such-project"),
                          "--raw-id", "rec-" + "0" * 16], timeout=120)
    assert missing.returncode == 2, (missing.returncode, missing.stderr)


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
