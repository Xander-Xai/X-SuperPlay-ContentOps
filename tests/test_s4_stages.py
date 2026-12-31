"""S4 workflow stage policies: audience, duration, strategy, platform, delivery, visual.

Run: python tests/test_s4_stages.py
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.workflow import audience, capture_plan, copy_strategy, delivery, duration, platform, visual_route  # noqa: E402
from contentops.workflow.contract import WorkflowError  # noqa: E402

from process_utils import hidden_run  # noqa: E402

import design_router  # noqa: E402
import workflow_docs  # noqa: E402


def _raises(code, fn):
    try:
        fn()
    except WorkflowError as exc:
        assert exc.code == code, f"expected {code}, got {exc.code}: {exc}"
        return
    raise AssertionError(f"expected WorkflowError {code}")


def test_audience_is_derived_and_fails_closed():
    account = {"account_id": "x-1", "profile": {"audience_segment": "operator", "language": "zh-CN"}}
    brief = {"intent": {"topic": "如何做权利审计", "evidence_status": "verification_required"}}
    record = audience.validate_audience(audience.plan_audience(account, brief))
    assert record["segment"] == "operator"
    assert record["evidence_need"] == "direct_observation"
    assert record["production_ready"] is False
    _raises("AUDIENCE_SEGMENT_UNKNOWN",
            lambda: audience.plan_audience({"profile": {"audience_segment": "alien"}}, brief))
    _raises("AUDIENCE_TOPIC_MISSING",
            lambda: audience.plan_audience(account, {"intent": {}}))


def test_duration_divides_within_bounds_and_refuses_impossible_budgets():
    plan = duration.validate_duration(duration.plan_duration(40, 7))
    assert abs(sum(s["duration_s"] for s in plan["shots"]) - 40) < 0.002
    _raises("DURATION_UNSATISFIABLE", lambda: duration.plan_duration(5, 10))
    _raises("DURATION_UNSATISFIABLE", lambda: duration.plan_duration(500, 5))
    bad = dict(plan)
    bad["target_s"] = 41
    _raises("DURATION_SUM", lambda: duration.validate_duration(bad))


def test_copy_strategy_never_concludes_before_verification():
    assert copy_strategy.choose_strategy("HOTSPOT_DISCOVERY", "verification_required")["strategy"] == "news_brief"
    assert copy_strategy.choose_strategy("USER_TOPIC", "verification_required")["strategy"] == "tutorial"
    assert copy_strategy.choose_strategy("USER_TOPIC", "verified", has_real_material=True)["strategy"] == "case_study"
    assert copy_strategy.choose_strategy("USER_TOPIC", "verified")["strategy"] == "evidence_walkthrough"
    _raises("COPY_ROUTE_UNKNOWN", lambda: copy_strategy.choose_strategy("SOMEWHERE", "verified"))
    _raises("COPY_EVIDENCE_UNKNOWN", lambda: copy_strategy.choose_strategy("USER_TOPIC", "probably"))


def test_platform_constraints_are_local_and_refuse_mismatch():
    c = platform.constraints_for("douyin")
    assert c["aspect_ratio"] == "9:16"
    assert platform.validate_target({"aspect_ratio": "9:16", "duration_target_sec": 40}, c)["duration_target_sec"] == 40
    _raises("PLATFORM_UNKNOWN", lambda: platform.constraints_for("myspace"))
    _raises("PLATFORM_ASPECT_MISMATCH",
            lambda: platform.validate_target({"aspect_ratio": "16:9", "duration_target_sec": 40}, c))
    _raises("PLATFORM_DURATION",
            lambda: platform.validate_target({"aspect_ratio": "9:16", "duration_target_sec": 9999}, c))


def test_delivery_starts_awaiting_review_and_grants_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        package = Path(tmp) / "package.zip"
        package.write_bytes(b"package")
        manifest = delivery.build_manifest("p", package, platform="douyin")
        assert manifest["status"] == "AWAITING_MANUAL_REVIEW"
        assert manifest["publish_authorized"] is False and manifest["production_ready"] is False
        delivery.validate_manifest(manifest)
        _raises("DELIVERY_REVIEW_RECEIPT",
                lambda: delivery.build_manifest("p", package, platform="douyin", reviewer="owner"))
        reviewed = delivery.build_manifest("p", package, platform="douyin",
                                           reviewer="owner", review_receipt="receipts/review.json")
        assert reviewed["status"] == "REVIEWED"
        recorded = delivery.record_reported_publication(reviewed, "https://example.invalid/post/1")
        assert recorded["publication_state"] == "REPORTED_PUBLISHED"
        assert recorded["publish_authorized"] is False
        _raises("DELIVERY_NOT_REVIEWED",
                lambda: delivery.record_reported_publication(manifest, "https://example.invalid/post/1"))


def test_visual_route_refuses_generated_evidence():
    observed = visual_route.validate_visual_route(visual_route.choose_visual_route({
        "beat_id": "b1", "evidence_need": "direct_observation",
        "available": ["SCREENSHOT"], "rights_ok": True,
    }))
    assert observed["route"] == "SCREENSHOT" and observed["evidence_capable"] is True
    _raises("VISUAL_EVIDENCE_REQUIRED", lambda: visual_route.choose_visual_route({
        "beat_id": "b2", "evidence_need": "direct_observation",
        "available": ["GENERATED_SUPPORT"], "rights_ok": True,
    }))
    generated = visual_route.choose_visual_route({
        "beat_id": "b3", "evidence_need": "explanation",
        "available": ["GENERATED_SUPPORT"], "rights_ok": True,
    })
    assert generated["evidence_capable"] is False
    _raises("VISUAL_GENERATED_EVIDENCE", lambda: visual_route.validate_visual_route(
        {**generated, "evidence_capable": True}))


def test_design_router_refuses_automation_approval_and_builds_a_plan():
    from contentops.routing.brief import content_digest

    account = {"account_id": "x-1", "profile": {"audience_segment": "operator", "language": "zh-CN"}}

    # Legacy briefs with a bare approval_status/approved_by and no bound approval
    # block must fail closed, regardless of who the legacy field names.
    for approved_by in ("automation", "owner"):
        legacy = {
            "brief_id": "BRIEF-1",
            "intent": {"topic": "权利审计", "evidence_status": "verification_required",
                       "approval_status": "approved", "approved_by": approved_by},
        }
        _raises("BRIEF_NOT_APPROVED",
                lambda b=legacy: design_router.build_design(
                    brief=b, account=account, platform="douyin",
                    target_sec=40, line_count=7))

    def bound_brief(actor_kind, reviewer):
        brief = {
            "brief_id": "BRIEF-1",
            "intent": {"topic": "权利审计", "evidence_status": "verification_required",
                       "approval_status": "approved"},
            # S0 deliverables (Issue #550 T8): required before an approval binds.
            "hook_formula": "contrarian",
            "title": "权利审计：先看边界再开工",
            "cover": {"main_text": "权利没清就别开工",
                      "conflict_line": "一份可以逐项核对的清单"},
        }
        digest = content_digest(brief)
        brief["intent"]["route_context"] = {"detail": {"approval": {
            "actor_kind": actor_kind, "reviewer": reviewer, "content_digest": digest}}}
        return brief

    automation = bound_brief("automation", "automation")
    _raises("BRIEF_AUTOMATION_APPROVAL",
            lambda: design_router.build_design(brief=automation, account=account, platform="douyin",
                                               target_sec=40, line_count=7))

    human = bound_brief("human", "owner")
    plan = design_router.build_design(brief=human, account=account, platform="douyin",
                                      target_sec=40, line_count=7)
    assert plan["schema"] == design_router.SCHEMA
    assert plan["audience"]["segment"] == "operator"
    assert plan["copy_strategy"]["strategy"] == "tutorial"
    assert plan["production_ready"] is False

    stale = bound_brief("human", "owner")
    stale["intent"]["topic"] = "修改过的话题"
    _raises("BRIEF_NOT_APPROVED",
            lambda: design_router.build_design(brief=stale, account=account, platform="douyin",
                                               target_sec=40, line_count=7))


def test_workflow_docs_render_the_contract():
    data = workflow_docs.as_dict()
    ids = [stage["id"] for stage in data["stages"]]
    assert ids[0] == "brief" and ids[-1] == "delivery"
    text = workflow_docs.as_markdown()
    assert "| 1 | `brief` |" in text
    assert "contentops.copy-to-video/v1" in text
    assert "contentops.copy-to-graphic/v1" in text


def test_make_content_visual_advice_real_cli_without_elevating_gates():
    # A small generated test fixture exercises declared metadata, not a real author attestation.
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        project = base / "workspace" / "review"
        (project / "script").mkdir(parents=True)
        (project / "sources").mkdir()
        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jVh8AAAAASUVORK5CYII=")
        rows = []
        for name, kind, data in (("screen.png", "REAL_SCREENSHOT", png),
                                 ("attention.png", "DIAGRAM", png),
                                 ("observed.txt", "REAL_DOCUMENT", b"limit=20")):
            path = project / "sources" / name
            path.write_bytes(data)
            rows.append({"id": name, "type": kind, "repo_path": path.relative_to(base).as_posix(),
                         "sha256": hashlib.sha256(data).hexdigest(), "permission": "CREATED_BY_OWNER",
                         "evidence_capable": kind in {"REAL_SCREENSHOT", "REAL_DOCUMENT"}})
        manifest = project / "sources/assets.json"
        script = project / "script/script.json"
        def manifest_with(items):
            manifest.write_text(json.dumps({"schema": "contentops.m5-assets/v1", "assets": items}), encoding="utf-8")
        def beats(*items):
            script.write_text(json.dumps({"lines": [{"id": "l1"}], "visual_shots": list(items)}), encoding="utf-8")
        def snapshot():
            return {p.relative_to(project): p.read_bytes() for p in project.rglob("*") if p.is_file()}
        def review(advice=True):
            before = snapshot()
            args = [sys.executable, "-B", str(ROOT / "scripts/make_content.py"), "check",
                    "--project", "projects/_local/review"] + (["--visual-advice"] if advice else [])
            proc = hidden_run(args, text=False, timeout=35, env={
                **os.environ, "CONTENTOPS_OUTPUT_ROOT": tmp, "PYTHONIOENCODING": "cp1252"})
            assert proc.returncode == 4, (proc.returncode, proc.stderr)
            report = json.loads(proc.stdout.decode("utf-8"))
            assert report["ok"] is False and report["publish_authorized"] is False
            assert snapshot() == before
            return report
        manifest_with(rows)
        observed = dict(shot_id="git", evidence_need="direct_observation",
                        candidate_asset_ids=["attention.png", "screen.png"])
        explained = dict(shot_id="attention", evidence_need="explanation",
                         candidate_asset_ids=["unavailable.mp4", "screen.png", "attention.png"])
        authored = {**observed, "asset_id": "observed.txt"}
        beats(observed, explained, authored)
        old = review(False)
        now = review()
        assert "visual_advice" not in old and old["gates"] == now["gates"]
        hint = now["visual_advice"]
        assert hint["state"] == "ADVISORY_ONLY" and hint["production_ready"] is False
        assert [(i["route"], i["selection"]) for i in hint["shots"]] == [
            ("SCREENSHOT", "SUGGESTED"), ("DIAGRAM", "SUGGESTED"), ("DOCUMENT", "AUTHORED")]
        assert hint["rights_state"] == "NOT_VERIFIED_FOR_PUBLICATION"
        # Answers should keep a real file visible when a mechanism correctly defaults to a diagram.
        # All rows have already passed the same beat/file/digest/rights filtering. Unknown files
        # and a generated picture rejected for an observation are not alternative choices.
        assert hint["shots"][1]["other_eligible_materials"] == [
            {"asset_id": "screen.png", "route": "SCREENSHOT"}]
        assert "other_eligible_materials" not in hint["shots"][0]
        assert "other_eligible_materials" not in hint["shots"][2]
        illustration = dict(rows[1], id="illustration.png", type="GENERATED_IMAGE",
                            generated=True, evidence_capable=False)
        manifest_with(rows + [illustration])
        beats({**explained, "candidate_asset_ids": ["screen.png","illustration.png","screen.png"]})
        suggestions = review()["visual_advice"]["shots"][0]
        assert suggestions["asset_id"] == "illustration.png"
        assert suggestions["other_eligible_materials"] == [{"asset_id":"screen.png","route":"SCREENSHOT"}]
        # An explicit nominated real original is binding, even if options are also supplied.
        beats({**explained, "asset_id":"screen.png", "candidate_asset_ids":["illustration.png"]})
        selected = review()["visual_advice"]["shots"][0]
        assert (selected["selection"],selected["route"]) == ("AUTHORED","SCREENSHOT")
        assert "other_eligible_materials" not in selected
        beats({**observed, "candidate_asset_ids":["illustration.png","screen.png"]})
        assert "other_eligible_materials" not in review()["visual_advice"]["shots"][0]
        manifest_with(rows)
        beats({**observed, "asset_id": "attention.png", "rights_ok": True, "available": ["SCREENSHOT"]})
        assert review()["visual_advice"]["reason"] == "VISUAL_EVIDENCE_REQUIRED"
        beats(authored)
        manifest_with(rows[:-1] + [{**rows[-1], "usage_scope": "CLAIM_VERIFICATION_ONLY",
                                   "evidence_use":"CLAIM_VERIFICATION", "evidence_capable": True}])
        assert review()["visual_advice"]["reason"] == "VISUAL_EVIDENCE_ONLY"
        unchecked = dict(rows[-1])
        del unchecked["evidence_capable"]
        manifest_with(rows[:-1] + [unchecked])
        assert review()["visual_advice"]["reason"] == "VISUAL_EVIDENCE_REQUIRED"
        manifest_with(rows[:-1] + [{**rows[-1], "permission": "UNKNOWN"}])
        assert review()["visual_advice"]["reason"] == "VISUAL_RIGHTS_MISSING"
        manifest_with(rows)
        (project / "sources/observed.txt").write_bytes(b"changed")
        assert review()["visual_advice"]["reason"] == "VISUAL_ASSET_STALE"
        # Importing a real selected local file creates a preview receipt, not a distribution licence
        # or a factual source. Do not tell the creator to merely relabel the verified import.
        from contentops.media.local_assets import import_local_assets
        local = base / "selected"; local.mkdir()
        (local / "illustration.png").write_bytes(png + b"unique local preview")
        from unittest.mock import patch
        with patch.dict(os.environ, {"CONTENTOPS_OUTPUT_ROOT": tmp}):
            import_local_assets(local, project, repo_root=base)
        imported = next(a for a in json.loads(manifest.read_text())["assets"]
                        if a.get("permission") == "USER_PROVIDED_LOCAL")
        for need in ("explanation", "direct_observation"):
            beats({"shot_id": "local", "evidence_need": need, "asset_id": imported["id"]})
            blocked = review()["visual_advice"]
            assert blocked["state"] == "BLOCKED" and blocked["reason"] == "VISUAL_LOCAL_PREVIEW_ONLY"
            assert blocked["shots"] == [] and blocked["publish_authorized"] is False
        # The editor's advice must honor the production prohibition on showing sources.
        def one(beat):
            beats(beat)
            return review()["visual_advice"]
        for flags in ({"media_use_authorized": False}, {"usage_scope": "CLAIM_VERIFICATION_ONLY"}):
            manifest_with(rows + [dict(rows[0], id="private-ref", **flags)])
            r = one({**explained, "candidate_asset_ids": ["private-ref", "attention.png"]})
            assert r["shots"][0]["asset_id"] == "attention.png"
            assert "other_eligible_materials" not in r["shots"][0]
            assert one({**explained, "asset_id": "private-ref"})["reason"] == "VISUAL_EVIDENCE_ONLY"
        for selector in ({"asset_id":"attention.png"},{"candidate_asset_ids":["attention.png"]}):
            assert one({**explained, "visual_role":"proof", **selector})["reason"] == "VISUAL_EVIDENCE_REQUIRED"
        manifest_with(rows + [dict(imported, type="DIAGRAM"), dict(rows[0], id="typo", type=[])])
        r = one({**explained, "candidate_asset_ids":[imported["id"], "typo", "attention.png"]})
        assert r["state"] == "ADVISORY_ONLY"
        assert r["shots"][0]["asset_id"] == "attention.png" and "other_eligible_materials" not in r["shots"][0]
        assert one({**explained, "asset_id":imported["id"]})["reason"] == "VISUAL_LOCAL_PREVIEW_INVALID"
        manifest_with(rows + [imported])
        receipt = project / "receipts/user-assets-import.json"
        original_receipt = receipt.read_bytes()
        doc = json.loads(original_receipt)
        receipt.write_text(json.dumps({**doc, "assets":None}), encoding="utf-8")
        check = one({**explained, "candidate_asset_ids":[imported["id"],"attention.png"]})
        assert check["shots"][0]["asset_id"] == "attention.png"
        receipt.write_bytes(original_receipt)
        # Boundary failure is tested in memory; never follow or read a foreign receipt.
        from contentops.workflow import shared_copy, visual_route
        calls = []
        real_inside = shared_copy.inside
        def restricted(project_root, ref, *args, **kwargs):
            if str(ref) == "receipts/user-assets-import.json":
                calls.append("refused")
                raise ValueError("receipt unavailable")
            return real_inside(project_root, ref, *args, **kwargs)
        with patch.dict(os.environ, {"CONTENTOPS_OUTPUT_ROOT":tmp}), patch.object(shared_copy,"inside",side_effect=restricted), patch(
                "contentops.media.local_assets.is_valid_local_preview_asset") as reread:
            beats({**explained,"asset_id":imported["id"]})
            assert visual_route.storyboard_advice(project, base)["state"] == "BLOCKED"
            assert calls and not reread.called
        # A changed file cannot be reported as a verified local import.
        (base / imported["repo_path"]).write_bytes(b"changed local preview")
        assert review()["visual_advice"]["reason"] != "VISUAL_LOCAL_PREVIEW_ONLY"


def test_local_preview_alias_needs_exact_review_before_use():
    from contentops.media.local_assets import import_local_assets
    from contentops.media.rights_gate import RightsError, validate_declared_asset
    from contentops.workflow.m5_asset_stage import stage_assets
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = root / "workspace" / "project"
        (project / "sources").mkdir(parents=True)
        selected = root / "selected"
        selected.mkdir()
        raw = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jVh8AAAAASUVORK5CYII=")
        (selected / "preview.png").write_bytes(raw)
        with patch.dict(os.environ, {"CONTENTOPS_OUTPUT_ROOT": tmp}):
            import_local_assets(selected, project, repo_root=root)
        manifest = project / "sources/assets.json"
        row = json.loads(manifest.read_text())["assets"][0]
        alias = {"id": "renamed", "type": "DIAGRAM", "permission": "OWNED",
                 "repo_path": row["repo_path"], "sha256": row["sha256"]}
        copied = project / "sources/copy.png"
        copied.write_bytes(raw)
        alias2 = {**alias, "id": "copied", "repo_path": copied.relative_to(root).as_posix()}
        def reject(asset):
            try:
                validate_declared_asset(asset, project)
            except RightsError:
                return
            raise AssertionError("preview-origin asset accepted without current content-bound rights")
        def stage():
            # Real stage_assets, with fixture-local output only.
            return stage_assets(project, repo_root=root, blocked_error=ValueError,
                file_sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest(),
                validate_rights=validate_declared_asset, rights_error_type=RightsError,
                write_json=lambda p,v:p.write_text(json.dumps(v)))
        for items in ([row, alias], [alias], [alias2]):
            manifest.write_text(json.dumps({"schema":"contentops.m5-assets/v1", "assets": items}))
            target = items[-1]
            reject(target)
            try:
                stage()
            except ValueError as exc:
                assert "distribution" in str(exc)
            else:
                raise AssertionError("asset stage accepted an unapproved preview-origin alias")
            _raises("VISUAL_RIGHTS_MISSING", lambda: visual_route.require_authored_shots(
                {"lines": [{"id": "cue", "asset_id": target["id"], "evidence_need":"explanation", "visual_role":"context"}]},
                {a["id"]: a for a in items}, project, root))
        # Existing rights-record schema, with the exact asset byte hash and an explicit
        # distribution decision. These are synthetic unit-test reviewers, never real consent.
        evidence = project / "sources/review.json"
        fields = {"license_id":"OWNED-BY-OPERATOR", "source_url":"operator fixture",
                  "reviewed_by":"TEST_ONLY", "reviewed_at":"2026-01-01", "synthetic":False}
        evidence.write_text(json.dumps({"schema":"contentops.media-rights-review/v1", **fields}))
        def approved_row():
            return {**alias2, "rights":{**fields, "review_evidence":"sources/review.json",
                    "review_evidence_sha256":hashlib.sha256(evidence.read_bytes()).hexdigest()}}
        reject(approved_row())
        record = {"schema":"contentops.media-rights-review/v1", **fields,
                  "asset_sha256": alias2["sha256"], "distribution_authorized": True}
        evidence.write_text(json.dumps(record))
        # Machine actor labels are not a named human even with a self-consistent
        # distribution flag and exact review digest. These rows are test fixtures.
        for actor in ("AI", "system", "bot", "  Assistant  "):
            refused_record = {**record, "reviewed_by":actor}
            evidence.write_text(json.dumps(refused_record))
            refused_row = approved_row()
            refused_row["rights"]["reviewed_by"] = actor
            reject(refused_row)
        evidence.write_text(json.dumps(record))
        good = approved_row()
        assert validate_declared_asset(good, project)["reviewed_by"] == "TEST_ONLY"
        manifest.write_text(json.dumps({"schema":"contentops.m5-assets/v1", "assets":[good]}))
        assert stage()[good["id"]]["verified_sha256"] == good["sha256"]
        # Permission to display an imported asset is not provenance for a factual claim.
        promoted = {**good, "type":"REAL_SCREENSHOT", "evidence_capable":True}
        _raises("VISUAL_EVIDENCE_REQUIRED", lambda: visual_route.require_authored_shots(
            {"lines":[{"id":"cue", "asset_id":promoted["id"], "visual_role":"proof"}]},
            {promoted["id"]:promoted}, project, root))
        evidence.write_text(json.dumps({**record,"asset_sha256":"0"*64}))
        reject(approved_row())
        evidence.write_text(json.dumps(record))
        assert validate_declared_asset(approved_row(), project)["reviewed_by"] == "TEST_ONLY"
        evidence.write_text(json.dumps({**record, "note":"changed after review"}))
        reject(good)
        # Independently owned, unrelated bytes retain their current trusted path.
        assert validate_declared_asset({**alias, "repo_path":"workspace/project/sources/unrelated",
                                       "sha256":"a"*64}, project)["license_id"] == "OWNED"


def test_visual_advice_edit_review_stays_read_only_and_evidence_specific():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = root / "workspace" / "review"
        (project / "script").mkdir(parents=True)
        (project / "sources").mkdir()
        blob = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jVh8AAAAASUVORK5CYII=")
        inventory = []
        def register(key, kind, content, **detail):
            path = project / "sources" / (key + ".dat")
            path.write_bytes(content)
            inventory.append({"id": key, "type": kind, "repo_path": path.relative_to(root).as_posix(),
                              "sha256": hashlib.sha256(content).hexdigest(), "permission": "CREATED_BY_OWNER",
                              **detail})
        register("before", "REAL_DOCUMENT", b"100 -> 108", evidence_capable=True, source_ref="a1")
        register("after", "REAL_DOCUMENT", b"100 -> 100", evidence_capable=True, source_ref="a2")
        register("capture", "SCREEN_RECORDING", b"local-video-test", evidence_capable=True)
        register("diagram", "DIAGRAM", blob, evidence_capable=False)
        register("artwork", "GENERATED_IMAGE", blob + b"illustration", generated=True, evidence_capable=False)
        register("retagged", "REAL_SCREENSHOT", blob + b"synthetic", generated=True, evidence_capable=False)
        register("offscreen", "REAL_DOCUMENT", b"not for display", evidence_capable=True,
                 usage_scope="CLAIM_VERIFICATION_ONLY")
        register("same-bytes", "REAL_DOCUMENT", b"100 -> 108", evidence_capable=True, source_ref="a1")
        (project / "sources/assets.json").write_text(
            json.dumps({"schema": "contentops.m5-assets/v1", "assets": inventory}), encoding="utf-8")
        ledger = project / "script/claims.json"
        ledger.write_text(json.dumps({"schema": "contentops.claim-ledger/v1", "claims": [
            {"id": "c1", "artifacts": ["a1", "a2"]},
            {"id": "c2", "artifacts": ["a2"]}]}), encoding="utf-8")
        script = project / "script/script.json"
        marker = "NEVER_ECHO_PRIVATE_NOTE"
        host_path = "/private/owner/secret.png"
        def beat(key, need, **kwargs):
            return {"evidence_need": need, "asset_id": key, "segment_id": "l1", **kwargs}
        def review(*beats, advice=True, lines=None):
            script.write_text(json.dumps({
                "lines": lines if lines is not None else [{"id": "l1", "claim": "c1"}, {"id": "l2", "claim": "c2"}],
                "visual_shots": list(beats)}, ensure_ascii=False), encoding="utf-8")
            snapshot = {p.relative_to(project): p.read_bytes() for p in project.rglob("*") if p.is_file()}
            args = [sys.executable, "-B", str(ROOT / "scripts/make_content.py"), "check",
                    "--project", "projects/_local/review"] + (["--visual-advice"] if advice else [])
            proc = hidden_run(args, text=False, timeout=35, env={
                **os.environ, "CONTENTOPS_OUTPUT_ROOT": tmp, "PYTHONIOENCODING": "cp1252"})
            assert proc.returncode == 4, (proc.returncode, proc.stderr)
            data = json.loads(proc.stdout.decode("utf-8"))
            assert snapshot == {p.relative_to(project): p.read_bytes() for p in project.rglob("*") if p.is_file()}
            assert data["publish_authorized"] is False
            result = data.get("visual_advice")
            # Check added review fields only: arbitrary author-entered text must not be surfaced there.
            assert result is None or marker not in json.dumps(result, ensure_ascii=False)
            assert result is None or host_path not in json.dumps(result, ensure_ascii=False)
            return data
        direct = beat("capture", "direct_observation")
        explain = beat("diagram", "explanation")
        generated = beat("artwork", "explanation")
        ordinary = beat("before", "explanation")
        retagged = beat("retagged", "explanation")
        chosen_focus = beat("diagram", "explanation", visual_focus=marker, variation=host_path)
        selected = review(direct, explain, generated, ordinary, retagged, chosen_focus)
        without = review(direct, explain, generated, ordinary, retagged, chosen_focus, advice=False)
        assert "visual_advice" not in without
        assert selected["production_gates_ok"] == without["ok"]
        assert selected["gates"] == without["gates"]
        v = selected["visual_advice"]
        assert v["state"] == "ADVISORY_ONLY" and v["production_ready"] is False
        assert v["edit_review"]["state"] == "NOT_RUN"
        assert len(v["edit_review"]["checks"]) >= 2
        entries = [shot["edit_review"] for shot in v["shots"]]
        assert [x["basis"] for x in entries] == [
            "OBSERVATION_SOURCE", "GRAPHIC_EXPLANATION", "GENERATED_SUPPORT",
            "SOURCE_EXPLANATION", "GENERATED_SUPPORT", "GRAPHIC_EXPLANATION"]
        assert all(x["checks"] for x in entries)
        # Unrelated routes do not all receive effects advice. Only a declared,
        # authored focus/variation suggests checking a necessary synchronized emphasis.
        assert "emphasis" not in entries[1] and "emphasis" in entries[-1]
        assert "comparison" not in v["edit_review"]
        # A candidate list is not two rendered or authored comparison sources.
        opts = {"segment_id": "l1", "evidence_need": "direct_observation",
                "candidate_asset_ids": ["before", "after", "offscreen"]}
        rv = review(opts)["visual_advice"]
        assert "comparison" not in rv["edit_review"]
        assert [x["asset_id"] for x in rv["shots"][0]["other_eligible_materials"]] == ["after"]
        # Only two distinct, explicit, individually linked proof sources for the same
        # spoken claim qualify for the *conditional* matched comparison review.
        before = beat("before", "direct_observation", visual_role="proof", evidence_ref="a1")
        after = beat("after", "direct_observation", visual_role="proof", evidence_ref="a2")
        pair = review(before, after)["visual_advice"]
        assert "comparison" in pair["edit_review"]
        assert "if" in pair["edit_review"]["comparison"].lower()
        for mismatch in ({**after, "segment_id": "l2"}, {**after, "evidence_ref": "bogus"},
                         {**before, "asset_id": "same-bytes"}, {**after, "visual_role": "demo"}):
            assert "comparison" not in review(before, mismatch)["visual_advice"]["edit_review"]
        ledger.write_text("[]", encoding="utf-8")
        assert "comparison" not in review(before, after)["visual_advice"]["edit_review"]
        # A rejected source must not add any check or be treated as a second source.
        blocked = review(beat("offscreen", "direct_observation"))["visual_advice"]
        assert blocked["state"] == "BLOCKED" and blocked["shots"] == []
        assert "edit_review" not in blocked

        # Independent standards findings, tested together so all three original
        # failure modes appear in the second staged-red receipt.
        failures = []
        partial = review(direct, beat("offscreen", "direct_observation"))["visual_advice"]
        assert partial["state"] == "BLOCKED" and partial["shots"][0]["asset_id"] == "capture"
        if "edit_review" in partial["shots"][0]:
            failures.append("blocked shot list still has actionable review")

        # The rights validator accepts and normalizes JSON synthetic:1; its
        # generated support semantics must survive the advisory categorization.
        receipt = project / "sources" / "synthetic-review.json"
        rights = {"schema": "contentops.media-rights/v1", "license_id": "OWNED-GENERATED-LOCAL",
                  "source_url": "local:fixture-generated", "reviewed_at": "2026-12-01",
                  "reviewed_by": "test-fixture", "synthetic": 1}
        receipt.write_text(json.dumps(dict(rights, schema="contentops.media-rights-review/v1")),
                           encoding="utf-8")
        register("rights-synthetic", "REAL_SCREENSHOT", blob + b"generated", evidence_capable=True,
                 rights=dict(rights, review_evidence="sources/synthetic-review.json"))
        (project / "sources/assets.json").write_text(
            json.dumps({"schema": "contentops.m5-assets/v1", "assets": inventory}), encoding="utf-8")
        r = review(beat("rights-synthetic", "explanation"))["visual_advice"]
        assert r["state"] == "ADVISORY_ONLY"
        if r["shots"][0]["edit_review"]["basis"] != "GENERATED_SUPPORT":
            failures.append("synthetic rights normalization lost")

        r = review(before)["visual_advice"]  # malformed current claim ledger
        assert r["state"] == "ADVISORY_ONLY" and r["shots"][0]["asset_id"] == "before"
        if r["shots"][0]["edit_review"]["basis"] != "PROOF_LINK_UNVERIFIED":
            failures.append("a single unresolved proof gets observation-source advice")
        ledger.write_text(json.dumps({"schema": "contentops.claim-ledger/v1", "claims": [
            {"id": "c1", "artifacts": ["a1", "a2"]}]}), encoding="utf-8")
        current = review(before)["visual_advice"]["shots"][0]["edit_review"]
        assert current["basis"] == "OBSERVATION_SOURCE"
        badref = review({**before, "evidence_ref": "stale", "visual_focus": marker})["visual_advice"]["shots"][0]["edit_review"]
        if badref["basis"] != "PROOF_LINK_UNVERIFIED" or "emphasis" in badref:
            failures.append("stale individual claim link gives editing/emphasis advice")
        candidate = review({**opts, "visual_role": "proof", "evidence_ref": "a1"})["visual_advice"]["shots"][0]["edit_review"]
        if candidate["basis"] != "PROOF_LINK_UNVERIFIED":
            failures.append("unselected comparison candidate presented as authored proof")
        assert not failures, "; ".join(failures)

        # The authoring hint may be attached only to a unique current script cue.
        failures = []
        for label, lines, shot in (
            ("missing", [], before),
            ("unrelated", [{"id": "l2", "claim": "c1"}], before),
            ("duplicate", [{"id": "l1", "claim": "c2"}, {"id": "l1", "claim": "c1"}], before),
            ("empty", [{"id": "", "claim": "c1"}], {**before, "segment_id": ""}),
            ("whitespace", [{"id": "  ", "claim": "c1"}], {**before, "segment_id": "  "}),
            ("unbound", [{"id": "l1", "claim": "c1"}], {k: v for k, v in ordinary.items() if k != "segment_id"}),
        ):
            unresolved = review(shot, lines=lines)["visual_advice"]
            assert unresolved["state"] == "ADVISORY_ONLY" and unresolved["shots"][0]["asset_id"] == "before"
            if "edit_review" in unresolved["shots"][0] or "edit_review" in unresolved:
                failures.append(label + " cue received actionable advice")
        duplicate_pair = review(before, after, lines=[{"id": "l1", "claim": "c2"},
                                                      {"id": "l1", "claim": "c1"}])["visual_advice"]
        if "edit_review" in duplicate_pair or any("edit_review" in shot for shot in duplicate_pair["shots"]):
            failures.append("duplicate cue pair received advice")
        assert not failures, "; ".join(failures)


def test_capture_plan_can_brief_a_real_document_without_enabling_recording():
    from recording_plan import beats_from_storyboard
    beat, = beats_from_storyboard({"shots": [{
        "source_type": "real_document", "asset_id": "replay-output", "duration": 1,
    }]})
    document = capture_plan.plan([beat], account="future-intelligence", recording_policy="FORBIDDEN")
    assert not capture_plan.validate_capture_plan(document)
    assert document["beats"][0]["capture"]["surface"] == "document"
    document["beats"][0]["capture"]["surface"] = "terminal"
    assert any("forbids recording" in issue for issue in capture_plan.validate_capture_plan(document))
    document = capture_plan.plan([{**beat, "asset_id": ""}], account="future-intelligence",
                                 recording_policy="FORBIDDEN")
    assert any("asset_id" in issue for issue in capture_plan.validate_capture_plan(document))


TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
            print(f"ok   {test.__name__}")
        except Exception as exc:  # noqa: BLE001 - a test runner reports, it does not hide
            failures += 1
            print(f"FAIL {test.__name__}: {exc}")
    total = len(TESTS)
    print(f"{total - failures}/{total} ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
