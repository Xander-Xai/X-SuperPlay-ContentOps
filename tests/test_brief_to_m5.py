"""The brief bridge: an approved draft only becomes M5 input when it can be checked.

The tests pin four refusals that matter:

1. an unapproved brief never becomes a script;
2. an unreviewed copy never becomes a script;
3. a factual line with no evidence is not silently given a claim id;
4. a quote that is not in the saved document is not a quote.

One happy path proves the conversion: the line keeps its narration, the claim
keeps its artifact and quote, and the source ref is repository-relative.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from unittest import mock

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.routing.brief import BRIEF_DIR, BRIEF_FILE, content_digest  # noqa: E402
from contentops.script.m5_bridge import (  # noqa: E402
    ASSET_MAP_FILE,
    PERMISSIONS_FILE,
    BridgeBlocked,
    build,
    check,
    write,
)
from contentops.workflow import copy_review, creator_grill  # noqa: E402
sys.path.insert(0, str(ROOT / "scripts"))
import produce_video  # noqa: E402

TESTS = []
QUOTE = "Checkpointers save graph state between steps."
BEAT_TEXT = QUOTE


def test(fn):
    TESTS.append(fn)
    return fn


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write(path: Path, document) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(document, str):
        path.write_text(document, encoding="utf-8")
    else:
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")


def _forecast() -> dict:
    return {
        "schema": "contentops.evidence-feasibility/v1",
        "topic_id": "T-1",
        "assessment_basis": "the official persistence document is public and saved",
        "evidence": [{
            "kind": "real_document", "required": True, "owner": "human",
            "available": True,
        }],
        "failure_plan": "stop",
    }


def _package(approved: bool = True) -> dict:
    package = {
        "schema": "contentops.brief/v1",
        "intent": {
            "topic": "LangGraph 持久化",
            "route_mode": "USER_TOPIC",
            "account_id": "x-superplay-1024",
            "account_profile_version": "test",
            "approval_status": "approved" if approved else "pending",
            "route_context": {"detail": {}},
        },
        "candidate": {"candidate_id": "CAND-1", "title": "Persistence"},
        "forecast": _forecast(),
        "forecast_verdict": "FEASIBLE",
    }
    if approved:
        package["intent"]["route_context"]["detail"]["approval"] = {
            "content_digest": content_digest(package),
            "actor_kind": "person",
            "actor": "Founder",
            "approved_at": "2026-11-04T00:00:00Z",
        }
    return package


def _project(temp: str, *, approved: bool = True, reviewed: bool = True,
             grilled: bool = True) -> tuple:
    root = Path(temp) / "repo"
    project = root / "projects" / "e2e"
    doc = project / "evidence" / "persistence.md"
    _write(doc, "# Persistence\n\n" + QUOTE + "\n")
    visual = project / "assets" / "support.png"
    _write(visual, "png-bytes")
    _write(project / BRIEF_DIR / BRIEF_FILE, _package(approved))
    _write(project / "script" / "lines.json", {
        "schema": "contentops.audio-first-lines/v1",
        "beats": [
            {"placement_id": "P-01", "claim_id": "C-01", "text": BEAT_TEXT},
            {"placement_id": "P-02", "claim_id": "C-02",
             "text": "以上内容都能在文末的来源里逐条核对。"},
        ],
    })
    _write(project / "script" / "claim-map.json", {
        "schema": "contentops.claim-map/v1",
        "claims": [
            {"claim_id": "C-01", "text": BEAT_TEXT, "kind": "source",
             "support_status": "SUPPORTED",
             "evidence": [{"evidence_id": "E-01", "kind": "document",
                           "sha256": _sha(doc.read_bytes()),
                           "logical_path": "project://evidence/persistence.md",
                           "permission_scope": "publishable"}]},
            {"claim_id": "C-02", "text": "以上内容都能在文末的来源里逐条核对。",
             "kind": "cta", "support_status": "SUPPORTED", "evidence": []},
        ],
    })
    _write(project / "script" / "storyboard.json", {
        "schema": "contentops.storyboard/v1",
        "size": {"width": 1080, "height": 1920},
        "shots": [
            {"shot_id": "S-01", "placement": "P-01", "narration": BEAT_TEXT},
            {"shot_id": "S-02", "placement": "P-02",
             "narration": "以上内容都能在文末的来源里逐条核对。"},
        ],
    })
    _write(project / PERMISSIONS_FILE, {
        "schema": "contentops.source-permissions/v1",
        "permissions": {"E-01": {"permission": "LICENSED",
                                 "title": "LangGraph persistence",
                                 "note": "official documentation, cited"}},
    })
    _write(project / "sources" / "assets.json", {
        "schema": "contentops.m5-assets/v1",
        "assets": [{"id": "support-01", "repo_path": "projects/e2e/assets/support.png",
                    "sha256": _sha(visual.read_bytes()), "permission": "CREATED_BY_OWNER"}],
    })
    _write(project / ASSET_MAP_FILE, {
        "schema": "contentops.asset-map/v1",
        "mapping": {"P-01": "support-01", "P-02": "support-01"},
    })
    if grilled:
        _write(project / creator_grill.GRILL_FILE, "\n".join([
            "# Creator POV Grill",
            "",
            "## Q1 — 立场",
            "- **问题**：为什么 LangGraph 持久化值得工程师重点关注？",
            "- **我的回答**：没有 Checkpointer 的多步 Agent 一旦中断就得整条重跑，线上根本没法调试和回放。",
            "",
            "## Q2 — 实战经验",
            "- **问题**：你在真实项目里踩过什么状态丢失的坑？",
            "- **我的回答**：长流程跑到第三步遇到限流重试，结果前两步结果全丢，只能补持久化检查点。",
            "",
            "## Q3 — 边界",
            "- **问题**：这篇内容明确不承诺什么？",
            "- **我的回答**：只讨论官方文档可核验的 Checkpointer 能力，不做未实测的吞吐基准承诺。",
            "",
        ]))
        creator_grill.confirm_creator_grill(project, reviewer="Founder", opinion="ok")
    if reviewed:
        fingerprint = copy_review.copy_fingerprint(project)
        _write(project / "receipts" / "script-review.json", {
            "schema": "contentops.copy-review/v1",
            "status": "APPROVED",
            "copy_sha256": fingerprint,
            "reviewer": "Founder",
            "opinion": "ok",
            "reviewed_at": "2026-11-04T00:00:00Z",
        })
    return root, project


def _blocked(project: Path, root: Path, code: str) -> BridgeBlocked:
    try:
        build(project, repo_root=root)
    except BridgeBlocked as blocked:
        assert blocked.code == code, f"expected {code}, got {blocked.code}: {blocked.detail}"
        return blocked
    raise AssertionError(f"expected BridgeBlocked({code})")


@test
def test_an_approved_reviewed_draft_converts_to_the_m5_contract():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        result = build(project, repo_root=root)
        lines = result["script"]["lines"]
        assert [line["id"] for line in lines] == ["P-01", "P-02"]
        assert lines[0]["claim"] == "C-01"
        assert lines[1]["claim"] is None, "a CTA must not carry a claim id"
        assert lines[0]["asset_id"] == "support-01"
        claims = result["claims"]["claims"]
        assert len(claims) == 1, claims
        assert claims[0]["quotes"] == [BEAT_TEXT]
        assert claims[0]["artifacts"] == ["E-01"]
        refs = result["source_refs"]["refs"]
        assert refs[0]["path"] == "projects/e2e/evidence/persistence.md", refs
        assert refs[0]["permission"] == "LICENSED"
        written = write(result, project)
        assert set(written) == {"script/script.json", "script/claims.json",
                                "sources/source-refs.json", "receipts/brief-to-m5.json"}
        assert check(project, repo_root=root)["ok"]
        print("[ok] an approved, reviewed draft becomes M5 input")


@test
def test_reviewed_cue_fields_reach_production_without_rewriting_narration():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        path = project / "script" / "lines.json"
        lines = json.loads(path.read_text(encoding="utf-8"))
        lines["beats"][0].update(pronunciation=[{"anchor":"Checkpointers","reading":"check pointers"}],
                                 caption_zh="保存状态",caption_en="Save state")
        lines["beats"][1].update(pronunciation=[],caption_zh="核对来源",caption_en="Check sources")
        _write(path,lines)
        try:
            copy_review.require_if_brief_driven(project)
        except copy_review.CopyReviewRequired as blocked:
            assert "STALE" in str(blocked), blocked
        else:
            raise AssertionError("changed pronunciation/caption specification retained old review")
        review_path=project/"receipts"/"script-review.json"
        review=json.loads(review_path.read_text(encoding="utf-8"))
        review["copy_sha256"]=copy_review.copy_fingerprint(project)
        _write(review_path,review)
        script=build(project,repo_root=root)["script"]["lines"]
        assert script[0]["narration"] == BEAT_TEXT
        assert script[0]["caption"] == "保存状态 / Save state"
        assert script[0]["pronunciation"] == lines["beats"][0]["pronunciation"]
        assert script[1]["pronunciation"] == []



@test
def test_reviewed_ab_roll_visual_shots_survive_the_existing_bridge():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        lines_path=project/"script/lines.json"
        value=json.loads(lines_path.read_text(encoding="utf-8"))
        value["visual_shots"]=[
            {"shot_id":"main-1","segment_id":"P-01","roll":"A_ROLL","motion_mode":"SOURCE",
             "visual_role":"explain","visual_focus":"Explain persistence", "variation":"whole layout"},
            {"shot_id":"cutaway-1","segment_id":"P-01","roll":"B_ROLL","motion_mode":"SOURCE",
             "visual_role":"context","visual_focus":"Show a relevant detail", "variation":"detail view"},
            {"shot_id":"main-2","segment_id":"P-02","roll":"A_ROLL","motion_mode":"ANIMATE",
             "visual_role":"explain","visual_focus":"Explain follow-up"}]
        _write(lines_path,value)
        mapping_path=project/ASSET_MAP_FILE
        mapping=json.loads(mapping_path.read_text(encoding="utf-8"))
        mapping["mapping"].update({row["shot_id"]:"support-01" for row in value["visual_shots"]})
        _write(mapping_path,mapping)
        try:
            copy_review.require_if_brief_driven(project)
        except copy_review.CopyReviewRequired as blocked:
            assert "STALE" in str(blocked)
        else:
            raise AssertionError("the old copy review cannot authorize new visual placements")
        review_path=project/"receipts/script-review.json"
        review=json.loads(review_path.read_text(encoding="utf-8"))
        review["copy_sha256"]=copy_review.copy_fingerprint(project)
        _write(review_path,review)
        result=build(project,repo_root=root)
        assert result["script"]["visual_shots"]==[{**row,"asset_id":"support-01"} for row in value["visual_shots"]]
        assert result["script"]["lines"][0]["narration"]==BEAT_TEXT
        write(result,project)
        assert check(project,repo_root=root)["ok"]
        value["visual_shots"][1]["asset_id"]="other-project"
        _write(lines_path,value)
        _blocked(project,root,"VISUAL_ASSET_MAP_MISMATCH")


@test
def test_reviewed_recording_derivative_reaches_current_bridge_and_m5_storyboard():
    """Real silent local media; fixture claims and review are not an actual creator work."""
    import m5_production
    from PIL import Image
    from test_recording_intake import _write_account, _synthetic_color_clip, _review_fixture
    from contentops.media import recording_intake as ri, recording_derivative as rd
    from contentops.media.storyboard_adapter import current_roll_authority
    from contentops.media.rights_gate import validate_declared_asset, RightsError
    from contentops.workflow import m5_asset_stage, m5_script_stage, m5_storyboard_stage
    from contentops.evidence import ClaimLedger
    from contentops.media.real_source_duration import check as duration_check
    with tempfile.TemporaryDirectory() as temp:
        root,project=_project(temp)
        (root/"config/accounts").mkdir(parents=True)
        _write_account(root,"x-superplay-1024","ALLOWED_CROPPED")
        _write(project/"project.yaml","schema: contentops.project/v1\naccount_slug: x-superplay-1024\n")
        # Use an actually readable local visual, rather than the bridge's old
        # hash-only image fixture, for this storyboard check.
        support=project/"assets/support.png"
        Image.new("RGB",(64,48),(0,80,255)).save(support)
        manifest=project/"sources/assets.json"; value=json.loads(manifest.read_text())
        value["assets"][0]["sha256"]=ri._sha(support)
        _write(manifest,value)
        source=Path(temp)/"diagnostic.mp4";_synthetic_color_clip(source)
        ref="repo://test-fixtures/recording"
        req=ri.RecordingRequest(path=source,claim_ids=["C-01"],crop={"x":32,"y":24,"width":64,"height":48},
                                source_ref=ref,in_ms=1000,out_ms=2500)
        raw=ri.intake(project,req,repo_root=root)
        assert raw["verdict"]==ri.ACCEPTED
        cut=rd.prepare(project,root,raw["files"][0]["asset_id"],redactions=[{"x":16,"y":12,"width":16,"height":16}])
        mapping_path=project/ASSET_MAP_FILE
        mapping=json.loads(mapping_path.read_text())
        # A pending actual file is not an admitted asset.
        mapping["mapping"].update({"P-01":cut["asset_id"],"demo":cut["asset_id"],"second":"support-01"})
        _write(mapping_path,mapping)
        lines_path=project/"script/lines.json"; lines=json.loads(lines_path.read_text())
        lines["visual_shots"]=[
            {"shot_id":"demo","segment_id":"P-01","visual_role":"demo","roll":"A_ROLL",
             "motion_mode":"SOURCE","evidence_ref":"E-01","visual_focus":"Synthetic observed frame"},
            {"shot_id":"second","segment_id":"P-02","visual_role":"explain","roll":"A_ROLL",
             "motion_mode":"SOURCE","visual_focus":"Closing context"}]
        _write(lines_path,lines)
        review_path=project/"receipts/script-review.json"; review=json.loads(review_path.read_text())
        review["copy_sha256"]=copy_review.copy_fingerprint(project);_write(review_path,review)
        _blocked(project,root,"BRIDGE_BLOCKED")
        review_ref=_review_fixture(project,cut,source_ref=ref)
        rd.register_reviewed(project,root,cut["asset_id"],review_ref)
        result=build(project,repo_root=root)
        write(result,project)
        script=result["script"]
        assets=m5_asset_stage.stage_assets(project,repo_root=root,blocked_error=ValueError,file_sha=ri._sha,
                                           validate_rights=validate_declared_asset,rights_error_type=RightsError,
                                           write_json=_write)
        assert raw["files"][0]["asset_id"] not in assets
        ledger=ClaimLedger.from_payload(result["claims"])
        m5_script_stage.stage_script(project,ledger,assets,repo_root=root,load_script=lambda p:script,
                                     blocked_error=ValueError,read_json_or_none=lambda p:json.loads(p.read_text()) if p.is_file() else None,
                                     write_json=_write)
        config={"account_slug":"x-superplay-1024","target":{"resolution":"1080x1920"}}
        narration={"duration_s":2.0,"lines":[{"line_id":"P-01","start":0.,"duration":1.5},
                                            {"line_id":"P-02","start":1.5,"duration":.5}],"voice_provider":"existing"}
        motion=m5_production.stage_motion(project,config,script,require_copy_review=False,narration=narration)
        assert motion["backend"]=="SOURCE_ONLY"
        board=m5_storyboard_stage.stage_storyboard(project,config,script,narration,{},assets,
                     repo_root=root,blocked_error=ValueError,payload_sha256=m5_production._payload_sha256,
                     relative_label=lambda path:path.relative_to(root).as_posix(),write_json=_write,
                     align=lambda shots,narration:m5_storyboard_stage.align_shots_to_narration(shots,narration,blocked_error=ValueError))["storyboard"]
        first=board["shots"][0]
        assert first["video"]==cut["output_path"] and first["audio_mode"]=="dub"
        assert first["recording_review"]["output_sha256"]==cut["output_sha256"]
        assert first["source_window"]["decoded_frames"]==18
        authority=current_roll_authority(project,root,script)
        assert authority["demo"]["recording_review"]==first["recording_review"]
        ratio=duration_check(project,output_duration_s=2.0,repo_root=root)
        assert ratio["ok"] and ratio["real_source_duration_ratio"]==.75,ratio
        # A different claim/recording byte identity cannot retain the old slot.
        raw_label=raw["files"][0]["repo_path"]
        changed={**first,"video":raw_label,"image":raw_label,"source":raw_label}
        assert raw_label!=first["video"]
        try:
            rd.verify_selected_shot(project,root,changed)
        except rd.RecordingDerivativeError:
            pass
        else:
            raise AssertionError("raw recording bypassed the actual selection gate")
        record=project/review_ref; review=json.loads(record.read_text())
        review["recording_clip"]["claim_context_preserved"]=False;_write(record,review)
        assert duration_check(project,output_duration_s=2.0,repo_root=root)["state"]=="BLOCKED"
        try:
            current_roll_authority(project,root,script)
        except (ValueError,RuntimeError):
            pass
        else:
            raise AssertionError("stale rights review retained handoff authority")


@test
def test_current_stock_selection_preserves_author_bridge_and_stale_copy():
    from PIL import Image
    from test_stock_media import _fixture_visual,_rights_fixture
    from contentops.media import stock_selection as ss,stock_media as sm
    import m5_production
    from contentops.workflow import m5_storyboard_stage
    from contentops.media.rights_gate import validate_declared_asset,RightsError
    from contentops.workflow.m5_asset_stage import stage_assets
    from contentops.media.storyboard_adapter import current_roll_authority
    with tempfile.TemporaryDirectory() as temp:
        root,project=_project(temp)
        _write(root/"config/accounts/x-superplay-1024.json",{"schema":"contentops.account-dna/v2",
              "slug":"x-superplay-1024","evidence":{"manual_recording":"ALLOWED_CROPPED"}})
        _write(project/"project.yaml","schema: contentops.project/v1\naccount_slug: x-superplay-1024\ntarget:\n  resolution: 1080x1920\n  platform: douyin\n")
        support=project/"assets/support.png";Image.new("RGB",(1080,1920),(22,40,100)).save(support)
        manifest=project/"sources/assets.json";payload=json.loads(manifest.read_text())
        payload["assets"][0]["sha256"]=sm.sha_file(support);_write(manifest,payload)
        lines_path=project/"script/lines.json";lines=json.loads(lines_path.read_text())
        lines["visual_shots"]=[
            {"shot_id":"primary","segment_id":"P-01","roll":"A_ROLL","motion_mode":"SOURCE",
             "visual_role":"explain","visual_focus":"Primary explanation","duration_weight":1},
            {"shot_id":"cutaway","segment_id":"P-01","roll":"B_ROLL","motion_mode":"SOURCE",
             "visual_role":"context","visual_focus":"Supplementary context","duration_weight":1},
            {"shot_id":"close","segment_id":"P-02","roll":"A_ROLL","motion_mode":"SOURCE",
             "visual_role":"explain","visual_focus":"Closing explanation"}]
        _write(lines_path,lines)
        mapping_path=project/ASSET_MAP_FILE;mapping=json.loads(mapping_path.read_text())
        mapping["mapping"].update({"primary":"support-01","close":"support-01"})
        _write(mapping_path,mapping)
        review_path=project/"receipts/script-review.json";review=json.loads(review_path.read_text())
        review["copy_sha256"]=copy_review.copy_fingerprint(project);_write(review_path,review)
        local=Path(temp)/"fixture.mp4";_fixture_visual(local,1080,1920)
        result=ss.import_local(project,root,local,provider="pexels_videos",provider_id="202",
              source_url="https://www.pexels.com/video/202/",author="TEST_FIXTURE_SYNTHETIC_SOURCE",
              license_id="Pexels-License",shot_id="cutaway",seconds=1.0)
        review_ref=_rights_fixture(project,result)
        ss.select_reviewed(project,root,result["asset_id"],"cutaway",1.0,review_ref)
        try:
            copy_review.require_if_brief_driven(project)
        except copy_review.CopyReviewRequired as exc:
            assert "STALE" in str(exc)
        else:
            raise AssertionError("selected B-roll must expire old copy review")
        review["copy_sha256"]=copy_review.copy_fingerprint(project);_write(review_path,review)
        converted=build(project,repo_root=root);write(converted,project)
        script=converted["script"]
        assert [row["asset_id"] for row in script["visual_shots"]]==["support-01",result["asset_id"],"support-01"]
        ss.validate_plan(project,root,script)
        assets=stage_assets(project,repo_root=root,blocked_error=ValueError,file_sha=sm.sha_file,
                            validate_rights=validate_declared_asset,rights_error_type=RightsError,write_json=_write)
        cfg={"account_slug":"x-superplay-1024","target":{"resolution":"1080x1920"}}
        narration={"duration_s":2.5,"lines":[{"line_id":"P-01","start":0.,"duration":2.},
                                            {"line_id":"P-02","start":2.,"duration":.5}],"voice_provider":"existing"}
        _write(project/"receipts/narration.json",{"schema":"contentops.m5-narration/v1",**narration})
        m5_production.stage_motion(project,cfg,script,require_copy_review=False,narration=narration)
        board=m5_storyboard_stage.stage_storyboard(project,cfg,script,narration,{},assets,
                     repo_root=root,blocked_error=ValueError,payload_sha256=m5_production._payload_sha256,
                     relative_label=lambda p:p.relative_to(root).as_posix(),write_json=_write,
                     align=lambda shots,rows:m5_storyboard_stage.align_shots_to_narration(shots,rows,blocked_error=ValueError))["storyboard"]
        assert board["shots"][1]["stock_review"]["asset_sha256"]==assets[result["asset_id"]]["sha256"]
        assert current_roll_authority(project,root,script)["cutaway"]["stock_review"]
        drift=json.loads(json.dumps(script));drift["lines"][0]["narration"]="Different projected context"
        try:
            ss.validate_plan(project,root,drift)
        except ValueError as exc:
            assert "PROJECTED_CUE_STALE" in str(exc)
        else:
            raise AssertionError("old authored selection cannot approve different projected content")


@test
def test_an_unapproved_brief_is_refused_before_anything_is_written():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, approved=False)
        _blocked(project, root, "NOT_APPROVED")
        assert not (project / "script" / "script.json").exists()
        print("[ok] an unapproved brief is refused")


@test
def test_unapproved_preview_conversion_is_explicit_and_does_not_claim_approval():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, approved=False, reviewed=False)
        result = build(project, repo_root=root, allow_unapproved_preview=True)
        assert result["preview_only"] is True
        receipt_path = write(result, project)["receipts/brief-to-m5.json"]
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        assert receipt["preview_only"] is True
        assert "unapproved" in receipt["note"]
        try:
            copy_review.require_if_brief_driven(project)
        except copy_review.CopyReviewRequired as blocked:
            assert "NOT_REVIEWED" in str(blocked), blocked
        else:
            raise AssertionError("preview conversion must not approve the copy")
        print("[ok] an unapproved brief converts only for local preview")


@test
def test_auto_producer_prepares_missing_m5_input_from_source_bound_brief():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, approved=False, reviewed=False)
        with mock.patch.object(produce_video, "ROOT", root):
            prepared = produce_video._prepare_brief_inputs(project, mode="AUTO")
        assert prepared["state"] == "PREPARED_FOR_LOCAL_PREVIEW"
        assert prepared["preview_only"] is True
        assert (project / "script" / "script.json").is_file()
        assert (project / "script" / "claims.json").is_file()
        assert copy_review.status(project)["state"] == "NOT_REVIEWED"
        print("[ok] AUTO prepares source-bound M5 input without approving copy")


@test
def test_auto_producer_records_a_brief_preparation_blocker():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, approved=False, reviewed=False)
        (project / ASSET_MAP_FILE).unlink()
        with mock.patch.object(produce_video, "ROOT", root):
            try:
                produce_video.produce(project, mode="AUTO")
            except produce_video.m5_production.M5Blocked as blocked:
                assert "ASSET_MAP_MISSING" in str(blocked)
            else:
                raise AssertionError("an unmapped visual placement must stay blocked")
        receipt = json.loads((project / "receipts" / "produce-video.json")
                             .read_text(encoding="utf-8"))
        assert receipt["state"] == "BLOCKED"
        assert receipt["rendered"] is False
        assert receipt["production_ready"] is False
        assert receipt["brief_preparation"]["state"] == "BLOCKED"
        print("[ok] AUTO records evidence and asset-map blockers before rendering")


@test
def test_an_unreviewed_copy_is_refused_at_the_m5_gate():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, reviewed=False)
        try:
            copy_review.require_if_brief_driven(project)
        except copy_review.CopyReviewRequired as blocked:
            assert "NOT_REVIEWED" in str(blocked), blocked
        else:
            raise AssertionError("an unreviewed router copy reached the gate")
        # Convert first, then review the final copy: that is the pipeline order.
        result = build(project, repo_root=root)
        write(result, project)
        _write(project / "receipts" / "script-review.json", {
            "schema": "contentops.copy-review/v1",
            "status": "APPROVED",
            "copy_sha256": copy_review.copy_fingerprint(project),
            "reviewer": "Founder",
            "opinion": "ok",
            "reviewed_at": "2026-11-04T00:00:00Z",
        })
        assert copy_review.require_if_brief_driven(project)["ok"]
        print("[ok] the copy review gate covers the converted copy")


@test
def test_missing_creator_grill_is_refused_at_the_m5_gate():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, reviewed=False, grilled=False)
        try:
            copy_review.require_if_brief_driven(project)
        except copy_review.CopyReviewRequired as blocked:
            assert "CREATOR_GRILL_REQUIRED" in str(blocked), blocked
        else:
            raise AssertionError("a router copy without creator-grill reached the gate")
        print("[ok] a router copy without creator-grill is refused at the M5 gate")


@test
def test_a_legacy_project_without_a_brief_is_not_gated():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, reviewed=False)
        (project / "00_brief" / "brief.json").unlink()
        assert copy_review.require_if_brief_driven(project) is None
        print("[ok] a legacy sample is not retroactively blocked")


@test
def test_a_factual_line_with_no_evidence_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        document = json.loads((project / "script" / "claim-map.json").read_text("utf-8"))
        document["claims"][0]["evidence"] = []
        _write(project / "script" / "claim-map.json", document)
        blocked = _blocked(project, root, "BRIDGE_BLOCKED")
        assert any("without SUPPORTED evidence" in item for item in blocked.blockers)
        print("[ok] a spoken fact without evidence is refused")


@test
def test_a_quote_that_is_not_in_the_document_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        document = json.loads((project / "script" / "claim-map.json").read_text("utf-8"))
        document["claims"][0]["text"] = "A sentence the source never wrote."
        _write(project / "script" / "claim-map.json", document)
        blocked = _blocked(project, root, "BRIDGE_BLOCKED")
        assert any("does not occur verbatim" in item for item in blocked.blockers), blocked.blockers
        print("[ok] an unverifiable quote is refused")


@test
def test_a_missing_source_permission_is_named_not_defaulted():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        (project / PERMISSIONS_FILE).unlink()
        _blocked(project, root, "SOURCE_PERMISSIONS_MISSING")
        _write(project / PERMISSIONS_FILE, {"schema": "contentops.source-permissions/v1",
                                            "permissions": {}})
        blocked = _blocked(project, root, "BRIDGE_BLOCKED")
        assert any("source permissions are missing for: E-01" in item
                   for item in blocked.blockers), blocked.blockers
        print("[ok] a missing permission is named, never guessed")


@test
def test_a_placement_with_no_asset_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        _write(project / ASSET_MAP_FILE, {"schema": "contentops.asset-map/v1",
                                          "mapping": {"P-01": "support-01"}})
        blocked = _blocked(project, root, "BRIDGE_BLOCKED")
        assert any("P-02" in item for item in blocked.blockers), blocked.blockers
        print("[ok] a picture nobody registered is a blocker")


@test
def test_an_asset_whose_digest_changed_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        (project / "assets" / "support.png").write_bytes(b"different")
        blocked = _blocked(project, root, "BRIDGE_BLOCKED")
        assert any("sha256 differs" in item for item in blocked.blockers), blocked.blockers
        print("[ok] an asset that changed after registration is refused")


@test
def test_the_conversion_grants_no_approval_and_publishes_nothing():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        result = build(project, repo_root=root)
        receipt = write(result, project)["receipts/brief-to-m5.json"]
        text = receipt.read_text(encoding="utf-8")
        assert "PENDING_FOUNDER_REVIEW" in text
        assert "publishes nothing" in text
        print("[ok] the bridge records no approval")


def main() -> int:
    failures = []
    for fn in TESTS:
        try:
            fn()
        except AssertionError as exc:
            failures.append((fn.__name__, str(exc)))
            print(f"[FAIL] {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append((fn.__name__, repr(exc)))
            print(f"[ERR ] {fn.__name__}: {exc!r}")
    if failures:
        print(f"\n{len(failures)} test(s) failed")
        return 1
    print(f"\nAll {len(TESTS)} brief-bridge tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
