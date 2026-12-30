#!/usr/bin/env python3
"""Engine registry, engine-neutral shot spec and unified receipts (Issue #550).

Offline: the only real render is Pillow frames piped to ffmpeg (skipped when
either is absent). HyperFrames is exercised only through its BLOCKED path so
the suite never needs Node, Chrome or the CLI.
Run: python tests/test_engine_registry.py
"""
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.media import animation_backend as ab  # noqa: E402
from contentops.media import engine_registry as reg  # noqa: E402
from contentops.media import shot_engine  # noqa: E402
from contentops.media.engine_registry import (  # noqa: E402
    EngineError, EngineSpec,
)
from contentops.workflow import motion_backend  # noqa: E402
from process_utils import hidden_run  # noqa: E402

BUILTINS = ("huashu-art-motion", "huashu-motion", "remotion", "manim",
            "motion-canvas", "hyperframes", "pillow-ffmpeg", "easel", "ffmpeg")


def _spec(**overrides):
    payload = {
        "shot_id": "probe-01",
        "start_ms": 0,
        "duration_ms": 600,
        "width": 320,
        "height": 480,
        "fps": 30,
        "text": {"kicker": "X超玩 · 测试", "headline": "排第二要等多久？",
                 "subtext": "单处理位 FIFO 模型"},
        "data": {"panel_title": "证据", "rows": [["一号", "4 秒"], ["二号", "等 3 秒"]],
                 "bars": [{"label": "4s", "value": 4}, {"label": "5s", "value": 5}]},
        "caption_events": [{"start_ms": 0, "end_ms": 600, "text": "同一份 shot spec"}],
        "palette": {"bg": "#0F1117", "surface": "#161B26", "ink": "#F1F5F9",
                    "sub": "#94A3B8", "accent": "#38BDF8", "accent2": "#1E293B"},
        "safe_area": {"top_pct": 6, "bottom_pct": 14, "left_pct": 8, "right_pct": 8},
        "visual_goal": "one causal frame",
        "evidence_refs": ["project://sources/replay.json"],
    }
    payload.update(overrides)
    return payload


def test_registry_lists_builtin_engines_and_every_probe_is_data():
    names = reg.registered_names(ROOT)
    for name in BUILTINS:
        assert name in names, name
    for row in reg.probe_all(ROOT):
        assert set(row) >= {"engine", "available", "version", "runtime_facts", "note"}
        assert isinstance(row["available"], bool), row
        assert isinstance(row["runtime_facts"], dict), row
    assert reg.probe("pillow-ffmpeg", ROOT)["available"] in (True, False)
    try:
        reg.probe("no-such-engine", ROOT)
    except EngineError as exc:
        assert exc.code == "ENGINE_UNKNOWN"
    else:
        raise AssertionError("unknown engine probe must raise ENGINE_UNKNOWN")


def test_unknown_name_is_engine_unknown_not_a_dna_conflict():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        accounts = repo / "config" / "accounts"
        accounts.mkdir(parents=True)
        (accounts / "demo.json").write_text(json.dumps({
            "visual": {"motion": {"motion_profile": {"backend": "huashu-art-motion"}}},
        }), encoding="utf-8")
        project = Path(tmp) / "project"
        project.mkdir()
        (project / "project.yaml").write_text(
            "id: unknown\naccount_slug: demo\nmotion:\n  backend: not-registered\n",
            encoding="utf-8")
        try:
            motion_backend.resolve_motion_backend(project, repo)
        except ValueError as exc:
            assert "ENGINE_UNKNOWN" in str(exc), str(exc)
        else:
            raise AssertionError("an unregistered engine must fail as ENGINE_UNKNOWN")
        assert "MOTION_DNA_CONFLICT" not in motion_backend.resolve_motion_backend.__doc__


def test_account_dna_is_recorded_but_never_selects_and_explicit_wins():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        accounts = repo / "config" / "accounts"
        accounts.mkdir(parents=True)
        (accounts / "demo.json").write_text(json.dumps({
            "visual": {"motion": {"motion_profile": {"backend": "huashu-art-motion"}}},
        }), encoding="utf-8")
        project = Path(tmp) / "project"
        project.mkdir()
        yaml_path = project / "project.yaml"
        yaml_path.write_text("id: unset\naccount_slug: demo\n", encoding="utf-8")

        unset = motion_backend.resolve_motion_backend(project, repo)
        assert unset["effective_backend"] is None, unset
        assert unset["source"] == "unset", unset
        assert unset["dna_motion_recorded"] == "huashu-art-motion", unset

        # An explicit project engine that disagrees with the DNA profile is
        # honoured; the old MOTION_DNA_CONFLICT refusal is gone.
        yaml_path.write_text(
            "id: explicit\naccount_slug: demo\nmotion:\n  backend: huashu-motion\n",
            encoding="utf-8")
        chosen = motion_backend.resolve_motion_backend(project, repo)
        assert chosen["effective_backend"] == "huashu-motion", chosen
        assert chosen["source"] == "project_config", chosen

        yaml_path.write_text("id: intent\naccount_slug: demo\n", encoding="utf-8")
        by_intent = motion_backend.resolve_motion_backend(
            project, repo, intent={"account_slug": "demo", "motion_backend": "manim"})
        assert by_intent["effective_backend"] == "manim", by_intent
        assert by_intent["source"] == "intent", by_intent

        explicit_none = motion_backend.resolve_motion_backend(
            project, repo, intent={"account_slug": "demo", "motion_backend": "none"})
        assert explicit_none["disabled"] is True, explicit_none
        assert explicit_none["source"] == "explicit_none", explicit_none


def test_register_engine_extends_the_choice_without_touching_code():
    spec = EngineSpec("demo-engine", "clip", "external", "shot-spec",
                      "scripts/engine_render.py", "0.1", probe_key="external")
    reg.register_engine(spec)
    try:
        assert reg.is_registered("demo-engine")
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "project.yaml").write_text(
                "id: ext\nmotion:\n  backend: demo-engine\n", encoding="utf-8")
            decision = motion_backend.resolve_motion_backend(project, ROOT)
            assert decision["effective_backend"] == "demo-engine", decision
        # The registry decides whether the name exists; the per-shot-type map
        # still decides which shot types an engine can render.
        known = ab.select_backend(account_id=ab.ACCOUNT_FUTURE, shot_type="math",
                                  explicit="demo-engine", readiness={"demo-engine": True})
        assert known["code"] == "INCOMPATIBLE_BACKEND", known
        unknown = ab.select_backend(account_id=ab.ACCOUNT_FUTURE, shot_type="math",
                                    explicit="ghost-engine", readiness={"ghost-engine": True})
        assert unknown["code"] == "ENGINE_UNKNOWN", unknown
    finally:
        reg.unregister_engine("demo-engine")
    assert not reg.is_registered("demo-engine")


def test_external_declaration_loads_from_config_engines():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "config" / "engines").mkdir(parents=True)
        (root / "scripts").mkdir()
        (root / "scripts" / "engine_render.py").write_text("# declared entry\n", encoding="utf-8")
        (root / "config" / "engines" / "demo.json").write_text(json.dumps({
            "name": "declared-engine", "contract": "shot-spec",
            "entry": "scripts/engine_render.py", "version": "9.9",
        }), encoding="utf-8")
        try:
            assert "declared-engine" in reg.registered_names(root)
            row = reg.probe("declared-engine", root)
            assert row["available"] is True, row
            assert row["version"] == "9.9", row
        finally:
            reg.unregister_engine("declared-engine")


def test_shot_spec_validation_is_strict_and_engine_neutral():
    spec = shot_engine.validate_shot_spec(_spec())
    assert spec["schema"] == shot_engine.SHOT_SPEC_SCHEMA
    assert spec["palette"]["bg"] == "#0F1117"
    assert "engine" not in json.dumps(spec).lower()
    for broken, expected in (
        (_spec(shot_id=""), "shot_id"),
        (_spec(duration_ms=10), "duration_ms"),
        (_spec(text={"headline": ""}), "headline"),
        (_spec(caption_events=[{"start_ms": 0, "end_ms": 9999, "text": "x"}]), "caption_events"),
        (_spec(palette={"bg": "red"}), "palette"),
        (_spec(assets=[{"id": "a", "path": "D:/secret/a.png"}]), "project-relative"),
    ):
        try:
            shot_engine.validate_shot_spec(broken)
        except EngineError as exc:
            assert exc.code == "SHOT_SPEC_INVALID" and expected in exc.detail, (expected, exc.detail)
        else:
            raise AssertionError(f"invalid spec accepted: {expected}")


def test_pillow_ffmpeg_renders_any_valid_shot_spec_with_a_unified_receipt():
    import shutil
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("skip: ffmpeg/ffprobe absent")
        return
    try:
        import PIL  # noqa: F401
    except Exception:  # noqa: BLE001
        print("skip: Pillow absent")
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        spec_path = root / "shot.json"
        spec_path.write_text(json.dumps(_spec(), ensure_ascii=False), encoding="utf-8")
        out_dir = root / "out"
        proc = hidden_run([sys.executable, str(ROOT / "scripts" / "engine_render.py"),
                           "--engine", "pillow-ffmpeg", "--spec", str(spec_path),
                           "--out-dir", str(out_dir), "--json"],
                          check=False, timeout=300)
        assert proc.returncode == 0, proc.stderr or proc.stdout
        payload = json.loads(proc.stdout)
        assert payload["execution"]["state"] == "EXECUTED", payload
        receipt = payload["receipt"]
        assert receipt["schema"] == reg.RECEIPT_SCHEMA
        assert receipt["engine"] == "pillow-ffmpeg"
        assert receipt["contract"] == "shot-spec"
        assert receipt["output"]["frames"] == 18, receipt["output"]
        assert receipt["output"]["duration_ms"] == 600
        assert receipt["production_ready"] is False
        assert receipt["publish_authorized"] is False
        video = out_dir / receipt["output"]["file"]
        assert video.is_file()
        assert hashlib.sha256(video.read_bytes()).hexdigest() == receipt["output"]["sha256"]
        for key in ("engine_version", "inputs_sha256", "command", "timing", "warnings"):
            assert key in receipt, key
        assert not any(":\\" in part or part.startswith("\\\\") for part in receipt["command"]), \
            receipt["command"]
        saved = json.loads((out_dir / (video.stem + ".receipt.json")).read_text(encoding="utf-8"))
        assert saved == receipt


def test_same_command_blocks_a_missing_hyperframes_runtime_instead_of_substituting():
    with tempfile.TemporaryDirectory() as tmp:
        spec_path = Path(tmp) / "shot.json"
        spec_path.write_text(json.dumps(_spec(), ensure_ascii=False), encoding="utf-8")
        env = {key: value for key, value in os.environ.items()
               if key not in {"CONTENTOPS_HYPERFRAMES_CLI", "HYPERFRAMES_CLI"}}
        from process_utils import hidden_popen  # noqa: F401 - policy import check
        import subprocess
        creation = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "engine_render.py"),
             "--engine", "hyperframes", "--spec", str(spec_path),
             "--out-dir", str(Path(tmp) / "out"), "--json"],
            capture_output=True, text=True, timeout=120, env=env,
            creationflags=creation)
        assert proc.returncode == 2, proc.stdout + proc.stderr
        payload = json.loads(proc.stdout)
        assert payload["execution"]["state"] == "BLOCKED", payload
        assert "RUNTIME_MISSING" in payload["execution"]["error"], payload
        assert payload["receipt"] is None


def test_post_shot_engine_selection_accepts_any_registered_engine():
    import m5_production
    assert m5_production._select_motion_backend({"backend": "hyperframes"}, None) == "hyperframes"
    assert m5_production._select_motion_backend({"backend": "pillow-ffmpeg"}, "remotion") == "pillow-ffmpeg"
    try:
        m5_production._select_motion_backend({"backend": "other"}, None)
    except m5_production.M5Blocked as exc:
        assert "unsupported motion backend 'other'" in str(exc)
    else:
        raise AssertionError("unknown engine accepted")


TESTS = [
    test_registry_lists_builtin_engines_and_every_probe_is_data,
    test_unknown_name_is_engine_unknown_not_a_dna_conflict,
    test_account_dna_is_recorded_but_never_selects_and_explicit_wins,
    test_register_engine_extends_the_choice_without_touching_code,
    test_external_declaration_loads_from_config_engines,
    test_shot_spec_validation_is_strict_and_engine_neutral,
    test_pillow_ffmpeg_renders_any_valid_shot_spec_with_a_unified_receipt,
    test_same_command_blocks_a_missing_hyperframes_runtime_instead_of_substituting,
    test_post_shot_engine_selection_accepts_any_registered_engine,
]


def main():
    for test in TESTS:
        test()
        print(f"[ok] {test.__name__}")
    print(f"All {len(TESTS)} engine registry tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
