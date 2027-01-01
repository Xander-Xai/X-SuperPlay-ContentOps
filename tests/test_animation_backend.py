"""Animation clip backend: selection, account rules, and receipt bounds.

Run: python tests/test_animation_backend.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.media import animation_backend as ab  # noqa: E402
from animation_render import _registered_recording, _trusted_recording, _stage_recording_public, render  # noqa: E402


def _payload_sha(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def _json_writer(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _no_render(*_args, **_kwargs):
    raise AssertionError("renderer must not run")


PALETTE = {"bg": "#F4F2ED", "ink": "#18232B", "accent": "#087FA6", "surface": "#FFFFFF"}
READY = {"remotion": True}


def test_missing_account_is_blocked():
    result = ab.select_backend(account_id="", shot_type="annotation", readiness=READY)
    assert result["state"] == "BLOCKED"
    assert result["code"] == "ACCOUNT_REQUIRED"
    assert result["publish_authorized"] is False


def test_unknown_account_is_blocked():
    result = ab.select_backend(account_id="x-superplay-english", shot_type="annotation",
                               readiness=READY)
    assert result["code"] == "UNKNOWN_ACCOUNT"


def test_explicit_backend_is_not_silently_replaced():
    result = ab.select_backend(
        account_id=ab.ACCOUNT_FUTURE, shot_type="architecture", explicit="remotion",
        readiness={"remotion": False}, purpose="production",
    )
    assert result["code"] == "RUNTIME_NOT_READY"
    assert result["substituted"] is False
    assert result["backend"] is None


def test_retired_fallback_never_substitutes_for_unready_remotion():
    result = ab.select_backend(
        account_id=ab.ACCOUNT_FUTURE, shot_type="architecture", explicit="remotion",
        readiness={"remotion": False, "manim": True, "motion-canvas": True},
        declared_fallbacks=("manim", "motion-canvas"), purpose="production",
    )
    assert result["code"] == "RUNTIME_NOT_READY"
    assert result["substituted"] is False


def test_math_does_not_silently_become_remotion():
    result = ab.select_backend(
        account_id=ab.ACCOUNT_FUTURE, shot_type="math", explicit="manim",
        readiness={"manim": True, "remotion": True},
        declared_fallbacks=("remotion",), purpose="production",
    )
    assert result["code"] == "UNSUPPORTED_BACKEND"
    assert result["substituted"] is False
    auto = ab.select_backend(
        account_id=ab.ACCOUNT_FUTURE, shot_type="math", explicit=None,
        readiness={"remotion": True}, purpose="production")
    assert auto["state"] == "BLOCKED" and auto["backend"] is None


def test_future_intelligence_refuses_a_desktop_recording():
    result = ab.select_backend(
        account_id=ab.ACCOUNT_FUTURE, shot_type="architecture", explicit="remotion",
        readiness=READY, input_kind="desktop_recording", purpose="production",
    )
    assert result["code"] == "RECORDING_FORBIDDEN"


def test_plan_clip_rejects_template_backend_mismatch():
    dna = json.loads((ROOT / "config" / "accounts"
                      / f"{ab.ACCOUNT_FUTURE}.json").read_text(encoding="utf-8"))
    for template, wrong_backend in (
        ("annotation", "manim"),
        ("annotation", "motion-canvas"),
    ):
        try:
            ab.plan_clip(
                account_id=ab.ACCOUNT_FUTURE, template=template,
                placement_id="p1", asset_id="a1", duration_s=4,
                props={"title": "x", "left_label": "a", "right_label": "b", "callout": "c"},
                backend=wrong_backend,
            )
        except ab.AnimationError as exc:
            assert exc.code == "UNSUPPORTED_BACKEND", exc.code
        else:
            raise AssertionError("template accepted a retired backend")


def test_1024_production_without_recording_is_blocked():
    result = ab.select_backend(
        account_id=ab.ACCOUNT_1024, shot_type="annotation", explicit="remotion",
        readiness=READY, purpose="production", has_real_recording=False,
    )
    assert result["code"] == "MISSING_REAL_RECORDING"
    gate = ab.production_gate(account_id=ab.ACCOUNT_1024, has_real_recording=False)
    assert gate["state"] == "BLOCKED"
    assert gate["production_ready"] is False


def test_1024_test_render_can_be_selected_and_stays_non_evidence():
    result = ab.select_backend(
        account_id=ab.ACCOUNT_1024, shot_type="annotation", explicit="remotion",
        readiness=READY, purpose="test",
    )
    assert result["state"] == "SELECTED"
    assert result["counts_as_real_recording"] is False
    assert result["evidence_capable"] is False
    assert result["execution_authorized"] is False


def test_future_intelligence_vector_clip_is_technical_only():
    result = ab.select_backend(
        account_id=ab.ACCOUNT_FUTURE, shot_type="architecture", explicit="remotion",
        readiness=READY, purpose="production",
    )
    assert result["backend"] == "remotion"
    gate = ab.production_gate(account_id=ab.ACCOUNT_FUTURE, has_real_recording=False)
    assert gate["code"] == "EXPLANATORY_CLIP"
    assert gate["publish_authorized"] is False


def test_receipt_rejects_a_host_path_and_marks_generated():
    try:
        ab.build_receipt(
            project_id="demo", account_id=ab.ACCOUNT_FUTURE, placement_id="s1",
            asset_id="a1", backend="remotion", template="rag_flow",
            output_path="C:/Temp/clip.mp4", sha256="a" * 64, probe={},
            purpose="test", source_spec="project://motion/spec.json",
            version=ab.REMOTION_VERSION,
        )
    except ab.AnimationError as exc:
        assert exc.code == "PATH"
    else:
        raise AssertionError("host path was accepted")
    receipt = ab.build_receipt(
        project_id="demo", account_id=ab.ACCOUNT_FUTURE, placement_id="s1",
        asset_id="a1", backend="remotion", template="rag_flow",
        output_path="project://assets/generated/remotion/a1.mp4", sha256="ab" * 32,
        probe={"width": 1080, "height": 1920, "codec_name": "h264", "has_audio": False},
        purpose="test", source_spec="project://motion/spec.json",
        version=ab.REMOTION_VERSION,
    )
    assert receipt["generated"] is True
    assert receipt["evidence_capable"] is False
    assert receipt["counts_as_real_recording"] is False
    assert receipt["source_kind"] == "vector_animation"
    assert receipt["production_ready"] is False


def test_unknown_skill_is_not_an_execution_grant():
    missing = ab.resolve_skill("not-a-skill", ab.REMOTION_SKILLS)
    assert missing["code"] == "UNKNOWN_SKILL"
    found = ab.resolve_skill("remotion-render", ["remotion-render"])
    assert found["state"] == "DISCOVERED"
    assert found["execution_authorized"] is False


def test_version_mismatch_and_missing_runtime_are_blocked():
    mismatch = ab.preflight("remotion", {"node": True, "ffmpeg": True, "browser": True,
                                         "node_modules": True, "pinned_version": "9.9.9"})
    assert mismatch["code"] == "VERSION_MISMATCH"
    missing = ab.preflight("remotion", {"node": False, "ffmpeg": True, "browser": True,
                                        "node_modules": False, "pinned_version": ab.REMOTION_VERSION})
    assert missing["code"] == "RUNTIME_MISSING"
    canvas = ab.preflight("motion-canvas", {"node": True, "ffmpeg": True, "headless_export": False})
    assert canvas["code"] == "UNSUPPORTED_BACKEND"


def test_plan_requires_parameters():
    try:
        ab.plan_clip(account_id=ab.ACCOUNT_FUTURE, template="rag_flow", placement_id="s1",
                     asset_id="a1", props={"nodes": ["only-one"], "palette": PALETTE})
    except ab.AnimationError as exc:
        assert exc.code == "PROPS"
    else:
        raise AssertionError("a one-node flow was accepted")
    plan = ab.plan_clip(
        account_id=ab.ACCOUNT_1024, template="annotation", placement_id="s1", asset_id="a1",
        props={"title": "裁切", "left_label": "无关窗口", "right_label": "证据区域",
               "callout": "只留结论", "palette": PALETTE},
    )
    assert plan["composition"] == "AnnotationCard"
    assert plan["counts_as_real_recording"] is False


def test_m5_accepts_remotion_and_still_rejects_an_unknown_name():
    from contentops.workflow import m5_account_dna
    assert m5_account_dna._select_motion_backend({"backend": "remotion"}, None) == "remotion"
    try:
        m5_account_dna._select_motion_backend({}, "art-motion")
    except RuntimeError:
        pass
    else:
        raise AssertionError("retired alias art-motion was accepted")
    try:
        m5_account_dna._select_motion_backend({"backend": "manim"}, "remotion")
    except RuntimeError as exc:
        assert "unsupported motion backend" in str(exc)
    else:
        raise AssertionError("unknown backend was accepted")


def test_m5_dispatches_an_explicit_remotion_shot_to_the_clip_adapter():
    from contentops.workflow.m5_motion_stage import stage_motion
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        plan_path = project / "motion" / "plan.json"
        plan_path.parent.mkdir()
        plan_path.write_text(json.dumps({"shots": [{
            "id": "line-1",
            "asset_id": "clip-1",
            "spec": "motion/rag.json",
            "source_asset_id": "src-1",
            "backend": "remotion",
            "purpose": "test",
        }]}), encoding="utf-8")
        commands = []

        def fake_run(command, **_options):
            commands.append(command)
            payload = {"execution": {"state": "EXECUTED", "reused": False,
                                     "adapter_receipt": "project://receipts/animation-clip-1.json"}}
            return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

        cfg = {"motion": {"backend": "remotion", "shot_plan": "motion/plan.json"}}
        _seed_motion_preflight(project, cfg)
        result = stage_motion(
            project, cfg,
            {"lines": [{"id": "line-1", "asset_id": "src-1"}]},
            require_copy_review=False, repo_root=ROOT, blocked_error=ValueError,
            write_json=_json_writer, payload_sha256=_payload_sha,
            declared_motion_none=lambda *_: False,
            select_motion_backend=lambda shot, default: default,
            hidden_run=fake_run, python_executable=lambda: sys.executable,
        )
    assert result["state"] == "OK"
    assert result["backend"] == "remotion"
    joined = " ".join(commands[0])
    assert "animation_render.py" in joined
    assert "huashu_motion" not in joined
    assert "--purpose" in commands[0] and "test" in commands[0]


def _seed_motion_preflight(project: Path, config: dict) -> None:
    import json
    from contentops.workflow import motion_backend

    decision = motion_backend.resolve_motion_backend(project, ROOT, config=config)
    path = project / "receipts" / "m5-preflight.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": "contentops.m5-preflight/v1", "state": "READY",
                                "checks": {"motion_backend": decision}}), encoding="utf-8")


def test_m5_does_not_auto_plan_huashu_for_a_clip_backend():
    from contentops.workflow.m5_motion_stage import stage_motion
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        cfg = {"motion": {"backend": "remotion"}}
        _seed_motion_preflight(project, cfg)
        try:
            stage_motion(
                project, cfg,
                {"lines": [{"id": "line-1", "asset_id": "src-1"}]},
                require_copy_review=False, repo_root=ROOT, blocked_error=ValueError,
                write_json=_json_writer, payload_sha256=_payload_sha,
                declared_motion_none=lambda *_: False,
                select_motion_backend=lambda shot, default: default,
                hidden_run=_no_render, python_executable=lambda: sys.executable,
            )
        except ValueError as exc:
            assert "shot_plan" in str(exc)
        else:
            raise AssertionError("remotion fell through to the Huashu auto-plan")


def test_current_account_dna_brand_palette_wins_over_legacy_motion_profile():
    for account in (ab.ACCOUNT_1024, ab.ACCOUNT_FUTURE):
        dna = json.loads((ROOT / "config" / "accounts" / f"{account}.json").read_text(encoding="utf-8"))
        palette = ab.palette_from_dna(dna)
        assert palette["bg"] == "#0F1117"
        assert palette["accent"] == "#38BDF8"
    dna = json.loads((ROOT / "config" / "accounts" / f"{ab.ACCOUNT_1024}.json").read_text(encoding="utf-8"))
    props = {"title": "x", "left_label": "a", "right_label": "b", "callout": "c",
             "palette": {"bg": "#ffffff", "accent": "#000000", "ink": "#000000"}}
    props = {"title": "x", "left_label": "a", "right_label": "b", "callout": "c",
             "palette": {"bg": "#ffffff", "accent": "#000000", "ink": "#000000"}}
    spec = {"template": "annotation", "duration_s": 4, "props": props}
    effective = ab.palette_from_dna(dna)
    from animation_render import _composition_props
    rendered = _composition_props(spec, "test", effective)
    assert rendered["palette"]["bg"] == effective["bg"]
    assert rendered["palette"]["accent"] == effective["accent"]
    assert effective["bg"] == "#0F1117" and effective["accent"] == "#38BDF8"


def test_browser_probe_rejects_dead_wrapper_timeout_and_nonbrowser_output():
    import animation_render as ar
    from subprocess import TimeoutExpired
    from unittest import mock

    assert not ar._browser_has_version(None)
    with mock.patch.object(sys, "platform", "linux"), mock.patch.object(ar, "hidden_run") as run:
        for code, product, expected in (
            (127, "Chromium 158.0.8127.2", False),
            (0, "", False),
            (0, "158.0.8127.2", False),
            (0, "unrelated tool 158.0.8127.2", False),
            (0, "Chromium 158.0.8127.2", True),
            (0, "Google Chrome for Testing 123.0.1234.12", True),
        ):
            run.return_value = SimpleNamespace(returncode=code, stdout=product, stderr="local diagnostics")
            assert ar._browser_has_version("browser") is expected
            run.assert_called_with(["browser", "--version"], timeout=5)
        for exc in (OSError("unusable"), TimeoutExpired("browser", 5)):
            run.side_effect = exc
            assert not ar._browser_has_version("browser")


def test_windows_gui_browser_version_check_does_not_start_user_browser():
    import animation_render as ar
    from unittest import mock

    with mock.patch.object(sys, "platform", "win32"), mock.patch.object(ar, "hidden_run") as run:
        run.return_value = SimpleNamespace(returncode=0, stdout="Microsoft Edge 150.0.1.2")
        assert ar._browser_has_version("msedge.exe")
        args, kwargs = run.call_args
        assert args[0][0] == "powershell.exe" and "msedge.exe" not in args[0]
        assert kwargs["env"]["CONTENTOPS_PROBE_EXE"] == "msedge.exe"
        run.return_value = SimpleNamespace(returncode=0, stdout="Chromium 158.0.8127.2")
        assert ar._browser_has_version("chrome-headless-shell.exe")
        run.assert_called_with(["chrome-headless-shell.exe", "--version"], timeout=5)


def test_installed_runtime_cli_and_core_must_match_lock():
    import animation_render
    from unittest import mock

    lock = json.loads((ROOT / "extensions/animation-remotion/package-lock.json").read_text(encoding="utf-8"))
    assert lock["packages"]["node_modules/remotion"]["version"] == ab.REMOTION_VERSION
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "package-lock.json").write_text(json.dumps(lock), encoding="utf-8")
        cli = root / "node_modules/@remotion/cli/remotion-cli.js"
        core = root / "node_modules/remotion/package.json"
        cli.parent.mkdir(parents=True)
        core.parent.mkdir(parents=True)
        cli.write_text("", encoding="utf-8")
        with mock.patch.object(animation_render, "REMOTION_ROOT", root), \
             mock.patch.object(animation_render, "CLI", cli), \
             mock.patch.object(animation_render, "_which", return_value=True), \
             mock.patch.object(animation_render, "_browser_has_version", return_value=True), \
             mock.patch.object(animation_render, "hidden_run") as run:
            for cli_version, core_version, expected in (
                (ab.REMOTION_VERSION, ab.REMOTION_VERSION, "READY"),
                ("0.0.0", ab.REMOTION_VERSION, "VERSION_MISMATCH"),
                (ab.REMOTION_VERSION, "0.0.0", "VERSION_MISMATCH"),
                (ab.REMOTION_VERSION, None, "VERSION_MISMATCH"),
            ):
                core.write_text(json.dumps({"version": core_version}), encoding="utf-8")
                run.return_value = SimpleNamespace(returncode=0, stdout=cli_version, stderr="")
                probe = animation_render.environment_probe("remotion")
                assert probe["pinned_version"] == ab.REMOTION_VERSION
                assert probe["installed_cli_version"] == cli_version
                assert probe["installed_core_version"] == core_version
                assert ab.preflight("remotion", probe)["code"] == expected
            cli.unlink()
            probe = animation_render.environment_probe("remotion")
            assert probe["installed_cli_version"] is None
            assert ab.preflight("remotion", probe)["code"] == "RUNTIME_MISSING"


def test_recording_public_staging_is_project_contained_private_and_hash_verified():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp) / "project"
        project.mkdir()
        source = project / "assets" / "recording.mp4"
        source.parent.mkdir()
        source.write_bytes(b"verified recording bytes")
        digest = __import__("hashlib").sha256(source.read_bytes()).hexdigest()
        first_handle, first_public, first_relative = _stage_recording_public(project, source, digest)
        second_handle, second_public, second_relative = _stage_recording_public(project, source, digest)
        try:
            assert first_public != second_public
            assert first_relative == second_relative
            assert first_relative.startswith("recordings/")
            assert (first_public / first_relative).read_bytes() == source.read_bytes()
            assert not first_relative.startswith("file:")
            assert first_public.parent == (project / "work" / "animation").resolve()
        finally:
            first_handle.cleanup()
            second_handle.cleanup()
        assert not first_public.exists() and not second_public.exists()


def test_recording_public_staging_rejects_hash_mismatch_and_path_escape():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp) / "project"
        project.mkdir()
        outside = Path(temp) / "outside.mp4"
        outside.write_bytes(b"outside")
        digest = __import__("hashlib").sha256(outside.read_bytes()).hexdigest()
        for source, expected in ((outside, digest), (outside, "0" * 64)):
            try:
                _stage_recording_public(project, source, expected)
            except ValueError:
                pass
            else:
                raise AssertionError("outside or mismatched recording was staged")


def test_recording_mark_composition_receives_only_public_relative_video_path():
    from animation_render import _composition_props
    spec = {"template": "recording_mark", "duration_s": 3,
            "props": {"title": "t", "note": "n", "box": {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4}}}
    payload = _composition_props(spec, "test", PALETTE, video="recordings/abc.mp4", source_in_seconds=0.5)
    assert payload["video"] == "recordings/abc.mp4"
    assert not payload["video"].startswith(("file:", "/", "C:"))
    assert payload["sourceInSeconds"] == 0.5


def test_recording_public_staging_applies_only_the_declared_crop_before_exposure():
    from unittest import mock
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp) / "project"
        project.mkdir()
        source = project / "recordings" / "source.mp4"
        source.parent.mkdir()
        source.write_bytes(b"source movie bytes")
        digest = __import__("hashlib").sha256(source.read_bytes()).hexdigest()
        commands = []

        def fake_ffmpeg(command, **_kwargs):
            commands.append(command)
            Path(command[-1]).write_bytes(b"cropped sanitized movie")
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        with mock.patch("animation_render.hidden_run", side_effect=fake_ffmpeg):
            handle, public, relative = _stage_recording_public(
                project, source, digest, crop={"x": 12, "y": 34, "width": 320, "height": 480},
            )
        try:
            command = commands[0]
            assert "crop=320:480:12:34" in command[command.index("-vf") + 1]
            staged = public / relative
            assert staged.read_bytes() == b"cropped sanitized movie"
            assert staged.read_bytes() != source.read_bytes()
            assert Path(command[command.index("-i") + 1]) == source.resolve()
            assert str(staged) == command[-1]
        finally:
            handle.cleanup()


def test_clip_rejects_path_like_asset_ids():
    for asset_id in ("../outside", "nested/name", r"nested\name", "/absolute", "C:escape", ".."):
        try:
            ab.plan_clip(account_id=ab.ACCOUNT_FUTURE, template="annotation", placement_id="p1",
                         asset_id=asset_id, duration_s=4,
                         props={"title": "t", "left_label": "a", "right_label": "b",
                                "callout": "c", "palette": PALETTE})
        except ab.AnimationError:
            pass
        else:
            raise AssertionError(f"path-like asset ID accepted: {asset_id!r}")


def test_trusted_recording_uses_real_intake_without_mutating_project():
    from unittest import mock
    import hashlib
    import contentops.media.recording_intake as recording_intake
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        source = project / "recording.mp4"
        source.write_bytes(b"recording")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        asset = {"id": "screen-1", "type": "recording", "origin": "SELF_CAPTURED",
                 "permission": "SELF_CAPTURED_CROPPED", "evidence_capable": True,
                 "crop": {"x": 0, "y": 0, "width": 100, "height": 100},
                 "source_ref": "capture-1", "repo_path": "fixture", "sha256": digest,
                 "claim_ids": ["claim-1"]}
        (project / "sources").mkdir()
        (project / "sources/assets.json").write_text(json.dumps({
            "schema": recording_intake.MANIFEST_SCHEMA, "assets": [asset]}), encoding="utf-8")
        (project / "sources/source-refs.json").write_text(json.dumps({"refs": [
            {"id": "capture-1", "permission": "CREATED_BY_OWNER"}]}), encoding="utf-8")
        policy = {"declared": True, "slug": ab.ACCOUNT_1024,
                  "manual_recording": "ALLOWED_CROPPED", "evidence_mode": ""}
        probe = {"format": {"duration": "5"}, "streams": [{"codec_type": "video",
                 "width": 200, "height": 200, "codec_name": "h264"}]}
        before = (project / "sources/assets.json").read_bytes()
        with mock.patch("contentops.paths.resolve_label", return_value=source), \
             mock.patch.object(recording_intake, "trusted_project_root", return_value=project), \
             mock.patch.object(recording_intake, "account_policy", return_value=policy), \
             mock.patch.object(recording_intake, "_default_probe", return_value=probe):
            result = _trusted_recording(project, "screen-1")
        assert result is not None and result["validated_sha256"] == digest
        assert (project / "sources/assets.json").read_bytes() == before
        assert not (project / "receipts").exists()


def test_motion_check_receipt_omits_host_paths():
    from animation_render import _safe_motion_check
    safe = _safe_motion_check({"state": "TECHNICALLY_CHECKED", "path": r"D:\\private\\project\\clip.mp4",
                               "duration_s": 4.0})
    assert safe == {"state": "TECHNICALLY_CHECKED", "duration_s": 4.0}


def test_registered_recording_needs_crop_source_permission_and_hash(tmp=None):
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "sources").mkdir()
        asset = {"id": "screen-1", "type": "recording", "origin": "SELF_CAPTURED",
                 "permission": "SELF_CAPTURED_CROPPED", "evidence_capable": True,
                 "crop": {"x": 0, "y": 0, "width": 100, "height": 100},
                 "source_ref": "capture-1", "repo_path": "screen.mp4", "sha256": "a" * 64}
        (project / "sources" / "assets.json").write_text(json.dumps({"assets": [asset]}), encoding="utf-8")
        (project / "sources" / "source-refs.json").write_text(json.dumps({"refs": [{
            "id": "capture-1", "permission": "CREATED_BY_OWNER",
        }]}), encoding="utf-8")
        assert _registered_recording(project, "screen-1") is not None
        asset.pop("crop")
        (project / "sources" / "assets.json").write_text(json.dumps({"assets": [asset]}), encoding="utf-8")
        assert _registered_recording(project, "screen-1") is None


def test_renderer_never_trusts_shot_has_real_recording_true():
    from unittest import mock
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "motion").mkdir()
        (project / "sources").mkdir()
        (project / "motion" / "spec.json").write_text(json.dumps({
            "backend": "remotion", "template": "annotation", "shot_type": "annotation",
            "duration_s": 4,
            "props": {"title": "t", "left_label": "a", "right_label": "b", "callout": "c"},
        }), encoding="utf-8")
        (project / "sources" / "assets.json").write_text(json.dumps({"assets": []}), encoding="utf-8")
        out = []
        with mock.patch("animation_render._emit", side_effect=lambda payload, code: out.append(payload) or code):
            result = render(project, Path("motion/spec.json"), placement_id="p1", asset_id="a1",
                            account_id=ab.ACCOUNT_1024, purpose="production")
        assert result == 1
        assert out[0]["decision"]["code"] == "MISSING_REAL_RECORDING"


def test_future_annotation_production_is_not_blocked_by_1024_recording_gate():
    from unittest import mock
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "motion").mkdir()
        (project / "sources").mkdir()
        (project / "motion" / "spec.json").write_text(json.dumps({
            "backend": "remotion", "template": "annotation", "shot_type": "annotation",
            "duration_s": 4,
            "props": {"title": "t", "left_label": "a", "right_label": "b", "callout": "c"},
        }), encoding="utf-8")
        (project / "sources" / "assets.json").write_text(json.dumps({"assets": []}), encoding="utf-8")
        out = []
        with mock.patch("animation_render._emit", side_effect=lambda payload, code: out.append(payload) or code), \
                mock.patch("animation_render.environment_probe", return_value={"ready": False}), \
                mock.patch("animation_render.skill_readiness", return_value=False):
            result = render(project, Path("motion/spec.json"), placement_id="p1", asset_id="a1",
                            account_id=ab.ACCOUNT_FUTURE, purpose="production")
        assert result == 1
        assert out[0]["decision"]["code"] != "MISSING_REAL_RECORDING"
        assert out[0]["decision"]["code"] == "RUNTIME_NOT_READY"


def test_render_refuses_final_segment_before_creating_work_dirs():
    from unittest import mock
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp) / "final" / "project"
        (project / "motion").mkdir(parents=True)
        (project / "sources").mkdir()
        (project / "motion" / "spec.json").write_text(json.dumps({
            "backend": "remotion", "template": "annotation", "shot_type": "annotation",
            "duration_s": 4,
            "props": {"title": "t", "left_label": "a", "right_label": "b", "callout": "c"},
        }), encoding="utf-8")
        (project / "sources" / "assets.json").write_text(
            json.dumps({"assets": []}), encoding="utf-8")
        with mock.patch("animation_render.environment_probe",
                        return_value={"ready": True}), \
                mock.patch("animation_render.skill_readiness", return_value=True), \
                mock.patch("animation_render._browser", return_value=None):
            try:
                render(project, Path("motion/spec.json"), placement_id="p1",
                       asset_id="a1", account_id=ab.ACCOUNT_FUTURE,
                       purpose="production")
            except ab.AnimationError as exc:
                assert exc.code == "ANIMATION_FINAL_PATH_FORBIDDEN", exc.code
            else:
                raise AssertionError("render into a final/ path was not refused")
        assert not (project / "work").exists()
        assert not (project / "assets" / "generated").exists()


def test_future_intelligence_rejects_recording_mark_input():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "motion").mkdir()
        (project / "motion" / "spec.json").write_text(json.dumps({
            "backend": "remotion", "template": "recording_mark", "shot_type": "recording_mark",
            "duration_s": 4,
            "props": {"recording_asset_id": "screen-1", "title": "t", "note": "n",
                      "box": {"x": 0.1, "y": 0.1, "w": 0.4, "h": 0.3}},
        }), encoding="utf-8")
        out = []
        from unittest import mock
        with mock.patch("animation_render._emit", side_effect=lambda payload, code: out.append(payload) or code):
            result = render(project, Path("motion/spec.json"), placement_id="p1", asset_id="a1",
                            account_id=ab.ACCOUNT_FUTURE, purpose="production")
        assert result == 1
        assert out[0]["decision"]["code"] == "ACCOUNT_TEMPLATE_FORBIDDEN"


def test_recording_mark_plan_requires_registered_input_reference():
    try:
        ab.plan_clip(account_id=ab.ACCOUNT_1024, template="recording_mark", placement_id="p1",
                     asset_id="a1", duration_s=4,
                     props={"title": "重点", "note": "区域", "recording_asset_id": "screen-1",
                            "box": {"x": 0.1, "y": 0.1, "w": 0.5, "h": 0.5},
                            "palette": ab.palette_from_dna(json.loads((ROOT / "config" / "accounts" / f"{ab.ACCOUNT_1024}.json").read_text(encoding="utf-8")))})
    except ab.AnimationError as exc:
        raise AssertionError(str(exc))
    try:
        ab.plan_clip(account_id=ab.ACCOUNT_1024, template="recording_mark", placement_id="p1",
                     asset_id="a1", duration_s=4,
                     props={"title": "重点", "note": "区域", "box": {"x": 0, "y": 0, "w": 1, "h": 1},
                            "palette": {"bg": "#0F1117", "ink": "#ffffff", "accent": "#38BDF8"}})
    except ab.AnimationError as exc:
        assert exc.code == "PROPS"
    else:
        raise AssertionError("recording mark without an asset id was accepted")


def test_palette_comes_from_account_dna_not_a_hardcoded_brand():
    dna = {"visual": {"motion": {"motion_profile": {"palette": {
        "bg": "#111111", "ink": "#eeeeee", "accent": "#ff00aa",
    }}}}}
    palette = ab.palette_from_dna(dna)
    assert palette["accent"] == "#ff00aa"


def test_title_card_contract_drops_evidence_fields_and_requires_hook():
    dna = json.loads((ROOT / "config" / "accounts" / f"{ab.ACCOUNT_1024}.json").read_text(encoding="utf-8"))
    palette = ab.palette_from_dna(dna)
    props = {"conflict": "看起来跑通了，其实是假的", "stakes": "前 3 秒给出冲突",
             "kicker": "AI 工具实测", "claim": "C-01", "source_refs": ["repo://x.md"],
             "palette": palette}
    plan = ab.plan_clip(account_id=ab.ACCOUNT_1024, template="title_card", placement_id="p1",
                        asset_id="title-1", duration_s=3, props=props)
    assert plan["composition"] == "TitleCard"
    assert plan["counts_as_real_recording"] is False
    assert "claim" not in plan["props"] and "source_refs" not in plan["props"]
    for missing in ("conflict", "stakes"):
        try:
            ab.plan_clip(account_id=ab.ACCOUNT_1024, template="title_card", placement_id="p1",
                         asset_id="title-1", props={"palette": palette, "conflict": "x", "stakes": "y",
                                                    **{missing: ""}})
        except ab.AnimationError as exc:
            assert exc.code == "PROPS"
        else:
            raise AssertionError(f"title_card accepted empty {missing}")


def test_title_card_composition_uses_dna_problem_colour_not_a_shot_prop():
    from animation_render import _composition_props
    dna = json.loads((ROOT / "config" / "accounts" / f"{ab.ACCOUNT_1024}.json").read_text(encoding="utf-8"))
    palette = ab.palette_from_dna(dna)
    palette["problem"] = "#C84D42"
    spec = {"template": "title_card", "duration_s": 3,
            "props": {"conflict": "c", "stakes": "s", "problem": "#FFFFFF"}}
    out = _composition_props(spec, "test", palette)
    assert out["palette"]["problem"] == "#C84D42"
    assert out["palette"]["bg"] == "#0F1117"
    assert out["palette"]["accent"] == "#38BDF8"
    assert "测试用途" in out["testBanner"]


def test_clip_fingerprint_invalidates_on_dna_params_source_and_version():
    base = dict(account_id=ab.ACCOUNT_1024, template="title_card", placement_id="p1",
                asset_id="a1", purpose="test", duration_s=3.0,
                props={"conflict": "c", "stakes": "s"}, dna={"v": 1},
                source_digests=["a" * 64], version=ab.REMOTION_VERSION)
    original = ab.clip_fingerprint(**base)
    assert original == ab.clip_fingerprint(**base)
    assert ab.clip_fingerprint(**{**base, "dna": {"v": 2}}) != original
    assert ab.clip_fingerprint(**{**base, "props": {"conflict": "changed"}}) != original
    assert ab.clip_fingerprint(**{**base, "source_digests": ["b" * 64]}) != original
    assert ab.clip_fingerprint(**{**base, "version": "0.0.0"}) != original
    assert ab.clip_fingerprint(**{**base, "purpose": "production"}) != original
    assert ab.clip_fingerprint(**{**base, "template_digest": "a" * 64}) != original


def test_trusted_cache_hit_requires_identity_bytes_and_qc():
    from animation_render import _trusted_cache_hit
    from unittest import mock
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        output = root / "clip.mp4"
        sidecar = root / "clip.mp4.receipt.json"
        payload = {"fingerprint": "fp-1", "output_sha256": "abc123",
                   "output": {"output_sha256": "abc123"}}
        sidecar.write_text(json.dumps(payload), encoding="utf-8")
        with mock.patch("animation_render._sha256", return_value="abc123"), \
             mock.patch("animation_render._ffprobe", return_value={}), \
             mock.patch("animation_render.check_motion_sample",
                        return_value={"state": "TECHNICALLY_CHECKED"}):
            assert _trusted_cache_hit(sidecar, output, "fp-1", "a1") is None  # no output file
            output.write_bytes(b"video")
            hit = _trusted_cache_hit(sidecar, output, "fp-1", "a1")
            assert hit and hit["receipt_name"] == "animation-a1.json"
            assert _trusted_cache_hit(sidecar, output, "fp-2", "a1") is None  # identity mismatch
        with mock.patch("animation_render._sha256", return_value="different"), \
             mock.patch("animation_render._ffprobe", return_value={}), \
             mock.patch("animation_render.check_motion_sample",
                        return_value={"state": "TECHNICALLY_CHECKED"}):
            assert _trusted_cache_hit(sidecar, output, "fp-1", "a1") is None  # byte mismatch
        with mock.patch("animation_render._sha256", return_value="abc123"), \
             mock.patch("animation_render._ffprobe", return_value={}), \
             mock.patch("animation_render.check_motion_sample",
                        return_value={"state": "FAILED"}):
            assert _trusted_cache_hit(sidecar, output, "fp-1", "a1") is None  # QC mismatch


def test_hook_visual_contract_comes_from_dna_and_is_bounded():
    for account in (ab.ACCOUNT_1024, ab.ACCOUNT_FUTURE):
        dna = json.loads((ROOT / "config" / "accounts" / f"{account}.json").read_text(encoding="utf-8"))
        contract = ab.hook_visual_contract(dna)
        assert contract["max_chars_per_line"] == 18
        assert contract["margin_v_px"] == 120
        assert abs(contract["side_margin_ratio"] - 0.07) < 1e-9
        assert contract["font"] == "Noto Sans CJK SC"
        assert "bounce" in contract["forbidden_effects"]
    # A malformed/hostile DNA value cannot blow up the safe zone or line length.
    hostile = ab.hook_visual_contract({"visual": {"caption_style": {
        "max_chars_per_line": 100000, "size_px": 900,
        "safe_zone": {"margin_v_px": -50, "side_margin_ratio": 5},
    }}})
    assert hostile["max_chars_per_line"] <= 40
    assert hostile["margin_v_px"] >= 0 and hostile["side_margin_ratio"] <= 0.25


def test_title_card_rejects_oversized_hook_and_strips_visual_overrides():
    dna = json.loads((ROOT / "config" / "accounts" / f"{ab.ACCOUNT_1024}.json").read_text(encoding="utf-8"))
    palette = ab.palette_from_dna(dna)
    base = {"conflict": "短标题", "stakes": "说明", "palette": palette,
            "font_size_px": 500, "margin_v_px": 0, "effect": "bounce"}
    plan = ab.plan_clip(account_id=ab.ACCOUNT_1024, template="title_card", placement_id="p1",
                        asset_id="a1", duration_s=3, props=base, dna=dna)
    assert "font_size_px" not in plan["props"] and "margin_v_px" not in plan["props"]
    assert "effect" not in plan["props"]
    assert plan["props"]["hook_contract"]["max_chars_per_line"] == 18
    too_long = {"conflict": "冲突" * 40, "stakes": "说明", "palette": palette}
    try:
        ab.plan_clip(account_id=ab.ACCOUNT_1024, template="title_card", placement_id="p1",
                     asset_id="a1", duration_s=3, props=too_long, dna=dna)
    except ab.AnimationError as exc:
        assert exc.code == "DNA_VISUAL"
    else:
        raise AssertionError("oversized hook was accepted")


def test_title_card_production_ignores_caller_test_banner():
    from animation_render import _composition_props
    dna = json.loads((ROOT / "config" / "accounts" / f"{ab.ACCOUNT_FUTURE}.json").read_text(encoding="utf-8"))
    palette = ab.palette_from_dna(dna)
    spec = {"template": "title_card", "duration_s": 3,
            "props": {"conflict": "c", "stakes": "s", "test_banner": "伪造测试标记",
                      "hook_contract": ab.hook_visual_contract(dna)}}
    production = _composition_props(spec, "production", palette)
    assert production["testBanner"] == "", production
    test = _composition_props(spec, "test", palette)
    assert test["testBanner"] == "伪造测试标记"  # a test render may carry a test banner
    assert test["visualContract"]["max_chars_per_line"] == 18


def test_capability_matrix_covers_all_backends_without_granting_execution():
    matrix = ab.capability_matrix(ROOT)
    assert matrix["schema"] == ab.CAPABILITY_SCHEMA
    expected = set(ab.KNOWN_BACKENDS) | {"remotion-three"}
    assert set(matrix["backends"]) == expected
    for name, row in matrix["backends"].items():
        assert row["is_compositor"] is False, name
        assert row["execution_authorized"] is False, name
        assert row["publish_authorized"] is False, name
        assert row["production_ready"] is False, name
        assert row["output_contract"] == ab.SCHEMA, name
        assert row["render_entry"], name
        assert set(row["accounts"]) == set(ab.VIDEO_ACCOUNTS), name


def test_capability_matrix_locks_are_read_but_never_promote_verification():
    matrix = ab.capability_matrix(ROOT)
    remotion = matrix["backends"]["remotion"]
    assert remotion["lock_present"] is True
    assert remotion["runtime_version"] == ab.REMOTION_VERSION
    # Reading a lock file is not render evidence.
    assert remotion["render_verified"] is False
    assert remotion["state"] in {"IMPLEMENTED_NOT_VERIFIED", "BLOCKED"}
    three = matrix["backends"]["remotion-three"]
    assert three["render_entry"] == remotion["render_entry"]
    assert three["is_compositor"] is False
    assert "technical_3d_explainer" in three["templates"]


def test_capability_matrix_verification_requires_receipt_backed_evidence():
    partial = ab.capability_matrix(ROOT, render_evidence={
        "remotion": {"verified_at": "2026-11-17", "sha256": "a" * 64},
    })
    assert partial["backends"]["remotion"]["render_verified"] is False
    full = ab.capability_matrix(ROOT, render_evidence={
        "remotion": {"verified_at": "2026-11-17", "sha256": "a" * 64,
                     "receipt": "project://receipts/remotion-clip.json"},
    })
    assert full["backends"]["remotion"]["render_verified"] is True
    assert full["backends"]["remotion"]["state"] == "VERIFIED"
    # A currently blocking gate outranks a historical receipt.
    blocked = ab.capability_matrix(ROOT, render_evidence={
        "remotion": {"verified_at": "2026-11-17", "sha256": "a" * 64,
                     "receipt": "project://receipts/remotion-clip.json"},
    }, block_state={"remotion": "RUNTIME_MISSING"})
    assert blocked["backends"]["remotion"]["state"] == "BLOCKED"
    for retired in ("manim", "motion-canvas", "huashu-art-motion", "huashu-motion"):
        assert retired not in full["backends"]


def test_ordered_flow_focus_contract_and_renderer_props():
    from animation_render import _composition_props
    dna={"brand":{"palette":{"base":"#0F1117","surface":"#F9FBFA","ink":"#202B31","accent":"#38BDF8"}}}
    def plan(props):
        return ab.plan_clip(account_id=ab.ACCOUNT_FUTURE, template="rag_flow",
                            backend="remotion", placement_id="s1", asset_id="clip",
                            duration_s=4, props={**props, "palette":ab.palette_from_dna(dna)}, dna=dna)
    valid={"title":"三方合并","nodes":["Base","Ours","Theirs"],"focus_notes":["基线","本侧","另一侧"],
           "focus_weights":[1,2,1]}
    result=plan(valid)
    actual=_composition_props(result, "test", ab.palette_from_dna(dna))
    assert actual["focusNotes"] == valid["focus_notes"]
    assert actual["focusWeights"] == valid["focus_weights"]
    assert result["focus_review"]["visual_comprehension_verified"] is False
    for malformed in ({"focus_weights":[1,0,1]}, {"focus_notes":["wrong"]},
                      {"nodes":["x"]*9}, {"nodes":["A", {"fake":"B"}]},
                      {"caption":{"raw":"invalid"}}, {"caption":"过"*73}):
        try:
            plan({**valid,**malformed})
        except ab.AnimationError:
            pass
        else:
            raise AssertionError("invalid or over-dense focus plan was accepted")


def test_retired_engines_are_absent_from_backend_contract():
    from contentops.media.animation_backend import CLIP_BACKENDS
    assert CLIP_BACKENDS == ("remotion",)
    assert not hasattr(ab, "HUASHU_BACKENDS")
    assert set(ab.KNOWN_BACKENDS) == {"remotion"}
    for retired_template in ("math_formula_reveal", "animated_system_graph", "agent_state_machine"):
        assert retired_template not in ab.TEMPLATES
    for eng in ("manim", "motion-canvas", "huashu-art-motion", "huashu-motion", "art-motion"):
        for shot in ("annotation", "math", "architecture"):
            sel = ab.select_backend(
                account_id=ab.ACCOUNT_FUTURE, shot_type=shot, explicit=eng,
                readiness={eng: True, "remotion": True})
            assert sel["state"] == "BLOCKED" and sel["code"] == "UNSUPPORTED_BACKEND", sel
            assert sel["substituted"] is False
        try:
            ab.plan_clip(account_id=ab.ACCOUNT_FUTURE, template="title_card",
                         placement_id="P-1", asset_id="a1", props={"palette": PALETTE},
                         backend=eng)
        except ab.AnimationError as exc:
            assert exc.code == "UNSUPPORTED_BACKEND", (eng, exc.code)
        else:
            raise AssertionError(f"plan_clip accepted retired backend {eng}")
        pf = ab.preflight(eng, {"node": True, "ffmpeg": True, "manim": True})
        assert pf["state"] == "BLOCKED" and pf["code"] == "UNSUPPORTED_BACKEND"
    matrix = ab.capability_matrix(ROOT)
    assert set(matrix["backends"].keys()) == {"remotion", "remotion-three"}


def test_motion_backend_rejects_retired_engines_and_allows_remotion_and_none():
    from contentops.workflow import motion_backend
    with tempfile.TemporaryDirectory() as td:
        proj = Path(td)
        for eng in ("huashu-art-motion", "huashu-motion", "manim", "motion-canvas"):
            (proj / "project.yaml").write_text(f"id: demo\nmotion:\n  backend: {eng}\n", encoding="utf-8")
            try:
                motion_backend.resolve_motion_backend(proj, ROOT)
            except ValueError:
                pass
            else:
                raise AssertionError(f"resolve_motion_backend accepted retired {eng}")
        (proj / "project.yaml").write_text("id: demo\nmotion:\n  backend: remotion\n", encoding="utf-8")
        rem = motion_backend.resolve_motion_backend(proj, ROOT)
        assert rem["effective_backend"] == "remotion" and rem["disabled"] is False
        (proj / "project.yaml").write_text("id: demo\nmotion:\n  backend: none\n", encoding="utf-8")
        non = motion_backend.resolve_motion_backend(proj, ROOT)
        assert non["disabled"] is True and non["effective_backend"] is None


def test_native_visual_report_and_preflight_need_no_huashu_runtime():
    from contentops.media import visual_gate
    from contentops.workflow import m5_preflight
    ok = visual_gate.evaluate_visual_report(
        {"status": "PASS", "summary": {"total_samples": 10, "black_frames": 0, "extraction_failures": 0}},
        frame_sampling_valid=True)
    assert ok["state"] == "PASS" and ok["gate_light"] == "green"
    assert ok["production_ready"] is False and ok["publish_authorized"] is False
    assert ok["human_review"] == "PENDING_FOUNDER_REVIEW"
    assert visual_gate.evaluate_visual_report(
        {"status": "PASS", "summary": {"extraction_failures": 4}}, frame_sampling_valid=False)["state"] == "BLOCKED"
    assert visual_gate.evaluate_visual_report(
        {"status": "WARN"}, frame_sampling_valid=True)["state"] == "WARN"
    assert visual_gate.evaluate_visual_report(
        {"status": "FAIL"}, frame_sampling_valid=True)["state"] == "FAIL"

    import inspect
    src = inspect.getsource(m5_preflight)
    assert "huashu_runtime" not in src and "find_runtime" not in src
    pf = m5_preflight.evaluate_preflight(ROOT)
    assert pf["state"] == "READY", pf
    assert "huashu_runtime" not in pf["checks"]
    assert pf["production_ready"] is False


TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
            print(f"ok   {test.__name__}")
        except Exception as exc:  # noqa: BLE001 - the runner reports, it does not hide
            import traceback
            failures += 1
            print(f"FAIL {test.__name__}: {exc}")
            traceback.print_exc()
    total = len(TESTS)
    print(f"{total - failures}/{total} ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
