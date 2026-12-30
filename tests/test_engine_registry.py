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
        "evidence_refs": ["project://projects/e2e-fi-fifo-evidence/sources/replay.json"],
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
        # The gate's selectable set is read at call time, so an engine
        # registered after import is selectable without a code change.
        import production_gates
        assert "demo-engine" in production_gates.motion_choices()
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
        proc = hidden_run(
            [sys.executable, str(ROOT / "scripts" / "engine_render.py"),
             "--engine", "hyperframes", "--spec", str(spec_path),
             "--out-dir", str(Path(tmp) / "out"), "--json"],
            env=env, check=False, timeout=120)
        assert proc.returncode == 2, (proc.stdout or "") + (proc.stderr or "")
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


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_normal_entry_renders_one_shot_spec_through_motion_stage_to_storyboard():
    """stage_motion -> engine_render -> generated_clip -> stage_storyboard.

    Two engines receive the same project-relative shot spec. HyperFrames is
    exercised when its runtime env is present; pillow-ffmpeg always runs when
    ffmpeg and Pillow exist.
    """
    import shutil
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("skip: ffmpeg/ffprobe absent")
        return
    try:
        import PIL  # noqa: F401
    except Exception:  # noqa: BLE001
        print("skip: Pillow absent")
        return
    import m5_production
    engines = ["pillow-ffmpeg"]
    if os.environ.get("CONTENTOPS_HYPERFRAMES_CLI") and os.environ.get("CONTENTOPS_GSAP_FILE"):
        engines.append("hyperframes")
    if os.environ.get("CONTENTOPS_REMOTION_ROOT"):
        os.environ.setdefault("CONTENTOPS_REMOTION_BROWSER",
                              "C:/Program Files/Google/Chrome/Application/chrome.exe")
        engines.append("remotion-film")
    for engine in engines:
        temp = tempfile.mkdtemp(dir=ROOT / "projects")
        try:
            project = Path(temp) / "e2e-shot-film"
            for folder in ("script", "sources", "receipts", "motion"):
                (project / folder).mkdir(parents=True)
            (project / "project.yaml").write_text(
                "id: e2e-shot-film\naccount_slug: demo-round2\n"
                f"motion:\n  backend: {engine}\n  shot_plan: motion/plan.json\n",
                encoding="utf-8")
            spec = _spec(shot_id=f"film-{engine}", duration_ms=1500, width=320, height=480,
                         caption_events=[{"start_ms": 0, "end_ms": 1500, "text": "同一份 shot spec"}])
            _write_json(project / "motion" / "L1.json", spec)
            _write_json(project / "motion" / "plan.json", {"shots": [
                {"placement_id": "L1", "asset_id": "motion-a", "spec": "motion/L1.json"}]})
            _write_json(project / "sources" / "assets.json", {"schema": "contentops.m5-assets/v1", "assets": []})
            script = {"lines": [{"id": "L1", "asset_id": "source", "motion_asset_id": "motion-a",
                                 "narration": "同一份 shot spec 走正常入口。"}]}
            narration = {"duration_s": 1.5, "lines": [{"line_id": "L1", "start": 0.0, "duration": 1.5}]}
            cfg = {"account_slug": "demo-round2", "motion": {"backend": engine, "shot_plan": "motion/plan.json"}}
            from contentops.workflow import motion_backend
            decision = motion_backend.resolve_motion_backend(project, ROOT, config=cfg)
            _write_json(project / "receipts" / "m5-preflight.json", {
                "schema": "contentops.m5-preflight/v1", "state": "READY",
                "checks": {"motion_backend": decision}})
            result = m5_production.stage_motion(project, cfg, script, require_copy_review=False,
                                                narration=narration)
            assert result["state"] == "OK", result
            receipt = json.loads((project / "receipts" / "motion-stage.json").read_text(encoding="utf-8"))
            row = receipt["shots"][0]
            assert row["backend"] == engine and row["execution_state"] == "EXECUTED", row
            assert row["execution_receipt"]["output"]["frames"] == 45, row["execution_receipt"]["output"]
            video = project / "assets" / "generated" / engine / "motion-a.mp4"
            assert video.is_file(), video
            asset_rows = json.loads((project / "sources" / "assets.json").read_text(encoding="utf-8"))["assets"]
            registered = next(item for item in asset_rows if item["id"] == "motion-a")
            assert registered["generated"] is True and registered["evidence_capable"] is False
            assert registered["repo_path"].endswith(f"assets/generated/{engine}/motion-a.mp4")
            assert (project / "work" / "m45" / f"{engine}-media-manifest.json").is_file()
            # The storyboard stage consumes the registered asset (no missing-asset block).
            assets = m5_production.stage_assets(project)
            m5_production.stage_storyboard(project, cfg, script, narration, {}, assets)
            board = json.loads((project / "script" / "storyboard.json").read_text(encoding="utf-8"))
            assert board["shots"][0]["asset_id"] == "motion-a", board["shots"]
            print(f"[ok] normal entry {engine}: spec -> motion stage -> registration -> storyboard")
        finally:
            shutil.rmtree(temp, ignore_errors=True)


def test_evidence_binding_blocks_a_misbound_measurement():
    """A reading that does not match the measurement record never renders."""
    record_rel = "projects/e2e-fi-fifo-evidence/sources/replay.json"
    good = {"ref": "project://" + record_rel, "crop_xywh": [72, 365, 930, 785],
            "sample_wh": [228, 194],
            "boundaries": [{"frame": 126, "first": 12.9646, "second": 4.9288}]}
    spec = shot_engine.validate_shot_spec(_spec(data={"rows": [], "measurement": good}))
    # A deliberately fabricated measurement file proves the comparison is real.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        record = root / "measurement.json"
        record.write_text(json.dumps({
            "crop_xywh": [72, 365, 930, 785], "sample_wh": [228, 194],
            "boundaries": [{"frame": 126, "first": 12.9646, "second": 4.9288},
                           {"frame": 378, "first": 15.5141, "second": 0.0}]}), encoding="utf-8")
        ok = dict(good, ref="project://measurement.json")
        binding = shot_engine.validate_evidence(
            shot_engine.validate_shot_spec(_spec(evidence_refs=["project://measurement.json"],
                                                 data={"rows": [], "measurement": ok})), root)
        assert binding["measurement"]["frames"] == [126], binding
        wrong = dict(good, ref="project://measurement.json",
                     boundaries=[{"frame": 126, "first": 12.9646, "second": 0.0}])
        try:
            shot_engine.validate_evidence(
                shot_engine.validate_shot_spec(_spec(evidence_refs=["project://measurement.json"],
                                                     data={"rows": [], "measurement": wrong})), root)
        except EngineError as exc:
            assert exc.code == "EVIDENCE_MISMATCH" and "frame 126" in exc.detail, exc
        else:
            raise AssertionError("a mismatched reading was accepted")
        missing = shot_engine.validate_shot_spec(_spec(evidence_refs=["project://nope/missing.json"]))
        try:
            shot_engine.validate_evidence(missing, root)
        except EngineError as exc:
            assert exc.code == "EVIDENCE_MISSING", exc
        else:
            raise AssertionError("an unresolvable evidence reference was accepted")
        # The wrong crop also refuses before any render.
        bad_crop = dict(good, ref="project://measurement.json", crop_xywh=[84, 370, 912, 776])
        try:
            shot_engine.validate_evidence(
                shot_engine.validate_shot_spec(_spec(evidence_refs=["project://measurement.json"],
                                                     data={"rows": [], "measurement": bad_crop})), root)
        except EngineError as exc:
            assert exc.code == "EVIDENCE_MISMATCH" and "crop" in exc.detail, exc
        else:
            raise AssertionError("a different crop was accepted")
    print("[ok] evidence binding refuses missing, mismatched and differently cropped readings")


def test_stage_and_media_segments_render_through_the_shot_spec():
    """The Round 2 spec sections (state objects, media windows) render and
    a changed asset hash is refused before any frame is written."""
    import shutil
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("skip: ffmpeg/ffprobe absent")
        return
    try:
        import PIL  # noqa: F401
    except Exception:  # noqa: BLE001
        print("skip: Pillow absent")
        return
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as temp:
        root = Path(temp)
        source = root / "src.mp4"
        proc = hidden_run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                           "color=c=red:s=320x480:r=30:d=1", "-an", "-c:v", "libx264",
                           "-pix_fmt", "yuv420p", str(source)], check=False, timeout=120)
        assert proc.returncode == 0, proc.stderr
        rel = source.resolve().relative_to(ROOT.resolve()).as_posix()
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        payload = _spec(shot_id="film-media", duration_ms=1000, width=320, height=480,
                        assets=[{"id": "src", "path": rel, "sha256": digest, "kind": "video"}],
                        media=[{"id": "play", "asset": "src", "from_ms": 0, "to_ms": 500,
                                "source_start_ms": 0, "rate": 1, "crop_xywh": [0, 0, 320, 480],
                                "rect_pct": [10, 30, 40, 40], "badge": "A 源片"},
                               {"id": "still", "asset": "src", "from_ms": 500, "to_ms": 1000,
                                "source_start_ms": 500, "rate": 0, "crop_xywh": [0, 0, 320, 480],
                                "rect_pct": [10, 30, 40, 40], "badge": "A 冻结"}],
                        stage={"rect_pct": [10, 10, 80, 16],
                               "lanes": [{"label": "等待区", "y": 0.2}, {"label": "处理位", "y": 0.7}],
                               "ticks": {"from_ms": 0, "to_ms": 1000, "step_ms": 500},
                               "arrival_ms": 500,
                               "progress": [{"t_ms": 0, "value": 0}, {"t_ms": 1000, "value": 1}],
                               "objects": [{"id": "o1", "label": "01", "tone": "accent",
                                            "keys": [{"t_ms": 0, "x": 0.3, "y": 0.2, "opacity": 1},
                                                     {"t_ms": 600, "x": 0.3, "y": 0.7, "opacity": 1}]}],
                               "text_events": [{"t_ms": 0, "text": "到达"},
                                               {"t_ms": 600, "text": "接手"}]})
        spec_path = root / "shot.json"
        spec_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        out_dir = root / "out"
        proc = hidden_run([sys.executable, str(ROOT / "scripts" / "engine_render.py"),
                           "--engine", "pillow-ffmpeg", "--spec", str(spec_path),
                           "--out-dir", str(out_dir), "--json"], check=False, timeout=300)
        assert proc.returncode == 0, proc.stderr or proc.stdout
        result = json.loads(proc.stdout)
        assert result["execution"]["state"] == "EXECUTED", result
        assert result["receipt"]["output"]["frames"] == 30
        assert result["receipt"]["evidence"]["assets"][0]["sha256"] == digest
        bad = dict(payload)
        bad["assets"] = [{"id": "src", "path": rel, "sha256": "0" * 64, "kind": "video"}]
        spec_path.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        proc = hidden_run([sys.executable, str(ROOT / "scripts" / "engine_render.py"),
                           "--engine", "pillow-ffmpeg", "--spec", str(spec_path),
                           "--out-dir", str(root / "out2"), "--json"], check=False, timeout=120)
        assert proc.returncode == 2
        assert "EVIDENCE_MISMATCH" in json.loads(proc.stdout)["execution"]["error"]
        print("[ok] stage objects and media windows render; a changed asset hash is blocked")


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
    test_normal_entry_renders_one_shot_spec_through_motion_stage_to_storyboard,
    test_evidence_binding_blocks_a_misbound_measurement,
    test_stage_and_media_segments_render_through_the_shot_spec,
]


def main():
    for test in TESTS:
        test()
        print(f"[ok] {test.__name__}")
    print(f"All {len(TESTS)} engine registry tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
