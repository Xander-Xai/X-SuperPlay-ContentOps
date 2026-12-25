"""Read-only Studio: actual local producers, named gates and current bytes."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts", ROOT / "tests"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.content_kernel import GRAPHIC_TEXT, build_handoff, write_handoff
from contentops.graphic import build_package, write_package
from contentops.workflow import (approve_stage, check_stage, copy_review, creator_grill, graphic_studio,
                                load_workflow, save_workflow, shared_copy)
from contentops.workflow.validators import validators_for
from process_utils import hidden_run, python_executable
from test_bundle_two_formats import _bundle
from test_creator_grill import VALID_GRILL_MD
from test_graphic_workflow import _project as image_project, _input
from test_production_gates import _seed_preresearch
import test_shared_copy as shared_fixtures
TOPIC = shared_fixtures.TOPIC


def _write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _project(tmp):
    project = Path(tmp).resolve() / "projects" / "graphic-fixture"
    project.mkdir(parents=True)
    return project


def _snapshot(project):
    return {str(p.relative_to(project)): sha256(p.read_bytes()).hexdigest()
            for p in project.rglob("*") if p.is_file()}


def _cli(root, project):
    before = _snapshot(project)
    run = hidden_run([python_executable(), str(ROOT / "scripts/graphic_studio.py"), "status",
                      "--root", str(root), "--project", str(project), "--json"],
                     capture_output=True, check=False, env={**os.environ, "PYTHONIOENCODING": "cp1252"})
    assert run.returncode in {0, 1}, (run.stdout, run.stderr)
    payload = json.loads(run.stdout)
    assert payload["production_ready"] is False and payload["publish_authorized"] is False
    assert _snapshot(project) == before, "read-only status mutated local project bytes"
    return run.returncode, payload


def _approve_workflow(project):
    path = project / "workflow.json"
    document = load_workflow(path)
    for row in document["stages"]:
        stage = row["id"]
        result = check_stage(project, document, stage, validators=validators_for(stage))
        assert result["ok"], (stage, result)
        approve_stage(project, document, stage, "Fixture Reviewer", confirm=True, note="synthetic test evidence")
    save_workflow(path, document)


def test_missing_bundle_asks_for_one():
    with tempfile.TemporaryDirectory() as tmp:
        code, state = _cli(ROOT, _project(tmp))
        assert code == 1
        assert state["next_action"]["action"] == "create_bundle", state["next_action"]
        assert "SOURCE_BUNDLE" in state["next_action"]["missing_inputs"]


def test_draft_bundle_is_never_approved_by_the_studio():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(tmp)
        bundle = _bundle()
        bundle["status"] = "draft"
        _write(project / "bundle.json", bundle)
        code, state = _cli(ROOT, project)
        action = state["next_action"]
        from ops_brief import _graphic_stage
        assert _graphic_stage(project / "receipts")[0] == "APPROVE_BUNDLE"
        assert code == 1 and action["action"] == "approve_bundle", action
        assert action["command"] is None and "HUMAN_BUNDLE_APPROVAL" in action["missing_inputs"]
        assert state["steps"]["bundle"]["status"] == "draft"


def test_approved_bundle_requires_actual_account_and_target():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(tmp)
        _write(project / "bundle.json", _bundle())
        code, state = _cli(ROOT, project)
        action = state["next_action"]
        assert code == 1 and action["action"] == "bundle_handoff", action
        assert action["command"] is None and "ACCOUNT_AND_PLATFORM_SELECTION" in action["missing_inputs"]


def test_stub_handoff_and_status_only_receipts_cannot_pass():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(tmp)
        _write(project / "bundle.json", _bundle())
        _write(project / graphic_studio.HANDOFF, {"schema": "contentops.bundle-handoff/v1"})
        _write(project / "graphic-input.json", {})
        _write(project / graphic_studio.REVIEW, {"schema": "contentops.copy-review/v1", "status": "APPROVED"})
        _write(project / graphic_studio.PACKAGE, {"schema": "contentops.graphic-package/v1"})
        _write(project / graphic_studio.PACKS / "x.json", {"schema": "contentops.platform-delivery/v1"})
        state = _cli(ROOT, project)[1]
        assert state["next_action"]["action"] == "repair_handoff" and not state["steps"]["packs"]


def _shared_case():
    case = shared_fixtures.SharedCopyTests()
    case.setUp()
    shutil.copytree(ROOT / "config/registry", case.root / "config/registry", dirs_exist_ok=True)
    shared_copy.prepare(case.root, case.source, case.graphic)
    path = _input(case.graphic, title=TOPIC, draft="shared-copy.md", shared_copy=True, cover_asset_id="cover")
    launcher = ("import sys; from pathlib import Path; "
                "sys.path.insert(0, sys.argv.pop(1)); import graphic_package as c; "
                "c.ROOT=Path(sys.argv.pop(1)); sys.exit(c.main())")
    run = hidden_run([python_executable(), "-c", launcher, str(ROOT/"scripts"), str(case.root),
                      "--project", str(case.graphic), "--input", str(path), "--handoff", str(case.handoff),
                      "--registry-root", str(case.root), "--json"],
                     capture_output=True, check=False, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert run.returncode == 0, (run.stdout, run.stderr)
    return case


def test_shared_pack_only_exact_current_selected_target_and_real_files():
    case = _shared_case()
    try:
        project = case.graphic
        # Source Bundle is repository-scoped, not a project-local copy.
        assert not (project / "bundle.json").exists()
        first = _cli(case.root, project)[1]
        assert first["next_action"]["action"] == "workflow_gate", first
        assert first["steps"]["copy_review"] == "SHARED_SOURCE_APPROVED"
        _approve_workflow(project)
        # An unrelated JSON, or a current batch for a different target, is not
        # evidence for the handoff's selected WeChat article.
        _write(project / graphic_studio.PACKS / "x.json", {"status": "APPROVED"})
        other = case.offline_cli(project, platforms=("juejin",))
        assert other.returncode == 0, other.stderr
        state = _cli(case.root, project)[1]
        assert state["next_action"]["action"] == "pack", state
        assert "--platform wechat_article" in state["next_action"]["command"]
        assert "x,wechat_article" not in state["next_action"]["command"]
        assert state["steps"]["packs"] == []
        accepted = case.offline_cli(project, platforms=("wechat_article",))
        assert accepted.returncode == 0, accepted.stderr
        row = json.loads(accepted.stdout)["platforms"][0]
        draft = project / row["draft_ref"].removeprefix("project://")
        assert json.loads(draft.read_bytes())["body"]
        current = _cli(case.root, project)[1]
        assert current["next_action"]["action"] == "human_delivery_review", current
        assert current["steps"]["packs"] == ["wechat_article"]
        history = draft.read_bytes()
        draft.write_bytes(history + b" ")
        changed = _cli(case.root, project)[1]
        assert changed["next_action"]["action"] == "pack" and changed["steps"]["packs"] == []
        assert draft.read_bytes() == history + b" "
        draft.write_bytes(history)
        assert _cli(case.root, project)[1]["next_action"]["action"] == "human_delivery_review"
        # Workflow status may say approved, but actual dependency hashes must match.
        workflow = project / "workflow.json"
        saved = workflow.read_bytes()
        stage = project / "01_outline/outline.json"
        original = stage.read_bytes()
        stage.write_bytes(original + b" ")
        stale = _cli(case.root, project)[1]
        assert stale["next_action"]["action"] == "workflow_gate", stale
        assert "--stage outline" in stale["next_action"]["command"]
        assert stale["steps"]["workflow"][1]["status"] == "stale"
        assert workflow.read_bytes() == saved
        stage.write_bytes(original)
        # A changed approved Bundle, source evidence, creator answer or image
        # bytes invalidates current status without silently replacing history.
        for file, action in ((case.bundle, "repair_handoff"), (case.evidence, "repair_package"),
                             (case.source/creator_grill.GRILL_FILE, "repair_package"),
                             (project/"assets/cover.png", "repair_package"),
                             (project/"assets/cover.rights.json", "repair_package")):
            before = file.read_bytes()
            if file == case.bundle:
                changed_bundle = json.loads(before)
                changed_bundle["source"]["topic_thesis"] += " edited"
                _write(file, changed_bundle)
            else:
                file.write_bytes(before + b" ")
            report = _cli(case.root, project)[1]
            assert report["next_action"]["action"] == action, (file.name, report)
            assert report["steps"]["packs"] == []
            assert draft.read_bytes() == history
            file.write_bytes(before)
        assert _cli(case.root, project)[1]["next_action"]["action"] == "human_delivery_review"
    finally:
        case.doCleanups()


def test_ordinary_native_preview_uses_selected_target_and_current_named_copy():
    with tempfile.TemporaryDirectory() as tmp:
        project = image_project(Path(tmp).resolve() / "测试 图文" / "projects" / "graphic")
        bundle = _bundle()
        bundle_path = project / "bundle.json"
        _write(bundle_path, bundle)
        handoff = build_handoff(bundle, "thinktank", GRAPHIC_TEXT, project_slug=project.name,
                                source_map={bundle["source"]["source_id"]: "fixture"},
                                bundle_path=bundle_path, project_dir=project, platform_id="csdn", registry_root=ROOT)
        handoff_path = write_handoff(project, handoff)
        raw = _input(project, platform_id="csdn", cover_asset_id="cover")
        input_path = project / "graphic-input.json"
        raw.rename(input_path)
        _seed_preresearch(project, "TEXT_ARTICLE")
        grill = project / creator_grill.GRILL_FILE
        grill.write_text(VALID_GRILL_MD, encoding="utf-8")
        creator_grill.confirm_creator_grill(project, reviewer="Fixture", opinion="synthetic answers")
        copy_review.decide(project, status_value="APPROVED", reviewer="Fixture",
                           opinion="synthetic review", reviewed_at="2026-12-25T00:00:00Z")
        package = build_package(project, handoff_path, input_path, ROOT, ROOT, bundle_root=ROOT)
        write_package(project, package, ROOT)
        _approve_workflow(project)
        state = _cli(ROOT, project)[1]
        assert state["next_action"]["action"] == "pack", state
        command = state["next_action"]["command"]
        assert "--platforms csdn " in command and "x,wechat_article" not in command
        out = project / "receipts/studio-preview" / sha256((project / graphic_studio.PACKAGE).read_bytes()).hexdigest()
        run = hidden_run([python_executable(), str(ROOT / "scripts/platform_delivery.py"), "pack",
                          "--package", str(project / graphic_studio.PACKAGE), "--platforms", "csdn",
                          "--out", str(out)], capture_output=True, check=False)
        assert run.returncode == 0, (run.stdout, run.stderr)
        ready = _cli(ROOT, project)[1]
        assert ready["next_action"]["action"] == "human_delivery_review", ready
        assert ready["steps"]["packs"] == ["csdn"]
        actual = out / "csdn.draft.json"
        before = actual.read_bytes()
        payload = json.loads(before)
        payload["body"] += " altered"
        _write(actual, payload)
        assert _cli(ROOT, project)[1]["next_action"]["action"] == "pack"
        actual.write_bytes(before)
        # An old copy approval remains visible in history but cannot apply.
        source = project / "draft.md"
        original = source.read_bytes()
        source.write_bytes(original + b"Edited facts.")
        stale = _cli(ROOT, project)[1]
        assert stale["next_action"]["action"] == "copy_review" and stale["steps"]["copy_review"] == "STALE", stale
        source.write_bytes(original)
        assert _cli(ROOT, project)[1]["next_action"]["action"] == "human_delivery_review"
        # Re-sign current copy and write only its new package/preview, imitating
        # a previous producer path that left the old approved workflow intact.
        # Reconcile alone sees the old stage hashes as current; Studio must
        # detect that the stages describe an entirely different revision.
        payload = json.loads(input_path.read_bytes())
        payload["title"] = "Revised fixture title"
        _write(input_path, payload)
        copy_review.decide(project, status_value="APPROVED", reviewer="Fixture",
                           opinion="synthetic newly reviewed copy", reviewed_at="2026-12-25T01:00:00Z")
        new_package = build_package(project, handoff_path, input_path, ROOT, ROOT, bundle_root=ROOT)
        _write(project / graphic_studio.PACKAGE, new_package)
        preview = project / graphic_studio.PREVIEW
        preview.write_text(preview.read_text(encoding="utf-8").replace(
            "# A verified title", "# Revised fixture title", 1), encoding="utf-8")
        stale_projection = _cli(ROOT, project)[1]
        assert stale_projection["next_action"]["action"] == "repair_workflow", stale_projection
        assert stale_projection["steps"]["workflow_projection"] == "STALE_OR_INCOMPLETE"


def test_native_daily_is_not_sent_to_a_different_bundle_and_rejects_duplicate_authority():
    import graphic_daily as daily
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        shutil.copytree(ROOT / "config/accounts", root/"config/accounts")
        (root/"scripts").mkdir()
        for script, _ in daily.PLATFORMS.values():
            (root/"scripts"/script).touch()
        batch = root/"projects/_local/day/sub"
        project = batch/"target"
        project.mkdir(parents=True)
        manifest = daily.template("2026-12-25")
        selected = next(r for r in manifest["targets"] if r["platform"] == "csdn")
        selected["project"] = project.relative_to(root).as_posix()
        _write(batch/"daily-manifest.json", manifest)
        _write(project/"brief.json", {"schema":"contentops.graphic-delivery-brief/v1",
                                     "platform":"csdn", "account_slug":selected["account"],
                                     "content_id":selected["content_id"], "title":"Actual fixture topic"})
        (project/"article.md").write_text("An existing draft before research review.", encoding="utf-8")
        code, state = _cli(root, project)
        assert code == 1 and state["next_action"]["action"] == "native_plan", state
        assert state["steps"]["native"]["platform"] == "csdn"
        assert "AWAITING_TOPIC_OR_RESEARCH" in state["steps"]["native"]["blockers"]
        assert state["steps"]["bundle"] is None
        # Even a valid second ancestor manifest must not assign research/review
        # to the same project via another account/target.
        _write(batch.parent/"daily-manifest.json", manifest)
        duplicate = _cli(root, project)[1]
        assert duplicate["next_action"]["action"] == "repair_native_manifest", duplicate


def test_native_current_signed_plan_does_not_resend_unknown_attempt():
    import graphic_daily as daily
    from PIL import Image
    case = shared_fixtures.SharedCopyTests()
    case.setUp()
    try:
        root = case.root
        (root/"scripts").mkdir()
        for script, _ in daily.PLATFORMS.values():
            (root/"scripts"/script).touch()
        batch = root/"projects/_local/day"
        project = batch/"csdn-target"
        (project/"assets").mkdir(parents=True)
        # Move the independently signed synthetic research into the allowed
        # daily local project tree; no external account or user record exists.
        research = root/"projects/_local/research"/case.source.name
        research.parent.mkdir(parents=True)
        case.source.rename(research)
        account = "x-superplay-future-intelligence"
        manifest = daily.template("2026-12-25")
        manifest["required_gates"] = ["creator_grill"]  # Explicit historical test contract.
        manifest["source"]["reference"] = "Fixture authoritative research"
        manifest["editorial"][account].update(topic=TOPIC, angle="Independent fixture evidence",
            research_project=research.relative_to(root).as_posix())
        row = next(r for r in manifest["targets"] if r["platform"] == "csdn" and r["account"] == account)
        row["project"] = project.relative_to(root).as_posix()
        brief = {"schema":"contentops.graphic-delivery-brief/v1", "platform":"csdn",
                 "account_slug":account, "content_id":row["content_id"], "title":"Test of source scope",
                 "article_path":"article.md", "cover_art":"assets/cover.png",
                 "upstream_review_required":True, "creator_grill_required":True}
        _write(project/"brief.json", brief)
        for name, color in (("cover", "navy"), ("one", "orange"), ("two", "steelblue")):
            Image.new("RGB", (100,56), color).save(project/"assets"/(name+".png"))
        (project/"article.md").write_text("Verified fixture draft with explanatory diagrams.\n\n"
            "![fixture 1](assets/one.png)\n\n![fixture 2](assets/two.png)\n", encoding="utf-8")
        copy_review.decide_delivery(project, status_value="APPROVED", reviewer="Fixture Reviewer",
                                    opinion="Synthetic current copy", reviewed_at="2026-12-25T00:00:00Z")
        _write(batch/"daily-manifest.json", manifest)
        first = _cli(root, project)[1]
        assert first["next_action"]["action"] == "native_local_prepare", first
        # A deliberately synthetic unknown-execution receipt is a negative
        # test. It is not a real platform draft and never authorizes a retry.
        receipt = project/"csdn-delivery-receipt.json"
        _write(receipt, {"account_slug":account,"platform":"csdn","published":False,
                         "status":"BLOCKED","attempt":{"status":"unknown_outcome"}})
        stale = _cli(root, project)[1]
        assert stale["next_action"]["action"] == "native_reconcile", stale
        assert stale["steps"]["native"]["operations_stage"] == "RECONCILE_DELIVERY"
        assert "DRAFT_ATTEMPT_REQUIRES_RECONCILIATION" in stale["next_action"]["missing_inputs"]
    finally:
        case.doCleanups()


def test_standalone_native_brief_requires_current_review_not_bundle_creation():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(tmp)
        _write(project/"brief.json", {"schema":"contentops.graphic-delivery-brief/v1",
                                     "platform":"csdn", "account_slug":"x-superplay-future-intelligence",
                                     "title":"Fixture topic"})
        # Before creation, a valid native brief must still be recognized.
        # No artificial empty article is required to enter the preparation gate.
        code, state = _cli(ROOT, project)
        assert code == 1 and state["next_action"]["action"] == "native_review", state
        assert state["steps"]["native"]["platform"] == "csdn"
        assert not (project/"article.md").exists()
        (project/"article.md").write_text("A real draft without a current signed review.", encoding="utf-8")
        code, state = _cli(ROOT, project)
        assert code == 1 and state["next_action"]["action"] == "native_review", state
        assert state["steps"]["native"]["platform"] == "csdn" and state["steps"]["bundle"] is None


TESTS = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
if __name__ == "__main__":
    errors = 0
    for test in TESTS:
        try:
            test()
            print("ok", test.__name__)
        except Exception as exc:
            errors += 1
            print("FAIL", test.__name__, repr(exc))
            import traceback
            traceback.print_exc()
    print(f"{len(TESTS)-errors}/{len(TESTS)} ok")
    raise SystemExit(bool(errors))
