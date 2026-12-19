"""Graphic line: a manual package that cannot pretend to be published.

Run: python tests/test_graphic_workflow.py
"""

from __future__ import annotations

import base64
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
            "api": sys.modules.get("playwright.sync_api"),
            "mod": sys.modules.get("playwright"),
            "argv": list(sys.argv),
        }
        try:
            graphic_deliver.mc.delivery_platform_ids = lambda *a, **k: ("csdn",)
            graphic_deliver.mc.build_all = lambda *a, **k: [(_Draft(), _Validation(), {})]
            graphic_deliver._resolve_cover = lambda *a, **k: None
            graphic_deliver._bridge_adapter = lambda pid: "csdn"
            graphic_deliver._prepare_article = lambda *a, **k: tmp_path / "a.md"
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
        assert receipt["delivered"] == 1, receipt
        assert receipt["published"] is False, receipt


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
