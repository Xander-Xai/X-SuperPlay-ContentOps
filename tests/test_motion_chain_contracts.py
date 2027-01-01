"""Storyboard, visual-gate and source-asset contracts kept after ADR-031.

Shared, engine-neutral primitives that survive the legacy M5 motion stage:
storyboard construction and alignment, the local visual gate, OCR/local asset
normalisation, retained-slot cue timing and direct-evidence checks. The old
motion-backend resolver, preflight receipt and motion/storyboard stages were
deleted as dead M5 code. Offline only: synthetic fixtures, no provider, no
network.

Run: python tests/test_motion_chain_contracts.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import qc_visual  # noqa: E402
import raw_video_inputs  # noqa: E402
from contentops.media import storyboard_adapter as adapter  # noqa: E402
from contentops.media import local_assets, motion_planner, visual_gate  # noqa: E402


class Blocked(RuntimeError):
    """Local refusal type passed as the stage blocked_error seam."""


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
    assert visual_gate.evaluate_visual_report(
        {}, frame_sampling_valid=True)["state"] == "BLOCKED"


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


def test_weighted_shots_fill_one_narration_line_with_exact_boundaries():
    from contentops.workflow.m5_storyboard_stage import align_shots_to_narration
    shots = [{"shot_id": f"s{index}", "segment_id": "P-01",
              "duration_weight": weight}
             for index, weight in enumerate([1, 2, 3, 4])]
    timings = [{"line_id": "P-01", "start": 0.0, "duration": 10.0}]
    aligned = align_shots_to_narration(shots, timings, blocked_error=Blocked)
    assert [(shot["start"], shot["end"], shot["duration"]) for shot in aligned] == [
        (0.0, 1.0, 1.0), (1.0, 3.0, 2.0), (3.0, 6.0, 3.0), (6.0, 10.0, 4.0)]
    assert [shot["segment_id"] for shot in aligned] == ["P-01"] * 4
    thirds = [{"shot_id": f"t{index}", "segment_id": "P-02", "duration_weight": 1}
              for index in range(3)]
    aligned_thirds = align_shots_to_narration(
        thirds, [{"line_id": "P-02", "start": 0.0, "duration": 1.0}],
        blocked_error=Blocked)
    assert [(shot["start"], shot["end"], shot["duration"])
            for shot in aligned_thirds] == [
        (0.0, 0.333, 0.333), (0.333, 0.667, 0.334), (0.667, 1.0, 0.333)]


TESTS = (
    test_weighted_shots_fill_one_narration_line_with_exact_boundaries,
    test_visual_gate_states_are_fail_closed_and_never_approve_publication,
    test_explicit_motion_none_is_persisted_and_not_overridden_by_dna,
    test_retired_motion_backend_in_intent_is_refused,
    test_source_refs_mirrored_in_yaml_and_sidecar_are_deduplicated,
    test_storyboard_preserves_each_narration_pause_inside_its_own_shot,
    test_one_measured_narration_segment_can_cover_multiple_visual_shots,
    test_canonical_visual_clock_keeps_absolute_cues_and_full_audio_coverage,
    test_canonical_visual_clock_refuses_collapsed_slots_even_with_lead_in,
    test_retired_project_motion_backend_fails_style_audio_gate,
    test_retained_motion_timing_cannot_trim_the_last_action,
    test_subtitle_sparse_reading_holds_only_allow_current_verified_pcm_silence,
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
)


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "motion chain contracts")


if __name__ == "__main__":
    raise SystemExit(main())
