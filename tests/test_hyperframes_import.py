"""Offline tests for the explicit local HyperFrames import adapter (Issue #423).

Every test uses synthetic local bytes, temporary directories and an injected
runner. No HTML is executed, no network is touched, no ffmpeg/ffprobe binary is
required and no credential or real account is used.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
for item in (ROOT / "src", ROOT / "scripts"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

from contentops.media import hyperframes_import as hf  # noqa: E402

ACCOUNT = "x-superplay-future-intelligence"
ACCOUNT_1024 = "x-superplay-1024"
TARGET = "1080x1920"
SCHEMA = "contentops.hyperframes-import/v1"
RECEIPT_SCHEMA = "contentops.hyperframes-import-receipt/v1"
VERSION = "0.10.75"
LEGACY_VERSION = "0.8.222"
QUOTE = "HyperFrames export is declared before it is checked."


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(path: Path) -> str:
    return _sha_bytes(path.read_bytes())


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _canonical_sha(value) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _expect_error(code: str, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - the exact exception type is the module's boundary
        text = str(exc)
        if code not in text:
            raise AssertionError(
                f"expected error containing {code!r}, got {type(exc).__name__}: {text}"
            ) from exc
        return exc
    raise AssertionError(f"expected error containing {code!r}, but the call succeeded")


def _expect_raises(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001
        return exc
    raise AssertionError("expected an exception, but the call succeeded")


def _video_probe(*, duration: float = 3.0, width: int = 1080, height: int = 1920, fps: float = 30.0) -> dict:
    frames = [
        {"media_type": "video", "best_effort_timestamp_time": round(index / fps, 6)}
        for index in range(int(round(duration * fps)))
    ]
    return {
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "pix_fmt": "yuv420p",
                "width": width,
                "height": height,
                "sample_aspect_ratio": "1:1",
                "avg_frame_rate": "30/1",
                "r_frame_rate": "30/1",
                "disposition": {},
                "tags": {},
                "side_data_list": [],
            }
        ],
        "format": {"duration": str(duration)},
        "frames": frames,
    }


def _fake_run(*, probe_payload=None, probe_rc: int = 0, decode_rc: int = 0,
              on_decode=None, calls=None):
    payload = _video_probe() if probe_payload is None else probe_payload
    stdout = json.dumps(payload)

    def run(command, timeout=None):
        if calls is not None:
            calls.append((list(command), timeout))
        if command and command[0] == "ffprobe":
            return SimpleNamespace(returncode=probe_rc, stdout=stdout, stderr="")
        if command and command[0] == "ffmpeg":
            if on_decode is not None:
                on_decode()
            return SimpleNamespace(returncode=decode_rc, stdout="", stderr="")
        raise AssertionError(f"unexpected command: {command!r}")

    return run


@contextmanager
def _media_ffprobe_stub():
    payload = {
        "streams": [{"codec_type": "video"}],
        "format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2"},
    }
    with mock.patch("contentops.media.media_validation.HAVE_FFPROBE", True), \
            mock.patch("contentops.media.media_validation.ffprobe_json", return_value=payload):
        yield


def make_project(root, *, account: str = ACCOUNT, target: str = TARGET,
                 project_name: str = "hf-demo", placement_id: str = "p1",
                 asset_id: str = "hf-clip-1", original_id: str = "orig-1",
                 source_ref_id: str = "s1", export_bytes: bytes = b"hyperframes-export-bytes",
                 duration_s: float = 3.0, spec_name: str = "hyperframes-spec.json",
                 export_name: str = "clip.mp4"):
    root = Path(root).resolve()
    repo = root / "repo"
    project = repo / "projects" / project_name

    dna_path = repo / "config" / "accounts" / f"{account}.json"
    _save_json(dna_path, {"schema": "contentops.account-dna/v2", "slug": account})
    baseline_path = repo / "runtime" / "media-use-runtime-baseline.json"
    _save_json(baseline_path, {
        "schema": "contentops.media-use-runtime-baseline/v1",
        "package": "hyperframes",
        "version": LEGACY_VERSION,
        "approval": {"status": "approved", "approved_at": "2026-10-31"},
        "import_runtime": {
            "package": "hyperframes",
            "version": VERSION,
            "approval": {"status": "approved", "approved_at": "2026-12-31"},
        },
    })

    source_path = repo / "notes" / "source.md"
    source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_text(f"# Source\n\n{QUOTE}\n", encoding="utf-8")
    source_sha = _sha_file(source_path)

    original_path = repo / "assets" / "original.mov"
    original_path.parent.mkdir(parents=True, exist_ok=True)
    original_path.write_bytes(b"original-recording-bytes")
    original_sha = _sha_file(original_path)

    assets_path = project / "sources" / "assets.json"
    _save_json(assets_path, {
        "schema": "contentops.m5-source-assets/v1",
        "assets": [{
            "id": original_id,
            "type": "VIDEO",
            "permission": "CREATED_BY_OWNER",
            "repo_path": "assets/original.mov",
            "sha256": original_sha,
        }],
    })

    config = {
        "id": project_name,
        "account_slug": account,
        "target": {"resolution": target},
        "source_refs": [{
            "id": source_ref_id,
            "type": "document",
            "title": "Example source",
            "path": "notes/source.md",
            "permission": "OWNED",
        }],
    }
    config_path = project / "project.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")

    script = {
        "lines": [{"id": "l1", "claim": "c1", "asset_id": original_id}],
        "visual_shots": [{
            "shot_id": placement_id,
            "segment_id": "l1",
            "visual_role": "support",
            "asset_id": original_id,
        }],
    }
    script_path = project / "script" / "script.json"
    _save_json(script_path, script)

    claims = {
        "schema": "contentops.claim-ledger/v1",
        "claims": [{
            "id": "c1",
            "text": "Export is declared before it is checked",
            "artifacts": [source_ref_id],
            "quotes": [QUOTE],
        }],
    }
    claims_path = project / "script" / "claims.json"
    _save_json(claims_path, claims)

    composition_dir = project / "motion" / "composition"
    composition_contents = {
        "index.html": "<!doctype html><div>hyperframes fixture</div>",
        "hyperframes.json": '{"fps":30,"width":1080,"height":1920}',
        "package-lock.json": '{"name":"hf-demo","lockfileVersion":3}',
        "animation.js": "export default function animate() {}",
        "LICENSE": "MIT License fixture text",
    }
    composition_files = []
    for name, text in composition_contents.items():
        path = composition_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        item = {
            "path": f"motion/composition/{name}",
            "sha256": _sha_file(path),
            "origin": "SELF_AUTHORED",
            "license": "SELF_AUTHORED",
        }
        if name == "LICENSE":
            item = {
                "path": f"motion/composition/{name}",
                "sha256": _sha_file(path),
                "origin": "LICENSED_DEPENDENCY",
                "license": "MIT",
                "source_url": "https://example.com/license",
            }
        composition_files.append(item)

    export_rel = f"motion/exports/{export_name}"
    export_path = project / export_rel
    export_path.parent.mkdir(parents=True, exist_ok=True)
    export_path.write_bytes(export_bytes)
    export_sha = _sha_file(export_path)

    context = {
        "project_id": project.name,
        "account_slug": account,
        "target": target,
        "placement_id": placement_id,
        "asset_id": asset_id,
        "source_asset_id": original_id,
        "source_asset_sha256": original_sha,
        "claim_id": "c1",
        "source_sha256": {source_ref_id: source_sha},
        "script_sha256": _sha_file(script_path),
        "claims_sha256": _sha_file(claims_path),
        "dna_sha256": _sha_file(dna_path),
    }
    spec_rel = f"motion/{spec_name}"
    spec_path = project / spec_rel
    _save_json(spec_path, {
        "schema": SCHEMA,
        "backend": "hyperframes",
        "runtime_version": VERSION,
        "purpose": "visual_support",
        "rights": "SELF_AUTHORED_COMPOSITION",
        "target": target,
        "project_id": project.name,
        "account_slug": account,
        "placement_id": placement_id,
        "asset_id": asset_id,
        "source_asset_id": original_id,
        "claim_id": "c1",
        "source_sha256": {source_ref_id: source_sha},
        "context_sha256": _canonical_sha(context),
        "duration_s": duration_s,
        "composition_files": composition_files,
        "export": {"path": export_rel, "sha256": export_sha},
    })

    return SimpleNamespace(
        root=root,
        repo=repo,
        project=project,
        account=account,
        target=target,
        placement_id=placement_id,
        asset_id=asset_id,
        original_id=original_id,
        source_ref_id=source_ref_id,
        spec_rel=spec_rel,
        spec_path=spec_path,
        export_rel=export_rel,
        export_path=export_path,
        export_sha=export_sha,
        duration_s=duration_s,
        config_path=config_path,
        script_path=script_path,
        claims_path=claims_path,
        assets_path=assets_path,
        baseline_path=baseline_path,
        source_path=source_path,
        original_path=original_path,
        dna_path=dna_path,
        composition_dir=composition_dir,
        context=context,
        script=script,
        claims=claims,
    )


def _edit_json(path: Path, mutate) -> None:
    data = _load_json(path)
    mutate(data)
    _save_json(path, data)


def _edit_spec(fx, mutate) -> None:
    _edit_json(fx.spec_path, mutate)


def _validate(fx, *, run=None, spec=None, placement_id=None, asset_id=None,
              account_id=None, previous=None):
    return hf.validate(
        fx.project,
        fx.repo,
        fx.spec_rel if spec is None else spec,
        placement_id=fx.placement_id if placement_id is None else placement_id,
        asset_id=fx.asset_id if asset_id is None else asset_id,
        account_id=fx.account if account_id is None else account_id,
        run=run,
        previous=previous,
    )


def _import_clip(fx, *, run=None):
    with _media_ffprobe_stub():
        return hf.import_clip(
            fx.project,
            fx.repo,
            fx.spec_rel,
            placement_id=fx.placement_id,
            asset_id=fx.asset_id,
            account_id=fx.account,
            run=_fake_run() if run is None else run,
        )


def _registered_row(fx, **overrides):
    row = {
        "placement_id": fx.placement_id,
        "asset_id": fx.asset_id,
        "execution_receipt": hf.receipt_name(fx.placement_id),
        "spec": fx.spec_rel,
    }
    row.update(overrides)
    return row


def _prepare_delivery(fx, *, stage_mutate=None, storyboard_mutate=None):
    result = _import_clip(fx)
    receipt_name = hf.receipt_name(fx.placement_id)
    receipt_path = fx.project / receipt_name
    receipt = _load_json(receipt_path)

    plan_rel = "motion/shot-plan.json"
    _save_json(fx.project / plan_rel, {
        "shots": [{
            "placement_id": fx.placement_id,
            "backend": "hyperframes",
            "asset_id": fx.asset_id,
            "spec": fx.spec_rel,
        }]
    })
    config = {
        "account_slug": fx.account,
        "motion": {"shot_plan": plan_rel},
    }

    stage = {
        "state": "OK",
        "script_sha256": _canonical_sha(fx.script),
        "shots": [{
            "placement_id": fx.placement_id,
            "backend": "hyperframes",
            "asset_id": fx.asset_id,
            "spec": fx.spec_rel,
            "execution_receipt": receipt_name,
        }],
    }
    if stage_mutate is not None:
        stage_mutate(stage)
    stage_path = fx.project / "receipts" / "motion-stage.json"
    _save_json(stage_path, stage)

    video_rel = (fx.project.relative_to(fx.repo) / fx.export_rel).as_posix()
    storyboard = {
        "size": fx.target,
        "shots": [{
            "shot_id": fx.placement_id,
            "asset_id": fx.asset_id,
            "video": video_rel,
            "duration_s": fx.duration_s,
        }],
    }
    if storyboard_mutate is not None:
        storyboard_mutate(storyboard)
    storyboard_path = fx.project / "script" / "storyboard.json"
    _save_json(storyboard_path, storyboard)

    return SimpleNamespace(
        result=result,
        receipt=receipt,
        receipt_path=receipt_path,
        config=config,
        stage_path=stage_path,
        storyboard_path=storyboard_path,
    )


def test_validate_accepts_declared_local_export_with_probe():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        receipt = _validate(fx, run=_fake_run())
        assert receipt["schema"] == "contentops.video-receipt/v1"
        assert receipt["import_schema"] == RECEIPT_SCHEMA
        assert receipt["backend"] == "hyperframes"
        assert receipt["runtime_version"] == VERSION
        assert receipt["operation"] == "IMPORT_EXISTING"
        assert receipt["runtime_render_verified"] is False
        assert receipt["production_ready"] is False
        assert receipt["publish_authorized"] is False
        assert receipt["generated"] is True
        assert receipt["evidence_capable"] is False
        assert receipt["human_review"] == "PENDING_FOUNDER_REVIEW"
        assert receipt["spec"] == fx.spec_rel
        assert receipt["output"] == fx.export_rel
        assert receipt["sha256"] == fx.export_sha
        assert receipt["output_sha256"] == fx.export_sha
        assert receipt["duration_s"] == 3.0
        assert receipt["context"] == fx.context
        assert receipt["technical_qc"]["approved"] is True
        assert receipt["technical_qc"]["reasons"] == []
        motion = receipt["technical_qc"]["motion_sample"]
        assert motion["state"] == "TECHNICALLY_CHECKED"
        assert motion["sha256"] == fx.export_sha
        assert (motion["width"], motion["height"]) == (1080, 1920)
        assert motion["audio"] is False
        assert motion["fps"] == 30
        assert "path" not in motion
        expected_fingerprint = _canonical_sha({
            "spec": _sha_file(fx.spec_path),
            "context": fx.context,
            "mp4_sha256": fx.export_sha,
        })
        assert receipt["fingerprint"] == expected_fingerprint


def test_validate_hash_only_revalidation_uses_previous_receipt():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        receipt = _validate(fx, run=_fake_run())
        again = _validate(fx, run=None, previous=receipt)
        assert again == receipt


def test_validate_hash_only_revalidation_rejects_missing_or_stale_previous():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        _expect_error("HYPERFRAMES_TECHNICAL_RECEIPT_MISMATCH", _validate, fx, run=None, previous=None)
        bad_sha = {"technical_qc": {"motion_sample": {
            "sha256": "0" * 64, "width": 1080, "height": 1920, "audio": False, "fps": 30,
        }}}
        _expect_error("HYPERFRAMES_TECHNICAL_RECEIPT_MISMATCH", _validate, fx, run=None, previous=bad_sha)
        bad_size = {"technical_qc": {"motion_sample": {
            "sha256": fx.export_sha, "width": 1920, "height": 1080, "audio": False, "fps": 30,
        }}}
        _expect_error("HYPERFRAMES_TECHNICAL_RECEIPT_MISMATCH", _validate, fx, run=None, previous=bad_size)
        bad_audio = {"technical_qc": {"motion_sample": {
            "sha256": fx.export_sha, "width": 1080, "height": 1920, "audio": True, "fps": 30,
        }}}
        _expect_error("HYPERFRAMES_TECHNICAL_RECEIPT_MISMATCH", _validate, fx, run=None, previous=bad_audio)
        bad_fps = {"technical_qc": {"motion_sample": {
            "sha256": fx.export_sha, "width": 1080, "height": 1920, "audio": False, "fps": 24,
        }}}
        _expect_error("HYPERFRAMES_TECHNICAL_RECEIPT_MISMATCH", _validate, fx, run=None, previous=bad_fps)


def test_validate_rejects_wrong_schema_version_and_pin():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "schema")
        _edit_spec(fx, lambda spec: spec.update({"schema": "wrong/v1"}))
        _expect_error("HYPERFRAMES_SCHEMA_OR_VERSION", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "backend")
        _edit_spec(fx, lambda spec: spec.update({"backend": "remotion"}))
        _expect_error("HYPERFRAMES_SCHEMA_OR_VERSION", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "version")
        _edit_spec(fx, lambda spec: spec.update({"runtime_version": "0.0.1"}))
        _expect_error("HYPERFRAMES_SCHEMA_OR_VERSION", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "pin")
        _save_json(fx.baseline_path, {"package": "hyperframes", "version": "0.0.1"})
        _expect_error("HYPERFRAMES_PIN_CHANGED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "pin-package")
        _save_json(fx.baseline_path, {"package": "other", "version": VERSION})
        _expect_error("HYPERFRAMES_PIN_CHANGED", _validate, fx, run=_fake_run())


def test_validate_accepts_legacy_0_8_222_spec_from_the_original_approval():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "legacy")
        _edit_spec(fx, lambda spec: spec.update({"runtime_version": LEGACY_VERSION}))
        receipt = _validate(fx, run=_fake_run())
        assert receipt["runtime_version"] == LEGACY_VERSION
        assert receipt["backend"] == "hyperframes"


def test_validate_refuses_an_unapproved_or_pending_import_runtime():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "unapproved-version")
        baseline = _load_json(fx.baseline_path)
        baseline["import_runtime"]["version"] = "0.10.999"
        _save_json(fx.baseline_path, baseline)
        _expect_error("HYPERFRAMES_PIN_CHANGED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "pending")
        baseline = _load_json(fx.baseline_path)
        baseline["import_runtime"]["approval"]["status"] = "pending"
        _save_json(fx.baseline_path, baseline)
        _expect_error("HYPERFRAMES_PIN_CHANGED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "missing-import-runtime")
        baseline = _load_json(fx.baseline_path)
        baseline.pop("import_runtime")
        _save_json(fx.baseline_path, baseline)
        _expect_error("HYPERFRAMES_PIN_CHANGED", _validate, fx, run=_fake_run())


def test_committed_baseline_approves_the_import_pin_and_keeps_media_use_baseline():
    baseline = _load_json(ROOT / "runtime" / "media-use-runtime-baseline.json")
    assert hf.VERSION == "0.10.75"
    assert set(hf.SUPPORTED_VERSIONS) == {"0.10.75", "0.8.222"}
    assert baseline["import_runtime"]["version"] == hf.VERSION
    assert baseline["import_runtime"]["approval"]["status"] == "approved"
    assert hf.VERSION in hf.approved_import_versions(baseline)
    assert "0.8.222" in hf.approved_import_versions(baseline)
    # The offline media-use runtime baseline stays the 2026-10-31 release.
    assert baseline["package"] == "hyperframes" and baseline["version"] == "0.8.222"
    assert baseline["approval"]["status"] == "approved"


def test_validate_requires_visual_support_and_self_authored_rights():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "purpose")
        _edit_spec(fx, lambda spec: spec.update({"purpose": "evidence"}))
        _expect_error("HYPERFRAMES_RIGHTS_OR_VISUAL_ROLE_REQUIRED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "rights")
        _edit_spec(fx, lambda spec: spec.update({"rights": "THIRD_PARTY_COMPOSITION"}))
        _expect_error("HYPERFRAMES_RIGHTS_OR_VISUAL_ROLE_REQUIRED", _validate, fx, run=_fake_run())


def test_validate_rejects_project_outside_trusted_workspace():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        outside = (Path(tmp) / "outside").resolve()
        outside.mkdir(parents=True, exist_ok=True)
        _expect_error(
            "HYPERFRAMES_PROJECT_OUTSIDE_WORKSPACE",
            hf.validate,
            outside,
            fx.repo,
            fx.spec_rel,
            placement_id=fx.placement_id,
            asset_id=fx.asset_id,
            account_id=fx.account,
            run=_fake_run(),
        )


def test_validate_rejects_spec_path_escape_and_outside_motion():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        (Path(tmp) / "evil.json").write_text("{}", encoding="utf-8")
        _expect_error("VIDEO_TRANSACTION_UNSAFE_PATH", _validate, fx, spec="../evil.json", run=_fake_run())
        _expect_error("HYPERFRAMES_PATH_REQUIRED", _validate, fx, spec="/absolute/evil.json", run=_fake_run())
        _expect_error("HYPERFRAMES_PATH_REQUIRED", _validate, fx, spec="C:/evil.json", run=_fake_run())
        _expect_error("HYPERFRAMES_PATH_REQUIRED", _validate, fx, spec="motion\\evil.json", run=_fake_run())
        _expect_error("HYPERFRAMES_INPUT_MISSING", _validate, fx, spec="motion/missing.json", run=_fake_run())

        other = fx.project / "other" / "spec.json"
        _save_json(other, {})
        _expect_error("HYPERFRAMES_SPEC_PATH", _validate, fx, spec="other/spec.json", run=_fake_run())


def test_validate_rejects_composition_file_missing_or_hash_mismatch():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "missing")
        (fx.project / "motion" / "composition" / "animation.js").unlink()
        _expect_error("HYPERFRAMES_INPUT_MISSING", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "hash")
        _edit_spec(fx, lambda spec: spec["composition_files"][0].update({"sha256": "0" * 64}))
        _expect_error("HYPERFRAMES_INPUT_HASH_MISMATCH", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "not-object")
        _edit_spec(fx, lambda spec: spec["composition_files"].append("not-an-object"))
        _expect_error("HYPERFRAMES_INPUT_DECLARATION_REQUIRED", _validate, fx, run=_fake_run())


def test_validate_rejects_composition_path_escape_and_wrong_directory():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "escape")
        _edit_spec(fx, lambda spec: spec["composition_files"][0].update({"path": "../escape.html"}))
        _expect_error("VIDEO_TRANSACTION_UNSAFE_PATH", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "absolute")
        _edit_spec(fx, lambda spec: spec["composition_files"][0].update({"path": "/tmp/escape.html"}))
        _expect_error("HYPERFRAMES_PATH_REQUIRED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "colon")
        _edit_spec(fx, lambda spec: spec["composition_files"][0].update({"path": "motion/composition/a:b.html"}))
        _expect_error("HYPERFRAMES_PATH_REQUIRED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "backslash")
        _edit_spec(fx, lambda spec: spec["composition_files"][0].update({"path": "motion\\composition\\index.html"}))
        _expect_error("HYPERFRAMES_PATH_REQUIRED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "wrong-dir")
        outside_rel = "motion/outside.html"
        outside_path = fx.project / outside_rel
        outside_path.write_text("<div>outside</div>", encoding="utf-8")
        _edit_spec(fx, lambda spec: spec["composition_files"].append({
            "path": outside_rel,
            "sha256": _sha_file(outside_path),
            "origin": "SELF_AUTHORED",
            "license": "SELF_AUTHORED",
        }))
        _expect_error("HYPERFRAMES_COMPOSITION_PATH", _validate, fx, run=_fake_run())


def test_validate_rejects_duplicate_and_unsupported_composition_inputs():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "duplicate")
        _edit_spec(fx, lambda spec: spec["composition_files"].append(dict(spec["composition_files"][0])))
        _expect_error("HYPERFRAMES_DUPLICATE_COMPOSITION_INPUT", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "unsupported")
        bad_rel = "motion/composition/evil.exe"
        bad_path = fx.project / bad_rel
        bad_path.write_bytes(b"not-allowed")
        _edit_spec(fx, lambda spec: spec["composition_files"].append({
            "path": bad_rel,
            "sha256": _sha_file(bad_path),
            "origin": "SELF_AUTHORED",
            "license": "SELF_AUTHORED",
        }))
        _expect_error("HYPERFRAMES_UNSUPPORTED_COMPOSITION_INPUT", _validate, fx, run=_fake_run())


def test_validate_rejects_composition_rights_and_license_violations():
    with tempfile.TemporaryDirectory() as tmp:
        cases = [
            ("self-authored-license", {"origin": "SELF_AUTHORED", "license": "MIT"}),
            ("http-url", {
                "origin": "LICENSED_DEPENDENCY",
                "license": "MIT",
                "source_url": "http://example.com/license",
            }),
            ("userinfo-url", {
                "origin": "LICENSED_DEPENDENCY",
                "license": "MIT",
                "source_url": "https://user:pass@example.com/license",
            }),
            ("bad-origin", {
                "origin": "UNKNOWN",
                "license": "MIT",
                "source_url": "https://example.com/license",
            }),
            ("bad-license", {
                "origin": "LICENSED_DEPENDENCY",
                "license": "PROPRIETARY",
                "source_url": "https://example.com/license",
            }),
        ]
        for name, patch in cases:
            fx = make_project(Path(tmp) / name)
            _edit_spec(fx, lambda spec, patch=patch: spec["composition_files"][0].update(patch))
            _expect_error("HYPERFRAMES_COMPOSITION_RIGHTS_REQUIRED", _validate, fx, run=_fake_run())


def test_validate_rejects_linklike_composition_input():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "composition-link")
        with mock.patch.object(
            hf, "is_linklike", side_effect=lambda path: Path(path).name == "index.html"
        ):
            _expect_error("HYPERFRAMES_COMPOSITION_PATH", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "spec-link")
        with mock.patch(
            "contentops.workflow.m5_transaction.is_linklike",
            side_effect=lambda path: Path(path).name == "hyperframes-spec.json",
        ):
            _expect_error("VIDEO_TRANSACTION_UNSAFE_PATH", _validate, fx, run=_fake_run())


def test_validate_rejects_undeclared_inventory_and_missing_provenance():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "extra")
        (fx.project / "motion" / "composition" / "extra.js").write_text("export {}", encoding="utf-8")
        _expect_error("HYPERFRAMES_COMPOSITION_INVENTORY_CHANGED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "provenance")
        (fx.project / "motion" / "composition" / "index.html").unlink()

        def drop_index(spec):
            spec["composition_files"] = [
                item for item in spec["composition_files"] if not item["path"].endswith("index.html")
            ]

        _edit_spec(fx, drop_index)
        _expect_error("HYPERFRAMES_COMPOSITION_PROVENANCE_REQUIRED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "no-files")
        _edit_spec(fx, lambda spec: spec.update({"composition_files": []}))
        _expect_error("HYPERFRAMES_COMPOSITION_FILES_REQUIRED", _validate, fx, run=_fake_run())


def test_validate_rejects_account_target_and_placement_binding_errors():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "account")
        _expect_error("HYPERFRAMES_PROJECT_ACCOUNT_MISMATCH", _validate, fx, account_id=ACCOUNT_1024, run=_fake_run())

        fx = make_project(Path(tmp) / "target")
        _edit_spec(fx, lambda spec: spec.update({"target": "1920x1080"}))
        _expect_error("HYPERFRAMES_NATIVE_TARGET_MISMATCH", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "placement")
        _expect_error("HYPERFRAMES_PLACEMENT_MISMATCH", _validate, fx, placement_id="p2", run=_fake_run())

        fx = make_project(Path(tmp) / "asset")
        _expect_error("HYPERFRAMES_PLACEMENT_MISMATCH", _validate, fx, asset_id="other-asset", run=_fake_run())

        fx = make_project(Path(tmp) / "role")
        _edit_json(fx.script_path, lambda script: script["visual_shots"][0].update({"visual_role": "proof"}))
        _expect_error("HYPERFRAMES_PLACEMENT_MISMATCH", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "unmatched-shot")
        _edit_json(fx.script_path, lambda script: script["visual_shots"][0].update({"shot_id": "other"}))
        _expect_error("HYPERFRAMES_PLACEMENT_MISMATCH", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "source-required")

        def drop_source(script):
            script["visual_shots"][0].pop("asset_id", None)
            script["lines"][0].pop("asset_id", None) if "asset_id" in script["lines"][0] else None
            script["lines"][0]["asset_id"] = None

        _edit_json(fx.script_path, drop_source)
        _expect_error("HYPERFRAMES_SOURCE_ASSET_REQUIRED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "source-mismatch")
        _edit_spec(fx, lambda spec: spec.update({"source_asset_id": "orig-2"}))
        _expect_error("HYPERFRAMES_SOURCE_ASSET_MISMATCH", _validate, fx, run=_fake_run())


def test_validate_rejects_source_asset_rights_change_and_collision():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "rights")
        _edit_json(fx.assets_path, lambda doc: doc["assets"][0].update({"permission": "UNKNOWN"}))
        _expect_error("HYPERFRAMES_SOURCE_ASSET_RIGHTS", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "changed")
        fx.original_path.write_bytes(fx.original_path.read_bytes() + b"-mutated")
        _expect_error("HYPERFRAMES_SOURCE_ASSET_CHANGED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "missing-original")
        _edit_json(fx.assets_path, lambda doc: doc["assets"].clear())
        _expect_error("HYPERFRAMES_SOURCE_ASSET_REQUIRED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "collision")
        _edit_json(
            fx.assets_path,
            lambda doc: doc["assets"].append({"id": fx.asset_id, "type": "GENERATED_IMAGE"}),
        )
        _expect_error("HYPERFRAMES_ASSET_ID_COLLISION", _validate, fx, run=_fake_run())


def test_validate_rejects_claim_binding_and_evidence_failures():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "claim-required")
        _edit_json(fx.script_path, lambda script: script["lines"][0].update({"claim": "c-missing"}))
        _expect_error("HYPERFRAMES_CLAIM_REQUIRED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "source-missing")
        _edit_json(fx.claims_path, lambda doc: doc["claims"][0]["artifacts"].append("s-missing"))
        _expect_error("HYPERFRAMES_CLAIM_SOURCE_MISSING", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "unverified")
        _edit_json(fx.claims_path, lambda doc: doc["claims"][0].update({"quotes": ["not in source"]}))
        _expect_error("HYPERFRAMES_CLAIM_VERIFICATION_FAILED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "claim-id")
        _edit_spec(fx, lambda spec: spec.update({"claim_id": "c9"}))
        _expect_error("HYPERFRAMES_CLAIM_SOURCE_CHANGED", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "source-sha")
        _edit_spec(fx, lambda spec: spec.update({"source_sha256": {"s1": "0" * 64}}))
        _expect_error("HYPERFRAMES_CLAIM_SOURCE_CHANGED", _validate, fx, run=_fake_run())


def test_validate_rejects_context_hash_mismatch():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        _edit_spec(fx, lambda spec: spec.update({"context_sha256": "0" * 64}))
        _expect_error("HYPERFRAMES_CONTEXT_CHANGED", _validate, fx, run=_fake_run())


def test_validate_rejects_export_missing_hash_mismatch_path_type():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "missing")
        fx.export_path.unlink()
        _expect_error("HYPERFRAMES_INPUT_MISSING", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "hash")
        fx.export_path.write_bytes(fx.export_path.read_bytes() + b"-mutated")
        _expect_error("HYPERFRAMES_INPUT_HASH_MISMATCH", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "wrong-dir")
        wrong = fx.project / "script" / "export.mp4"
        wrong.parent.mkdir(parents=True, exist_ok=True)
        wrong.write_bytes(b"export-bytes")
        _edit_spec(fx, lambda spec: spec.update({
            "export": {"path": "script/export.mp4", "sha256": _sha_file(wrong)},
        }))
        _expect_error("HYPERFRAMES_EXPORT_PATH", _validate, fx, run=_fake_run())

        fx = make_project(Path(tmp) / "not-mp4")
        non_mp4 = fx.project / "motion" / "exports" / "clip.mov"
        non_mp4.write_bytes(b"mov-bytes")
        _edit_spec(fx, lambda spec: spec.update({
            "export": {"path": "motion/exports/clip.mov", "sha256": _sha_file(non_mp4)},
        }))
        _expect_error("HYPERFRAMES_MP4_REQUIRED", _validate, fx, run=_fake_run())


def test_validate_probe_failures_fail_closed():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        _expect_error("HYPERFRAMES_FFPROBE_FAILED", _validate, fx, run=_fake_run(probe_rc=1))

        audio_only = {"streams": [{"codec_type": "audio"}], "format": {"duration": "3.0"}, "frames": []}
        _expect_error(
            "HYPERFRAMES_VIDEO_ONLY_REQUIRED",
            _validate, fx, run=_fake_run(probe_payload=audio_only),
        )

        two_streams = _video_probe()
        two_streams["streams"].append({"codec_type": "audio"})
        _expect_error(
            "HYPERFRAMES_VIDEO_ONLY_REQUIRED",
            _validate, fx, run=_fake_run(probe_payload=two_streams),
        )

        attached = _video_probe()
        attached["streams"][0]["disposition"] = {"attached_pic": 1}
        _expect_error(
            "HYPERFRAMES_COVER_NOT_VIDEO",
            _validate, fx, run=_fake_run(probe_payload=attached),
        )

        anamorphic = _video_probe()
        anamorphic["streams"][0]["sample_aspect_ratio"] = "16:9"
        _expect_error(
            "HYPERFRAMES_NATIVE_DISPLAY_GEOMETRY_REQUIRED",
            _validate, fx, run=_fake_run(probe_payload=anamorphic),
        )

        rotated = _video_probe()
        rotated["streams"][0]["side_data_list"] = [{"rotation": 90}]
        _expect_error(
            "HYPERFRAMES_NATIVE_DISPLAY_GEOMETRY_REQUIRED",
            _validate, fx, run=_fake_run(probe_payload=rotated),
        )

        tagged = _video_probe()
        tagged["streams"][0]["tags"] = {"rotate": "90"}
        _expect_error(
            "HYPERFRAMES_NATIVE_DISPLAY_GEOMETRY_REQUIRED",
            _validate, fx, run=_fake_run(probe_payload=tagged),
        )


def test_validate_technical_gate_and_duration_mismatch():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "gate")
        wrong_size = _video_probe(width=1000)
        _expect_error("HYPERFRAMES_TECHNICAL_GATE", _validate, fx, run=_fake_run(probe_payload=wrong_size))

        fx = make_project(Path(tmp) / "duration", duration_s=5.0)
        _expect_error("HYPERFRAMES_DURATION_MISMATCH", _validate, fx, run=_fake_run())


def test_validate_decode_failure_and_input_changed_during_check():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "decode")
        _expect_error("HYPERFRAMES_DECODE_FAILED", _validate, fx, run=_fake_run(decode_rc=1))

        fx = make_project(Path(tmp) / "changed")

        def mutate_export():
            fx.export_path.write_bytes(fx.export_path.read_bytes() + b"-mutated")

        run = _fake_run(on_decode=mutate_export)
        _expect_error("HYPERFRAMES_INPUT_CHANGED_DURING_CHECK", _validate, fx, run=run)


def test_validate_uses_explicit_offline_probe_and_decode_commands():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        calls = []
        _validate(fx, run=_fake_run(calls=calls))
        assert len(calls) == 2
        probe_cmd, probe_timeout = calls[0]
        decode_cmd, decode_timeout = calls[1]
        assert probe_cmd[0] == "ffprobe"
        assert probe_timeout == 90
        assert "-protocol_whitelist" in probe_cmd and probe_cmd[probe_cmd.index("-protocol_whitelist") + 1] == "file,pipe"
        assert "-show_frames" in probe_cmd and "-show_streams" in probe_cmd and "-show_format" in probe_cmd
        assert probe_cmd[-1] == str(fx.export_path)
        assert decode_cmd[0] == "ffmpeg"
        assert decode_timeout == 120
        assert "-xerror" in decode_cmd and "-map" in decode_cmd and "-an" in decode_cmd
        assert str(fx.export_path) in decode_cmd


def test_receipt_name_validates_placement():
    assert hf.receipt_name("p1") == "receipts/hyperframes-p1.json"
    _expect_error("HYPERFRAMES_PLACEMENT_MISMATCH", hf.receipt_name, "bad/name")
    _expect_error("HYPERFRAMES_PLACEMENT_MISMATCH", hf.receipt_name, "a:b")
    _expect_error("HYPERFRAMES_PLACEMENT_MISMATCH", hf.receipt_name, "")


def test_import_clip_writes_receipt_and_registers_non_evidence_clip():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        result = _import_clip(fx)
        assert result["execution"]["state"] == "EXECUTED"
        assert result["execution"]["operation"] == "IMPORT_EXISTING"
        assert result["execution"]["reused"] is False
        assert result["receipt"] == hf.receipt_name(fx.placement_id)

        receipt_path = fx.project / result["receipt"]
        receipt = _load_json(receipt_path)
        assert receipt["import_schema"] == RECEIPT_SCHEMA
        assert receipt["production_ready"] is False
        assert receipt["runtime_render_verified"] is False
        assert receipt["publish_authorized"] is False
        assert receipt["generated"] is True
        assert receipt["evidence_capable"] is False
        assert receipt["human_review"] == "PENDING_FOUNDER_REVIEW"
        assert receipt["technical_qc"]["approved"] is True

        sidecar = _load_json(fx.export_path.with_name(fx.export_path.name + ".receipt.json"))
        assert sidecar == receipt

        registered = result["registered"]
        assert registered["evidence_capable"] is False
        assert registered["generated"] is True
        assert registered["gate_state"] == "PENDING_HUMAN_REVIEW"
        assert registered["logical"] == f"project://{fx.export_rel}"

        assets = _load_json(fx.assets_path)["assets"]
        rows = [row for row in assets if row.get("id") == fx.asset_id]
        assert len(rows) == 1
        entry = rows[0]
        assert entry["type"] == "GENERATED_VIDEO"
        assert entry["evidence_capable"] is False
        assert entry["generated"] is True
        assert entry["origin"] == "hyperframes local code render"
        assert entry["permission"] == "CREATED_BY_OWNER"
        assert entry["sha256"] == receipt["sha256"]
        assert entry["repo_path"] == (fx.project.relative_to(fx.repo) / fx.export_rel).as_posix()

        script_assets = _load_json(fx.project / "script" / "assets.json")["assets"]
        mapped = script_assets[fx.asset_id]
        assert mapped["path"] == f"project://{fx.export_rel}"
        assert mapped["sha256"] == receipt["sha256"]
        assert mapped["evidence_use"] == "VISUAL_SUPPORT"
        assert mapped["generated"] is True

        manifest = _load_json(fx.project / "work" / "m45" / "hyperframes-media-manifest.json")
        assert manifest["counts"]["by_gate_state"][fx.asset_id] == "PENDING_HUMAN_REVIEW"
        assert manifest["notes"]["production_ready"] is False
        assert manifest["notes"]["human_review"] == "PENDING_FOUNDER_REVIEW"
        assert manifest["notes"]["source"] == "hyperframes local clip render"
        envelope = [row for row in manifest["assets"] if row["asset_id"] == fx.asset_id][0]
        assert envelope["generated"] is True
        assert envelope["evidence_capable"] is False
        assert envelope["production_ready"] is False
        assert envelope["human_review"] == "PENDING_FOUNDER_REVIEW"
        assert envelope["sha256"] == receipt["sha256"]


def test_import_clip_is_idempotent_on_reimport():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        first = _import_clip(fx)
        first_receipt = (fx.project / first["receipt"]).read_bytes()
        second = _import_clip(fx)
        assert second["execution"]["state"] == "EXECUTED"
        assert second["receipt"] == first["receipt"]
        assert (fx.project / second["receipt"]).read_bytes() == first_receipt

        assets = _load_json(fx.assets_path)["assets"]
        assert len([row for row in assets if row.get("id") == fx.asset_id]) == 1
        assert len([row for row in assets if row.get("id") == fx.original_id]) == 1
        manifest = _load_json(fx.project / "work" / "m45" / "hyperframes-media-manifest.json")
        assert len([row for row in manifest["assets"] if row["asset_id"] == fx.asset_id]) == 1


def test_import_clip_rolls_back_own_writes_on_registration_failure():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        original_assets = fx.assets_path.read_bytes()
        sidecar = fx.export_path.with_name(fx.export_path.name + ".receipt.json")
        with mock.patch.object(hf, "register_generated_clip", side_effect=RuntimeError("boom")):
            _expect_error("boom", _import_clip, fx)
        assert not (fx.project / hf.receipt_name(fx.placement_id)).exists()
        assert not sidecar.exists()
        assert not (fx.project / "work" / "m45" / "hyperframes-media-manifest.json").exists()
        assert not (fx.project / "script" / "assets.json").exists()
        assert fx.assets_path.read_bytes() == original_assets


def test_import_clip_1024_requires_real_recording():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case", account=ACCOUNT_1024)
        _expect_error("HYPERFRAMES_MISSING_REAL_RECORDING", _import_clip, fx)
        assert not (fx.project / hf.receipt_name(fx.placement_id)).exists()
        assert not fx.export_path.with_name(fx.export_path.name + ".receipt.json").exists()


def test_verify_registered_accepts_matching_row():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        result = _import_clip(fx)
        receipt = _load_json(fx.project / result["receipt"])
        verified = hf.verify_registered(
            fx.project, fx.repo, _registered_row(fx), account_id=fx.account, run=None
        )
        assert verified == receipt


def test_verify_registered_rejects_identity_mismatch_and_missing_receipt():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "identity")
        _import_clip(fx)
        _expect_error(
            "HYPERFRAMES_RECEIPT_IDENTITY",
            hf.verify_registered,
            fx.project, fx.repo, _registered_row(fx, execution_receipt="receipts/other.json"),
            account_id=fx.account, run=None,
        )
        _expect_error(
            "HYPERFRAMES_RECEIPT_IDENTITY",
            hf.verify_registered,
            fx.project, fx.repo, _registered_row(fx, spec="motion/other.json"),
            account_id=fx.account, run=None,
        )
        _expect_error(
            "HYPERFRAMES_PLACEMENT_MISMATCH",
            hf.verify_registered,
            fx.project, fx.repo, _registered_row(fx, placement_id=""),
            account_id=fx.account, run=None,
        )

        fx = make_project(Path(tmp) / "missing")
        _import_clip(fx)
        (fx.project / hf.receipt_name(fx.placement_id)).unlink()
        _expect_error(
            "HYPERFRAMES_INPUT_MISSING",
            hf.verify_registered,
            fx.project, fx.repo, _registered_row(fx),
            account_id=fx.account, run=None,
        )


def test_verify_registered_rejects_mutated_export_composition_or_source():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "export")
        _import_clip(fx)
        fx.export_path.write_bytes(fx.export_path.read_bytes() + b"-mutated")
        _expect_error(
            "HYPERFRAMES_INPUT_HASH_MISMATCH",
            hf.verify_registered,
            fx.project, fx.repo, _registered_row(fx), account_id=fx.account, run=None,
        )

        fx = make_project(Path(tmp) / "composition")
        _import_clip(fx)
        html = fx.composition_dir / "index.html"
        html.write_text(html.read_text(encoding="utf-8") + "<!-- mutated -->", encoding="utf-8")
        _expect_error(
            "HYPERFRAMES_INPUT_HASH_MISMATCH",
            hf.verify_registered,
            fx.project, fx.repo, _registered_row(fx), account_id=fx.account, run=None,
        )

        fx = make_project(Path(tmp) / "source")
        _import_clip(fx)
        fx.source_path.write_text(fx.source_path.read_text(encoding="utf-8") + "extra", encoding="utf-8")
        _expect_error(
            "HYPERFRAMES_CLAIM_SOURCE_CHANGED",
            hf.verify_registered,
            fx.project, fx.repo, _registered_row(fx), account_id=fx.account, run=None,
        )

        fx = make_project(Path(tmp) / "original")
        _import_clip(fx)
        fx.original_path.write_bytes(fx.original_path.read_bytes() + b"-mutated")
        _expect_error(
            "HYPERFRAMES_SOURCE_ASSET_CHANGED",
            hf.verify_registered,
            fx.project, fx.repo, _registered_row(fx), account_id=fx.account, run=None,
        )


def test_verify_registered_rejects_stale_receipt_or_sidecar():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "receipt")
        _import_clip(fx)
        receipt_path = fx.project / hf.receipt_name(fx.placement_id)
        _edit_json(receipt_path, lambda receipt: receipt.update({"production_ready": True}))
        _expect_error(
            "HYPERFRAMES_RECEIPT_STALE",
            hf.verify_registered,
            fx.project, fx.repo, _registered_row(fx), account_id=fx.account, run=None,
        )

        fx = make_project(Path(tmp) / "sidecar")
        _import_clip(fx)
        sidecar_path = fx.export_path.with_name(fx.export_path.name + ".receipt.json")
        _edit_json(sidecar_path, lambda receipt: receipt.update({"production_ready": True}))
        _expect_error(
            "HYPERFRAMES_RECEIPT_STALE",
            hf.verify_registered,
            fx.project, fx.repo, _registered_row(fx), account_id=fx.account, run=None,
        )


def _plan_project(tmp) -> Path:
    project = (Path(tmp) / "proj").resolve()
    (project / "motion").mkdir(parents=True, exist_ok=True)
    return project


def test_planned_rows_reads_explicit_plan_and_filters_hyperframes():
    with tempfile.TemporaryDirectory() as tmp:
        project = _plan_project(tmp)
        _save_json(project / "motion" / "shot-plan.json", {
            "shots": [
                {"placement_id": "p1", "motion_backend": "hyperframes"},
                {"placement_id": "p2", "motion_backend": "remotion"},
                {"placement_id": "p3", "backend": "hyperframes"},
                {"placement_id": "p4"},
                {"placement_id": "p5", "motion_backend": "hyperframes"},
            ]
        })
        config = {"motion": {"backend": "remotion", "shot_plan": "motion/shot-plan.json"}}
        rows = hf.planned_rows(project, config)
        assert [row["placement_id"] for row in rows] == ["p1", "p3", "p5"]

        _save_json(project / "motion" / "shot-plan.json", {
            "shots": [
                {"id": "p1"},
                {"placement_id": "p2", "backend": "remotion"},
            ]
        })
        default_config = {"motion": {"backend": "hyperframes", "shot_plan": "motion/shot-plan.json"}}
        rows = hf.planned_rows(project, default_config)
        assert [row.get("id") for row in rows] == ["p1"]


def test_planned_rows_requires_explicit_plan_for_hyperframes_default():
    with tempfile.TemporaryDirectory() as tmp:
        project = _plan_project(tmp)
        _expect_error(
            "HYPERFRAMES_EXPLICIT_SHOT_PLAN_REQUIRED",
            hf.planned_rows,
            project,
            {"motion": {"backend": "hyperframes"}},
        )
        assert hf.planned_rows(project, {"motion": {"backend": "remotion"}}) == []
        assert hf.planned_rows(project, {}) == []


def test_planned_rows_rejects_corrupt_or_escaped_shot_plan():
    with tempfile.TemporaryDirectory() as tmp:
        project = _plan_project(tmp)
        plan = project / "motion" / "shot-plan.json"
        _save_json(plan, [])
        _expect_error(
            "HYPERFRAMES_JSON_OBJECT_REQUIRED", hf.planned_rows, project,
            {"motion": {"shot_plan": "motion/shot-plan.json"}},
        )
        _save_json(plan, {"shots": []})
        _expect_error(
            "HYPERFRAMES_EXPLICIT_SHOT_PLAN_REQUIRED", hf.planned_rows, project,
            {"motion": {"shot_plan": "motion/shot-plan.json"}},
        )
        _save_json(plan, {"shots": ["x"]})
        _expect_error(
            "HYPERFRAMES_EXPLICIT_SHOT_PLAN_REQUIRED", hf.planned_rows, project,
            {"motion": {"shot_plan": "motion/shot-plan.json"}},
        )
        plan.write_text("{broken", encoding="utf-8")
        _expect_raises(
            hf.planned_rows, project, {"motion": {"shot_plan": "motion/shot-plan.json"}},
        )

        plan.unlink()
        _expect_error(
            "HYPERFRAMES_INPUT_MISSING", hf.planned_rows, project,
            {"motion": {"shot_plan": "motion/shot-plan.json"}},
        )
        _expect_error(
            "VIDEO_TRANSACTION_UNSAFE_PATH", hf.planned_rows, project,
            {"motion": {"shot_plan": "../shot-plan.json"}},
        )
        _expect_error(
            "HYPERFRAMES_PATH_REQUIRED", hf.planned_rows, project,
            {"motion": {"shot_plan": "/absolute/shot-plan.json"}},
        )
        _expect_error(
            "HYPERFRAMES_PATH_REQUIRED", hf.planned_rows, project,
            {"motion": {"shot_plan": "C:/shot-plan.json"}},
        )
        _expect_error(
            "HYPERFRAMES_PATH_REQUIRED", hf.planned_rows, project,
            {"motion": {"shot_plan": "motion\\shot-plan.json"}},
        )


def test_planned_rows_rejects_bad_or_duplicate_placement():
    with tempfile.TemporaryDirectory() as tmp:
        project = _plan_project(tmp)
        plan = project / "motion" / "shot-plan.json"
        _save_json(plan, {"shots": [{"motion_backend": "hyperframes"}]})
        _expect_error(
            "HYPERFRAMES_PLACEMENT_MISMATCH", hf.planned_rows, project,
            {"motion": {"shot_plan": "motion/shot-plan.json"}},
        )
        _save_json(plan, {"shots": [{"id": 123, "motion_backend": "hyperframes"}]})
        _expect_error(
            "HYPERFRAMES_PLACEMENT_MISMATCH", hf.planned_rows, project,
            {"motion": {"shot_plan": "motion/shot-plan.json"}},
        )
        _save_json(plan, {"shots": [
            {"placement_id": "p1", "motion_backend": "hyperframes"},
            {"placement_id": "p1", "motion_backend": "hyperframes"},
        ]})
        _expect_error(
            "HYPERFRAMES_DUPLICATE_PLACEMENT", hf.planned_rows, project,
            {"motion": {"shot_plan": "motion/shot-plan.json"}},
        )


def test_delivery_authority_returns_current_digest_for_valid_import():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        prepared = _prepare_delivery(fx)
        authority = hf.delivery_authority(fx.project, fx.repo, prepared.config)
        assert authority["stage_sha256"] == _sha_file(prepared.stage_path)
        entry = authority["placements"][fx.placement_id]
        assert entry["fingerprint"] == prepared.receipt["fingerprint"]
        assert entry["sha256"] == prepared.receipt["sha256"]
        assert entry["receipt_sha256"] == _sha_file(prepared.receipt_path)


def test_delivery_authority_returns_none_without_planned_hyperframes_rows():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "case")
        config = {"account_slug": fx.account, "motion": {"backend": "remotion"}}
        assert hf.delivery_authority(fx.project, fx.repo, config) is None


def test_delivery_authority_fails_closed_when_composition_or_export_mutated():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "composition")
        prepared = _prepare_delivery(fx)
        html = fx.composition_dir / "index.html"
        html.write_text(html.read_text(encoding="utf-8") + "<!-- mutated -->", encoding="utf-8")
        _expect_error(
            "HYPERFRAMES_INPUT_HASH_MISMATCH",
            hf.delivery_authority, fx.project, fx.repo, prepared.config,
        )

        fx = make_project(Path(tmp) / "export")
        prepared = _prepare_delivery(fx)
        fx.export_path.write_bytes(fx.export_path.read_bytes() + b"-mutated")
        _expect_error(
            "HYPERFRAMES_INPUT_HASH_MISMATCH",
            hf.delivery_authority, fx.project, fx.repo, prepared.config,
        )


def test_delivery_authority_fails_closed_on_stale_stage_or_storyboard():
    with tempfile.TemporaryDirectory() as tmp:
        fx = make_project(Path(tmp) / "stage-state")
        prepared = _prepare_delivery(fx)
        _edit_json(prepared.stage_path, lambda stage: stage.update({"state": "BLOCKED"}))
        _expect_error(
            "HYPERFRAMES_MOTION_STAGE_STALE",
            hf.delivery_authority, fx.project, fx.repo, prepared.config,
        )

        fx = make_project(Path(tmp) / "stage-script")
        prepared = _prepare_delivery(fx)
        _edit_json(prepared.stage_path, lambda stage: stage.update({"script_sha256": "0" * 64}))
        _expect_error(
            "HYPERFRAMES_MOTION_STAGE_STALE",
            hf.delivery_authority, fx.project, fx.repo, prepared.config,
        )

        fx = make_project(Path(tmp) / "stage-shot")
        prepared = _prepare_delivery(fx)
        _edit_json(
            prepared.stage_path,
            lambda stage: stage["shots"][0].update({"asset_id": "other-asset"}),
        )
        _expect_error(
            "HYPERFRAMES_MOTION_STAGE_STALE",
            hf.delivery_authority, fx.project, fx.repo, prepared.config,
        )

        fx = make_project(Path(tmp) / "stage-missing")
        prepared = _prepare_delivery(fx)
        _edit_json(prepared.stage_path, lambda stage: stage.update({"shots": []}))
        _expect_error(
            "HYPERFRAMES_MOTION_STAGE_STALE",
            hf.delivery_authority, fx.project, fx.repo, prepared.config,
        )

        fx = make_project(Path(tmp) / "storyboard-size")
        prepared = _prepare_delivery(fx)
        _edit_json(prepared.storyboard_path, lambda doc: doc.update({"size": "1920x1080"}))
        _expect_error(
            "HYPERFRAMES_STORYBOARD_STALE",
            hf.delivery_authority, fx.project, fx.repo, prepared.config,
        )

        fx = make_project(Path(tmp) / "storyboard-video")
        prepared = _prepare_delivery(fx)

        def wrong_video(doc):
            doc["shots"][0]["video"] = "projects/other/motion/exports/clip.mp4"

        _edit_json(prepared.storyboard_path, wrong_video)
        _expect_error(
            "HYPERFRAMES_STORYBOARD_STALE",
            hf.delivery_authority, fx.project, fx.repo, prepared.config,
        )

        fx = make_project(Path(tmp) / "storyboard-duration")
        prepared = _prepare_delivery(fx)
        _edit_json(prepared.storyboard_path, lambda doc: doc["shots"][0].update({"duration_s": 9.0}))
        _expect_error(
            "HYPERFRAMES_STORYBOARD_STALE",
            hf.delivery_authority, fx.project, fx.repo, prepared.config,
        )

        fx = make_project(Path(tmp) / "storyboard-asset")
        prepared = _prepare_delivery(fx)
        _edit_json(prepared.storyboard_path, lambda doc: doc["shots"][0].update({"asset_id": "other"}))
        _expect_error(
            "HYPERFRAMES_STORYBOARD_STALE",
            hf.delivery_authority, fx.project, fx.repo, prepared.config,
        )


TESTS = [
    test_validate_accepts_declared_local_export_with_probe,
    test_validate_hash_only_revalidation_uses_previous_receipt,
    test_validate_hash_only_revalidation_rejects_missing_or_stale_previous,
    test_validate_rejects_wrong_schema_version_and_pin,
    test_validate_accepts_legacy_0_8_222_spec_from_the_original_approval,
    test_validate_refuses_an_unapproved_or_pending_import_runtime,
    test_committed_baseline_approves_the_import_pin_and_keeps_media_use_baseline,
    test_validate_requires_visual_support_and_self_authored_rights,
    test_validate_rejects_project_outside_trusted_workspace,
    test_validate_rejects_spec_path_escape_and_outside_motion,
    test_validate_rejects_composition_file_missing_or_hash_mismatch,
    test_validate_rejects_composition_path_escape_and_wrong_directory,
    test_validate_rejects_duplicate_and_unsupported_composition_inputs,
    test_validate_rejects_composition_rights_and_license_violations,
    test_validate_rejects_linklike_composition_input,
    test_validate_rejects_undeclared_inventory_and_missing_provenance,
    test_validate_rejects_account_target_and_placement_binding_errors,
    test_validate_rejects_source_asset_rights_change_and_collision,
    test_validate_rejects_claim_binding_and_evidence_failures,
    test_validate_rejects_context_hash_mismatch,
    test_validate_rejects_export_missing_hash_mismatch_path_type,
    test_validate_probe_failures_fail_closed,
    test_validate_technical_gate_and_duration_mismatch,
    test_validate_decode_failure_and_input_changed_during_check,
    test_validate_uses_explicit_offline_probe_and_decode_commands,
    test_receipt_name_validates_placement,
    test_import_clip_writes_receipt_and_registers_non_evidence_clip,
    test_import_clip_is_idempotent_on_reimport,
    test_import_clip_rolls_back_own_writes_on_registration_failure,
    test_import_clip_1024_requires_real_recording,
    test_verify_registered_accepts_matching_row,
    test_verify_registered_rejects_identity_mismatch_and_missing_receipt,
    test_verify_registered_rejects_mutated_export_composition_or_source,
    test_verify_registered_rejects_stale_receipt_or_sidecar,
    test_planned_rows_reads_explicit_plan_and_filters_hyperframes,
    test_planned_rows_requires_explicit_plan_for_hyperframes_default,
    test_planned_rows_rejects_corrupt_or_escaped_shot_plan,
    test_planned_rows_rejects_bad_or_duplicate_placement,
    test_delivery_authority_returns_current_digest_for_valid_import,
    test_delivery_authority_returns_none_without_planned_hyperframes_rows,
    test_delivery_authority_fails_closed_when_composition_or_export_mutated,
    test_delivery_authority_fails_closed_on_stale_stage_or_storyboard,
]


def main() -> int:
    discovered = sorted(
        name for name, value in globals().items()
        if name.startswith("test_") and callable(value)
    )
    listed = [fn.__name__ for fn in TESTS]
    if sorted(listed) != discovered:
        missing = sorted(set(discovered) - set(listed))
        extra = sorted(set(listed) - set(discovered))
        raise SystemExit(f"test registry mismatch: missing={missing} extra={extra}")
    failures = []
    for fn in TESTS:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback

            failures.append((fn.__name__, exc))
            print(f"FAIL {fn.__name__}: {type(exc).__name__}: {exc}")
            traceback.print_exc()
        else:
            print(f"PASS {fn.__name__}")
    print(f"\n{len(TESTS) - len(failures)} passed, {len(failures)} failed, {len(TESTS)} total")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
