#!/usr/bin/env python3
"""A 图文 (graphic/text) mother copy can start without a video project.

Before this, the only path from a topic to a graphic draft was a verbatim
projection of an already-reviewed VIDEO project: `shared_copy` refuses a
non-VIDEO source. An operator who just wanted a long-form article had to invent
a video project first. `scripts/graphic_project.py new` is the independent
entrance; it scaffolds everything that is mechanical and stops at every human
gate (research approval, copy review, image rights).

These tests pin the scaffold, the intent shape the research gate expects, and
the delivery-only handoff rows for juejin / toutiao / weibo.

Run: python tests/test_graphic_project.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import graphic_project  # noqa: E402
from contentops.content_kernel import bundle as bundle_mod  # noqa: E402
from contentops.content_kernel.handoff import (  # noqa: E402
    GRAPHIC_TEXT,
    HandoffError,
    build_handoff,
    load_bundle_for_handoff,
    write_handoff,
)
from contentops.workflow import copy_review, preresearch  # noqa: E402

SOURCES = ["https://www.anthropic.com/engineering/building-effective-agents",
           "https://openai.com/index/a-practical-guide-to-building-agents/"]


def _new(tmp: Path, **overrides) -> Path:
    args = SimpleNamespace(
        slug="workflow-vs-agent",
        title="Workflow 与 Deep Agent：什么时候用固定流程，什么时候用动态 Agent",
        topic="Workflow 与 Deep Agent 的适用边界",
        thesis="固定流程与动态 Agent 各有适用边界，选择取决于任务的可预测性与容错预算。",
        account="explorer",
        platform="wechat_article",
        source=list(SOURCES),
        image_channel="undecided",
        projects_dir=str(tmp),
        force=False,
    )
    for key, value in overrides.items():
        setattr(args, key, value)
    code = graphic_project.new(args)
    assert code == 0, code
    return tmp / args.slug


def test_scaffold_writes_the_standalone_project_shape() -> None:
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw))
        for relative in ("project.yaml", "bundle.json", "draft.md",
                         "graphic-input.json", "00_brief/brief.json",
                         "00_brief/evidence-pack.json",
                         "00_preresearch/content-intent.json",
                         "bundle-review.md"):
            assert (project / relative).is_file(), relative
        assert not (project / "receipts/bundle-handoff-graphic_text.json").exists()
        yaml_text =(project / "project.yaml").read_text(encoding="utf-8")
        assert "format: GRAPHIC_TEXT" in yaml_text
        assert "aspect_ratio: 9:16" not in yaml_text
        assert "douyin" not in yaml_text


def test_the_intent_passes_the_research_gate_shape() -> None:
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw))
        problems = preresearch._validate_intent(project)
        assert not problems, problems
        intent = json.loads((project / "00_preresearch/content-intent.json")
                            .read_text(encoding="utf-8"))
        assert intent["target_pipeline"] == "GRAPHIC_TEXT"
        assert intent["route_mode"] == "USER_TOPIC"


def test_the_bundle_is_structurally_valid() -> None:
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw))
        document = json.loads((project / "bundle.json").read_text(encoding="utf-8"))
        assert document["status"] == "draft"
        assert bundle_mod.validate_bundle(document, require_approved=False) == []


def test_evidence_pack_starts_unverified_so_the_gate_cannot_pass_by_existing() -> None:
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw))
        pack = json.loads((project / "00_brief/evidence-pack.json")
                          .read_text(encoding="utf-8"))
        assert len(pack["items"]) == len(SOURCES)
        assert all(not item["excerpt"] for item in pack["items"])


def _build(project: Path, platform=None, slug=None):
    bundle = load_bundle_for_handoff(project / "bundle.json")
    return build_handoff(
        bundle, "explorer", GRAPHIC_TEXT,
        project_slug=slug or project.name,
        source_map={bundle["source"]["source_id"]: "SRC-X"},
        bundle_path=project / "bundle.json", repo_root=ROOT,
        project_dir=project, platform_id=platform, registry_root=ROOT)


def _refusal(project, code, **kwargs):
    try:
        _build(project, **kwargs)
    except HandoffError as exc:
        assert exc.code == code, exc
    else:
        raise AssertionError("handoff accepted without current approval")


def _review_fixture(project):
    from test_precopy_research import _valid_artifacts
    from test_graphic_workflow import _project, _input
    graphic_path = project / "graphic-input.json"
    graphic = json.loads(graphic_path.read_text(encoding="utf-8"))
    _project(project)
    graphic["images"] = json.loads(_input(project).read_text(encoding="utf-8"))["images"]
    graphic["cover"] = dict(graphic["images"][0])
    graphic["tags"] = ["Agent", "RAG"]
    graphic["summary"] = "一条可独立阅读的技术观察。"
    graphic["platform_categories"] = {"juejin": "人工智能"}
    graphic_path.write_text(json.dumps(graphic, ensure_ascii=False), encoding="utf-8")
    intent = json.loads((project / "00_preresearch/content-intent.json").read_text(encoding="utf-8"))
    _valid_artifacts(project, intent)
    preresearch.approve(project, reviewer="Synthetic Reviewer", opinion="Fixture approval")
    (project / "draft.md").write_text(
        "# 技术边界\n\n用证据解释限制：\n\n"
        "[一](https://example.invalid/one) [二](https://example.invalid/two) "
        "[三](https://example.invalid/three)\n\n```python\nprint(1)\n```\n", encoding="utf-8")
    bundle = load_bundle_for_handoff(project / "bundle.json")
    bundle["source"]["permission_refs"] = [r + "#citation-only" for r in bundle["source"]["source_refs"]]
    (project / "bundle.json").write_text(json.dumps(bundle), encoding="utf-8")
    from bundle_review_fixture import evidence
    evidence(project, bundle)
    copy_review.decide_graphic_bundle(
        project, reviewer="Synthetic Reviewer", opinion="Fixture brief, copy and assets",
        reviewed_at="2026-12-18T00:00:00Z", repo_root=ROOT)


def test_open_preview_does_not_create_handoff_or_approval():
    from contentops.graphic.render import render_project
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw))
        preview = render_project(project)
        assert preview.is_file() and "<html" in preview.read_text(encoding="utf-8")
        _refusal(project, "BUNDLE_NOT_APPROVED")
        assert not (project / copy_review.RECORD).exists()


def test_manual_status_edit_is_not_an_approval():
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw))
        path = project / "bundle.json"
        bundle = load_bundle_for_handoff(path)
        path.write_text(json.dumps({**bundle, "status": "approved"}), encoding="utf-8")
        _refusal(project, "GRAPHIC_BUNDLE_REVIEW_REQUIRED")


def test_handoff_and_assets_have_current_signed_identity():
    from contentops.content_kernel.handoff import verify_bundle_unchanged
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw))
        _review_fixture(project)
        for pid in ("x", "juejin", "toutiao", "weibo"):
            handoff = _build(project, platform=pid)
            assert handoff["platform"]["platform_id"] == pid
            assert handoff["state"] == "READY_FOR_MANUAL_PACKAGE"
            assert handoff["publish_authorized"] is False
        _refusal(project, "GRAPHIC_BUNDLE_REVIEW_REQUIRED", slug="different-project")
        asset = project / "assets/cover.png"
        asset.write_bytes(asset.read_bytes() + b"new version")
        _refusal(project, "GRAPHIC_BUNDLE_REVIEW_REQUIRED")
        try:
            verify_bundle_unchanged(handoff, repo_root=ROOT, project_dir=project)
        except HandoffError as exc:
            assert exc.code == "GRAPHIC_BUNDLE_REVIEW_REQUIRED"
        else:
            raise AssertionError("previous handoff survived image drift")


def test_a_single_reviewed_mother_exports_six_files_and_one_native_x_input():
    from contentops.graphic.package import build_package, write_package
    from contentops.platforms import graphic_specs
    import graphic_offline

    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw), title="技术边界")
        _review_fixture(project)
        path = write_handoff(project, _build(project, platform="wechat_article"), repo_root=ROOT)
        package = build_package(project, path, project / "graphic-input.json", ROOT, ROOT, bundle_root=ROOT)
        write_package(project, package, ROOT)
        batch = graphic_offline.build(ROOT, project, graphic_specs.GRAPHIC_PLATFORM_IDS)
        assert len(batch["platforms"]) == 7
        assert batch["external_action"] == "none"
        output = project / batch["native_dir"]
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        artifacts = {row["platform"]: row for row in manifest["artifacts"]}
        for platform in graphic_specs.DELIVERY_GRAPHIC_IDS:
            assert (output / artifacts[platform]["file"]).is_file(), artifacts[platform]
        assert artifacts["juejin"]["category"] == "人工智能"
        cover_preview = artifacts["wechat_article"]["cover"]["preview_file"]
        assert (output / cover_preview).is_file()
        assert cover_preview in (output / manifest["styled_wechat_article"]["file"]).read_text(encoding="utf-8")
        assert "<article>" in (output / artifacts["toutiao"]["file"]).read_text(encoding="utf-8")
        assert "```python" in (output / artifacts["csdn"]["file"]).read_text(encoding="utf-8")
        x_input = json.loads((output / "x-native-input.json").read_text(encoding="utf-8"))
        assert x_input["mother_sha256"] == package["draft"]["sha256"]
        assert x_input["publish_authorized"] is False
        assert x_input["status"] == "NEEDS_NATIVE_REVIEW"
        resumed = graphic_offline.build(ROOT, project, graphic_specs.GRAPHIC_PLATFORM_IDS)
        assert resumed["batch"] == batch["batch"]
        only = graphic_offline.build(ROOT, project, ("zhihu", "weibo"))
        assert [row["platform"] for row in only["platforms"]] == ["zhihu", "weibo"]


def test_unreviewed_cover_cannot_reach_graphic_package():
    from contentops.graphic.package import build_package, GraphicPackageError
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw))
        _review_fixture(project)
        handoff = write_handoff(project, _build(project, platform="wechat_article"), repo_root=ROOT)
        graphic = project / "graphic-input.json"
        payload = json.loads(graphic.read_text(encoding="utf-8"))
        payload["cover"].pop("rights")
        graphic.write_text(json.dumps(payload), encoding="utf-8")
        try:
            build_package(project, handoff, graphic, ROOT, ROOT, bundle_root=ROOT)
        except GraphicPackageError as exc:
            assert exc.code == "GRAPHIC_BUNDLE_REVIEW_REQUIRED"
        else:
            raise AssertionError("asset plan change left the earlier approval current")
        try:
            copy_review.decide_graphic_bundle(
                project, reviewer="Synthetic Reviewer", opinion="Fixture review",
                reviewed_at="2026-12-18T00:00:00Z", repo_root=ROOT)
        except GraphicPackageError as exc:
            assert exc.code == "COVER_PROOF_INVALID"
        else:
            raise AssertionError("unreviewed cover was approved")


def test_x_is_available_but_xiaohongshu_is_not_in_the_graphic_scaffold():
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw), platform="x")
        payload = json.loads((project / "graphic-input.json").read_text(encoding="utf-8"))
        assert payload["platform_id"] == "x"
        assert len(payload["suitable_platforms"]) == 7
        assert "xiaohongshu_image" not in payload["suitable_platforms"]


TESTS: List[Tuple[str, Callable[[], None]]] = [
    (name, obj) for name, obj in sorted(globals().items())
    if name.startswith("test_") and callable(obj)
]


def main() -> int:
    failures: List[Tuple[str, str]] = []
    for name, fn in TESTS:
        try:
            fn()
            print(f"[ OK ] {name}")
        except Exception as exc:  # noqa: BLE001
            failures.append((name, repr(exc)))
            print(f"[FAIL] {name}: {exc!r}")
    if failures:
        print(f"\n{len(failures)} test(s) failed")
        return 1
    print(f"\nAll {len(TESTS)} graphic project tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
