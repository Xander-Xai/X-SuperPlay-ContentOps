#!/usr/bin/env python3
"""Offline tests for the graphic delivery gate.

The gate exists because ``scripts/graphic_deliver.py`` used to print
``NOTE hard blockers present (仍会尝试投递)`` and deliver anyway: validation was
a log line, not a precondition. These tests pin the decision at the point where
it is cheap to check — before a browser session exists.

Run: python tests/test_delivery_gate.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Callable, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.platforms import delivery_gate  # noqa: E402


def test_gate_refuses_hard_blockers_instead_of_delivering_anyway() -> None:
    decision = delivery_gate.authorize_delivery("csdn", blockers=["TITLE_OVER_HARD_LIMIT"])
    assert decision.outcome == delivery_gate.REFUSED, decision.to_dict()
    assert "HARD_BLOCKERS" in decision.reasons[0]


def test_gate_allows_the_draft_boundary_on_a_declared_channel() -> None:
    decision = delivery_gate.authorize_delivery("csdn")
    assert decision.outcome == delivery_gate.DRAFT_ONLY, decision.to_dict()
    assert decision.channel == "wechatsync:csdn"


def test_gate_refuses_anything_that_is_not_a_draft() -> None:
    decision = delivery_gate.authorize_delivery("wechat_article", mode="mass_send")
    assert decision.outcome == delivery_gate.REFUSED
    assert "MODE_NOT_AUTHORIZED" in decision.reasons[0]


def test_gate_refuses_douyin_even_with_a_clean_draft() -> None:
    """Douyin is not a graphic platform at all; the policy reason must still win.

    Reporting UNKNOWN_PLATFORM here would invite someone to "fix" it by adding a
    spec row, which is the opposite of the intent.
    """
    decision = delivery_gate.authorize_delivery("douyin")
    assert decision.outcome == delivery_gate.REFUSED
    assert "DOUYIN" in decision.reasons[0], decision.reasons


def test_gate_refuses_unknown_platform() -> None:
    assert delivery_gate.authorize_delivery("myspace").outcome == delivery_gate.REFUSED


def test_gate_refuses_a_draft_that_authorises_itself() -> None:
    decision = delivery_gate.authorize_delivery("zhihu", publish_authorized_claim=True)
    assert decision.outcome == delivery_gate.REFUSED
    assert "AUTHORIZATION" in decision.reasons[0]


def test_gate_decision_serialises_for_a_receipt() -> None:
    payload = delivery_gate.authorize_delivery("zhihu").to_dict()
    assert json.loads(json.dumps(payload))["outcome"] == delivery_gate.DRAFT_ONLY


def test_dispatch_refuses_before_the_external_cli() -> None:
    """A blocked draft must never reach the external wechatsync CLI."""
    import argparse

    import platform_delivery

    with tempfile.TemporaryDirectory() as tmp:
        draft_path = Path(tmp) / "csdn.json"
        draft_path.write_text(json.dumps({
            "platform_id": "csdn",
            "blockers": ["TITLE_OVER_HARD_LIMIT"],
            "title": "t", "body": "b",
        }), encoding="utf-8")
        seen: List[str] = []
        saved_run, saved_emit = platform_delivery.hidden_run, platform_delivery._emit

        def _no_run(*_a, **_k):
            seen.append("ran")
            raise AssertionError("external CLI must not run when the gate refuses")

        try:
            platform_delivery.hidden_run = _no_run
            platform_delivery._emit = lambda payload: seen.append(payload.get("reason"))
            rc = platform_delivery.cmd_dispatch(argparse.Namespace(
                draft=str(draft_path), channel="", dry_run=False, timeout=10))
        finally:
            platform_delivery.hidden_run = saved_run
            platform_delivery._emit = saved_emit
        assert rc == 1, rc
        assert "ran" not in seen, seen
        assert "DELIVERY_GATE_REFUSED" in seen, seen


def test_refused_delivery_never_starts_the_browser_bridge() -> None:
    """Every platform refused -> no Playwright import, no bridge, no CLI."""
    import types

    import graphic_deliver

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        package = tmp_path / "package.json"
        package.write_text(json.dumps(
            {"bundle_id": "b", "account": "explorer", "images": []}), encoding="utf-8")

        class _Draft:
            platform_id = "csdn"
            blockers = ["TITLE_OVER_HARD_LIMIT"]
            warnings: list = []
            registry_row: dict = {}
            native_format = "md"
            body = "b"
            title = "t"
            title_hint = "t"
            suggested_tags: list = []

        class _Validation:
            blockers = ["TITLE_OVER_HARD_LIMIT"]

        started: List[str] = []

        def _must_not_start(*_a, **_k):
            started.append("bridge")
            raise AssertionError("playwright/bridge must not start for a refused run")

        fake_api = types.ModuleType("playwright.sync_api")
        fake_api.sync_playwright = _must_not_start
        refused = delivery_gate.authorize_delivery("csdn", blockers=["TITLE_OVER_HARD_LIMIT"])

        saved = {
            "ids": graphic_deliver.mc.delivery_platform_ids,
            "build": graphic_deliver.mc.build_all,
            "cover": graphic_deliver._resolve_cover,
            "adapter": graphic_deliver._bridge_adapter,
            "gate": graphic_deliver.delivery_gate.authorize_delivery,
            "api": sys.modules.get("playwright.sync_api"),
            "mod": sys.modules.get("playwright"),
            "argv": list(sys.argv),
        }
        try:
            graphic_deliver.mc.delivery_platform_ids = lambda *a, **k: ("csdn",)
            graphic_deliver.mc.build_all = lambda *a, **k: [(_Draft(), _Validation(), {})]
            graphic_deliver._resolve_cover = lambda *a, **k: None
            graphic_deliver._bridge_adapter = lambda pid: "csdn"
            graphic_deliver.delivery_gate.authorize_delivery = lambda *a, **k: refused
            sys.modules["playwright"] = types.ModuleType("playwright")
            sys.modules["playwright.sync_api"] = fake_api
            sys.argv = ["graphic_deliver.py", "--package", str(package),
                        "--platforms", "csdn", "--output", str(tmp_path / "out.json")]
            rc = graphic_deliver.main()
        finally:
            graphic_deliver.mc.delivery_platform_ids = saved["ids"]
            graphic_deliver.mc.build_all = saved["build"]
            graphic_deliver._resolve_cover = saved["cover"]
            graphic_deliver._bridge_adapter = saved["adapter"]
            graphic_deliver.delivery_gate.authorize_delivery = saved["gate"]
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
        assert rc == 1, rc
        receipt = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
        assert receipt["results"][0]["status"] == "refused_by_gate", receipt


def test_x_draft_channel_and_publish_refused_by_policy():
    gate = delivery_gate.authorize_delivery("x", mode="draft")
    assert not gate.allowed and gate.outcome == delivery_gate.REFUSED
    assert "X_NON_API_AUTOMATION_BLOCKED" in gate.reasons[0]
    assert gate.channel == "wechatsync:x"
    pub = delivery_gate.authorize_delivery("x", mode="publish")
    assert not pub.allowed and "MODE_NOT_AUTHORIZED" in pub.reasons[0]


def test_login_delivery_disabled():
    from unittest.mock import patch
    import io
    from contentops.platforms import wcs_login
    import graphic_deliver

    for main, argv in [(wcs_login.main, ["login"]), (graphic_deliver.main, ["graphic_deliver", "login"])]:
        with patch.object(sys, "argv", argv + ["--then-deliver"]), patch("sys.stderr", new_callable=io.StringIO) as err:
            assert main() == 2
            assert "DEPRECATED_ENTRY_POINT" in err.getvalue()


def test_bridge_run_refuses_sync_before_playwright() -> None:
    """The generic bridge runner must not deliver; sync needs the gate first."""
    import types

    from contentops.platforms import wcs_bridge_run

    started: List[str] = []

    def _must_not_start():
        started.append("pw")
        raise AssertionError("sync must not reach Playwright/bridge")

    fake_api = types.ModuleType("playwright.sync_api")
    fake_api.sync_playwright = _must_not_start
    saved_mod = sys.modules.get("playwright.sync_api")
    saved_argv = list(sys.argv)
    try:
        sys.modules["playwright.sync_api"] = fake_api
        sys.argv = ["wcs_bridge_run.py", "--", "sync", "x.md", "-p", "csdn"]
        rc = wcs_bridge_run.main()
    finally:
        if saved_mod is None:
            sys.modules.pop("playwright.sync_api", None)
        else:
            sys.modules["playwright.sync_api"] = saved_mod
        sys.argv = saved_argv
    assert started == [], started
    assert rc == 1, rc


def test_deprecated_dispatch():
    import argparse
    from unittest.mock import patch
    import platform_delivery

    with tempfile.TemporaryDirectory() as tmp, patch.object(platform_delivery, "hidden_run") as run, \
            patch.object(platform_delivery, "_emit") as emit:
        draft = Path(tmp) / "draft.json"
        draft.write_text(json.dumps({"platform_id": "zhihu"}), encoding="utf-8")
        for dry in (True, False):
            assert platform_delivery.cmd_dispatch(argparse.Namespace(draft=draft, dry_run=dry)) == 2
            result = emit.call_args.args[0]
            assert result["reason"].startswith("DEPRECATED_ENTRY_POINT")
            assert result["network_called"] is False
        run.assert_not_called()


def test_draft_attempt_reservation_and_replay():
    from unittest.mock import Mock
    from contentops.platforms.draft_attempts import submit_draft_once

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for code, status, replay in [(124, "unknown_outcome", "reconciliation_required"),
                                     (0, "bridge_reported", "previous_bridge_reported")]:
            article = root / "article.md"
            article.write_text(str(code), encoding="utf-8")
            send = Mock(return_value={"returncode": code, "stdout": "✓ draft\nhttps://example.org/draft"})
            args = dict(state_root=root / "state", platform="zhihu", article=article,
                        title="title", cover=None, send=send)
            first = submit_draft_once(**args)
            assert first["status"] == status, first
            retry = submit_draft_once(**args)
            assert retry["status"] == replay and retry["attempt_id"] == first["attempt_id"]
            send.assert_called_once()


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
    print(f"\nAll {len(TESTS)} delivery gate tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
