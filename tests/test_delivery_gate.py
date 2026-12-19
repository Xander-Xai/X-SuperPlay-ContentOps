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


def test_login_deliver_refuses_before_run_cli() -> None:
    """The browser login+deliver pass must gate before the bridge CLI call."""
    from contentops.platforms import multichannel, wcs_bridge, wcs_login

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "login-deliver.json"

        class _Draft:
            title = "t"
            title_hint = "t"
            body = "b"
            blockers = ["TITLE_OVER_HARD_LIMIT"]

        class _Adapter:
            def __init__(self, pid):
                self.pid = pid

            def pack(self, package, account):
                return _Draft()

        class _Ctx:
            def new_page(self):
                raise RuntimeError("no browser in test")

        calls: List[str] = []
        saved = (multichannel.MultiChannelAdapter, wcs_login.graphic_specs.channels,
                 wcs_bridge.run_cli)
        try:
            multichannel.MultiChannelAdapter = _Adapter
            wcs_login.graphic_specs.channels = lambda pid: [
                {"id": "wechatsync:csdn", "kind": "browser_bridge"}]
            wcs_bridge.run_cli = lambda *a, **k: calls.append("ran")
            wcs_login._deliver(_Ctx(), ["csdn"], str(out))
        finally:
            multichannel.MultiChannelAdapter = saved[0]
            wcs_login.graphic_specs.channels = saved[1]
            wcs_bridge.run_cli = saved[2]

        assert calls == [], calls
        receipt = json.loads(out.read_text(encoding="utf-8"))
        assert receipt["results"][0]["status"] == "refused_by_gate", receipt


def test_login_delivery_shares_bulk_unresolved_attempt_without_resending() -> None:
    from contextlib import redirect_stdout
    from io import BytesIO, TextIOWrapper
    from types import SimpleNamespace
    from unittest.mock import patch
    from contentops.platforms import multichannel, wcs_bridge, wcs_login
    from contentops.platforms.draft_attempts import submit_draft_once

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        state = root / "attempts"
        article = root / "bulk-article.md"
        article.write_text("# test title\n\nTest body", encoding="utf-8")
        out = root / "receipt.json"
        calls = []

        def timeout():
            calls.append("bulk")
            return {"returncode": 124, "stdout": ""}

        first = submit_draft_once(state_root=state, platform="csdn", article=article,
                                  title="test title", cover=None, send=timeout)
        assert first["status"] == "unknown_outcome"
        draft = SimpleNamespace(title="test title", title_hint="", body="Test body", blockers=[])
        adapter = SimpleNamespace(pack=lambda _package, _account: draft)
        def forbidden_send(*_args, **_kwargs):
            raise AssertionError("second entry may not send an unresolved draft")

        with patch.object(wcs_login, "ATTEMPT_ROOT", state), (
            patch.object(multichannel, "MultiChannelAdapter", return_value=adapter)
        ), patch.object(wcs_login.graphic_specs, "channels",
                        return_value=[{"id": "wechatsync:csdn", "kind": "browser_bridge", "draft_only": True}]), (
            patch.object(wcs_bridge, "run_cli", side_effect=forbidden_send)
        ):
            context = SimpleNamespace(new_page=lambda: None)  # no real browser
            with TextIOWrapper(BytesIO(), encoding="cp1252") as console, redirect_stdout(console):
                wcs_login._deliver(context, ["csdn"], out)
                console.flush()
                assert b"reconciliation_required" in console.buffer.getvalue()

        result = json.loads(out.read_text(encoding="utf-8"))
        assert result["platform_verified"] is False
        assert result["results"][0]["status"] == "reconciliation_required", result
        assert result["results"][0]["attempt_id"] == first["attempt_id"]
        assert not result["results"][0]["reason"].isascii()
        assert calls == ["bulk"]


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


def test_single_platform_dispatch_is_offline_tested_for_ambiguous_and_local_results() -> None:
    import argparse
    import subprocess
    from types import SimpleNamespace
    from unittest.mock import patch

    import platform_delivery as single
    from contentops.platforms import draft_attempts

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        entry = root / "fake-cli"
        entry.touch()
        file = root / "draft.json"
        cover = root / "cover.png"
        from PIL import Image
        Image.new("RGB", (160, 90), "#3170a8").save(cover)
        import hashlib
        from contentops.publish.x_image import image_facts
        sha = hashlib.sha256(cover.read_bytes()).hexdigest()
        package_file = root / "package.json"
        package_file.write_text(json.dumps({"cover_asset_id": "cover"}), encoding="utf-8")
        state = root / "attempts"
        original = {"platform_id": "zhihu", "title": "Fixture", "body": "Local text",
                    "cover_asset_id": "cover", "cover_sha256": sha,
                    "publish_authorized": False}
        file.write_text(json.dumps(original), encoding="utf-8")
        reports = []
        calls = []
        next_result = [SimpleNamespace(stdout="", returncode=0)]

        def transport(argv, **_):
            article = Path(argv[3])
            assert article.read_text(encoding="utf-8").endswith(original["body"])
            cover_snapshot = Path(argv[argv.index("--cover") + 1])
            assert cover_snapshot != cover and cover_snapshot.read_bytes() == cover.read_bytes()
            calls.append(tuple(argv))
            reply = next_result[0]
            if isinstance(reply, BaseException):
                raise reply
            return reply

        with patch.object(single, "CLI_ENTRY", entry), patch.object(single, "RUNTIME_TOOLS", root), \
                patch.object(single, "_emit", reports.append), patch("contentops.graphic.cover.resolve_cover", return_value=(cover, sha, image_facts(cover))), \
                patch.object(draft_attempts, "ATTEMPT_ROOT", state), patch.object(single, "hidden_run", transport):
            def dispatch(*, dry=False, timeout="20", channel=""):
                return single.cmd_dispatch(argparse.Namespace(
                    draft=str(file), channel=channel, dry_run=dry, timeout=timeout, package=str(package_file)))

            assert dispatch(channel="unknown_adapter") == 1
            assert reports[-1]["reason"] == "BRIDGE_CHANNEL_MISMATCH"
            assert not calls and not state.exists()
            assert dispatch(dry=True) == 0
            assert reports[-1]["status"] == "dry_run_preview"
            assert not state.exists() and "--dry-run" in calls[-1]
            assert dispatch(timeout="-1") == 1
            assert len(calls) == 1 and not state.exists()
            next_result[0] = subprocess.TimeoutExpired("mock transport", 20)
            assert dispatch() == 1
            assert reports[-1]["status"] == "unknown_outcome"
            assert reports[-1]["published"] is False
            assert dispatch() == 1
            assert reports[-1]["status"] == "reconciliation_required"
            assert len(calls) == 2

            original["body"] = "New local text"
            file.write_text(json.dumps(original), encoding="utf-8")
            next_result[0] = KeyboardInterrupt()
            try:
                dispatch()
            except KeyboardInterrupt:
                pass
            else:
                raise AssertionError("expected the simulated operator interrupt")
            assert dispatch() == 1
            assert reports[-1]["status"] == "reconciliation_required"
            assert len(calls) == 3


            from graphic_deliver import _prepare_article

            original["body"] = "New body for successful bridge report"
            file.write_text(json.dumps(original), encoding="utf-8")
            next_result[0] = SimpleNamespace(stdout="✓ draft\nhttps://example.org/draft", returncode=0)
            assert dispatch(channel=single._bridge_adapter("zhihu")) == 0
            assert reports[-1]["status"] == "bridge_reported"
            assert "example.org" not in str(reports[-1])
            assert reports[-1]["published"] is False
            draft = SimpleNamespace(platform_id="zhihu", title=original["title"],
                                    title_hint="", body=original["body"])
            with draft_attempts.staged_draft(lambda path: _prepare_article(draft, path), cover) as (article, cover_copy):
                def forbidden():
                    raise AssertionError("batch must not send the same bytes")
                retry = draft_attempts.submit_draft_once(state_root=state, platform="zhihu",
                                                         article=article, title=draft.title, cover=cover_copy,
                                                         send=forbidden)
            assert retry["status"] == "previous_bridge_reported"
            assert retry["attempt_id"] == reports[-1]["attempt_id"]
            assert len(calls) == 4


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
