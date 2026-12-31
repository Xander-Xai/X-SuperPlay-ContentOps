"""S0 brief deliverables (#550 T8): hook_formula + title + cover copy.

Every brief package (``00_brief/brief.json``, ``contentops.content-brief/v1``)
must name one of the six hook formulas, a single-line title and the cover copy.
A brief missing any of them is refused with a named code — by the router that
would write it, by ``validate_brief_package`` and by ``handoff.check``.

Run: python tests/test_brief_deliverables.py
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from contentops.routing import brief_deliverables as bd  # noqa: E402
from contentops.routing.brief import BRIEF_SCHEMA, content_digest, validate_brief_package  # noqa: E402
from contentops.routing.models import RoutingError  # noqa: E402
from contentops.routing.router import ContentRouter  # noqa: E402
from contentops.routing.user_topic_route import UserTopicInput  # noqa: E402

ACCOUNT = "x-superplay-1024"
ACCOUNT_BUILD = "x-superplay-future-intelligence"
FIXTURES = ROOT / "tests" / "fixtures" / "hotspots" / "sample-pool.json"

DELIVERABLES = {
    "hook_formula": "number_led",
    "title": "同一段动画，为什么看起来在翻页",
    "cover": {"main_text": "黄色二号去哪了", "conflict_line": "切构图就找不到"},
}

TESTS = []


def check(fn):
    TESTS.append(fn)
    return fn


def _expect_routing(code: str, fn):
    try:
        fn()
    except RoutingError as exc:
        assert exc.code == code, f"expected {code}, got {exc.code}: {exc.detail}"
        return exc
    raise AssertionError(f"expected RoutingError {code}, nothing was raised")


def _with(**overrides):
    document = json.loads(json.dumps(DELIVERABLES))
    for key, value in overrides.items():
        if value is _DROP:
            document.pop(key, None)
        else:
            document[key] = value
    return document


_DROP = object()


def _codes(package) -> list:
    return [item.split(":", 1)[0].split(" ", 1)[0]
            for item in bd.validate_deliverables(package)]


# -- the enum and the field validator ------------------------------------

@check
def six_hook_formulas_form_one_closed_enum():
    assert len(bd.HOOK_FORMULAS) == 6, len(bd.HOOK_FORMULAS)
    assert len(bd.HOOK_FORMULA_IDS) == 6
    assert len(set(bd.HOOK_FORMULA_IDS)) == 6
    for hook_id, entry in bd.HOOK_FORMULAS.items():
        assert isinstance(hook_id, str) and hook_id.strip() == hook_id
        assert entry.get("label") and entry.get("label_en") and entry.get("formula")
    assert bd.HOOK_FORMULA_IDS == tuple(bd.HOOK_FORMULAS)
    # The six ids are the ones named in the pinned hook-formulas reference.
    assert set(bd.HOOK_FORMULA_IDS) == {
        "number_led", "contrarian", "personal_transformation",
        "authority_steal", "admission", "future_shock"}


@check
def complete_deliverables_validate_clean():
    assert bd.validate_deliverables(DELIVERABLES) == []
    for hook_id in bd.HOOK_FORMULA_IDS:
        assert bd.validate_deliverables(_with(hook_formula=hook_id)) == [], hook_id


@check
def each_missing_or_invalid_field_is_named():
    cases = [
        (_with(hook_formula=_DROP), "HOOK_FORMULA_MISSING"),
        (_with(hook_formula=""), "HOOK_FORMULA_MISSING"),
        (_with(hook_formula="viral_secret"), "HOOK_FORMULA_UNKNOWN"),
        (_with(hook_formula=3), "HOOK_FORMULA_INVALID"),
        (_with(title=_DROP), "TITLE_MISSING"),
        (_with(title="   "), "TITLE_MISSING"),
        (_with(title="第一行\n第二行"), "TITLE_MULTILINE"),
        (_with(title="长" * (bd.TITLE_MAX_CHARS + 1)), "TITLE_TOO_LONG"),
        (_with(cover=_DROP), "COVER_MISSING"),
        (_with(cover="单行封面"), "COVER_INVALID"),
        (_with(cover={"conflict_line": "只有冲突句"}), "COVER_MAIN_TEXT_MISSING"),
        (_with(cover={"main_text": "第一行\n第二行"}), "COVER_MAIN_TEXT_MULTILINE"),
        (_with(cover={"main_text": "封面", "conflict_line": "长" * (bd.COVER_CONFLICT_MAX_CHARS + 1)}),
         "COVER_CONFLICT_LINE_TOO_LONG"),
    ]
    for package, expected in cases:
        codes = _codes(package)
        assert expected in codes, (expected, codes)
    # The optional conflict line may be absent.
    assert bd.validate_deliverables(_with(cover={"main_text": "只有主标题"})) == []


@check
def compose_deliverables_never_invents_a_missing_field():
    assert bd.compose_deliverables() == {}
    assert bd.compose_deliverables(hook_formula="contrarian") == {"hook_formula": "contrarian"}
    merged = bd.compose_deliverables(extra={"hook_formula": "admission", "title": " 标题 "})
    assert merged == {"hook_formula": "admission", "title": "标题"}
    explicit = bd.compose_deliverables(hook_formula="contrarian",
                                       cover={"main_text": " 主标题 "},
                                       extra={"hook_formula": "admission", "title": "x"})
    assert explicit == {"hook_formula": "contrarian", "title": "x",
                        "cover": {"main_text": "主标题"}}
    # Nothing is invented for fields that were never supplied.
    assert bd.validate_deliverables(bd.compose_deliverables(title="只有标题"))


# -- the brief package and the handoff gate ------------------------------

@check
def validate_brief_package_reports_the_deliverable_failures():
    package = {"schema": BRIEF_SCHEMA}
    failures = validate_brief_package(package)
    assert any(item.startswith("deliverables: HOOK_FORMULA_MISSING") for item in failures), failures
    assert any(item.startswith("deliverables: TITLE_MISSING") for item in failures), failures
    assert any(item.startswith("deliverables: COVER_MISSING") for item in failures), failures


@check
def handoff_refuses_a_brief_without_deliverables_even_for_preview():
    from contentops.routing import handoff

    package = {
        "schema": BRIEF_SCHEMA,
        "intent": {"approval_status": "draft", "route_context": {"detail": {}}},
        "forecast_verdict": "FEASIBLE",
    }
    verdict = handoff.check(package)
    assert verdict["ok"] is False
    assert verdict["reason"] == "BRIEF_DELIVERABLES_INVALID", verdict
    assert verdict["deliverable_failures"]
    assert "HOOK_FORMULA_MISSING" in verdict["detail"]
    # A local preview is not a way around the deliverable contract.
    preview = handoff.check(package, allow_unapproved_preview=True)
    assert preview["ok"] is False and preview["reason"] == "BRIEF_DELIVERABLES_INVALID"
    # With the deliverables present the same unapproved brief reaches preview.
    package.update(DELIVERABLES)
    verdict = handoff.check(package, allow_unapproved_preview=True)
    assert verdict["ok"] is True and verdict["reason"] == "PREVIEW_ONLY", verdict


@check
def the_digest_covers_title_hook_and_cover():
    package = {
        "intent": {"topic": "t", "route_mode": "USER_TOPIC", "approval_status": "draft"},
        "candidate": {"candidate_id": "C"}, "forecast": {"topic_id": "C"},
        **DELIVERABLES,
    }
    base = content_digest(package)
    for field, value in (("hook_formula", "contrarian"),
                         ("title", "另一个标题"),
                         ("cover", {"main_text": "另一张封面", "conflict_line": "x"})):
        changed = dict(package)
        changed[field] = value
        assert content_digest(changed) != base, field
    assert content_digest(dict(package)) == base


# -- the router refuses to write a brief without them ---------------------

def _fixture_adapter():
    from contentops.hotspots.adapters import FixtureAdapter

    payload = json.loads(FIXTURES.read_text(encoding="utf-8"))
    resolved = {}
    now = datetime.now(timezone.utc)
    for source_id, rows in payload.items():
        items = []
        for row in rows:
            entry = dict(row)
            stamp = entry.get("published_at")
            if isinstance(stamp, str) and stamp.startswith("NOW"):
                hours = float(stamp[3:].rstrip("h"))
                entry["published_at"] = (now.replace(microsecond=0) + timedelta(hours=hours)).isoformat()
            items.append(entry)
        resolved[source_id] = items
    return _Adapters(FixtureAdapter(resolved))


class _Adapters(dict):
    """The router's adapter override: every source id maps to one adapter."""

    def __init__(self, adapter):
        super().__init__()
        self._default = adapter

    def get(self, key, default=None):
        return self[key] if key in self else self._default


def _quality_fetcher():
    from contentops.hotspots.quality import RepoEvidence

    class _OfflineQuality:
        def fetch(self, full_name):
            return RepoEvidence(full_name=full_name, description="a real project",
                                size_kb=2048, stars=120, forks=12, has_readme=True,
                                created_at="2025-01-01T00:00:00Z", fetched=True)

    return _OfflineQuality()


def _router(tmp: str) -> ContentRouter:
    from contentops.hotspots.storage import RouterStore

    root = Path(tmp) / "repo"
    accounts = root / "config" / "accounts"
    accounts.mkdir(parents=True)
    for slug in (ACCOUNT, "x-superplay-future-intelligence"):
        shutil.copy2(ROOT / "config" / "accounts" / f"{slug}.json", accounts / f"{slug}.json")
    store = RouterStore(root, home=root / "state")
    return ContentRouter(root, store=store, adapters=_fixture_adapter(),
                         quality_fetcher=_quality_fetcher())


@check
def user_topic_route_refuses_a_brief_without_deliverables():
    with tempfile.TemporaryDirectory() as tmp:
        router = _router(tmp)
        exc = _expect_routing("BRIEF_INVALID", lambda: router.start(
            ACCOUNT, "USER_TOPIC", UserTopicInput(topic="LangGraph 的状态管理怎么设计")))
        assert "deliverables:" in exc.detail and "HOOK_FORMULA_MISSING" in exc.detail, exc.detail
        # Nothing was written for the refused run.
        assert not list((Path(tmp) / "repo").rglob("brief.json"))


@check
def user_topic_route_writes_the_deliverables_into_the_brief():
    with tempfile.TemporaryDirectory() as tmp:
        router = _router(tmp)
        run = router.start(ACCOUNT_BUILD, "USER_TOPIC",
                           UserTopicInput(topic="LangGraph 的状态管理怎么设计"),
                           deliverables=DELIVERABLES)
        assert run.ok, run
        package = router.read_brief(run.run_id)
        for key in ("hook_formula", "title", "cover"):
            assert package.get(key) == DELIVERABLES[key], (key, package.get(key))
        assert validate_brief_package(package) == []
        mutated = " ".join(validate_brief_package({**package, "hook_formula": "nope"}))
        assert "HOOK_FORMULA_UNKNOWN" in mutated, mutated


@check
def hotspot_select_refuses_without_deliverables_and_uses_the_stored_ones():
    with tempfile.TemporaryDirectory() as tmp:
        router = _router(tmp)
        hotspot = router.start(ACCOUNT, "HOTSPOT_DISCOVERY")
        assert hotspot.ok, hotspot
        candidate = hotspot.detail["candidates"][0]["candidate_id"]
        _expect_routing("BRIEF_INVALID", lambda: router.select(
            ACCOUNT, hotspot.run_id, candidate, selected_by="Founder"))
        selected = router.select(ACCOUNT, hotspot.run_id, candidate, selected_by="Founder",
                                 deliverables=DELIVERABLES)
        assert selected.ok, selected
        package = router.read_brief(hotspot.run_id)
        assert package["hook_formula"] == DELIVERABLES["hook_formula"]
        assert package["cover"] == DELIVERABLES["cover"]


def main() -> int:
    errors = []
    for fn in TESTS:
        try:
            fn()
            print("[PASS]", fn.__name__)
        except Exception as exc:  # noqa: BLE001 - standalone runner reports all failures
            import traceback

            print("[FAIL]", fn.__name__, repr(exc))
            traceback.print_exc()
            errors.append(fn.__name__)
    print(f"Passed {len(TESTS) - len(errors)}/{len(TESTS)} brief deliverables tests")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
