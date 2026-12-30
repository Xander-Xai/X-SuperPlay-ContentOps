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



def _visual_plan(root, project):
    # Diagnostic fixture only: generated local artwork, no third-party download.
    from PIL import Image, ImageDraw
    lines_path = project / "script/lines.json"
    authored = json.loads(lines_path.read_text(encoding="utf-8"))
    assets_doc = {"schema": "contentops.m5-assets/v1", "assets": []}
    mapping = {"P-01": "own-diagram", "P-02": "own-diagram"}
    for name, color, media_type in (("own-diagram", "navy", "DIAGRAM"),
                                    ("support-diagram", "teal", "GENERATED_IMAGE")):
        target = project / "assets" / f"{name}.png"
        image = Image.new("RGB", (96, 64), color)
        ImageDraw.Draw(image).rectangle((12, 12, 40, 40), fill="white")
        image.save(target)
        assets_doc["assets"].append({"id": name, "repo_path": target.relative_to(root).as_posix(),
             "sha256": _sha(target.read_bytes()), "permission": "CREATED_BY_OWNER",
             "type": media_type, "generated": media_type.startswith("GENERATED"),
             "evidence_capable": False})
    visuals = [
        {"shot_id": "A1", "segment_id": "P-01", "asset_id": "own-diagram",
         "visual_role": "explain", "evidence_need": "explanation",
         "roll": "A_ROLL", "motion_mode": "SOURCE", "visual_focus": "main explanation"},
        {"shot_id": "B1", "segment_id": "P-01", "asset_id": "support-diagram",
         "visual_role": "context", "evidence_need": "explanation",
         "roll": "B_ROLL", "motion_mode": "SOURCE", "visual_focus": "auxiliary context"},
        {"shot_id": "A2", "segment_id": "P-02", "asset_id": "own-diagram",
         "visual_role": "explain", "evidence_need": "explanation",
         "roll": "A_ROLL", "motion_mode": "SOURCE", "visual_focus": "return to main explanation"},
    ]
    mapping.update({shot["shot_id"]: shot["asset_id"] for shot in visuals})
    authored["visual_shots"] = visuals
    authored["beats"][0].update(caption_zh="流程解释", caption_en="Process explained")
    _write(lines_path, authored)
    _write(project / ASSET_MAP_FILE, {"schema": "contentops.asset-map/v1", "mapping": mapping})
    _write(project / "sources/assets.json", assets_doc)
    return authored, assets_doc, mapping


@test
def test_authored_local_ab_roll_survives_daily_preparation_and_storyboard():
    from contentops.workflow.m5_storyboard_stage import stage_storyboard, align_shots_to_narration
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, approved=False, reviewed=False)
        authored, inventory, _ = _visual_plan(root, project)
        with mock.patch.object(produce_video, "ROOT", root):
            prepared = produce_video._prepare_brief_inputs(project, mode="AUTO")
        assert prepared["state"] == "PREPARED_FOR_LOCAL_PREVIEW"
        script = json.loads((project / "script/script.json").read_text(encoding="utf-8"))
        assert script["visual_shots"] == authored["visual_shots"], script
        assert script["lines"][0]["caption_zh"] == "流程解释"
        assert script["lines"][0]["caption_en"] == "Process explained"
        assert script["lines"][0]["narration"] == BEAT_TEXT
        from functools import partial
        narration = {"duration_s": 3.0, "lines": [{"line_id": "P-01", "start": 0, "duration": 2},
                                                   {"line_id": "P-02", "start": 2, "duration": 1}]}
        inputs = {row["id"]: row for row in inventory["assets"]}
        stage_storyboard(project, {"motion": {}, "target": {"resolution": "96x64"}}, script,
                         narration, {}, inputs, repo_root=root, blocked_error=RuntimeError,
                         payload_sha256=lambda value: _sha(json.dumps(value).encode()),
                         relative_label=lambda path: path.relative_to(root).as_posix(),
                         write_json=_write, align=partial(align_shots_to_narration, blocked_error=RuntimeError))
        board = json.loads((project / "script/storyboard.json").read_text(encoding="utf-8"))
        assert [s["asset_id"] for s in board["shots"]] == ["own-diagram", "support-diagram", "own-diagram"], board
        assert len(board["shots"]) == 3
        assert [s["duration"] for s in board["shots"]] == [1., 1., 1.]
        assert copy_review.status(project)["state"] == "NOT_REVIEWED"
        print("[ok] daily AUTO preserves the three authored visual files and captions; no approval")


@test
def test_authored_visual_map_and_proof_cannot_be_silently_replaced():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        authored, inventory, mapping = _visual_plan(root, project)
        path = project / "script/lines.json"
        bad = authored["visual_shots"][1]
        original = dict(bad)
        for fields in ({"asset_id": "own-diagram"},
                       {"visual_role": "proof", "evidence_need": "direct_observation", "evidence_ref": "E-01"},
                       {"source_time_range": [0, 1]}):
            bad.clear(); bad.update(original); bad.update(fields)
            _write(path, authored)
            try:
                build(project, repo_root=root)
            except BridgeBlocked:
                pass
            else:
                raise AssertionError(f"authored placement silently ignored: {fields}")
        bad.clear(); bad.update(original)
        _write(path, authored)
        visual_file = project / "assets/support-diagram.png"
        visual_file.write_bytes(b"changed after review")
        try:
            build(project, repo_root=root)
        except BridgeBlocked:
            pass
        else:
            raise AssertionError("stale supporting asset was accepted")
        print("[ok] mismatched map, generated proof, unsupported source trim and stale asset fail closed")



@test
def test_direct_m5_proof_still_requires_real_evidence_when_annotation_absent():
    from contentops.workflow.contract import WorkflowError
    from contentops.workflow.visual_route import require_authored_shots
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        authored, inventory, _ = _visual_plan(root, project)
        assets = {row["id"]: row for row in inventory["assets"]}
        script = {"lines": [{"id": "P-01", "claim": "C-01"}], "visual_shots": [
           {"shot_id": "B1", "segment_id": "P-01", "asset_id": "support-diagram",
            "visual_role": "proof", "evidence_ref": "E-01"}]}
        try:
            require_authored_shots(script, assets, project, root)
        except WorkflowError:
            pass
        else:
            raise AssertionError("generated proof accepted without an evidence_need annotation")
        # Known stock manifest type/path, even if caller labels the asset as a capture.
        assets["support-diagram"].update(type="SCREENSHOT", generated=False,
             evidence_capable=True, origin="STOCK_PROVIDER", stock_provider_id="fixture-only")
        try:
            require_authored_shots(script, assets, project, root)
        except WorkflowError:
            pass
        else:
            raise AssertionError("stock proof accepted without an evidence_need annotation")
        print("[ok] direct M5 generated or stock proof cannot pass by omitting the annotation")



@test
def test_existing_project_cannot_render_its_previous_authored_visual_list():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, approved=False, reviewed=False)
        authored, inventory, mapping = _visual_plan(root, project)
        with mock.patch.object(produce_video, "ROOT", root):
            produce_video._prepare_brief_inputs(project, mode="AUTO")
            projected = project / "script/script.json"
            before = projected.read_bytes()
            authored["visual_shots"][1]["visual_focus"] = "changed visual purpose"
            _write(project / "script/lines.json", authored)
            try:
                produce_video._prepare_brief_inputs(project, mode="AUTO")
            except produce_video.m5_production.M5Blocked as exc:
                assert "VISUAL_PLAN_STALE" in str(exc), exc
            else:
                raise AssertionError("stale authored visual plan was ignored")
            assert projected.read_bytes() == before, "do not overwrite prior reviewed projection"
        print("[ok] a changed authored plan blocks instead of silently reusing old M5 bytes")



@test
def test_unannotated_raw_recording_and_known_byte_alias_are_not_displayable():
    from contentops.workflow.contract import WorkflowError
    from contentops.workflow.visual_route import require_authored_shots
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        _, inventory, _ = _visual_plan(root, project)
        assets = {row["id"]: row for row in inventory["assets"]}
        raw = assets["support-diagram"]
        raw.update(origin="SELF_CAPTURED", crop=[0, 0, 20, 20],
                   usage_scope="EVIDENCE_REVIEW_REQUIRED", type="SCREEN_RECORDING")
        assets["alias"] = {**assets["own-diagram"], "id": "alias", "sha256": raw["sha256"]}
        for aid in ("support-diagram", "alias"):
            row = {"shot_id": "B1", "segment_id": "P-01", "asset_id": aid, "visual_role": "explain"}
            try:
                require_authored_shots({"lines": [{"id": "P-01"}], "visual_shots": [row]}, assets, project, root)
            except WorkflowError as blocked:
                assert blocked.code == "RECORDING_DERIVATIVE_REVIEW_REQUIRED", blocked
            else:
                raise AssertionError("raw capture escaped the display gate by dropping evidence_need")
        print("[ok] raw recording and known byte alias fail independently of annotation")


@test
def test_direct_typed_proof_must_link_current_claim_and_asset():
    from contentops.workflow.contract import WorkflowError
    from contentops.workflow.visual_route import require_authored_shots
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        _, inventory, _ = _visual_plan(root, project)
        assets = {row["id"]: row for row in inventory["assets"]}
        capture = assets["own-diagram"]
        capture.update(type="REAL_SCREENSHOT", evidence_capable=True, generated=False, source_ref="E-01")
        _write(project / "script/claims.json", {"schema": "contentops.claim-ledger/v1", "claims": [
            {"id": "C-01", "artifacts": ["E-01"]}]})
        row = {"shot_id": "A1", "segment_id": "P-01", "asset_id": "own-diagram",
               "roll": "A_ROLL", "motion_mode": "SOURCE", "visual_role": "proof",
               "evidence_need": "direct_observation", "evidence_ref": "unrelated"}
        script = {"lines": [{"id": "P-01", "claim": "C-01"}], "visual_shots": [row]}
        try:
            require_authored_shots(script, assets, project, root)
        except WorkflowError as blocked:
            assert blocked.code == "VISUAL_EVIDENCE_REFERENCE_MISMATCH", blocked
        else:
            raise AssertionError("typed proof used an unrelated reference")
        row["evidence_ref"] = "E-01"
        require_authored_shots(script, assets, project, root)
        capture["source_ref"] = "E-02"
        try:
            require_authored_shots(script, assets, project, root)
        except WorkflowError as blocked:
            assert blocked.code == "VISUAL_EVIDENCE_REFERENCE_MISMATCH", blocked
        else:
            raise AssertionError("proof visual was not linked to the current cue/source")
        print("[ok] typed proof requires both the current claim and matching visual link")


@test
def test_deleted_bridge_receipt_cannot_enable_old_visual_list():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, approved=False, reviewed=False)
        authored, _, _ = _visual_plan(root, project)
        with mock.patch.object(produce_video, "ROOT", root):
            produce_video._prepare_brief_inputs(project, mode="AUTO")
            receipt = project / "receipts/brief-to-m5.json"
            receipt.unlink()
            authored["visual_shots"][1]["visual_focus"] = "changed after missing receipt"
            _write(project / "script/lines.json", authored)
            try:
                produce_video._prepare_brief_inputs(project, mode="AUTO")
            except produce_video.m5_production.M5Blocked as exc:
                assert "VISUAL_PLAN_STALE" in str(exc), exc
            else:
                raise AssertionError("removed bridge receipt bypassed current authoring checks")
        print("[ok] missing bridge receipt cannot authorize a stale authored plan")



@test
def test_bilingual_transcript_fields_are_preserved_and_joined_for_caption_stage():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, approved=False, reviewed=False)
        path = project / "script/lines.json"
        authored = json.loads(path.read_text(encoding="utf-8"))
        authored["caption_transcript_source"] = "zh_narration"
        for beat in authored["beats"]:
            beat.update(caption_zh="短中文", caption_en="Short English",
                        caption_transcript_en="Actual full manual transcript example")
        _write(path, authored)
        with mock.patch.object(produce_video, "ROOT", root):
            produce_video._prepare_brief_inputs(project, mode="AUTO")
        script = json.loads((project / "script/script.json").read_text(encoding="utf-8"))
        assert script["caption_transcript_source"] == "zh_narration"
        for beat, projected in zip(authored["beats"], script["lines"]):
            assert projected["narration"] == beat["text"]
            assert projected["caption"] == "短中文 / Short English"
            assert projected["caption_transcript_en"] == beat["caption_transcript_en"]
        authored["beats"][0]["caption_en"] = "New English"
        _write(path, authored)
        with mock.patch.object(produce_video, "ROOT", root):
            try:
                produce_video._prepare_brief_inputs(project, mode="AUTO")
            except produce_video.m5_production.M5Blocked as exc:
                assert "VISUAL_PLAN_STALE" in str(exc), exc
            else:
                raise AssertionError("single-shot bilingual caption edit kept stale script")
        print("[ok] full author transcript, bilingual combined caption and stale single-shot safeguard")



@test
def test_actual_storyboard_refuses_unannotated_final_motion_substitution():
    from contentops.workflow.m5_storyboard_stage import (stage_storyboard, align_shots_to_narration, planned_visual_slots)
    from functools import partial
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        _, inventory, _ = _visual_plan(root, project)
        assets = {row["id"]: row for row in inventory["assets"]}
        assets["own-diagram"].update(type="REAL_SCREENSHOT", evidence_capable=True)
        replacement = assets["support-diagram"]
        narration = {"duration_s": 1, "lines": [{"line_id": "P-01", "start": 0, "duration": 1}]}
        digest = lambda value: _sha(json.dumps(value).encode())
        for role, fields in (("proof", {}), ("explain", {"origin": "STOCK_PROVIDER"})):
            script = {"lines": [{"id": "P-01", "narration": "test", "caption": "test",
                                  "asset_id": "own-diagram", "visual_role": role, "evidence_ref": "E-01"}]}
            replacement.update(fields)
            slots = planned_visual_slots(script, narration, blocked_error=RuntimeError)
            timeline = digest({"slots": slots, "narration_lines": narration["lines"],
                               "duration_s": narration["duration_s"]})
            _write(project / "receipts/motion-stage.json", {"state": "OK", "script_sha256": digest(script),
                   "narration_timeline_sha256": timeline,
                   "shots": [{"placement_id": "P-01", "asset_id": "support-diagram"}]})
            try:
                stage_storyboard(project, {"motion": {}, "target": {"resolution": "96x64"}}, script,
                    narration, {}, assets, repo_root=root, blocked_error=RuntimeError,
                    payload_sha256=digest, relative_label=lambda p: p.relative_to(root).as_posix(),
                    write_json=_write, align=partial(align_shots_to_narration, blocked_error=RuntimeError))
            except RuntimeError as blocked:
                assert ("VISUAL_EVIDENCE_REQUIRED" in str(blocked) or
                        "STOCK_PLACEMENT_REVIEW_REQUIRED" in str(blocked)), blocked
            else:
                raise AssertionError("final actual motion selection bypassed the source visual guard")
        print("[ok] actual storyboard refuses generated proof or known stock even when replaced by motion")


@test
def test_raw_refresh_cannot_discard_explicit_author_fields():
    import types
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, approved=False, reviewed=False)
        _visual_plan(root, project)
        authored = project / "script/lines.json"
        original = authored.read_bytes()
        _write(project / "receipts/raw-inputs.json", {})
        _write(project / "00_brief/evidence-pack.json", {"fixture": True})
        scope = mock.Mock()
        consumer = mock.Mock(side_effect=AssertionError("raw consumer attempted to rewrite authored data"))
        with mock.patch.object(produce_video, "ROOT", root), \
             mock.patch.dict(sys.modules, {"raw_video_inputs": types.SimpleNamespace(bind_existing_source_scope=scope)}), \
             mock.patch("contentops.script.build", consumer):
            try:
                produce_video._prepare_brief_inputs(project, mode="AUTO")
            except produce_video.m5_production.M5Blocked as exc:
                assert "VISUAL_PLAN_STALE" in str(exc), exc
            else:
                raise AssertionError("raw refresh ignored explicit authorship")
        scope.assert_not_called()
        consumer.assert_not_called()
        assert authored.read_bytes() == original
        print("[ok] fresh-project raw refresh preserves explicit authored visual/caption files before re-drafting")



@test
def test_reviewed_caption_text_is_not_silently_rewritten():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        path = project / "script/lines.json"
        authored = json.loads(path.read_text(encoding="utf-8"))
        beat = authored["beats"][0]
        original = dict(beat)
        for fields in ({"caption_zh": "中文", "caption_en": "English", "caption": "different author text"},
                       {"caption_zh": "中文"}):
            beat.clear(); beat.update(original); beat.update(fields)
            _write(path, authored)
            try:
                build(project, repo_root=root)
            except BridgeBlocked as blocked:
                assert blocked.code == "SCRIPT_CUE_REVIEW_BLOCKED", blocked
            else:
                raise AssertionError("inconsistent authored caption was silently changed")
        print("[ok] conflicting caption or unsigned single-language exception is refused")



@test
def test_animate_cannot_name_the_same_static_material_as_its_derivative():
    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp)
        authored, _, _ = _visual_plan(root, project)
        authored["visual_shots"][0].update(motion_mode="ANIMATE", motion_asset_id="own-diagram")
        _write(project / "script/lines.json", authored)
        try:
            build(project, repo_root=root)
        except BridgeBlocked:
            pass
        else:
            raise AssertionError("a static SOURCE was falsely relabelled as an animation derivative")
        print("[ok] ANIMATE cannot silently name the same static source")


@test
def test_implicit_bridge_director_variation_reaches_measured_storyboard():
    from contentops.media.storyboard_adapter import build_shots

    with tempfile.TemporaryDirectory() as temp:
        root, project = _project(temp, approved=False, reviewed=False)
        path = project / "script/lines.json"
        authored = json.loads(path.read_text(encoding="utf-8"))
        for idx, beat in enumerate(authored["beats"]):
            beat["visual_focus"] = f"focus {idx}"
            beat["variation"] = f"show different evidence {idx}"
        _write(path, authored)
        with mock.patch.object(produce_video, "ROOT", root):
            produce_video._prepare_brief_inputs(project, mode="AUTO")
        script = json.loads((project / "script/script.json").read_text(encoding="utf-8"))
        lines = script["lines"]
        assert [row.get("variation") for row in lines] == [b["variation"] for b in authored["beats"]]
        assets = {line["asset_id"]: {"repo_path": "projects/e2e/assets/support.png", "type": "image"}
                  for line in lines}
        shots = build_shots(lines=lines,
                            narration_lines=[{"start": i, "duration": 1}
                                             for i in range(len(lines))],
                            assets=assets, repo_root=root)
        assert [row["variation"] for row in shots] == [b["variation"] for b in authored["beats"]]
        assert [row["visual_focus"] for row in shots] == [b["visual_focus"] for b in authored["beats"]]
        assert [row["duration"] for row in shots] == [1.0] * len(lines)
        print("[ok] single-placement author variation preserved through daily bridge and measured storyboard")


@test
def test_forecast_failure_plan_follows_a_required_capture_not_permission_alone():
    """EXPLANATORY + ALLOWED_CROPPED has no required capture to degrade for.

    A missing authoritative source stays BLOCKED/change_claim; only an
    EVIDENCE_LED account whose required screen_recording is still missing is
    DEGRADED/degrade_and_declare.
    """
    from contentops.routing.account_profile import load_profile
    from contentops.routing.brief import forecast_document
    from contentops.workflow.human_forecast import forecast_verdict

    explanatory = load_profile(ROOT, "x-superplay-future-intelligence")
    evidence_led = load_profile(ROOT, "x-superplay-1024")
    assert explanatory.evidence_mode == "EXPLANATORY"
    assert explanatory.manual_recording == "ALLOWED_CROPPED"
    assert evidence_led.evidence_mode == "EVIDENCE_LED"
    assert evidence_led.manual_recording == "ALLOWED_CROPPED"

    explanatory_missing = forecast_document(
        topic_id="T-FORECAST-EXPLANATORY",
        profile=explanatory,
        verification_status="verification_required",
        has_primary_source=False,
        assessment_basis="no authoritative source has been collected yet")
    assert [item["kind"] for item in explanatory_missing["evidence"]
            if item["required"]] == ["authoritative_source"]
    assert explanatory_missing["failure_plan"] == "change_claim"
    assert "degrade_note" not in explanatory_missing
    assert forecast_verdict(explanatory_missing) == "BLOCKED"

    led_missing_capture = forecast_document(
        topic_id="T-FORECAST-EVIDENCE-LED",
        profile=evidence_led,
        verification_status="primary_artifact",
        has_primary_source=True,
        assessment_basis="the authoritative source exists; the required recording does not")
    assert any(item["kind"] == "screen_recording" and item["required"]
               and not item["available"] for item in led_missing_capture["evidence"])
    assert led_missing_capture["failure_plan"] == "degrade_and_declare"
    assert led_missing_capture.get("degrade_note")
    assert forecast_verdict(led_missing_capture) == "DEGRADED"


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
