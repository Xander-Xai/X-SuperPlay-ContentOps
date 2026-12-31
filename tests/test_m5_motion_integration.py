"""M5 must be able to place a video shot, and must never substitute a still or a
different voice when the declared one is unavailable.

The failure this prevents, twice over:

- M5 built its own storyboard with ``image`` and a literal ``"motion": "static"``,
  so a rendered clip in the manifest could not reach the composer at all;
- asking for a narration source the build could not reach returned a SAPI track
  that looked like a success.
"""
from __future__ import annotations

import copy
import hashlib
import inspect
import io
import json
import sys
import tempfile
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Several tests place their tempdirs under ROOT/.verify-tmp. That directory is
# gitignored, so a clean CI checkout does not have it -- create it before the
# first TemporaryDirectory(dir=...) call, or the module dies at import time and
# takes all 56 tests down with it.
(ROOT / ".verify-tmp").mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import m5_production  # noqa: E402
import produce_video  # noqa: E402
import generate_h3_shot  # noqa: E402
import qc_visual  # noqa: E402
import huashu_motion_adapter  # noqa: E402
import huashu_motion_backend  # noqa: E402
import raw_video_inputs  # noqa: E402
from contentops.media import storyboard_adapter as adapter  # noqa: E402
from contentops.media import animation_backend, local_assets, motion_planner, visual_gate  # noqa: E402


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write_current_quality(target, slug, video):
    receipts = target / "receipts"
    receipts.mkdir(exist_ok=True)
    target_ref = f"project://final/{slug}.mp4"
    digest = hashlib.sha256(video.read_bytes()).hexdigest()
    sheet = receipts / "visual-contact-sheet.png"
    sheet.write_bytes(b"contact sheet fixture")
    qc = {
        "schema": "contentops.qc-canonical/v1", "currency": "CURRENT", "overall": "PASS",
        "graded_target": target_ref, "graded_video_sha256": digest, "checks": [],
        "m5_checks": {"blocked": False, "audio_stream": True},
    }
    (receipts / f"qc-report-{slug}.json").write_text(json.dumps(qc), encoding="utf-8")
    visual = {
        "status": "PASS", "video_sha256": digest,
        "contact_sheet": "project://receipts/visual-contact-sheet.png",
        "contact_sheet_sha256": hashlib.sha256(sheet.read_bytes()).hexdigest(),
        "summary": {"extraction_failures": 0},
    }
    visual_path = receipts / "visual-qc.json"
    visual_path.write_text(json.dumps(visual), encoding="utf-8")
    gate = {
        "schema": "contentops.visual-gate/v1", "state": "PASS", "video_sha256": digest,
        "contact_sheet": "project://receipts/visual-contact-sheet.png",
        "contact_sheet_sha256": hashlib.sha256(sheet.read_bytes()).hexdigest(),
        "visual_qc_sha256": hashlib.sha256(visual_path.read_bytes()).hexdigest(),
        "frame_sampling": "PASS", "frame_sampling_failures": 0,
    }
    (receipts / "visual-gate.json").write_text(json.dumps(gate), encoding="utf-8")
    from contentops.workflow.m5_review_stage import current_quality_evidence
    return current_quality_evidence(target, target_ref, digest)


def _final_identity(target, slug, video):
    story = target / "script/storyboard.json"
    story.parent.mkdir(parents=True, exist_ok=True)
    story.write_bytes(b'{"shots": []}')
    digest = hashlib.sha256(video.read_bytes()).hexdigest()
    return {
        "schema": "contentops.video-final-identity/v1", "compose_attempt": "a" * 32,
        "storyboard_sha256": hashlib.sha256(story.read_bytes()).hexdigest(),
        "base_sha256": digest, "avatar_state": "NOT_REQUESTED",
        "target": f"project://final/{slug}.mp4", "video_sha256": digest,
    }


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


def _huashu_project():
    temporary = tempfile.TemporaryDirectory(dir=ROOT / "projects",
                                             prefix="test-huashu-local-")
    project = Path(temporary.name)
    (project / "project.yaml").write_text(
        "id: local-motion-test\naccount_slug: x-superplay-future-intelligence\n",
        encoding="utf-8")
    for relative, payload in {
        "script/script.json": {"lines": [{"id": "P-01", "asset_id": "source-01",
                                             "claim": "C-01", "narration": "RAG 检索机制"}]},
        "script/claims.json": {"claims": [{"id": "C-01", "artifacts": ["E-01"]}]},
        "script/assets.json": {"assets": {}},
        "sources/source-refs.json": {"refs": [{"id": "E-01", "path": "README.md"}]},
        "sources/assets.json": {"assets": []},
        "motion/auto/shot.json": {"grammar": "y3_whiteboard", "duration": 3.0,
                                  "fps": 30, "width": 1080, "height": 1920,
                                  "cues": [{"at": 0.0, "kind": "draw", "text": "RAG"}]},
    }.items():
        path = project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return temporary, project


@contextmanager
def _fake_huashu_runtime():
    """Yield a minimal local Huashu Motion runtime for hermetic auto-film tests.

    Mirrors the files ``huashu_motion_backend.author_auto_film`` reads from
    ``resolve_runtime()`` so the test never depends on a host-installed runtime.
    """
    (ROOT / ".verify-tmp").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp",
                                      prefix="fake-huashu-runtime-") as temp:
        runtime = Path(temp)
        for relative, payload in {
            "cli/om.js": "// fixture CLI entrypoint\n",
            "package.json": json.dumps({"version": "fixture-runtime"}),
            "templates/blank/vendor/gsap.min.js": "// fixture gsap\n",
            "templates/blank/vendor/GSAP-LICENSE.html": "<!-- fixture license -->\n",
            "fonts/NotoSansSC-500.woff": "font-500-fixture",
            "fonts/NotoSansSC-700.woff": "font-700-fixture",
            "fonts/OFL.txt": "OFL fixture\n",
        }.items():
            path = runtime / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(payload, encoding="utf-8")
        yield runtime


def test_huashu_diagnostic_account_id_is_scoped_to_the_clip_adapter(tmp_path):
    project = tmp_path / "diagnostic-project"
    project.mkdir()
    (project / "project.yaml").write_text(
        "id: p2-diagnostic\n"
        "motion:\n"
        "  backend: huashu-art-motion\n"
        "  diagnostic_account_id: x-superplay-future-intelligence\n",
        encoding="utf-8",
    )
    assert huashu_motion_adapter._project_account(project) == (
        "x-superplay-future-intelligence")
    # The diagnostic identity must not become a top-level M5 account binding:
    # ASR backcheck, human-review and publication gates stay untouched.
    assert m5_production._declared_account({
        "motion": {"diagnostic_account_id": "x-superplay-future-intelligence"}
    }) == ""


def test_visual_gate_states_are_fail_closed_and_never_approve_publication():
    passed = visual_gate.evaluate_film_gate(
        {"gate_light": "green", "verdict": "pass", "fast_ratio": 0.08}, 0)
    assert passed["state"] == "PASS"
    assert passed["metrics"]["fast_ratio"] == 0.08
    assert passed["production_ready"] is False
    assert passed["publish_authorized"] is False
    assert passed["human_review"] == "PENDING_FOUNDER_REVIEW"
    assert visual_gate.evaluate_film_gate(
        {"gate_light": "yellow", "verdict": "pass"}, 0)["state"] == "WARN"
    assert visual_gate.evaluate_film_gate(
        {"gate_light": "red", "verdict": "red"}, 2)["state"] == "FAIL"


def test_source_refs_mirrored_in_yaml_and_sidecar_are_deduplicated(tmp_path):
    ref = {"id": "E-01", "type": "document", "title": "README",
           "path": "README.md", "permission": "LICENSED"}
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "source-refs.json").write_text(json.dumps({
        "schema": m5_production.SOURCE_REFS_SCHEMA, "refs": [ref],
    }), encoding="utf-8")
    assert m5_production._declared_source_refs(
        tmp_path, {"source_refs": [ref]}) == [ref]

    conflict = dict(ref, path="other/README.md")
    (sources / "source-refs.json").write_text(json.dumps({
        "schema": m5_production.SOURCE_REFS_SCHEMA, "refs": [conflict],
    }), encoding="utf-8")
    try:
        m5_production._declared_source_refs(tmp_path, {"source_refs": [ref]})
    except m5_production.M5Blocked as exc:
        assert "conflicting duplicate source id" in str(exc)
    else:
        raise AssertionError("conflicting evidence declarations must fail closed")


def test_c_motion_preserves_only_ocr_matched_local_screenshots(tmp_path):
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
    assert m5_production._ocr_local_asset_for_placement(
        tmp_path, placement, [screenshot]) == asset_id

    # A user asset without the OCR receipt cannot override claim-bound source.
    (tmp_path / "receipts" / "local-asset-semantic-map.json").write_text(
        json.dumps({"state": "OCR_MATCHED", "matches": []}), encoding="utf-8")
    assert m5_production._ocr_local_asset_for_placement(
        tmp_path, placement, [screenshot]) is None
    assert visual_gate.evaluate_film_gate(
        {"gate_light": "green", "verdict": "green"}, 2)["state"] == "BLOCKED"
    assert visual_gate.evaluate_film_gate(
        {"gate_light": "green", "verdict": "yellow"}, 0)["state"] == "BLOCKED"


def test_huashu_preflight_auto_and_review_allow_local_preview_without_grant():
    temporary, project = _huashu_project()
    route = {"verdict": "RESOLVABLE", "reason": "RESOLVABLE",
             "execution_authorized": False,
             "capability": {"provider": {"path_permitted": True,
                                             "network": False, "paid": False,
                                             "cross_project_reuse": False}}}
    runtime = {"skill_id": "huashu-art-motion", "version": "1.2.0"}
    try:
        with mock.patch.object(huashu_motion_adapter.skill_route,
                               "resolve_capability", return_value=route), \
                mock.patch.object(huashu_motion_adapter, "_runtime", return_value=runtime):
            for mode in ("AUTO", "REVIEW"):
                capture = io.StringIO()
                with mock.patch("sys.stdout", capture):
                    code = huashu_motion_adapter.main([
                        str(project), "--preflight", "--mode", mode, "--json"])
                payload = json.loads(capture.getvalue())
                assert code == 0 and payload["state"] == "READY"
                assert payload["execution_policy"] == {
                    "state": "LOCAL_ONLY_PERMITTED", "project_grant_required": False,
                    "network": False, "paid": False, "publication": False,
                    "technical_preview_requires_copy_review": False}
                assert payload["copy_review"].get("state") != "APPROVED"
            capture = io.StringIO()
            with mock.patch("sys.stdout", capture):
                code = huashu_motion_adapter.main([
                    str(project), "--preflight", "--mode", "STRICT", "--json"])
            strict_payload = json.loads(capture.getvalue())
            assert code != 0 and strict_payload["state"] == "BLOCKED"
            assert any(item.startswith("COPY_REVIEW_")
                       for item in strict_payload["problems"])
    finally:
        temporary.cleanup()


def test_huashu_local_effect_policy_does_not_authorize_paid_or_publish_effects():
    registry = json.loads((ROOT / "runtime" / "skill-registry.json").read_text(
        encoding="utf-8"))
    entry = next(row for row in registry["skills"]
                 if row.get("id") == "x-superplay-huashu-motion")
    provider = entry["provider"]
    execution = entry["execution"]
    assert provider["path_permitted"] is True
    assert provider["network"] is False
    assert provider["paid"] is False
    assert provider["cross_project_reuse"] is False
    assert execution["authorizes_execution"] is False
    assert execution["project_grant_required"] is False
    assert "publication clearance" in entry["rights"]["scope"]


def test_huashu_auto_local_render_runs_repeated_shots_without_grant():
    temporary, project = _huashu_project()
    route = {"verdict": "RESOLVABLE", "reason": "RESOLVABLE",
             "execution_authorized": False, "capability": {}}
    runtime = {"skill_id": "huashu-art-motion", "version": "1.2.0"}
    try:
        with mock.patch.object(huashu_motion_adapter.skill_route,
                               "resolve_capability", return_value=route), \
                mock.patch.object(huashu_motion_adapter, "_runtime", return_value=runtime), \
                mock.patch.object(huashu_motion_adapter, "_render",
                                  side_effect=[{"asset_id": "huashu-P-01"},
                                               {"asset_id": "huashu-P-02"},
                                               {"asset_id": "huashu-P-03"}]) as render:
            results = []
            for index in range(1, 4):
                capture = io.StringIO()
                with mock.patch("sys.stdout", capture):
                    code = huashu_motion_adapter.main([
                        str(project), "--render", "--mode", "AUTO",
                        "--spec", "motion/auto/shot.json",
                        "--placement-id", f"P-0{index}",
                        "--asset-id", f"huashu-P-0{index}", "--json"])
                assert code == 0, capture.getvalue()
                results.append(json.loads(capture.getvalue()))
        assert render.call_count == 3
        assert [item["execution"]["state"] for item in results] == [
            "EXECUTED", "EXECUTED", "EXECUTED"]
        for item in results:
            assert item["decision"]["state"] == "NOT_REQUIRED_LOCAL_ONLY"
            assert item["decision"]["execution_authorized"] is False
            assert item["production_ready"] is False
            assert item["publish_authorized"] is False
        assert not (project / "receipts" / "skill-execution-approval.json").exists()
        assert not (project / "receipts" / "grants").exists()
    finally:
        temporary.cleanup()


def test_huashu_valid_cached_render_is_reused_without_renderer_call():
    temporary, project = _huashu_project()
    route = {"verdict": "RESOLVABLE", "reason": "RESOLVABLE",
             "execution_authorized": False, "capability": {}}
    runtime = {"skill_id": "huashu-art-motion", "version": "1.2.0"}
    cached_output = project / "assets" / "generated" / "huashu" / "huashu-P-01.mp4"
    cached_output.parent.mkdir(parents=True)
    cached = {"line": {"id": "P-01"}, "claim": {"id": "C-01"},
              "spec_path": project / "motion" / "auto" / "shot.json",
              "spec": {"duration": 3}, "output": cached_output,
              "technical": {"approved": True}}
    try:
        with mock.patch.object(huashu_motion_adapter.skill_route,
                               "resolve_capability", return_value=route), \
                mock.patch.object(huashu_motion_adapter, "_runtime", return_value=runtime), \
                mock.patch.object(huashu_motion_adapter, "_cached_render",
                                  return_value=cached), \
                mock.patch.object(huashu_motion_adapter, "_register",
                                  return_value={"asset_id": "huashu-P-01"}), \
                mock.patch.object(huashu_motion_adapter, "_render") as render:
            capture = io.StringIO()
            with mock.patch("sys.stdout", capture):
                code = huashu_motion_adapter.main([
                    str(project), "--render", "--mode", "AUTO",
                    "--spec", "motion/auto/shot.json",
                    "--placement-id", "P-01", "--asset-id", "huashu-P-01", "--json"])
        payload = json.loads(capture.getvalue())
        assert code == 0
        assert payload["execution"]["state"] == "REUSED"
        assert payload["execution"]["reused"] is True
        render.assert_not_called()
        assert not (project / "receipts" / "grants").exists()
    finally:
        temporary.cleanup()


def test_huashu_accepts_only_exact_nonfactual_editorial_transitions_without_claims():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        line = {"id": "P-01", "narration": "这期只看仓库源码。", "claim": None}
        (project / "script").mkdir()
        (project / "script" / "lines.json").write_text(json.dumps({"beats": [{
            "placement_id": "P-01", "claim_id": "C-01"}]}), encoding="utf-8")
        claim = {"claim_id": "C-01", "text": "这期只看仓库源码。",
                 "kind": "editorial_transition", "assertion_about": "none",
                 "evidence": []}
        map_path = project / "script" / "claim-map.json"
        map_path.write_text(json.dumps({"claims": [claim]}, ensure_ascii=False),
                            encoding="utf-8")
        editorial = huashu_motion_adapter._editorial_transition(project, line, "P-01")
        assert editorial == {"id": "C-01", "text": "这期只看仓库源码。",
                             "artifacts": [], "editorial_only": True}
        claim["kind"] = "source"
        map_path.write_text(json.dumps({"claims": [claim]}, ensure_ascii=False),
                            encoding="utf-8")
        assert huashu_motion_adapter._editorial_transition(project, line, "P-01") is None
        claim["kind"] = "editorial_transition"
        claim["evidence"] = [{"evidence_id": "E-01"}]
        map_path.write_text(json.dumps({"claims": [claim]}, ensure_ascii=False),
                            encoding="utf-8")
        assert huashu_motion_adapter._editorial_transition(project, line, "P-01") is None


def test_huashu_source_cta_requires_all_prior_claims_in_verified_inventory():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        (project / "script").mkdir()
        (project / "receipts").mkdir()
        line = {"id": "P-02", "narration": "以上内容都能在文末的来源里逐条核对。",
                "claim": None}
        beats = [{"placement_id": "P-01", "claim_id": "C-01"},
                 {"placement_id": "P-02", "claim_id": "C-02"}]
        claims = [
            {"claim_id": "C-01", "text": "源码功能", "kind": "source",
             "evidence": [{"evidence_id": "E-01", "sha256": "abc123"}]},
            {"claim_id": "C-02", "text": line["narration"], "kind": "cta",
             "assertion_about": "none", "evidence": []},
        ]
        (project / "script" / "lines.json").write_text(
            json.dumps({"beats": beats}, ensure_ascii=False), encoding="utf-8")
        (project / "script" / "claim-map.json").write_text(
            json.dumps({"claims": claims}, ensure_ascii=False), encoding="utf-8")
        inventory_path = project / "receipts" / "source-artifacts.json"
        inventory_path.write_text(json.dumps({"artifacts": [
            {"id": "E-01", "sha256": "abc123", "permission": "LICENSED"}]}),
            encoding="utf-8")
        result = huashu_motion_adapter._editorial_transition(project, line, "P-02")
        assert result == {"id": "C-02", "text": line["narration"],
                          "artifacts": ["E-01"], "editorial_only": False,
                          "claim_basis": "source_referential_cta"}
        inventory_path.write_text(json.dumps({"artifacts": []}), encoding="utf-8")
        assert huashu_motion_adapter._editorial_transition(project, line, "P-02") is None


def test_storyboard_preserves_each_narration_pause_inside_its_own_shot():
    shots = [{"duration": 2.0, "duration_s": 2.0} for _ in range(2)]
    timings = [{"start": 0.0, "duration": 1.8},
               {"start": 2.3, "duration": 1.7}]
    aligned = m5_production._align_shots_to_narration(shots, timings)
    assert [shot["duration_s"] for shot in aligned] == [2.3, 1.7]


def test_one_measured_narration_segment_can_cover_multiple_visual_shots():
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
        aligned = m5_production._align_shots_to_narration(shots, timings)
        assert [shot["shot_id"] for shot in aligned] == ["P-01-proof", "P-01-explain"]
        assert [(shot["start"], shot["end"]) for shot in aligned] == [(0.0, 4.0), (4.0, 8.0)]
        assert all(shot["segment_id"] == "P-01" for shot in aligned)
        assert aligned[0]["narration"] == lines[0]["narration"]
        assert aligned[1]["narration"] == ""


def test_storyboard_rejects_bad_ids_and_time_before_writing_and_keeps_multiple_visuals():
    from copy import deepcopy
    from PIL import Image
    from process_utils import hidden_run

    with tempfile.TemporaryDirectory(prefix="分镜 test ") as temp:
        project = Path(temp).resolve()
        audio = project / "fixture.wav"
        measured = hidden_run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i",
                               "sine=frequency=440:duration=2", str(audio)], timeout=30)
        assert measured.returncode == 0, measured.stderr
        audio_length = m5_production._duration(audio)
        assert audio_length == 2.0
        titles = ["第一段", "第二段"]
        script = {"lines": [{"id": key, "narration": title, "caption": title, "asset_id": asset}
                            for key, title, asset in zip(("a", "b"), titles, ("one", "three"))],
                  "visual_shots": [{"shot_id": "v1", "segment_id": "a", "asset_id": "one", "visual_role": "explain"},
                                   {"shot_id": "v2", "segment_id": "a", "asset_id": "two", "visual_role": "explain"},
                                   {"shot_id": "v3", "segment_id": "b", "asset_id": "three", "visual_role": "explain"}]}
        assets = {}
        for asset, colour in (("one", "red"), ("two", "blue"), ("three", "green")):
            plate = project / f"{asset}.png"
            Image.new("RGB", (160, 90), colour).save(plate)
            assets[asset] = {"repo_path": str(plate), "type": "REAL_SCREENSHOT"}
        good = [{"line_id": "a", "start": 0.0, "duration": 0.599},
                {"line_id": "b", "start": 0.8, "duration": 0.9}]
        source_receipt = project / "fixture.json"
        def voice(timings):
            source_receipt.write_text(json.dumps({"sha256": m5_production._sha256(audio),
                "text_sha256": m5_production._text_sha("\n".join(titles)), "lines": timings}),
                encoding="utf-8")
            return m5_production.stage_narration(project, script, provider="existing",
                                                  narration_audio=audio, narration_receipt=source_receipt)

        good_voice = voice(good)
        storyboard = m5_production.stage_storyboard(project, {}, script, good_voice, {}, assets)
        shots = storyboard["storyboard"]["shots"]
        assert [(row["shot_id"], row["start"], row["end"]) for row in shots] == [
            ("v1", 0.0, 0.4), ("v2", 0.4, 0.8), ("v3", 0.8, 2.0)]
        assert [row["narration"] for row in shots] == ["第一段", "", "第二段"]
        saved = [project / "assets/voice/narration.wav", project / "receipts/narration.json",
                 project / "script/storyboard.json"]
        before = [item.read_bytes() for item in saved]
        for times in ([good[0], {**good[1], "line_id": "a"}], good[::-1], good[:1],
                      [good[0], {**good[1], "line_id": "unknown"}],
                      [good[0], {**good[1], "line_id": None}],
                      [good[0], {**good[1], "start": 0.3}],
                      [good[0], {**good[1], "end": 1.2}],
                      [good[0], {**good[1], "duration": 1.5}]):
            try:
                voice(times)
            except m5_production.M5Blocked:
                pass
            else:
                raise AssertionError("invalid time receipt reached storyboard")
            assert [item.read_bytes() for item in saved] == before
        for order in ((2, 0, 1), (0, 2, 1), (0, 0, 2), (0, 1)):
            altered = {**script, "visual_shots": [script["visual_shots"][i] for i in order]}
            try:
                m5_production.stage_storyboard(project, {}, altered, good_voice, {}, assets)
            except m5_production.M5Blocked:
                pass
            else:
                raise AssertionError("bad authored order reached storyboard")
            assert [item.read_bytes() for item in saved] == before

        weighted = [{"shot_id": "a1", "segment_id": "a", "duration_weight": 1},
                    {"shot_id": "a2", "segment_id": "a", "duration_weight": 2},
                    {"shot_id": "b1", "segment_id": "b", "duration_weight": 0}]
        unchanged = deepcopy(weighted)
        try:
            m5_production._align_shots_to_narration(weighted, good)
        except m5_production.M5Blocked:
            assert weighted == unchanged
        else:
            raise AssertionError("bad suffix partially aligned the earlier shots")
        weighted[-1]["duration_weight"] = 1
        float_boundary = [{**good[0], "duration": 0.801},
                          {**good[1], "duration": 1.201}]
        final = m5_production._align_shots_to_narration(weighted, float_boundary, duration_s=2.0)
        assert final[0]["end"] == final[1]["start"] == 0.267
        assert final[1]["end"] == final[2]["start"] == 0.8 and final[-1]["end"] == 2.0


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
    slots = planned_visual_slots(script, narration, blocked_error=m5_production.M5Blocked)
    assert [(slot["placement_id"], slot["start"], slot["end"]) for slot in slots] == [
        ("a1", 0.0, 1.062), ("a2", 1.062, 2.0),
        ("b1", 2.0, 3.0), ("b2", 3.0, 5.0)]
    assert sum(round(slot["duration_s"] * 1000) for slot in slots) == 5000
    assert (script, narration) == before
    fallback = planned_visual_slots({"lines": script["lines"]}, narration,
                                    blocked_error=m5_production.M5Blocked)
    assert [(slot["placement_id"], slot["duration_s"]) for slot in fallback] == [
        ("a", 2.0), ("b", 3.0)]
    for invalid in ({**narration, "duration_s": None},
                    {**narration, "duration_s": 3.0}):
        try:
            planned_visual_slots(script, invalid, blocked_error=m5_production.M5Blocked)
        except m5_production.M5Blocked:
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
        planned_visual_slots(script, narration, blocked_error=m5_production.M5Blocked)
    except m5_production.M5Blocked as exc:
        assert "collapses" in str(exc)
    else:
        raise AssertionError("lead-in cannot hide a zero-length authored semantic slot")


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


def test_runtime_release_facts_use_the_source_image_motion_grammar():
    assert motion_planner._topic_kind("The verified runtime is pinned to v0.2.1") == "code"


def test_explicit_user_media_is_preview_only_and_hash_bound():
    # A valid 1x1 PNG, selected from a separate source folder.
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000b49444154789c636000020000050001a5f645400000000049454e44ae426082"
    )
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        repo = base / "repo"
        project = repo / "projects" / "preview-only"
        source = base / "selected-media"
        source.mkdir()
        (source / "provided.png").write_bytes(png)

        with mock.patch.object(produce_video, "ROOT", repo):
            digest_before_import = produce_video._input_digest(project, assets_dir=source)
        receipt = local_assets.import_local_assets(source, project, repo_root=repo)
        assert receipt["usage_scope"] == "LOCAL_PREVIEW_ONLY"
        assert receipt["distribution_authorized"] is False
        assert receipt["evidence_capable"] is False
        repeated = local_assets.import_local_assets(source, project, repo_root=repo)
        assert len(repeated["assets"]) == 1
        with mock.patch.object(produce_video, "ROOT", repo):
            assert produce_video._input_digest(project, assets_dir=source) == digest_before_import
        asset = json.loads((project / "sources" / "assets.json").read_text(
            encoding="utf-8"))["assets"][0]
        assert local_assets.is_valid_local_preview_asset(asset, project, repo)

        # The normal M5 asset stage may use the visual in a local preview, while
        # leaving its rights and claim-evidence status unchanged.
        stage_root = Path(str(repo).swapcase()) if sys.platform == "win32" else repo
        with mock.patch.object(m5_production, "ROOT", stage_root):
            verified = m5_production.stage_assets(project)
            assert verified[asset["id"]]["verified_sha256"] == asset["sha256"]
            imported_path = repo / asset["repo_path"]
            imported_path.write_bytes(png + b"tampered")
            try:
                local_assets.import_local_assets(source, project, repo_root=repo)
            except local_assets.LocalAssetError as exc:
                assert "changed" in str(exc)
            else:
                raise AssertionError("changed imported bytes must prevent stale-cache reuse")
            try:
                m5_production.stage_assets(project)
            except m5_production.M5Blocked as exc:
                assert "sha256" in str(exc)
            else:
                raise AssertionError("changed local media must fail the hash check")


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


def test_unified_producer_passes_selected_media_into_m5():
    with tempfile.TemporaryDirectory() as temp:
        assets_dir = Path(temp)
        expected = {"state": "QC_PASSED", "project": "projects/demo",
                    "video": "project://final/demo.mp4", "elapsed_seconds": 0,
                    "human_review": "PENDING_FOUNDER_REVIEW"}
        with (mock.patch.object(sys, "argv", [
                  "produce_video.py", "--project", "projects/demo", "--assets",
                  str(assets_dir), "--diagnostic", "--json"]),
              mock.patch.object(produce_video, "produce", return_value=expected) as run):
            assert produce_video.main() == 0
            assert run.call_args.kwargs["assets_dir"] == assets_dir.resolve()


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


def _script():
    return {"lines": [{**_lines()[0], "id": "line-1"}]}


def test_minimax_narration_requires_an_explicit_voice_and_never_uses_sapi():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        try:
            m5_production.stage_narration(project, _script(), provider="minimax")
        except m5_production.M5Blocked as exc:
            assert "explicit --narration-voice" in str(exc), exc
        else:
            raise AssertionError("MiniMax must require an explicit voice; no SAPI fallback is allowed")


def test_motion_backend_selection_is_per_shot_and_fail_closed():
    assert m5_production._select_motion_backend({}, "huashu-art-motion") == "huashu-art-motion"
    assert m5_production._select_motion_backend(
        {"motion_backend": "huashu-motion"}, "huashu-art-motion") == "huashu-motion"
    assert m5_production._select_motion_backend(
        {"backend": "art-motion"}, "huashu-motion") == "huashu-art-motion"
    try:
        m5_production._select_motion_backend({"backend": "other"}, "huashu-art-motion")
    except m5_production.M5Blocked as exc:
        assert "unsupported motion backend" in str(exc)
    else:
        raise AssertionError("unknown motion backends must not be silently routed")


def test_video_account_dna_enables_h3_bookends_with_explicit_budget_policy():
    future = m5_production._load_digital_presenter_profile(
        {"account_slug": "x-superplay-future-intelligence"})
    account_1024 = m5_production._load_digital_presenter_profile(
        {"account_slug": "x-superplay-1024"})
    english = m5_production._load_digital_presenter_profile(
        {"account_slug": "x-superplay-english"})
    assert future["provider"] == account_1024["provider"] == "minimax-h3"
    assert future["asset_dir"] == account_1024["asset_dir"] == "assert"
    assert future["scope"] == account_1024["scope"] == "intro_and_outro_only"
    assert future["requires_explicit_quota_budget"] is True
    assert account_1024["requires_explicit_quota_budget"] is True
    assert english == {}, "the English account must keep its own existing format"


def test_m5_motion_stage_dispatches_explicit_huashu_motion_shots():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        for folder in ("script", "sources", "receipts"):
            (project / folder).mkdir(parents=True, exist_ok=True)
        (project / "script" / "assets.json").write_text(
            json.dumps({"schema": "contentops.m5-script-assets/v1", "assets": {}}),
            encoding="utf-8")
        plan_path = project / "motion" / "shot-plan.json"
        plan_path.parent.mkdir(parents=True)
        plan_path.write_text(json.dumps({"shots": [{
            "placement_id": "P-01", "asset_id": "HM-PROBE-01",
            "source_asset_id": "SRC-01", "spec": "motion/huashu-motion/shot-01",
            "motion_backend": "huashu-motion", "duration_s": 5.166,
        }]}), encoding="utf-8")
        script = {"lines": [{"id": "P-01", "asset_id": "SRC-01",
                             "motion_asset_id": "HM-PROBE-01",
                             "narration": "逐步展示检索流程。"}]}
        response = {"execution": {"state": "EXECUTED", "reused": False,
                                   "adapter_receipt": {"engine": "huashu-motion"}},
                    "receipt": "project://receipts/huashu-motion-HM-PROBE-01.json"}
        fake = SimpleNamespace(returncode=0,
                               stdout=json.dumps(response, ensure_ascii=False), stderr="")
        cfg = {"id": "probe", "account_slug": "x-superplay-future-intelligence",
               "motion": {"backend": "huashu-art-motion", "shot_plan": "motion/shot-plan.json"}}
        _seed_motion_preflight(project, cfg)
        with mock.patch.object(m5_production, "hidden_run", return_value=fake) as run:
            result = m5_production.stage_motion(
                project, cfg,
                script, require_copy_review=False,
                narration={"duration_s": 5.166, "lines": [{"line_id": "P-01", "start": 0.0, "duration": 5.166}]})
        assert result == {"state": "OK", "backend": "huashu-motion", "shots": 1}
        command = run.call_args.args[0]
        assert command[1].endswith("huashu_motion_backend.py")
        assert command[command.index("--film") + 1] == "motion/huashu-motion/shot-01"
        assert command[command.index("--expected-duration") + 1] == "5.166"
        saved = json.loads((project / "receipts" / "motion-stage.json").read_text(encoding="utf-8"))
        assert saved["shots"][0]["backend"] == "huashu-motion"
        assert saved["narration_timeline_state"] == "MEASURED"
        assert len(saved["narration_timeline_sha256"]) == 64
        assert saved["shots"][0]["retained_slot"]["end"] == 5.166


def test_huashu_motion_film_path_must_remain_project_local():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp) / "project"
        film = project / "motion" / "huashu-motion" / "shot-01"
        (film / "vendor").mkdir(parents=True)
        (film / "index.html").write_text("<html></html>", encoding="utf-8")
        (film / "vendor" / "gsap.min.js").write_text("", encoding="utf-8")
        assert huashu_motion_backend.resolve_motion_project(
            project, "motion/huashu-motion/shot-01") == film.resolve()
        try:
            huashu_motion_backend.resolve_motion_project(project, "../../outside")
        except huashu_motion_backend.BackendError as exc:
            assert "must stay under" in str(exc)
        else:
            raise AssertionError("a motion film outside the project must be refused")


def test_h3_avatar_bookends_reuse_only_hash_bound_subscription_outputs():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        root = Path(temp)
        project = root / "project"
        assets = root / "assert"
        project.mkdir()
        assets.mkdir()
        portrait, voice = assets / "portrait.png", assets / "voice.wav"
        portrait.write_bytes(b"registered portrait")
        voice.write_bytes(b"registered voice reference")
        manifest = {
            "local_only": True, "do_not_commit_media": True,
            "primary": {"presenter_reference": "portrait", "voice_reference": "voice"},
            "assets": [
                {"asset_id": "portrait", "relative_path": "renamed.png",
                 "sha256": m5_production._sha256(portrait)},
                {"asset_id": "voice", "relative_path": "moved.wav",
                 "sha256": m5_production._sha256(voice)},
            ],
        }
        (assets / "asset-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        references = [m5_production._sha256(portrait), m5_production._sha256(voice)]
        consent_path = project / "receipts" / "avatar-generation-consent.json"
        consent_path.parent.mkdir(parents=True, exist_ok=True)
        consent_path.write_text(json.dumps({
            "schema": "contentops.avatar-generation-consent/v1",
            "provider": "minimax-h3", "decision": "CONFIRMED",
            "human_confirmation": True, "run_id": "run-budget",
            "quota_budget": "7pp",
        }), encoding="utf-8")
        clips = []
        for role in ("intro", "outro"):
            clip = project / f"{role}.mp4"
            clip.write_bytes(f"{role} generated video".encode())
            payload = {
                "provider": "minimax_m_plan", "model": "MiniMax-H3",
                "credential_class": "SUBSCRIPTION", "payg_allowed": False,
                "output_sha256": m5_production._sha256(clip),
                "audio_stream_present": True,
                "reference_asset_sha256": references,
                "actual_duration_s": 4.4,
            }
            clip.with_name(clip.name + ".receipt.json").write_text(
                json.dumps(payload), encoding="utf-8")
            clips.append(clip)

        with mock.patch.object(m5_production, "_run_h3_avatar_clip") as generate:
            undersized_budget = m5_production.stage_avatar(
                project, "demo", asset_root=assets, quota_budget="7pp",
                intro_line="开场", outro_line="结尾",
                generation_confirmed=True,
                confirmation={"decision": "CONFIRMED", "run_id": "run-budget",
                              "human_confirmation": True})
        assert undersized_budget["state"] == "PARTIAL"
        assert "no H3 request was sent" in undersized_budget["blocked_reason"]
        generate.assert_not_called()

        with mock.patch.object(m5_production, "_run_h3_avatar_clip") as generate:
            declined = m5_production.stage_avatar(
                project, "demo", asset_root=assets, quota_budget="14pp",
                intro_line="开场", outro_line="结尾")
        assert declined["state"] == "PARTIAL"
        assert declined["generation_skipped"] is True
        assert declined["missing_roles"] == ["intro", "outro"]
        generate.assert_not_called()

        (project / "receipts" / "avatar-bookends.json").write_text(json.dumps({
            "state": "READY",
            "intro": {"video": "project://intro.mp4"},
            "outro": {"video": "project://outro.mp4"},
        }), encoding="utf-8")
        assert m5_production.has_reusable_avatar_pair(project, assets)
        result = m5_production.stage_avatar(
            project, "demo", asset_root=assets, quota_budget=None,
            intro_line="开场", outro_line="结尾")
        assert result["state"] == "READY"
        assert result["intro"]["reused"] and result["outro"]["reused"]
        saved = json.loads((project / "receipts" / "avatar-bookends.json").read_text())
        assert saved["intro"]["video"].endswith("intro.mp4")
        assert saved.get("production_ready") is not True

        (project / "receipts" / "avatar-bookends.json").write_text(json.dumps({
            "state": "PARTIAL",
            "intro": {"video": "project://intro.mp4"},
        }), encoding="utf-8")
        partial_without_budget = m5_production.stage_avatar(
            project, "demo", asset_root=assets, quota_budget=None,
            intro_line="开场", outro_line="结尾", intro_video=clips[0])
        assert partial_without_budget["state"] == "PARTIAL"
        assert partial_without_budget["intro"]["reused"]
        assert partial_without_budget.get("outro") is None

        generated = project / "new-outro.mp4"
        generated.write_bytes(b"new H3 outro")
        with mock.patch.object(m5_production, "_run_h3_avatar_clip", return_value={
                "video": generated, "receipt": generated.with_name(generated.name + ".receipt.json"),
                "sha256": m5_production._sha256(generated), "reused": False,
                "duration_s": 4.4}) as generate:
            consent_path.write_text(json.dumps({
                "schema": "contentops.avatar-generation-consent/v1",
                "provider": "minimax-h3", "decision": "CONFIRMED",
                "human_confirmation": True, "run_id": "run-hybrid",
                "quota_budget": "7pp",
            }), encoding="utf-8")
            hybrid = m5_production.stage_avatar(
                project, "demo", asset_root=assets, quota_budget="7pp",
                intro_line="开场", outro_line="结尾", intro_video=clips[0],
                generation_confirmed=True,
                confirmation={"decision": "CONFIRMED", "origin": "interactive_terminal",
                              "human_confirmation": True, "run_id": "run-hybrid"})
        assert hybrid["state"] == "READY"
        assert hybrid["intro"]["reused"] and not hybrid["outro"]["reused"]
        generate.assert_called_once()
        assert generate.call_args.kwargs["role"] == "outro"

        receipt_path = clips[1].with_name(clips[1].name + ".receipt.json")
        receipt = json.loads(receipt_path.read_text())
        receipt["payg_allowed"] = True
        receipt_path.write_text(json.dumps(receipt))
        rejected = m5_production.stage_avatar(
            project, "demo", asset_root=assets, quota_budget=None,
            intro_line="开场", outro_line="结尾",
            intro_video=clips[0], outro_video=clips[1])
        assert rejected["state"] == "PARTIAL"
        assert "provider, audio, or hash" in rejected["blocked_reason"]


def test_avatar_generation_requires_interactive_human_consent():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp) / "project"
        project.mkdir()
        with mock.patch.object(m5_production.sys.stdin, "isatty", return_value=False):
            receipt = m5_production.confirm_avatar_generation(
                project, provider="minimax-h3", quota_budget="14pp", run_id="run-test")
        assert receipt["decision"] == "NOT_CONFIRMED"
        assert receipt["origin"] == "non_interactive_caller"
        assert receipt["human_confirmation"] is False
        saved = json.loads((project / "receipts" / "avatar-generation-consent.json").read_text())
        assert saved == receipt

        with mock.patch.object(m5_production.sys.stdin, "isatty", return_value=True), \
                mock.patch("builtins.input", side_effect=EOFError):
            unavailable_answer = m5_production.confirm_avatar_generation(
                project, provider="minimax-h3", quota_budget="14pp", run_id="run-eof")
        assert unavailable_answer["decision"] == "NOT_CONFIRMED"
        assert unavailable_answer["origin"] == "stdin_unavailable"
        assert unavailable_answer["human_confirmation"] is False

        declined_use = m5_production.confirm_avatar_generation(
            project, provider="minimax-h3", quota_budget=None, run_id="run-decline",
            reusable_clips=True, human_choice="no")
        assert declined_use["decision"] == "DECLINED"
        assert declined_use["origin"] == "explicit_human_choice"
        assert declined_use["human_confirmation"] is False

        args = SimpleNamespace(human_confirmation_receipt="", quota_budget="7pp",
                               out_dir=str(project / "h3"))
        with mock.patch.object(generate_h3_shot.sys.stdin, "isatty", return_value=False):
            allowed, direct_receipt, reason = generate_h3_shot._human_confirmation(args)
        assert allowed is False
        assert direct_receipt is None
        assert "interactive human confirmation" in reason


def test_avatar_bookend_composition_preserves_the_main_only_render():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        final = project / "final"
        final.mkdir()
        video = final / "demo.mp4"
        video.write_bytes(b"main-only")
        (final / "demo-main-only.mp4").write_bytes(b"stale-body-from-prior-run")
        intro, outro = project / "intro.mp4", project / "outro.mp4"
        intro.write_bytes(b"intro")
        outro.write_bytes(b"outro")
        avatar = {"state": "READY", "intro": {"video": intro, "duration_s": 4.4},
                  "outro": {"video": outro, "duration_s": 4.4}}
        calls = []

        def fake_ffmpeg(command, **_kwargs):
            calls.append(command)
            Path(command[-1]).write_bytes(b"combined")
            return SimpleNamespace(returncode=0, stderr="")

        with mock.patch.object(m5_production, "hidden_run", side_effect=fake_ffmpeg):
            result = m5_production._compose_avatar_bookends(project, "demo", avatar, video)
        assert video.read_bytes() == b"combined"
        assert (final / "demo-main-only.mp4").read_bytes() == b"main-only"
        assert result["state"] == "COMPOSED"
        filt = calls[0][calls[0].index("-filter_complex") + 1]
        assert "concat=n=3:v=1:a=1" in filt


def test_partial_avatar_preview_keeps_only_the_successful_clip_and_main_video():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        (project / "receipts").mkdir()
        final = project / "final"
        final.mkdir()
        main = final / "main.mp4"
        main.write_bytes(b"existing main video")
        intro = project / "intro.mp4"
        intro.write_bytes(b"successful H3 intro")
        output = final / "partial-preview.mp4"
        commands = []

        def fake_ffmpeg(command, **_kwargs):
            commands.append(command)
            Path(command[-1]).write_bytes(b"composed partial preview")
            return SimpleNamespace(returncode=0, stderr="")

        with mock.patch.object(m5_production, "hidden_run", side_effect=fake_ffmpeg):
            result = m5_production._compose_partial_avatar_preview(
                project, "demo", {"state": "PARTIAL", "intro": {"video": intro},
                                   "outro": None}, main, output)
        assert result["state"] == "PARTIAL_PREVIEW"
        assert result["segments"] == ["intro", "main"]
        assert result["production_ready"] is False
        assert main.read_bytes() == b"existing main video"
        assert output.read_bytes() == b"composed partial preview"
        filt = commands[0][commands[0].index("-filter_complex") + 1]
        assert "concat=n=2:v=1:a=1" in filt
        saved = json.loads((project / "receipts" / "avatar-bookends.json").read_text())
        assert saved["partial_preview"]["state"] == "PARTIAL_PREVIEW"


def test_existing_narration_without_a_receipt_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        audio = project / "voice.wav"
        audio.write_bytes(b"RIFF")
        try:
            m5_production.stage_narration(project, _script(), provider="existing",
                                          narration_audio=audio)
        except m5_production.M5Blocked as exc:
            assert "narration-receipt" in str(exc), exc
        else:
            raise AssertionError("audio without provenance must be refused")


def test_existing_narration_bound_to_another_script_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        audio = project / "voice.wav"
        audio.write_bytes(b"RIFF")
        receipt = project / "narration.json"
        receipt.write_text(json.dumps({"text_sha256": _sha("other script"),
                                       "lines": _timings()}), encoding="utf-8")
        try:
            m5_production.stage_narration(project, _script(), provider="existing",
                                          narration_audio=audio,
                                          narration_receipt=receipt)
        except m5_production.M5Blocked as exc:
            assert "not bound to the current script" in str(exc), exc
        else:
            raise AssertionError("audio that speaks another script must be refused")


def test_existing_narration_without_line_timings_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        audio = project / "voice.wav"
        audio.write_bytes(b"RIFF")
        text = "\n".join(line["narration"] for line in _lines())
        receipt = project / "narration.json"
        receipt.write_text(json.dumps({"text_sha256": _sha(text)}), encoding="utf-8")
        try:
            m5_production.stage_narration(project, _script(), provider="existing",
                                          narration_audio=audio,
                                          narration_receipt=receipt)
        except m5_production.M5Blocked as exc:
            assert "per-line timings" in str(exc), exc
        else:
            raise AssertionError("audio without timings cannot drive subtitles")


def test_existing_narration_that_matches_is_reused_without_a_provider_call():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        audio = project / "voice.wav"
        with wave.open(str(audio), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(8000)
            handle.writeframes(b"\x00\x00" * 4000)  # 0.5 s of silence
        text = "\n".join(line["narration"] for line in _lines())
        receipt = project / "narration.json"
        receipt.write_text(json.dumps({
            "engine": "speech-2.8-hd", "voice": "fixture",
            "text_sha256": _sha(text), "sha256": hashlib.sha256(audio.read_bytes()).hexdigest(),
            "lines": [{"start": 0, "duration": 0.5}],
        }), encoding="utf-8")
        payload = m5_production.stage_narration(
            project, _script(), provider="existing",
            narration_audio=audio, narration_receipt=receipt)
        assert payload["voice_provider"] == "existing"
        assert payload["text_sha256"] == _sha(text)
        assert payload["network"] is False
        assert (project / "assets" / "voice" / "narration.wav").is_file()
        assert payload["duration_s"] > 0


def test_producer_reuses_current_qc_pass_without_rebuilding():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        project = root / "projects" / "demo-project"
        (project / "script").mkdir(parents=True)
        (project / "sources").mkdir()
        (project / "project.yaml").write_text("id: demo-project\nsource_refs: []\n", encoding="utf-8")
        (project / "script" / "script.json").write_text("{}", encoding="utf-8")
        (project / "script" / "claims.json").write_text("{}", encoding="utf-8")
        (project / "sources" / "assets.json").write_text(
            '{"schema":"contentops.m5-assets/v1","assets": []}', encoding="utf-8")
        assets_dir = root / "selected-media"
        assets_dir.mkdir()
        (assets_dir / "selected.png").write_bytes(bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
            "0000000b49444154789c636000020000050001a5f645400000000049454e44ae426082"
        ))
        old_root, old_build = produce_video.ROOT, produce_video.m5_production.build
        calls = []

        build_options = []

        def fake_build(target, **options):
            calls.append(target)
            build_options.append(options)
            local_assets.import_local_assets(options["assets_dir"], target, repo_root=root)
            (target / "final").mkdir(parents=True, exist_ok=True)
            video = target / "final" / "demo-project.mp4"
            video.write_bytes(b"rendered bytes")
            quality = _write_current_quality(target, "demo-project", video)
            identity = _final_identity(target, "demo-project", video)
            return {"stages": {"compose": {"state": "OK"}, "qc": {"overall": "PASS"},
                               "visual_qc": {"state": "PASS"}},
                    "final_identity": identity, "quality_evidence": quality,
                    "human_review": "PENDING_FOUNDER_REVIEW"}

        produce_video.ROOT = Path(str(root).swapcase()) if sys.platform == "win32" else root
        produce_video.m5_production.build = fake_build
        # The stub above writes bytes, not an MP4, so a real probe would report no
        # audio stream and the shared QC verdict would block the run. Audio is M5's
        # question, not this test's (it pins reuse, not the verdict), so it is
        # answered here instead of weakening the rule.
        old_has_audio = produce_video.m5_production._has_audio
        produce_video.m5_production._has_audio = lambda _path: True
        try:
            assert produce_video._relative_to_root(project) == Path("projects/demo-project")
            first = produce_video.produce(project, assets_dir=assets_dir)
            second = produce_video.produce(project, assets_dir=assets_dir)
            assert build_options == [{"require_copy_review": False,
                                      "assets_dir": assets_dir.resolve()}]
            assert first["state"] == "QC_PASSED" and first["reused"] is False
            assert second["state"] == "QC_PASSED" and second["reused"] is True
            assert second["resumed_from_run_id"] == first["run_id"]
            assert second["rendered"] is True and second["technical_qc"] == "PASS"
            assert second["visual_qc"] == "PASS"
            assert second["production_ready"] is False and second["published"] is False
            assert len(second["runs"]) == 2
            assert second["runs"][0]["run_id"] == first["run_id"]
            assert second["runs"][0]["elapsed_seconds"] == first["elapsed_seconds"]
            assert second["runs"][1]["reused"] is True
            assert len(calls) == 1
            assert second["human_review"] == "PENDING_FOUNDER_REVIEW"
        finally:
            produce_video.ROOT = old_root
            produce_video.m5_production.build = old_build
            produce_video.m5_production._has_audio = old_has_audio


def test_producer_blocks_stale_qc_pass_and_recovers_only_with_fresh_digest():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        project = root / "projects" / "demo-project"
        (project / "script").mkdir(parents=True)
        (project / "sources").mkdir()
        (project / "project.yaml").write_text("id: demo-project\nsource_refs: []\n", encoding="utf-8")
        (project / "script" / "script.json").write_text("{}", encoding="utf-8")
        (project / "script" / "claims.json").write_text("{}", encoding="utf-8")
        (project / "sources" / "assets.json").write_text(
            '{"schema":"contentops.m5-assets/v1","assets": []}', encoding="utf-8")
        old_root, old_build = produce_video.ROOT, produce_video.m5_production.build
        old_has_audio = produce_video.m5_production._has_audio
        calls = []
        state = {"fresh": False}
        stale_digest = hashlib.sha256(b"old rendered bytes").hexdigest()

        def fake_build(target, **options):
            calls.append(target)
            video = target / "final" / "demo-project.mp4"
            video.parent.mkdir(parents=True, exist_ok=True)
            fresh_bytes = b"new rendered bytes"
            video.write_bytes(fresh_bytes)
            report_path = target / "receipts" / "qc-report-demo-project.json"
            report_path.parent.mkdir(parents=True, exist_ok=True)
            if state["fresh"]:
                quality = _write_current_quality(target, "demo-project", video)
            else:
                report_path.write_text(json.dumps({
                    "overall": "PASS",
                    "graded_target": "project://final/demo-project.mp4",
                    "graded_video_sha256": stale_digest,
                }), encoding="utf-8")
                (target / "receipts" / "visual-gate.json").write_text(json.dumps({
                    "state": "PASS",
                    "video_sha256": produce_video._hash_file(video),
                    "contact_sheet": "project://receipts/visual-contact-sheet.png",
                }), encoding="utf-8")
                (target / "receipts" / "visual-contact-sheet.png").write_bytes(b"sheet")
                quality = None
            identity = _final_identity(target, "demo-project", video)
            return {"stages": {"compose": {"state": "OK"}, "qc": {"overall": "PASS"},
                               "visual_qc": {"state": "PASS"}},
                    "final_identity": identity, "quality_evidence": quality,
                    "human_review": "PENDING_FOUNDER_REVIEW"}

        produce_video.ROOT = root
        produce_video.m5_production.build = fake_build
        produce_video.m5_production._has_audio = lambda _path: True
        try:
            # M5 returned a PASS for the old bytes after the same pathname changed.
            try:
                produce_video.produce(project)
            except produce_video.m5_production.M5Blocked as error:
                assert "QC_VIDEO_IDENTITY_REQUIRED" in str(error), error
            else:
                raise AssertionError("a stale PASS promoted after bytes changed")
            blocked = json.loads((project / "receipts" / "produce-video.json").read_text(encoding="utf-8"))
            assert blocked["state"] == "BLOCKED"
            assert "QC_VIDEO_IDENTITY_REQUIRED" in blocked["failure_reason"]
            assert blocked["production_ready"] is False

            # Fresh QC on the current bytes restores validity without production approval.
            state["fresh"] = True
            fresh = produce_video.produce(project)
            assert fresh["state"] == "QC_PASSED"
            saved = json.loads((project / "receipts" / "produce-video.json").read_text(encoding="utf-8"))
            assert saved["production_ready"] is False
            assert saved["published"] is False or saved.get("publish_authorized") is False

            # A legacy pathname-only QC receipt is historical and is not reused.
            report_path = project / "receipts" / "qc-report-demo-project.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report.pop("graded_video_sha256", None)
            report_path.write_text(json.dumps(report), encoding="utf-8")
            before_calls = len(calls)
            rerun = produce_video.produce(project)
            assert rerun["reused"] is False
            assert len(calls) == before_calls + 1
            assert rerun["state"] == "QC_PASSED"
        finally:
            produce_video.ROOT = old_root
            produce_video.m5_production.build = old_build
            produce_video.m5_production._has_audio = old_has_audio


def test_producer_review_mode_renders_local_draft_for_review():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        project = root / "projects" / "demo-project"
        (project / "script").mkdir(parents=True)
        (project / "sources").mkdir()
        (project / "project.yaml").write_text("id: demo-project\nsource_refs: []\n", encoding="utf-8")
        (project / "script" / "script.json").write_text("{}", encoding="utf-8")
        (project / "script" / "claims.json").write_text("{}", encoding="utf-8")
        (project / "sources" / "assets.json").write_text('{"assets": []}', encoding="utf-8")
        old_root, old_check, old_build = (
            produce_video.ROOT,
            produce_video.m5_production.copy_review.require_approved,
            produce_video.m5_production.build,
        )
        calls = []

        def refuse_review(_project):
            raise produce_video.m5_production.copy_review.CopyReviewRequired(
                "NOT_REVIEWED", "approve copy")

        def local_build(target, **options):
            calls.append(options)
            video = target / "final" / f"{target.name}.mp4"
            video.parent.mkdir(parents=True, exist_ok=True)
            video.write_bytes(b"local draft video")
            quality = _write_current_quality(target, target.name, video)
            identity = _final_identity(target, target.name, video)
            return {"stages": {"visual_qc": {"state": "PASS"}},
                    "final_identity": identity, "quality_evidence": quality,
                    "stage_timings_seconds": {"motion": 1.0},
                    "human_review": "PENDING_FOUNDER_REVIEW"}

        produce_video.ROOT = root
        produce_video.m5_production.copy_review.require_approved = refuse_review
        produce_video.m5_production.build = local_build
        # Same reason as the reuse test above: local_build writes bytes, so the
        # real probe would report no audio and the shared verdict would block.
        old_has_audio = produce_video.m5_production._has_audio
        produce_video.m5_production._has_audio = lambda _path: True
        try:
            result = produce_video.produce(project, mode="REVIEW")
            saved = json.loads((project / "receipts" / "produce-video.json").read_text(encoding="utf-8"))
            assert result["state"] == "QC_PASSED"
            assert saved["copy_review_required_for_render"] is False
            assert saved["human_review"] == "PENDING_FOUNDER_REVIEW"
            assert calls == [{"require_copy_review": False}]
        finally:
            produce_video.ROOT = old_root
            produce_video.m5_production.copy_review.require_approved = old_check
            produce_video.m5_production.build = old_build
            produce_video.m5_production._has_audio = old_has_audio


def test_local_motion_runs_each_placement_and_accepts_cache_reuse():
    from process_utils import hidden_run
    from unittest.mock import patch
    from hashlib import sha256

    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        plan = {"shots": [
            {"id": "line-1", "asset_id": "motion-A1", "spec": "motion/one.json"},
            {"id": "line-2", "asset_id": "motion-A2", "spec": "motion/two.json"},
        ]}
        plan_path = project / "motion/plan.json"
        plan_path.parent.mkdir()
        plan_path.write_text(json.dumps(plan), encoding="utf-8")
        script_path = project / "script/script.json"
        script_path.parent.mkdir()
        script = {"lines": [{"id": "line-1", "asset_id": "A1"}, {"id": "line-2", "asset_id": "A2"}]}
        script_path.write_text(json.dumps(script), encoding="utf-8")
        for color in ("blue", "red"):
            encoded = hidden_run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i",
                                  f"color={color}:s=160x96:d=1", "-c:v", "mpeg4", str(project / f"{color}.mp4")],
                                 timeout=30)
            assert encoded.returncode == 0, encoded.stderr
        baseline = (project / "blue.mp4").read_bytes()
        revised = (project / "red.mp4").read_bytes()

        for backend in ("remotion", "huashu-art-motion", "huashu-motion"):
            target, sidecar, canonical, index, *_ = m5_production._forced_render_paths(
                project, backend, "motion-A1")
            peer = target.with_name("motion-A2.mp4")
            for path, data in ((target, baseline), (peer, baseline), (canonical, b"previous receipt"),
                               (sidecar, b"old sidecar"), (index, b"old index")):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            commands = []
            simulated = ["REUSED"]
            expected = sha256(revised).hexdigest()
            result_ref = "project://" + canonical.relative_to(project).as_posix()

            def fake_run(command, **_options):
                commands.append(command)
                if command[command.index("--placement-id") + 1] != "line-1":
                    return SimpleNamespace(returncode=0, stdout=json.dumps({
                        "execution": {"state": "REUSED", "reused": True}}), stderr="")
                if simulated[0] != "REUSED":
                    target.write_bytes(revised)
                    index.write_bytes(b"partial registration" if simulated[0] == "FAILED" else b"new index")
                    canonical.write_text(json.dumps({"placement_id": "line-1", "asset_id": "motion-A1",
                        "output_path": "project://" + target.relative_to(project).as_posix(),
                        "sha256": expected}), encoding="utf-8")
                payload = {"execution": {"state": simulated[0], "reused": simulated[0] == "REUSED"},
                           "receipt": result_ref}
                return SimpleNamespace(returncode=int(simulated[0] == "FAILED"),
                                       stdout=json.dumps(payload), stderr="synthetic adapter failure")

            cfg = {"motion": {"backend": backend, "shot_plan": "motion/plan.json"}}
            _seed_motion_preflight(project, cfg)

            def run(force=True):
                return m5_production.stage_motion(
                    project, cfg,
                    script, require_copy_review=False, rerender_shots=("line-1",) if force else ())
            with patch.object(m5_production, "hidden_run", side_effect=fake_run):
                run(force=False)
                assert all("--force-render" not in command for command in commands)
                commands.clear()
                historical = (project / "receipts/motion-stage.json").read_bytes()
                for failed in ("REUSED", "FAILED"):
                    simulated[0] = failed
                    try:
                        run()
                    except m5_production.M5Blocked:
                        pass
                    else:
                        raise AssertionError("false or failed forced render was accepted")
                    assert (project / "receipts/motion-stage.json").read_bytes() == historical
                    assert target.read_bytes() == baseline and peer.read_bytes() == baseline
                    assert canonical.read_bytes() == b"previous receipt" and index.read_bytes() == b"old index"
                commands.clear()
                simulated[0] = "EXECUTED"
                result = run()
                assert result == {"state": "OK", "backend": backend, "shots": 2}
                assert len(commands) == 2 and "--force-render" in commands[0] and "--force-render" not in commands[1]
                receipt = json.loads((project / "receipts/motion-stage.json").read_text())
                assert receipt["shots"][0]["forced_render_state"] == "RENDERED"
                assert receipt["shots"][0]["output_sha256"] == expected
                assert receipt["shots"][1]["execution_state"] == "REUSED"
                assert target.read_bytes() == revised and peer.read_bytes() == baseline
                assert json.loads(script_path.read_text()) == script

        with patch.object(m5_production, "hidden_run") as process:
            cfg = {"motion": {"backend": "manim", "shot_plan": "motion/plan.json"}}
            _seed_motion_preflight(project, cfg)
            try:
                m5_production.stage_motion(project, cfg, script,
                    require_copy_review=False, rerender_shots=("line-2",))
            except m5_production.M5Blocked as exc:
                assert "forced render unsupported" in str(exc)
            else:
                raise AssertionError("unsupported force request passed")
            process.assert_not_called()


def test_shot_rerender_request_has_a_distinct_production_digest():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        whole_run = produce_video._input_digest(project)
        targeted = produce_video._input_digest(project, rerender_shots=("line-2",))
        reordered = produce_video._input_digest(
            project, rerender_shots=("line-2", "line-1", "line-2"))
        assert targeted != whole_run
        assert reordered == produce_video._input_digest(
            project, rerender_shots=("line-1", "line-2"))


def test_provider_usage_counts_receipted_calls_and_keeps_quota_out_of_cash_cost():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        receipts = project / "receipts"
        receipts.mkdir()
        (receipts / "narration.json").write_text(json.dumps({
            "engine": "minimax_speech", "network": True,
            "lines": [{}, {}],
            "line_receipts": [
                {"reused": False, "provider_receipt": {
                    "billing_guard_verdict": "SAFE_INCLUDED_PLAN"}},
                {"reused": True, "provider_receipt": {
                    "billing_guard_verdict": "CACHE_ONLY_NO_NEW_AUTHORIZATION"}},
            ],
        }), encoding="utf-8")
        usage = produce_video._provider_usage(
            project, run_state="QC_PASSED", requested_narration_provider="minimax",
            requested_avatar_provider=None)
        assert usage["provider_calls"] == 1
        assert usage["provider_cache_hits"] == 1
        assert usage["cash_cost_cny"] == 0

        (receipts / "avatar-bookends.json").write_text(json.dumps({
            "state": "READY", "provider": "minimax-h3",
            "intro": {"video": "project://h3-avatar/intro.mp4", "reused": False,
                      "weekly_before": 70.0, "weekly_after": 63.0},
            "outro": {"video": "project://h3-avatar/outro.mp4", "reused": True},
        }), encoding="utf-8")
        usage = produce_video._provider_usage(
            project, run_state="QC_PASSED", requested_narration_provider="existing",
            requested_avatar_provider="minimax-h3")
        assert usage["provider_calls"] == 1
        assert usage["provider_cache_hits"] == 1
        assert usage["weekly_quota_used_pp"] == 7.0
        assert usage["cash_cost_cny"] == "unknown"


def test_motion_stage_refuses_an_unmapped_plan_before_rendering():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        plan_path = project / "plan.json"
        plan_path.write_text(json.dumps({"shots": [
            {"id": "other", "asset_id": "A1", "spec": "one.json"}]}),
            encoding="utf-8")
        cfg = {"motion": {"backend": "huashu-art-motion", "shot_plan": "plan.json"}}
        _seed_motion_preflight(project, cfg)
        try:
            m5_production.stage_motion(
                project, cfg,
                {"lines": [{"id": "line-1", "asset_id": "A1"}]},
                require_copy_review=False)
        except m5_production.M5Blocked as exc:
            assert "does not map" in str(exc)
        else:
            raise AssertionError("an unmapped animation must not run")


def test_huashu_render_cache_requires_matching_inputs_and_output_hash():
    verify_root = ROOT / ".verify-tmp"
    verify_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=verify_root) as temp:
        project = Path(temp)
        for relative, payload in {
            "script/script.json": {"lines": [{"id": "P-01", "asset_id": "A1",
                                                "claim": "C-01"}]},
            "script/claims.json": {"claims": [{"id": "C-01", "artifacts": ["E-01"]}]},
            "sources/source-refs.json": {"refs": [{"id": "E-01"}]},
            "motion.json": {"duration": 4, "width": 1080, "height": 1920,
                             "fps": 30, "cues": [{"start": 0, "end": 4}]},
        }.items():
            path = project / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload), encoding="utf-8")
        output = project / "assets" / "generated" / "huashu" / "A1.mp4"
        output.parent.mkdir(parents=True)
        output.write_bytes(b"verified motion output")
        spec_path = project / "motion.json"
        runtime = {"skill_id": "huashu-art-motion", "version": "1.2.0"}
        inputs = {
            "script": huashu_motion_adapter._placement_script_sha(
                json.loads((project / "script/script.json").read_text(encoding="utf-8")),
                "P-01"),
            "claims": huashu_motion_adapter._sha(project / "script/claims.json"),
            "source_refs": huashu_motion_adapter._sha(project / "sources/source-refs.json"),
            "spec": huashu_motion_adapter._sha(spec_path),
        }
        digest = huashu_motion_adapter._sha(output)
        receipt = {
            "schema": "contentops.video-receipt/v1",
            "asset_id": "A1", "placement_id": "P-01",
            "runtime": runtime, "input_sha256": inputs,
            "fingerprint": huashu_motion_adapter._motion_fingerprint(
                inputs, runtime, "P-01"),
            "output": {"repo_path": output.relative_to(ROOT).as_posix(),
                       "output_sha256": digest},
            "technical_qc": {"approved": True, "black_frame_segments": []},
        }
        receipt_path = project / "receipts" / "huashu-A1.json"
        receipt_path.parent.mkdir(parents=True)
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

        cached = huashu_motion_adapter._cached_render(
            project, "A1", "P-01", "motion.json", runtime)
        assert cached is not None
        assert cached["output"] == output

        output.write_bytes(b"changed output")
        assert huashu_motion_adapter._cached_render(
            project, "A1", "P-01", "motion.json", runtime) is None


def test_future_intelligence_auto_plan_uses_account_palette_and_rag_grammar():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "混合检索并行找词项和语义候选。"}]},
            narration={"duration_s": 4.5, "lines": [{"start": 0.0, "duration": 4.5}]},
            source_assets={},
        )
        shot = result["plan"]["shots"][0]
        spec = json.loads((project / shot["spec"]).read_text(encoding="utf-8"))
        assert shot["semantic_class"] == "retrieval"
        assert shot["motion_syntax"] == "t1_3b1b"
        assert shot["source_asset_id"] == "source-01"
        assert spec["duration"] == 4.5
        assert spec["theme"] == animation_backend.palette_from_dna(dna)
        assert spec["grammar"] == "t1_3b1b"
        assert [cue["kind"] for cue in spec["cues"]] == [
            "equation", "equation", "equation", "point", "highlight"]
        assert [cue.get("text") for cue in spec["cues"][:4]] == [
            "Query → 词项", "Query → 语义 候选",
            "词项 + 语义 → 融合候选", "两路候选完成融合"]
        assert spec["cues"][0]["at"] == 0
        assert result["plan"]["compiler"] == "contentops.motion_planner/v8"
        assert result["plan"]["compiler_sha256"] == motion_planner._file_sha(
            Path(motion_planner.__file__).resolve())
        assert max(cue["at"] for cue in spec["cues"]) < spec["duration"]

        revised = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "混合检索并行找词项和语义候选，再进行重排。"}]},
            narration={"duration_s": 4.5, "lines": [{"start": 0.0, "duration": 4.5}]},
            source_assets={},
        )
        assert revised["path"] != result["path"]
        assert revised["path"].is_file() and result["path"].is_file()
        assert len(list((project / "motion" / "auto").glob("shot-plan-*.json"))) == 2

        refreshed_dna = json.loads(json.dumps(dna))
        refreshed_dna["brand"]["palette"]["accent"] = "#FF5A36"
        refreshed = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=refreshed_dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "混合检索并行找词项和语义候选，再进行重排。"}]},
            narration={"duration_s": 4.5, "lines": [{"start": 0.0, "duration": 4.5}]},
            source_assets={},
        )
        assert refreshed["path"] != revised["path"]
        refreshed_spec = json.loads(
            (project / refreshed["plan"]["shots"][0]["spec"]).read_text(encoding="utf-8"))
        assert refreshed_spec["theme"] == animation_backend.palette_from_dna(refreshed_dna)
        assert refreshed_spec["theme"]["accent"] == "#FF5A36"

def test_dark_whiteboard_uses_dna_surface_only_when_ink_contrast_is_low():
    for account_id in ("x-superplay-future-intelligence", "x-superplay-1024"):
        dna = json.loads((ROOT / "config" / "accounts" / f"{account_id}.json")
                         .read_text(encoding="utf-8"))
        palette = animation_backend.palette_from_dna(dna)
        original_palette = json.loads(json.dumps(palette))
        with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
            project = Path(temp)
            source = project / "sources" / "diagram.md"
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("registered explanatory source", encoding="utf-8")
            result = motion_planner.build_auto_plan(backend="huashu-art-motion",
                project=project, account_id=account_id, account_dna=dna,
                script={"lines": [{"id": "P-01", "asset_id": "source-01",
                                   "narration": "系统经过三步完成状态迁移。",
                                   "editorial_only": True,
                                   "animation_type": "state_transition",
                                   "animation": {"states": ["候选", "校验", "完成"],
                                                 "transition": "通过校验",
                                                 "success": "完成", "failure": "拒绝"}}]},
                narration={"duration_s": 5.0, "lines": [{"start": 0.0, "duration": 5.0}]},
                source_assets={"source-01": {
                    "id": "source-01", "type": "REAL_DOCUMENT",
                    "permission": "CREATED_BY_OWNER",
                    "repo_path": source.relative_to(ROOT).as_posix(),
                    "sha256": motion_planner._file_sha(source),
                }},
            )
            spec = json.loads((project / result["plan"]["shots"][0]["spec"])
                              .read_text(encoding="utf-8"))
            assert spec["grammar"] == "y3_whiteboard"
            assert spec["theme"]["ink"] == palette["surface"]
            assert spec["theme"]["bg"] == palette["bg"]
            assert spec["theme"]["accent"] == palette["accent"]
            adjustment = spec["contentops_scene"]["readability_adjustment"]
            assert adjustment["source_token"] == "account_dna.surface"
            assert adjustment["from_ink"] == palette["ink"]
            assert adjustment["to_ink"] == palette["surface"]
            assert adjustment["contrast_before"] < 3.0
            assert adjustment["contrast_after"] >= 3.0
            assert palette == original_palette
            assert result["plan"]["compiler_sha256"] == motion_planner._file_sha(
                Path(motion_planner.__file__).resolve())

            refreshed_dna = json.loads(json.dumps(dna))
            refreshed_dna["brand"]["palette"]["surface"] = "#EEEEEE"
            refreshed = motion_planner.build_auto_plan(backend="huashu-art-motion",
                project=project, account_id=account_id, account_dna=refreshed_dna,
                script={"lines": [{"id": "P-01", "asset_id": "source-01",
                                   "narration": "系统经过三步完成状态迁移。",
                                   "editorial_only": True,
                                   "animation_type": "state_transition",
                                   "animation": {"states": ["候选", "校验", "完成"],
                                                 "transition": "通过校验",
                                                 "success": "完成", "failure": "拒绝"}}]},
                narration={"duration_s": 5.0, "lines": [{"start": 0.0, "duration": 5.0}]},
                source_assets={"source-01": {
                    "id": "source-01", "type": "REAL_DOCUMENT",
                    "permission": "CREATED_BY_OWNER",
                    "repo_path": source.relative_to(ROOT).as_posix(),
                    "sha256": motion_planner._file_sha(source),
                }},
            )
            refreshed_spec_path = project / refreshed["plan"]["shots"][0]["spec"]
            assert refreshed["path"] != result["path"]
            assert refreshed_spec_path != project / result["plan"]["shots"][0]["spec"]
            original_key = huashu_motion_adapter._motion_fingerprint(
                {"spec": huashu_motion_adapter._sha(project / result["plan"]["shots"][0]["spec"])},
                {"version": "test-runtime"}, "P-01")
            refreshed_key = huashu_motion_adapter._motion_fingerprint(
                {"spec": huashu_motion_adapter._sha(refreshed_spec_path)},
                {"version": "test-runtime"}, "P-01")
            assert refreshed_key != original_key


def test_light_code_focus_theme_is_not_rewritten_by_whiteboard_readability_rule():
    account_id = "x-superplay-future-intelligence"
    dna = json.loads((ROOT / "config" / "accounts" / f"{account_id}.json")
                     .read_text(encoding="utf-8"))
    palette = animation_backend.palette_from_dna(dna)
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        source = project / "sources" / "code.png"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"registered code screenshot")
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id=account_id, account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "narration": "检查这段源码。", "visual_focus": "关键校验",
                               "editorial_only": True,
                               "animation_type": "code_focus",
                               "animation": {"focus_rect": [0.1, 0.2, 0.6, 0.1]}}]},
            narration={"duration_s": 5.0, "lines": [{"start": 0.0, "duration": 5.0}]},
            source_assets={"source-01": {
                "id": "source-01", "type": "CODE_SNAPSHOT",
                "repo_path": source.relative_to(ROOT).as_posix(),
                "sha256": motion_planner._file_sha(source),
                "source_document_sha256": "a" * 64,
                "permission": "CREATED_BY_OWNER",
                "ocr_regions": [{"text": "关键校验", "confidence": 1.0,
                                 "rect": [0.1, 0.2, 0.6, 0.1]}],
            }},
        )
        spec = json.loads((project / result["plan"]["shots"][0]["spec"])
                          .read_text(encoding="utf-8"))
        assert spec["grammar"] == "t2_keynote_ui"
        assert spec["theme"] == palette


def test_whiteboard_readability_only_changes_dark_low_contrast_ink_and_fails_closed():
    dark_theme = {"bg": "#0F1117", "ink": "#202B31", "surface": "#F9FBFA",
                  "accent": "#38BDF8", "accent2": "#AABDC1", "sub": "#65747A"}
    dna = {"brand": {"palette": {"surface": "#F9FBFA"}}}
    adjusted = motion_planner._readable_whiteboard_palette(
        "y3_whiteboard", dark_theme, dna)
    assert adjusted["ink"] == "#F9FBFA"
    assert adjusted["bg"] == dark_theme["bg"]
    assert adjusted["accent"] == dark_theme["accent"]
    assert dark_theme["ink"] == "#202B31"

    high_contrast = {**dark_theme, "ink": "#F9FBFA"}
    assert motion_planner._readable_whiteboard_palette(
        "y3_whiteboard", high_contrast, dna) == high_contrast
    light_canvas = {**dark_theme, "bg": "#F4F2ED", "ink": "#18232B"}
    assert motion_planner._readable_whiteboard_palette(
        "y3_whiteboard", light_canvas, dna) == light_canvas
    assert motion_planner._readable_whiteboard_palette(
        "t2_keynote_ui", dark_theme, dna) == dark_theme

    for missing_dna in ({}, {"brand": {"palette": {"surface": "#222222"}}}):
        try:
            motion_planner._readable_whiteboard_palette(
                "y3_whiteboard", dark_theme, missing_dna)
        except motion_planner.MotionPlanError as exc:
            assert "CONTRAST_UNRESOLVED" in str(exc)
        else:
            raise AssertionError("unreadable or missing DNA surface must block")


def test_six_parameterized_huashu_templates_emit_the_declared_contract():
    dna = json.loads((ROOT / "config" / "accounts" /
                      "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
    templates = (
        ("architecture_flow", {"nodes": ["查询", "召回", "证据门"]},
         "混合检索把查询送入召回与证据门。", "y3_whiteboard", "draw"),
        ("state_transition", {"states": ["idle", "running", "complete"],
                               "transition": "verified result", "success": "verified",
                               "failure": "rejected"},
         "Agent 从 idle 到 running，最后返回 complete。", "y3_whiteboard", "draw"),
        ("code_focus", {"focus_rect": [0.1, 0.2, 0.35, 0.08]},
         "代码中的 retrieve 函数校验 source hash。", "t2_keynote_ui", "highlight"),
        ("evidence_zoom", {"focus_rect": [0.2, 0.25, 0.3, 0.1]},
         "真实结果中的返回码与状态字段。", "t2_keynote_ui", "highlight"),
        ("metric_transition", {
            "title": "Verified test counts", "unit": "test cases",
            "chart": "bar", "source_label": "Source: local test receipt",
            "source_asset_id": "source-01",
            "series": [{"label": "before", "value": 4},
                       {"label": "after", "value": 6}],
            "highlight_index": 1,
        }, "测试回执记录 before 与 after 的真实测试数量。",
         "t3_finance_chart", "bar"),
        ("comparison_reveal", {"before": "unverified", "after": "hash checked"},
         "对照 unverified 和 hash checked 两种状态。", "y3_whiteboard", "draw"),
    )
    for animation_type, params, narration_text, grammar, cue_kind in templates:
        with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
            project = Path(temp)
            source_type = "CODE_SNAPSHOT" if animation_type == "code_focus" else (
                "REAL_SCREENSHOT" if animation_type == "evidence_zoom" else "REAL_DOCUMENT")
            suffix = ".png" if source_type in {"CODE_SNAPSHOT", "REAL_SCREENSHOT"} else (
                ".json" if animation_type == "metric_transition" else ".md")
            source = project / "sources" / f"source{suffix}"
            source.parent.mkdir(parents=True, exist_ok=True)
            if animation_type == "metric_transition":
                source.write_text(json.dumps({
                    "title": params["title"], "unit": params["unit"],
                    "citation": params["source_label"], "series": params["series"],
                }), encoding="utf-8")
            else:
                source.write_bytes(b"registered test source bytes")
            source_row = {
                "id": "source-01", "type": source_type,
                "repo_path": source.relative_to(ROOT).as_posix(),
                "sha256": motion_planner._file_sha(source),
                "permission": "CREATED_BY_OWNER",
                "ocr_regions": [{"text": "retrieve source hash status result",
                                 "confidence": 0.99,
                                 "rect": [0.1, 0.2, 0.35, 0.08]}],
            }
            if source_type == "CODE_SNAPSHOT":
                source_row["source_document_sha256"] = "a" * 64
            if animation_type == "metric_transition":
                params["source_asset_id"] = "source-01"
            line = {
                "id": "P-01", "asset_id": "source-01", "claim": "C-01",
                "narration": narration_text, "source_refs": ["repo://source.md"],
                "animation_type": animation_type, "animation": params,
            }
            result = motion_planner.build_auto_plan(backend="huashu-art-motion",
                project=project, account_id="x-superplay-future-intelligence",
                account_dna=dna, script={"lines": [line]},
                narration={"duration_s": 5.0, "lines": [{"start": 0.0, "duration": 5.0}]},
                source_assets={"source-01": source_row},
            )
            shot = result["plan"]["shots"][0]
            spec = json.loads((project / shot["spec"]).read_text(encoding="utf-8"))
            assert spec["grammar"] == grammar
            assert spec["contentops_scene"]["animation_type"] == animation_type
            assert any(cue["kind"] == cue_kind for cue in spec["cues"])
            assert spec["contentops_scene"]["source_asset_id"] == "source-01"
            assert spec["contentops_scene"]["claim_ref"] == "C-01"
            assert spec["contentops_scene"]["editorial_only"] is False
            assert shot["visual_role"] == "explain"
            expected_theme = animation_backend.palette_from_dna(dna)
            if grammar == "y3_whiteboard":
                assert spec["theme"]["bg"] == expected_theme["bg"]
                assert spec["theme"]["surface"] == expected_theme["surface"]
                assert spec["theme"]["accent"] == expected_theme["accent"]
                assert spec["theme"]["ink"] == expected_theme["surface"]
                assert motion_planner._file_sha(Path(motion_planner.__file__).resolve()) == (
                    result["plan"]["compiler_sha256"])
                assert result["input_sha256"] == result["plan"]["input_sha256"]
            else:
                assert spec["theme"] == expected_theme
            if animation_type == "architecture_flow":
                flow_cues = [cue for cue in spec["cues"] if cue.get("kind") == "draw"]
                assert [cue["data"]["arrow"] for cue in flow_cues] == [True, True, False]
            if animation_type == "code_focus":
                assert spec["contentops_source"]["source_document_sha256"] == "a" * 64
            if animation_type == "state_transition":
                assert {cue.get("data", {}).get("branch") for cue in spec["cues"]
                        if cue.get("kind") == "draw"} >= {"success", "failure"}
            if animation_type == "metric_transition":
                assert spec["data"]["source"] == "Source: local test receipt"
                assert spec["data"]["series"][1]["value"] == 6
                assert spec["contentops_source"]["sha256"] == source_row["sha256"]


def test_parameterized_templates_reject_untrusted_inputs():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        try:
            motion_planner._template_source(
                {"asset_id": "source-01", "editorial_only": True},
                {"source-01": {"type": "REAL_DOCUMENT", "permission": "NONE",
                                "sha256": "a" * 64}},
                "architecture_flow")
        except motion_planner.MotionPlanError as exc:
            assert "RIGHTS_UNCLEARED" in str(exc), exc
        else:
            raise AssertionError("uncleared rights must block template source use")

        try:
            motion_planner._template_cues(
                "evidence_zoom", {"focus_rect": [0.8, 0.8, 0.4, 0.4]},
                {"visual_focus": "source focus"},
                {"type": "REAL_SCREENSHOT"}, "source.png", [], 5.0,
                "x-superplay-future-intelligence")
        except motion_planner.MotionPlanError as exc:
            assert "FOCUS_RECT_INVALID" in str(exc), exc
        else:
            raise AssertionError("an out-of-frame focus rect must be rejected")

        try:
            motion_planner._template_cues(
                "evidence_zoom", {}, {"visual_focus": "capture"},
                {"type": "SCREEN_RECORDING"}, "capture.png",
                [{"rect": [0.1, 0.2, 0.3, 0.1]}], 5.0,
                "x-superplay-future-intelligence")
        except motion_planner.MotionPlanError as exc:
            assert "RECORDING_FORBIDDEN" in str(exc), exc
        else:
            raise AssertionError("future intelligence must reject recording sources")

        metric_source = project / "metric.json"
        metric_source.write_text(json.dumps({
            "title": "Actual counts", "unit": "tests", "citation": "receipt",
            "series": [{"label": "before", "value": 4},
                       {"label": "after", "value": 6}],
        }), encoding="utf-8")
        try:
            motion_planner._template_cues(
                "metric_transition", {
                    "title": "Actual counts", "unit": "tests", "source_label": "receipt",
                    "chart": "bar", "series": [{"label": "before", "value": 4},
                                                    {"label": "after", "value": 99}],
                }, {"asset_id": "metric-01"},
                {"type": "REAL_DOCUMENT", "_template_source_path": str(metric_source)},
                None, [], 5.0, "x-superplay-future-intelligence")
        except motion_planner.MotionPlanError as exc:
            assert "METRIC_SOURCE_MISMATCH" in str(exc), exc
        else:
            raise AssertionError("metric values must match the hashed source record")


def test_motion_plan_splits_a_semantic_segment_by_visual_weights():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={
                "lines": [{"id": "SEG-01", "asset_id": "source-01", "claim": "C-01",
                           "narration": "混合检索并行找候选，再进行名次融合。"}],
                "visual_shots": [
                    {"shot_id": "SEG-01-a", "segment_id": "SEG-01",
                     "asset_id": "source-01", "visual_role": "explain",
                     "duration_weight": 1},
                    {"shot_id": "SEG-01-b", "segment_id": "SEG-01",
                     "asset_id": "source-02", "visual_role": "explain",
                     "duration_weight": 1},
                ],
            },
            narration={"duration_s": 8.0, "lines": [{"line_id": "SEG-01", "start": 0.0, "duration": 8.0}]},
            source_assets={},
        )
        shots = result["plan"]["shots"]
        assert [shot["placement_id"] for shot in shots] == ["SEG-01-a", "SEG-01-b"]
        assert all(shot["segment_id"] == "SEG-01" for shot in shots)
        assert [shot["duration_s"] for shot in shots] == [4.0, 4.0]
        assert [json.loads((project / shot["spec"]).read_text(encoding="utf-8"))["duration"]
                for shot in shots] == [4.0, 4.0]


def test_huashu_motion_auto_film_keeps_a_local_source_screenshot():
    import huashu_motion_backend

    (ROOT / ".verify-tmp").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        source = project / "source.png"
        source.write_bytes(b"registered source image bytes")
        assets_path = project / "sources" / "assets.json"
        assets_path.parent.mkdir(parents=True)
        assets_path.write_text(json.dumps({"assets": [{
            "id": "source-01", "type": "CODE_SNAPSHOT",
            "repo_path": source.relative_to(ROOT).as_posix(),
            "source_document": "src/retriever.py",
        }]}), encoding="utf-8")
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        shot = {"placement_id": "P-01", "source_asset_id": "source-01",
                "content_point": "Query expansion", "semantic_class": "code"}
        line = {"id": "P-01", "caption": "Query expansion"}
        with _fake_huashu_runtime() as runtime, \
                mock.patch.object(huashu_motion_backend, "resolve_runtime", return_value=runtime):
            film_rel = huashu_motion_backend.author_auto_film(project, shot, line, dna, 3.0)
        film = project / film_rel
        assert (film / "assets" / "source.png").read_bytes() == source.read_bytes()
        assert "assets/source.png" in (film / "index.html").read_text(encoding="utf-8")
        assert (film / "vendor" / "gsap.min.js").is_file()


def test_huashu_motion_auto_film_uses_readable_lines_from_registered_source():
    import huashu_motion_backend

    (ROOT / ".verify-tmp").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        source = project / "source.png"
        source.write_bytes(b"registered source image bytes")
        document = project / "sources" / "retriever.py"
        document.parent.mkdir(parents=True)
        document.write_text(
            "class Retriever:\n"
            "    def expand_query(self, query):\n"
            "        return QueryExpander.expand(query)\n"
            "    def retrieve(self, query):\n"
            "        bm25 = self.bm25_index.score(query)\n"
            "        dense = self.vector_index.search(query)\n"
            "        return reciprocal_rank_fusion(bm25, dense)\n",
            encoding="utf-8",
        )
        (project / "sources" / "assets.json").write_text(json.dumps({"assets": [{
            "id": "source-01", "type": "CODE_SNAPSHOT",
            "repo_path": source.relative_to(ROOT).as_posix(),
            "source_document": "sources/retriever.py",
        }]}), encoding="utf-8")
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        shot = {"placement_id": "P-02", "source_asset_id": "source-01",
                "content_point": "BM25 dense retrieval and RRF fusion", "semantic_class": "retrieval"}
        line = {"id": "P-02", "caption": "BM25 dense retrieval and RRF fusion"}
        with _fake_huashu_runtime() as runtime, \
                mock.patch.object(huashu_motion_backend, "resolve_runtime", return_value=runtime):
            film_rel = huashu_motion_backend.author_auto_film(project, shot, line, dna, 3.0)
            light_film_rel = huashu_motion_backend.author_auto_film(
                project, {**shot, "style_variant": "soft-engineering"}, line, dna, 3.0)
        html_path = project / film_rel / "index.html"
        html_text = html_path.read_text(encoding="utf-8")
        light_html = (project / light_film_rel / "index.html").read_text(encoding="utf-8")
        assert "bm25 = self.bm25_index.score(query)" in html_text
        assert "reciprocal_rank_fusion(bm25, dense)" in html_text
        assert "bm25 = self.bm25_index.score(query)" in html_text
        assert "RANKING SCHEMATIC · NO MEASURED SCORES" in html_text
        assert "核心步骤" not in html_text
        assert "background-size:72px 72px" not in html_text
        assert "background-color:#161B26" in html_text
        assert "background-color:#F9FBFA" in light_html
        assert "font-size:42px" in html_text


def test_huashu_code_motion_keeps_source_in_safe_frame_and_uses_account_art_direction():
    import huashu_motion_backend

    (ROOT / ".verify-tmp").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        document = project / "sources" / "architecture.md"
        document.parent.mkdir(parents=True)
        document.write_text("## Flow\nsource -> retrieval -> answer\n", encoding="utf-8")
        (project / "sources" / "assets.json").write_text(json.dumps({"assets": [{
            "id": "source-01", "type": "CODE_SNAPSHOT",
            "repo_path": document.relative_to(ROOT).as_posix(),
            "source_document": "sources/architecture.md",
        }]}), encoding="utf-8")
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        shot = {"placement_id": "P-03", "source_asset_id": "source-01",
                "content_point": "RAG 组件如何配合？", "semantic_class": "code"}
        with _fake_huashu_runtime() as runtime, \
                mock.patch.object(huashu_motion_backend, "resolve_runtime", return_value=runtime):
            film_rel = huashu_motion_backend.author_auto_film(
                project, shot, {"id": "P-03", "caption": "RAG 组件"}, dna, 3.0)
        html_text = (project / film_rel / "index.html").read_text(encoding="utf-8")
        assert "background-size:72px 72px" not in html_text
        assert "data-scene-role=\"explain\"" in html_text
        assert "x:-250" not in html_text and "x:250" not in html_text
        assert "font-size:58px" in html_text


def test_future_intelligence_auto_plan_explains_rrf_with_rank_contributions():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "RRF 按各结果列表名次累加倒数分。"}]},
            narration={"duration_s": 4.5, "lines": [{"start": 0.0, "duration": 4.5}]},
            source_assets={},
        )
        spec = json.loads((project / result["plan"]["shots"][0]["spec"])
                          .read_text(encoding="utf-8"))
        equations = [cue["text"] for cue in spec["cues"]
                     if cue["kind"] == "equation"]
        assert equations == [
            "rankᵢ(d)",
            "1 / (k + rankᵢ(d))",
            "score(d) = Σᵢ 1 / (k + rankᵢ(d))",
        ]
        assert spec["cues"][-1] == {
            "at": 3.85, "kind": "highlight", "data": {"target": "equation"}}


def test_future_intelligence_auto_plan_derives_agent_flow_from_named_terms():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "Agent 工具调用后，结果写入状态并支持任务恢复。"}]},
            narration={"duration_s": 5.0, "lines": [{"start": 0.0, "duration": 5.0}]},
            source_assets={},
        )
        spec = json.loads((project / result["plan"]["shots"][0]["spec"])
                          .read_text(encoding="utf-8"))
        assert spec["grammar"] == "t1_3b1b"
        assert [cue.get("text") for cue in spec["cues"][:-1]] == [
            "Agent → 工具", "工具 → 结果", "结果 → 状态", "状态 → 恢复"]
        assert spec["cues"][-1]["kind"] == "highlight"
        assert max(cue["at"] for cue in spec["cues"]) < spec["duration"]


def test_future_intelligence_auto_plan_derives_protocol_flow_from_named_terms():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "MCP 协议中客户端向服务端发起工具调用，再接收结果。"}]},
            narration={"duration_s": 5.0, "lines": [{"start": 0.0, "duration": 5.0}]},
            source_assets={},
        )
        spec = json.loads((project / result["plan"]["shots"][0]["spec"])
                          .read_text(encoding="utf-8"))
        assert spec["grammar"] == "t1_3b1b"
        assert [cue.get("text") for cue in spec["cues"][:-1]] == [
            "MCP → 协议", "协议 → Client", "Client → Server", "Server → 工具",
            "工具 → 结果"]
        assert spec["cues"][-1]["kind"] == "highlight"
        assert max(cue["at"] for cue in spec["cues"]) < spec["duration"]


def test_auto_plan_pads_sub_two_second_narration_with_a_visual_hold():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "narration": "RAG 短句。"}]},
            narration={"duration_s": 1.83, "lines": [{"start": 0.0, "duration": 1.83}]},
            source_assets={},
        )
        shot = result["plan"]["shots"][0]
        spec = json.loads((project / shot["spec"]).read_text(encoding="utf-8"))
        assert shot["duration_s"] == 1.83
        assert spec["duration"] == 2.0
        assert spec["contentops_timing"]["retained_slot_s"] == 1.83
        assert spec["contentops_timing"]["render_tail_to_trim_s"] == 0.17
        assert spec["contentops_timing"]["measured_speech_overlap_s"] == 1.83
        assert max(cue["at"] for cue in spec["cues"]) <= 1.73
        assert spec["contentops_timing"]["semantic_completion_verified"] is False


def test_future_intelligence_auto_plan_does_not_compare_raw_retrieval_scores():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "融合排名，避免直接比较不同原始分数。"}]},
            narration={"duration_s": 4.5, "lines": [{"start": 0.0, "duration": 4.5}]},
            source_assets={},
        )
        spec = json.loads((project / result["plan"]["shots"][0]["spec"])
                          .read_text(encoding="utf-8"))
        equations = [cue["text"] for cue in spec["cues"]
                     if cue["kind"] == "equation"]
        assert equations == [
            "BM25 原始分",
            "向量相似度",
            "1/(k+rank₁(d)) + 1/(k+rank₂(d))",
        ]


def test_1024_auto_plan_requires_and_carries_real_source_stills():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        source = project / "assets" / "terminal.png"
        source.parent.mkdir(parents=True)
        # The planner only localizes an existing source path; it does not claim
        # this minimal fixture passed visual or rights acceptance.
        source.write_bytes(b"test image placeholder")
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-1024.json").read_text(encoding="utf-8"))
        source_id = "evidence-01"
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-1024", account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": source_id,
                               "narration": "这段代码调用 MCP 工具接口。"}]},
            narration={"duration_s": 3.0, "lines": [{"start": 0.0, "duration": 3.0}]},
            source_assets={source_id: {"id": source_id, "type": "REAL_SCREENSHOT",
                                       "repo_path": source.relative_to(ROOT).as_posix()}},
        )
        shot = result["plan"]["shots"][0]
        spec = json.loads((project / shot["spec"]).read_text(encoding="utf-8"))
        assert shot["source_asset_id"] == source_id
        assert shot["motion_syntax"] == "t2_keynote_ui"
        assert spec["theme"] == animation_backend.palette_from_dna(dna)
        assert spec["cues"][0]["kind"] == "image"
        assert spec["cues"][0]["image"]
        digest = huashu_motion_adapter._sha(source)
        assert spec["contentops_source"]["sha256"] == digest
        manifest = project / "sources" / "assets.json"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps({"assets": [{
            "id": source_id, "type": "REAL_SCREENSHOT", "repo_path": source.relative_to(ROOT).as_posix(),
            "sha256": digest, "permission": "CREATED_BY_OWNER", "usage_scope": "test fixture only"}]}),
            encoding="utf-8")
        validated_path, validated_spec = huashu_motion_adapter._validate_spec(project, shot["spec"])
        assert validated_path.is_file() and validated_spec["contentops_source"]["asset_id"] == source_id
        source.write_bytes(b"changed screenshot bytes")
        try:
            huashu_motion_adapter._validate_spec(project, shot["spec"])
        except ValueError as exc:
            assert "hash does not match" in str(exc)
        else:
            raise AssertionError("changed source image bytes must invalidate the motion spec")


def test_1024_uses_ocr_matched_screenshot_region_for_camera_motion():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        source = project / "assets" / "terminal.png"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"registered screenshot bytes")
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-1024.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-1024", account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "evidence-01",
                               "narration": "MCP 工具调用完成后返回真实结果。"}]},
            narration={"duration_s": 3.5, "lines": [{"start": 0.0, "duration": 3.5}]},
            source_assets={"evidence-01": {
                "id": "evidence-01", "type": "USER_PROVIDED_IMAGE",
                "repo_path": source.relative_to(ROOT).as_posix(),
                "ocr_regions": [{"text": "MCP 工具调用", "confidence": 0.94,
                                 "rect": [0.11, 0.22, 0.31, 0.06]}],
            }},
        )
        shot = result["plan"]["shots"][0]
        spec = json.loads((project / shot["spec"]).read_text(encoding="utf-8"))
        assert shot["motion_syntax"] == "t2_keynote_ui"
        assert shot["ocr_targets"] == [{"text": "MCP 工具调用", "confidence": 0.94,
                                        "rect": [0.11, 0.22, 0.31, 0.06],
                                        "matched_terms": ["mcp", "具调", "工具", "调用"]}]
        assert spec["grammar"] == "t2_keynote_ui"
        assert spec["cues"][0]["kind"] == "image" and spec["cues"][0]["image"]
        target = spec["cues"][1]
        assert target["kind"] == "highlight"
        assert target["data"]["rect"] == [0.11, 0.22, 0.31, 0.06]
        # t2 only pushes when fill/rect_width clears its 1.18x floor, so the
        # planner must fill the frame with the framed region, not leave the
        # 0.42 default that silently pins the camera at 1.0x on wide targets.
        assert target["data"]["fill"] > 0.37
        assert spec["safe"]["bottom"] > 0


def test_code_snapshot_uses_its_ocr_region_instead_of_a_generic_icon():
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000b49444154789c636000020000050001a5f645400000000049454e44ae426082"
    )
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        source = project / "assets" / "source-anchor.png"
        source.parent.mkdir(parents=True)
        source.write_bytes(png)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence", account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "visual_role": "proof",
                               "narration": "Configuration settings for"}]},
            narration={"duration_s": 3.0, "lines": [{"start": 0.0, "duration": 3.0}]},
            source_assets={"source-01": {
                "id": "source-01", "type": "CODE_SNAPSHOT",
                "repo_path": source.relative_to(ROOT).as_posix(),
                "ocr_regions": [
                    {"text": "Configuration settings for", "confidence": 0.96,
                     "rect": [0.1, 0.15, 0.7, 0.04]},
                    {"text": "Master configuration for", "confidence": 0.94,
                     "rect": [0.1, 0.28, 0.7, 0.04]},
                ],
            }},
        )
        shot = result["plan"]["shots"][0]
        spec = json.loads((project / shot["spec"]).read_text(encoding="utf-8"))
        assert shot["motion_syntax"] == "t2_keynote_ui"
        assert len(shot["ocr_targets"]) == 1
        assert shot["ocr_targets"][0]["rect"] == [0.1, 0.15, 0.7, 0.04]
        assert spec["cues"][0]["kind"] == "image"
        assert spec["cues"][1]["kind"] == "highlight"


def test_code_snapshot_without_ocr_keeps_the_source_as_the_main_visual():
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000b49444154789c636000020000050001a5f645400000000049454e44ae426082"
    )
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        source = project / "assets" / "source-anchor.png"
        source.parent.mkdir(parents=True)
        source.write_bytes(png)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence", account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "visual_role": "proof",
                               "narration": "A line with no source OCR match"}]},
            narration={"duration_s": 3.0, "lines": [{"start": 0.0, "duration": 3.0}]},
            source_assets={"source-01": {
                "id": "source-01", "type": "CODE_SNAPSHOT",
                "repo_path": source.relative_to(ROOT).as_posix(),
            }},
        )
        shot = result["plan"]["shots"][0]
        spec = json.loads((project / shot["spec"]).read_text(encoding="utf-8"))
        assert shot["motion_syntax"] == "t2_keynote_ui"
        assert spec["cues"][0]["kind"] == "image"
        # A t2 spec only draws cues t2 knows. The previous revision emitted a
        # whiteboard ``draw`` cue here, which Huashu ignores silently, so the
        # shot rendered one still with no second beat at all.
        drawn = {cue["kind"] for cue in spec["cues"]}
        assert drawn <= {"image", "highlight", "number", "title"}
        assert len([cue for cue in spec["cues"] if cue["kind"] == "image"]) == 1


def test_code_snapshot_uses_each_ocr_camera_target_only_once():
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000b49444154789c636000020000050001a5f645400000000049454e44ae426082"
    )
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        source = project / "assets" / "source-anchor.png"
        source.parent.mkdir(parents=True)
        source.write_bytes(png)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        lines = [
            {"id": f"P-{index:02d}", "asset_id": "source-01", "visual_role": "proof",
             "narration": "Configuration settings for"}
            for index in range(1, 4)
        ]
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence", account_dna=dna,
            script={"lines": lines},
            narration={"duration_s": 8.8, "lines": [{"start": i * 3.0, "duration": 2.8}
                                  for i in range(3)]},
            source_assets={"source-01": {
                "id": "source-01", "type": "CODE_SNAPSHOT",
                "repo_path": source.relative_to(ROOT).as_posix(),
                "ocr_regions": [
                    {"text": "Configuration settings", "confidence": 0.96,
                     "rect": [0.1, 0.15, 0.7, 0.04]},
                    {"text": "Configuration settings", "confidence": 0.95,
                     "rect": [0.1, 0.28, 0.7, 0.04]},
                ],
            }},
        )
        grammars = [shot["motion_syntax"] for shot in result["plan"]["shots"]]
        assert grammars == ["t2_keynote_ui", "t2_keynote_ui", "t2_keynote_ui"]


def test_motion_plan_uses_the_code_snapshot_for_the_claimed_source_file():
    refs = [{"path": "projects/demo/sources/research-candidates/files/src/engine.py"}]
    assets = [
        {"id": "source-anchor-01", "type": "CODE_SNAPSHOT",
         "source_document": "sources/research-candidates/files/src/config.py"},
        {"id": "source-anchor-02", "type": "CODE_SNAPSHOT",
         "source_document": "sources/research-candidates/files/src/engine.py"},
        {"id": "generated-video", "type": "GENERATED_VIDEO",
         "source_document": "sources/research-candidates/files/src/engine.py"},
    ]
    assert m5_production._source_snapshot_for_refs(refs, assets) == "source-anchor-02"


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


def test_m5_auto_selects_future_profile_motion_after_measured_narration():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        for relative, payload in {
            "sources/assets.json": {"assets": [{"id": "source-01",
                                                    "repo_path": "projects/source.png",
                                                    "type": "SCREENSHOT"}]},
            "sources/source-refs.json": {"refs": [{"id": "E-01",
                                                      "url": "https://docs.example.test/rag"}]},
            "script/script.json": {"lines": [{"id": "P-01", "asset_id": "source-01",
                                                "claim": "C-01",
                                                "narration": "混合检索并行找词项和语义候选。"}]},
            "script/claims.json": {"claims": [{"id": "C-01", "artifacts": ["E-01"]}]},
        }.items():
            path = project / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload), encoding="utf-8")
        old_run = m5_production.hidden_run
        commands = []

        def fake_run(command, **_options):
            commands.append(command)
            payload = {"execution": {"state": "EXECUTED",
                                     "adapter_receipt": {"asset_id": "huashu-P-01"}},
                       "receipt": "receipts/executions/test.json"}
            return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

        # Issue #550: the auto-plan runs for an explicitly chosen engine only.
        cfg = {"account_slug": "x-superplay-future-intelligence",
               "motion": {"backend": "huashu-art-motion"}}
        _seed_motion_preflight(project, cfg)
        m5_production.hidden_run = fake_run
        try:
            result = m5_production.stage_motion(
                project, cfg,
                {"lines": [{"id": "P-01", "asset_id": "source-01", "claim": "C-01",
                            "narration": "混合检索并行找词项和语义候选。"}]},
                require_copy_review=False,
                narration={"duration_s": 4.5, "lines": [{"start": 0.0, "duration": 4.5}]},
            )
        finally:
            m5_production.hidden_run = old_run
        plan_paths = list((project / "motion" / "auto").glob("shot-plan-*.json"))
        assert len(plan_paths) == 1
        plan = json.loads(plan_paths[0].read_text(encoding="utf-8"))
        receipt = json.loads((project / "receipts" / "motion-stage.json")
                             .read_text(encoding="utf-8"))
        assert result["backend"] == "huashu-art-motion"
        assert plan["account_id"] == "x-superplay-future-intelligence"
        assert plan["shots"][0]["source_refs"] == ["https://docs.example.test/rag"]
        assert receipt["shots"][0]["content_point"] == "混合检索并行找词项和语义候选。"
        assert commands[0][commands[0].index("--asset-id") + 1] == "huashu-P-01"
        assert "huashu_motion_adapter.py" in commands[0][1]
        assert plan["shots"][0]["backend"] == "huashu-art-motion"


def test_m5_preserves_explicit_evidence_on_the_actual_storyboard():
    # Synthetic local inputs exercise the production stages, not editorial approval.
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as temp:
        project = Path(temp)
        (project / "sources").mkdir()
        (project / "script").mkdir()
        (project / "receipts").mkdir()
        image = project / "sources/proof.svg"
        image.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text y="20">git diff</text></svg>',
                         encoding="utf-8")
        diagram = project / "sources/diagram.svg"
        diagram.write_text('<svg xmlns="http://www.w3.org/2000/svg"><circle r="8"/></svg>', encoding="utf-8")
        def asset(path, kind, evidence):
            return {"id": path.stem, "type": kind, "repo_path": path.relative_to(ROOT).as_posix(),
                    "permission": "CREATED_BY_OWNER", "evidence_capable": evidence,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        assets = {"proof": asset(image, "REAL_SCREENSHOT", True),
                  "diagram": asset(diagram, "DIAGRAM", False),
                  "motion": {**asset(diagram, "GENERATED_IMAGE", False), "id": "motion", "generated": True}}
        line = {"id":"N1", "narration":"检查暂存区的差异。", "caption":"暂存区", "asset_id":"proof"}
        script = {"schema":m5_production.SCRIPT_SCHEMA, "lines":[line]}
        observation = {"segment_id":"N1", "shot_id":"git", "asset_id":"proof", "visual_role":"demo",
                       "evidence_need":"direct_observation"}
        mechanism = {"segment_id":"N1", "shot_id":"attention", "asset_id":"diagram",
                     "visual_role":"explain", "evidence_need":"explanation"}
        script["visual_shots"] = [observation, mechanism]
        doc = project / "script/script.json"
        target = project / "script/storyboard.json"
        receipt = project / "receipts/motion-stage.json"
        def check_script():
            doc.write_text(json.dumps(script), encoding="utf-8")
            return m5_production.stage_script(project, m5_production.ClaimLedger(), assets)
        def storyboard():
            return m5_production.stage_storyboard(project, {}, script,
                    {"duration_s":4.0,"lines":[{"line_id":"N1","start":0.0,"duration":4.0}]}, {}, assets)
        def blocked(fn, code):
            try:
                fn()
            except m5_production.M5Blocked as exc:
                assert code in str(exc), exc
            else:
                raise AssertionError(f"expected {code}")
        observation["evidence_need"] = "direct_observaton"  # explicitly set but mistyped
        blocked(check_script, "VISUAL_EVIDENCE_NEED")
        observation["evidence_need"] = "direct_observation"
        observation["asset_id"] = "diagram"
        blocked(check_script, "VISUAL_EVIDENCE_REQUIRED")
        assert not (project / "receipts/script-check.json").exists()
        assert not (project / "script/master.md").exists()
        observation["asset_id"] = "proof"
        check_script()
        assert [x["asset_id"] for x in storyboard()["storyboard"]["shots"]] == ["proof", "diagram"]
        saved = target.read_bytes()
        from contentops.workflow.m5_storyboard_stage import planned_visual_slots
        planned = planned_visual_slots(script, {"duration_s": 4.0, "lines": [
            {"line_id": "N1", "start": 0.0, "duration": 4.0}]}, blocked_error=m5_production.M5Blocked)
        receipt.write_text(json.dumps({"state":"OK", "script_sha256":m5_production._payload_sha256(script),
                "narration_timeline_sha256": m5_production._payload_sha256({"slots":planned,
                    "narration_lines":[{"line_id":"N1","start":0.0,"duration":4.0}], "duration_s":4.0}),
                "shots":[{"placement_id":"git","asset_id":"motion"}]}), encoding="utf-8")
        blocked(storyboard, "VISUAL_AUTHORED_MISMATCH")
        assert target.read_bytes() == saved
        receipt.unlink()  # only the synthetic temporary fixture
        image.write_text("changed after check", encoding="utf-8")
        blocked(storyboard, "VISUAL_ASSET_STALE")
        assert target.read_bytes() == saved
        # A legacy narration-line plan also honours a newly declared, future motion
        # derivative: a diagram can illustrate an explanation, never an observation.
        del script["visual_shots"]
        line.update(asset_id="diagram", evidence_need="explanation", motion_asset_id="future")
        check_script()  # not generated yet; no approval implied
        blocked(storyboard, "not registered")
        assets["future"] = {**assets["motion"], "id":"future"}
        assert storyboard()["storyboard"]["shots"][0]["asset_id"] == "future"
        line["evidence_need"] = "direct_observation"
        blocked(check_script, "VISUAL_EVIDENCE_REQUIRED")


def test_auto_profile_motion_receipt_replaces_the_still_on_the_m5_timeline():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        source = project / "assets" / "source.png"
        clip = project / "assets" / "generated" / "huashu" / "huashu-P-01.mp4"
        source.parent.mkdir(parents=True)
        clip.parent.mkdir(parents=True)
        source.write_bytes(b"registered user source still")
        clip.write_bytes(b"generated Huashu motion clip")
        script = {"schema": m5_production.SCRIPT_SCHEMA, "lines": [{
            "id": "P-01", "asset_id": "source-01", "claim": "C-01",
            "narration": "先召回，再融合候选。", "caption": "两路召回",
        }]}
        script_path = project / "script" / "script.json"
        script_path.parent.mkdir(parents=True)
        script_path.write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
        motion_receipt = {
            "schema": "contentops.m5-motion-stage/v1", "backend": "huashu-art-motion",
            "state": "OK", "script_sha256": m5_production._payload_sha256(script),
            "shots": [{"placement_id": "P-01", "asset_id": "huashu-P-01"}],
        }
        (project / "receipts" / "motion-stage.json").parent.mkdir(parents=True)
        from contentops.workflow.m5_storyboard_stage import planned_visual_slots
        motion_receipt["narration_timeline_sha256"] = m5_production._payload_sha256({"slots":
            planned_visual_slots(script, {"duration_s":4.0, "lines":[{"start":0.0, "duration":4.0}]},
                                 blocked_error=m5_production.M5Blocked),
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

        result = m5_production.stage_storyboard(
            project, {"target": {"resolution": "1080x1920"}}, script,
            narration, {}, assets)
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
                    m5_production.stage_storyboard(project, cfg, script, voice, {}, assets)
                except m5_production.M5Blocked as exc:
                    assert "narration timeline" in str(exc)
                else:
                    raise AssertionError("old timed motion cannot enter the new narration clock")
        changed_script = json.loads(json.dumps(script))
        changed_script["lines"][0]["narration"] = "重排候选并输出结果。"
        changed_script["lines"][0]["motion_asset_id"] = "huashu-P-01"
        script_path.write_text(json.dumps(changed_script, ensure_ascii=False), encoding="utf-8")
        for cfg in ({}, {"motion": {"backend":"huashu-art-motion"}}):
            try:
                m5_production.stage_storyboard(project, cfg, changed_script, narration, {}, assets)
            except m5_production.M5Blocked as exc:
                assert "does not match" in str(exc)
            else:
                raise AssertionError("a stale successful receipt cannot silently reuse the line-level clip")


def test_a_declared_bookend_decision_must_be_confirmed():
    """A rejected or undecided bookend is a failed decision, not a skipped one."""
    profile = {"enabled": True, "provider": "minimax-h3"}
    assert m5_production.require_bookend_decision({}, provider=None) is None
    assert m5_production.require_bookend_decision(
        profile, provider="minimax-h3", confirmed=True,
        confirmation={"decision": "CONFIRMED"}) is None
    for decision in ("DECLINED", "NOT_CONFIRMED"):
        try:
            m5_production.require_bookend_decision(
                profile, provider="minimax-h3", confirmed=False,
                confirmation={"decision": decision})
        except m5_production.M5Blocked as exc:
            assert decision in str(exc), exc
        else:
            raise AssertionError(f"{decision} must fail closed")


def test_produce_refuses_an_undecided_bookend_before_building():
    """The run stops at the decision; it never renders around it."""
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "id: bookend-decision\n"
            "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        (project / "receipts").mkdir()
        (project / "receipts" / "production-intent.json").write_text(json.dumps({
            "schema": "contentops.production-intent/v1",
            "account_slug": "x-superplay-future-intelligence",
            "avatar_intro": "yes", "avatar_outro": "no",
            "avatar_quota_budget": "7pp", "motion_backend": "none",
        }), encoding="utf-8")
        with mock.patch.object(produce_video, "_guard_checkout", return_value={}), \
                mock.patch.object(produce_video, "_prepare_brief_inputs", return_value={}), \
                mock.patch.object(produce_video, "_input_digest", return_value="d" * 64), \
                mock.patch.object(produce_video, "_reusable", return_value=None), \
                mock.patch.object(produce_video.m5_production, "build") as build, \
                mock.patch.object(produce_video.sys.stdin, "isatty", return_value=False):
            try:
                produce_video.produce(project)
            except m5_production.M5Blocked as exc:
                assert "bookend" in str(exc).lower(), exc
            else:
                raise AssertionError("an undecided bookend decision must fail closed")
        build.assert_not_called()


def test_a_recorded_no_bookend_decision_is_honoured_not_failed():
    """A signed no/no is an opt-out; account DNA must not force bookends."""
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "id: bookend-opt-out\n"
            "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        (project / "receipts").mkdir()
        (project / "receipts" / "production-intent.json").write_text(json.dumps({
            "schema": "contentops.production-intent/v1",
            "account_slug": "x-superplay-future-intelligence",
            "avatar_intro": "no", "avatar_outro": "no",
            "avatar_quota_budget": None, "motion_backend": "none",
        }), encoding="utf-8")
        with mock.patch.object(produce_video, "_guard_checkout", return_value={}), \
                mock.patch.object(produce_video, "_prepare_brief_inputs", return_value={}), \
                mock.patch.object(produce_video, "_input_digest", return_value="d" * 64), \
                mock.patch.object(produce_video, "_reusable", return_value=None), \
                mock.patch.object(produce_video.m5_production, "build",
                                  return_value={"stages": {},
                                                "human_review": "PENDING_FOUNDER_REVIEW"}) as build, \
                mock.patch.object(produce_video.sys.stdin, "isatty", return_value=False):
            try:
                produce_video.produce(project)
            except m5_production.M5Blocked:
                pass  # no render artifacts in this fixture
        assert build.call_count == 1
        assert "avatar_provider" not in build.call_args.kwargs
        assert build.call_args.kwargs["avatar_use_decision"] is False


def _avatar_receipt_project(tmp: str, *, quota: str = "7pp",
                            intro: str = "yes", outro: str = "no") -> Path:
    """A project whose recorded intent asks for H3 bookend(s) under a quota."""
    project = Path(tmp)
    project.mkdir(parents=True, exist_ok=True)
    (project / "project.yaml").write_text(
        "id: avatar-receipt\n"
        "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
    (project / "receipts").mkdir(parents=True, exist_ok=True)
    (project / "receipts" / "production-intent.json").write_text(json.dumps({
        "schema": "contentops.production-intent/v1",
        "account_slug": "x-superplay-future-intelligence",
        "avatar_intro": intro, "avatar_outro": outro,
        "avatar_quota_budget": quota, "motion_backend": "none",
    }), encoding="utf-8")
    return project


def test_produce_consumes_a_valid_noninteractive_avatar_confirmation_receipt():
    """An explicit bound receipt is the non-interactive H3 enable path (#254 AC1)."""
    from contentops.workflow import avatar_confirmation
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = _avatar_receipt_project(tmp)
        receipt = avatar_confirmation.sign_confirmation(
            project, reviewer="Test Reviewer", expires_at="2099-01-01T00:00:00Z")
        assert receipt["status"] == avatar_confirmation.STATUS_CONFIRMED
        with mock.patch.object(produce_video, "_guard_checkout", return_value={}), \
                mock.patch.object(produce_video, "_prepare_brief_inputs", return_value={}), \
                mock.patch.object(produce_video, "_input_digest", return_value="d" * 64), \
                mock.patch.object(produce_video, "_reusable", return_value=None), \
                mock.patch.object(produce_video.m5_production, "build",
                                  return_value={"stages": {},
                                                "human_review": "PENDING_FOUNDER_REVIEW"}) as build, \
                mock.patch.object(produce_video.sys.stdin, "isatty", return_value=False):
            try:
                produce_video.produce(
                    project, avatar_provider="minimax-h3", avatar_quota_budget="7pp",
                    avatar_confirmation_receipt=project / avatar_confirmation.RECEIPT)
            except m5_production.M5Blocked:
                pass  # no render artifacts in this fixture
        assert build.call_count == 1
        kwargs = build.call_args.kwargs
        assert kwargs["avatar_generation_confirmed"] is True
        confirmation = kwargs["avatar_confirmation"]
        assert confirmation["decision"] == "CONFIRMED", confirmation
        assert confirmation["origin"] == avatar_confirmation.ORIGIN
        assert confirmation["human_confirmation"] is True
        assert confirmation["reviewer"] == "Test Reviewer"
        saved = json.loads((project / "receipts" / "avatar-generation-consent.json").read_text())
        assert saved["decision"] == "CONFIRMED"
        assert saved["human_confirmation"] is True
        assert saved["run_id"] == confirmation["run_id"]
        assert saved["confirmation_receipt"]["reviewer"] == "Test Reviewer"


def test_produce_rejects_invalid_avatar_confirmation_receipts_before_build():
    """Expired, malformed or mismatched receipts fail closed; nothing is built."""
    from contentops.workflow import avatar_confirmation
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = _avatar_receipt_project(tmp)
        base = avatar_confirmation.sign_confirmation(
            project, reviewer="Test Reviewer", expires_at="2099-01-01T00:00:00Z")
        receipt_path = project / avatar_confirmation.RECEIPT
        cases = (
            ("expired", {"expires_at": "2020-01-01T00:00:00Z"},
             avatar_confirmation.AVATAR_CONFIRMATION_EXPIRED),
            ("wrong-project", {"project": "projects/another-project"},
             avatar_confirmation.AVATAR_CONFIRMATION_PROJECT_MISMATCH),
            ("wrong-intent", {"intent_digest": "f" * 64},
             avatar_confirmation.AVATAR_CONFIRMATION_INTENT_MISMATCH),
            ("wrong-provider", {"provider": "other-avatar-provider"},
             avatar_confirmation.AVATAR_CONFIRMATION_PROVIDER_MISMATCH),
            ("wrong-quota", {"quota": "14pp"},
             avatar_confirmation.AVATAR_CONFIRMATION_QUOTA_MISMATCH),
        )
        for name, change, expected in cases:
            receipt = dict(base)
            receipt.update(change)
            receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
            with mock.patch.object(produce_video, "_guard_checkout", return_value={}), \
                    mock.patch.object(produce_video, "_prepare_brief_inputs", return_value={}) as prepare, \
                    mock.patch.object(produce_video.m5_production, "build") as build, \
                    mock.patch.object(produce_video.sys.stdin, "isatty", return_value=False):
                try:
                    produce_video.produce(
                        project, avatar_provider="minimax-h3", avatar_quota_budget="7pp",
                        avatar_confirmation_receipt=receipt_path)
                except m5_production.M5Blocked as exc:
                    assert expected in str(exc), (name, str(exc))
                else:
                    raise AssertionError(f"{name}: an invalid receipt must fail closed")
            build.assert_not_called()
            prepare.assert_not_called()
        receipt_path.write_text("{not json", encoding="utf-8")
        with mock.patch.object(produce_video, "_guard_checkout", return_value={}), \
                mock.patch.object(produce_video, "_prepare_brief_inputs", return_value={}) as prepare, \
                mock.patch.object(produce_video.m5_production, "build") as build:
            try:
                produce_video.produce(
                    project, avatar_provider="minimax-h3", avatar_quota_budget="7pp",
                    avatar_confirmation_receipt=receipt_path)
            except m5_production.M5Blocked as exc:
                assert avatar_confirmation.AVATAR_CONFIRMATION_MALFORMED in str(exc), str(exc)
            else:
                raise AssertionError("malformed: an unreadable receipt must fail closed")
        build.assert_not_called()
        prepare.assert_not_called()


def test_confirm_avatar_generation_rejects_an_invalid_receipt_dict():
    """A forged/expired/mismatched receipt dictionary fails closed at the consent gate."""
    from contentops.workflow import avatar_confirmation
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = _avatar_receipt_project(tmp)
        avatar_confirmation.sign_confirmation(
            project, reviewer="Test Reviewer", expires_at="2099-01-01T00:00:00Z")
        record = avatar_confirmation.require_confirmation(
            project, provider="minimax-h3", quota="7pp")
        cases = (
            ("expired", {"expires_at": "2020-01-01T00:00:00Z"},
             avatar_confirmation.AVATAR_CONFIRMATION_EXPIRED),
            ("wrong-project", {"project": "projects/another-project"},
             avatar_confirmation.AVATAR_CONFIRMATION_PROJECT_MISMATCH),
            ("wrong-quota", {"quota": "14pp"},
             avatar_confirmation.AVATAR_CONFIRMATION_QUOTA_MISMATCH),
        )
        for name, change, expected in cases:
            forged = dict(record)
            forged.update(change)
            with mock.patch.object(m5_production.sys.stdin, "isatty", return_value=False):
                try:
                    m5_production.confirm_avatar_generation(
                        project, provider="minimax-h3", quota_budget="7pp",
                        run_id=f"run-{name}", confirmation_receipt=forged)
                except avatar_confirmation.AvatarConfirmationError as exc:
                    assert exc.kind == expected, (name, exc.kind)
                else:
                    raise AssertionError(f"{name}: an invalid receipt dict must fail closed")
        assert not (project / "receipts" / "avatar-generation-consent.json").exists()


def test_stage_avatar_revalidates_a_noninteractive_receipt_before_generating():
    """The avatar stage independently re-verifies the receipt it consumes."""
    from contentops.workflow import avatar_confirmation
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        root = Path(tmp)
        project = _avatar_receipt_project(
            str(root / "project"), quota="14pp", intro="yes", outro="yes")
        assets = root / "assert"
        assets.mkdir()
        portrait = assets / "portrait.png"
        voice = assets / "voice.wav"
        portrait.write_bytes(b"registered portrait")
        voice.write_bytes(b"registered voice reference")
        manifest = {
            "local_only": True, "do_not_commit_media": True,
            "primary": {"presenter_reference": "portrait", "voice_reference": "voice"},
            "assets": [
                {"asset_id": "portrait", "relative_path": "portrait.png",
                 "sha256": m5_production._sha256(portrait)},
                {"asset_id": "voice", "relative_path": "voice.wav",
                 "sha256": m5_production._sha256(voice)},
            ],
        }
        (assets / "asset-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        avatar_confirmation.sign_confirmation(
            project, reviewer="Test Reviewer", expires_at="2099-01-01T00:00:00Z")
        record = avatar_confirmation.require_confirmation(
            project, provider="minimax-h3", quota="14pp")
        confirmed = m5_production.confirm_avatar_generation(
            project, provider="minimax-h3", quota_budget="14pp",
            run_id="run-stage-receipt", confirmation_receipt=record)
        assert confirmed["decision"] == "CONFIRMED", confirmed
        assert confirmed["origin"] == avatar_confirmation.ORIGIN
        consent_path = project / "receipts" / "avatar-generation-consent.json"
        saved = json.loads(consent_path.read_text(encoding="utf-8"))
        assert saved["confirmation_receipt"]["schema"] == avatar_confirmation.SCHEMA
        assert saved["confirmation_receipt"]["status"] == avatar_confirmation.STATUS_CONFIRMED

        def fake_clip(_project, *, role, **_kwargs):
            video = _project / f"fake-{role}.mp4"
            return {"video": video, "receipt": video.with_name(video.name + ".receipt.json"),
                    "sha256": "e" * 64, "reused": False, "duration_s": 4.4,
                    "weekly_before": 80.0, "weekly_after": 80.0}

        with mock.patch.object(m5_production, "_run_h3_avatar_clip",
                               side_effect=fake_clip) as generate:
            ready = m5_production.stage_avatar(
                project, "demo", asset_root=assets, quota_budget="14pp",
                intro_line="开场", outro_line="结尾", generation_confirmed=True,
                confirmation=confirmed)
        assert ready["state"] == "READY", ready
        assert generate.call_count == 2
        assert ready["generation_confirmation"]["origin"] == avatar_confirmation.ORIGIN

        tampered = json.loads(consent_path.read_text(encoding="utf-8"))
        tampered["confirmation_receipt"]["expires_at"] = "2020-01-01T00:00:00Z"
        consent_path.write_text(json.dumps(tampered), encoding="utf-8")
        with mock.patch.object(m5_production, "_run_h3_avatar_clip") as generate:
            rejected = m5_production.stage_avatar(
                project, "demo", asset_root=assets, quota_budget="14pp",
                intro_line="开场", outro_line="结尾", generation_confirmed=True,
                confirmation=confirmed)
        assert rejected["state"] == "PARTIAL", rejected
        assert rejected.get("generation_skipped") is True, rejected
        assert "receipt" in str(rejected.get("blocked_reason", "")).lower(), rejected
        generate.assert_not_called()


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


def test_stage_motion_honors_explicit_none_and_never_autoplans_from_dna():
    for payload in ({"motion": "none"}, {"motion": {"backend": "none"}}):
        with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
            project = Path(tmp)
            (project / "project.yaml").write_text(
                "id: motion-none\n"
                "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
            config = {"account_slug": "x-superplay-future-intelligence", **payload}
            with mock.patch.object(m5_production, "hidden_run") as run:
                result = m5_production.stage_motion(
                    project, config,
                    {"lines": [{"id": "P-01", "asset_id": "A1"}]},
                    require_copy_review=False,
                    narration={"lines": [{"line_id": "P-01", "duration": 3.0}]})
            assert result == {"state": "NOT_CONFIGURED", "shots": 0}, result
            run.assert_not_called()
            saved = json.loads(
                (project / "receipts" / "motion-stage.json").read_text(encoding="utf-8"))
            assert saved["state"] == "NOT_CONFIGURED"


def test_production_intent_motion_none_disables_dna_motion():
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "id: motion-none\n"
            "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        (project / "receipts").mkdir()
        (project / "receipts" / "production-intent.json").write_text(json.dumps({
            "schema": "contentops.production-intent/v1",
            "account_slug": "x-superplay-future-intelligence",
            "motion_backend": "none"}), encoding="utf-8")
        with mock.patch.object(m5_production, "hidden_run") as run:
            result = m5_production.stage_motion(
                project, {"account_slug": "x-superplay-future-intelligence"},
                {"lines": [{"id": "P-01", "asset_id": "A1"}]},
                require_copy_review=False,
                narration={"lines": [{"line_id": "P-01", "duration": 3.0}]})
        assert result == {"state": "NOT_CONFIGURED", "shots": 0}, result
        run.assert_not_called()


def test_runtime_readiness_checks_the_effective_motion_backend():
    """Preflight inspects the motion that will actually run, not the intent."""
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
        # Issue #550: the engine is explicit. Account DNA alone no longer
        # selects one, so the explicit project declaration drives readiness.
        (project / "project.yaml").write_text(
            "id: dna-motion\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: huashu-art-motion\n", encoding="utf-8")
        with mock.patch.object(gates, "_motion_runtime_present", return_value=False), \
                mock.patch.object(gates, "_env_has", return_value=True):
            readiness = gates.runtime_readiness(project, intent, ROOT)
        assert not readiness["ok"], readiness
        assert readiness["effective_backend"] == "huashu-art-motion", readiness
        assert any("Huashu motion runtime" in problem
                   for problem in readiness["problems"]), readiness
        # T1: the ASR detector policy replaces the blanket ONLINE_ASR_BLOCKED.
        assert not any("ONLINE_ASR_BLOCKED" in problem
                       for problem in readiness["problems"]), readiness
        assert readiness["asr_detector"]["policy"] == "auto", readiness
        assert readiness["asr_detector"]["state"] == "NOT_RUN", readiness
        # With nothing selected the resolver leaves the engine unset and does
        # not probe a Huashu runtime on the operator's behalf.
        (project / "project.yaml").write_text(
            "id: dna-motion\n"
            "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        with mock.patch.object(gates, "_motion_runtime_present", return_value=False) as probe, \
                mock.patch.object(gates, "_env_has", return_value=True):
            unset = gates.runtime_readiness(project, intent, ROOT)
        probe.assert_not_called()
        assert unset["effective_backend"] is None, unset
        assert not any("Huashu motion runtime" in problem
                       for problem in unset["problems"]), unset
        assert unset["asr_detector"]["state"] == "NOT_RUN", unset
        # An explicit motion:none removes the motion prerequisites; the ASR
        # detector policy records NOT_RUN evidence instead of blocking.
        (project / "project.yaml").write_text(
            "id: dna-motion\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: none\n", encoding="utf-8")
        with mock.patch.object(gates, "_motion_runtime_present", return_value=False) as probe, \
                mock.patch.object(gates, "_env_has", return_value=True) as has_key:
            readiness = gates.runtime_readiness(project, intent, ROOT)
        probe.assert_not_called()
        has_key.assert_not_called()  # SAPI must not inspect provider credentials.
        assert readiness["ok"], readiness
        assert readiness["problems"] == [], readiness
        assert readiness["asr_detector"]["state"] == "NOT_RUN", readiness
        # The explicit policy ``local`` keeps the fail-closed refusal.
        with mock.patch.object(gates, "_motion_runtime_present", return_value=False), \
                mock.patch.object(gates, "_env_has", return_value=True), \
                mock.patch("contentops.media.asr_detector.probe_local_detector",
                           return_value={"available": False, "kind": None, "version": None,
                                         "detail": "none installed"}):
            local = gates.runtime_readiness(
                project, {**intent, "asr_detector": "local"}, ROOT)
        assert not local["ok"], local
        assert any(p.startswith("LOCAL_ASR_DETECTOR_REQUIRED") for p in local["problems"]), local


def test_explicit_motion_backend_is_not_refused_or_overridden_by_dna():
    """Issue #550: account DNA no longer owns the engine; an explicit choice wins."""
    import production_gates as gates
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("id: motion-explicit\n", encoding="utf-8")
        intent = {"account_slug": "x-superplay-future-intelligence",
                  "motion_backend": "huashu-motion"}
        gates.apply_project_config(project, intent)
        written = (project / "project.yaml").read_text(encoding="utf-8")
        assert "backend: huashu-motion" in written, written
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("id: motion-unknown\n", encoding="utf-8")
        intent = {"account_slug": "x-superplay-future-intelligence",
                  "motion_backend": "not-a-registered-engine"}
        try:
            gates.apply_project_config(project, intent)
        except gates.GateError as exc:
            assert exc.code == "ENGINE_UNKNOWN", exc.code
        else:
            raise AssertionError("an unregistered engine name must fail as ENGINE_UNKNOWN")


def test_a_hand_written_engine_is_not_refused_by_account_dna():
    """Issue #550: any registered engine is accepted; DNA neither refuses nor overrides it."""
    import production_gates as gates
    from contentops.workflow import motion_backend
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "id: engine-swap\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: huashu-motion\n", encoding="utf-8")
        intent = {"account_slug": "x-superplay-future-intelligence",
                  "narration": "minimax-clone",
                  "motion_backend": "huashu-motion"}
        result = gates._dna_has(project, intent, ROOT)
        assert result["ok"], result
        decision = motion_backend.resolve_motion_backend(project, ROOT, intent=intent)
        assert decision["effective_backend"] == "huashu-motion", decision
        assert decision["source"] == "project_config", decision


def test_produce_video_cli_requires_strict_for_a_production_run():
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("id: strict-boundary\n", encoding="utf-8")
        with mock.patch.object(produce_video, "produce") as run, \
                mock.patch.object(sys, "argv", [
                    "produce_video.py", "--project", str(project), "--mode", "AUTO"]):
            code = produce_video.main()
        assert code == 4, code
        run.assert_not_called()
        # A diagnostic preview is the documented exemption and still resolves.
        expected = {"state": "QC_PASSED", "project": "strict-boundary"}
        with mock.patch.object(produce_video, "produce", return_value=expected) as run, \
                mock.patch.object(sys, "argv", [
                    "produce_video.py", "--project", str(project),
                    "--mode", "AUTO", "--diagnostic"]):
            assert produce_video.main() == 0
        assert run.call_count == 1


def test_auto_motion_and_final_storyboard_share_full_audio_slots():
    from contentops.workflow.m5_storyboard_stage import planned_visual_slots
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        dna = json.loads((ROOT / "config/accounts/x-superplay-future-intelligence.json")
                         .read_text(encoding="utf-8"))
        script = {"lines": [
            {"id": "L1", "asset_id": "A1", "narration": "RRF 按名次融合候选。"},
            {"id": "L2", "asset_id": "A2", "narration": "Agent调用后返回结果。"},
        ], "visual_shots": [
            {"shot_id": "L1-a", "segment_id": "L1", "asset_id": "A1",
             "visual_role": "explain", "duration_weight": 1},
            {"shot_id": "L1-b", "segment_id": "L1", "asset_id": "A2",
             "visual_role": "explain", "duration_weight": 3},
            {"shot_id": "L2-a", "segment_id": "L2", "asset_id": "A2",
             "visual_role": "explain"},
        ]}
        narration = {"duration_s": 4.3, "lines": [
            {"line_id": "L1", "start": 0.2, "duration": 1.4},
            {"line_id": "L2", "start": 2.25, "duration": 0.85},
        ]}
        slots = planned_visual_slots(script, narration, blocked_error=ValueError)
        result = motion_planner.build_auto_plan(backend="huashu-art-motion",
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna, script=script, narration=narration, source_assets={})
        assert slots[0]["start"] == 0 and slots[-1]["end"] == 4.3
        for planned, slot in zip(result["plan"]["shots"], slots):
            assert planned["placement_id"] == slot["placement_id"]
            assert planned["duration_s"] == slot["duration_s"]
            assert planned["start_s"] == slot["start"] and planned["end_s"] == slot["end"]
            spec = json.loads((project / planned["spec"]).read_text(encoding="utf-8"))
            assert spec["contentops_timing"]["retained_slot_s"] == slot["duration_s"]
            assert spec["contentops_timing"]["semantic_completion_verified"] is False
            assert all(cue["at"] < slot["duration_s"] for cue in spec["cues"])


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


def test_existing_local_audition_requires_exact_audio_hash_and_stays_audition():
    from contentops.workflow.m5_narration_stage import stage_narration
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        audio = project / "voice.wav"
        with wave.open(str(audio),"wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(8000)
            handle.writeframes(b"\x00\x00" * 4000)
        script={"lines":[{"id":"A","narration":"本地校准用例。"}]}
        rec={"schema":"contentops.local-tts-diagnostic/v1","engine":"generic-local",
             "text_sha256":hashlib.sha256("本地校准用例。".encode()).hexdigest(),
             "lines":[{"line_id":"A","start":0,"duration":0.5}]}
        receipt=project/"source.json"
        def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
        def write(path,obj):
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps(obj),encoding="utf-8")
        def length(path):
            with wave.open(str(path),"rb") as w:
                return w.getnframes()/w.getframerate()
        def forbidden(*a,**kw):
            raise AssertionError("existing audio must not call a provider")
        def run():
            write(receipt,rec)
            return stage_narration(project,script,provider="existing",
                narration_audio=audio,narration_receipt=receipt,blocked_error=ValueError,
                write_json=write,sha256=digest,duration=length,
                synthesize_windows_fn=forbidden,concat_with_pauses_fn=forbidden)
        for invalid in (None,"0"*64):
            if invalid is None:rec.pop("sha256",None)
            else:rec["sha256"]=invalid
            try:run()
            except ValueError as exc:assert "sha256" in str(exc)
            else:raise AssertionError("unbound or wrong audio bytes were imported")
        rec["sha256"]=digest(audio)
        result=run()
        assert result["source_receipt_sha256"] == digest(receipt)
        assert result["temporary_audition_only"] is True
        assert result["production_ready"] is False and result["publish_authorized"] is False
        assert result["source_voice_kind"] == "SYNTHETIC_AUDITION"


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
                  "motion_backend": "huashu-art-motion"}
        decision = motion_backend.resolve_motion_backend(project, ROOT, intent=intent)
        assert decision["state"] == "READY", decision
        assert decision["disabled"] is True, decision
        assert decision["effective_backend"] is None, decision
        assert decision["source"] == "explicit_none", decision
        assert len(decision["inputs_sha256"]) == 64, decision
        assert gates._effective_motion_backend(project, intent, ROOT) == "none"

        # An explicit intent none also dominates DNA without a project.yaml block.
        (project / "project.yaml").write_text(
            "id: resolver-none\n"
            "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        intent_none = {"account_slug": "x-superplay-future-intelligence",
                       "motion_backend": "none"}
        intent_decision = motion_backend.resolve_motion_backend(
            project, ROOT, intent=intent_none)
        assert intent_decision["disabled"] is True, intent_decision
        assert intent_decision["source"] == "explicit_none", intent_decision

        # Issue #550: removing the explicit decision leaves the engine unset.
        # Account DNA no longer selects one and the resolver never picks for
        # the operator.
        unset_decision = motion_backend.resolve_motion_backend(
            project, ROOT, intent={"account_slug": "x-superplay-future-intelligence"})
        assert unset_decision["disabled"] is False, unset_decision
        assert unset_decision["effective_backend"] is None, unset_decision
        assert unset_decision["source"] == "unset", unset_decision
        assert unset_decision["inputs_sha256"] != intent_decision["inputs_sha256"]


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
        # The stage consumes the preflight record; DNA cannot re-enable motion.
        with mock.patch.object(m5_production, "hidden_run") as run:
            result = run_motion(project, config, script, hidden_run=run, **kw)
        assert result == {"state": "NOT_CONFIGURED", "shots": 0}, result
        run.assert_not_called()

        # Changing the motion decision invalidates the preflight handoff.
        (project / "project.yaml").write_text(
            "id: preflight-none\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: huashu-art-motion\n", encoding="utf-8")
        with mock.patch.object(m5_production, "hidden_run") as run:
            try:
                run_motion(project, config, script, hidden_run=run, **kw)
            except ValueError as exc:
                assert "MOTION_PREFLIGHT_STALE" in str(exc), str(exc)
            else:
                raise AssertionError("stale preflight decision must block the motion stage")
        run.assert_not_called()


def test_runtime_readiness_and_preflight_share_effective_backend_before_spend():
    import production_gates as gates
    from contentops.workflow import m5_preflight, motion_backend

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        for rel in ("script/script.json", "sources/assets.json", "script/claims.json"):
            path = project / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}", encoding="utf-8")
        (project / "project.yaml").write_text(
            "id: shared-resolver\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: huashu-art-motion\n", encoding="utf-8")
        intent = {"account_slug": "x-superplay-future-intelligence",
                  "narration": "sapi"}
        with mock.patch.object(gates, "_motion_runtime_present", return_value=False) as probe, \
                mock.patch.object(gates, "_env_has", return_value=True):
            readiness = gates.runtime_readiness(project, intent, ROOT)
        assert readiness["effective_backend"] == "huashu-art-motion", readiness
        assert any("Huashu motion runtime" in problem
                   for problem in readiness["problems"]), readiness
        probe.assert_called_once()
        decision = motion_backend.resolve_motion_backend(project, ROOT, intent=intent)
        preflight = m5_preflight.evaluate_preflight(ROOT, project=project)
        assert preflight["checks"]["motion_backend"]["effective_backend"] == "huashu-art-motion"
        assert preflight["checks"]["motion_backend"]["inputs_sha256"] == decision["inputs_sha256"]

        # The CLI blocks on the missing runtime before produce() / narration spend.
        (project / "receipts").mkdir(exist_ok=True)
        (project / "receipts" / "production-intent.json").write_text(
            json.dumps(intent), encoding="utf-8")
        with mock.patch.object(gates, "_motion_runtime_present", return_value=False), \
                mock.patch.object(produce_video, "produce") as produce, \
                mock.patch.object(sys, "argv", [
                    "produce_video.py", "--project", str(project),
                    "--mode", "STRICT"]):
            assert produce_video.main() == 4
        produce.assert_not_called()


def _seed_motion_preflight(project: Path, config: dict, *, repo_root: Path = ROOT) -> dict:
    """Write a READY preflight receipt for the current resolved motion decision."""
    from contentops.workflow import motion_backend

    decision = motion_backend.resolve_motion_backend(project, repo_root, config=config)
    _write_json(project / "receipts" / "m5-preflight.json", {
        "schema": "contentops.m5-preflight/v1", "state": "READY",
        "checks": {"motion_backend": decision},
    })
    return decision


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_stage_motion_requires_a_valid_preflight_receipt():
    from contentops.workflow import m5_account_dna
    from contentops.workflow.m5_motion_stage import stage_motion as run_motion

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        # Issue #550: the engine is an explicit project choice, not a DNA default.
        (project / "project.yaml").write_text(
            "id: require-preflight\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: huashu-art-motion\n", encoding="utf-8")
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
        with mock.patch.object(m5_production, "hidden_run") as run:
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
        with mock.patch.object(m5_production, "hidden_run") as run:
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
        with mock.patch.object(m5_production, "hidden_run") as run:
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
            "motion:\n  backend: huashu-art-motion\n", encoding="utf-8")
        config = {"account_slug": "x-superplay-future-intelligence"}
        decision = _seed_motion_preflight(project, config)
        assert decision["effective_backend"] == "huashu-art-motion", decision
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
        # Isolate each tamper case from a pristine snapshot so an earlier
        # mutation cannot mask a later field's validation branch.
        for field, value in (("schema", "contentops.motion-backend/v0"),
                             ("disabled", True),
                             ("effective_backend", "remotion"),
                             ("source", "explicit_none")):
            tampered = copy.deepcopy(seeded_payload)
            tampered["checks"]["motion_backend"][field] = value
            _write_json(path, tampered)
            with mock.patch.object(m5_production, "hidden_run") as run:
                try:
                    run_motion(project, config, script, hidden_run=run, **kw)
                except ValueError as exc:
                    assert "MOTION_PREFLIGHT_STALE" in str(exc), (field, str(exc))
                    assert "motion decision changed after preflight" in str(exc), (
                        field, str(exc))
                else:
                    raise AssertionError(f"tampered {field} must block the motion stage")
            run.assert_not_called()

        tampered = copy.deepcopy(seeded_payload)
        tampered["checks"]["motion_backend"]["effective_backend"] = "evil-backend"
        _write_json(path, tampered)
        with mock.patch.object(m5_production, "hidden_run") as run:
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
        with mock.patch.object(m5_production, "hidden_run") as run:
            result = run_motion(
                project, config, {"lines": [{"id": "P-01", "asset_id": "A1"}]},
                hidden_run=run, **kw)
        assert result == {"state": "NOT_CONFIGURED", "shots": 0}, result
        run.assert_not_called()


def test_preflight_skips_huashu_probe_when_motion_is_unset():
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
            resolve_easel=lambda: {"status": "OK", "engine_id": "v0.3.0"},
            environ={"HUASHU_ART_MOTION_ROOT": str(Path(tmp) / "absent")})
        assert preflight["state"] == "READY", preflight
        assert not any(p.startswith("HUASHU_RUNTIME_MISSING")
                       for p in preflight["problems"]), preflight["problems"]
        assert "skipped_reason" in preflight["checks"]["huashu_runtime"]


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


def test_account_dna_motion_profile_no_longer_selects_an_engine():
    """Issue #550: DNA is recorded for traceability only; it never picks an engine."""
    from contentops.workflow import motion_backend

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        root = Path(tmp)
        accounts = root / "config" / "accounts"
        accounts.mkdir(parents=True)
        project = root / "project"
        project.mkdir()
        (project / "project.yaml").write_text(
            "id: dna-recorded\naccount_slug: fallback\n", encoding="utf-8")
        dna_path = accounts / "fallback.json"
        dna_path.write_text(json.dumps({
            "visual": {"motion_profile": {"backend": "huashu-art-motion"}}}),
            encoding="utf-8")
        decision = motion_backend.resolve_motion_backend(project, root)
        assert decision["effective_backend"] is None, decision
        assert decision["source"] == "unset", decision
        assert decision["dna_motion_recorded"] == "huashu-art-motion", decision

        dna_path.write_text(json.dumps({
            "pipeline": "M4",
            "visual": {"motion_profile": {"backend": "huashu-art-motion"}}}),
            encoding="utf-8")
        guarded = motion_backend.resolve_motion_backend(project, root)
        assert guarded["effective_backend"] is None, guarded
        assert guarded["source"] == "unset", guarded
        assert guarded["dna_motion_recorded"] is None, guarded


def test_preflight_skips_huashu_probe_for_disabled_and_non_huashu_backends():
    from contentops.workflow import m5_preflight

    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        repo = Path(tmp) / "repo"
        (repo / "scripts").mkdir(parents=True)
        (repo / "scripts" / "qc_visual.py").write_text("# qc\n", encoding="utf-8")
        missing = str(Path(tmp) / "absent-huashu")

        disabled = Path(tmp) / "disabled"
        disabled.mkdir()
        (disabled / "project.yaml").write_text(
            "id: disabled-probe\nmotion:\n  backend: none\n", encoding="utf-8")
        disabled_preflight = m5_preflight.evaluate_preflight(
            repo, project=disabled,
            resolve_easel=lambda: {"status": "OK", "engine_id": "v0.3.0"},
            environ={"HUASHU_ART_MOTION_ROOT": missing})
        assert disabled_preflight["state"] == "READY", disabled_preflight
        assert disabled_preflight["checks"]["huashu_runtime"]["skipped_reason"] == "MOTION_DISABLED"
        assert disabled_preflight["checks"]["huashu_runtime"]["found"] is False
        assert not any(p.startswith("HUASHU_RUNTIME_MISSING")
                       for p in disabled_preflight["problems"])

        clip = Path(tmp) / "clip"
        clip.mkdir()
        (clip / "project.yaml").write_text(
            "id: clip-probe\nmotion:\n  backend: remotion\n", encoding="utf-8")
        # T2: a selected renderer is probed through the engine registry (not
        # Huashu); stub its probe here so the host's Remotion install is moot.
        with mock.patch("contentops.media.engine_registry.probe",
                        return_value={"available": True, "version": "4.0.551",
                                      "note": "", "engine": "remotion"}):
            clip_preflight = m5_preflight.evaluate_preflight(
                repo, project=clip,
                resolve_easel=lambda: {"status": "OK", "engine_id": "v0.3.0"},
                environ={"HUASHU_ART_MOTION_ROOT": missing})
        assert clip_preflight["state"] == "READY", clip_preflight
        assert clip_preflight["checks"]["huashu_runtime"]["skipped_reason"] == "NOT_HUASHU_BACKEND"
        assert clip_preflight["checks"]["huashu_runtime"]["found"] is False
        assert clip_preflight["checks"]["renderer"]["engine"] == "remotion"
        assert clip_preflight["checks"]["renderer"]["state"] == "OK"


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
        with mock.patch.object(m5_production, "hidden_run") as run:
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
        # skip_compose=True skips preflight; unset motion must still return cleanly.
        with mock.patch.object(m5_production, "hidden_run") as run:
            result = run_motion(
                project, {"id": "skip-compose-unset"}, script,
                hidden_run=run, **kw)
        assert result == {"state": "NOT_CONFIGURED", "shots": 0}, result
        run.assert_not_called()

        # Configured motion must never render without a recorded preflight decision.
        (project / "project.yaml").write_text(
            "id: skip-compose-configured\nmotion:\n  backend: huashu-art-motion\n",
            encoding="utf-8")
        with mock.patch.object(m5_production, "hidden_run") as run:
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


def main() -> int:
    tests = (test_visual_gate_states_are_fail_closed_and_never_approve_publication,
             test_a_declared_bookend_decision_must_be_confirmed,
             test_produce_refuses_an_undecided_bookend_before_building,
             test_a_recorded_no_bookend_decision_is_honoured_not_failed,
             test_produce_consumes_a_valid_noninteractive_avatar_confirmation_receipt,
             test_produce_rejects_invalid_avatar_confirmation_receipts_before_build,
             test_confirm_avatar_generation_rejects_an_invalid_receipt_dict,
             test_stage_avatar_revalidates_a_noninteractive_receipt_before_generating,
             test_explicit_motion_none_is_persisted_and_not_overridden_by_dna,
             test_stage_motion_honors_explicit_none_and_never_autoplans_from_dna,
             test_production_intent_motion_none_disables_dna_motion,
             test_single_motion_backend_resolver_resolves_explicit_none_once,
             test_preflight_records_effective_backend_and_stage_consumes_the_record,
             test_runtime_readiness_and_preflight_share_effective_backend_before_spend,
             test_runtime_readiness_checks_the_effective_motion_backend,
             test_stage_motion_requires_a_valid_preflight_receipt,
             test_preflight_receipt_field_parity_and_backend_validation_fail_closed,
             test_explicit_motion_none_is_not_blocked_by_broken_dna,
             test_preflight_skips_huashu_probe_when_motion_is_unset,
             test_invalid_project_yaml_blocks_motion_resolution,
             test_account_dna_motion_profile_no_longer_selects_an_engine,
             test_preflight_skips_huashu_probe_for_disabled_and_non_huashu_backends,
             test_motion_backend_parsing_fails_closed_on_corrupt_files,
             test_preflight_receipt_rejects_wrong_schema_problems_and_links,
             test_preflight_disabled_decision_skips_broken_dna_load,
             test_motion_stage_without_preflight_allows_unset_but_blocks_configured,
             test_explicit_motion_backend_is_not_refused_or_overridden_by_dna,
             test_a_hand_written_engine_is_not_refused_by_account_dna,
             test_produce_video_cli_requires_strict_for_a_production_run,
             test_huashu_preflight_auto_and_review_allow_local_preview_without_grant,
             test_huashu_local_effect_policy_does_not_authorize_paid_or_publish_effects,
             test_huashu_auto_local_render_runs_repeated_shots_without_grant,
             test_huashu_valid_cached_render_is_reused_without_renderer_call,
             test_huashu_accepts_only_exact_nonfactual_editorial_transitions_without_claims,
             test_huashu_source_cta_requires_all_prior_claims_in_verified_inventory,
             test_storyboard_preserves_each_narration_pause_inside_its_own_shot,
             test_one_measured_narration_segment_can_cover_multiple_visual_shots,
             test_storyboard_rejects_bad_ids_and_time_before_writing_and_keeps_multiple_visuals,
             test_canonical_visual_clock_keeps_absolute_cues_and_full_audio_coverage,
             test_canonical_visual_clock_refuses_collapsed_slots_even_with_lead_in,
             test_proof_visual_shot_requires_an_evidence_reference,
             test_reused_asset_needs_distinct_explanatory_variations_within_a_segment,
             test_visual_qc_flags_adjacent_duplicate_assets_and_requires_visual_evidence,
             test_a_video_asset_reaches_the_storyboard_as_a_clip,
             test_a_still_asset_is_not_labelled_a_clip,
             test_runtime_release_facts_use_the_source_image_motion_grammar,
             test_explicit_user_media_is_preview_only_and_hash_bound,
             test_user_video_import_records_metadata_and_three_review_frames,
             test_unified_producer_passes_selected_media_into_m5,
             test_the_composer_key_and_the_receipt_key_agree,
             test_a_missing_asset_stops_the_build,
             test_a_non_positive_duration_stops_the_build,
             test_misaligned_lines_and_timings_stop_the_build,
             test_the_same_asset_can_support_multiple_timeline_placements,
             test_minimax_narration_requires_an_explicit_voice_and_never_uses_sapi,
             test_video_account_dna_enables_h3_bookends_with_explicit_budget_policy,
             test_motion_backend_selection_is_per_shot_and_fail_closed,
             test_m5_motion_stage_dispatches_explicit_huashu_motion_shots,
             test_huashu_motion_film_path_must_remain_project_local,
             test_h3_avatar_bookends_reuse_only_hash_bound_subscription_outputs,
             test_avatar_bookend_composition_preserves_the_main_only_render,
             test_partial_avatar_preview_keeps_only_the_successful_clip_and_main_video,
             test_existing_narration_without_a_receipt_is_refused,
             test_existing_narration_bound_to_another_script_is_refused,
             test_existing_narration_without_line_timings_is_refused,
             test_existing_narration_that_matches_is_reused_without_a_provider_call,
             test_producer_reuses_current_qc_pass_without_rebuilding,
             test_producer_blocks_stale_qc_pass_and_recovers_only_with_fresh_digest,
             test_producer_review_mode_renders_local_draft_for_review,
             test_provider_usage_counts_receipted_calls_and_keeps_quota_out_of_cash_cost,
             test_local_motion_runs_each_placement_and_accepts_cache_reuse,
             test_motion_stage_refuses_an_unmapped_plan_before_rendering,
             test_huashu_render_cache_requires_matching_inputs_and_output_hash,
             test_future_intelligence_auto_plan_uses_account_palette_and_rag_grammar,
             test_dark_whiteboard_uses_dna_surface_only_when_ink_contrast_is_low,
             test_light_code_focus_theme_is_not_rewritten_by_whiteboard_readability_rule,
             test_whiteboard_readability_only_changes_dark_low_contrast_ink_and_fails_closed,
             test_six_parameterized_huashu_templates_emit_the_declared_contract,
             test_parameterized_templates_reject_untrusted_inputs,
             test_auto_motion_and_final_storyboard_share_full_audio_slots,
             test_retained_motion_timing_cannot_trim_the_last_action,
             test_explicit_motion_plan_must_match_current_retained_slot_before_render,
             test_measured_motion_stage_preflights_every_slot_before_any_render,
             test_stale_automatic_motion_receipt_blocks_before_cached_clip_reuse,
             test_implicit_single_shot_preserves_director_focus_and_variation,
             test_existing_local_audition_requires_exact_audio_hash_and_stays_audition,
             test_subtitle_sparse_reading_holds_only_allow_current_verified_pcm_silence,
             test_motion_plan_splits_a_semantic_segment_by_visual_weights,
             test_future_intelligence_auto_plan_explains_rrf_with_rank_contributions,
             test_future_intelligence_auto_plan_does_not_compare_raw_retrieval_scores,
             test_auto_plan_pads_sub_two_second_narration_with_a_visual_hold,
             test_1024_auto_plan_requires_and_carries_real_source_stills,
             test_1024_uses_ocr_matched_screenshot_region_for_camera_motion,
             test_code_snapshot_uses_its_ocr_region_instead_of_a_generic_icon,
             test_code_snapshot_without_ocr_keeps_the_source_as_the_main_visual,
             test_code_snapshot_uses_each_ocr_camera_target_only_once,
             test_motion_plan_uses_the_code_snapshot_for_the_claimed_source_file,
             test_local_asset_ocr_boxes_are_normalized_and_clamped,
             test_source_snapshot_selects_verbatim_claim_relevant_lines,
             test_m5_auto_selects_future_profile_motion_after_measured_narration,
             test_m5_preserves_explicit_evidence_on_the_actual_storyboard,
             test_auto_profile_motion_receipt_replaces_the_still_on_the_m5_timeline,
             test_huashu_diagnostic_account_id_is_scoped_to_the_clip_adapter,
             test_source_refs_mirrored_in_yaml_and_sidecar_are_deduplicated,
             test_c_motion_preserves_only_ocr_matched_local_screenshots,
             test_avatar_generation_requires_interactive_human_consent,
             test_shot_rerender_request_has_a_distinct_production_digest,
             test_huashu_motion_auto_film_keeps_a_local_source_screenshot,
             test_huashu_motion_auto_film_uses_readable_lines_from_registered_source,
             test_huashu_code_motion_keeps_source_in_safe_frame_and_uses_account_art_direction,
             test_future_intelligence_auto_plan_derives_agent_flow_from_named_terms,
             test_future_intelligence_auto_plan_derives_protocol_flow_from_named_terms)
    for test in tests:
        if "tmp_path" in inspect.signature(test).parameters:
            with tempfile.TemporaryDirectory(prefix=f"{test.__name__}-") as tmp:
                test(Path(tmp))
        else:
            test()
        print(f"[ok] {test.__name__}")
    print(f"All {len(tests)} M5 motion-integration tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
