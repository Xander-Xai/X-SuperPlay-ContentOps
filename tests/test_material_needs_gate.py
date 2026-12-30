"""Material-needs is a hard gate for accounts that declare it.

An account profile can set ``material_plan_required``. Its projects then need
``script/material-needs.json`` before assets/storyboard stages run; projects
without such an account keep the historical optional behavior. ``stage_material_plan``
reports coverage and acquisition hints in ``receipts/material-plan.json``.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

TESTS = []


def check(fn):
    TESTS.append(fn)
    return fn


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, (dict, list)):
        payload = json.dumps(payload, ensure_ascii=False, indent=2)
    path.write_text(payload, encoding="utf-8")


def _account_repo(temp: str, slug: str, *, copy_dna: bool = True):
    root = Path(temp) / "repo"
    accounts = root / "config" / "accounts"
    accounts.mkdir(parents=True)
    if copy_dna:
        shutil.copy2(ROOT / "config" / "accounts" / f"{slug}.json", accounts / f"{slug}.json")
    project = root / "projects" / "demo"
    (project / "script").mkdir(parents=True)
    (project / "sources").mkdir()
    (project / "project.yaml").write_text(
        f"id: demo\naccount_slug: {slug}\n", encoding="utf-8")
    return root, project


def _document(root: Path, project: Path, asset_id: str = "proof") -> dict:
    path = project / "sources" / f"{asset_id}.json"
    path.write_text('{"measurement": 1}\n', encoding="utf-8")
    return {
        "id": asset_id,
        "repo_path": path.relative_to(root).as_posix(),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "type": "REAL_DOCUMENT",
        "permission": "CREATED_BY_OWNER",
        "evidence_capable": True,
    }


def _plan(beats):
    return {"schema": "contentops.material-needs/v1", "beats": beats}


def _valid_plan():
    return _plan([
        {"beat_id": "observe", "material_need": "direct_observation",
         "expected_evidence": "DOCUMENT", "asset_id": "proof"},
        {"beat_id": "explain", "material_need": "explanation",
         "expected_evidence": "DIAGRAM"},
    ])


def _stage_assets(project: Path, root: Path):
    from contentops.media.rights_gate import RightsError, validate_declared_asset
    from contentops.workflow.m5_asset_stage import stage_assets
    return stage_assets(
        project, repo_root=root, blocked_error=ValueError,
        file_sha=lambda path: hashlib.sha256(path.read_bytes()).hexdigest(),
        validate_rights=validate_declared_asset, rights_error_type=RightsError,
        write_json=_write)


@check
def both_real_account_profiles_require_a_material_plan():
    for slug in ("x-superplay-1024", "x-superplay-future-intelligence"):
        dna = json.loads(
            (ROOT / "config" / "accounts" / f"{slug}.json").read_text(encoding="utf-8"))
        assert dna.get("material_plan_required") is True, slug


@check
def account_project_without_material_needs_is_blocked():
    from contentops.workflow.contract import WorkflowError
    from contentops.workflow.visual_route import require_material_needs

    for slug in ("x-superplay-1024", "x-superplay-future-intelligence"):
        with tempfile.TemporaryDirectory() as temp:
            root, project = _account_repo(temp, slug)
            _write(project / "sources" / "assets.json",
                   {"schema": "contentops.m5-assets/v1", "assets": []})
            try:
                require_material_needs(project, root, {})
            except WorkflowError as exc:
                assert exc.code == "VISUAL_MATERIAL_PLAN", exc.code
                assert exc.detail == "script/material-needs.json is required for this account"
            else:
                raise AssertionError(f"{slug}: missing material-needs.json was accepted")
            try:
                _stage_assets(project, root)
            except ValueError as exc:
                assert "VISUAL_MATERIAL_PLAN" in str(exc), str(exc)
            else:
                raise AssertionError(f"{slug}: asset stage accepted a missing plan")
            receipt = json.loads(
                (project / "receipts" / "asset-manifest.json").read_text(encoding="utf-8"))
            assert receipt["ok"] is False
            assert any("VISUAL_MATERIAL_PLAN" in item for item in receipt["problems"])


@check
def account_project_with_valid_material_needs_passes():
    from contentops.workflow.visual_route import require_material_needs

    for slug in ("x-superplay-1024", "x-superplay-future-intelligence"):
        with tempfile.TemporaryDirectory() as temp:
            root, project = _account_repo(temp, slug)
            asset = _document(root, project)
            _write(project / "sources" / "assets.json",
                   {"schema": "contentops.m5-assets/v1", "assets": [asset]})
            _write(project / "script" / "material-needs.json", _valid_plan())
            _write(project / "script" / "script.json", {
                "visual_shots": [
                    {"shot_id": "observe", "evidence_need": "direct_observation",
                     "asset_id": "proof"},
                    {"shot_id": "explain", "evidence_need": "explanation"},
                ]
            })
            require_material_needs(
                project, root, {"proof": {**asset, "verified_sha256": asset["sha256"]}})
            verified = _stage_assets(project, root)
            assert verified["proof"]["evidence_capable"] is True
            assert verified["proof"]["verified_sha256"] == asset["sha256"]
            receipt = json.loads(
                (project / "receipts" / "asset-manifest.json").read_text(encoding="utf-8"))
            assert receipt["ok"] is True and receipt["problems"] == []


@check
def non_account_project_still_passes_without_the_file():
    from contentops.workflow.visual_route import require_material_needs

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "repo"
        project = root / "projects" / "demo"
        (project / "sources").mkdir(parents=True)
        (project / "project.yaml").write_text("id: demo\n", encoding="utf-8")
        _write(project / "sources" / "assets.json",
               {"schema": "contentops.m5-assets/v1", "assets": []})
        assert require_material_needs(project, root, {}) is None
        assert _stage_assets(project, root) == {}

    with tempfile.TemporaryDirectory() as temp:
        root, project = _account_repo(temp, "demo", copy_dna=False)
        _write(root / "config" / "accounts" / "demo.json", {
            "schema": "contentops.account-dna/v2", "slug": "demo",
            "material_plan_required": False,
        })
        _write(project / "sources" / "assets.json",
               {"schema": "contentops.m5-assets/v1", "assets": []})
        assert require_material_needs(project, root, {}) is None
        assert _stage_assets(project, root) == {}


@check
def storyboard_stage_fails_on_missing_material_needs_before_building_shots():
    from contentops.workflow.m5_storyboard_stage import stage_storyboard

    with tempfile.TemporaryDirectory() as temp:
        root, project = _account_repo(temp, "x-superplay-1024")
        script = {"lines": [{"id": "L", "asset_id": "A"}]}
        narration = {"duration_s": 1.0,
                     "lines": [{"line_id": "L", "start": 0.0, "duration": 1.0}]}
        try:
            stage_storyboard(
                project, {}, script, narration, {}, {},
                repo_root=root, blocked_error=ValueError,
                payload_sha256=lambda value: hashlib.sha256(
                    json.dumps(value, sort_keys=True).encode()).hexdigest(),
                relative_label=lambda path: path.name, write_json=_write,
                align=lambda *args, **kwargs: [])
        except ValueError as exc:
            assert "VISUAL_MATERIAL_PLAN" in str(exc), str(exc)
            assert "script/material-needs.json is required for this account" in str(exc)
        else:
            raise AssertionError("storyboard accepted a missing account material plan")


@check
def stage_material_plan_writes_the_receipt_for_declared_beats():
    from contentops.workflow.m5_pipeline import stage_material_plan

    with tempfile.TemporaryDirectory() as temp:
        root, project = _account_repo(temp, "x-superplay-1024")
        proof = _document(root, project, "proof")
        diagram_path = project / "sources" / "diagram.svg"
        diagram_path.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
        diagram = {
            "id": "diagram",
            "repo_path": diagram_path.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(diagram_path.read_bytes()).hexdigest(),
            "type": "DIAGRAM",
            "permission": "CREATED_BY_OWNER",
            "evidence_capable": False,
        }
        _write(project / "sources" / "assets.json",
               {"schema": "contentops.m5-assets/v1", "assets": [proof, diagram]})
        _write(project / "script" / "material-needs.json", _plan([
            {"beat_id": "observe", "material_need": "direct_observation",
             "expected_evidence": "DOCUMENT", "asset_id": "proof"},
            {"beat_id": "missing-proof", "material_need": "direct_observation",
             "expected_evidence": "SCREENSHOT", "asset_id": "missing"},
            {"beat_id": "explain", "material_need": "explanation",
             "expected_evidence": "DIAGRAM", "asset_id": "diagram"},
            {"beat_id": "decorate", "material_need": "decoration",
             "expected_evidence": "GENERATED_SUPPORT"},
        ]))
        result = stage_material_plan(project, root)
        receipt_path = project / "receipts" / "material-plan.json"
        assert receipt_path.is_file()
        saved = json.loads(receipt_path.read_text(encoding="utf-8"))
        assert saved == result
        assert result["schema"] == "contentops.material-plan/v1"
        assert result["present"] is True
        assert result["satisfied"] == 2 and result["unsatisfied"] == 2
        assert result["production_ready"] is False
        by_id = {row["beat_id"]: row for row in result["beats"]}
        assert [row["beat_id"] for row in result["beats"]] == [
            "observe", "missing-proof", "explain", "decorate"]
        assert [(row["beat_id"], row["satisfied"]) for row in result["beats"]] == [
            ("observe", True), ("missing-proof", False),
            ("explain", True), ("decorate", False)]
        for row in result["beats"]:
            assert {"beat_id", "material_need", "expected_evidence",
                    "asset_id", "satisfied"} <= set(row)
        assert by_id["missing-proof"]["acquisition_hint"] == "capture_terminal_evidence"
        assert by_id["decorate"]["acquisition_hint"] == "decoration/stock"
        assert "acquisition_hint" not in by_id["observe"]
        assert "acquisition_hint" not in by_id["explain"]
        assert by_id["observe"]["asset_id"] == "proof"
        assert by_id["decorate"]["asset_id"] is None
        text = receipt_path.read_text(encoding="utf-8")
        assert str(root) not in text and str(Path(temp)) not in text


@check
def stage_material_plan_missing_file_follows_account_requirement():
    from contentops.workflow.contract import WorkflowError
    from contentops.workflow.m5_pipeline import stage_material_plan

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "repo"
        project = root / "projects" / "demo"
        project.mkdir(parents=True)
        (project / "project.yaml").write_text("id: demo\n", encoding="utf-8")
        result = stage_material_plan(project, root)
        assert result["schema"] == "contentops.material-plan/v1"
        assert result["present"] is False and result["beats"] == []
        assert (project / "receipts" / "material-plan.json").is_file()

    with tempfile.TemporaryDirectory() as temp:
        root, project = _account_repo(temp, "x-superplay-1024")
        try:
            stage_material_plan(project, root)
        except WorkflowError as exc:
            assert exc.code == "VISUAL_MATERIAL_PLAN", exc.code
            assert exc.detail == "script/material-needs.json is required for this account"
        else:
            raise AssertionError("account project without a material plan was accepted")


def main() -> int:
    errors = []
    for fn in TESTS:
        try:
            fn()
            print("[PASS]", fn.__name__)
        except Exception as exc:  # noqa: BLE001 - standalone test runner reports all failures
            print("[FAIL]", fn.__name__, repr(exc))
            errors.append(fn.__name__)
    print(f"Passed {len(TESTS) - len(errors)}/{len(TESTS)} material-needs gate tests")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
