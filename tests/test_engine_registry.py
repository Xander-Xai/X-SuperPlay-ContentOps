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
            "adapter": "pillow-ffmpeg",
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


def test_caption_highlight_markup_parses_and_validates():
    plain = shot_engine.validate_shot_spec(_spec())
    assert "spans" not in plain["caption_events"][0], "plain captions keep the old shape"

    default = shot_engine.validate_shot_spec(_spec(caption_events=[
        {"start_ms": 0, "end_ms": 600, "text": "排在<hl>第二</hl>，要等多久？"}]))
    event = default["caption_events"][0]
    assert event["text"] == "排在第二，要等多久？"
    assert event["spans"] == [{"start": 2, "end": 4, "color": "#38BDF8"}], event

    tinted = shot_engine.validate_shot_spec(_spec(caption_events=[
        {"start_ms": 0, "end_ms": 600, "text": "看<hl>固定构图</hl>更小",
         "highlight_color": "#fbbf24"}]))
    assert tinted["caption_events"][0]["spans"] == [
        {"start": 1, "end": 5, "color": "#FBBF24"}]

    explicit = shot_engine.validate_shot_spec(_spec(caption_events=[
        {"start_ms": 0, "end_ms": 600, "text": "到达相同等待不同",
         "highlights": [{"start": 2, "end": 4, "color": "#38bdf8"},
                        {"start": 4, "end": 6}]}]))
    assert explicit["caption_events"][0]["text"] == "到达相同等待不同"
    assert explicit["caption_events"][0]["spans"] == [
        {"start": 2, "end": 4, "color": "#38BDF8"},
        {"start": 4, "end": 6, "color": "#38BDF8"}]

    for text, expected in (
        ("<hl>未闭合", "unclosed"),
        ("孤立</hl>标记", "without <hl>"),
        ("<hl></hl>空", "at least one character"),
        ("<hl><hl>嵌套</hl></hl>", "nested"),
    ):
        try:
            shot_engine.validate_shot_spec(_spec(caption_events=[
                {"start_ms": 0, "end_ms": 600, "text": text}]))
        except EngineError as exc:
            assert exc.code == "SHOT_SPEC_INVALID" and expected in exc.detail, (text, exc.detail)
        else:
            raise AssertionError(f"invalid caption markup accepted: {text}")

    for event, expected in (
        ({"start_ms": 0, "end_ms": 600, "text": "看<hl>词</hl>", "highlight_color": "red"}, "highlight_color"),
        ({"start_ms": 0, "end_ms": 600, "text": "看词", "highlights": [{"start": 0, "end": 9}]}, "inside the caption"),
        ({"start_ms": 0, "end_ms": 600, "text": "看词", "highlights": [{"start": 0, "end": 2, "color": "#123456"}, {"start": 1, "end": 2}]}, "overlap"),
        ({"start_ms": 0, "end_ms": 600, "text": "看词", "highlights": "nope"}, "must be a list"),
    ):
        try:
            shot_engine.validate_shot_spec(_spec(caption_events=[event]))
        except EngineError as exc:
            assert exc.code == "SHOT_SPEC_INVALID" and expected in exc.detail, (event, exc.detail)
        else:
            raise AssertionError(f"invalid highlight accepted: {event}")


def test_caption_highlight_runs_across_wrapped_lines():
    lines = shot_engine._wrap_with_offsets("一二三四五六七", 5)
    assert lines == [(0, "一二三四五"), (5, "六七")], lines
    spans = [{"start": 3, "end": 6, "color": "#38BDF8"}]
    assert shot_engine._caption_line_runs(lines[0][1], lines[0][0], spans) == [
        ("一二三", None), ("四五", "#38BDF8")]
    assert shot_engine._caption_line_runs(lines[1][1], lines[1][0], spans) == [
        ("六", "#38BDF8"), ("七", None)]


def test_pillow_font_applies_the_variable_weight_axis():
    path = shot_engine.pillow_font_path()
    if not path:
        print("skip: no CJK font on this host")
        return
    light = shot_engine._pillow_font(47, 100)
    if not hasattr(light, "get_variation_axes"):
        print("skip: static font has no variation axes")
        return
    try:
        axes = light.get_variation_axes()
    except Exception:  # noqa: BLE001
        print("skip: Pillow cannot read variation axes")
        return
    if not axes:
        print("skip: font is not variable")
        return

    def ink(weight: int) -> int:
        return sum(bytes(shot_engine._pillow_font(47, weight).getmask("固定构图")))

    assert ink(730) > ink(400) > ink(100), (ink(100), ink(400), ink(730))


def test_caption_highlight_renders_in_pillow_html_and_remotion():
    plain_spec = shot_engine.validate_shot_spec(_spec(caption_events=[
        {"start_ms": 0, "end_ms": 600, "text": "排在第二，要等多久？"}]))
    hl_spec = shot_engine.validate_shot_spec(_spec(duration_ms=1200, caption_events=[
        {"start_ms": 0, "end_ms": 600, "text": "排在<hl>第二</hl>，要等多久？"},
        {"start_ms": 600, "end_ms": 1200, "text": "看<hl>固定构图</hl>更小", "highlight_color": "#FBBF24"}]))
    html = shot_engine.build_hyperframes_html(hl_spec)
    assert '<span style="color:#38BDF8">第二</span>' in html, html[:400]
    assert '<span style="color:#FBBF24">固定构图</span>' in html
    assert "<hl>" not in html and "</hl>" not in html
    plain_html = shot_engine.build_hyperframes_html(plain_spec)
    assert "<span style=" not in plain_html.split('<section id="caption"', 1)[1].split("</section>", 1)[0]
    props = shot_engine.remotion_props(hl_spec)
    assert props["captions"][0]["lines"] == ["排在第二，", "要等多久？"], props["captions"][0]
    assert {"text": "第二", "color": "#38BDF8"} in props["captions"][0]["line_runs"][0]
    assert {"text": "固定构图", "color": "#FBBF24"} in props["captions"][1]["line_runs"][0]
    assert "line_runs" not in shot_engine.remotion_props(plain_spec)["captions"][0]
    assert "line_runs" in shot_engine._REMOTION_INDEX_TSX

    try:
        from PIL import ImageChops
    except Exception:  # noqa: BLE001
        print("skip: Pillow absent for caption colour pixels")
        return
    if not shot_engine.pillow_font_path():
        print("skip: no CJK font on this host for caption colour pixels")
        return

    def accent_pixels(image, box, rgb):
        region = image.crop(box)
        return sum(1 for pixel in region.getdata()
                   if abs(pixel[0] - rgb[0]) <= 24 and abs(pixel[1] - rgb[1]) <= 24
                   and abs(pixel[2] - rgb[2]) <= 24)

    simple_plain = shot_engine.validate_shot_spec(_spec(caption_events=[
        {"start_ms": 0, "end_ms": 600, "text": "排在第二，要等多久？"}]))
    simple_hl = shot_engine.validate_shot_spec(_spec(caption_events=[
        {"start_ms": 0, "end_ms": 600, "text": "排在<hl>第二</hl>，要等多久？"}]))
    geo = shot_engine.resolve_layout(simple_hl)
    box = (0, geo["caption_top"], geo["width"], geo["bottom"])
    plain_frame = shot_engine.render_pillow_frame(simple_plain, 300)
    hl_frame = shot_engine.render_pillow_frame(simple_hl, 300)
    assert accent_pixels(plain_frame, box, (0x38, 0xBD, 0xF8)) == 0
    assert accent_pixels(hl_frame, box, (0x38, 0xBD, 0xF8)) > 50
    diff = ImageChops.difference(plain_frame, hl_frame).getbbox()
    assert diff is not None and diff[1] >= geo["caption_top"] and diff[3] <= geo["bottom"], diff

    gold_frame = shot_engine.render_pillow_frame(hl_spec, 750)
    assert accent_pixels(gold_frame, box, (0xFB, 0xBF, 0x24)) > 50
    assert accent_pixels(gold_frame, box, (0x38, 0xBD, 0xF8)) == 0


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



# ---------------------------------------------------- Audit 2 regressions ---

MEASUREMENT_REL = "projects/e2e-1024-edit-evidence/sources/frame-pixel-measurement.json"
SOURCE_A_REL = "projects/e2e-1024-edit-evidence/sources/source-a-cut.mp4"
SOURCE_B_REL = "projects/e2e-1024-edit-evidence/sources/source-b-flow.mp4"
EVIDENCE_KEYS = ("source-a", "source-b")


def _evidence_1024_record():
    return json.loads((ROOT / MEASUREMENT_REL).read_text(encoding="utf-8"))


def _evidence_1024_media_present() -> bool:
    """The comparison clips are gitignored host media, not tracked fixtures.

    The measurement record is tracked, but the MP4s it hashes only exist on a
    machine that captured them, so frame-decoding tests skip on a clean
    checkout instead of failing as missing evidence.
    """
    return all((ROOT / rel).is_file() for rel in (SOURCE_A_REL, SOURCE_B_REL))


def _evidence_1024_spec(*, rect_pct=(50, 50, 40, 40), source_frame_delta=0):
    """Frozen frames 125/126, 249/250, 377/378 bound to the real record."""
    record = _evidence_1024_record()
    boundaries = record["boundaries"]
    rows = [[f"{row['frame'] / 30:05.2f}s · 帧 {row['frame']}",
             f"切构图 {row['first']:.2f} · 固定 {row['second']:.2f}"] for row in boundaries]
    segments = []
    slot = 50
    index = 0
    for boundary in (int(row["frame"]) for row in boundaries):
        for clip, asset, label in (("a", "source-a", "A 切构图"),
                                   ("b", "source-b", "B 固定构图")):
            for before in (True, False):
                frame = boundary - 1 if before else boundary
                segments.append({
                    "id": f"m-{boundary}-{clip}-{'pre' if before else 'post'}",
                    "asset": asset, "from_ms": index * slot, "to_ms": (index + 1) * slot,
                    "source_frame": frame + source_frame_delta if index == 0 else frame,
                    "rate": 0, "crop_xywh": record["crop_xywh"], "rect_pct": list(rect_pct),
                    "badge": f"{label} · {'切前' if before else '切后'} · 第 {frame} 帧",
                    "border": True,
                })
                index += 1
    return {
        "shot_id": "evidence-regression",
        "start_ms": 0, "duration_ms": slot * len(segments),
        "width": 1080, "height": 1920, "fps": 30,
        "text": {"kicker": "X超玩 · 1024", "headline": "画面为什么会跳？",
                 "subtext": "同源回放 · 固定取景窗 · 自制对照"},
        "data": {
            "panel_title": "逐帧灰度差 · 同一采样框 · 越接近 0 越连续",
            "rows": rows,
            "measurement": {
                "ref": "project://" + MEASUREMENT_REL,
                "crop_xywh": record["crop_xywh"], "sample_wh": record["sample_wh"],
                "source_fps": 30, "first_asset": "source-a", "second_asset": "source-b",
                "boundaries": [{"frame": int(row["frame"]), "first": row["first"],
                                "second": row["second"]} for row in boundaries],
            },
        },
        "assets": [
            {"id": "source-a", "path": SOURCE_A_REL, "kind": "video",
             "sha256": record["first_sha256"], "label": "A 切构图", "short": "切构图"},
            {"id": "source-b", "path": SOURCE_B_REL, "kind": "video",
             "sha256": record["second_sha256"], "label": "B 固定构图", "short": "固定"},
        ],
        "media": segments,
        "typography": {"kicker_px": 34, "headline_px": 76, "subtext_px": 38,
                       "panel_title_px": 34, "row_px": 36, "bar_label_px": 32,
                       "caption_px": 48, "chip_px": 44, "stage_label_px": 28, "badge_px": 30},
        "layout": {"header_pct": [6, 4, 88], "panel_pct": [6, 61.5, 88, 20.5],
                   "caption_top_pct": 82},
        "caption_events": [{"start_ms": 0, "end_ms": slot * len(segments), "text": "核对切前切后"}],
        "palette": {"bg": "#101723", "surface": "#182635", "ink": "#F4F7FC",
                    "sub": "#AAB9CC", "accent": "#FFD27D", "accent2": "#8BB8FC"},
        "safe_area": {"top_pct": 5, "bottom_pct": 10, "left_pct": 6, "right_pct": 6},
        "visual_goal": "evidence binding regression",
        "evidence_refs": ["project://" + MEASUREMENT_REL, "project://" + SOURCE_A_REL,
                          "project://" + SOURCE_B_REL],
    }


def _independent_frame_hash(rel_path: str, frame: int, rect_pct, crop, width=1080, height=1920):
    x = int(round(width * rect_pct[0] / 100))
    y = int(round(height * rect_pct[1] / 100))
    w = int(round(width * rect_pct[2] / 100))
    h = int(round(height * rect_pct[3] / 100))
    filt = (f"select=eq(n\\,{frame}),crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}:exact=1,"
            f"scale={w}:{h}:flags=lanczos")
    proc = hidden_run(["ffmpeg", "-v", "error", "-y", "-i", str(ROOT / rel_path),
                       "-vf", filt, "-fps_mode", "passthrough", "-frames:v", "1",
                       "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                      text=False, check=False, timeout=300)
    assert proc.returncode == 0, proc.stderr[-400:]
    return hashlib.sha256(proc.stdout).hexdigest()


def test_frozen_frames_decode_by_exact_frame_number_and_bind_the_receipt():
    """f125/126, f249/250, f377/378 decode to the declared frame, not a rounded seek."""
    import shutil
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("skip: ffmpeg/ffprobe absent")
        return
    try:
        import PIL  # noqa: F401
    except Exception:  # noqa: BLE001
        print("skip: Pillow absent")
        return
    if not _evidence_1024_media_present():
        print("skip: local comparison clips absent (gitignored media)")
        return
    record = _evidence_1024_record()
    signed = shot_engine.validate_shot_spec(_evidence_1024_spec())
    binding = shot_engine.validate_evidence(signed, ROOT)
    assert len(binding["media"]) == 12, binding["media"]
    assert binding["display"]["rows"][0][0].endswith("帧 126")
    with tempfile.TemporaryDirectory() as tmp:
        spec_path = Path(tmp) / "spec.json"
        spec_path.write_text(json.dumps(_evidence_1024_spec(), ensure_ascii=False), encoding="utf-8")
        out_dir = Path(tmp) / "out"
        proc = hidden_run([sys.executable, str(ROOT / "scripts" / "engine_render.py"),
                           "--engine", "pillow-ffmpeg", "--spec", str(spec_path),
                           "--out-dir", str(out_dir), "--json"], check=False, timeout=600)
        assert proc.returncode == 0, proc.stderr or proc.stdout
        receipt = json.loads(proc.stdout)["receipt"]
        media = receipt["evidence"]["media"]
        assert len(media) == 12, media
        hashes = {}
        for row in media:
            frame = int(row["source_frame"])
            rel = SOURCE_A_REL if row["asset"] == "source-a" else SOURCE_B_REL
            expected = _independent_frame_hash(rel, frame, (50, 50, 40, 40), record["crop_xywh"])
            assert row["decoded_rgb_sha256"] == expected, (row["id"], frame)
            assert row["pts_ms"] == int(round(frame * 1000.0 / 30)), row
            assert row["asset_sha256"] in (record["first_sha256"], record["second_sha256"]), row
            assert row["reading"] == next(
                {"first": b["first"], "second": b["second"]}
                for b in record["boundaries"] if b["frame"] == row["boundary_frame"]), row
            hashes[row["id"]] = row["decoded_rgb_sha256"]
        # Adjacent pre/post frames are genuinely different frames and differ.
        for boundary in (126, 250, 378):
            for clip in ("a", "b"):
                pre = hashes[f"m-{boundary}-{clip}-pre"]
                post = hashes[f"m-{boundary}-{clip}-post"]
                assert pre != post, (boundary, clip)
    print("[ok] frozen frames decode by exact frame number and bind the receipt")


def test_evidence_binding_refuses_swapped_values_frames_and_crops():
    if not _evidence_1024_media_present():
        print("skip: local comparison clips absent (gitignored media)")
        return
    good = _evidence_1024_spec()
    shot_engine.validate_evidence(shot_engine.validate_shot_spec(good), ROOT)

    def refused(payload, fragment):
        try:
            shot_engine.validate_evidence(shot_engine.validate_shot_spec(payload), ROOT)
        except EngineError as exc:
            assert exc.code == "EVIDENCE_MISMATCH" and fragment in exc.detail, exc
        else:
            raise AssertionError(f"accepted a mutated evidence spec ({fragment})")

    # Swap A/B: asset paths and hashes both move, so the file check passes and
    # only the record binding (first_asset vs first_sha256) can catch it.
    swapped = json.loads(json.dumps(good))
    first, second = swapped["assets"]
    first["path"], second["path"] = second["path"], first["path"]
    first["sha256"], second["sha256"] = second["sha256"], first["sha256"]
    first["label"], second["label"] = second["label"], first["label"]
    first["short"], second["short"] = second["short"], first["short"]
    refused(swapped, "first_sha256")
    # Swapping only the hashes is caught by the file-on-disk check.
    hash_only = json.loads(json.dumps(good))
    first, second = hash_only["assets"]
    first["sha256"], second["sha256"] = second["sha256"], first["sha256"]
    refused(hash_only, "differs from the file on disk")

    # Change a displayed reading.
    row_value = json.loads(json.dumps(good))
    row_value["data"]["rows"][0][1] = "切构图 9.99 · 固定 4.93"
    refused(row_value, "display rows")

    # Change the declared measurement reading.
    reading = json.loads(json.dumps(good))
    reading["data"]["measurement"]["boundaries"][0]["first"] = 9.99
    refused(reading, "frame 126")

    # Wrong frame: 124 is not adjacent to a declared boundary.
    wrong_frame = _evidence_1024_spec(source_frame_delta=-1)
    refused(wrong_frame, "not adjacent")

    # Wrong crop on a frozen segment.
    wrong_crop = json.loads(json.dumps(good))
    wrong_crop["media"][0]["crop_xywh"] = [72, 365, 900, 785]
    refused(wrong_crop, "crop")

    # Wrong on-screen badge.
    wrong_badge = json.loads(json.dumps(good))
    wrong_badge["media"][0]["badge"] = "A 切构图 · 切后 · 第 125 帧"
    refused(wrong_badge, "badge")
    print("[ok] evidence binding refuses swapped A/B, changed values, wrong frame and crop")


def test_same_project_engine_switch_replaces_pointer_and_rolls_back():
    """One project, one spec, same placement/asset id: pillow then another engine."""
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
    from contentops.media.generated_clip import restore_clip_files_on_error
    engines = ["pillow-ffmpeg"]
    if os.environ.get("CONTENTOPS_HYPERFRAMES_CLI") and os.environ.get("CONTENTOPS_GSAP_FILE"):
        engines.append("hyperframes")
    if os.environ.get("CONTENTOPS_REMOTION_ROOT"):
        os.environ.setdefault("CONTENTOPS_REMOTION_BROWSER",
                              "C:/Program Files/Google/Chrome/Application/chrome.exe")
        engines.append("remotion-film")
    temp = tempfile.mkdtemp(dir=ROOT / "projects")
    try:
        project = Path(temp) / "e2e-switch-film"
        for folder in ("script", "sources", "receipts", "motion"):
            (project / folder).mkdir(parents=True)
        spec = _spec(shot_id="film-switch", duration_ms=600, width=320, height=480,
                     caption_events=[{"start_ms": 0, "end_ms": 600, "text": "同一份 shot spec"}])
        _write_json(project / "motion" / "L1.json", spec)
        _write_json(project / "motion" / "plan.json", {"shots": [
            {"placement_id": "L1", "asset_id": "motion-a", "spec": "motion/L1.json"}]})
        _write_json(project / "sources" / "assets.json",
                    {"schema": "contentops.m5-assets/v1", "assets": []})
        script = {"lines": [{"id": "L1", "asset_id": "source", "motion_asset_id": "motion-a",
                             "narration": "同一份 shot spec 走正常入口。"}]}
        narration = {"duration_s": 0.6, "lines": [{"line_id": "L1", "start": 0.0, "duration": 0.6}]}
        from contentops.workflow import motion_backend
        for position, engine in enumerate(engines):
            (project / "project.yaml").write_text(
                "id: e2e-switch-film\naccount_slug: demo-round2\n"
                f"motion:\n  backend: {engine}\n  shot_plan: motion/plan.json\n", encoding="utf-8")
            cfg = {"account_slug": "demo-round2", "motion": {"backend": engine, "shot_plan": "motion/plan.json"}}
            decision = motion_backend.resolve_motion_backend(project, ROOT, config=cfg)
            _write_json(project / "receipts" / "m5-preflight.json", {
                "schema": "contentops.m5-preflight/v1", "state": "READY",
                "checks": {"motion_backend": decision}})
            result = m5_production.stage_motion(project, cfg, script, require_copy_review=False,
                                                narration=narration)
            assert result["state"] == "OK", result
            asset_rows = json.loads((project / "sources" / "assets.json").read_text(encoding="utf-8"))["assets"]
            registered = next(item for item in asset_rows if item["id"] == "motion-a")
            assert registered["repo_path"].endswith(f"assets/generated/{engine}/motion-a.mp4"), registered
            assets = m5_production.stage_assets(project)
            m5_production.stage_storyboard(project, cfg, script, narration, {}, assets)
            board = json.loads((project / "script" / "storyboard.json").read_text(encoding="utf-8"))
            assert board["shots"][0]["asset_id"] == "motion-a", board["shots"]
            for other in engines[:position]:
                manifest = json.loads((project / "work" / "m45" / f"{other}-media-manifest.json")
                                      .read_text(encoding="utf-8"))
                assert not any(row.get("asset_id") == "motion-a" for row in manifest.get("assets") or []), other
            print(f"[ok] same-project switch {engine} -> registration -> storyboard")
        # A failed write inside the rollback boundary restores the current pointer.
        sources_path = project / "sources" / "assets.json"
        before = sources_path.read_bytes()
        guarded = [sources_path, project / "script" / "assets.json",
                   *sorted((project / "work" / "m45").glob("*-media-manifest.json"))]
        try:
            with restore_clip_files_on_error(project, guarded):
                sources_path.write_text('{"assets": []}', encoding="utf-8")
                raise ValueError("simulated registration failure")
        except ValueError:
            pass
        assert sources_path.read_bytes() == before
        print(f"[ok] rollback restored the asset pointer after a failed switch ({len(engines)} engines)")
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def test_declared_engine_executes_through_its_adapter():
    """A config-declared shot-spec engine runs the same adapter, not a fixed name."""
    import shutil
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("skip: ffmpeg/ffprobe absent")
        return
    try:
        import PIL  # noqa: F401
    except Exception:  # noqa: BLE001
        print("skip: Pillow absent")
        return
    import engine_render
    name = "declared-pillow"
    reg.register_engine(EngineSpec(name, "film", "external", "shot-spec",
                                   "scripts/engine_render.py", "1.0",
                                   probe_key="external", source="declaration:test.json",
                                   metadata={"adapter": "pillow-ffmpeg"}))
    try:
        with tempfile.TemporaryDirectory() as tmp:
            spec = shot_engine.validate_shot_spec(_spec(
                shot_id="declared-film", duration_ms=300,
                caption_events=[{"start_ms": 0, "end_ms": 300, "text": "声明引擎"}]))
            probe = reg.probe(name, ROOT)
            assert probe["available"] is True, probe
            result = engine_render.render_engine(name, spec, Path(tmp), repo_root=ROOT)
            assert result["execution"]["state"] == "EXECUTED", result
            assert result["receipt"]["engine"] == name
            assert result["receipt"]["adapter"] == "pillow-ffmpeg"
            assert result["receipt"]["output"]["frames"] == 9
    finally:
        reg.unregister_engine(name)
    print("[ok] declared engine executes through its registered adapter")


def test_probe_and_preflight_refuse_hyperframes_without_gsap():
    """Missing GSAP is a probe dependency now, so preflight refuses before render."""
    import production_gates
    saved = {key: os.environ.get(key) for key in
             ("CONTENTOPS_HYPERFRAMES_CLI", "HYPERFRAMES_CLI", "CONTENTOPS_GSAP_FILE",
              "CONTENTOPS_FONT_FILE")}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            cli = Path(tmp) / "hyperframes.mjs"
            cli.write_text("// stub\n", encoding="utf-8")
            os.environ["CONTENTOPS_HYPERFRAMES_CLI"] = str(cli)
            os.environ.pop("HYPERFRAMES_CLI", None)
            os.environ.pop("CONTENTOPS_GSAP_FILE", None)
            os.environ.setdefault("CONTENTOPS_FONT_FILE", "C:/Windows/Fonts/NotoSansSC-VF.ttf")
            probe = reg.probe("hyperframes", ROOT)
            assert probe["available"] is False, probe
            assert "CONTENTOPS_GSAP_FILE" in probe["note"], probe
            # The preflight reads the same probe; a hyperframes project is refused.
            project = Path(tmp) / "e2e-preflight-hf"
            for folder in ("script", "sources"):
                (project / folder).mkdir(parents=True)
            (project / "project.yaml").write_text(
                "id: e2e-preflight-hf\naccount_slug: demo-round3\nmotion:\n  backend: hyperframes\n",
                encoding="utf-8")
            _write_json(project / "script" / "script.json", {"lines": []})
            _write_json(project / "script" / "claims.json", {"claims": []})
            _write_json(project / "sources" / "assets.json", {"assets": []})
            _write_json(project / "sources" / "source-refs.json", {"refs": []})
            readiness = production_gates.runtime_readiness(
                project, {"account_slug": "demo-round3", "motion_backend": "hyperframes"}, root=ROOT)
            problems = readiness.get("problems") or []
            assert any("hyperframes engine runtime is unavailable" in item and "CONTENTOPS_GSAP_FILE" in item
                       for item in problems), readiness
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    print("[ok] hyperframes probe and preflight refuse a missing GSAP dependency")


def test_compose_writes_bt709_tags_even_when_the_clip_carries_none():
    """A composed output is tagged BT.709/tv even when its clip has no VUI.

    The compose command used to put ``-vf setparams`` after the output path;
    ffmpeg ignores a trailing output option, so a clip without colour tags (for
    example a Huashu Art Motion render) stayed untagged after compose.
    """
    import shutil
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("skip: ffmpeg/ffprobe absent")
        return
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        clip = root / "untagged.mp4"
        proc = hidden_run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                           "color=c=black:s=320x480:d=0.5:r=30", "-an", "-c:v", "libx264",
                           "-pix_fmt", "yuv420p", str(clip)], check=False, timeout=120)
        assert proc.returncode == 0, proc.stderr
        entries = "stream=color_primaries,color_space,color_transfer,color_range"
        probe = hidden_run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_entries", entries, "-of", "json", str(clip)],
                           check=False, timeout=60)
        assert not json.loads(probe.stdout)["streams"][0].get("color_primaries"), \
            "fixture clip unexpectedly carries colour tags"
        out = root / "composed.mp4"
        proc = hidden_run([sys.executable, str(ROOT / "scripts" / "engine_render.py"),
                           "--compose", "--clips", str(clip), "--out", str(out), "--json"],
                          check=False, timeout=300)
        assert proc.returncode == 0, proc.stderr or proc.stdout
        assert out.is_file()
        probe = hidden_run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_entries", entries, "-of", "json", str(out)],
                           check=False, timeout=60)
        stream = json.loads(probe.stdout)["streams"][0]
        assert (stream.get("color_primaries"), stream.get("color_transfer"),
                stream.get("color_space"), stream.get("color_range")) == (
            "bt709", "bt709", "bt709", "tv"), stream
        print("[ok] compose tags BT.709/tv even when the clip carries no colour metadata")


TESTS = [
    test_registry_lists_builtin_engines_and_every_probe_is_data,
    test_unknown_name_is_engine_unknown_not_a_dna_conflict,
    test_account_dna_is_recorded_but_never_selects_and_explicit_wins,
    test_register_engine_extends_the_choice_without_touching_code,
    test_external_declaration_loads_from_config_engines,
    test_shot_spec_validation_is_strict_and_engine_neutral,
    test_pillow_ffmpeg_renders_any_valid_shot_spec_with_a_unified_receipt,
    test_same_command_blocks_a_missing_hyperframes_runtime_instead_of_substituting,
    test_caption_highlight_markup_parses_and_validates,
    test_caption_highlight_runs_across_wrapped_lines,
    test_pillow_font_applies_the_variable_weight_axis,
    test_caption_highlight_renders_in_pillow_html_and_remotion,
    test_post_shot_engine_selection_accepts_any_registered_engine,
    test_normal_entry_renders_one_shot_spec_through_motion_stage_to_storyboard,
    test_evidence_binding_blocks_a_misbound_measurement,
    test_stage_and_media_segments_render_through_the_shot_spec,
    test_frozen_frames_decode_by_exact_frame_number_and_bind_the_receipt,
    test_evidence_binding_refuses_swapped_values_frames_and_crops,
    test_same_project_engine_switch_replaces_pointer_and_rolls_back,
    test_declared_engine_executes_through_its_adapter,
    test_probe_and_preflight_refuse_hyperframes_without_gsap,
    test_compose_writes_bt709_tags_even_when_the_clip_carries_none,
]


def main():
    for test in TESTS:
        test()
        print(f"[ok] {test.__name__}")
    print(f"All {len(TESTS)} engine registry tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
