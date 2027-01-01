"""Platform registry tests: coverage, honesty and public safety.

Status is a claim about evidence. These tests keep the registry from drifting
into a second strategy source, a second platform surface, or a private-data leak.

Run: python tests/test_platform_registry.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms import (  # noqa: E402
    RegistryError,
    account_allows_format,
    load_accounts,
    load_platforms,
    validate_registry,
    workflow_routes,
)

STRATEGY_PLATFORMS = {
    "douyin",
    "xiaohongshu",
    "bilibili",
    "wechat_channels",
    "wechat_official_account",
    "zhihu",
    "csdn",
    "youtube",
    "x",
}

PRE_CANONICAL_CANDIDATES = {"threads", "instagram", "facebook"}

REGISTRY_DIR = ROOT / "config" / "registry"


def _expect(code, fn):
    try:
        fn()
    except RegistryError as exc:
        assert exc.code == code, f"expected {code}, got {exc.code}: {exc}"
        return
    raise AssertionError(f"expected RegistryError {code}, nothing was raised")


def _temp_registry(mutate):
    tmp = Path(tempfile.mkdtemp(prefix="contentops-platform-"))
    target = tmp / "config" / "registry"
    target.mkdir(parents=True)
    for name in ("accounts.json", "platforms.json"):
        (target / name).write_bytes((REGISTRY_DIR / name).read_bytes())
    payload = json.loads((target / "platforms.json").read_text(encoding="utf-8"))
    mutate(payload)
    (target / "platforms.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return tmp


def test_registries_agree():
    assert validate_registry(ROOT) == []


def test_every_strategy_platform_is_represented():
    platforms = load_platforms(ROOT)
    mapped = {entry.strategy_platform for entry in platforms.values()}
    assert mapped == STRATEGY_PLATFORMS, f"missing {STRATEGY_PLATFORMS - mapped}, extra {mapped - STRATEGY_PLATFORMS}"


def test_xiaohongshu_is_video_only():
    platforms = load_platforms(ROOT)
    xhs = [e for e in platforms.values() if e.strategy_platform == "xiaohongshu"]
    assert len(xhs) == 1, f"expected a single video entry, got {len(xhs)}"
    assert {e.pipeline for e in xhs} == {"VIDEO"}


def test_platform_ids_are_unique():
    payload = json.loads((REGISTRY_DIR / "platforms.json").read_text(encoding="utf-8"))
    ids = [row["platform_id"] for row in payload["platforms"]]
    assert len(ids) == len(set(ids)), f"duplicate platform_id in {ids}"


def test_github_is_documented_not_registered():
    payload = json.loads((REGISTRY_DIR / "platforms.json").read_text(encoding="utf-8"))
    ids = {row["platform_id"] for row in payload["platforms"]}
    assert "github" not in ids, "GitHub is proof infrastructure, not a publish target"
    assert "github" not in {row["strategy_platform"] for row in payload["platforms"]}


def test_only_x_is_integrated_and_it_carries_evidence():
    platforms = load_platforms(ROOT)
    integrated = [e for e in platforms.values() if e.status != "PLANNED"]
    assert [e.platform_id for e in integrated] == ["x"], (
        f"unexpected non-PLANNED platforms: {[e.platform_id for e in integrated]}")
    for entry in integrated:
        assert entry.evidence, f"{entry.platform_id} is {entry.status} with no evidence"


def test_every_planned_row_names_a_blocker():
    for entry in load_platforms(ROOT).values():
        if entry.status == "PLANNED":
            assert "BLOCKED:" in entry.not_claimed, (
                f"{entry.platform_id} is PLANNED without a BLOCKED reason")


def test_no_row_implies_publication_or_metrics():
    for entry in load_platforms(ROOT).values():
        assert entry.manual_review is True, f"{entry.platform_id} disabled manual review"
        assert entry.publish_mode in {"NOT_IMPLEMENTED", "MANUAL_ONLY", "DRAFT_ONLY"}
        assert entry.metrics in {"NONE", "MANUAL_RECORD", "API"}
        assert entry.status != "PRODUCTION_ACCEPTED", (
            f"{entry.platform_id} claims production acceptance without a published receipt")
        if entry.status != "PLANNED":
            assert entry.publish_mode != "NOT_IMPLEMENTED", (
                f"{entry.platform_id} is {entry.status} but claims no publish path")


def test_planned_format_is_not_available():
    _expect("CONTENT_FORMAT_NOT_ALLOWED",
            lambda: account_allows_format(ROOT, "x-superplay-english", "VIDEO"))


def test_accounts_referenced_exist():
    accounts = load_accounts(ROOT)
    for entry in load_platforms(ROOT).values():
        for slug in entry.accounts:
            assert slug in accounts, f"{entry.platform_id} names unknown account {slug}"


def test_strategy_platform_is_required():
    def drop_mapping(payload):
        payload["platforms"][0].pop("strategy_platform")

    tmp = _temp_registry(drop_mapping)
    _expect("PLATFORM_FIELD_INVALID", lambda: load_platforms(tmp))


def test_status_cannot_be_raised_without_evidence():
    def promote_without_evidence(payload):
        for row in payload["platforms"]:
            if row["platform_id"] == "douyin":
                row["status"] = "INTEGRATED"
                row["accounts"] = ["x-superplay-english"]
                row["publish_mode"] = "MANUAL_ONLY"
                row["evidence"] = []

    tmp = _temp_registry(promote_without_evidence)
    _expect("PLATFORM_EVIDENCE_MISSING", lambda: load_platforms(tmp))


def test_production_acceptance_requires_a_project_receipt():
    def accept_without_receipt(payload):
        for row in payload["platforms"]:
            if row["platform_id"] == "x":
                row["status"] = "PRODUCTION_ACCEPTED"
                row["evidence"] = ["tests/test_x_post.py"]

    tmp = _temp_registry(accept_without_receipt)
    _expect("PLATFORM_EVIDENCE_MISSING", lambda: load_platforms(tmp))


def test_unknown_account_is_refused():
    def add_unknown(payload):
        for row in payload["platforms"]:
            if row["platform_id"] == "x":
                row["accounts"] = ["no-such-account"]

    tmp = _temp_registry(add_unknown)
    _expect("PLATFORM_ACCOUNT_UNKNOWN", lambda: load_platforms(tmp))


def test_registry_carries_no_private_repository_fields():
    text = (REGISTRY_DIR / "platforms.json").read_text(encoding="utf-8")
    text += (REGISTRY_DIR / "accounts.json").read_text(encoding="utf-8")
    for marker in ("Xander-Xai/", "token", "cookie", "password", "api_key"):
        assert marker.lower() not in text.lower(), f"registry contains {marker!r}"


def test_registry_names_no_private_account_identity():
    accounts = load_accounts(ROOT)
    assert set(accounts) == {"x-superplay-english"}, (
        "only the account configuration tracked in this public repository may be named")


def test_easel_coverage_is_recorded_as_an_upstream_declaration():
    platforms = load_platforms(ROOT)
    declared = {entry.strategy_platform for entry in platforms.values()
                if entry.easel_status == "UPSTREAM_DECLARED"}
    assert declared == {
        "douyin", "xiaohongshu", "bilibili", "wechat_channels",
        "wechat_official_account", "zhihu",
    }
    absent = {entry.strategy_platform for entry in platforms.values()
              if entry.easel_status == "ABSENT"}
    assert absent == {"csdn", "youtube", "x"}


def test_no_platform_claims_a_verified_host_capability_yet():
    for entry in load_platforms(ROOT).values():
        assert entry.easel_verified_here is False, entry.platform_id
        for path in entry.easel_evidence:
            assert path.startswith("skills/openclaw/"), (entry.platform_id, path)


def test_workflow_routes_connect_tracked_commands_without_publish():
    from contentops.platforms import graphic_specs

    routes = {item["platform_id"]: item for item in workflow_routes(ROOT)}
    registry = load_platforms(ROOT)
    assert set(routes) == set(registry) | set(graphic_specs.platform_ids())
    for platform_id, script in graphic_specs.GRAPHIC_DELIVERY_SCRIPTS.items():
        route = routes[platform_id]
        assert route["connected"] is True
        assert route["registry_row"] is (platform_id in registry)
        if platform_id not in registry:
            assert route["status"] == "UNREGISTERED"
        assert [item["script"] for item in route["commands"] if item["effect"] != "metrics"] == [
            f"scripts/{script}",
        ]
        assert workflow_routes(ROOT, platform_id) == [route]
    wechat = routes["wechat_article"]
    assert {item["script"] for item in wechat["commands"]} == {
        "scripts/gzh_deliver.py",
        "scripts/wechat_metrics.py",
    }
    bilibili = routes["bilibili"]
    assert [item["effect"] for item in bilibili["commands"]] == [
        "platform_plan", "video_production", "offline_video_package", "public_metrics"]
    assert bilibili["publish_mode"] == "NOT_IMPLEMENTED"
    assert routes["xiaohongshu_video"]["connected"] is True
    assert [item["script"] for item in routes["xiaohongshu_video"]["commands"]] == [
        "scripts/platform_adapt.py", "scripts/make_content.py", "scripts/video_deliver.py",
    ]
    assert routes["xiaohongshu_video"]["publish_authorized"] is False
    for item in routes.values():
        assert item["publish_authorized"] is False
        assert item["production_ready"] is False
        assert item["skill_declared"] is False
        for command in item["commands"]:
            assert command["script"] not in {"scripts/graphic_deliver.py", "scripts/wechat_draft.py"}


def test_platform_route_cli_distinguishes_primary_from_support_without_registry_changes():
    sys.path.insert(0, str(ROOT / "scripts"))
    from process_utils import hidden_run

    result = hidden_run(
        [sys.executable, str(ROOT / "scripts" / "platforms.py"),
         "route", "--platform", "wechat_article"],
        cwd=str(ROOT), timeout=120)
    assert result.returncode == 0, (result.stdout or "") + (result.stderr or "")
    output = result.stdout or ""
    assert "primary: scripts/gzh_deliver.py  draft" in output, output
    assert "support: scripts/wechat_metrics.py  metrics" in output, output
    assert "DRAFT_ONLY" in output, output

    wechat = workflow_routes(ROOT, "wechat_article")[0]
    roles = {item["script"]: item.get("role") for item in wechat["commands"]}
    assert roles == {
        "scripts/gzh_deliver.py": "primary",
        "scripts/wechat_metrics.py": "support",
    }, roles

    routes = workflow_routes(ROOT)
    by_id = {item["platform_id"]: item for item in routes}
    assert {"juejin", "toutiao", "weibo"} <= set(by_id), sorted(by_id)
    for name in ("juejin", "toutiao", "weibo"):
        assert by_id[name]["status"] == "UNREGISTERED", by_id[name]
    assert "DELIVERY_SPEC_ONLY" not in json.dumps(routes)
    assert by_id["douyin"]["status"] == "PLANNED"
    assert by_id["douyin"]["primary_command"] == "scripts/make_content.py"
    assert by_id["douyin"]["commands"] == [
        {"script": "scripts/platform_adapt.py", "effect": "platform_plan",
         "args": ["plan", "--project", "<project>", "--platform", "douyin", "--no-write"],
         "role": "support", "requires_execute": False},
        {"script": "scripts/make_content.py", "effect": "video_production",
         "args": ["run", "--project", "<project>", "--mode", "STRICT"],
         "role": "primary", "requires_execute": True},
        {"script": "scripts/video_deliver.py", "effect": "offline_video_package",
         "args": ["plan", "--project", "<project>", "--platforms", "douyin"],
         "role": "support", "requires_execute": False},
    ], by_id["douyin"]["commands"]
    assert all(item["publish_authorized"] is False and item["production_ready"] is False
               for item in routes)


def test_precanonical_candidates_are_not_executable():
    payload = json.loads((REGISTRY_DIR / "channel-candidates.json").read_text(encoding="utf-8"))
    assert payload["schema"] == "contentops.channel-candidates/v1"
    candidates = {row["id"]: row for row in payload["public_candidates"]}
    assert set(candidates) == PRE_CANONICAL_CANDIDATES
    assert {row["id"] for row in payload["private_touchpoints"]} == {"whatsapp", "line"}
    live = load_platforms(ROOT)
    for pid, entry in candidates.items():
        assert pid not in live, f"{pid} leaked into the canonical runtime registry"
        assert entry["status"] == "PRE_CANONICAL", pid
        assert entry["runtime_registered"] is False, pid
        assert entry["account_bound"] is False, pid
        assert entry["publish_implemented"] is False, pid
        assert entry["metrics_implemented"] is False, pid
        _expect("PLATFORM_UNKNOWN", lambda name=pid: workflow_routes(ROOT, name))
    for row in payload["private_touchpoints"]:
        assert row["not_a_content_publish_platform"] is True
        assert row["runtime_registered"] is False
        assert row["id"] not in live


def test_unknown_platform_route_is_refused():
    _expect("PLATFORM_UNKNOWN", lambda: workflow_routes(ROOT, "no-such-platform"))


def test_graphic_status_carries_the_registry_route():
    import importlib.util
    import io
    from contextlib import redirect_stdout

    spec = importlib.util.spec_from_file_location(
        "graphic_workflow_under_test", ROOT / "scripts" / "graphic_workflow.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    buf = io.StringIO()
    with redirect_stdout(buf):
        module.main(["status", "--workflow", "gzh", "--json"])
    payload = json.loads(buf.getvalue())
    route = payload["transport_route"]
    assert route["platform_id"] == "wechat_article"
    assert {item["script"] for item in route["commands"]} == {
        "scripts/gzh_deliver.py",
        "scripts/wechat_metrics.py",
    }
    assert route["publish_authorized"] is False
    assert payload["production_ready"] is False
    assert payload["publish_authorized"] is False


def test_aggregate_status_lists_seven_routes_without_probing_xiaohongshu():
    import argparse
    import types
    from unittest.mock import patch

    sys.path.insert(0, str(ROOT / "scripts"))
    import platform_delivery
    from contentops.platforms import graphic_specs

    with patch.object(platform_delivery, "hidden_run", return_value=types.SimpleNamespace(
        returncode=0, stdout='{"state": "DESCRIBE_ONLY"}',
    )) as run, patch.object(platform_delivery, "_emit") as emit:
        assert platform_delivery.cmd_status(argparse.Namespace(output=None)) == 0
    payload = emit.call_args.args[0]
    assert {route["platform_id"] for route in payload["graphic_routes"]} == set(graphic_specs.platform_ids())
    assert payload["registry"]["total_rows"] == len(load_platforms(ROOT))
    assert list(payload["workflows"]) == ["gzh", "x"]
    assert [call.args[0][-2] for call in run.call_args_list] == ["gzh", "x"]
    assert platform_delivery._bridge_adapter("wechat_article") == ""
    assert platform_delivery._bridge_adapter("juejin") == ""
    assert platform_delivery._bridge_adapter("x") == "x"
    capabilities = {item["platform_id"]: item for item in payload["adapter"]["capability_matrix"]}
    assert all(item["api_publish_path"] is False for item in capabilities.values())
    assert capabilities["wechat_article"]["api_draft_path"] is True
    assert capabilities["x"]["channels"] == ["wechatsync:x"]
    assert {"juejin", "toutiao", "weibo"}.isdisjoint(platform_delivery.mc.EXTRA_DELIVERY_CHANNELS)


def test_bridge_auth_uses_selected_profile_and_filters_diagnostics():
    import argparse
    from contextlib import contextmanager, nullcontext
    import types
    from unittest.mock import patch

    sys.path.insert(0, str(ROOT / "scripts"))
    import platform_delivery

    scope = []

    @contextmanager
    def session(_pw, *, profile_dir):
        scope.append(profile_dir)
        print("hidden browser diagnostic")
        yield {"token": "synthetic"}

    api = types.ModuleType("playwright.sync_api")
    api.Error = RuntimeError
    api.sync_playwright = lambda: nullcontext(object())
    slug = "x-superplay-1024"
    args = argparse.Namespace(platforms="x,juejin,unknown", account=slug, timeout=7000, output=None)
    with patch.dict(sys.modules, {"playwright.sync_api": api}), patch.object(
        platform_delivery, "CLI_ENTRY", REGISTRY_DIR / "platforms.json",
    ), patch.object(platform_delivery.wcs_bridge, "bridge_session", session), patch.object(
        platform_delivery.wcs_bridge, "run_cli", return_value={
            "stdout": '{"isAuthenticated": true, "username": "hidden account"}',
            "stderr": "hidden output", "returncode": 0, "bridge_connected": True,
        },
    ) as run, patch.object(platform_delivery, "_emit") as emit:
        assert platform_delivery.cmd_auth(args) == 1
    assert scope == [platform_delivery.account_profiles.wechatsync_profile_dir(slug)]
    run.assert_called_once_with(["auth", "x"], token="synthetic", timeout_ms=7000)
    payload = emit.call_args.args[0]
    assert payload["probed"] == payload["logged_in"] == 1
    assert payload["network_called"] is True
    assert [row["state"] for row in payload["results"]] == ["LOGGED_IN", "NO_BRIDGE_CHANNEL", "UNKNOWN_PLATFORM"]
    assert "hidden" not in json.dumps(payload)


def test_video_workflow_lists_every_video_platform_without_publish():
    import importlib.util
    import io
    from contextlib import redirect_stdout

    spec = importlib.util.spec_from_file_location(
        "graphic_workflow_video", ROOT / "scripts" / "graphic_workflow.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = module.main(["status", "--workflow", "video", "--json"])
    assert code == 0
    payload = json.loads(buf.getvalue())
    ids = {item["platform_id"] for item in payload["routes"]}
    assert ids == {"douyin", "bilibili", "xiaohongshu_video", "shipinhao", "youtube"}
    for pid in ("douyin", "xiaohongshu_video", "shipinhao", "youtube"):
        row = next(item for item in payload["routes"] if item["platform_id"] == pid)
        assert row["connected"] is True
        assert row["primary_command"] == "scripts/make_content.py"
        assert row["commands"][2]["args"][-1] == pid
        assert row["publish_authorized"] is False
    assert payload["publish_authorized"] is False
    assert payload["production_ready"] is False
    xhs = next(item for item in payload["routes"] if item["platform_id"] == "xiaohongshu_video")
    assert xhs["connected"] is True
    assert xhs["primary_command"] == "scripts/make_content.py"
    assert xhs["publish_authorized"] is False
    bili = next(item for item in payload["routes"] if item["platform_id"] == "bilibili")
    assert bili["connected"] is True
    buf2 = io.StringIO()
    with redirect_stdout(buf2):
        blocked = module.main(["status", "--workflow", "video", "--handoff", "--json"])
    assert blocked == 4
    refused = json.loads(buf2.getvalue())
    assert refused["code"] == "PROJECT_REQUIRED"
    assert refused["publish_authorized"] is False


def main() -> int:
    tests = (
        test_registries_agree,
        test_every_strategy_platform_is_represented,
        test_xiaohongshu_is_video_only,
        test_platform_ids_are_unique,
        test_github_is_documented_not_registered,
        test_only_x_is_integrated_and_it_carries_evidence,
        test_every_planned_row_names_a_blocker,
        test_no_row_implies_publication_or_metrics,
        test_planned_format_is_not_available,
        test_accounts_referenced_exist,
        test_strategy_platform_is_required,
        test_status_cannot_be_raised_without_evidence,
        test_production_acceptance_requires_a_project_receipt,
        test_unknown_account_is_refused,
        test_registry_carries_no_private_repository_fields,
        test_registry_names_no_private_account_identity,
        test_easel_coverage_is_recorded_as_an_upstream_declaration,
        test_no_platform_claims_a_verified_host_capability_yet,
        test_workflow_routes_connect_tracked_commands_without_publish,
        test_platform_route_cli_distinguishes_primary_from_support_without_registry_changes,
        test_precanonical_candidates_are_not_executable,
        test_unknown_platform_route_is_refused,
        test_graphic_status_carries_the_registry_route,
        test_aggregate_status_lists_seven_routes_without_probing_xiaohongshu,
        test_bridge_auth_uses_selected_profile_and_filters_diagnostics,
        test_video_workflow_lists_every_video_platform_without_publish,
    )
    failures = []
    for fn in tests:
        try:
            fn()
            print(f"[ok] {fn.__name__}")
        except AssertionError as exc:
            failures.append((fn.__name__, str(exc)))
            print(f"[FAIL] {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append((fn.__name__, repr(exc)))
            print(f"[ERR ] {fn.__name__}: {exc!r}")
    if failures:
        print(f"\n{len(failures)} test(s) failed")
        return 1
    print("\nAll platform registry tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
