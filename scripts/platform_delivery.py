#!/usr/bin/env python3
"""Inspect graphic delivery routes, prepare offline packs and run diagnostics.

Commands
--------
  list       Show registry graphic rows and optional external delivery channels.
  self-test  Run the acceptance tests from docs/PLATFORM-ADAPTER-CONTRACT.md.
  pack       Map a reviewed graphic package into per-platform drafts + receipts.
  dispatch   [DEPRECATED — use scripts/*_deliver.py] Check gates and refuse legacy dispatch.
  status     Aggregate real platform readiness across all graphic channels.
  health     Check local prerequisites without starting a browser.
  auth       Probe login status through the selected account's bridge session.

This runner never edits config/registry/platforms.json, never upgrades a row,
never writes a published_url, and never claims a PUBLISHED state.  External
GPL/AGPL tools live in the gitignored .runtime/ tree and are invoked only via a
process boundary, never imported into the Apache-2.0 source tree.
"""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from process_utils import hidden_run  # noqa: E402

from contentops.platforms import account_profiles, channel_health, wcs_bridge  # noqa: E402
from contentops.platforms import multichannel as mc  # noqa: E402
from contentops.platforms import graphic_specs  # noqa: E402
from contentops.platforms import delivery_gate  # noqa: E402
from contentops.platforms.registry import validate_registry, workflow_routes  # noqa: E402

RUNTIME_TOOLS = ROOT / ".runtime" / "multichannel-tools"
CLI_ENTRY = RUNTIME_TOOLS / "node_modules" / "@wechatsync" / "cli" / "dist" / "index.js"
PLATFORMS_JSON = ROOT / "config" / "registry" / "platforms.json"
DEFAULT_PACKAGE = ROOT / "projects" / "bundle-dual-line-graphic" / "receipts" / "graphic-package.json"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_package(path: Path) -> dict[str, Any]:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise SystemExit(f"PACKAGE_NOT_FOUND: {resolved}")
    doc = json.loads(resolved.read_text(encoding="utf-8"))
    # draft.path is relative to the project directory, not the receipts dir.
    doc["_package_root"] = str(resolved.parent.parent)
    return doc


def _no_network_guard():
    """Block any network attempt during offline adapter tests."""
    def blocked(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("offline adapter must not perform network calls")
    return (
        mock.patch("socket.socket.connect", blocked),
        mock.patch("urllib.request.urlopen", blocked),
    )


def cmd_list(args: argparse.Namespace) -> int:
    catalog = mc.channel_catalog()
    graphic_ids = set(graphic_specs.platform_ids())
    _emit({
        "schema": "contentops.multichannel-catalog/v1",
        "registry_rows": len(catalog["registry_rows"]),
        "video_delivery_platforms": len(catalog["video_delivery_platforms"]),
        "extra_delivery_channels": len(catalog["extra_delivery_channels"]),
        "platforms": catalog["registry_rows"],
        "graphic_routes": [route for route in workflow_routes(ROOT) if route["platform_id"] in graphic_ids],
        "video_platforms": catalog["video_delivery_platforms"],
        "extra_channels": catalog["extra_delivery_channels"],
        "note": catalog["note"],
        "generated_at": _stamp(),
    })
    return 0


def cmd_self_test(args: argparse.Namespace) -> int:
    checks: list[dict[str, Any]] = []

    def record(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "status": "passed" if ok else "blocked", "detail": detail})

    registry_hash_before = hashlib.sha256(PLATFORMS_JSON.read_bytes()).hexdigest()
    package = _load_package(Path(args.package))
    account = {"account_slug": str(package.get("account") or "explorer")}

    try:
        mc.MultiChannelAdapter("not_a_platform")
        record("unknown_platform_rejected", False, "未抛异常")
    except mc.UnknownPlatformError:
        record("unknown_platform_rejected", True, "UnknownPlatformError")

    registry_errors = validate_registry(ROOT)
    record("registry_validates", not registry_errors, str(registry_errors[:2]))

    guards = _no_network_guard()
    for guard in guards:
        guard.start()
    try:
        first = mc.build_all(package, account)
        second = mc.build_all(package, account)
        deterministic = [d.as_dict() for d, _, _ in first] == [d.as_dict() for d, _, _ in second]
        record("pack_deterministic", deterministic, f"{len(first)} platform drafts")
        record("pack_offline_no_network", True, "socket/urllib 被拦截且未触发")
        validations_ok = all(v.ok for _, v, _ in first)
        record("validate_all_drafts", validations_ok,
               str([(d.platform_id, v.errors) for d, v, _ in first if not v.ok]))
        handoff_ok = all(
            r.get("publication_state") == "AWAITING_MANUAL_PUBLISH"
            and "published_url" not in r
            and r.get("publish_authorized") is False
            and r.get("human_review") == "PENDING"
            and r.get("publish_mode") == "MANUAL_ONLY"
            for _, _, r in first
        )
        record("handoff_never_publishes", handoff_ok, "AWAITING_MANUAL_PUBLISH / no URL / no authorization")

        # --- platform spec checks -------------------------------------------
        # The spec file is now the single owner of "which platforms exist and
        # what shape they want". These checks fail loudly if the spec drifts
        # away from the registry or from its own provenance rules.
        spec_rows = graphic_specs.platform_ids()
        record("platform_spec_loads", bool(spec_rows), f"{len(spec_rows)} platforms: {list(spec_rows)}")

        registry_rows_raw = json.loads(PLATFORMS_JSON.read_text(encoding="utf-8")).get("platforms", [])
        # Classify by pipeline, not by an exclusion list: the registry also
        # carries VIDEO rows (douyin/bilibili/shipinhao/youtube) that the
        # graphic spec is not supposed to describe.
        graphic_pipelines = {"GZH_EDITORIAL", "X_EDITORIAL", "ARTICLE_EDITORIAL", "XHS_EDITORIAL"}
        graphic_registry = {
            r["platform_id"] for r in registry_rows_raw
            if r.get("pipeline") in graphic_pipelines
        }
        # xiaohongshu_image is a graphic-pipeline registry row that this spec
        # deliberately refuses to cover (operator instruction: video line). That
        # is a documented exclusion, so it must be present in `excluded` rather
        # than silently missing.
        excluded_ids = {e.get("platform_id") for e in graphic_specs.load_specs()["excluded"]}
        covered = {pid for pid in graphic_registry if pid in spec_rows or pid in excluded_ids}
        record("spec_covers_registry_graphic_rows", graphic_registry <= covered,
               f"missing={sorted(graphic_registry - covered)} excluded={sorted(excluded_ids)}")
        record("excluded_platforms_are_documented",
               all(e.get("reason") for e in graphic_specs.load_specs()["excluded"]),
               str([e.get("platform_id") for e in graphic_specs.load_specs()["excluded"]]))

        delivery_only = [pid for pid in spec_rows if not graphic_specs.is_registry_row(pid)]
        record("delivery_platforms_expanded", len(spec_rows) >= 7,
               f"{len(spec_rows)} total, {len(delivery_only)} delivery-only: {delivery_only}")

        basis_problems = []
        for pid in spec_rows:
            row = graphic_specs.spec(pid)
            for field in ("title_max_hard", "body_max_hard"):
                if field in row and f"{field}_basis" not in row:
                    basis_problems.append(f"{pid}.{field}")
            if row.get("title_max_soft") and "title_max_soft_basis" not in row:
                basis_problems.append(f"{pid}.title_max_soft")
        record("every_limit_has_a_basis", not basis_problems, str(basis_problems))

        tier_problems = [
            pid for pid in spec_rows
            if graphic_specs.rules(pid)["body_max_soft"]
            and graphic_specs.rules(pid)["body_max_hard"]
            and graphic_specs.rules(pid)["body_max_soft"] > graphic_specs.rules(pid)["body_max_hard"]
        ]
        record("soft_never_exceeds_hard", not tier_problems, str(tier_problems))

        record("x_counts_cjk_as_two", graphic_specs.weighted_len("中a", "x") == 3,
               f"'中a' -> {graphic_specs.weighted_len('中a', 'x')}")

        weibo_shaped = graphic_specs.shape("weibo", "标题在此", "正文内容")
        record("weibo_keeps_headline_title",
               graphic_specs.rules("weibo")["native_format"] == "html"
               and graphic_specs.spec("weibo").get("pack_projection") == "text"
               and weibo_shaped["body"].startswith("标题在此")
               and "正文内容" in weibo_shaped["body"],
               weibo_shaped["body"])

        with tempfile.TemporaryDirectory() as tmp, mock.patch(__name__ + "._emit") as emit:
            draft = Path(tmp) / "draft.json"
            draft.write_text(json.dumps({"platform_id": "zhihu"}), encoding="utf-8")
            rc = cmd_dispatch(argparse.Namespace(draft=draft, dry_run=True))
            reason = emit.call_args.args[0]["reason"]
            record("deprecated_dispatch_refused", rc == 2 and reason.startswith("DEPRECATED_ENTRY_POINT"), reason)

        truncation = graphic_specs.shape("x", "", "中" * 200)
        record("hard_limit_truncates_and_reports",
               "BODY_OVER_HARD" in " ".join(truncation["blockers"])
               and graphic_specs.weighted_len(truncation["body"], "x") <= 280,
               f"len={graphic_specs.weighted_len(truncation['body'], 'x')}")

        adapter = mc.MultiChannelAdapter("x")
        draft = next(d for d, _, _ in first if d.platform_id == "x")
        for label, auth in (
            ("publish_without_authorization", None),
            ("publish_with_incomplete_authorization", {"platform_id": "x"}),
            ("publish_with_full_authorization", {
                "platform_id": draft.platform_id, "account": "explorer",
                "package_id": draft.package_id, "bundle_sha256": draft.bundle_sha256,
                "reviewer": "operator", "expires_at": "2026-12-31T00:00:00Z",
                "scope": "draft_only", "publish_mode": "MANUAL_ONLY", "fresh": True,
            }),
        ):
            try:
                adapter.publish(draft, auth)
                record(label, False, "publish 未抛异常")
            except mc.PublishAuthorizationError:
                record(label, True, "PublishAuthorizationError")

        receipt_scan = json.dumps([r for _, _, r in first], ensure_ascii=False)
        record("receipt_no_secrets", not mc.SECRET_SHAPED_RE.search(receipt_scan), "no secret-shaped value")
        record("receipt_no_absolute_paths", not mc.ABSOLUTE_PATH_RE.search(receipt_scan), "logical refs only")

        bad_package = dict(package)
        bad_images = [dict(i) for i in (package.get("images") or [])]
        if bad_images:
            bad_images[0].pop("rights", None)
            bad_package["images"] = bad_images
            try:
                mc.MultiChannelAdapter("wechat_article").pack(bad_package, account)
                record("unlicensed_asset_refused", False, "未抛异常")
            except mc.RightsGateError:
                record("unlicensed_asset_refused", True, "RightsGateError")
        else:
            record("unlicensed_asset_refused", True, "样例包无图片，跳过（非失败）")

        changed = dict(package)
        changed["bundle_sha256"] = "0" * 64
        try:
            mc.MultiChannelAdapter("zhihu", expected_bundle_sha256=str(package["bundle_sha256"])).pack(changed, account)
            record("bundle_changed_refused", False, "未抛异常")
        except mc.BundleChangedError:
            record("bundle_changed_refused", True, "BUNDLE_CHANGED")
    finally:
        for guard in reversed(guards):
            guard.stop()

    registry_hash_after = hashlib.sha256(PLATFORMS_JSON.read_bytes()).hexdigest()
    record("registry_not_modified", registry_hash_before == registry_hash_after, registry_hash_before[:16])

    freshness = graphic_specs.check_rule_freshness()
    record("platform_rules_fresh", freshness.get("ok") is True,
           f"as_of={freshness.get('as_of')} stale={freshness.get('stale')} missing={freshness.get('missing')}")
    compliance_fields = (
        "ai_disclosure", "originality_claim", "outbound_link_policy",
        "channel_fit", "daily_cap_recommended",
    )
    compliance_missing: list[str] = []
    for pid in graphic_specs.platform_ids():
        comp = graphic_specs.compliance(pid)
        for field in compliance_fields:
            value = comp.get(field)
            if (value is None or (isinstance(value, str) and not value.strip())
                    or (isinstance(value, (int, float)) and not isinstance(value, bool) and value <= 0)):
                compliance_missing.append(f"{pid}:{field}")
    record("platform_compliance_complete", not compliance_missing,
           f"{len(graphic_specs.platform_ids())} platforms; missing={compliance_missing}")

    cli_ok = CLI_ENTRY.is_file()
    record("external_cli_installed", cli_ok, str(CLI_ENTRY) if cli_ok else "missing")
    if cli_ok:
        help_proc = hidden_run(["node", str(CLI_ENTRY), "--help"], capture_output=True,
                                   text=True, encoding="utf-8", errors="replace", timeout=30)
        record("external_cli_help", help_proc.returncode == 0 and "sync" in help_proc.stdout,
               help_proc.stdout.splitlines()[0] if help_proc.stdout else "empty")
    graphic_ids = set(graphic_specs.platform_ids())
    connected = {route["platform_id"] for route in workflow_routes(ROOT) if route["connected"]}
    record("canonical_graphic_routes_tracked", graphic_ids <= connected,
           f"{len(graphic_ids & connected)}/{len(graphic_ids)}")

    blocked = [c for c in checks if c["status"] == "blocked"]
    payload = {
        "schema": "contentops.multichannel-self-test/v1",
        "network_called": False,
        "credentials_used": False,
        "checks": checks,
        "passed": len(checks) - len(blocked),
        "blocked": len(blocked),
        "status": "passed" if not blocked else "blocked",
        "generated_at": _stamp(),
    }
    if args.output:
        out = Path(args.output).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _emit(payload)
    return 0 if not blocked else 1


def cmd_pack(args: argparse.Namespace) -> int:
    package = _load_package(Path(args.package))
    account = {"account_slug": str(package.get("account") or "explorer")}
    ids = [s.strip() for s in (args.platforms or "").split(",") if s.strip()] or list(mc.delivery_platform_ids())
    unknown = [p for p in ids if p not in mc.delivery_platform_ids()]
    if unknown:
        _emit({"status": "blocked", "reason": "UNKNOWN_PLATFORM_ID", "unknown": unknown})
        return 1
    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for draft, validation, receipt in mc.build_all(package, account, ids):
        stem = draft.platform_id
        (out_dir / f"{stem}.draft.json").write_text(
            json.dumps(draft.as_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (out_dir / f"{stem}.receipt.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        entries.append({
            "platform_id": stem,
            "registry_row": draft.registry_row,
            "channel": draft.channel,
            "native_format": draft.native_format,
            "title_len": len(draft.title),
            "body_len": len(draft.body),
            "body_len_weighted": graphic_specs.weighted_len(draft.body, stem),
            "draft_sha256": draft.draft_sha256,
            "validation": validation.as_dict(),
            "publication_state": receipt["publication_state"],
            "blockers": receipt["blockers"],
            "warnings": receipt["warnings"],
        })
    index = {
        "schema": "contentops.multichannel-pack/v1",
        "package_id": package.get("bundle_id"),
        "bundle_sha256": package.get("bundle_sha256"),
        "platforms": entries,
        "network_called": False,
        "published": False,
        "generated_at": _stamp(),
    }
    (out_dir / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _emit(index)
    return 0 if all(e["validation"]["ok"] for e in entries) else 1


def cmd_dispatch(args: argparse.Namespace) -> int:
    """Preserve gate diagnostics and refuse all legacy dispatch."""
    draft_path = Path(args.draft).expanduser().resolve()
    if not draft_path.is_file():
        _emit({"status": "blocked", "network_called": False, "reason": f"DRAFT_NOT_FOUND: {draft_path.name}"})
        return 1
    doc = json.loads(draft_path.read_text(encoding="utf-8"))
    # delivery_platform_ids() also populates the adapter's platform views; the
    # dict must not be read directly here or a fresh process would see it empty
    # and refuse every draft as UNKNOWN_PLATFORM_ID.
    if doc.get("platform_id") not in mc.delivery_platform_ids():
        _emit({"status": "blocked", "network_called": False, "reason": "UNKNOWN_PLATFORM_ID"})
        return 1
    # Offline gate BEFORE any external CLI / network call. Delivery consumes the
    # validation result; it must not reach the browser bridge for a draft the gate
    # refuses (hard blockers, a self-asserted publish_authorized, a non-draft mode,
    # or a policy-refused platform such as douyin).
    gate = delivery_gate.authorize_delivery(
        str(doc.get("platform_id")),
        blockers=doc.get("blockers") or [],
        publish_authorized_claim=bool(doc.get("publish_authorized")),
        mode="draft",
    )
    if not gate.allowed:
        _emit({
            "status": "blocked", "network_called": False,
            "platform_id": doc.get("platform_id"),
            "reason": "DELIVERY_GATE_REFUSED",
            "gate": gate.to_dict(),
            "published": False, "generated_at": _stamp(),
        })
        return 1
    _emit({
        "status": "blocked", "network_called": False, "published": False,
        "platform_id": doc["platform_id"], "gate": gate.to_dict(),
        "reason": "DEPRECATED_ENTRY_POINT: use scripts/<platform>_deliver.py",
        "generated_at": _stamp(),
    })
    return 2


def cmd_status(args: argparse.Namespace) -> int:
    registry = json.loads(PLATFORMS_JSON.read_text(encoding="utf-8"))
    rows = registry["platforms"]
    graphic_ids = set(graphic_specs.platform_ids())
    graphic = [r for r in rows if r["platform_id"] in graphic_ids]
    routes = [route for route in workflow_routes(ROOT) if route["platform_id"] in graphic_ids]
    workflows: dict[str, Any] = {}
    for wf in ("gzh", "x"):
        proc = hidden_run([sys.executable, str(ROOT / "scripts" / "graphic_workflow.py"),
                               "status", "--workflow", wf, "--json"],
                              cwd=str(ROOT), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60)
        try:
            workflows[wf] = json.loads(proc.stdout)
        except json.JSONDecodeError:
            workflows[wf] = {"state": "UNPARSEABLE", "returncode": proc.returncode}
    payload = {
        "schema": "contentops.multichannel-status/v1",
        "registry": {
            "total_rows": len(rows),
            "graphic_rows": len(graphic),
            "rows": [{
                "platform_id": r["platform_id"], "strategy_platform": r["strategy_platform"],
                "pipeline": r["pipeline"], "status": r["status"],
                "publish_mode": r["publish_mode"],
                "adapter_row": bool(r.get("adapter")),
                "not_claimed": str(r.get("not_claimed") or "")[:160],
            } for r in graphic],
        },
        "graphic_routes": routes,
        "workflows": workflows,
        "external_channels": {
            "wechatsync_cli": CLI_ENTRY.is_file(),
            "cli_requires_browser_extension": True,
        },
        "video_line": {
            "scope": "Xiaohongshu and the other video platforms per operator instruction 2026-11-09",
            "platforms": list(mc.VIDEO_DELIVERY_PLATFORMS),
            "external_tool": ".runtime/sau (dreammis/social-auto-upload, MIT)",
            "graphic_adapter_excludes": ["xiaohongshu_image"],
        },
        "adapter": {
            "module": "src/contentops/platforms/multichannel.py",
            "spec": "config/platforms/graphic-platforms.yaml",
            "runner": "scripts/<platform>_deliver.py (legacy dispatch disabled)",
            "registry_rows_implemented": list(mc.supported_platform_ids()),
            "delivery_platforms_implemented": list(mc.delivery_platform_ids()),
            "capability_matrix": graphic_specs.capability_matrix(),
            "extra_delivery_channels": len(mc.EXTRA_DELIVERY_CHANNELS),
            "registry_modified": False,
            "publish_authorized": False,
        },
        "generated_at": _stamp(),
    }
    if args.output:
        out = Path(args.output).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _emit(payload)
    return 0


def _bridge_adapter(platform_id: str) -> str:
    for ch in graphic_specs.channels(platform_id):
        provider, _, adapter = ch["id"].partition(":")
        if ch["kind"] == "browser_bridge" and provider == "wechatsync":
            return adapter
    return ""


def cmd_auth(args: argparse.Namespace) -> int:
    """Ask WeChatSync to report login state through its normal bridge session."""
    available = {pid: _bridge_adapter(pid) for pid in graphic_specs.platform_ids()}
    ids = list(dict.fromkeys(s.strip() for s in args.platforms.split(",") if s.strip()))
    ids = ids or [pid for pid, adapter in available.items() if adapter]
    slug = args.account.strip()
    if slug and not any(slug in graphic_specs.allowed_accounts(pid) for pid in ids if pid in available):
        _emit({"status": "BLOCKED", "reason": "ACCOUNT_NOT_ALLOWED", "network_called": False})
        return 1
    if args.timeout <= 0:
        _emit({"status": "BLOCKED", "reason": "INVALID_TIMEOUT", "network_called": False})
        return 1
    results: list[dict[str, Any]] = []
    for pid in ids:
        adapter_id = available.get(pid, "")
        if not adapter_id:
            state = "NO_BRIDGE_CHANNEL" if pid in available else "UNKNOWN_PLATFORM"
        elif slug and slug not in graphic_specs.allowed_accounts(pid):
            state = "ACCOUNT_NOT_ALLOWED"
        else:
            state = "PENDING"
        results.append({"platform_id": pid, "bridge_adapter": adapter_id, "state": state})
    pending = [row for row in results if row["state"] == "PENDING"]
    probed = 0
    if pending and not CLI_ENTRY.is_file():
        for row in pending:
            row["state"] = "EXTERNAL_CLI_NOT_INSTALLED"
    elif pending:
        try:
            from playwright.sync_api import Error as PlaywrightError, sync_playwright
        except ImportError:
            for row in pending:
                row["state"] = "PLAYWRIGHT_NOT_INSTALLED"
        else:
            profile = account_profiles.wechatsync_profile_dir(slug) if slug else None
            try:
                # Browser startup can emit local diagnostics; expose only the filtered result.
                with redirect_stdout(StringIO()), sync_playwright() as pw, wcs_bridge.bridge_session(
                    pw, profile_dir=profile,
                ) as session:
                    for row in pending:
                        probed += 1
                        result = wcs_bridge.run_cli(
                            ["auth", row["bridge_adapter"]], token=session["token"], timeout_ms=args.timeout,
                        )
                        observed = wcs_bridge.parse_auth_result(result["stdout"])
                        row["returncode"] = result["returncode"]
                        if result["returncode"] == 124:
                            row["state"] = "PROBE_TIMEOUT"
                        elif observed["offline"] or not result["bridge_connected"]:
                            row["state"] = "BRIDGE_OFFLINE"
                        elif result["returncode"] == 0:
                            row["state"] = "LOGGED_IN" if observed["logged_in"] else "NOT_LOGGED_IN"
                        else:
                            row["state"] = "UNKNOWN"
            except (wcs_bridge.BridgeError, OSError, PlaywrightError):
                for row in pending:
                    if row["state"] == "PENDING":
                        row["state"] = "BRIDGE_PROBE_FAILED"

    ready = sum(row["state"] == "LOGGED_IN" for row in results)
    all_ready = bool(results) and ready == len(results)
    payload = {
        "schema": "contentops.bridge-auth/v1",
        "account_slug": slug,
        "network_called": probed > 0,
        "published": False,
        "probed": probed,
        "logged_in": ready,
        "results": results,
        "conclusion": "所选桥接平台均已登录" if all_ready else "部分所选平台的桥接登录态待确认",
        "generated_at": _stamp(),
    }
    if args.output:
        out = Path(args.output).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _emit(payload)
    return 0 if all_ready else 1


def cmd_health(args: argparse.Namespace) -> int:
    """Run an offline read-only pre-flight health check across graphic channels."""
    selected = [s.strip() for s in (args.platforms or "").split(",") if s.strip()] or None
    try:
        payload = channel_health.inspect_channels(
            root=ROOT,
            platforms=selected,
            as_of=args.as_of or None,
        )
    except ValueError as exc:
        _emit({"schema": channel_health.SCHEMA, "status": "BLOCKED", "reason": str(exc)})
        return 2
    if args.output:
        out = Path(args.output).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _emit(payload)
    return 0


def main() -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list")
    p_list.set_defaults(func=cmd_list)

    p_test = sub.add_parser("self-test")
    p_test.add_argument("--package", default=str(DEFAULT_PACKAGE))
    p_test.add_argument("--output")
    p_test.set_defaults(func=cmd_self_test)

    p_pack = sub.add_parser("pack")
    p_pack.add_argument("--package", default=str(DEFAULT_PACKAGE))
    p_pack.add_argument("--platforms", default="")
    p_pack.add_argument("--out", default=str(ROOT / ".runtime" / "multichannel-out"))
    p_pack.set_defaults(func=cmd_pack)

    p_dispatch = sub.add_parser(
        "dispatch",
        help="[DEPRECATED — use scripts/*_deliver.py] check gates and refuse dispatch",
    )
    p_dispatch.add_argument("--draft", required=True)
    p_dispatch.add_argument("--channel", default="")
    p_dispatch.add_argument("--dry-run", action="store_true")
    p_dispatch.add_argument("--timeout", default="20")
    p_dispatch.set_defaults(func=cmd_dispatch)

    p_status = sub.add_parser("status")
    p_status.add_argument("--output")
    p_status.set_defaults(func=cmd_status)

    p_auth = sub.add_parser("auth")
    p_auth.add_argument("--platforms", default="")
    p_auth.add_argument("--account", default="", help="account slug for the isolated browser profile")
    p_auth.add_argument("--timeout", default=8000, type=int)
    p_auth.add_argument("--output")
    p_auth.set_defaults(func=cmd_auth)

    p_health = sub.add_parser(
        "health",
        help="Offline read-only pre-flight check for all 7 graphic delivery channels and rule freshness",
    )
    p_health.add_argument("--platforms", default="")
    p_health.add_argument("--as-of", default="")
    p_health.add_argument("--output")
    p_health.set_defaults(func=cmd_health)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
