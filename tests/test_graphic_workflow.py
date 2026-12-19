"""Graphic line: a manual package that cannot pretend to be published.

Run: python tests/test_graphic_workflow.py
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic import (  # noqa: E402
    GraphicPackageError,
    build_package,
    write_package,
)
from contentops.platforms import delivery_gate  # noqa: E402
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


def test_platform_pack_reports_cover_offline_and_retains_explicit_omit():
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

        def pack():
            with redirect_stdout(io.StringIO()):
                code = platform_delivery.cmd_pack(args)
            result = json.loads((target / "index.json").read_text(encoding="utf-8"))
            assert result["network_called"] is False
            return code, result["platforms"][0]["cover"]

        _, cover = pack()
        assert cover["state"] == "ADVISORY" and cover["target_ratio"] == "2.35:1"
        image.write_bytes(b"corrupt local copy")
        code, cover = pack()
        assert code == 1 and cover["state"] == "BLOCKED"
        draft_file = target / "wechat_article.draft.json"
        assert cover["reason"] in json.loads(draft_file.read_text(encoding="utf-8"))["blockers"]
        receipt_file = target / "wechat_article.receipt.json"
        assert cover["reason"] in json.loads(receipt_file.read_text(encoding="utf-8"))["blockers"]
        args.no_cover = True
        _, cover = pack()
        assert cover["reason"] == "EXPLICIT_NO_COVER"
        assert "cover_asset_id" not in json.loads(draft_file.read_text(encoding="utf-8"))
        assert json.loads(receipt.read_text(encoding="utf-8"))["cover_asset_id"] == "cover"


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
            "brief": '{"topic": "test"}',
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
            "run": graphic_deliver.run_cli,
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
            graphic_deliver.run_cli = (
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
            graphic_deliver.run_cli = saved["run"]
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


def test_a_production_only_blocker_does_not_stop_a_manual_draft_delivery():
    """The mirror of the negative test: only delivery-scoped blockers refuse."""
    import types

    sys.path.insert(0, str(ROOT / "scripts"))
    import graphic_deliver  # noqa: PLC0415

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

        class _Sync:
            def __enter__(self):
                return object()

            def __exit__(self, *_exc):
                return False

        fake_api = types.ModuleType("playwright.sync_api")
        fake_api.sync_playwright = lambda: _Sync()

        saved = {
            "ids": graphic_deliver.mc.delivery_platform_ids,
            "build": graphic_deliver.mc.build_all,
            "cover": graphic_deliver._resolve_cover,
            "adapter": graphic_deliver._bridge_adapter,
            "prepare": graphic_deliver._prepare_article,
            "run": graphic_deliver.run_cli,
            "attempt_root": graphic_deliver.ATTEMPT_ROOT,
            "api": sys.modules.get("playwright.sync_api"),
            "mod": sys.modules.get("playwright"),
            "argv": list(sys.argv),
        }
        try:
            graphic_deliver.mc.delivery_platform_ids = lambda *a, **k: ("csdn",)
            graphic_deliver.mc.build_all = lambda *a, **k: [(_Draft(), _Validation(), {})]
            graphic_deliver._resolve_cover = lambda *a, **k: None
            graphic_deliver._bridge_adapter = lambda pid: "csdn"
            graphic_deliver.ATTEMPT_ROOT = tmp_path / "attempts"
            graphic_deliver.run_cli = lambda *a, **k: (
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
            graphic_deliver.run_cli = saved["run"]
            graphic_deliver.ATTEMPT_ROOT = saved["attempt_root"]
            if saved["api"] is None:
                sys.modules.pop("playwright.sync_api", None)
            else:
                sys.modules["playwright.sync_api"] = saved["api"]
            if saved["mod"] is None:
                sys.modules.pop("playwright", None)
            else:
                sys.modules["playwright"] = saved["mod"]
            sys.argv = saved["argv"]

        assert cli_calls == ["cli"], cli_calls
        assert rc == 0, rc
        receipt = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
        assert receipt["delivered"] == receipt["bridge_reported"] == 1, receipt
        assert receipt["platform_verified"] is False, receipt
        assert receipt["published"] is False, receipt


def test_draft_attempt_never_resends_unknown_and_does_not_reclassify_failures():
    sys.path.insert(0, str(ROOT / "scripts"))
    from graphic_deliver import _submit_draft_once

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
