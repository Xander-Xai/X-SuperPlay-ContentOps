"""Synthetic upstream receipts for delivery tests; never used by production code."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.workflow import copy_review, creator_grill, preresearch  # noqa: E402


_GRILL = """# Creator POV Grill

## Q1 — stance
- **问题**：哪条判断最反直觉？
- **我的回答**：可验证的边界比把更多能力堆进单个代理更重要。

## Q2 — experience
- **问题**：实际踩过什么坑？
- **我的回答**：我们曾因重试没有边界，排查时发现同一操作重复执行。

## Q3 — tradeoff
- **问题**：什么时候应该劝退？
- **我的回答**：固定步骤或不可回滚写操作，我会先用确定性流程。
"""


def prepare_research_and_grill(project: Path, account_slug: str) -> None:
    """Create synthetic approved research plus a fingerprint-bound grill."""
    research = Path(project)
    folder = research / preresearch.RESEARCH_DIR
    folder.mkdir(parents=True, exist_ok=True)
    intent = {
        "schema": preresearch.INTENT_SCHEMA,
        "account_id": account_slug,
        "account_profile_version": "workflow-fixture@v1",
        "route_mode": "USER_TOPIC",
        "topic": f"Synthetic workflow fixture for {research.name}",
        "route_context": {"mode": "USER_TOPIC", "topic_origin": "USER_INPUT"},
    }
    (folder / "content-intent.json").write_text(
        json.dumps(intent, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "project-reading.md").write_text(
        "# Fixture research\n\n"
        "Reviewed the selected source, its explicit claim limits and the platform delivery contract.\n\n"
        "The entrypoint is `scripts/x_deliver.py`; the shared delivery gate is `src/contentops/platforms/graphic_brief.py`; the workflow contract is in `docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md`.\n\n"
        "The synthetic evidence references below are isolated test inputs, not production findings.\n\n"
        "This fixture checks that signed research, creator perspective and copy review are linked.\n",
        encoding="utf-8")
    (folder / "outline.md").write_text(
        "# Outline\n\n"
        "## Mechanism\n- State the tested workflow and its observable result.\n\n"
        "## Limit\n- Keep unknown platform behavior outside the synthetic evidence.\n\n"
        "## Test boundary\n- Verify links between research, creator answers and reviewed copy.\n",
        encoding="utf-8")
    (folder / "evidence-list.json").write_text(json.dumps({
        "schema": "contentops.precopy-research-evidence/v1",
        "items": [
            {"id": "S1", "kind": "primary", "title": "Source one", "url": "https://example.org/one"},
            {"id": "S2", "kind": "primary", "title": "Source two", "url": "https://example.org/two"},
            {"id": "S3", "kind": "official", "title": "Source three", "url": "https://example.org/three"},
        ],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "boundary.md").write_text(
        "# Boundary\n\nNo production or publication claim is made by this fixture.\n"
        "- `production_ready: false`\n- `publish_authorized: false`\n", encoding="utf-8")
    report = preresearch.check(research)
    if report.get("state") != "AWAITING_APPROVAL":
        raise AssertionError(f"fixture research invalid: {report}")
    preresearch.approve(research, reviewer="FixtureReviewer", opinion="Synthetic test research approved")
    grill = research / creator_grill.GRILL_FILE
    grill.parent.mkdir(parents=True, exist_ok=True)
    grill.write_text(_GRILL, encoding="utf-8")
    creator_grill.confirm_creator_grill(
        research, reviewer="FixtureReviewer", opinion="Synthetic test answers confirmed")


def approve_delivery_copy(project: Path, *, reviewer: str = "FixtureReviewer") -> None:
    copy_review.decide_delivery(
        Path(project), status_value="APPROVED", reviewer=reviewer,
        opinion="Synthetic test copy approved", reviewed_at="2026-12-24T00:00:00Z")


def legacy_transport_unit_authority(platform):
    """Explicit transport-unit test double; never used by production.

    Legacy per-provider tests use synthetic projects outside the real manifest
    and replace every actual provider/SDK. This fixture only isolates those
    old adapter tests from the current manifest boundary; the real boundary
    has its own end-to-end and direct-CLI tests in test_batch_authority.py.
    """
    import contextlib
    import types
    from unittest.mock import patch
    from contentops.platforms import delivery_gate

    @contextlib.contextmanager
    def context():
        state = {"project": None, "account": "x-superplay-future-intelligence"}

        def scope(pid, project=None):
            assert pid == platform, (pid, platform)
            if project is not None:
                state["project"] = Path(project).resolve()
                for name in ("brief.json", "weibo-post.json"):
                    path = state["project"] / name
                    if path.is_file():
                        doc = json.loads(path.read_text(encoding="utf-8"))
                        state["account"] = doc.get("account_slug", state["account"])
                        break
            return types.SimpleNamespace(project=state["project"], stamp={"account": state["account"]})

        def file(pid, value, **_kw):
            scope(pid)
            return Path(value).resolve()

        def title(pid, _value):
            scope(pid)

        def derived(pid, _source, output, _substitutions):
            scope(pid)
            return Path(output)

        def url(pid, *_a, **_k):
            scope(pid)

        with contextlib.ExitStack() as stack:
            for method, stub in (("require_formal_draft", scope), ("require_transport_file", file),
                                 ("require_transport_title", title), ("require_cover_file", file),
                                 ("register_transport_file", derived), ("register_uploaded_url", url),
                                 ("require_uploaded_url", url)):
                stack.enter_context(patch.object(delivery_gate, method, stub))
            yield
    return context()
