"""Motion, storyboard, preflight and visual-gate contracts kept after ADR-031.

Shared, engine-neutral primitives that survive the legacy M5 Remotion motion
stage: storyboard construction and alignment, the single motion-backend
resolver and preflight receipt, the local visual gate, OCR/local asset
normalisation and direct-evidence checks. Offline only: synthetic fixtures, no
provider, no network.

Run: python tests/test_motion_chain_contracts.py
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import wave
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
ROOT.mkdir(parents=True, exist_ok=True)
(ROOT / ".verify-tmp").mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import qc_visual  # noqa: E402
import raw_video_inputs  # noqa: E402
from contentops.media import storyboard_adapter as adapter  # noqa: E402
from contentops.media import local_assets, motion_planner, visual_gate  # noqa: E402


class Blocked(RuntimeError):
    """Local refusal type passed as the stage blocked_error seam."""


@contextmanager
def _forbidden_runner():
    run = mock.Mock(side_effect=AssertionError("renderer must not run"))
    yield run
    run.assert_not_called()


def _payload_sha(value: dict) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _assets(temp: Path, *, video: bool = True) -> dict:
    media = temp / "work" / "media"
    media.mkdir(parents=True, exist_ok=True)
    name = "beat-00.mp4" if video else "beat-00.png"
    (media / name).write_bytes(b"placeholder bytes")
    return {"A1": {"repo_path": f"work/media/{name}",
                   "type": "video" if video else "screenshot"}}


def _lines():
    return [{"asset_id": "A1", "caption": "第一句", "narration": "第一句", "claim": "C1"}]


def _timings(seconds=5.0):
    return [{"duration": seconds}]


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _seed_motion_preflight(project: Path, config: dict, *, repo_root: Path = ROOT) -> dict:
    """Write a READY preflight receipt for the current resolved motion decision."""
    from contentops.workflow import motion_backend

    decision = motion_backend.resolve_motion_backend(project, repo_root, config=config)
    _write_json(project / "receipts" / "m5-preflight.json", {
        "schema": "contentops.m5-preflight/v1", "state": "READY",
        "checks": {"motion_backend": decision},
    })
    return decision


def test_visual_gate_states_are_fail_closed_and_never_approve_publication():
    passed = visual_gate.evaluate_visual_report(
        {"status": "PASS", "summary": {"black_frames": 0, "total_samples": 10}},
        frame_sampling_valid=True)
    assert passed["state"] == "PASS"
    assert passed["metrics"]["black_frames"] == 0
    assert passed["production_ready"] is False
    assert passed["publish_authorized"] is False
    assert passed["human_review"] == "PENDING_FOUNDER_REVIEW"
    assert visual_gate.evaluate_visual_report(
        {"status": "WARN"}, frame_sampling_valid=True)["state"] == "WARN"
    assert visual_gate.evaluate_visual_report(
        {"status": "FAIL"}, frame_sampling_valid=True)["state"] == "FAIL"


def test_explicit_motion_none_is_persisted_and_not_overridden_by_dna():
    import production_gates as gates
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("id: motion-none\n", encoding="utf-8")
        intent = {"account_slug": "x-superplay-future-intelligence",
                  "motion_backend": "none"}
        gates.apply_project_config(project, intent)
        text = (project / "project.yaml").read_text(encoding="utf-8")
        assert "backend: none" in text, text
        gates.apply_project_config(project, intent)
        assert (project / "project.yaml").read_text(encoding="utf-8") == text


def test_retired_motion_backend_in_intent_is_refused():
    import production_gates as gates
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("id: motion-conflict\n", encoding="utf-8")
        intent = {"account_slug": "x-superplay-future-intelligence",
                  "motion_backend": "huashu-motion"}
        try:
            gates.apply_project_config(project, intent)
        except gates.GateError as exc:
            assert exc.code == "MOTION_BACKEND_UNSUPPORTED", exc.code
        else:
            raise AssertionError("retired motion backend must be refused")



def test_source_refs_mirrored_in_yaml_and_sidecar_are_deduplicated():
    from contentops.workflow import m5_source_stages
    with tempfile.TemporaryDirectory() as temp:
        tmp_path = Path(temp)
        ref = {"id": "E-01", "type": "document", "title": "README",
               "path": "README.md", "permission": "LICENSED"}
        sources = tmp_path / "sources"
        sources.mkdir()
        (sources / "source-refs.json").write_text(json.dumps({
            "schema": m5_source_stages.SOURCE_REFS_SCHEMA, "refs": [ref],
        }), encoding="utf-8")
        assert m5_source_stages.declared_source_refs(
            tmp_path, {"source_refs": [ref]}, blocked_error=Blocked) == [ref]

        conflict = dict(ref, path="other/README.md")
        (sources / "source-refs.json").write_text(json.dumps({
            "schema": m5_source_stages.SOURCE_REFS_SCHEMA, "refs": [conflict],
        }), encoding="utf-8")
        try:
            m5_source_stages.declared_source_refs(
                tmp_path, {"source_refs": [ref]}, blocked_error=Blocked)
        except Blocked as exc:
            assert "conflicting duplicate source id" in str(exc)
        else:
            raise AssertionError("conflicting evidence declarations must fail closed")



def test_c_motion_preserves_only_ocr_matched_local_screenshots():
    from contentops.workflow.m5_motion_stage import ocr_local_asset_for_placement
    with tempfile.TemporaryDirectory() as temp:
        tmp_path = Path(temp)
        placement = "P-08"
        asset_id = "user-evidence-1"
        for relative, payload in {
            "receipts/local-asset-semantic-map.json": {
                "state": "OCR_MATCHED",
                "matches": [{"placement_id": placement, "asset_id": asset_id}],
            },
            "script/asset-map.json": {
                "schema": "contentops.asset-map/v1",
                "mapping": {placement: asset_id},
            },
        }.items():
            path = tmp_path / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload), encoding="utf-8")
        screenshot = {"id": asset_id, "type": "USER_PROVIDED_IMAGE",
                      "permission": "USER_PROVIDED_LOCAL"}
        assert ocr_local_asset_for_placement(
            tmp_path, placement, [screenshot]) == asset_id

        # A user asset without the OCR receipt cannot override claim-bound source.
        (tmp_path / "receipts" / "local-asset-semantic-map.json").write_text(
            json.dumps({"state": "OCR_MATCHED", "matches": []}), encoding="utf-8")
        assert ocr_local_asset_for_placement(
            tmp_path, placement, [screenshot]) is None
        assert visual_gate.evaluate_visual_report(
            {}, frame_sampling_valid=True)["state"] == "BLOCKED"



def test_storyboard_preserves_each_narration_pause_inside_its_own_shot():
    from contentops.workflow.m5_storyboard_stage import align_shots_to_narration
    shots = [{"duration": 2.0, "duration_s": 2.0} for _ in range(2)]
    timings = [{"start": 0.0, "duration": 1.8},
               {"start": 2.3, "duration": 1.7}]
    aligned = align_shots_to_narration(shots, timings, blocked_error=Blocked)
    assert [shot["duration_s"] for shot in aligned] == [2.3, 1.7]



def test_one_measured_narration_segment_can_cover_multiple_visual_shots():
    from contentops.workflow.m5_storyboard_stage import align_shots_to_narration
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        assets = _assets(project, video=False)
        (project / "work" / "media" / "detail.png").write_bytes(b"detail")
        assets["A2"] = {"repo_path": "work/media/detail.png", "type": "screenshot"}
        lines = [{"id": "P-01", "asset_id": "A1", "caption": "Complete sentence",
                  "narration": "A complete semantic sentence.", "claim": "C-01"}]
        timings = [{"line_id": "P-01", "start": 0.0, "duration": 8.0}]
        visuals = [
            {"shot_id": "P-01-proof", "segment_id": "P-01", "asset_id": "A1",
             "visual_role": "proof", "evidence_ref": "E-01"},
            {"shot_id": "P-01-explain", "segment_id": "P-01", "asset_id": "A2",
             "visual_role": "explain", "evidence_ref": "E-01"},
        ]
        shots = adapter.build_shots(lines=lines, narration_lines=timings,
                                    assets=assets, repo_root=project,
                                    visual_shots=visuals)
        aligned = align_shots_to_narration(shots, timings, blocked_error=Blocked)
        assert [shot["shot_id"] for shot in aligned] == ["P-01-proof", "P-01-explain"]
        assert [(shot["start"], shot["end"]) for shot in aligned] == [(0.0, 4.0), (4.0, 8.0)]
        assert all(shot["segment_id"] == "P-01" for shot in aligned)
        assert aligned[0]["narration"] == lines[0]["narration"]
        assert aligned[1]["narration"] == ""



def test_canonical_visual_clock_keeps_absolute_cues_and_full_audio_coverage():
    from copy import deepcopy
    from contentops.workflow.m5_storyboard_stage import planned_visual_slots
    script = {"lines": [{"id": "a"}, {"id": "b"}],
              "visual_shots": [
                  {"placement_id": "a1", "segment_id": "a", "duration_weight": 1},
                  {"shot_id": "a2", "segment_id": "a", "duration_weight": 3},
                  {"shot_id": "b1", "segment_id": "b", "duration_weight": 2},
                  {"shot_id": "b2", "segment_id": "b", "duration_weight": 1},
              ]}
    narration = {"duration_s": 5.0, "lines": [
        {"line_id": "a", "start": 0.75, "duration": 1.0},
        {"line_id": "b", "start": 2.0, "duration": 1.5}]}
    before = deepcopy((script, narration))
    slots = planned_visual_slots(script, narration, blocked_error=Blocked)
    assert [(slot["placement_id"], slot["start"], slot["end"]) for slot in slots] == [
        ("a1", 0.0, 1.062), ("a2", 1.062, 2.0),
        ("b1", 2.0, 3.0), ("b2", 3.0, 5.0)]
    assert sum(round(slot["duration_s"] * 1000) for slot in slots) == 5000
    assert (script, narration) == before
    fallback = planned_visual_slots({"lines": script["lines"]}, narration,
                                    blocked_error=Blocked)
    assert [(slot["placement_id"], slot["duration_s"]) for slot in fallback] == [
        ("a", 2.0), ("b", 3.0)]
    for invalid in ({**narration, "duration_s": None},
                    {**narration, "duration_s": 3.0}):
        try:
            planned_visual_slots(script, invalid, blocked_error=Blocked)
        except Blocked:
            pass
        else:
            raise AssertionError("missing or insufficient measured duration cannot enter production")



def test_canonical_visual_clock_refuses_collapsed_slots_even_with_lead_in():
    from contentops.workflow.m5_storyboard_stage import planned_visual_slots
    script = {"lines": [{"id": "a"}], "visual_shots": [
        {"shot_id": "a1", "segment_id": "a", "duration_weight": 1e-10},
        {"shot_id": "a2", "segment_id": "a", "duration_weight": 1}]}
    narration = {"duration_s": 3, "lines": [{"start": 1, "duration": 1}]}
    try:
        planned_visual_slots(script, narration, blocked_error=Blocked)
    except Blocked as exc:
        assert "collapses" in str(exc)
    else:
        raise AssertionError("lead-in cannot hide a zero-length authored semantic slot")



def test_retired_project_motion_backend_fails_style_audio_gate():
    import production_gates as gates
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "id: dna-swap\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: huashu-motion\n", encoding="utf-8")
        intent = {"account_slug": "x-superplay-future-intelligence",
                  "motion_backend": "remotion"}
        result = gates._dna_has(project, intent, ROOT)
        assert not result["ok"], result
        assert any("is not supported" in problem for problem in result["problems"]), result


def test_retained_motion_timing_cannot_trim_the_last_action():
    cues = [{"at": 0.0}, {"at": 0.5}, {"at": 1.85}]
    fitted, clock = motion_planner.fit_cues_to_retained_slot(cues, 1.25, fps=30)
    assert max(cue["at"] for cue in fitted) <= 1.15
    assert clock["semantic_completion_verified"] is False
    assert clock["cue_scale"] < 1
    try:
        motion_planner.fit_cues_to_retained_slot(cues, 0.12, fps=30)
    except motion_planner.MotionPlanError as exc:
        assert "collapse" in str(exc)
    else:
        raise AssertionError("three distinct visual actions were squeezed into the same visible frame")
    simultaneous, _ = motion_planner.fit_cues_to_retained_slot(
        [{"at": 0}, {"at": 0}], 0.12, fps=30)
    assert [row["at"] for row in simultaneous] == [0, 0]


def test_explicit_motion_plan_must_match_current_retained_slot_before_render():
    from contentops.workflow.m5_motion_stage import _validate_retained_motion_plan
    slots = {"s1": {"placement_id": "s1", "segment_id": "L1", "start": 0.0,
                     "end": 1.3, "duration_s": 1.3, "duration": 1.3}}
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        spec_path = project / "plan.json"
        plan = [{"placement_id": "s1", "duration_s": 1.3, "spec": "plan.json"}]
        select = lambda shot, default: default
        spec_path.write_text(json.dumps({"duration_s": 2.0}), encoding="utf-8")
        try:
            _validate_retained_motion_plan(project, plan, slots, default_backend="remotion",
                auto_generated=False, select_motion_backend=select, blocked_error=ValueError)
        except ValueError as exc:
            assert "Retime or split" in str(exc)
        else:
            raise AssertionError("a manually authored 2s visual could lose its last action")
        spec = {"duration": 2.0, "contentops_timing":{"retained_slot_s":1.3,
                "absolute_start_s":0.0,"absolute_end_s":1.3}, "cues":[{"at":0.0},{"at":1.5}]}
        spec_path.write_text(json.dumps(spec), encoding="utf-8")
        try:
            _validate_retained_motion_plan(project, plan, slots, default_backend="huashu-art-motion",
                auto_generated=True, select_motion_backend=select, blocked_error=ValueError)
        except ValueError as exc:
            assert "MOTION_CUE_NOT_RETAINED" in str(exc)
        else:
            raise AssertionError("a late cue could be silently trimmed")
        spec["cues"][-1]["at"] = 1.0
        spec_path.write_text(json.dumps(spec), encoding="utf-8")
        _validate_retained_motion_plan(project, plan, slots, default_backend="huashu-art-motion",
            auto_generated=True, select_motion_backend=select, blocked_error=ValueError)


def test_measured_motion_stage_preflights_every_slot_before_any_render():
    from contentops.workflow.m5_motion_stage import stage_motion
    from contentops.workflow.m5_storyboard_stage import planned_visual_slots
    import sys

    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        for folder in ("script", "sources", "receipts", "motion"):
            (project / folder).mkdir()
        script = {"lines": [{"id": "a", "asset_id": "A", "motion_asset_id": "MA",
                             "narration": "先检查输入。"},
                            {"id": "b", "asset_id": "B", "motion_asset_id": "MB",
                             "narration": "然后检查结果。"}]}
        narration = {"duration_s": 4, "lines": [
            {"line_id": "a", "start": 0, "duration": 2},
            {"line_id": "b", "start": 2, "duration": 2},
        ]}
        for name, duration in (("a", 2), ("b", 3)):
            (project / f"motion/{name}.json").write_text(
                json.dumps({"duration_s": duration}), encoding="utf-8")
        (project / "motion/plan.json").write_text(json.dumps({"shots": [
            {"placement_id": "a", "asset_id": "MA", "spec": "motion/a.json"},
            {"placement_id": "b", "asset_id": "MB", "spec": "motion/b.json"},
        ]}), encoding="utf-8")
        cfg = {"motion": {"backend": "remotion", "shot_plan": "motion/plan.json"}}
        def canonical_hash(obj):
            return hashlib.sha256(json.dumps(obj, sort_keys=True,
                ensure_ascii=False).encode("utf-8")).hexdigest()
        def save(path, obj):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(obj), encoding="utf-8")
        calls = []
        def diagnostic_adapter(args, **kwargs):
            calls.append(args)
            return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({
                "execution": {"state": "EXECUTED", "reused": False}}))
        kw = dict(require_copy_review=False, narration=narration, repo_root=ROOT,
            blocked_error=ValueError, write_json=save, payload_sha256=canonical_hash,
            declared_motion_none=lambda *args: False,
            select_motion_backend=lambda shot, default: default,
            hidden_run=diagnostic_adapter, python_executable=lambda: sys.executable)
        _seed_motion_preflight(project, cfg)
        try:
            stage_motion(project, cfg, script, **kw)
        except ValueError as exc:
            assert "Retime or split" in str(exc)
        else:
            raise AssertionError("a later invalid shot must block the entire renderer plan")
        assert not calls and not (project / "receipts/motion-stage.json").exists()
        save(project / "motion/b.json", {"duration_s": 2})
        result = stage_motion(project, cfg, script, **kw)
        assert result["state"] == "OK" and len(calls) == 2
        slots = planned_visual_slots(script, narration, blocked_error=ValueError)
        receipt = json.loads((project / "receipts/motion-stage.json").read_text())
        assert receipt["narration_timeline_sha256"] == canonical_hash({
            "slots": slots, "narration_lines": narration["lines"],
            "duration_s": narration["duration_s"]})
        assert [row["retained_slot"] for row in receipt["shots"]] == slots
        assert receipt["production_ready"] is False


def test_stale_automatic_motion_receipt_blocks_before_cached_clip_reuse():
    from contentops.workflow.m5_storyboard_stage import stage_storyboard, planned_visual_slots
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "receipts").mkdir()
        script = {"lines": [{"id": "L", "asset_id": "A", "motion_asset_id": "cached"}]}
        narration = {"duration_s": 4, "lines": [{"line_id": "L", "start": 0.25, "duration": 3.75}]}
        old_narration = {"duration_s": 4, "lines": [{"line_id": "L", "start": 0, "duration": 4}]}
        def digest(obj):
            return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()
        old_slots = planned_visual_slots(script, old_narration, blocked_error=ValueError)
        (project / "receipts/motion-stage.json").write_text(json.dumps({
            "state": "OK", "script_sha256": digest(script),
            "narration_timeline_sha256": digest({"slots": old_slots,
                "narration_lines": old_narration["lines"], "duration_s": 4}),
            "shots": [{"placement_id": "L", "asset_id": "cached"}],
        }), encoding="utf-8")
        for config in ({}, {"motion": {"backend": "huashu-art-motion"}}):
            try:
                stage_storyboard(project, config, script, narration, {}, {},
                    repo_root=ROOT, blocked_error=ValueError, payload_sha256=digest,
                    relative_label=str, write_json=lambda *args: None, align=lambda *args: [])
            except ValueError as exc:
                assert "narration timeline" in str(exc)
            else:
                raise AssertionError("same-length revised narration must not reuse stale cached motion")


def test_subtitle_sparse_reading_holds_only_allow_current_verified_pcm_silence():
    from contentops.workflow.m5_subtitles_stage import stage_subtitles
    with tempfile.TemporaryDirectory() as temp:
        project=Path(temp)
        audio=project/"assets/voice/narration.wav"
        audio.parent.mkdir(parents=True)
        # Fixture waveform is an electrical signal, not speech or music. It
        # exercises the physical gap checker, not subtitle semantic accuracy.
        def make(gap_nonzero):
            with wave.open(str(audio),"wb") as handle:
                handle.setnchannels(2);handle.setsampwidth(2);handle.setframerate(8000)
                live=b'\x01\x00\x01\x00'*6000
                gap=bytearray(4*10000)
                if gap_nonzero:gap[4000:4004]=b'\x00\x00\x02\x00'
                handle.writeframes(live+gap)
        def digest():return hashlib.sha256(audio.read_bytes()).hexdigest()
        script={"lines":[{"id":"A","caption":"说明"}]}
        nr={"audio":"assets/voice/narration.wav","duration_s":2.0,
            "lines":[{"line_id":"A","start":0,"duration":0.75}]}
        def write(path,obj):
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps(obj),encoding="utf-8")
        def fmt(sec):
            return f"00:00:{int(sec):02d},{round((sec-int(sec))*1000):03d}"
        def run():
            return stage_subtitles(project,script,nr,format_time=fmt,
                blocked_error=ValueError,write_json=write)
        make(False);nr["sha256"]=digest()
        saved=run()
        assert saved["coverage_ratio"] == 0.375
        assert saved["verified_uncovered_silence"]["uncovered_ms"] == 1250
        assert saved["verified_uncovered_silence"]["human_pace_review_required"] is True
        stale=nr["sha256"];make(True)
        for candidate in (stale,digest()):
            nr["sha256"]=candidate
            try:run()
            except ValueError as exc:assert "not verified silent" in str(exc)
            else:raise AssertionError("stale or nonzero uncovered audio passed")
        make(False);nr["sha256"]=digest()
        original=audio.with_name("original.wav")
        audio.rename(original)
        try:audio.symlink_to(original)
        except (OSError,NotImplementedError):return
        try:run()
        except ValueError as exc:assert "not verified silent" in str(exc)
        else:raise AssertionError("linked narration was treated as verified silence")


def test_single_motion_backend_resolver_resolves_explicit_none_once():
    """One resolver governs gate preflight, M5 preflight and the motion stage."""
    from contentops.workflow import motion_backend
    import production_gates as gates

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "id: resolver-none\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: none\n", encoding="utf-8")
        intent = {"account_slug": "x-superplay-future-intelligence",
                  "motion_backend": "remotion"}
        decision = motion_backend.resolve_motion_backend(project, ROOT, intent=intent)
        assert decision["state"] == "READY", decision
        assert decision["disabled"] is True, decision
        assert decision["effective_backend"] is None, decision
        assert decision["source"] == "explicit_none", decision
        assert len(decision["inputs_sha256"]) == 64, decision
        assert gates._effective_motion_backend(project, intent, ROOT) == "none"

        (project / "project.yaml").write_text(
            "id: resolver-none\n"
            "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        intent_none = {"account_slug": "x-superplay-future-intelligence",
                       "motion_backend": "none"}
        intent_decision = motion_backend.resolve_motion_backend(
            project, ROOT, intent=intent_none)
        assert intent_decision["disabled"] is True, intent_decision
        assert intent_decision["source"] == "explicit_none", intent_decision

        dna_decision = motion_backend.resolve_motion_backend(
            project, ROOT, intent={"account_slug": "x-superplay-future-intelligence"})
        assert dna_decision["disabled"] is False, dna_decision
        assert dna_decision["effective_backend"] == "remotion", dna_decision
        assert dna_decision["source"] == "account_dna", dna_decision
        assert dna_decision["inputs_sha256"] != intent_decision["inputs_sha256"]


def test_preflight_motion_unset_has_no_external_runtime_dependency():
    from contentops.workflow import m5_preflight, motion_backend

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        repo = Path(tmp) / "repo"
        (repo / "scripts").mkdir(parents=True)
        (repo / "scripts" / "qc_visual.py").write_text("# qc\n", encoding="utf-8")
        project = Path(tmp) / "project"
        project.mkdir()
        (project / "project.yaml").write_text("id: unset-motion\n", encoding="utf-8")
        decision = motion_backend.resolve_motion_backend(project, repo)
        assert decision["disabled"] is False, decision
        assert decision["effective_backend"] is None, decision
        assert decision["source"] == "unset", decision
        preflight = m5_preflight.evaluate_preflight(
            repo, project=project,
            resolve_easel=lambda: {"status": "OK", "engine_id": "v0.3.0"})
        assert preflight["state"] == "READY", preflight
        assert "huashu_runtime" not in preflight["checks"]
        assert preflight["checks"]["motion_backend"]["effective_backend"] is None


def test_invalid_project_yaml_blocks_motion_resolution():
    from contentops.workflow import motion_backend

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("motion: [unclosed\n", encoding="utf-8")
        try:
            motion_backend.resolve_motion_backend(project, ROOT)
        except ValueError as exc:
            assert "project.yaml is invalid" in str(exc), str(exc)
        else:
            raise AssertionError("invalid project.yaml must block motion resolution")


def test_dna_motion_profile_fallback_and_pipeline_guard():
    from contentops.workflow import motion_backend

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        root = Path(tmp)
        accounts = root / "config" / "accounts"
        accounts.mkdir(parents=True)
        project = root / "project"
        project.mkdir()
        (project / "project.yaml").write_text(
            "id: dna-fallback\naccount_slug: fallback\n", encoding="utf-8")
        dna_path = accounts / "fallback.json"
        dna_path.write_text(json.dumps({
            "visual": {"motion_profile": {"backend": "remotion"}}}),
            encoding="utf-8")
        decision = motion_backend.resolve_motion_backend(project, root)
        assert decision["effective_backend"] == "remotion", decision
        assert decision["source"] == "account_dna", decision

        dna_path.write_text(json.dumps({
            "pipeline": "M4",
            "visual": {"motion_profile": {"backend": "remotion"}}}),
            encoding="utf-8")
        guarded = motion_backend.resolve_motion_backend(project, root)
        assert guarded["effective_backend"] is None, guarded
        assert guarded["source"] == "unset", guarded


def test_preflight_disabled_and_remotion_motion_are_ready_without_external_runtime():
    from contentops.workflow import m5_preflight

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        repo = Path(tmp) / "repo"
        (repo / "scripts").mkdir(parents=True)
        (repo / "scripts" / "qc_visual.py").write_text("# qc\n", encoding="utf-8")

        disabled = Path(tmp) / "disabled"
        disabled.mkdir()
        (disabled / "project.yaml").write_text(
            "id: disabled-probe\nmotion:\n  backend: none\n", encoding="utf-8")
        disabled_preflight = m5_preflight.evaluate_preflight(
            repo, project=disabled,
            resolve_easel=lambda: {"status": "OK", "engine_id": "v0.3.0"})
        assert disabled_preflight["state"] == "READY", disabled_preflight
        assert "huashu_runtime" not in disabled_preflight["checks"]
        assert disabled_preflight["checks"]["motion_backend"]["disabled"] is True

        clip = Path(tmp) / "clip"
        clip.mkdir()
        (clip / "project.yaml").write_text(
            "id: clip-probe\nmotion:\n  backend: remotion\n", encoding="utf-8")
        clip_preflight = m5_preflight.evaluate_preflight(
            repo, project=clip,
            resolve_easel=lambda: {"status": "OK", "engine_id": "v0.3.0"})
        assert clip_preflight["state"] == "READY", clip_preflight
        assert "huashu_runtime" not in clip_preflight["checks"]
        assert clip_preflight["checks"]["motion_backend"]["effective_backend"] == "remotion"


def test_motion_backend_parsing_fails_closed_on_corrupt_files():
    from contentops.workflow import motion_backend

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        base = Path(tmp)
        repo = base / "repo"
        accounts = repo / "config" / "accounts"
        accounts.mkdir(parents=True)
        (accounts / "future.json").write_text(json.dumps({
            "visual": {"motion_profile": {"backend": "huashu-art-motion"}}}),
            encoding="utf-8")

        project = base / "project"
        project.mkdir()
        yaml_path = project / "project.yaml"
        yaml_path.write_bytes(b"account_slug: future\nmotion: none\n\xff\xfe")
        try:
            motion_backend.resolve_motion_backend(project, repo)
        except ValueError as exc:
            assert "project.yaml" in str(exc), str(exc)
        else:
            raise AssertionError(
                "non-UTF8 project.yaml must not fall back to account DNA")

        yaml_path.write_text("- motion: none\n", encoding="utf-8")
        try:
            motion_backend.resolve_motion_backend(project, repo)
        except ValueError as exc:
            assert "project.yaml" in str(exc), str(exc)
        else:
            raise AssertionError("non-mapping project.yaml must fail closed")

        yaml_path.unlink()
        yaml_path.mkdir()
        try:
            motion_backend.resolve_motion_backend(project, repo)
        except ValueError as exc:
            assert "project.yaml" in str(exc), str(exc)
        else:
            raise AssertionError("unreadable project.yaml must fail closed")
        yaml_path.rmdir()

        yaml_path.write_text("id: intent-check\naccount_slug: future\n", encoding="utf-8")
        intent_path = project / "receipts" / "production-intent.json"
        intent_path.parent.mkdir(parents=True)
        for payload in ("{not json", "[]"):
            intent_path.write_text(payload, encoding="utf-8")
            try:
                motion_backend.resolve_motion_backend(project, repo)
            except ValueError as exc:
                assert "production-intent.json" in str(exc), str(exc)
            else:
                raise AssertionError(
                    f"malformed production-intent.json must fail closed: {payload!r}")


def test_preflight_receipt_rejects_wrong_schema_problems_and_links():
    from contentops.workflow import motion_backend

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp) / "project"
        project.mkdir()
        (project / "project.yaml").write_text(
            "id: preflight-guard\nmotion:\n  backend: none\n", encoding="utf-8")
        config = {"motion": "none"}
        decision = _seed_motion_preflight(project, config)
        assert decision["disabled"] is True, decision
        receipt = project / "receipts" / "m5-preflight.json"
        seeded_payload = json.loads(receipt.read_text(encoding="utf-8"))

        # Each tamper case starts from the pristine receipt so the earlier
        # schema mutation cannot mask the problems validation branch.
        for field, value, reason in (
            ("schema", "contentops.m5-preflight/v0",
             "preflight receipt schema is unsupported"),
            ("problems", ["HUASHU_RUNTIME_MISSING:test"],
             "preflight receipt records unresolved problems"),
        ):
            payload = copy.deepcopy(seeded_payload)
            payload[field] = value
            _write_json(receipt, payload)
            try:
                motion_backend.load_preflight_backend(project, ROOT, config=config)
            except ValueError as exc:
                assert "MOTION_PREFLIGHT_BLOCKED" in str(exc), (field, str(exc))
                assert reason in str(exc), (field, str(exc))
            else:
                raise AssertionError(f"preflight receipt with invalid {field} must be refused")

        receipt.unlink()
        outside = Path(tmp) / "outside-preflight.json"
        _write_json(outside, {
            "schema": "contentops.m5-preflight/v1", "state": "READY",
            "checks": {"motion_backend": decision}})
        try:
            receipt.symlink_to(outside)
        except (OSError, NotImplementedError):
            pass  # symbolic links unavailable on this host
        else:
            try:
                motion_backend.load_preflight_backend(project, ROOT, config=config)
            except ValueError as exc:
                assert "UNSAFE_PATH" in str(exc), str(exc)
            else:
                raise AssertionError("symlinked preflight receipt must be refused")



def test_proof_visual_shot_requires_an_evidence_reference():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        try:
            adapter.build_shots(
                lines=[{"id": "P-01", "asset_id": "A1", "narration": "proof"}],
                narration_lines=[{"line_id": "P-01", "start": 0, "duration": 4}],
                assets=_assets(project, video=False), repo_root=project,
                visual_shots=[{"shot_id": "P-01-proof", "segment_id": "P-01",
                               "asset_id": "A1", "visual_role": "proof"}])
        except adapter.StoryboardContractError as exc:
            assert "needs evidence_ref" in str(exc)
        else:
            raise AssertionError("proof visuals need a traceable evidence reference")


def test_reused_asset_needs_distinct_explanatory_variations_within_a_segment():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        visuals = [
            {"shot_id": "P-01-top", "segment_id": "P-01", "asset_id": "A1",
             "visual_role": "explain", "evidence_ref": "E-01"},
            {"shot_id": "P-01-detail", "segment_id": "P-01", "asset_id": "A1",
             "visual_role": "explain", "evidence_ref": "E-01"},
        ]
        options = {"lines": [{"id": "P-01", "asset_id": "A1", "narration": "explain"}],
                   "narration_lines": [{"line_id": "P-01", "start": 0, "duration": 4}],
                   "assets": _assets(project, video=False), "repo_root": project,
                   "visual_shots": visuals}
        try:
            adapter.build_shots(**options)
        except adapter.StoryboardContractError as exc:
            assert "distinct variation reasons" in str(exc)
        else:
            raise AssertionError("an identical screenshot cannot be duplicated without a new purpose")
        visuals[0]["variation"] = "overview crop of config class"
        visuals[1]["variation"] = "detail crop of cache thresholds"
        assert len(adapter.build_shots(**options)) == 2


def test_visual_qc_flags_adjacent_duplicate_assets_and_requires_visual_evidence():
    rows = [
        {"shot_id": "S1", "asset_id": "A1", "frame_dhash": "0123456789abcdef"},
        {"shot_id": "S2", "asset_id": "A1", "frame_dhash": "0123456789abcdef"},
    ]
    issues = qc_visual._shot_reuse_issues(rows)
    assert issues[0]["state"] == "FAIL"
    # Rewriting the explanation is not a visual change.
    rows[0]["variation"] = "overview of configuration structure"
    rows[1]["variation"] = "detail of semantic cache settings"
    assert qc_visual._shot_reuse_issues(rows)[0]["state"] == "FAIL"
    rows[0]["source_asset_id"] = "source-anchor-01"
    rows[1]["source_asset_id"] = "cache-region-02"
    rows[1]["content_hamming_delta"] = 22
    rows[1]["content_mae"] = 11.09
    released = qc_visual._shot_reuse_issues(rows)[0]
    assert released["state"] == "ALLOWED_WITH_VERIFIED_VISUAL_EVIDENCE"
    assert "distinct_source_asset_id" in released["evidence_basis"]
    assert qc_visual.hamming_distance("0000000000000000", "0000000000000007") == 3


def test_a_video_asset_reaches_the_storyboard_as_a_clip():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        shots = adapter.build_shots(lines=_lines(), narration_lines=_timings(),
                                    assets=_assets(project), repo_root=project)
        assert shots[0]["video"] == "work/media/beat-00.mp4"
        assert shots[0]["source_type"] == "video"


def test_a_still_asset_is_not_labelled_a_clip():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        shots = adapter.build_shots(lines=_lines(), narration_lines=_timings(),
                                    assets=_assets(project, video=False), repo_root=project)
        assert "video" not in shots[0]
        assert shots[0]["image"] == "work/media/beat-00.png"


def test_user_video_import_records_metadata_and_three_review_frames():
    from process_utils import hidden_run

    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        repo = base / "repo"
        project = repo / "projects" / "video-preview"
        source = base / "selected-media"
        source.mkdir()
        video = source / "sample.mp4"
        generated = hidden_run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc=size=96x160:rate=8:duration=2",
            "-pix_fmt", "yuv420p", str(video),
        ], timeout=60)
        assert generated.returncode == 0 and video.is_file()

        receipt = local_assets.import_local_assets(source, project, repo_root=repo)
        imported = {row["id"]: row for row in receipt["assets"]}
        parent = next(row for row in imported.values()
                      if row.get("type") == "USER_PROVIDED_VIDEO")
        summary = parent["video_summary"]
        assert summary["duration_s"] == 2.0
        assert summary["video_codec"] == "h264"
        assert summary["width"] == 96 and summary["height"] == 160
        samples = summary["sample_frames"]
        assert [row["timestamp_s"] for row in samples] == [0.1, 1.0, 1.75]
        assert all(row["id"] in imported for row in samples)
        assert receipt["contact_sheet"]["state"] == "READY"
        assert receipt["contact_sheet"]["items"] == 3
        assert "@" in receipt["contact_sheet"]["asset_cells"][0]["label"]
        assert receipt["distribution_authorized"] is False
        assert receipt["evidence_capable"] is False


def test_the_composer_key_and_the_receipt_key_agree():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        shots = adapter.build_shots(lines=_lines(), narration_lines=_timings(4.25),
                                    assets=_assets(project), repo_root=project)
        assert shots[0]["duration"] == shots[0]["duration_s"] == 4.25


def test_a_missing_asset_stops_the_build():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        assets = _assets(project)
        (project / "work" / "media" / "beat-00.mp4").unlink()
        try:
            adapter.build_shots(lines=_lines(), narration_lines=_timings(),
                                assets=assets, repo_root=project)
        except adapter.StoryboardContractError as exc:
            assert "missing on disk" in str(exc), exc
        else:
            raise AssertionError("a missing clip must not silently become a still")


def test_a_non_positive_duration_stops_the_build():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        try:
            adapter.build_shots(lines=_lines(), narration_lines=_timings(0),
                                assets=_assets(project), repo_root=project)
        except adapter.StoryboardContractError:
            pass
        else:
            raise AssertionError("a zero-length shot must be refused")


def test_misaligned_lines_and_timings_stop_the_build():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        try:
            adapter.build_shots(lines=_lines(), narration_lines=[],
                                assets=_assets(project), repo_root=project)
        except adapter.StoryboardContractError as exc:
            assert "not aligned" in str(exc), exc
        else:
            raise AssertionError("an unaligned timeline must be refused")


def test_the_same_asset_can_support_multiple_timeline_placements():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        lines = _lines() + _lines()
        shots = adapter.build_shots(lines=lines, narration_lines=_timings() + _timings(),
                                    assets=_assets(project), repo_root=project)
        assert len(shots) == 2
        assert [shot["asset_id"] for shot in shots] == ["A1", "A1"]
        assert shots[0]["source"] == shots[1]["source"]
        assert shots[0]["shot_id"] != shots[1]["shot_id"]


def test_local_asset_ocr_boxes_are_normalized_and_clamped():
    regions = raw_video_inputs._normalized_ocr_regions(
        [[[ [110, 220], [420, 220], [420, 340], [110, 340]],
          "MCP 工具调用", "0.94"],
         [[[1070, 1900], [1120, 1900], [1120, 1940], [1070, 1940]],
          "edge", 0.8],
         [[], "bad score", "oops"]],
        1080, 1920)
    assert regions == [
        {"text": "MCP 工具调用", "confidence": 0.94,
         "rect": [0.101852, 0.114583, 0.287037, 0.0625]},
        {"text": "edge", "confidence": 0.8,
         "rect": [0.990741, 0.989583, 0.009259, 0.010417]},
    ]
    assert raw_video_inputs._normalized_ocr_regions([], 0, 1920) == []


def test_source_snapshot_selects_verbatim_claim_relevant_lines():
    shown = raw_video_inputs._topical_source_lines(
        ["header", "unrelated setup", "cache = None", "other", "def hybrid_retrieval():",
         "    bm25 = retrieve_terms()", "    vector = retrieve_semantic()", "return results"],
        ["hybrid retrieval combines bm25 and semantic vector candidates"], limit=5)
    assert [line for _, line in shown] == [
        "def hybrid_retrieval():", "    bm25 = retrieve_terms()",
        "    vector = retrieve_semantic()", "return results"]
    assert [number for number, _ in shown] == [5, 6, 7, 8]


def test_runtime_readiness_checks_the_hyperframes_pin_not_m5_motion_probes():
    """ADR-031: readiness checks the pinned HyperFrames runtime, not M5 motion inputs."""
    import production_gates as gates
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        for rel, body in (("script/script.json", "{}"),
                          ("sources/assets.json", "{}"),
                          ("script/claims.json", "{}")):
            path = project / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        intent = {"account_slug": "x-superplay-future-intelligence",
                  "narration": "sapi"}
        (project / "project.yaml").write_text(
            "id: dna-motion\n"
            "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        ready_probe = {"ok": True, "problems": [], "version": "0.10.84",
                       "renderer": "hyperframes"}
        with mock.patch.object(gates, "_env_has", return_value=True), \
                mock.patch.object(gates, "_hyperframes_runtime_present",
                                  return_value=ready_probe):
            readiness = gates.runtime_readiness(project, intent, ROOT)
        # sources/source-refs.json was an M5 clip-motion input; the unified v2
        # chain renders native cards and no longer requires it.
        assert not any("source-refs.json" in problem
                       for problem in readiness["problems"]), readiness
        assert readiness["state"] == "RUNTIME_NOT_READY", readiness
        assert not readiness["ok"], readiness
        assert len(readiness["problems"]) == 1, readiness
        assert readiness["problems"][0].startswith("MINIMAX_ASR_AUTHORIZATION_REQUIRED:"), readiness
        missing_probe = {"ok": False,
                         "problems": ["HYPERFRAMES_RUNTIME_NOT_INSTALLED: fixture"],
                         "version": "0.10.84", "renderer": "hyperframes"}
        with mock.patch.object(gates, "_env_has", return_value=True), \
                mock.patch.object(gates, "_hyperframes_runtime_present",
                                  return_value=missing_probe):
            blocked = gates.runtime_readiness(project, intent, ROOT)
        assert any("HYPERFRAMES_RUNTIME_NOT_INSTALLED" in problem
                   for problem in blocked["problems"]), blocked
        # An explicit motion:none still leaves the audio authorization boundary
        # and never inspects provider credentials for SAPI.
        (project / "project.yaml").write_text(
            "id: dna-motion\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: none\n", encoding="utf-8")
        with mock.patch.object(gates, "_env_has", return_value=True) as has_key, \
                mock.patch.object(gates, "_hyperframes_runtime_present",
                                  return_value=ready_probe):
            readiness = gates.runtime_readiness(project, intent, ROOT)
        has_key.assert_not_called()  # SAPI must not inspect provider credentials.
        assert len(readiness["problems"]) == 1, readiness
        assert readiness["problems"][0].startswith("MINIMAX_ASR_AUTHORIZATION_REQUIRED:"), readiness


def test_implicit_single_shot_preserves_director_focus_and_variation():
    from contentops.media.storyboard_adapter import build_shots
    line = {"id": "N1", "narration": "核验输出。", "caption": "核验输出",
            "asset_id": "D", "visual_role": "explain",
            "visual_focus": "同一订单从120改成100", "variation": "边界值揭示"}
    shots = build_shots(lines=[line],
        narration_lines=[{"line_id":"N1","start":0,"duration":2}],
        assets={"D":{"type":"DIAGRAM","repo_path":"sample.svg"}},
        repo_root=ROOT)
    assert shots[0]["visual_focus"] == line["visual_focus"]
    assert shots[0]["variation"] == line["variation"]



def test_motion_backend_selection_is_per_shot_and_fail_closed():
    from contentops.workflow import m5_account_dna
    assert m5_account_dna._select_motion_backend({}, "remotion") == "remotion"
    assert m5_account_dna._select_motion_backend(
        {"motion_backend": "remotion"}, None) == "remotion"
    for bad in ("art-motion", "huashu-art-motion", "manim", "motion-canvas", "other"):
        try:
            m5_account_dna._select_motion_backend(
                {"backend": bad}, "remotion", blocked_error=Blocked)
        except Blocked as exc:
            assert "unsupported motion backend" in str(exc)
        else:
            raise AssertionError("retired or unknown motion backends must not be routed")



def test_motion_plan_uses_the_code_snapshot_for_the_claimed_source_file():
    from contentops.workflow.m5_motion_stage import source_snapshot_for_refs
    refs = [{"path": "projects/demo/sources/research-candidates/files/src/engine.py"}]
    assets = [
        {"id": "source-anchor-01", "type": "CODE_SNAPSHOT",
         "source_document": "sources/research-candidates/files/src/config.py"},
        {"id": "source-anchor-02", "type": "CODE_SNAPSHOT",
         "source_document": "sources/research-candidates/files/src/engine.py"},
        {"id": "generated-video", "type": "GENERATED_VIDEO",
         "source_document": "sources/research-candidates/files/src/engine.py"},
    ]
    assert source_snapshot_for_refs(refs, assets) == "source-anchor-02"



def test_auto_profile_motion_receipt_replaces_the_still_on_the_m5_timeline():
    from contentops.workflow.m5_storyboard_stage import planned_visual_slots, stage_storyboard
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        source = project / "assets" / "source.png"
        clip = project / "assets" / "generated" / "huashu" / "huashu-P-01.mp4"
        source.parent.mkdir(parents=True)
        clip.parent.mkdir(parents=True)
        source.write_bytes(b"registered user source still")
        clip.write_bytes(b"generated Huashu motion clip")
        script = {"schema": "contentops.m5-script/v1", "lines": [{
            "id": "P-01", "asset_id": "source-01", "claim": "C-01",
            "narration": "先召回，再融合候选。", "caption": "两路召回",
        }]}
        script_path = project / "script" / "script.json"
        script_path.parent.mkdir(parents=True)
        script_path.write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
        motion_receipt = {
            "schema": "contentops.m5-motion-stage/v1", "backend": "huashu-art-motion",
            "state": "OK", "script_sha256": _payload_sha(script),
            "shots": [{"placement_id": "P-01", "asset_id": "huashu-P-01"}],
        }
        (project / "receipts" / "motion-stage.json").parent.mkdir(parents=True)
        motion_receipt["narration_timeline_sha256"] = _payload_sha({"slots":
            planned_visual_slots(script, {"duration_s":4.0, "lines":[{"start":0.0, "duration":4.0}]},
                                 blocked_error=Blocked),
            "narration_lines":[{"start":0.0, "duration":4.0}], "duration_s":4.0})
        (project / "receipts" / "motion-stage.json").write_text(
            json.dumps(motion_receipt), encoding="utf-8")
        assets = {
            "source-01": {"id": "source-01", "type": "REAL_SCREENSHOT",
                          "repo_path": source.relative_to(ROOT).as_posix()},
            "huashu-P-01": {"id": "huashu-P-01", "type": "GENERATED_VIDEO",
                            "repo_path": clip.relative_to(ROOT).as_posix(),
                            "generated": True},
        }
        narration = {"lines": [{"start": 0.0, "duration": 4.0}],
                     "duration_s": 4.0, "voice_provider": "existing"}

        def board(cfg, script_arg, voice):
            return stage_storyboard(
                project, cfg, script_arg, voice, {}, assets, repo_root=ROOT,
                blocked_error=Blocked, payload_sha256=_payload_sha,
                relative_label=str, write_json=_write_json,
                align=lambda *_args, **_kwargs: [])

        result = board({"target": {"resolution": "1080x1920"}}, script, narration)
        shot = result["storyboard"]["shots"][0]
        assert shot["video"] == clip.relative_to(ROOT).as_posix()
        assert result["storyboard"]["generated_visuals"]["asset_ids"] == ["huashu-P-01"]

        # Explicit and auto-profile motion must both reject an old successful
        # receipt. Same slot boundaries do not make a shifted narration cue current.
        changed_voice = {**narration, "duration_s": 4.5}
        shifted_voice = {**narration, "lines":[{"start":0.25,"duration":3.75}]}
        for cfg in ({}, {"motion": {"backend": "huashu-art-motion"}}):
            for voice in (changed_voice, shifted_voice):
                try:
                    board(cfg, script, voice)
                except Blocked as exc:
                    assert "narration timeline" in str(exc)
                else:
                    raise AssertionError("old timed motion cannot enter the new narration clock")
        changed_script = json.loads(json.dumps(script))
        changed_script["lines"][0]["narration"] = "重排候选并输出结果。"
        changed_script["lines"][0]["motion_asset_id"] = "huashu-P-01"
        script_path.write_text(json.dumps(changed_script, ensure_ascii=False), encoding="utf-8")
        for cfg in ({}, {"motion": {"backend":"huashu-art-motion"}}):
            try:
                board(cfg, changed_script, narration)
            except Blocked as exc:
                assert "does not match" in str(exc)
            else:
                raise AssertionError("a stale successful receipt cannot silently reuse the line-level clip")



def test_preflight_records_effective_backend_and_stage_consumes_the_record():
    from contentops.workflow import m5_preflight
    from contentops.workflow.m5_motion_stage import stage_motion as run_motion

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "id: preflight-none\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: none\n", encoding="utf-8")

        def write_json(path, payload):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload), encoding="utf-8")

        preflight = m5_preflight.run_preflight(
            project, ROOT,
            resolve_easel=lambda: {"status": "OK", "engine_id": "v0.3.0"},
            write_json=write_json)
        record = preflight["checks"]["motion_backend"]
        assert record["state"] == "READY", record
        assert record["disabled"] is True, record
        assert record["effective_backend"] is None, record
        assert record["source"] == "explicit_none", record
        receipt = json.loads(
            (project / "receipts" / "m5-preflight.json").read_text(encoding="utf-8"))
        assert receipt["checks"]["motion_backend"] == record

        kw = dict(
            require_copy_review=False,
            narration={"lines": [{"line_id": "P-01", "duration": 3.0}]},
            repo_root=ROOT, blocked_error=ValueError, write_json=write_json,
            payload_sha256=lambda obj: hashlib.sha256(
                json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
            declared_motion_none=lambda *_: False,
            select_motion_backend=lambda shot, default: default,
            python_executable=lambda: sys.executable)
        script = {"lines": [{"id": "P-01", "asset_id": "A1"}]}
        config = {"account_slug": "x-superplay-future-intelligence"}
        with _forbidden_runner() as run:
            result = run_motion(project, config, script, hidden_run=run, **kw)
        assert result == {"state": "NOT_CONFIGURED", "shots": 0}, result
        run.assert_not_called()

        (project / "project.yaml").write_text(
            "id: preflight-none\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: remotion\n", encoding="utf-8")
        with _forbidden_runner() as run:
            try:
                run_motion(project, config, script, hidden_run=run, **kw)
            except ValueError as exc:
                assert "MOTION_PREFLIGHT_STALE" in str(exc), str(exc)
            else:
                raise AssertionError("stale preflight decision must block the motion stage")
        run.assert_not_called()


def test_stage_motion_requires_a_valid_preflight_receipt():
    from contentops.workflow import m5_account_dna
    from contentops.workflow.m5_motion_stage import stage_motion as run_motion

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "id: require-preflight\n"
            "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        config = {"account_slug": "x-superplay-future-intelligence"}
        kw = dict(
            require_copy_review=False, repo_root=ROOT, blocked_error=ValueError,
            write_json=_write_json,
            payload_sha256=lambda obj: hashlib.sha256(
                json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
            declared_motion_none=m5_account_dna._declared_motion_none,
            select_motion_backend=lambda shot, default: default,
            python_executable=lambda: sys.executable)
        script = {"lines": [{"id": "P-01", "asset_id": "A1"}]}
        with _forbidden_runner() as run:
            try:
                run_motion(project, config, script, hidden_run=run, **kw)
            except ValueError as exc:
                assert "MOTION_PREFLIGHT_REQUIRED" in str(exc), str(exc)
            else:
                raise AssertionError("missing preflight receipt must block the motion stage")
        run.assert_not_called()
        assert not (project / "receipts" / "motion-stage.json").exists()

        path = project / "receipts" / "m5-preflight.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{not json", encoding="utf-8")
        with _forbidden_runner() as run:
            try:
                run_motion(project, config, script, hidden_run=run, **kw)
            except ValueError as exc:
                assert "MOTION_PREFLIGHT_BLOCKED" in str(exc), str(exc)
            else:
                raise AssertionError("malformed preflight receipt must block the motion stage")
        run.assert_not_called()

        _seed_motion_preflight(project, config)
        blocked = json.loads(path.read_text(encoding="utf-8"))
        blocked["state"] = "BLOCKED"
        _write_json(path, blocked)
        with _forbidden_runner() as run:
            try:
                run_motion(project, config, script, hidden_run=run, **kw)
            except ValueError as exc:
                assert "MOTION_PREFLIGHT_BLOCKED" in str(exc), str(exc)
            else:
                raise AssertionError("blocked preflight receipt must block the motion stage")
        run.assert_not_called()


def test_preflight_receipt_field_parity_and_backend_validation_fail_closed():
    from contentops.workflow import m5_account_dna
    from contentops.workflow.m5_motion_stage import stage_motion as run_motion

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "id: parity-preflight\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: remotion\n", encoding="utf-8")
        config = {"account_slug": "x-superplay-future-intelligence"}
        decision = _seed_motion_preflight(project, config)
        assert decision["effective_backend"] == "remotion", decision
        path = project / "receipts" / "m5-preflight.json"
        kw = dict(
            require_copy_review=False, repo_root=ROOT, blocked_error=ValueError,
            write_json=_write_json,
            payload_sha256=lambda obj: hashlib.sha256(
                json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
            declared_motion_none=m5_account_dna._declared_motion_none,
            select_motion_backend=lambda shot, default: default,
            python_executable=lambda: sys.executable)
        script = {"lines": [{"id": "P-01", "asset_id": "A1"}]}
        seeded_payload = json.loads(path.read_text(encoding="utf-8"))
        for field, value in (("schema", "contentops.motion-backend/v0"),
                             ("disabled", True),
                             ("source", "explicit_none")):
            tampered = copy.deepcopy(seeded_payload)
            tampered["checks"]["motion_backend"][field] = value
            _write_json(path, tampered)
            with _forbidden_runner() as run:
                try:
                    run_motion(project, config, script, hidden_run=run, **kw)
                except ValueError as exc:
                    assert "MOTION_PREFLIGHT_STALE" in str(exc), (field, str(exc))
                    assert "motion decision changed after preflight" in str(exc), (
                        field, str(exc))
                else:
                    raise AssertionError(f"tampered {field} must block the motion stage")
            run.assert_not_called()

        for bad_backend in ("evil-backend", "manim", "huashu-art-motion"):
            tampered = copy.deepcopy(seeded_payload)
            tampered["checks"]["motion_backend"]["effective_backend"] = bad_backend
            _write_json(path, tampered)
            with _forbidden_runner() as run:
                try:
                    run_motion(project, config, script, hidden_run=run, **kw)
                except ValueError as exc:
                    assert "MOTION_PREFLIGHT_BLOCKED" in str(exc), str(exc)
                else:
                    raise AssertionError("unsupported preflight backend must block the stage")
            run.assert_not_called()


def test_explicit_motion_none_is_not_blocked_by_broken_dna():
    from contentops.workflow import m5_account_dna
    from contentops.workflow.m5_motion_stage import stage_motion as run_motion

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        repo_root = project / "repo"
        (repo_root / "config" / "accounts").mkdir(parents=True)
        (repo_root / "config" / "accounts" / "broken.json").write_text(
            "{invalid", encoding="utf-8")
        config = {"account_slug": "broken", "motion": "none"}
        kw = dict(
            require_copy_review=False, repo_root=repo_root, blocked_error=ValueError,
            write_json=_write_json,
            payload_sha256=lambda obj: hashlib.sha256(
                json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
            declared_motion_none=m5_account_dna._declared_motion_none,
            select_motion_backend=lambda shot, default: default,
            python_executable=lambda: sys.executable)
        with _forbidden_runner() as run:
            result = run_motion(
                project, config, {"lines": [{"id": "P-01", "asset_id": "A1"}]},
                hidden_run=run, **kw)
        assert result == {"state": "NOT_CONFIGURED", "shots": 0}, result
        run.assert_not_called()


def test_preflight_disabled_decision_skips_broken_dna_load():
    from contentops.workflow import m5_account_dna
    from contentops.workflow.m5_motion_stage import stage_motion as run_motion

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp) / "project"
        repo = Path(tmp) / "repo"
        (repo / "config" / "accounts").mkdir(parents=True)
        (repo / "config" / "accounts" / "broken.json").write_text("{invalid", encoding="utf-8")
        project.mkdir()
        (project / "project.yaml").write_text(
            "id: disabled-broken-dna\naccount_slug: broken\nmotion:\n  backend: none\n",
            encoding="utf-8")
        config = {"account_slug": "broken"}
        _seed_motion_preflight(project, config, repo_root=repo)
        kw = dict(
            require_copy_review=False, repo_root=repo, blocked_error=ValueError,
            write_json=_write_json,
            payload_sha256=lambda obj: hashlib.sha256(
                json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
            declared_motion_none=lambda *_: False,
            select_motion_backend=lambda shot, default: default,
            python_executable=lambda: sys.executable)
        with _forbidden_runner() as run:
            result = run_motion(
                project, config, {"lines": [{"id": "P-01", "asset_id": "A1"}]},
                hidden_run=run, **kw)
        assert result == {"state": "NOT_CONFIGURED", "shots": 0}, result
        run.assert_not_called()


def test_motion_stage_without_preflight_allows_unset_but_blocks_configured():
    from contentops.workflow import m5_account_dna
    from contentops.workflow.m5_motion_stage import stage_motion as run_motion

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "id: skip-compose-unset\n", encoding="utf-8")
        kw = dict(
            require_copy_review=False, repo_root=ROOT, blocked_error=ValueError,
            write_json=_write_json,
            payload_sha256=lambda obj: hashlib.sha256(
                json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
            declared_motion_none=m5_account_dna._declared_motion_none,
            select_motion_backend=lambda shot, default: default,
            python_executable=lambda: sys.executable)
        script = {"lines": [{"id": "P-01", "asset_id": "A1"}]}
        with _forbidden_runner() as run:
            result = run_motion(
                project, {"id": "skip-compose-unset"}, script,
                hidden_run=run, **kw)
        assert result == {"state": "NOT_CONFIGURED", "shots": 0}, result
        run.assert_not_called()

        (project / "project.yaml").write_text(
            "id: skip-compose-configured\nmotion:\n  backend: remotion\n",
            encoding="utf-8")
        with _forbidden_runner() as run:
            try:
                run_motion(
                    project, {"id": "skip-compose-configured"}, script,
                    hidden_run=run, **kw)
            except ValueError as exc:
                assert "MOTION_PREFLIGHT_REQUIRED" in str(exc), str(exc)
            else:
                raise AssertionError(
                    "configured motion without a preflight receipt must block")
        run.assert_not_called()



TESTS = (
    test_visual_gate_states_are_fail_closed_and_never_approve_publication,
    test_explicit_motion_none_is_persisted_and_not_overridden_by_dna,
    test_retired_motion_backend_in_intent_is_refused,
    test_source_refs_mirrored_in_yaml_and_sidecar_are_deduplicated,
    test_c_motion_preserves_only_ocr_matched_local_screenshots,
    test_storyboard_preserves_each_narration_pause_inside_its_own_shot,
    test_one_measured_narration_segment_can_cover_multiple_visual_shots,
    test_canonical_visual_clock_keeps_absolute_cues_and_full_audio_coverage,
    test_canonical_visual_clock_refuses_collapsed_slots_even_with_lead_in,
    test_retired_project_motion_backend_fails_style_audio_gate,
    test_retained_motion_timing_cannot_trim_the_last_action,
    test_explicit_motion_plan_must_match_current_retained_slot_before_render,
    test_measured_motion_stage_preflights_every_slot_before_any_render,
    test_stale_automatic_motion_receipt_blocks_before_cached_clip_reuse,
    test_subtitle_sparse_reading_holds_only_allow_current_verified_pcm_silence,
    test_single_motion_backend_resolver_resolves_explicit_none_once,
    test_preflight_motion_unset_has_no_external_runtime_dependency,
    test_invalid_project_yaml_blocks_motion_resolution,
    test_dna_motion_profile_fallback_and_pipeline_guard,
    test_preflight_disabled_and_remotion_motion_are_ready_without_external_runtime,
    test_motion_backend_parsing_fails_closed_on_corrupt_files,
    test_preflight_receipt_rejects_wrong_schema_problems_and_links,
    test_proof_visual_shot_requires_an_evidence_reference,
    test_reused_asset_needs_distinct_explanatory_variations_within_a_segment,
    test_visual_qc_flags_adjacent_duplicate_assets_and_requires_visual_evidence,
    test_a_video_asset_reaches_the_storyboard_as_a_clip,
    test_a_still_asset_is_not_labelled_a_clip,
    test_user_video_import_records_metadata_and_three_review_frames,
    test_the_composer_key_and_the_receipt_key_agree,
    test_a_missing_asset_stops_the_build,
    test_a_non_positive_duration_stops_the_build,
    test_misaligned_lines_and_timings_stop_the_build,
    test_the_same_asset_can_support_multiple_timeline_placements,
    test_local_asset_ocr_boxes_are_normalized_and_clamped,
    test_source_snapshot_selects_verbatim_claim_relevant_lines,
    test_runtime_readiness_checks_the_hyperframes_pin_not_m5_motion_probes,
    test_implicit_single_shot_preserves_director_focus_and_variation,
    test_motion_backend_selection_is_per_shot_and_fail_closed,
    test_motion_plan_uses_the_code_snapshot_for_the_claimed_source_file,
    test_auto_profile_motion_receipt_replaces_the_still_on_the_m5_timeline,
    test_preflight_records_effective_backend_and_stage_consumes_the_record,
    test_stage_motion_requires_a_valid_preflight_receipt,
    test_preflight_receipt_field_parity_and_backend_validation_fail_closed,
    test_explicit_motion_none_is_not_blocked_by_broken_dna,
    test_preflight_disabled_decision_skips_broken_dna_load,
    test_motion_stage_without_preflight_allows_unset_but_blocks_configured,
)


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "motion chain contracts")


if __name__ == "__main__":
    raise SystemExit(main())
