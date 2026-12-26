"""M5 must be able to place a video shot, and must never substitute a still or a
different voice when the declared one is unavailable.

The failure this prevents, twice over:

- M5 built its own storyboard with ``image`` and a literal ``"motion": "static"``,
  so a rendered clip in the manifest could not reach the composer at all;
- asking for a narration source the build could not reach returned a SAPI track
  that looked like a success.
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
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
                  str(assets_dir), "--diagnostic", "--mode", "REVIEW", "--json"]),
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
            assert "missing or unsafe on disk" in str(exc), exc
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
    return {"lines": _lines()}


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
        with mock.patch.object(m5_production, "hidden_run", return_value=fake) as run:
            result = m5_production.stage_motion(
                project,
                {"id": "probe", "account_slug": "x-superplay-future-intelligence",
                 "motion": {"backend": "huashu-art-motion", "shot_plan": "motion/shot-plan.json"}},
                script, require_copy_review=False,
                narration={"lines": [{"line_id": "P-01", "duration": 5.166}]})
        assert result == {"state": "OK", "backend": "huashu-motion", "shots": 1}
        command = run.call_args.args[0]
        assert command[1].endswith("huashu_motion_backend.py")
        assert command[command.index("--film") + 1] == "motion/huashu-motion/shot-01"
        assert command[command.index("--expected-duration") + 1] == "5.166"
        saved = json.loads((project / "receipts" / "motion-stage.json").read_text(encoding="utf-8"))
        assert saved["shots"][0]["backend"] == "huashu-motion"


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

        def promoted(candidate, destination, *, env, require_audio_span, measured, input_identities):
            assert require_audio_span and len(input_identities) == 4
            candidate.replace(destination)
            measured["promoted_video_sha256"] = hashlib.sha256(destination.read_bytes()).hexdigest()
            return None
        with mock.patch.object(m5_production, "hidden_run", side_effect=fake_ffmpeg), \
                mock.patch("contentops.workflow.m5_avatar_stage._portrait_media"), \
                mock.patch("assemble_easel._promote_render", side_effect=promoted):
            result = m5_production._compose_avatar_bookends(project, "demo", avatar, video)
        assert video.read_bytes() == b"combined"
        assert (final / "demo-main-only.mp4").read_bytes() == b"stale-body-from-prior-run"
        assert (project / result["main_only"].removeprefix("project://")).read_bytes() == b"main-only"
        assert result["base_sha256"] == hashlib.sha256(b"main-only").hexdigest()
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
            "text_sha256": _sha(text),
            "lines": [{"start": 0.0, "duration": 0.5}],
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
            report = {
                "overall": "PASS",
                "graded_target": "project://final/demo-project.mp4",
                "graded_video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
            }
            (target / "receipts").mkdir(exist_ok=True)
            (target / "receipts" / "qc-report-demo-project.json").write_text(
                json.dumps(report), encoding="utf-8")
            contact_sheet = target / "receipts" / "visual-contact-sheet.png"
            contact_sheet.write_bytes(b"contact sheet fixture")
            (target / "receipts" / "visual-gate.json").write_text(json.dumps({
                "state": "PASS", "video_sha256": produce_video._hash_file(
                    target / "final" / "demo-project.mp4"),
                "contact_sheet": "project://receipts/visual-contact-sheet.png",
            }), encoding="utf-8")
            story = target / "script/storyboard.json"
            story.write_text('{"shots":[]}', encoding="utf-8")
            identity = {"schema": "contentops.video-final-identity/v1", "compose_attempt": "a"*32,
                        "storyboard_sha256": hashlib.sha256(story.read_bytes()).hexdigest(),
                        "base_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                        "avatar_state": "NOT_REQUESTED", "target": f"project://final/{target.name}.mp4",
                        "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest()}
            from test_video_platforms import _quality_receipt_fixture
            quality = _quality_receipt_fixture(target, video)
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
            report = target / "receipts" / f"qc-report-{target.name}.json"
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text(json.dumps({
                "graded_target": f"project://final/{target.name}.mp4",
                "graded_video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                "overall": "PASS"}), encoding="utf-8")
            story = target / "script/storyboard.json"
            story.write_text('{"shots":[]}', encoding="utf-8")
            identity = {"schema": "contentops.video-final-identity/v1", "compose_attempt": "a"*32,
                        "storyboard_sha256": hashlib.sha256(story.read_bytes()).hexdigest(),
                        "base_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                        "avatar_state": "NOT_REQUESTED", "target": f"project://final/{target.name}.mp4",
                        "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest()}
            from test_video_platforms import _quality_receipt_fixture
            quality = _quality_receipt_fixture(target, video)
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
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        plan = {"shots": [
            {"id": "line-1", "asset_id": "motion-A1", "spec": "motion/one.json"},
            {"id": "line-2", "asset_id": "motion-A2", "spec": "motion/two.json"},
        ]}
        plan_path = project / "motion" / "plan.json"
        plan_path.parent.mkdir()
        plan_path.write_text(json.dumps(plan), encoding="utf-8")
        script_path = project / "script" / "script.json"
        script_path.parent.mkdir()
        original_script = {"lines": [{"id": "line-1", "asset_id": "A1"},
                                      {"id": "line-2", "asset_id": "A2"}]}
        script_path.write_text(json.dumps(original_script), encoding="utf-8")
        commands = []
        old_run = m5_production.hidden_run

        def fake_run(command, **_options):
            commands.append(command)
            payload = {"execution": {"state": "EXECUTED" if len(commands) == 1 else "REUSED",
                                     "reused": len(commands) > 1,
                                     "adapter_receipt": {"asset_id": "ok"}},
                       "receipt": "receipts/executions/test.json"}
            return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

        m5_production.hidden_run = fake_run
        try:
            result = m5_production.stage_motion(
                project, {"motion": {"backend": "huashu-art-motion",
                                     "shot_plan": "motion/plan.json"}},
                {"lines": [{"id": "line-1", "asset_id": "A1"},
                           {"id": "line-2", "asset_id": "A2"}]},
                require_copy_review=False, rerender_shots=("line-1",))
            assert result == {"state": "OK", "backend": "huashu-art-motion", "shots": 2}
            assert len(commands) == 2
            assert all("--mode" in command and command[command.index("--mode") + 1] == "AUTO"
                       for command in commands)
            assert "--force-render" in commands[0]
            assert "--force-render" not in commands[1]
            receipt = json.loads((project / "receipts" / "motion-stage.json").read_text())
            assert [row["placement_id"] for row in receipt["shots"]] == ["line-1", "line-2"]
            assert [row["execution_state"] for row in receipt["shots"]] == [
                "EXECUTED", "REUSED"]
            assert [row["reused_render"] for row in receipt["shots"]] == [False, True]
            assert receipt["forced_rerender_placements"] == ["line-1"]
            assert json.loads(script_path.read_text()) == original_script
            assert [command[command.index("--asset-id") + 1] for command in commands] == [
                "motion-A1", "motion-A2"]
        finally:
            m5_production.hidden_run = old_run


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
        try:
            m5_production.stage_motion(
                project, {"motion": {"backend": "huashu-art-motion",
                                     "shot_plan": "plan.json"}},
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
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "混合检索并行找词项和语义候选。"}]},
            narration={"lines": [{"start": 0.0, "duration": 4.5}]},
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
        assert result["plan"]["compiler"] == "contentops.motion_planner/v7"
        assert result["plan"]["compiler_sha256"] == motion_planner._file_sha(
            Path(motion_planner.__file__).resolve())
        assert max(cue["at"] for cue in spec["cues"]) < spec["duration"]

        revised = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "混合检索并行找词项和语义候选，再进行重排。"}]},
            narration={"lines": [{"start": 0.0, "duration": 4.5}]},
            source_assets={},
        )
        assert revised["path"] != result["path"]
        assert revised["path"].is_file() and result["path"].is_file()
        assert len(list((project / "motion" / "auto").glob("shot-plan-*.json"))) == 2

        refreshed_dna = json.loads(json.dumps(dna))
        refreshed_dna["brand"]["palette"]["accent"] = "#FF5A36"
        refreshed = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=refreshed_dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "混合检索并行找词项和语义候选，再进行重排。"}]},
            narration={"lines": [{"start": 0.0, "duration": 4.5}]},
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
            result = motion_planner.build_auto_plan(
                project=project, account_id=account_id, account_dna=dna,
                script={"lines": [{"id": "P-01", "asset_id": "source-01",
                                   "narration": "系统经过三步完成状态迁移。",
                                   "editorial_only": True,
                                   "animation_type": "state_transition",
                                   "animation": {"states": ["候选", "校验", "完成"],
                                                 "transition": "通过校验",
                                                 "success": "完成", "failure": "拒绝"}}]},
                narration={"lines": [{"start": 0.0, "duration": 5.0}]},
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
            refreshed = motion_planner.build_auto_plan(
                project=project, account_id=account_id, account_dna=refreshed_dna,
                script={"lines": [{"id": "P-01", "asset_id": "source-01",
                                   "narration": "系统经过三步完成状态迁移。",
                                   "editorial_only": True,
                                   "animation_type": "state_transition",
                                   "animation": {"states": ["候选", "校验", "完成"],
                                                 "transition": "通过校验",
                                                 "success": "完成", "failure": "拒绝"}}]},
                narration={"lines": [{"start": 0.0, "duration": 5.0}]},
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
        result = motion_planner.build_auto_plan(
            project=project, account_id=account_id, account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "narration": "检查这段源码。", "visual_focus": "关键校验",
                               "editorial_only": True,
                               "animation_type": "code_focus",
                               "animation": {"focus_rect": [0.1, 0.2, 0.6, 0.1]}}]},
            narration={"lines": [{"start": 0.0, "duration": 5.0}]},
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
            result = motion_planner.build_auto_plan(
                project=project, account_id="x-superplay-future-intelligence",
                account_dna=dna, script={"lines": [line]},
                narration={"lines": [{"start": 0.0, "duration": 5.0}]},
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
        result = motion_planner.build_auto_plan(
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
            narration={"lines": [{"line_id": "SEG-01", "start": 0.0, "duration": 8.0}]},
            source_assets={},
        )
        shots = result["plan"]["shots"]
        assert [shot["placement_id"] for shot in shots] == ["SEG-01-a", "SEG-01-b"]
        assert all(shot["segment_id"] == "SEG-01" for shot in shots)
        assert [shot["duration_s"] for shot in shots] == [4.0, 4.0]
        assert [json.loads((project / shot["spec"]).read_text(encoding="utf-8"))["duration"]
                for shot in shots] == [4.0, 4.0]


def test_ab_roll_auto_motion_skips_real_source_without_expanding_other_windows():
    with tempfile.TemporaryDirectory() as temp:
        project=Path(temp)
        dna=json.loads((ROOT/"config/accounts/x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        rows=[{"shot_id":"A","segment_id":"SEG","asset_id":"original","visual_role":"explain",
               "roll":"A_ROLL","motion_mode":"SOURCE","visual_focus":"Main original","duration_weight":1},
              {"shot_id":"B","segment_id":"SEG","asset_id":"sketch","visual_role":"explain",
               "roll":"B_ROLL","motion_mode":"ANIMATE","visual_focus":"混合检索候选与RRF融合","duration_weight":2},
              {"shot_id":"C","segment_id":"SEG","asset_id":"original","visual_role":"explain",
               "roll":"A_ROLL","motion_mode":"SOURCE","visual_focus":"Return to original","duration_weight":1}]
        result=motion_planner.build_auto_plan(project=project,account_id="x-superplay-future-intelligence",
                account_dna=dna,script={"lines":[{"id":"SEG","asset_id":"original",
                    "narration":"混合检索候选与RRF融合"}],"visual_shots":rows},
                narration={"lines":[{"line_id":"SEG","start":0.0,"duration":8.0}]},source_assets={})
        shots=result["plan"]["shots"]
        assert [row["placement_id"] for row in shots]==["B"]
        assert shots[0]["duration_s"]==4.0


def test_huashu_motion_auto_film_keeps_a_local_source_screenshot():
    import huashu_motion_backend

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
        runtime = ROOT / ".runtime" / "huashu-motion"
        with mock.patch.object(huashu_motion_backend, "resolve_runtime", return_value=runtime):
            film_rel = huashu_motion_backend.author_auto_film(project, shot, line, dna, 3.0)
        film = project / film_rel
        assert (film / "assets" / "source.png").read_bytes() == source.read_bytes()
        assert "assets/source.png" in (film / "index.html").read_text(encoding="utf-8")
        assert (film / "vendor" / "gsap.min.js").is_file()


def test_huashu_motion_auto_film_uses_readable_lines_from_registered_source():
    import huashu_motion_backend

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
        runtime = ROOT / ".runtime" / "huashu-motion"
        with mock.patch.object(huashu_motion_backend, "resolve_runtime", return_value=runtime):
            film_rel = huashu_motion_backend.author_auto_film(project, shot, line, dna, 3.0)
        html_path = project / film_rel / "index.html"
        html_text = html_path.read_text(encoding="utf-8")
        assert "bm25 = self.bm25_index.score(query)" in html_text
        assert "reciprocal_rank_fusion(bm25, dense)" in html_text
        assert "bm25 = self.bm25_index.score(query)" in html_text
        assert "RANKING SCHEMATIC · NO MEASURED SCORES" in html_text
        assert "核心步骤" not in html_text
        assert "background-size:72px 72px" not in html_text
        assert "background-color:#F9FBFA" in html_text
        assert "font-size:42px" in html_text


def test_huashu_code_motion_keeps_source_in_safe_frame_and_uses_account_art_direction():
    import huashu_motion_backend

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
        runtime = ROOT / ".runtime" / "huashu-motion"
        with mock.patch.object(huashu_motion_backend, "resolve_runtime", return_value=runtime):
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
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "RRF 按各结果列表名次累加倒数分。"}]},
            narration={"lines": [{"start": 0.0, "duration": 4.5}]},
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
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "Agent 工具调用后，结果写入状态并支持任务恢复。"}]},
            narration={"lines": [{"start": 0.0, "duration": 5.0}]},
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
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "MCP 协议中客户端向服务端发起工具调用，再接收结果。"}]},
            narration={"lines": [{"start": 0.0, "duration": 5.0}]},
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


def test_auto_plan_attention_names_only_concepts_in_the_current_explanation():
    # A real compiler execution, no renderer, speech or provider. Prior to
    # this regression the model whiteboard drew LoRA/quantization for attention.
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        dna = json.loads((ROOT / "config/accounts/x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        line = "Transformer 的 Self-Attention 用 Query 和 Key 做点积，缩放后 Softmax。"
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence", account_dna=dna,
            script={"lines":[{"id":"P-01","asset_id":"source-01","narration":line}]},
            narration={"lines":[{"start":0.0,"duration":5.0}]},source_assets={})
        shot = result["plan"]["shots"][0]
        spec = json.loads((project/shot["spec"]).read_text(encoding="utf-8"))
        assert shot["semantic_class"] == "attention"
        assert spec["grammar"] == "t1_3b1b"
        labels = [cue.get("text") for cue in spec["cues"] if cue["kind"]=="equation"]
        assert labels == ["Query","Key","点积","缩放","Softmax"], labels
        assert all("→" not in value and "LoRA" not in value and "量化" not in value for value in labels)
        assert "Value" not in labels  # it was not named in this line
        assert max(cue["at"] for cue in spec["cues"]) < spec["duration"]


def test_generic_model_grammar_does_not_invent_quantization_or_adapters():
    for line, expected, forbidden in (
        ("LoRA 通过低秩适配器微调模型。", {"LoRA","低秩","微调","模型"}, {"量化","显存","预训练"}),
        ("Transformer 推理处理 token 的表示。", {"Transformer","推理","Token"}, {"LoRA","低秩","量化","预训练"}),
        ("QLoRA 采用 4-bit 量化。", {"QLoRA","量化"}, {"预训练","显存"}),
    ):
        assert motion_planner._topic_kind(line)=="model"
        labels={label for label,_ in motion_planner._labelled_steps("model",line)}
        assert expected <= labels and not forbidden & labels, (line,labels)
    assert motion_planner._topic_kind("RAG 查询检索向量")== "retrieval"
    assert motion_planner._topic_kind("Self-Attention computes Softmax") == "attention"
    assert "LoRA" not in {label for label,_ in motion_planner._labelled_steps(
        "model","低秩矩阵分解的模型参数。")}
    try:
        motion_planner._labelled_steps("attention","注意力 Query Key Value 点积 缩放 Softmax 加权求和")
    except motion_planner.MotionPlanError as exc:
        assert "TOO_DENSE" in str(exc)
    else:
        raise AssertionError("the automatic planner must not silently drop a named operation")


def test_auto_plan_pads_sub_two_second_narration_with_a_visual_hold():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "narration": "RAG 短句。"}]},
            narration={"lines": [{"start": 0.0, "duration": 1.83}]},
            source_assets={},
        )
        shot = result["plan"]["shots"][0]
        spec = json.loads((project / shot["spec"]).read_text(encoding="utf-8"))
        assert shot["duration_s"] == 1.83
        assert spec["duration"] == 2.0
        assert spec["contentops_timing"] == {
            "narration_duration_s": 1.83, "visual_hold_padding_s": 0.17}


def test_future_intelligence_auto_plan_does_not_compare_raw_retrieval_scores():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        dna = json.loads((ROOT / "config" / "accounts" /
                          "x-superplay-future-intelligence.json").read_text(encoding="utf-8"))
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence",
            account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "claim": "C-01",
                               "narration": "融合排名，避免直接比较不同原始分数。"}]},
            narration={"lines": [{"start": 0.0, "duration": 4.5}]},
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
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-1024", account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": source_id,
                               "narration": "这段代码调用 MCP 工具接口。"}]},
            narration={"lines": [{"start": 0.0, "duration": 3.0}]},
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
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-1024", account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "evidence-01",
                               "narration": "MCP 工具调用完成后返回真实结果。"}]},
            narration={"lines": [{"start": 0.0, "duration": 3.5}]},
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
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence", account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "visual_role": "proof",
                               "narration": "Configuration settings for"}]},
            narration={"lines": [{"start": 0.0, "duration": 3.0}]},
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
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence", account_dna=dna,
            script={"lines": [{"id": "P-01", "asset_id": "source-01",
                               "visual_role": "proof",
                               "narration": "A line with no source OCR match"}]},
            narration={"lines": [{"start": 0.0, "duration": 3.0}]},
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
        result = motion_planner.build_auto_plan(
            project=project, account_id="x-superplay-future-intelligence", account_dna=dna,
            script={"lines": lines},
            narration={"lines": [{"start": i * 3.0, "duration": 2.8}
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

        m5_production.hidden_run = fake_run
        try:
            result = m5_production.stage_motion(
                project,
                {"account_slug": "x-superplay-future-intelligence"},
                {"lines": [{"id": "P-01", "asset_id": "source-01", "claim": "C-01",
                            "narration": "混合检索并行找词项和语义候选。"}]},
                require_copy_review=False,
                narration={"lines": [{"start": 0.0, "duration": 4.5}]},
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

        # A stale successful receipt is ignored in an automatic account profile,
        # and a specifically requested backend fails closed on the same mismatch.
        changed_script = json.loads(json.dumps(script))
        changed_script["lines"][0]["narration"] = "重排候选并输出结果。"
        script_path.write_text(json.dumps(changed_script, ensure_ascii=False), encoding="utf-8")
        fallback = m5_production.stage_storyboard(
            project, {"target": {"resolution": "1080x1920"}}, changed_script,
            narration, {}, assets)
        fallback_shot = fallback["storyboard"]["shots"][0]
        assert "video" not in fallback_shot
        assert fallback_shot["image"] == source.relative_to(ROOT).as_posix()
        try:
            m5_production.stage_storyboard(
                project, {"motion": {"backend": "huashu-art-motion"}},
                changed_script, narration, {}, assets)
        except m5_production.M5Blocked as exc:
            assert "does not match" in str(exc)
        else:
            raise AssertionError("an explicit backend must reject a stale motion receipt")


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
            f"id: {project.name}\n"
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
            f"id: {project.name}\n"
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
        (project / "project.yaml").write_text(
            "id: dna-motion\n"
            "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        with mock.patch.object(gates, "_motion_runtime_present", return_value=False), \
                mock.patch.object(gates, "_env_has", return_value=True):
            readiness = gates.runtime_readiness(project, intent, ROOT)
        assert not readiness["ok"], readiness
        assert any("Huashu motion runtime" in problem
                   for problem in readiness["problems"]), readiness
        # An explicit motion:none is authoritative and needs no motion runtime.
        (project / "project.yaml").write_text(
            "id: dna-motion\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: none\n", encoding="utf-8")
        with mock.patch.object(gates, "_motion_runtime_present", return_value=False), \
                mock.patch.object(gates, "_env_has", return_value=True):
            readiness = gates.runtime_readiness(project, intent, ROOT)
        assert not readiness["ok"] and any("ONLINE_ASR_BLOCKED" in problem
                                           for problem in readiness["problems"]), readiness
        assert not any("Huashu" in problem for problem in readiness["problems"])


def test_an_ad_hoc_motion_backend_that_disagrees_with_dna_is_refused():
    import production_gates as gates
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("id: motion-conflict\n", encoding="utf-8")
        intent = {"account_slug": "x-superplay-future-intelligence",
                  "motion_backend": "huashu-motion"}
        try:
            gates.apply_project_config(project, intent)
        except gates.GateError as exc:
            assert exc.code == "MOTION_DNA_CONFLICT", exc.code
        else:
            raise AssertionError("account DNA must own the motion backend")


def test_a_hand_written_huashu_backend_must_match_dna():
    import production_gates as gates
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "id: dna-swap\n"
            "account_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: huashu-motion\n", encoding="utf-8")
        intent = {"account_slug": "x-superplay-future-intelligence",
                  "motion_backend": "huashu-motion"}
        result = gates._dna_has(project, intent, ROOT)
        assert not result["ok"], result
        assert any("does not match account DNA" in problem
                   for problem in result["problems"]), result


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


def test_direct_diagnostic_rejects_paid_provider_before_produce():
    with mock.patch.object(produce_video, "produce") as run:
        assert produce_video.main(["--project", "no-project-created", "--mode", "REVIEW",
                                   "--diagnostic", "--narration-provider", "minimax",
                                   "--avatar-provider", "minimax-h3"]) == 4
        run.assert_not_called()


def test_direct_diagnostic_preserves_prior_formal_receipt():
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
        project = Path(tmp)
        receipt = project / "receipts" / produce_video.RECEIPT
        receipt.parent.mkdir(parents=True)
        original = b'{"mode":"STRICT","state":"QC_PASSED"}'
        receipt.write_bytes(original)
        with mock.patch.object(produce_video.m5_production, "build") as run:
            assert produce_video.main(["--project", str(project), "--mode", "REVIEW", "--diagnostic"]) == 4
            run.assert_not_called()
        assert receipt.read_bytes() == original


def _hyperframes_local_project(project: Path, target: str, clip: Path,
                                *, duration: float = 2.0):
    """Isolated declared local export. Test input is not a published work."""
    from contentops.media import hyperframes_import as hf
    import shutil
    from PIL import Image
    account = "x-superplay-future-intelligence"
    relative = lambda path: path.relative_to(ROOT).as_posix()
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    def write(name, data):
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path
    project.mkdir(parents=True, exist_ok=True)
    config = {"id": project.name, "account_slug": account,
              "target": {"resolution": target},
              "motion": {"backend": "hyperframes", "shot_plan": "motion/shot-plan.json"}}
    proof = project / "sources" / "calculation.md"
    proof.parent.mkdir(parents=True, exist_ok=True)
    proof.write_text("For q=(1,2) and three stated keys, dot products are 1, 2, 3.",
                     encoding="utf-8")
    write("sources/source-refs.json", {"schema": "contentops.m5-source-refs/v1", "refs": [
        {"id": "E1", "type": "local_experiment", "path": relative(proof),
         "title": "Independent toy calculation", "permission": "CREATED_BY_OWNER", "sha256": sha(proof)}]})
    write("script/claims.json", {"schema": "contentops.claim-ledger/v1", "claims": [
        {"id": "C1", "text": "Toy dot products", "artifacts": ["E1"],
         "quotes": ["dot products are 1, 2, 3"]}]})
    still = project / "assets" / "source.png"
    still.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (16, 16), (20, 45, 65)).save(still)
    write("sources/assets.json", {"schema": "contentops.m5-source-assets/v1", "assets": [
        {"id": "A1", "type": "DIAGRAM", "repo_path": relative(still),
         "permission": "CREATED_BY_OWNER", "sha256": sha(still), "evidence_capable": False}]})
    script = {"schema": m5_production.SCRIPT_SCHEMA,
              "lines": [{"id": "P1", "asset_id": "A1", "claim": "C1",
                         "narration": "点积计算得到一、二、三。", "caption": "点积"}],
              "visual_shots": [{"shot_id": "S1", "segment_id": "P1",
                                "asset_id": "A1", "visual_role": "explain",
                                "evidence_ref": "C1", "duration_weight": 1}]}
    write("script/script.json", script)
    write("motion/shot-plan.json", {"shots": [
        {"placement_id": "S1", "asset_id": "HF-S1", "source_asset_id": "A1",
         "backend": "hyperframes", "spec": "motion/shot.json", "duration_s": duration}]})
    write("project.yaml", config)
    composition = project / "motion" / "composition"
    composition.mkdir(parents=True)
    (composition / "index.html").write_text("<html>fixture not executed</html>", encoding="utf-8")
    for name in ("hyperframes.json", "package-lock.json"):
        (composition / name).write_text("{}", encoding="utf-8")
    output = project / "motion" / "exports" / "clip.mp4"
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(clip, output)
    files = [{"path": part.relative_to(project).as_posix(), "sha256": sha(part),
              "origin": "SELF_AUTHORED", "license": "SELF_AUTHORED"}
             for part in sorted(composition.rglob("*")) if part.is_file()]
    raw = {"schema": hf.SCHEMA, "backend": "hyperframes", "runtime_version": hf.VERSION,
           "project_id": project.name, "account_slug": account, "target": target,
           "placement_id": "S1", "asset_id": "HF-S1", "source_asset_id": "A1",
           "claim_id": "C1", "source_sha256": {"E1": sha(proof)},
           "purpose": "visual_support", "rights": "SELF_AUTHORED_COMPOSITION",
           "composition_files": files, "export": {"path": output.relative_to(project).as_posix(),
                                                    "sha256": sha(output)}, "duration_s": duration}
    raw["context_sha256"] = hf._canonical_sha(hf._context(
        project, ROOT, raw, "S1", "HF-S1", account, bind=False))
    spec = write("motion/shot.json", raw)
    return config, script, spec, output


def test_hyperframes_native_import_reaches_m5_storyboard_and_rejects_stale_inputs():
    """True silent diagnostic media; neither real platform nor human approval."""
    import shutil
    from process_utils import hidden_run
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("[skip] ffmpeg/ffprobe unavailable")
        return

    def refuses(call, substring):
        try:
            call()
        except (ValueError, RuntimeError) as exc:
            assert substring in str(exc), exc
        else:
            raise AssertionError(f"expected refusal {substring}")

    local = ROOT / "projects" / "_local"
    local.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=local) as folder:
        root = Path(folder)
        for target in ("1920x1080", "1080x1920"):
            video = root / (target + ".mp4")
            cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                   "testsrc2=size=" + target + ":rate=30:duration=2", "-an",
                   "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p", "-y", str(video)]
            proc = hidden_run(cmd, timeout=60)
            assert proc.returncode == 0 and video.is_file(), proc.stderr
            project = root / target
            config, script, spec, output = _hyperframes_local_project(project, target, video)
            narration = {"lines": [{"line_id": "P1", "start": 0, "duration": 2.0}],
                         "duration_s": 2.0, "voice_provider": "unrun-test-timing"}
            state = m5_production.stage_motion(project, config, script, require_copy_review=True,
                                                narration=narration)
            assert state == {"state": "OK", "backend": "hyperframes", "shots": 1}, state
            assets = m5_production.stage_assets(project)
            assert assets["HF-S1"]["generated"] and not assets["HF-S1"]["evidence_capable"]
            board = m5_production.stage_storyboard(project, config, script, narration, {}, assets)
            assert board["storyboard"]["size"] == target
            assert board["storyboard"]["shots"][0]["video"] == output.relative_to(ROOT).as_posix()
            assert board["storyboard"]["generated_visuals"]["asset_ids"] == ["HF-S1"]
            receipt = project / "receipts" / "hyperframes-S1.json"
            saved = receipt.read_bytes()
            old_source = (project / "sources/assets.json").read_bytes()
            old_board = board["path"].read_bytes()
            assert not json.loads(saved)["production_ready"]
            assert not json.loads(saved)["runtime_render_verified"]
            from contentops.workflow.m5_review_stage import delivery_context
            context = delivery_context(project, ROOT)
            assert context and context["source_authority"]["hyperframes_imports"]
            html = project / "motion/composition/index.html"
            old_html = html.read_bytes()
            html.write_bytes(old_html + b" changed")
            assert delivery_context(project, ROOT) is None, "stale composition must revoke handoff context"
            html.write_bytes(old_html)
            assert delivery_context(project, ROOT) == context
            long = {**narration, "lines": [{**narration["lines"][0], "duration": 3.0}],
                    "duration_s": 3.0}
            refuses(lambda: m5_production.stage_storyboard(project, config, script, long, {}, assets),
                    "duration no longer matches")
            original = spec.read_bytes()
            raw = json.loads(original)
            raw["target"] = "1080x1920" if target == "1920x1080" else "1920x1080"
            spec.write_text(json.dumps(raw), encoding="utf-8")
            refuses(lambda: m5_production.stage_motion(project, config, script, require_copy_review=True,
                                                        narration=narration), "NATIVE_TARGET_MISMATCH")
            spec.write_bytes(original)
            proof = project / "sources/calculation.md"
            evidence = proof.read_bytes()
            proof.write_bytes(evidence + b" changed")
            refuses(lambda: m5_production.stage_storyboard(project, config, script, narration, {}, assets),
                    "stale")
            proof.write_bytes(evidence)
            export = output.read_bytes()
            output.write_bytes(export + b"changed")
            refuses(lambda: m5_production.stage_motion(project, config, script, require_copy_review=True,
                                                        narration=narration), "INPUT_HASH_MISMATCH")
            output.write_bytes(export)
            assert receipt.read_bytes() == saved
            assert (project / "sources/assets.json").read_bytes() == old_source
            assert board["path"].read_bytes() == old_board
        assert animation_backend.preflight("hyperframes", {})["code"] == "LOCAL_EXPORT_REQUIRED"
        cap = animation_backend.capability_matrix(ROOT)["backends"]["hyperframes"]
        assert cap["export_mode"] == "LOCAL_EXPORT_IMPORT_ONLY" and not cap["render_verified"]



def test_motion_stage_batches_manifest_writes_and_shared_digests():
    from contentops.media import probe as probe_module
    from contentops.workflow import m5_motion_stage as motion_stage

    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        for folder in ("script", "sources", "motion", "receipts"):
            (project / folder).mkdir(parents=True, exist_ok=True)
        script = {"lines": [
            {"id": "P-01", "asset_id": "SRC-01", "claim": "C-01", "narration": "一"},
            {"id": "P-02", "asset_id": "SRC-01", "claim": "C-01", "narration": "二"},
            {"id": "P-03", "asset_id": "SRC-01", "claim": "C-01", "narration": "三"},
        ]}
        (project / "script" / "script.json").write_text(
            json.dumps(script, ensure_ascii=False), encoding="utf-8")
        (project / "script" / "claims.json").write_text(
            json.dumps({"claims": [{"id": "C-01", "artifacts": ["E-01"]}]}), encoding="utf-8")
        (project / "sources" / "source-refs.json").write_text(
            json.dumps({"refs": [{"id": "E-01", "path": "README.md"}]}), encoding="utf-8")
        (project / "sources" / "assets.json").write_text(
            json.dumps({"schema": "contentops.m5-source-assets/v1", "assets": []}), encoding="utf-8")
        (project / "script" / "assets.json").write_text(
            json.dumps({"schema": "contentops.m5-script-assets/v1", "assets": {}}), encoding="utf-8")
        shots = [{"placement_id": f"P-0{index}",
                  "asset_id": f"huashu-P-0{index}",
                  "spec": f"motion/shot-{index}.json",
                  "backend": "huashu-art-motion",
                  "duration_s": 3.0} for index in range(1, 4)]
        (project / "motion" / "plan.json").write_text(
            json.dumps({"shots": shots}), encoding="utf-8")

        commands = []

        def fake_run(command, **_options):
            commands.append(list(command))
            asset_id = command[command.index("--asset-id") + 1]
            digest = hashlib.sha256(asset_id.encode("utf-8")).hexdigest()
            repo_path = f"projects/{project.name}/assets/generated/huashu/{asset_id}.mp4"
            logical = f"project://assets/generated/huashu/{asset_id}.mp4"
            entry = {
                "asset_id": asset_id,
                "source": {"id": asset_id, "type": "GENERATED_VIDEO",
                           "repo_path": repo_path, "sha256": digest,
                           "permission": "CREATED_BY_OWNER",
                           "usage_scope": "VISUAL_SUPPORT only",
                           "origin": "huashu-art-motion local code render",
                           "generated": True, "evidence_capable": False,
                           "evidence_use": "VISUAL_SUPPORT",
                           "receipt_ref": f"project://receipts/huashu-{asset_id}.json"},
                "script": {"path": logical, "sha256": digest,
                           "evidence_use": "VISUAL_SUPPORT", "generated": True},
            }
            payload = {"execution": {"state": "EXECUTED", "reused": False,
                                     "adapter_receipt": {"asset_id": asset_id},
                                     "asset_manifests": entry},
                       "receipt": f"project://receipts/huashu-{asset_id}.json"}
            return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

        digest_calls = {}
        original_sha = probe_module.HashCache.sha256_file

        def spy_sha(self, file_path):
            name = Path(file_path).name
            digest_calls[name] = digest_calls.get(name, 0) + 1
            return original_sha(self, file_path)

        written = []
        original_atomic = motion_stage._atomic_write_json

        def spy_atomic(file_path, payload):
            written.append(Path(file_path).relative_to(project).as_posix())
            original_atomic(file_path, payload)

        with mock.patch.object(probe_module.HashCache, "sha256_file", spy_sha), \
                mock.patch.object(motion_stage, "_atomic_write_json", spy_atomic), \
                mock.patch.object(m5_production, "hidden_run", side_effect=fake_run):
            result = m5_production.stage_motion(
                project,
                {"id": project.name, "account_slug": "x-superplay-future-intelligence",
                 "motion": {"backend": "huashu-art-motion", "shot_plan": "motion/plan.json"}},
                script, require_copy_review=False,
            )
        assert result == {"state": "OK", "backend": "huashu-art-motion", "shots": 3}
        assert digest_calls.get("claims.json") == 1, digest_calls
        assert digest_calls.get("source-refs.json") == 1, digest_calls
        assert digest_calls.get("script.json") == 1, digest_calls
        expected_claims = hashlib.sha256(
            (project / "script" / "claims.json").read_bytes()).hexdigest()
        expected_refs = hashlib.sha256(
            (project / "sources" / "source-refs.json").read_bytes()).hexdigest()
        expected_script = hashlib.sha256(
            (project / "script" / "script.json").read_bytes()).hexdigest()
        assert len(commands) == 3
        for command in commands:
            assert "--defer-manifests" in command
            assert command[command.index("--claims-sha256") + 1] == expected_claims
            assert command[command.index("--source-refs-sha256") + 1] == expected_refs
            assert command[command.index("--script-sha256") + 1] == expected_script
        assert written == ["sources/assets.json", "script/assets.json"], written
        sources = json.loads((project / "sources" / "assets.json").read_text(encoding="utf-8"))
        assert [row["id"] for row in sources["assets"]] == [
            "huashu-P-01", "huashu-P-02", "huashu-P-03"]
        script_assets = json.loads(
            (project / "script" / "assets.json").read_text(encoding="utf-8"))
        assert sorted(script_assets["assets"]) == [
            "huashu-P-01", "huashu-P-02", "huashu-P-03"]


def test_huashu_motion_backend_defers_manifests_and_reuses_shared_digests():
    import huashu_motion_backend
    from contentops.workflow import m5_motion_stage as motion_stage

    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        for folder in ("script", "sources", "motion", "receipts"):
            (project / folder).mkdir(parents=True, exist_ok=True)
        script = {"lines": [
            {"id": "P-01", "asset_id": "SRC-01", "claim": "C-01", "narration": "一"},
        ]}
        (project / "script" / "script.json").write_text(
            json.dumps(script, ensure_ascii=False), encoding="utf-8")
        (project / "script" / "claims.json").write_text(
            json.dumps({"claims": [{"id": "C-01", "artifacts": ["E-01"]}]}), encoding="utf-8")
        (project / "sources" / "source-refs.json").write_text(
            json.dumps({"refs": [{"id": "E-01", "path": "README.md"}]}), encoding="utf-8")
        (project / "sources" / "assets.json").write_text(
            json.dumps({"schema": "contentops.m5-source-assets/v1", "assets": []}), encoding="utf-8")
        (project / "script" / "assets.json").write_text(
            json.dumps({"schema": "contentops.m5-script-assets/v1", "assets": {}}), encoding="utf-8")
        (project / "motion" / "plan.json").write_text(
            json.dumps({"shots": [{
                "placement_id": "P-01", "asset_id": "hm-P-01",
                "spec": "motion/film-1", "backend": "huashu-motion", "duration_s": 3.0,
            }]}), encoding="utf-8")

        commands = []

        def fake_run(command, **_options):
            commands.append(list(command))
            digest = hashlib.sha256(b"hm-P-01").hexdigest()
            repo_path = f"projects/{project.name}/assets/generated/huashu-motion/hm-P-01.mp4"
            entry = {
                "asset_id": "hm-P-01",
                "source": {"id": "hm-P-01", "type": "GENERATED_VIDEO",
                           "repo_path": repo_path, "sha256": digest,
                           "permission": "CREATED_BY_OWNER",
                           "usage_scope": "VISUAL_SUPPORT only",
                           "origin": "huashu-motion local code render"},
                "script": {"path": "project://assets/generated/huashu-motion/hm-P-01.mp4",
                           "sha256": digest, "evidence_use": "VISUAL_SUPPORT",
                           "generated": True},
            }
            payload = {"execution": {"state": "EXECUTED", "reused": False,
                                     "adapter_receipt": {"asset_id": "hm-P-01"},
                                     "asset_manifests": entry},
                       "receipt": "project://receipts/huashu-motion-hm-P-01.json"}
            return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

        written = []
        original_atomic = motion_stage._atomic_write_json

        def spy_atomic(file_path, payload):
            written.append(Path(file_path).relative_to(project).as_posix())
            original_atomic(file_path, payload)

        with mock.patch.object(motion_stage, "_atomic_write_json", spy_atomic), \
                mock.patch.object(m5_production, "hidden_run", side_effect=fake_run):
            result = m5_production.stage_motion(
                project,
                {"id": project.name, "account_slug": "x-superplay-future-intelligence",
                 "motion": {"backend": "huashu-motion", "shot_plan": "motion/plan.json"}},
                script, require_copy_review=False,
            )
        assert result == {"state": "OK", "backend": "huashu-motion", "shots": 1}
        assert len(commands) == 1
        command = commands[0]
        assert "--defer-manifests" in command
        assert command[command.index("--claims-sha256") + 1] == hashlib.sha256(
            (project / "script" / "claims.json").read_bytes()).hexdigest()
        assert command[command.index("--source-refs-sha256") + 1] == hashlib.sha256(
            (project / "sources" / "source-refs.json").read_bytes()).hexdigest()
        assert command[command.index("--script-sha256") + 1] == hashlib.sha256(
            (project / "script" / "script.json").read_bytes()).hexdigest()
        assert written == ["sources/assets.json", "script/assets.json"], written
        assert huashu_motion_backend._validated_digest({"script": "A" * 64}, "script") == "a" * 64
        try:
            huashu_motion_backend._validated_digest({"script": "bad"}, "script")
            raise AssertionError("expected invalid shared digest error")
        except huashu_motion_backend.BackendError:
            pass


def test_huashu_technical_check_uses_one_ffmpeg_pass_and_probe_media():
    from contentops.media.probe import MediaFacts

    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        clip = Path(temp) / "clip.mp4"
        clip.write_bytes(b"fake motion clip bytes")
        vertical_facts = MediaFacts(
            streams=[{"codec_type": "video", "codec_name": "h264", "width": 1080,
                      "height": 1920, "pix_fmt": "yuv420p",
                      "avg_frame_rate": "30/1", "r_frame_rate": "30/1"}],
            format={"duration": "3.000000"})

        def showinfo(count=90):
            return "\n".join(
                f"[Parsed_showinfo_1 @ 0x1] n:{index:4d} pts:{index * 512} "
                f"pts_time:{index / 30:.6f} duration:512"
                for index in range(count))

        commands = []

        def fake_run(command, **_options):
            commands.append(list(command))
            return SimpleNamespace(returncode=0, stdout="", stderr=showinfo())

        with mock.patch.object(huashu_motion_adapter, "probe_media",
                               return_value=vertical_facts) as probe, \
                mock.patch.object(huashu_motion_adapter, "hidden_run", side_effect=fake_run):
            result = huashu_motion_adapter._technical_check(
                clip, target_size=(1080, 1920))
        probe.assert_called_once_with(clip)
        assert result["sample_check"]["state"] == "TECHNICALLY_CHECKED"
        assert result["full_decode"] == "PASS"
        assert result["black_frame_segments"] == []
        assert result["probe"]["frame_timestamps"]
        assert len(commands) == 1
        command = commands[0]
        assert Path(str(command[0])).name.lower().startswith("ffmpeg")
        assert "-xerror" in command
        assert "-f" in command and command[command.index("-f") + 1] == "null"
        assert "blackdetect" in command[command.index("-vf") + 1]
        assert not any("ffprobe" in " ".join(map(str, item)) for item in commands)

        black_stderr = showinfo() + (
            "\n[blackdetect @ 0x2] black_start:0.5 black_end:1 black_duration:0.5")
        with mock.patch.object(huashu_motion_adapter, "probe_media",
                               return_value=vertical_facts), \
                mock.patch.object(
                    huashu_motion_adapter, "hidden_run",
                    return_value=SimpleNamespace(returncode=0, stdout="", stderr=black_stderr)):
            try:
                huashu_motion_adapter._technical_check(clip, target_size=(1080, 1920))
            except ValueError as exc:
                assert "BLACK_FRAME_CHECK_FAILED" in str(exc)
            else:
                raise AssertionError("a black segment must fail the single-pass check")

        with mock.patch.object(huashu_motion_adapter, "probe_media",
                               return_value=vertical_facts), \
                mock.patch.object(
                    huashu_motion_adapter, "hidden_run",
                    return_value=SimpleNamespace(returncode=1, stdout="",
                                                 stderr="decode error")):
            try:
                huashu_motion_adapter._technical_check(clip, target_size=(1080, 1920))
            except ValueError as exc:
                assert "FULL_DECODE_FAILED" in str(exc)
            else:
                raise AssertionError("a failed decode must fail closed")

        horizontal_facts = MediaFacts(
            streams=[{"codec_type": "video", "codec_name": "h264", "width": 1920,
                      "height": 1080, "pix_fmt": "yuv420p",
                      "avg_frame_rate": "30/1", "r_frame_rate": "30/1"}],
            format={"duration": "3.000000"})
        with mock.patch.object(huashu_motion_adapter, "probe_media",
                               return_value=horizontal_facts), \
                mock.patch.object(
                    huashu_motion_adapter, "hidden_run",
                    return_value=SimpleNamespace(returncode=0, stdout="",
                                                 stderr=showinfo())):
            accepted = huashu_motion_adapter._technical_check(
                clip, target_size=(1920, 1080))
            assert accepted["sample_check"]["state"] == "TECHNICALLY_CHECKED"
            try:
                huashu_motion_adapter._technical_check(clip, target_size=(1080, 1920))
            except ValueError as exc:
                assert "SAMPLE_DIMENSIONS" in str(exc)
            else:
                raise AssertionError("a 1920x1080 clip must not satisfy a vertical target")


def test_motion_shot_cache_key_binds_canvas_template_renderer_and_assets():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        (project / "script").mkdir()
        (project / "sources").mkdir()
        (project / "motion").mkdir()
        (project / "project.yaml").write_text(
            "id: cache-key\naccount_slug: x-superplay-future-intelligence\n"
            "target:\n  resolution: 1080x1920\n", encoding="utf-8")
        script_doc = {"lines": [{"id": "P-01", "asset_id": "SRC-01", "claim": "C-01",
                                 "narration": "缓存键"}]}
        (project / "script" / "script.json").write_text(
            json.dumps(script_doc, ensure_ascii=False), encoding="utf-8")
        (project / "script" / "claims.json").write_text(
            json.dumps({"claims": [{"id": "C-01", "artifacts": ["E-01"]}]}), encoding="utf-8")
        (project / "sources" / "source-refs.json").write_text(
            json.dumps({"refs": [{"id": "E-01", "path": "README.md"}]}), encoding="utf-8")
        asset_row = {"id": "SRC-01", "type": "SCREENSHOT", "repo_path": "projects/source.png",
                     "sha256": "a" * 64, "permission": "CREATED_BY_OWNER",
                     "usage_scope": "VISUAL_SUPPORT only"}
        (project / "sources" / "assets.json").write_text(
            json.dumps({"assets": [asset_row]}), encoding="utf-8")
        vertical = {"grammar": "y3_whiteboard", "duration": 3.0, "fps": 30,
                    "width": 1080, "height": 1920,
                    "contentops_scene": {"template": "editorial-diagram"},
                    "cues": [{"at": 0.0, "kind": "draw", "text": "缓存"}]}
        (project / "motion" / "vertical.json").write_text(
            json.dumps(vertical, ensure_ascii=False), encoding="utf-8")
        vertical_path, vertical_spec = huashu_motion_adapter._validate_spec(
            project, "motion/vertical.json")
        line = huashu_motion_adapter._placement_line(script_doc, "P-01")
        inputs_v = huashu_motion_adapter._shot_cache_inputs(
            project, "P-01", vertical_path, vertical_spec,
            script_doc=script_doc, line=line)
        runtime = {"skill_id": "huashu-art-motion", "version": "1.2.0",
                   "skill_md_sha256": "c" * 64, "renderer_sha256": "d" * 64}
        assert inputs_v["canvas"] == "1080x1920@30"
        assert "y3_whiteboard" in inputs_v["template"]
        assert len(inputs_v["assets"]) == 64
        fingerprint_v = huashu_motion_adapter._motion_fingerprint(
            inputs_v, runtime, "P-01")
        assert huashu_motion_adapter._motion_fingerprint(
            inputs_v, {**runtime, "renderer_sha256": "e" * 64}, "P-01") != fingerprint_v

        changed_asset = {**asset_row, "sha256": "b" * 64}
        (project / "sources" / "assets.json").write_text(
            json.dumps({"assets": [changed_asset]}), encoding="utf-8")
        inputs_asset = huashu_motion_adapter._shot_cache_inputs(
            project, "P-01", vertical_path, vertical_spec,
            script_doc=script_doc, line=line)
        assert inputs_asset["assets"] != inputs_v["assets"]
        (project / "sources" / "assets.json").write_text(
            json.dumps({"assets": [asset_row]}), encoding="utf-8")

        (project / "project.yaml").write_text(
            "id: cache-key\naccount_slug: x-superplay-future-intelligence\n"
            "target:\n  resolution: 1920x1080\n", encoding="utf-8")
        horizontal = {**vertical, "width": 1920, "height": 1080}
        (project / "motion" / "horizontal.json").write_text(
            json.dumps(horizontal, ensure_ascii=False), encoding="utf-8")
        horizontal_path, horizontal_spec = huashu_motion_adapter._validate_spec(
            project, "motion/horizontal.json")
        inputs_h = huashu_motion_adapter._shot_cache_inputs(
            project, "P-01", horizontal_path, horizontal_spec,
            script_doc=script_doc, line=line)
        assert inputs_h["canvas"] == "1920x1080@30"
        assert inputs_h["canvas"] != inputs_v["canvas"]
        assert huashu_motion_adapter._motion_fingerprint(
            inputs_h, runtime, "P-01") != fingerprint_v

        output = project / "assets" / "generated" / "huashu" / "huashu-P-01.mp4"
        output.parent.mkdir(parents=True)
        output.write_bytes(b"motion clip bytes")

        def write_receipt(inputs):
            receipt = {
                "schema": "contentops.video-receipt/v1", "asset_id": "huashu-P-01",
                "placement_id": "P-01", "runtime": runtime, "input_sha256": inputs,
                "fingerprint": huashu_motion_adapter._motion_fingerprint(
                    inputs, runtime, "P-01"),
                "output": {"repo_path": output.relative_to(ROOT).as_posix(),
                           "output_sha256": huashu_motion_adapter._sha(output)},
                "technical_qc": {"approved": True},
            }
            receipt_path = project / "receipts" / "huashu-huashu-P-01.json"
            receipt_path.parent.mkdir(parents=True, exist_ok=True)
            receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

        stale_inputs = {**inputs_h, "canvas": inputs_v["canvas"]}
        write_receipt(stale_inputs)
        assert huashu_motion_adapter._cached_render(
            project, "huashu-P-01", "P-01", "motion/horizontal.json", runtime) is None
        write_receipt(inputs_h)
        cached = huashu_motion_adapter._cached_render(
            project, "huashu-P-01", "P-01", "motion/horizontal.json", runtime)
        assert cached is not None and cached["output"] == output


def test_force_render_is_scoped_to_target_and_rejects_unknown_or_unsupported_backends():
    from contentops.media import animation_backend
    import animation_render as ar

    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        for folder in ("script", "sources", "motion", "receipts"):
            (project / folder).mkdir(parents=True, exist_ok=True)
        script = {"lines": [{"id": f"P-0{index}", "asset_id": "SRC-01",
                             "narration": "x"} for index in range(1, 4)]}
        (project / "script" / "script.json").write_text(
            json.dumps(script, ensure_ascii=False), encoding="utf-8")
        (project / "script" / "claims.json").write_text(
            json.dumps({"claims": []}), encoding="utf-8")
        (project / "sources" / "source-refs.json").write_text(
            json.dumps({"refs": []}), encoding="utf-8")
        (project / "sources" / "assets.json").write_text(
            json.dumps({"assets": []}), encoding="utf-8")
        (project / "script" / "assets.json").write_text(
            json.dumps({"assets": {}}), encoding="utf-8")
        shots = [{"placement_id": f"P-0{index}",
                  "asset_id": f"huashu-P-0{index}",
                  "spec": "motion/shot.json"} for index in range(1, 4)]
        (project / "motion" / "plan.json").write_text(
            json.dumps({"shots": shots}), encoding="utf-8")
        commands = []

        def fake_run(command, **_options):
            commands.append(list(command))
            forced = "--force-render" in command
            payload = {"execution": {"state": "EXECUTED" if forced else "REUSED",
                                     "reused": not forced,
                                     "adapter_receipt": {"asset_id": "x"}},
                       "receipt": "project://receipts/x.json"}
            return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

        config = {"id": project.name, "account_slug": "x-superplay-future-intelligence",
                  "motion": {"backend": "huashu-art-motion", "shot_plan": "motion/plan.json"}}
        with mock.patch.object(m5_production, "hidden_run", side_effect=fake_run):
            result = m5_production.stage_motion(
                project, config, script, require_copy_review=False,
                rerender_shots=("P-02",))
        assert result["state"] == "OK"
        forced_ids = [cmd[cmd.index("--placement-id") + 1]
                      for cmd in commands if "--force-render" in cmd]
        assert forced_ids == ["P-02"]
        receipt = json.loads(
            (project / "receipts" / "motion-stage.json").read_text(encoding="utf-8"))
        states = {row["placement_id"]: (row["execution_state"], row["reused_render"])
                  for row in receipt["shots"]}
        assert states["P-02"] == ("EXECUTED", False)
        assert states["P-01"] == ("REUSED", True)
        assert states["P-03"] == ("REUSED", True)
        assert receipt["forced_rerender_placements"] == ["P-02"]

        commands.clear()
        try:
            with mock.patch.object(m5_production, "hidden_run", side_effect=fake_run):
                m5_production.stage_motion(
                    project, config, script, require_copy_review=False,
                    rerender_shots=("missing-shot",))
        except m5_production.M5Blocked as exc:
            assert "FORCE_RENDER_UNKNOWN_PLACEMENT" in str(exc)
        else:
            raise AssertionError("an unknown forced shot id must be refused")
        assert commands == []

        def reused_run(command, **_options):
            payload = {"execution": {"state": "REUSED", "reused": True,
                                     "adapter_receipt": {"asset_id": "x"}},
                       "receipt": "project://receipts/x.json"}
            return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

        try:
            with mock.patch.object(m5_production, "hidden_run", side_effect=reused_run):
                m5_production.stage_motion(
                    project, config, script, require_copy_review=False,
                    rerender_shots=("P-01",))
        except m5_production.M5Blocked as exc:
            assert "FORCE_RENDER_UNSUPPORTED" in str(exc)
        else:
            raise AssertionError("a forced shot must never be reported as REUSED")

    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        (project / "motion").mkdir()
        (project / "script").mkdir()
        (project / "receipts").mkdir()
        (project / "script" / "assets.json").write_text(
            json.dumps({"assets": {}}), encoding="utf-8")
        plan = {"shots": [
            {"id": "line-1", "asset_id": "clip-1", "spec": "motion/one.json",
             "backend": "remotion"},
            {"id": "line-2", "asset_id": "clip-2", "spec": "motion/two.json",
             "backend": "remotion"},
        ]}
        (project / "motion" / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        script = {"lines": [{"id": "line-1", "asset_id": "A1"},
                            {"id": "line-2", "asset_id": "A2"}]}
        commands = []

        def clip_run(command, **_options):
            commands.append(list(command))
            forced = "--force-render" in command
            payload = {"execution": {"state": "EXECUTED" if forced else "REUSED",
                                     "reused": not forced,
                                     "adapter_receipt": "project://receipts/animation-x.json"},
                       "receipt": "project://receipts/animation-x.json"}
            return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

        with mock.patch.object(m5_production, "hidden_run", side_effect=clip_run):
            result = m5_production.stage_motion(
                project,
                {"motion": {"backend": "remotion", "shot_plan": "motion/plan.json"}},
                script, require_copy_review=False, rerender_shots=("line-1",))
        assert result["backend"] == "remotion"
        forced_ids = [cmd[cmd.index("--placement-id") + 1]
                      for cmd in commands if "--force-render" in cmd]
        assert forced_ids == ["line-1"]
        assert all("animation_render.py" in cmd[1] for cmd in commands)

    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        (project / "motion").mkdir()
        (project / "script").mkdir()
        (project / "receipts").mkdir()
        (project / "script" / "assets.json").write_text(
            json.dumps({"assets": {}}), encoding="utf-8")
        plan = {"shots": [{"placement_id": "S1", "asset_id": "HF-S1",
                           "backend": "hyperframes", "spec": "motion/shot.json"}]}
        (project / "motion" / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        try:
            m5_production.stage_motion(
                project,
                {"motion": {"backend": "hyperframes", "shot_plan": "motion/plan.json"}},
                {"lines": [{"id": "S1", "asset_id": "A1"}]},
                require_copy_review=False, rerender_shots=("S1",))
        except m5_production.M5Blocked as exc:
            assert "FORCE_RENDER_UNSUPPORTED" in str(exc)
        else:
            raise AssertionError("a backend without force bypass must be refused")

    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        (project / "motion").mkdir()
        (project / "sources").mkdir()
        (project / "motion" / "spec.json").write_text(json.dumps({
            "backend": "remotion", "template": "title_card", "shot_type": "title_card",
            "duration_s": 3,
            "props": {"conflict": "冲突", "stakes": "结果"}}, ensure_ascii=False),
            encoding="utf-8")
        (project / "sources" / "assets.json").write_text(
            json.dumps({"assets": []}), encoding="utf-8")
        out = []
        fingerprint_args = {}
        final = project / "assets" / "generated" / "remotion" / "clip-1.mp4"
        raw = project / "work" / "animation" / "clip-1.raw.mp4"

        def fake_hidden(command, **_options):
            if "render" in command:
                raw.parent.mkdir(parents=True, exist_ok=True)
                raw.write_bytes(b"raw rendered clip")
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        def fake_normalize(source, target):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"normalized clip bytes")

        def fake_fp(**kwargs):
            fingerprint_args.update(kwargs)
            return "f" * 64

        probe = {"codec_name": "h264", "width": 1080, "height": 1920, "pix_fmt": "yuv420p",
                 "avg_frame_rate": "30/1", "r_frame_rate": "30/1", "duration_s": 3.0,
                 "has_audio": False, "fps": 30, "frame_timestamps": []}
        with mock.patch.object(ar, "_trusted_cache_hit",
                               return_value={"sha256": "a" * 64,
                                             "receipt_name": "animation-clip-1.json",
                                             "receipt": {}}) as cache, \
                mock.patch.object(ar, "clip_fingerprint", side_effect=fake_fp), \
                mock.patch.object(ar, "hidden_run", side_effect=fake_hidden), \
                mock.patch.object(ar, "_normalize", side_effect=fake_normalize), \
                mock.patch.object(ar, "_ffprobe", return_value=probe), \
                mock.patch.object(ar, "check_motion_sample",
                                  return_value={"state": "TECHNICALLY_CHECKED",
                                                "reason": "ok"}), \
                mock.patch.object(ar, "register_generated_clip",
                                  return_value={"state": "ok"}), \
                mock.patch.object(ar, "environment_probe", return_value={"node": True}), \
                mock.patch.object(ar, "preflight", return_value={"state": "READY"}), \
                mock.patch.object(ar, "skill_readiness", return_value=True), \
                mock.patch.object(ar, "_browser", return_value=None), \
                mock.patch.object(ar, "_emit",
                                  side_effect=lambda payload, code: out.append((payload, code)) or code):
            code = ar.render(project, Path("motion/spec.json"), placement_id="p1",
                             asset_id="clip-1", account_id=animation_backend.ACCOUNT_FUTURE,
                             purpose="test", force_render=True)
        assert code == 0, out
        assert out[0][0]["execution"]["state"] == "EXECUTED"
        assert out[0][0]["execution"]["reused"] is False
        cache.assert_not_called()
        assert fingerprint_args["props"]["canvas"] == "1080x1920@30"

        dna = json.loads((ROOT / "config" / "accounts" /
                          f"{animation_backend.ACCOUNT_FUTURE}.json").read_text(encoding="utf-8"))
        assert ar._clip_canvas({"template": "title_card"}, dna) == "1080x1920@30"
        assert ar._clip_canvas({"template": "title_card", "width": 1920,
                                "height": 1080, "fps": 30}, dna) == "1920x1080@30"

        with mock.patch.object(ar, "render", return_value=0) as render:
            assert ar.main([str(project), "--render", "--spec", "motion/spec.json",
                            "--placement-id", "p1", "--asset-id", "clip-1",
                            "--account", animation_backend.ACCOUNT_FUTURE,
                            "--purpose", "test", "--force-render"]) == 0
        assert render.call_args.kwargs.get("force_render") is True

        with mock.patch.object(ar, "_emit",
                               side_effect=lambda payload, code: out.append((payload, code)) or code):
            code = ar.main([str(project), "--render", "--backend", "hyperframes",
                            "--spec", "motion/spec.json", "--placement-id", "p1",
                            "--asset-id", "clip-1", "--account", animation_backend.ACCOUNT_FUTURE,
                            "--purpose", "test", "--force-render"])
        assert code == 1
        assert out[-1][0]["decision"]["code"] == "FORCE_RENDER_UNSUPPORTED"


def test_native_16_9_motion_spec_validates_without_stretching_vertical_projects():
    with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as temp:
        project = Path(temp)
        (project / "motion").mkdir()
        spec = {"grammar": "t1_3b1b", "duration": 3.0, "fps": 30,
                "width": 1920, "height": 1080,
                "cues": [{"at": 0.0, "kind": "draw", "text": "横屏"}]}
        (project / "motion" / "horizontal.json").write_text(
            json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        (project / "project.yaml").write_text(
            "id: horizontal-slot\naccount_slug: x-superplay-future-intelligence\n"
            "target:\n  resolution: 1920x1080\n  platform: bilibili\n"
            "  native_relayout: true\n", encoding="utf-8")
        path, validated = huashu_motion_adapter._validate_spec(
            project, "motion/horizontal.json")
        assert path == (project / "motion" / "horizontal.json").resolve()
        assert (validated["width"], validated["height"]) == (1920, 1080)

        (project / "project.yaml").write_text(
            "id: vertical-slot\naccount_slug: x-superplay-future-intelligence\n",
            encoding="utf-8")
        try:
            huashu_motion_adapter._validate_spec(project, "motion/horizontal.json")
        except ValueError as exc:
            assert "SPEC_CANVAS_MISMATCH" in str(exc)
        else:
            raise AssertionError("a vertical project must not stretch into a 16:9 spec")

        vertical = {**spec, "width": 1080, "height": 1920}
        (project / "motion" / "vertical.json").write_text(
            json.dumps(vertical, ensure_ascii=False), encoding="utf-8")
        _, validated_vertical = huashu_motion_adapter._validate_spec(
            project, "motion/vertical.json")
        assert (validated_vertical["width"], validated_vertical["height"]) == (1080, 1920)

        unsupported = {**spec, "width": 1280, "height": 720}
        (project / "motion" / "hd.json").write_text(
            json.dumps(unsupported, ensure_ascii=False), encoding="utf-8")
        try:
            huashu_motion_adapter._validate_spec(project, "motion/hd.json")
        except ValueError as exc:
            assert "SPEC_FORMAT" in str(exc) or "SPEC_CANVAS_MISMATCH" in str(exc)
        else:
            raise AssertionError("only native 9:16 and 16:9 canvases are supported")


def test_huashu_project_account_uses_strict_read_project_config():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        ambiguous = root / "ambiguous"
        ambiguous.mkdir()
        (ambiguous / "project.yaml").write_text(
            "id: ambiguous\naccount_slug: x-superplay-1024\n"
            "account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        try:
            huashu_motion_adapter._project_account(ambiguous)
        except ValueError as exc:
            assert "ACCOUNT_CONFIG_INVALID" in str(exc)
        else:
            raise AssertionError("ambiguous project.yaml must fail closed")
        missing = root / "missing"
        missing.mkdir()
        try:
            huashu_motion_adapter._project_account(missing)
        except ValueError as exc:
            assert "ACCOUNT_SLUG_MISSING" in str(exc)
        else:
            raise AssertionError("missing project.yaml must fail closed")
        outside = root / "outside"
        outside.mkdir()
        (outside / "project.yaml").write_text(
            "id: outside\naccount_slug: some-other-account\n", encoding="utf-8")
        try:
            huashu_motion_adapter._project_account(outside)
        except ValueError as exc:
            assert "ACCOUNT_OUT_OF_SCOPE" in str(exc)
        else:
            raise AssertionError("unknown accounts must fail closed")


def test_huashu_adapter_defers_manifests_reuses_shared_digests_and_forces_render():
    temporary, project = _huashu_project()
    route = {"verdict": "RESOLVABLE", "reason": "RESOLVABLE",
             "execution_authorized": False, "capability": {}}
    runtime = {"skill_id": "huashu-art-motion", "version": "1.2.0"}
    sources_before = (project / "sources" / "assets.json").read_bytes()
    script_before = (project / "script" / "assets.json").read_bytes()
    receipt = {
        "asset_id": "huashu-P-01",
        "output": {
            "repo_path": f"projects/{project.name}/assets/generated/huashu/huashu-P-01.mp4",
            "path": "project://assets/generated/huashu/huashu-P-01.mp4",
            "output_sha256": "a" * 64,
        },
    }
    claims_sha = hashlib.sha256((project / "script" / "claims.json").read_bytes()).hexdigest()
    refs_sha = hashlib.sha256((project / "sources" / "source-refs.json").read_bytes()).hexdigest()
    script_sha = hashlib.sha256((project / "script" / "script.json").read_bytes()).hexdigest()
    try:
        with mock.patch.object(huashu_motion_adapter.skill_route,
                               "resolve_capability", return_value=route), \
                mock.patch.object(huashu_motion_adapter, "_runtime", return_value=runtime), \
                mock.patch.object(huashu_motion_adapter, "_cached_render",
                                  return_value=None) as cached, \
                mock.patch.object(huashu_motion_adapter, "_render",
                                  return_value=receipt) as render:
            capture = io.StringIO()
            with mock.patch("sys.stdout", capture):
                code = huashu_motion_adapter.main([
                    str(project), "--render", "--mode", "AUTO",
                    "--spec", "motion/auto/shot.json",
                    "--placement-id", "P-01", "--asset-id", "huashu-P-01",
                    "--claims-sha256", claims_sha,
                    "--source-refs-sha256", refs_sha,
                    "--script-sha256", script_sha,
                    "--defer-manifests", "--json"])
        payload = json.loads(capture.getvalue())
        assert code == 0, payload
        assert payload["execution"]["state"] == "EXECUTED"
        assert payload["execution"]["reused"] is False
        assert render.call_args.kwargs.get("defer_manifests") is True
        assert render.call_args.kwargs.get("shared") == {
            "claims": claims_sha, "source_refs": refs_sha, "script": script_sha}
        manifests = payload["execution"]["asset_manifests"]
        assert manifests["asset_id"] == "huashu-P-01"
        assert manifests["source"]["id"] == "huashu-P-01"
        assert manifests["source"]["sha256"] == "a" * 64
        assert manifests["script"]["path"] == (
            "project://assets/generated/huashu/huashu-P-01.mp4")
        assert (project / "sources" / "assets.json").read_bytes() == sources_before
        assert (project / "script" / "assets.json").read_bytes() == script_before

        with mock.patch.object(huashu_motion_adapter.skill_route,
                               "resolve_capability", return_value=route), \
                mock.patch.object(huashu_motion_adapter, "_runtime", return_value=runtime), \
                mock.patch.object(huashu_motion_adapter, "_cached_render") as cached, \
                mock.patch.object(huashu_motion_adapter, "_render",
                                  return_value=receipt) as render:
            capture = io.StringIO()
            with mock.patch("sys.stdout", capture):
                code = huashu_motion_adapter.main([
                    str(project), "--render", "--mode", "AUTO",
                    "--spec", "motion/auto/shot.json",
                    "--placement-id", "P-01", "--asset-id", "huashu-P-01",
                    "--force-render", "--json"])
        payload = json.loads(capture.getvalue())
        assert code == 0
        assert payload["execution"]["state"] == "EXECUTED"
        assert payload["execution"]["reused"] is False
        cached.assert_not_called()

        with mock.patch.object(huashu_motion_adapter.skill_route,
                               "resolve_capability", return_value=route), \
                mock.patch.object(huashu_motion_adapter, "_runtime", return_value=runtime):
            capture = io.StringIO()
            with mock.patch("sys.stdout", capture):
                code = huashu_motion_adapter.main([
                    str(project), "--render", "--mode", "AUTO",
                    "--spec", "motion/auto/shot.json",
                    "--placement-id", "P-01", "--asset-id", "huashu-P-01",
                    "--claims-sha256", "not-a-digest", "--json"])
        payload = json.loads(capture.getvalue())
        assert code == 1
        assert payload["execution"]["state"] == "FAILED"
        assert "SHARED_DIGEST_INVALID" in payload["execution"]["error"]
    finally:
        temporary.cleanup()

def main() -> int:
    tests = (test_hyperframes_native_import_reaches_m5_storyboard_and_rejects_stale_inputs,
             test_visual_gate_states_are_fail_closed_and_never_approve_publication,
             test_a_declared_bookend_decision_must_be_confirmed,
             test_produce_refuses_an_undecided_bookend_before_building,
             test_a_recorded_no_bookend_decision_is_honoured_not_failed,
             test_explicit_motion_none_is_persisted_and_not_overridden_by_dna,
             test_stage_motion_honors_explicit_none_and_never_autoplans_from_dna,
             test_production_intent_motion_none_disables_dna_motion,
             test_runtime_readiness_checks_the_effective_motion_backend,
             test_an_ad_hoc_motion_backend_that_disagrees_with_dna_is_refused,
             test_a_hand_written_huashu_backend_must_match_dna,
             test_produce_video_cli_requires_strict_for_a_production_run,
             test_huashu_preflight_auto_and_review_allow_local_preview_without_grant,
             test_huashu_local_effect_policy_does_not_authorize_paid_or_publish_effects,
             test_huashu_auto_local_render_runs_repeated_shots_without_grant,
             test_huashu_valid_cached_render_is_reused_without_renderer_call,
             test_huashu_accepts_only_exact_nonfactual_editorial_transitions_without_claims,
             test_huashu_source_cta_requires_all_prior_claims_in_verified_inventory,
             test_storyboard_preserves_each_narration_pause_inside_its_own_shot,
             test_one_measured_narration_segment_can_cover_multiple_visual_shots,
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
             test_motion_plan_splits_a_semantic_segment_by_visual_weights,
             test_ab_roll_auto_motion_skips_real_source_without_expanding_other_windows,
             test_future_intelligence_auto_plan_explains_rrf_with_rank_contributions,
             test_future_intelligence_auto_plan_does_not_compare_raw_retrieval_scores,
             test_auto_plan_attention_names_only_concepts_in_the_current_explanation,
             test_generic_model_grammar_does_not_invent_quantization_or_adapters,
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
             test_auto_profile_motion_receipt_replaces_the_still_on_the_m5_timeline,
             test_motion_stage_batches_manifest_writes_and_shared_digests,
             test_huashu_technical_check_uses_one_ffmpeg_pass_and_probe_media,
             test_motion_shot_cache_key_binds_canvas_template_renderer_and_assets,
             test_force_render_is_scoped_to_target_and_rejects_unknown_or_unsupported_backends,
             test_native_16_9_motion_spec_validates_without_stretching_vertical_projects,
             test_huashu_project_account_uses_strict_read_project_config,
             test_huashu_adapter_defers_manifests_reuses_shared_digests_and_forces_render,
             test_huashu_motion_backend_defers_manifests_and_reuses_shared_digests)
    for test in tests:
        test()
        print(f"[ok] {test.__name__}")
    print(f"All {len(tests)} M5 motion-integration tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
