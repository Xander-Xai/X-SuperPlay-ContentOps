"""Graphic line: a manual package that cannot pretend to be published.

Run: python tests/test_graphic_workflow.py
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import shutil
import re
from urllib.parse import unquote
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from process_utils import hidden_run, python_executable  # noqa: E402

from contentops.graphic import (  # noqa: E402
    GraphicPackageError,
    build_package,
    write_package,
)
from contentops.platforms import delivery_gate, graphic_specs  # noqa: E402
from contentops.workflow.contract import (  # noqa: E402
    GRAPHIC_CONTRACT_ID,
    load_workflow,
    new_workflow,
    save_workflow,
)
from contentops.workflow.gate import approve_stage, check_stage  # noqa: E402

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "YAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


def _project(tmp: Path) -> Path:
    (tmp / "assets").mkdir(parents=True)
    (tmp / "assets" / "cover.png").write_bytes(PNG_1X1)
    (tmp / "assets" / "cover.rights.json").write_text(json.dumps({
        "schema": "contentops.media-rights-review/v1",
        "license_id": "OWNED-BY-OPERATOR",
        "source_url": "repo://X-SuperPlay-ContentOps#cover",
        "reviewed_by": "Xander",
        "reviewed_at": "2026-11-02",
        "attribution": "",
        "synthetic": False,
    }), encoding="utf-8")
    (tmp / "draft.md").write_text("# Test\n\nA real draft with a verified claim.\n",
                                  encoding="utf-8")
    return tmp


def _handoff(tmp: Path, platform: str = "wechat_article") -> Path:
    path = tmp / "handoff.json"
    path.write_text(json.dumps({
        "schema": "contentops.bundle-handoff/v1",
        "bundle_id": "CB-20261102-001",
        "bundle_sha256": "a" * 64,
        "content_format": "GRAPHIC_TEXT",
        "platform": {"platform_id": platform},
        "blockers": ["HOST_CAPABILITY_UNVERIFIED"],
        "publish_authorized": False,
        "human_review": "NOT_STARTED",
        "production_ready": False,
    }), encoding="utf-8")
    return path


def _input(tmp: Path, **overrides) -> Path:
    payload = {
        "title": "A verified title",
        "platform_id": "wechat_article",
        "draft": "draft.md",
        "images": [{
            "asset_id": "cover",
            "path": "assets/cover.png",
            "alt": "A one-pixel test cover",
            "rights": {
                "license_id": "OWNED-BY-OPERATOR",
                "review_evidence": "assets/cover.rights.json",
                "source_url": "repo://X-SuperPlay-ContentOps#cover",
                "reviewed_by": "Xander",
                "reviewed_at": "2026-11-02",
                "attribution": "",
                "synthetic": False,
            },
        }],
    }
    payload.update(overrides)
    path = tmp / "input.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _raises(code, fn):
    try:
        fn()
    except GraphicPackageError as exc:
        assert exc.code == code, f"expected {code}, got {exc.code}: {exc}"
        return
    raise AssertionError(f"expected GraphicPackageError {code}")


def test_platform_pack_propagates_selected_cover_digest():
    from PIL import Image
    from argparse import Namespace
    sys.path.insert(0, str(ROOT / "scripts"))
    import platform_delivery
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp) / "project")
        image = project / "assets" / "cover.png"
        Image.new("RGB", (100, 100), "navy").save(image)
        packet = build_package(project, _handoff(project), _input(project, cover_asset_id="cover"),
                               ROOT, ROOT)
        receipt = project / "receipts" / "graphic-package.json"
        receipt.parent.mkdir()
        receipt.write_text(json.dumps(packet), encoding="utf-8")
        target = Path(tmp) / "out"
        args = Namespace(package=str(receipt), platforms="wechat_article", out=str(target), no_cover=False)

        with redirect_stdout(io.StringIO()):
            platform_delivery.cmd_pack(args)
        draft = json.loads((target / "wechat_article.draft.json").read_bytes())
        assert draft["cover_asset_id"] == "cover"
        assert draft["cover_sha256"] == hashlib.sha256(image.read_bytes()).hexdigest()


def test_cover_is_selected_by_role_independent_of_scope_and_order():
    from PIL import Image
    from contentops.graphic.cover import CoverError, cover_report, resolve_cover
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        project = _project(repo / "project")
        Image.new("RGB", (235, 100), "navy").save(project / "assets" / "cover.png")
        Image.new("RGB", (100, 100), "white").save(repo / "other.png")
        Image.new("RGB", (100, 100), "black").save(repo / "repo-cover.png")
        base = json.loads(_input(project).read_text())["images"][0]
        for ref, expected, state in (
            ("assets/cover.png", project / "assets" / "cover.png", "SELECTED"),
            ("project://assets/cover.png", project / "assets" / "cover.png", "SELECTED"),
            ("repo://repo-cover.png", repo / "repo-cover.png", "ADVISORY"),
        ):
            images = [{**base, "asset_id": "body", "path": "repo://other.png"},
                      {**base, "path": ref}]
            for rows in (images, images[::-1]):
                package = build_package(project, _handoff(project),
                                        _input(project, cover_asset_id="cover", images=rows),
                                        ROOT, repo)
                selected = resolve_cover(package, project, repo)
                assert selected[0] == expected.resolve()
                assert cover_report(selected, "wechat_article")["state"] == state
        assert resolve_cover({"images": package["images"]}, project, repo) is None
        assert cover_report(None, "wechat_article", no_cover=True)["reason"] == "EXPLICIT_NO_COVER"
        Image.new("RGB", (100, 100), "red").save(repo / "repo-cover.png")
        for payload, reason in ((package, "COVER_CHANGED"),
                                ({**package, "cover_asset_id": "missing"}, "COVER_SELECTION_INVALID")):
            try:
                resolve_cover(payload, project, repo)
            except CoverError as exc:
                assert str(exc) == reason
            else:
                raise AssertionError("invalid cover was accepted")


def test_valid_package_stops_for_manual_review():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        package = build_package(project, _handoff(project), _input(project), ROOT)
        assert package["status"] == "AWAITING_MANUAL_REVIEW"
        assert package["publish_authorized"] is False
        assert package["production_ready"] is False
        assert package["images"][0]["facts"] == {"format": "png", "width": 1, "height": 1}
        assert package["platform"]["status"] == "PLANNED"
        assert "PLATFORM_PLACEHOLDER" in package["blockers"]


def test_package_writes_preview_and_receipt_inside_the_project():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        package = build_package(project, _handoff(project), _input(project), ROOT)
        paths = write_package(project, package)
        assert paths["package"].parent == project.resolve() / "receipts"
        assert paths["workflow"] == project.resolve() / "workflow.json"
        workflow = json.loads(paths["workflow"].read_text(encoding="utf-8"))
        assert workflow["contract"] == "contentops.copy-to-graphic/v1"
        assert all(stage["status"] == "pending" for stage in workflow["stages"])
        assert (project / "02_draft" / "draft.md").is_file()
        assert (project / "05_quality" / "graphic-qc.json").is_file()
        preview = paths["preview"].read_text(encoding="utf-8")
        assert "A one-pixel test cover" in preview
        assert "publish authorized: **no**" in preview


def test_routing_brief_survives_two_graphic_packages_and_remains_rebindable():
    from contentops.routing.router import ContentRouter
    from contentops.routing.user_topic_route import UserTopicInput
    from contentops.routing.brief import write_brief_package
    from contentops.workflow import preresearch
    from contentops.workflow.contract import is_current

    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Path(tmp)
        account = "x-superplay-future-intelligence"
        profiles = sandbox / "config" / "accounts"
        profiles.mkdir(parents=True)
        shutil.copyfile(ROOT / "config" / "accounts" / (account + ".json"),
                        profiles / (account + ".json"))
        router = ContentRouter(sandbox)
        project = _project(sandbox / "project")

        deliverables = {
            "hook_formula": "number_led",
            "title": "发布前先看这一条：状态管理怎么做",
            "cover": {"main_text": "为什么画面会跳？", "conflict_line": "同源回放，自制对照"},
        }
        def route(topic):
            result = router.start(account, "USER_TOPIC", UserTopicInput(topic=topic), deliverables=deliverables)
            assert result.ok, result
            return write_brief_package(project, router.read_brief(result.run_id))

        brief = route("如何使用 LangGraph 开发可靠的 Agent？（含失败重试）")
        original = brief.read_bytes()
        first = preresearch.bind_intent(project)
        original_intent = (project / preresearch.INTENT_FILE).read_bytes()
        handoff, _ = _bound_handoff(project, {"bundle_id": "CB-1"})
        graphic_input = _input(project)
        for _ in range(2):
            result = hidden_run(
                [python_executable(), str(ROOT / "scripts" / "graphic_package.py"),
                 "--project", str(project), "--handoff", str(handoff),
                 "--input", str(graphic_input), "--json"],
                capture_output=True, text=True, check=False)
            assert result.returncode == 0, result.stdout + result.stderr
            package = json.loads(result.stdout)
            assert package["status"] == "AWAITING_MANUAL_REVIEW"
            assert package["publish_authorized"] is False
            assert brief.read_bytes() == original
            assert preresearch.bind_intent(project) == first
            assert (project / preresearch.INTENT_FILE).read_bytes() == original_intent

        doc = load_workflow(Path(package["written"]["workflow"]))
        stage = doc["stages"][0]
        projection = project / stage["artifact"]
        assert projection != brief
        record = json.loads(projection.read_bytes())
        assert record["bundle_sha256"] == package["bundle_sha256"]
        assert record["routing_brief"]["sha256"] == hashlib.sha256(original).hexdigest()
        assert check_stage(project, doc, "brief")["ok"]
        assert approve_stage(project, doc, "brief", "Fixture Reviewer", confirm=True)
        old_approval = dict(stage["approval"])
        route("如何用 LangGraph 持久化 Agent 运行状态？")
        assert not is_current(project, doc, "brief")[0]
        assert stage["approval"] == old_approval
        assert not check_stage(project, doc, "brief")["ok"]
        save_workflow(project / "workflow.json", doc)
        assert load_workflow(project / "workflow.json")["stages"][0]["approval"] == old_approval


def test_graphic_routing_change_after_check_requires_rebuild_before_approval():
    from contentops.workflow.contract import WorkflowError

    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        package = build_package(project, _handoff(project), _input(project), ROOT)
        doc = load_workflow(write_package(project, package)["workflow"])
        assert check_stage(project, doc, "brief")["ok"]
        brief = project / "00_brief/brief.json"
        brief.write_text(json.dumps({"schema": "contentops.content-brief/v1",
                                     "intent": {"topic": "New routed topic"}}), encoding="utf-8")
        try:
            approve_stage(project, doc, "brief", "Fixture Reviewer", confirm=True)
        except WorkflowError as exc:
            assert exc.code == "ROUTING_BRIEF_CHANGED", exc
        else:
            raise AssertionError("a now-stale graphic check cannot approve")


def test_legacy_graphic_projection_migrates_without_rewriting_legacy_brief_or_approval():
    from contentops.workflow import preresearch
    from contentops.workflow.contract import is_current

    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        doc = new_workflow("legacy-article", "explorer", GRAPHIC_CONTRACT_ID)
        brief_path = "00_brief/brief.json"
        doc["stages"][0]["artifact"] = brief_path
        brief = project / brief_path
        brief.parent.mkdir()
        brief.write_text(json.dumps({"schema": "contentops.graphic-brief/v1",
                                     "title": "Local-only legacy fixture"}), encoding="utf-8")
        original = brief.read_bytes()
        assert check_stage(project, doc, "brief")["ok"]
        approve_stage(project, doc, "brief", "Fixture Reviewer", confirm=True)
        old_approval = doc["stages"][0]["approval"]
        save_workflow(project / "workflow.json", doc)

        package = build_package(project, _handoff(project), _input(project), ROOT)
        result = write_package(project, package)
        migrated = load_workflow(result["workflow"])
        stage = migrated["stages"][0]
        assert brief.read_bytes() == original
        assert stage["artifact"] != brief_path
        assert stage["approval"] == old_approval
        assert not is_current(project, migrated, "brief")[0]
        record = json.loads((project / stage["artifact"]).read_bytes())
        assert record["routing_brief"]["status"] == "LEGACY_GRAPHIC_ONLY"
        assert check_stage(project, migrated, "brief")["ok"]
        try:
            preresearch.bind_intent(project)
        except preresearch.PreresearchError as exc:
            assert exc.code == "NO_ROUTED_INTENT"
            assert "original router brief" in exc.detail
        else:
            raise AssertionError("legacy graphic summary must not reconstruct an intent")
        assert not (project / preresearch.INTENT_FILE).exists()
def test_write_package_rejects_aliased_receipts_before_any_output():
    from unittest.mock import patch
    from contentops.graphic.package import PACKAGE_SCHEMA

    with tempfile.TemporaryDirectory() as directory:
        project = Path(directory).resolve()
        receipts = project / "receipts"
        real_resolve = Path.resolve

        def resolved(path, *args, **kwargs):
            if path == receipts:
                return project / "unselected"
            return real_resolve(path, *args, **kwargs)

        with patch.object(Path, "resolve", resolved), patch.object(Path, "mkdir") as mkdir:
            try:
                write_package(project, {"schema": PACKAGE_SCHEMA})
            except GraphicPackageError as exc:
                assert exc.code == "PATH_INVALID"
            else:
                raise AssertionError("aliased receipts should be rejected")
            mkdir.assert_not_called()
        assert not receipts.exists()


def test_preview_links_resolve_after_moving_project_and_keep_source_identity():
    with tempfile.TemporaryDirectory() as tmp:
        # Windows TEMP may use a short name while write_package resolves it.
        base = Path(tmp).resolve()
        project = _project(base / "before")
        image = project / "assets" / "含 空格#(图).png"
        image.write_bytes(PNG_1X1)
        repo = base / "source-repo"
        repo.mkdir()
        (repo / "shared.png").write_bytes(PNG_1X1)
        payload = json.loads(_input(project).read_text(encoding="utf-8"))
        sample = payload["images"][0]
        data = _input(project, images=[
            dict(sample, path="assets/" + image.name, alt="项目图"),
            dict(sample, asset_id="repo", path="repo://shared.png", alt="共享图")])
        package = build_package(project, _handoff(project), data, ROOT, repo)
        paths = write_package(project, package, repo)
        new = base / "after"
        project.rename(new)
        (repo / "shared.png").unlink()  # portable preview cannot depend on the checkout
        preview = new / paths["preview"].relative_to(project)
        pairs = re.findall(r"!\[([^\]]+)\]\(([^)]+)\)", preview.read_text(encoding="utf-8"))
        assert [alt for alt, _ in pairs] == ["项目图", "共享图"]
        for _, ref in pairs:
            assert (preview.parent / unquote(ref)).read_bytes() == PNG_1X1
        manifest = json.loads((new / paths["package"].relative_to(project)).read_text("utf-8"))
        assert [x["path"] for x in manifest["images"]] == ["assets/" + image.name,
                                                          "repo://shared.png"]
        assert manifest["publish_authorized"] is False


def test_vanished_image_blocks_before_writing_review_receipt():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        package = build_package(project, _handoff(project), _input(project), ROOT)
        (project / "assets" / "cover.png").unlink()
        _raises("FILE_MISSING", lambda: write_package(project, package))
        assert not (project / "receipts" / "graphic-package.json").exists()


def test_missing_rights_block_is_refused():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        data = json.loads(_input(project).read_text(encoding="utf-8"))
        del data["images"][0]["rights"]
        bad = project / "bad.json"
        bad.write_text(json.dumps(data), encoding="utf-8")
        _raises("IMAGE_RIGHTS_MISSING", lambda: build_package(
            project, _handoff(project), bad, ROOT))


def test_missing_image_is_refused():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        _raises("FILE_MISSING", lambda: build_package(
            project, _handoff(project),
            _input(project, images=[{
                "asset_id": "cover", "path": "assets/missing.png",
                "alt": "missing", "rights": {}}]), ROOT))


def test_image_path_cannot_escape():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        _raises("PATH_INVALID", lambda: build_package(
            project, _handoff(project),
            _input(project, images=[{
                "asset_id": "cover", "path": "../outside.png",
                "alt": "outside", "rights": {}}]), ROOT))


def test_duplicate_image_ids_are_refused():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        image = {
            "asset_id": "cover", "path": "assets/cover.png", "alt": "cover",
            "rights": {
                "license_id": "OWNED-BY-OPERATOR",
                "review_evidence": "assets/cover.rights.json",
                "source_url": "repo://X-SuperPlay-ContentOps#cover",
                "reviewed_by": "Xander", "reviewed_at": "2026-11-02",
                "attribution": "", "synthetic": False,
            },
        }
        _raises("IMAGE_ID_INVALID", lambda: build_package(
            project, _handoff(project), _input(project, images=[image, image]), ROOT))


def test_platform_mismatch_is_refused():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        _raises("PLATFORM_MISMATCH", lambda: build_package(
            project, _handoff(project, "x"), _input(project), ROOT))


def test_handoff_cannot_claim_publish_authorization():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        handoff = _handoff(project)
        payload = json.loads(handoff.read_text(encoding="utf-8"))
        payload["publish_authorized"] = True
        handoff.write_text(json.dumps(payload), encoding="utf-8")
        _raises("HANDOFF_PUBLISH_FLAG_INVALID", lambda: build_package(
            project, handoff, _input(project), ROOT))


def test_graphic_workflow_has_its_own_stages_and_cannot_borrow_video_names():
    document = new_workflow("article", "explorer", GRAPHIC_CONTRACT_ID)
    assert [stage["id"] for stage in document["stages"]] == [
        "brief", "outline", "draft", "images", "layout", "quality", "delivery"]
    assert "audio" not in [stage["id"] for stage in document["stages"]]


def test_graphic_gate_approves_in_order_and_invalidates_downstream_after_edit():
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        document = new_workflow("article", "explorer", GRAPHIC_CONTRACT_ID)
        artifacts = {
            "brief": '{"schema": "contentops.graphic-brief/v1", "topic": "test"}',
            "outline": '{"sections": ["one"]}',
            "draft": "# Draft\n\nBody.\n",
            "images": '{"images": []}',
            "layout": '{"preview": "preview.md"}',
            "quality": '{"overall": "PASS"}',
            "delivery": '{"state": "AWAITING_MANUAL_REVIEW"}',
        }
        for stage_id, text in artifacts.items():
            path = project / next(
                item["artifact"] for item in document["stages"] if item["id"] == stage_id)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            result = check_stage(project, document, stage_id)
            assert result["ok"], result
            approve_stage(project, document, stage_id, "Xander", confirm=True)
        save_workflow(project / "workflow.json", document)

        (project / "02_draft" / "draft.md").write_text("# Changed\n", encoding="utf-8")
        loaded = load_workflow(project / "workflow.json")
        result = check_stage(project, loaded, "images")
        assert not result["ok"]
        assert any("draft" in error for error in result["errors"])


def test_repo_owned_image_is_recorded_logically():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        rights = project / "assets" / "repo.rights.json"
        rights.write_text(json.dumps({
            "schema": "contentops.media-rights-review/v1",
            "license_id": "OWNED-BY-OPERATOR",
            "source_url": "repo://X-SuperPlay-ContentOps#screenshot",
            "reviewed_by": "Xander",
            "reviewed_at": "2026-11-02",
            "attribution": "",
            "synthetic": False,
        }), encoding="utf-8")
        data = {
            "title": "Repo evidence",
            "platform_id": "wechat_article",
            "draft": "draft.md",
            "images": [{
                "asset_id": "version_evidence",
                "path": "repo://projects/easel-review/sources/screenshots/12-easel-version-evidence.png",
                "alt": "Pinned Easel version evidence",
                "rights": {
                    "license_id": "OWNED-BY-OPERATOR",
                    "review_evidence": "assets/repo.rights.json",
                    "source_url": "repo://X-SuperPlay-ContentOps#screenshot",
                    "reviewed_by": "Xander",
                    "reviewed_at": "2026-11-02",
                    "attribution": "",
                    "synthetic": False,
                },
            }],
        }
        input_path = project / "repo-input.json"
        input_path.write_text(json.dumps(data), encoding="utf-8")
        package = build_package(project, _handoff(project), input_path, ROOT, ROOT)
        assert package["images"][0]["path"].startswith("repo://projects/easel-review/")
        assert package["images"][0]["scope"] == "repo"


def test_repo_path_cannot_escape_the_repository():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        _raises("PATH_INVALID", lambda: build_package(
            project, _handoff(project),
            _input(project, images=[{
                "asset_id": "escape", "path": "repo://../outside.png",
                "alt": "escape", "rights": {}}]), ROOT, ROOT))


def _bound_handoff(project: Path, bundle: dict) -> tuple[Path, Path]:
    from contentops.content_kernel import bundle_digest

    bundle_path = project / "bundle.json"
    bundle_path.write_text(json.dumps(bundle), encoding="utf-8")
    payload = json.loads(_handoff(project).read_text(encoding="utf-8"))
    payload.update({
        "bundle_sha256": bundle_digest(bundle),
        "bundle_path": "bundle.json",
        "bundle_scope": "project",
    })
    path = project / "bound-handoff.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path, bundle_path


def test_a_stale_handoff_is_refused_by_the_package_step():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        bundle = {"bundle_id": "CB-1", "source": {"source_id": "SRC-1"}}
        handoff, bundle_path = _bound_handoff(project, bundle)
        build_package(project, handoff, _input(project), bundle_root=project)

        bundle["source"]["topic_thesis"] = "Changed after the package was built."
        bundle_path.write_text(json.dumps(bundle), encoding="utf-8")
        _raises("BUNDLE_CHANGED",
                lambda: build_package(project, handoff, _input(project),
                                      bundle_root=project))


def test_an_unbound_handoff_is_refused_when_a_bundle_root_is_given():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        _raises("HANDOFF_UNBOUND",
                lambda: build_package(project, _handoff(project), _input(project),
                                      bundle_root=project))


def test_a_recorded_package_blocker_stops_delivery_before_any_external_write():
    """A package blocker must be enforced at the delivery seam, not merely logged.

    ``MultiChannelAdapter.pack`` only copies package blockers when a shared-copy
    lineage exists, so a package built from a handoff (``PLATFORM_PLACEHOLDER``)
    can otherwise reach the browser bridge with an empty per-platform blocker
    list. The delivery runner must classify the recorded blockers and refuse
    before Playwright, the CLI or an article file exists.
    """
    import types

    sys.path.insert(0, str(ROOT / "scripts"))
    import graphic_deliver  # noqa: PLC0415
    from contentops.platforms import wcs_bridge

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        package_file = tmp_path / "package.json"
        package_file.write_text(json.dumps({
            "bundle_id": "CB-1",
            "bundle_sha256": "a" * 64,
            "account": "explorer",
            "images": [],
            "blockers": ["PLATFORM_PLACEHOLDER"],
            "publish_authorized": False,
        }), encoding="utf-8")

        class _Draft:
            platform_id = "csdn"
            blockers: list = []          # pack() dropped the package blocker
            warnings: list = []
            registry_row: dict = {}
            native_format = "md"
            body = "b"
            title = "t"
            title_hint = "t"
            suggested_tags: list = []
            digest = ""

        class _Validation:
            ok = True
            blockers: list = []

        started: list = []
        writes: list = []
        cli_calls: list = []

        def _must_not_start(*_a, **_k):
            started.append("playwright")
            raise AssertionError("a recorded blocker must stop delivery before Playwright")

        fake_api = types.ModuleType("playwright.sync_api")
        fake_api.sync_playwright = _must_not_start

        saved = {
            "ids": graphic_deliver.mc.delivery_platform_ids,
            "build": graphic_deliver.mc.build_all,
            "cover": graphic_deliver._resolve_cover,
            "adapter": graphic_deliver._bridge_adapter,
            "prepare": graphic_deliver._prepare_article,
            "run": wcs_bridge.run_cli,
            "api": sys.modules.get("playwright.sync_api"),
            "mod": sys.modules.get("playwright"),
            "argv": list(sys.argv),
        }
        try:
            graphic_deliver.mc.delivery_platform_ids = lambda *a, **k: ("csdn",)
            graphic_deliver.mc.build_all = lambda *a, **k: [(_Draft(), _Validation(), {})]
            graphic_deliver._resolve_cover = lambda *a, **k: None
            graphic_deliver._bridge_adapter = lambda pid: "csdn"
            graphic_deliver._prepare_article = (
                lambda *a, **k: writes.append("article") or (tmp_path / "a.md"))
            wcs_bridge.run_cli = (
                lambda *a, **k: cli_calls.append("cli")
                or {"stdout": "", "bridge_connected": False, "returncode": 1})
            sys.modules["playwright"] = types.ModuleType("playwright")
            sys.modules["playwright.sync_api"] = fake_api
            sys.argv = ["graphic_deliver.py", "--package", str(package_file),
                        "--platforms", "csdn", "--output", str(tmp_path / "out.json")]
            with redirect_stdout(io.StringIO()):
                rc = graphic_deliver.main()
        finally:
            graphic_deliver.mc.delivery_platform_ids = saved["ids"]
            graphic_deliver.mc.build_all = saved["build"]
            graphic_deliver._resolve_cover = saved["cover"]
            graphic_deliver._bridge_adapter = saved["adapter"]
            graphic_deliver._prepare_article = saved["prepare"]
            wcs_bridge.run_cli = saved["run"]
            if saved["api"] is None:
                sys.modules.pop("playwright.sync_api", None)
            else:
                sys.modules["playwright.sync_api"] = saved["api"]
            if saved["mod"] is None:
                sys.modules.pop("playwright", None)
            else:
                sys.modules["playwright"] = saved["mod"]
            sys.argv = saved["argv"]

        assert started == [], started
        assert writes == [], writes
        assert cli_calls == [], cli_calls
        assert rc == 1, rc
        receipt = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
        assert receipt["results"][0]["status"] == "refused_by_gate", receipt


def test_blocker_permissions_are_not_one_flat_severity():
    """Each blocker revokes only the permission it actually governs."""
    placeholder = delivery_gate.blocker_permissions("PLATFORM_PLACEHOLDER")
    host = delivery_gate.blocker_permissions("HOST_CAPABILITY_UNVERIFIED")
    unknown = delivery_gate.blocker_permissions("SOMETHING_NEW")

    # Structural checks and draft previews are how a human sees the defect.
    for revoked in (placeholder, host, unknown):
        assert delivery_gate.STRUCTURAL_CHECK not in revoked
        assert delivery_gate.DRAFT_PREVIEW not in revoked

    # A PLANNED platform blocks delivery/external write but not production.
    assert delivery_gate.PLATFORM_DELIVERY in placeholder
    assert delivery_gate.EXTERNAL_WRITE in placeholder
    assert delivery_gate.FORMAL_PRODUCTION not in placeholder

    # An unverified host blocks formal production only.
    assert host == frozenset({delivery_gate.FORMAL_PRODUCTION})

    # An unknown code fails closed instead of being ignored.
    assert delivery_gate.FORMAL_PRODUCTION in unknown
    assert delivery_gate.PLATFORM_DELIVERY in unknown
    assert delivery_gate.EXTERNAL_WRITE in unknown


def test_a_delivery_blocker_refuses_the_draft_boundary():
    decision = delivery_gate.authorize_delivery(
        "csdn", blockers=["PLATFORM_PLACEHOLDER"])
    assert decision.outcome == delivery_gate.REFUSED, decision.to_dict()
    assert "HARD_BLOCKERS" in decision.reasons[0]

    shaped = delivery_gate.authorize_delivery(
        "csdn", blockers=["TITLE_OVER_HARD:30>25"])
    assert shaped.outcome == delivery_gate.REFUSED, shaped.to_dict()


def test_a_production_only_blocker_still_permits_a_manual_draft():
    decision = delivery_gate.authorize_delivery(
        "csdn", blockers=["HOST_CAPABILITY_UNVERIFIED"])
    assert decision.outcome == delivery_gate.DRAFT_ONLY, decision.to_dict()
    assert decision.allowed is True
    assert any("PRODUCTION_BLOCKED:HOST_CAPABILITY_UNVERIFIED" in condition
               for condition in decision.required_conditions), decision.to_dict()


def test_package_records_the_permission_each_blocker_controls():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(Path(tmp))
        package = build_package(project, _handoff(project), _input(project), ROOT)
        # The legitimate READY_FOR_MANUAL_PACKAGE contract is preserved.
        assert package["status"] == "AWAITING_MANUAL_REVIEW"
        permissions = package["blocker_permissions"]
        assert "PLATFORM_PLACEHOLDER" in permissions.get(
            delivery_gate.PLATFORM_DELIVERY, [])
        assert "HOST_CAPABILITY_UNVERIFIED" in permissions.get(
            delivery_gate.FORMAL_PRODUCTION, [])


def test_gate_allowed_legacy_delivery_is_deprecated():
    """Gate permission cannot reactivate the legacy writer."""
    import types

    sys.path.insert(0, str(ROOT / "scripts"))
    import graphic_deliver  # noqa: PLC0415
    from contentops.platforms import wcs_bridge

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        package_file = tmp_path / "package.json"
        package_file.write_text(json.dumps({
            "bundle_id": "CB-1",
            "bundle_sha256": "a" * 64,
            "account": "explorer",
            "images": [],
            "blockers": ["HOST_CAPABILITY_UNVERIFIED"],
            "publish_authorized": False,
        }), encoding="utf-8")

        class _Draft:
            platform_id = "csdn"
            blockers: list = []
            warnings: list = []
            registry_row: dict = {}
            native_format = "md"
            body = "b"
            title = "t"
            title_hint = "t"
            suggested_tags: list = []
            digest = ""

        class _Validation:
            ok = True
            blockers: list = []

        cli_calls: list = []

        fake_api = types.ModuleType("playwright.sync_api")
        fake_api.sync_playwright = lambda: cli_calls.append("playwright")

        saved = {
            "ids": graphic_deliver.mc.delivery_platform_ids,
            "build": graphic_deliver.mc.build_all,
            "cover": graphic_deliver._resolve_cover,
            "adapter": graphic_deliver._bridge_adapter,
            "prepare": graphic_deliver._prepare_article,
            "run": wcs_bridge.run_cli,
            "api": sys.modules.get("playwright.sync_api"),
            "mod": sys.modules.get("playwright"),
            "argv": list(sys.argv),
        }
        try:
            graphic_deliver.mc.delivery_platform_ids = lambda *a, **k: ("csdn",)
            graphic_deliver.mc.build_all = lambda *a, **k: [(_Draft(), _Validation(), {})]
            graphic_deliver._resolve_cover = lambda *a, **k: None
            graphic_deliver._bridge_adapter = lambda pid: "csdn"
            wcs_bridge.run_cli = lambda *a, **k: (
                cli_calls.append("cli") or {
                    "stdout": "✓ csdn\nhttps://example.invalid/draft/1\n同步完成\n",
                    "bridge_connected": True, "returncode": 0})
            sys.modules["playwright"] = types.ModuleType("playwright")
            sys.modules["playwright.sync_api"] = fake_api
            sys.argv = ["graphic_deliver.py", "--package", str(package_file),
                        "--platforms", "csdn", "--attach",
                        "--output", str(tmp_path / "out.json")]
            with redirect_stdout(io.StringIO()):
                rc = graphic_deliver.main()
        finally:
            graphic_deliver.mc.delivery_platform_ids = saved["ids"]
            graphic_deliver.mc.build_all = saved["build"]
            graphic_deliver._resolve_cover = saved["cover"]
            graphic_deliver._bridge_adapter = saved["adapter"]
            graphic_deliver._prepare_article = saved["prepare"]
            wcs_bridge.run_cli = saved["run"]
            if saved["api"] is None:
                sys.modules.pop("playwright.sync_api", None)
            else:
                sys.modules["playwright.sync_api"] = saved["api"]
            if saved["mod"] is None:
                sys.modules.pop("playwright", None)
            else:
                sys.modules["playwright"] = saved["mod"]
            sys.argv = saved["argv"]

        assert cli_calls == [], cli_calls
        assert rc == 2, rc
        receipt = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
        assert receipt["delivered"] == receipt["bridge_reported"] == 0, receipt
        assert receipt["results"][0]["status"] == "deprecated_entry_point"
        assert receipt["platform_verified"] is False, receipt
        assert receipt["published"] is False, receipt


def test_prepare_article_avoids_duplicate_h1() -> None:
    import sys
    from types import SimpleNamespace
    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import graphic_deliver

    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        already = SimpleNamespace(platform_id="zhihu", title="测试标题", title_hint="", body="# 测试标题\n\n正文内容")
        p1 = graphic_deliver._prepare_article(already, work)
        text1 = p1.read_text(encoding="utf-8")
        assert text1.count("# 测试标题") == 1, text1

        plain = SimpleNamespace(platform_id="csdn", title="测试标题", title_hint="", body="正文内容")
        p2 = graphic_deliver._prepare_article(plain, work)
        text2 = p2.read_text(encoding="utf-8")
        assert text2.startswith("# 测试标题\n\n正文内容"), text2
def test_platform_policy_and_projection():
    base = "x-superplay-1024"
    future = "x-superplay-future-intelligence"
    assert graphic_specs.allowed_accounts("wechat_article") == [future, base]
    assert graphic_specs.allowed_accounts("x") == ["x-superplay-english", base, future]
    for pid in ("zhihu", "juejin", "toutiao", "csdn", "weibo"):
        assert graphic_specs.allowed_accounts(pid) == [future, base]
    assert graphic_specs.rules("weibo")["native_format"] == "html"
    assert graphic_specs.spec("weibo")["pack_projection"] == "text"
    assert graphic_specs.shape("weibo", "Headline", "Body")["body"] == "Headline Body"


def test_weibo_keeps_comparisons_and_flags_unsupported_code_or_formula():
    text = "结果：1 < 2 且 3 > 2。1<2; 3>2; a<b && c>d。"
    shaped = graphic_specs.shape("weibo", "比较", text)
    assert text in shaped["body"] and not shaped["blockers"], shaped
    html = "<p>比较 <strong>重点</strong> 1 &lt; 2，3 &gt; 2，\x60a&lt;b\x60。</p>"
    shaped = graphic_specs.shape("weibo", "", html)
    assert "重点 1 < 2，3 > 2，a&lt;b。" in shaped["body"], shaped
    assert "<p>" not in shaped["body"] and "<strong>" not in shaped["body"]
    shaped = graphic_specs.shape("weibo", "", "内联 \x60a<b>c\x60\n\x60\x60\x60python\nf()\n\x60\x60\x60\n$$x<y$$")
    assert "a<b>c" in shaped["body"] and "$$x<y$$" in shaped["body"]
    assert "f()" not in shaped["body"]
    assert {"PLAIN_TEXT_CODE_REMOVED", "PLAIN_TEXT_MATH_REVIEW"} <= {
        item.split(":", 1)[0] for item in shaped["blockers"]
    }


def test_local_platform_pack_preserves_comparisons_and_usable_sources():
    from html.parser import HTMLParser

    class Links(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.hrefs = []
            self.text = []

        def handle_starttag(self, tag, attrs):
            if tag == "a":
                self.hrefs.append(dict(attrs)["href"])

        def handle_data(self, data):
            self.text.append(data)

    with tempfile.TemporaryDirectory() as tmp:
        from process_utils import hidden_run
        project = _project(Path(tmp)).resolve()
        draft_page = (
            "# 本地测试\\n\\n1 < 2 且 3 > 2，且 a<b && c>d。\\n\\n"
            "来源：[说明](https://example.org/docs?q=2&amp;v=3) 及 <https://example.com/guide>。"
            "保留普通（括号）与 [空]()、[未确认路径](/preview)。\\n\\n"
            "\x60[代码字面](https://example.net/not-a-link)\x60\\n"
        ).replace("\\n", "\n")
        (project / "draft.md").write_text(draft_page, encoding="utf-8")
        package = build_package(project, _handoff(project), _input(project), ROOT)
        package_path = write_package(project, package)["package"]
        out = project / "offline-output"
        run = hidden_run([sys.executable, str(ROOT / "scripts" / "platform_delivery.py"), "pack",
                          "--package", str(package_path), "--platforms", "wechat_article,weibo",
                          "--out", str(out)], capture_output=True, text=True,
                         encoding="utf-8", timeout=50)
        index = json.loads(run.stdout)
        assert not index["network_called"] and not index["published"], index
        result = json.loads((out / "wechat_article.draft.json").read_text(encoding="utf-8"))
        assert 'href="https://example.org/docs?q=2&amp;v=3"' in result["body"], result
        parser = Links()
        parser.feed(result["body"])
        assert parser.hrefs == ["https://example.org/docs?q=2&v=3", "https://example.com/guide"], parser.hrefs
        visible = " ".join(parser.text)
        assert "说明" in visible and "https://example.org/docs?q=2&v=3" in visible
        assert "保留普通（括号）" in visible and "来源链接未激活" in visible
        assert any(x.startswith("WECHAT_NATIVE_LINKS_UNVERIFIED") for x in result["warnings"])
        assert any(x.startswith("HTML_LINK_DEGRADED") for x in result["warnings"])
        weibo = json.loads((out / "weibo.draft.json").read_text(encoding="utf-8"))
        assert "1 < 2 且 3 > 2，且 a<b && c>d。" in weibo["body"], weibo


def test_draft_attempt_never_resends_unknown_and_does_not_reclassify_failures():
    sys.path.insert(0, str(ROOT / "scripts"))
    from contentops.platforms.draft_attempts import submit_draft_once as _submit_draft_once

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        article = root / "post.md"
        article.write_bytes(b"reviewed test article")
        kwargs = {"state_root": root / "attempts", "article": article, "title": "test", "cover": None}
        responses = {
            "csdn": {"returncode": 124, "stdout": ""},
            "weibo": {"returncode": 1, "stdout": "✗ failed"},
            "zhihu": {"returncode": 0, "stdout": "✓ draft\nhttps://example.org/draft"},
        }
        calls = []
        for platform, response in responses.items():
            def fake_send():
                calls.append(platform)
                assert kwargs["state_root"].is_dir()
                return response
            first = _submit_draft_once(platform=platform, send=fake_send, **kwargs)
            second = _submit_draft_once(platform=platform, send=fake_send, **kwargs)
            expected = ("bridge_reported", "previous_bridge_reported") if platform == "zhihu" else (
                "unknown_outcome", "reconciliation_required")
            assert (first["status"], second["status"]) == expected
        assert calls == list(responses)
        assert first["attempt_id"] == second["attempt_id"]
        assert "example.org" not in str(first) + str(second)
        attempt = next(x for x in kwargs["state_root"].iterdir() if x.name.startswith(first["attempt_id"]))
        saved = attempt / "confirmed.json"
        record = json.loads(saved.read_text(encoding="utf-8"))
        assert set(record) == {"state", "attempt_sha256", "locator_sha256"}, record
        assert record["attempt_sha256"] == attempt.name
        assert record["locator_sha256"] == hashlib.sha256(b"https://example.org/draft").hexdigest()
        saved.write_text("incomplete", encoding="utf-8")
        assert _submit_draft_once(platform="zhihu", send=fake_send, **kwargs)["status"] == "reconciliation_required"

        def interrupt():
            raise KeyboardInterrupt
        try:
            _submit_draft_once(platform="toutiao", send=interrupt, **kwargs)
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError("interruption was unexpectedly converted to a success")
        assert _submit_draft_once(platform="toutiao", send=fake_send, **kwargs)["status"] == "reconciliation_required"
        assert calls == list(responses)

        article.unlink()
        assert _submit_draft_once(platform="juejin", send=fake_send, **kwargs)["status"] == "attempt_state_unavailable"
        assert calls == list(responses)
        article.write_bytes(b"reviewed test article")
        assert _submit_draft_once(platform="juejin", send=lambda: responses["zhihu"], **kwargs)["status"] == "bridge_reported"



def test_concurrent_platform_reconciliation():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from contentops.platforms.draft_attempts import reconcile_draft, submit_draft_once

    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor() as pool:
        root = Path(tmp)
        article = root / "article"
        article.write_bytes(b"body")
        started, release = Event(), Event()
        calls = []

        def send():
            calls.append(1)
            started.set()
            release.wait(5)
            raise TimeoutError()

        kwargs = dict(state_root=root / "state", platform="zhihu", account="one",
                      article=article, title="article", cover=None, send=send)
        first = pool.submit(submit_draft_once, **kwargs)
        assert started.wait(3)
        try:
            assert submit_draft_once(**kwargs)["status"] == "reconciliation_required"
        finally:
            release.set()
        assert first.result()["status"] == "unknown_outcome"
        reconcile_draft(next((root / "state").iterdir()), reviewer="operator",
                        confirmed_url="https://example.org/drafts/123")
        assert submit_draft_once(**kwargs)["status"] == "manually_reconciled"
        assert calls == [1]


def test_shared_ai_cliches_compose_across_graphic_platforms():
    """All five CN graphic validators share one base cliché list plus extras."""
    from contentops.graphic import toutiao_theme, zhihu_theme
    from contentops.platforms import (
        csdn_delivery,
        juejin_delivery,
        platform_audit,
        weibo_draft,
    )

    shared = set(platform_audit.SHARED_AI_CLICHES)
    assert len(shared) >= 6
    lists = {
        "zhihu": zhihu_theme.AI_CLICHES,
        "toutiao": toutiao_theme.AI_CLICHE_PATTERNS,
        "juejin": juejin_delivery.AI_CLICHE_PATTERNS,
        "csdn": csdn_delivery.AI_SLOP_PHRASES,
        "weibo": weibo_draft.AI_CLICHE_PHRASES,
    }
    for name, phrases in lists.items():
        assert shared.issubset(phrases), f"{name} missing shared clichés"
        assert len(phrases) == len(set(phrases)), f"{name} has duplicate clichés"

    # Platform-specific extras stay isolated (Toutiao clickbait is not shared).
    assert "震惊" in toutiao_theme.CLICKBAIT_PATTERNS
    assert "震惊" not in platform_audit.SHARED_AI_CLICHES
    assert "生态位" in weibo_draft.AI_CLICHE_PHRASES
    assert "生态位" not in juejin_delivery.AI_CLICHE_PATTERNS

    # compose_ai_cliches preserves order and deduplicates.
    composed = platform_audit.compose_ai_cliches(("自定义", "赋能", "自定义"))
    assert composed == (*platform_audit.SHARED_AI_CLICHES, "自定义")

    # find_ai_cliches matches shared + extra phrases deterministically.
    assert platform_audit.find_ai_cliches("") == []
    assert platform_audit.find_ai_cliches("综上所述，我们需要赋能团队，再聊自定义。", composed) == [
        "综上所述",
        "赋能",
        "自定义",
    ]
    assert juejin_delivery.find_ai_cliches("总而言之，全链路闭环。") == [
        "总而言之",
        "全链路闭环",
    ]


def test_internal_metadata_leak_detection():
    """Governance fields and legal disclaimers must never leak into reader copy."""
    from contentops.platforms import platform_audit

    clean = "这里只拆 Gaobao-Advisor 的源码结构，不做线上压测。"
    assert platform_audit.find_internal_metadata_leaks(clean) == {
        "blockers": [],
        "warnings": [],
    }

    leaked = (
        "> 说明：本文依据公开官方文档与本地源码静态核验编写，"
        "未宣称真实生产环境录取概率或线上 SLA；`production_ready: false`，"
        "`publish_authorized: false`。"
    )
    res = platform_audit.find_internal_metadata_leaks(leaked)
    assert "INTERNAL_METADATA_LEAK:production_ready" in res["blockers"]
    assert "INTERNAL_METADATA_LEAK:publish_authorized" in res["blockers"]
    assert "INTERNAL_DISCLAIMER_TONE:no_production_claim" in res["warnings"]
    assert "INTERNAL_DISCLAIMER_TONE:online_sla_disclaimer" in res["warnings"]

    audited = platform_audit.audit(
        "juejin", "三层架构", leaked, rules={"recommended_tags": 3, "summary_max": 100}
    )
    assert "INTERNAL_METADATA_LEAK:production_ready" in audited["blockers"]

    style = platform_audit.audit_copy_style(leaked)
    assert "INTERNAL_METADATA_LEAK:production_ready" in style["internal_leak_blockers"]
    assert "INTERNAL_DISCLAIMER_TONE:online_sla_disclaimer" in style["internal_leak_warnings"]

    # Local-only wording and host absolute paths must also be caught.
    local_ref = r"在我本地的源码仓库 D:\Projects\demo 里可以看到。"
    local_res = platform_audit.find_internal_metadata_leaks(local_ref)
    assert "INTERNAL_METADATA_LEAK:host_windows_path" in local_res["blockers"]
    assert "INTERNAL_DISCLAIMER_TONE:local_only_reference" in local_res["warnings"]

    # Reference link parity ensures adaptations do not silently drop master URLs.
    master = "参考：https://docs.langchain.com/a 与 https://github.com/org/repo"
    dropped = "参考：https://docs.langchain.com/a"
    parity_fail = platform_audit.audit_reference_link_parity(master, dropped)
    assert parity_fail["ok"] is False
    assert parity_fail["missing_urls"] == ["https://github.com/org/repo"]
    parity_ok = platform_audit.audit_reference_link_parity(master, master)
    assert parity_ok["ok"] is True
    assert parity_ok["missing_urls"] == []


TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"FAIL {test.__name__}: {type(exc).__name__}: {exc}")
        else:
            print(f"ok   {test.__name__}")
    print(f"{len(TESTS) - failures}/{len(TESTS)} ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
