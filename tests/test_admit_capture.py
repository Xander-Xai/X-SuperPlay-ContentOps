#!/usr/bin/env python3
"""Offline tests for scripts/admit_capture.py.

Covers the capture proof/raw checks, the required claim-map shape, the handoff
to ``contentops.media.recording_intake.intake`` and the CLI exit codes. The
probe is always stubbed; nothing invokes ffprobe/ffmpeg or touches the network.

Run: python tests/test_admit_capture.py
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from contentops.evidence.capture import CaptureProof  # noqa: E402
from contentops.media import recording_intake as ri  # noqa: E402
import admit_capture as cli  # noqa: E402

PROBE = {"format": {"duration": "12.5"},
         "streams": [{"codec_type": "video", "codec_name": "h264",
                      "width": 1920, "height": 1080, "duration": "12.5"}]}
RAW_BYTES = b"\x00\x00\x00\x18ftypmp42" + b"payload" * 8
CROP = {"x": 0, "y": 100, "width": 1080, "height": 900}
CAPTURE_ID = "terminal-python-version"


def _probe(_path):
    return PROBE


def _workspace(tmp: Path, *, manual_recording: str = "ALLOWED_CROPPED",
               claim_ids: tuple[str, ...] | None = ("C01",)) -> tuple[Path, Path]:
    root = tmp / "repo"
    (root / "config" / "accounts").mkdir(parents=True, exist_ok=True)
    (root / "config" / "accounts" / "demo-account.json").write_text(json.dumps({
        "schema": "contentops.account-dna/v1",
        "slug": "demo-account",
        "evidence": {"mode": "EVIDENCE_LED", "manual_recording": manual_recording},
    }, ensure_ascii=False), encoding="utf-8")
    project = root / "projects" / "demo"
    (project / "script").mkdir(parents=True, exist_ok=True)
    (project / "project.yaml").write_text(
        "id: demo\naccount_slug: demo-account\n", encoding="utf-8")
    if claim_ids is not None:
        (project / "script" / "claim-map.json").write_text(json.dumps({
            "schema": "contentops.claim-map/v1",
            "claims": [{"claim_id": item, "text": f"claim {item}"} for item in claim_ids],
        }, ensure_ascii=False), encoding="utf-8")
    return root, project


def _proof_document(capture_id: str, sha: str | None = None) -> dict:
    digest = sha or hashlib.sha256(RAW_BYTES).hexdigest()
    return CaptureProof(
        capture_id=capture_id,
        session_id=capture_id,
        evidence_class="EXECUTED",
        repository_revision="0" * 40,
        working_tree_state="clean",
        target_environment={"name": "demo-env"},
        command={"display": "python --version",
                 "sha256": hashlib.sha256(b'["python", "--version"]').hexdigest()},
        read_only=True,
        fixture_or_cache="none",
        started_at="2026-12-30T00:00:00Z",
        finished_at="2026-12-30T00:00:05Z",
        exit_code=0,
        recording={
            "logical_path": f"project://work/raw/{capture_id}.mp4",
            "sha256": digest,
            "time_range": "00:00.000-00:05.000",
        },
        permission_scope="internal_review",
        notes=[],
    ).validate().to_dict()


def _artifacts(project: Path, capture_id: str = CAPTURE_ID, *,
               raw: bool = True, proof: bool = True,
               raw_bytes: bytes = RAW_BYTES, proof_sha: str | None = None) -> None:
    if raw:
        raw_path = project / "work" / "raw" / f"{capture_id}.mp4"
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_bytes(raw_bytes)
    if proof:
        proof_path = project / "receipts" / "captures" / f"{capture_id}.json"
        proof_path.parent.mkdir(parents=True, exist_ok=True)
        proof_path.write_text(json.dumps(_proof_document(capture_id, sha=proof_sha),
                                         ensure_ascii=False, indent=2), encoding="utf-8")


def _cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


# --- preconditions -----------------------------------------------------------

def test_refuses_when_capture_proof_is_missing():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp))
        _artifacts(project, proof=False)
        payload = cli.admit(project, CAPTURE_ID, ["C01"], crop=CROP,
                            repo_root=root, probe=_probe)
        assert payload["verdict"] == "REFUSED", payload
        assert payload["reason_code"] == "CAPTURE_PROOF_MISSING", payload
        assert payload["production_ready"] is False, payload
        assert payload["publish_authorized"] is False, payload
        assert not (project / ri.RECEIPT).exists(), "no intake receipt should be written"


def test_refuses_when_raw_capture_is_missing():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp))
        _artifacts(project, raw=False)
        payload = cli.admit(project, CAPTURE_ID, ["C01"], crop=CROP,
                            repo_root=root, probe=_probe)
        assert payload["verdict"] == "REFUSED", payload
        assert payload["reason_code"] == "CAPTURE_RAW_MISSING", payload
        assert not (project / ri.RECEIPT).exists()


def test_refuses_when_raw_bytes_do_not_match_the_proof():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp))
        _artifacts(project, raw_bytes=b"tampered" + RAW_BYTES)
        payload = cli.admit(project, CAPTURE_ID, ["C01"], crop=CROP,
                            repo_root=root, probe=_probe)
        assert payload["verdict"] == "REFUSED", payload
        assert payload["reason_code"] == "CAPTURE_SHA_MISMATCH", payload


def test_refuses_corrupt_proof_document():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp))
        _artifacts(project)
        (project / "receipts" / "captures" / f"{CAPTURE_ID}.json").write_text(
            json.dumps({"schema": "contentops.capture-proof/v1", "capture_id": CAPTURE_ID}),
            encoding="utf-8")
        payload = cli.admit(project, CAPTURE_ID, ["C01"], crop=CROP,
                            repo_root=root, probe=_probe)
        assert payload["verdict"] == "REFUSED", payload
        assert payload["reason_code"] == "CAPTURE_PROOF_INVALID", payload


def test_refuses_without_claim_map_and_reports_minimal_shape():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp), claim_ids=None)
        _artifacts(project)
        payload = cli.admit(project, CAPTURE_ID, ["C01", "C02"], crop=CROP,
                            repo_root=root, probe=_probe)
        assert payload["verdict"] == "REFUSED", payload
        assert payload["reason_code"] == "CLAIM_MAP_MISSING", payload
        shape = payload["required_claim_map"]
        assert shape["schema"] == "contentops.claim-map/v1", shape
        assert [row["claim_id"] for row in shape["claims"]] == ["C01", "C02"], shape
        assert all(row.get("text") for row in shape["claims"]), shape
        assert not (project / "script" / "claim-map.json").exists()
        assert not (project / ri.RECEIPT).exists()


# --- intake handoff ----------------------------------------------------------

def test_admit_accepts_valid_capture_into_manifest():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp))
        _artifacts(project)
        payload = cli.admit(project, CAPTURE_ID, ["C01"], crop=CROP,
                            repo_root=root, probe=_probe)
        assert payload["verdict"] == ri.ACCEPTED, payload
        assert payload["production_ready"] is False, payload
        assert payload["publish_authorized"] is False, payload
        assert (project / ri.RECEIPT).is_file()
        assets = json.loads((project / ri.MANIFEST).read_text(encoding="utf-8"))["assets"]
        assert len(assets) == 1, assets
        row = assets[0]
        assert row["type"] == "recording", row
        assert row["origin"] == "SELF_CAPTURED", row
        assert row["evidence_capable"] is True, row
        assert row["distribution_authorized"] is False, row
        assert row["requires_human_review"] is True, row
        assert row["claim_ids"] == ["C01"], row
        assert row["crop"] == CROP, row
        assert row["source_ref"] == f"project://receipts/captures/{CAPTURE_ID}.json", row
        copied = project / row["repo_path"].replace("project://", "")
        assert copied.is_file(), row["repo_path"]

        again = cli.admit(project, CAPTURE_ID, ["C01"], crop=CROP,
                          repo_root=root, probe=_probe)
        assert again["verdict"] == ri.ACCEPTED and again["idempotent"] is True, again
        assets_again = json.loads(
            (project / ri.MANIFEST).read_text(encoding="utf-8"))["assets"]
        assert len(assets_again) == 1, assets_again


def test_admit_blocks_when_crop_is_required_but_missing():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp))
        _artifacts(project)
        payload = cli.admit(project, CAPTURE_ID, ["C01"],
                            repo_root=root, probe=_probe)
        assert payload["verdict"] == ri.BLOCKED, payload
        assert payload["reason_code"] == "CROP_REQUIRED", payload


def test_admit_blocks_unknown_claim():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp), claim_ids=("C01",))
        _artifacts(project)
        payload = cli.admit(project, CAPTURE_ID, ["C99"], crop=CROP,
                            repo_root=root, probe=_probe)
        assert payload["verdict"] == ri.BLOCKED, payload
        assert payload["reason_code"] == "CLAIM_UNKNOWN", payload


def test_admit_dry_run_writes_no_manifest_or_asset():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp))
        _artifacts(project)
        payload = cli.admit(project, CAPTURE_ID, ["C01"], crop=CROP,
                            dry_run=True, repo_root=root, probe=_probe)
        assert payload["verdict"] == ri.ACCEPTED, payload
        assert payload["applied"] is False, payload
        assert not (project / ri.MANIFEST).exists()
        assert not (project / "assets").exists()
        assert (project / ri.RECEIPT).is_file()


# --- CLI ---------------------------------------------------------------------

def test_cli_json_accepts_with_stubbed_probe():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp))
        _artifacts(project)
        with patch.object(ri, "_default_probe", lambda path: PROBE):
            code, out, _ = _cli([
                "--project", str(project), "--capture-id", CAPTURE_ID,
                "--claim", "C01", "--crop", "0,100,1080,900",
                "--json", "--root", str(root),
            ])
        assert code == 0, out
        payload = json.loads(out)
        assert payload["verdict"] == ri.ACCEPTED, payload
        assert (project / ri.MANIFEST).is_file()


def test_cli_missing_claim_map_exits_1_and_prints_shape():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp), claim_ids=None)
        _artifacts(project)
        code, out, err = _cli([
            "--project", str(project), "--capture-id", CAPTURE_ID,
            "--claim", "C01", "--crop", "0,100,1080,900",
            "--json", "--root", str(root),
        ])
        assert code == 1, out
        payload = json.loads(out)
        assert payload["reason_code"] == "CLAIM_MAP_MISSING", payload
        assert payload["required_claim_map"]["claims"][0]["claim_id"] == "C01", payload

        human_code, human_out, _ = _cli([
            "--project", str(project), "--capture-id", CAPTURE_ID,
            "--claim", "C01", "--crop", "0,100,1080,900",
            "--root", str(root),
        ])
        assert human_code == 1, human_out
        assert "CLAIM_MAP_MISSING" in human_out, human_out
        assert "contentops.claim-map/v1" in human_out, human_out
        assert "required_claim_map" in human_out, human_out


def test_cli_usage_errors_exit_2():
    with tempfile.TemporaryDirectory() as tmp:
        root, project = _workspace(Path(tmp))
        code, _, _ = _cli([
            "--project", str(Path(tmp) / "missing"), "--capture-id", CAPTURE_ID,
            "--claim", "C01", "--root", str(root),
        ])
        assert code == 2
        code, _, _ = _cli([
            "--project", str(project), "--capture-id", "../escape",
            "--claim", "C01", "--root", str(root),
        ])
        assert code == 2
        try:
            _cli(["--project", str(project), "--capture-id", CAPTURE_ID,
                  "--root", str(root)])
        except SystemExit as exc:
            assert exc.code == 2, exc.code
        else:
            raise AssertionError("missing --claim did not fail")


# --- runner ------------------------------------------------------------------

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
