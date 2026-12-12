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
)
from contentops.workflow import preresearch  # noqa: E402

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
                         "receipts/bundle-handoff-graphic_text.json"):
            assert (project / relative).is_file(), relative
        yaml_text = (project / "project.yaml").read_text(encoding="utf-8")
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
        assert bundle_mod.validate_bundle(document) == []


def test_evidence_pack_starts_unverified_so_the_gate_cannot_pass_by_existing() -> None:
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw))
        pack = json.loads((project / "00_brief/evidence-pack.json")
                          .read_text(encoding="utf-8"))
        assert len(pack["items"]) == len(SOURCES)
        assert all(not item["excerpt"] for item in pack["items"])


def test_the_handoff_binds_a_repo_or_project_scoped_bundle() -> None:
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw))
        handoff = json.loads(
            (project / "receipts/bundle-handoff-graphic_text.json")
            .read_text(encoding="utf-8"))
        assert handoff["content_format"] == GRAPHIC_TEXT
        assert handoff["bundle_scope"] in ("repo", "project")
        assert handoff["state"] == "READY_FOR_MANUAL_PACKAGE"
        assert handoff["publish_authorized"] is False


def test_the_handoff_accepts_the_three_delivery_only_targets() -> None:
    with tempfile.TemporaryDirectory() as raw:
        project = _new(Path(raw))
        bundle = load_bundle_for_handoff(project / "bundle.json")
        for pid in ("juejin", "toutiao", "weibo"):
            handoff = build_handoff(
                bundle, "explorer", GRAPHIC_TEXT,
                project_slug="workflow-vs-agent",
                source_map={bundle["source"]["source_id"]: "SRC-X"},
                bundle_path=project / "bundle.json", repo_root=ROOT,
                project_dir=project, platform_id=pid, registry_root=ROOT)
            assert handoff["platform"]["platform_id"] == pid
            assert handoff["platform"]["status"] == "UNVERIFIED"
            assert handoff["platform"]["delivery"] == "MANUAL_PACKAGE_ONLY"


def test_x_cannot_be_chosen_as_the_scaffold_platform() -> None:
    with tempfile.TemporaryDirectory() as raw:
        try:
            _new(Path(raw), platform="x")
        except SystemExit:
            return
        raise AssertionError("x must not be an accepted graphic platform")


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
