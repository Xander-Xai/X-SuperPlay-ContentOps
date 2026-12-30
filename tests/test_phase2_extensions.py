"""TDD tests for OSS-P2 (Issue #525): Phase 2 default-OFF extension interfaces.

Contracts pinned here (all offline, synthetic, zero network, zero secrets):
1. ``policy`` exposes all 7 extension descriptors (default OFF, with risk
   summary, rollback steps, and license boundary) and validates explicit
   human approval strictly (bool-only ``approved``, non-expired timestamp,
   matching platform/account/action, non-empty approver/data_scope).
2. ``readonly_mcp`` allows only the 3 read-only, no-network tools and refuses
   disallowed tools with ``TOOL_NOT_ALLOWED_READONLY_MCP``.
3. ``readonly_mcp.propose_local_draft`` is default OFF and keeps drafting
   strictly separated from approval and publication.
4. ``staggered_scheduler`` plans human-reminder-only staggered slots and marks
   plans stale with ``STALE_COPY_REQUIRES_REAPPROVAL`` when copy drifts.
5. ``staggered_scheduler.execute_auto_publish`` is default OFF
   (``AUTO_PUBLISH_DISABLED_BY_DEFAULT``) and ``pause_and_cancel_pending``
   cancels only pending slots without touching recorded ones.
6. ``browser_bridge`` defaults to WeChatSync (draft-only) and gates MultiPost
   behind default-OFF approval, proprietary-agent exclusion, no pending write,
   and four strict boolean evidence flags (still ``NOT_RUN`` offline).
7. ``growth_monitor.evaluate_sliding_window`` deduplicates exact observations,
   isolates accounts and metric definitions, detects threshold alerts, and
   pauses on insufficient samples, counter rollbacks, or timestamp anomalies.
8. ``growth_monitor.run_online_scrape`` is default OFF
   (``ONLINE_SCRAPING_DISABLED_BY_DEFAULT``).
9. ``unified_inbox`` isolates accounts, keeps reply drafts unsent, keeps
   auto-reply default OFF, keeps X strictly manual-only even with approval
   (``X_MANUAL_ONLY_POLICY``), and exposes ``freeze_auto_reply``.
10. ``account_env_hook`` blocks identity mismatches, keeps proxy/fingerprint
    default OFF, and supports rollback to a standard isolated profile.
11. ``alert_dispatcher`` redacts secrets and host paths in dry-run previews
    across supported channels, enforces default OFF and recipient allowlists,
    and passes only redacted payloads to an injected sender stub.
12. All extension helpers are offline and never mutate caller inputs.
"""

from __future__ import annotations

import copy
import json
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.extensions import (  # noqa: E402
    account_env_hook,
    alert_dispatcher,
    browser_bridge,
    growth_monitor,
    policy,
    readonly_mcp,
    staggered_scheduler,
    unified_inbox,
)

AS_OF = "2026-12-29T12:00:00+00:00"
FUTURE_EXPIRY = "2026-12-30T12:00:00+00:00"
PAST_EXPIRY = "2026-12-29T11:59:59+00:00"

EXPECTED_EXTENSION_IDS = (
    "readonly_mcp_write",
    "auto_publish",
    "multipost_bridge",
    "online_scraper",
    "auto_reply",
    "proxy_fingerprint",
    "outbound_alerts",
)

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def _expect_error(fn, exc_type: type[BaseException], needle: str | None = None, *, label: str) -> BaseException:
    try:
        fn()
    except exc_type as exc:
        if needle is not None and needle not in str(exc):
            raise AssertionError(
                f"Expected {exc_type.__name__} containing {needle!r} for {label}, got {exc!r}"
            ) from exc
        return exc
    raise AssertionError(f"Expected {exc_type.__name__} for {label}, but no error was raised")


def _make_approval(
    *,
    approved=True,
    approver: str = "founder",
    platform: str = "wechat_article",
    account: str = "x-superplay-1024",
    action: str = "draft",
    data_scope: str = "local_draft_only",
    expires_at: str = FUTURE_EXPIRY,
):
    return policy.ExtensionApproval(
        approved=approved,
        approver=approver,
        platform=platform,
        account=account,
        action=action,
        data_scope=data_scope,
        expires_at=expires_at,
    )


@test
def test_policy_default_off_and_approval_validation() -> None:
    extensions = policy.list_extensions()
    assert len(extensions) == len(EXPECTED_EXTENSION_IDS), extensions
    ext_ids = {ext.extension_id for ext in extensions}
    assert ext_ids == set(EXPECTED_EXTENSION_IDS), ext_ids

    for ext in extensions:
        assert ext.default_enabled is False, f"{ext.extension_id} must default OFF"
        assert isinstance(ext.risk_summary, str) and ext.risk_summary.strip(), ext
        assert (
            isinstance(ext.rollback_steps, (list, tuple))
            and len(ext.rollback_steps) > 0
            and all(isinstance(step, str) and step.strip() for step in ext.rollback_steps)
        ), ext
        assert isinstance(ext.license_boundary, str) and ext.license_boundary.strip(), ext

    invalid_cases = [
        ("none approval", None),
        ("string true approved", _make_approval(approved="true")),
        ("int 1 approved", _make_approval(approved=1)),
        ("false approved", _make_approval(approved=False)),
        ("expired timestamp", _make_approval(expires_at=PAST_EXPIRY)),
        ("equal timestamp", _make_approval(expires_at=AS_OF)),
        ("mismatched platform", _make_approval(platform="zhihu")),
        ("mismatched account", _make_approval(account="x-superplay-future-intelligence")),
        ("mismatched action", _make_approval(action="publish")),
        ("empty approver", _make_approval(approver="")),
        ("whitespace approver", _make_approval(approver="   ")),
        ("empty data_scope", _make_approval(data_scope="")),
        ("whitespace data_scope", _make_approval(data_scope="   ")),
    ]
    for label, candidate in invalid_cases:
        _expect_error(
            lambda c=candidate: policy.require_explicit_approval(
                c,
                platform="wechat_article",
                account="x-superplay-1024",
                action="draft",
                as_of=AS_OF,
            ),
            policy.ExtensionDisabledError,
            label=label,
        )

    valid = _make_approval()
    policy.require_explicit_approval(
        valid,
        platform="wechat_article",
        account="x-superplay-1024",
        action="draft",
        as_of=AS_OF,
    )
    print("[ok] 1. policy default-OFF descriptors and strict approval validation")


@test
def test_readonly_mcp_allowlist_and_refusals() -> None:
    expected_tools = {
        "list_platform_matrix": "contentops.unified-platform-matrix/v1",
        "list_dual_draft_view": "contentops.dual-draft-view/v1",
        "build_redacted_diagnostics": "contentops.diagnostic-bundle/v1",
    }
    for tool_name, expected_schema in expected_tools.items():
        result = readonly_mcp.call_tool(tool_name, {})
        assert result["read_only"] is True, result
        assert result["network_called"] is False, result
        assert result["schema"] == expected_schema, result

    for disallowed in ("run_sql", "read_file", "read_env", "publish_post", "read_raw_logs"):
        _expect_error(
            lambda t=disallowed: readonly_mcp.call_tool(t, {}),
            ValueError,
            "TOOL_NOT_ALLOWED_READONLY_MCP",
            label=f"disallowed MCP tool {disallowed}",
        )
    print("[ok] 2. readonly MCP allowlist and refusals")


@test
def test_gated_local_draft_proposal_separates_drafting_from_approval() -> None:
    _expect_error(
        lambda: readonly_mcp.propose_local_draft(
            platform="wechat_article",
            account="x-superplay-1024",
            title="t",
            body="b",
        ),
        policy.ExtensionDisabledError,
        label="propose_local_draft default OFF",
    )
    _expect_error(
        lambda: readonly_mcp.propose_local_draft(
            platform="wechat_article",
            account="x-superplay-1024",
            title="t",
            body="b",
            enabled=True,
            approval=None,
            as_of=AS_OF,
        ),
        policy.ExtensionDisabledError,
        label="propose_local_draft enabled without approval",
    )

    approval = _make_approval(
        platform="wechat_article",
        account="x-superplay-1024",
        action="draft",
        data_scope="local_draft_only",
    )
    proposal = readonly_mcp.propose_local_draft(
        platform="wechat_article",
        account="x-superplay-1024",
        title="t",
        body="b",
        enabled=True,
        approval=approval,
        as_of=AS_OF,
    )
    assert proposal["approved"] is False, proposal
    assert proposal["publish_authorized"] is False, proposal
    assert proposal["can_approve"] is False, proposal
    assert proposal["external_write_executed"] is False, proposal
    assert proposal["platform"] == "wechat_article", proposal
    assert proposal["account"] == "x-superplay-1024", proposal
    assert proposal["title"] == "t", proposal
    assert proposal["body"] == "b", proposal
    print("[ok] 3. gated local draft proposal separates drafting from approval")


@test
def test_staggered_scheduler_reminders_and_copy_invalidation() -> None:
    targets = ["wechat_article", "zhihu", "csdn"]
    plan = staggered_scheduler.plan_staggered_reminders(
        first_release_at="2026-12-30T09:00:00+08:00",
        interval_minutes=60,
        targets=targets,
        planned_content_version="v1",
        current_content_version="v1",
    )
    assert plan["stale"] is False, plan
    assert plan["auto_publish_executed"] is False, plan
    slots = plan["slots"]
    assert len(slots) == 3, slots

    timestamps = [datetime.fromisoformat(slot["scheduled_at"]) for slot in slots]
    assert int((timestamps[1] - timestamps[0]).total_seconds()) == 3600, timestamps
    assert int((timestamps[2] - timestamps[1]).total_seconds()) == 3600, timestamps

    for expected_target, slot in zip(targets, slots):
        assert slot["target"] == expected_target, slot
        assert slot["action"] == "remind_human_only", slot
        assert slot["auto_publish_executed"] is False, slot
        assert slot["status"] == "pending", slot

    stale_plan = staggered_scheduler.plan_staggered_reminders(
        first_release_at="2026-12-30T09:00:00+08:00",
        interval_minutes=60,
        targets=targets,
        planned_content_version="v1",
        current_content_version="v2",
    )
    assert stale_plan["stale"] is True, stale_plan
    assert "STALE_COPY_REQUIRES_REAPPROVAL" in stale_plan["blockers"], stale_plan
    assert stale_plan["auto_publish_executed"] is False, stale_plan
    print("[ok] 4. staggered scheduler reminders and copy version invalidation")


@test
def test_auto_publish_hook_default_off_and_rollback() -> None:
    plan = staggered_scheduler.plan_staggered_reminders(
        first_release_at="2026-12-30T09:00:00+08:00",
        interval_minutes=60,
        targets=["wechat_article", "zhihu", "csdn"],
        planned_content_version="v1",
        current_content_version="v1",
    )
    _expect_error(
        lambda: staggered_scheduler.execute_auto_publish(plan),
        policy.ExtensionDisabledError,
        "AUTO_PUBLISH_DISABLED_BY_DEFAULT",
        label="execute_auto_publish default OFF",
    )

    mixed_plan = copy.deepcopy(plan)
    mixed_plan["slots"][0]["status"] = "recorded"
    cancelled = staggered_scheduler.pause_and_cancel_pending(mixed_plan)
    assert cancelled["paused"] is True, cancelled
    assert cancelled["slots"][0]["status"] == "recorded", cancelled
    assert cancelled["slots"][1]["status"] == "cancelled", cancelled
    assert cancelled["slots"][2]["status"] == "cancelled", cancelled
    print("[ok] 5. auto-publish hook default OFF and rollback preserves recorded slots")


@test
def test_browser_bridge_default_wechatsync_and_multipost_gates() -> None:
    default = browser_bridge.default_bridge()
    assert isinstance(default, browser_bridge.WeChatSyncBridgeDescriptor), default
    assert default.bridge_id == "wechatsync", default
    assert default.default_enabled is True, default
    assert default.draft_only is True, default

    approval = _make_approval(
        platform="wechat_article",
        account="x-superplay-1024",
        action="multipost_bridge",
        data_scope="draft_bridge_only",
    )
    all_verified = {
        "standalone_oss_build_verified": True,
        "draft_only_verified": True,
        "account_identity_verified": True,
        "idempotency_verified": True,
    }

    _expect_error(
        lambda: browser_bridge.enable_multipost_bridge(
            platform="wechat_article",
            account="x-superplay-1024",
            **all_verified,
        ),
        policy.ExtensionDisabledError,
        label="enable_multipost_bridge default OFF",
    )
    _expect_error(
        lambda: browser_bridge.enable_multipost_bridge(
            platform="wechat_article",
            account="x-superplay-1024",
            enabled=True,
            approval=approval,
            as_of=AS_OF,
            proprietary_store_agent=True,
            has_pending_write=False,
            **all_verified,
        ),
        ValueError,
        "PROPRIETARY_AGENT_EXCLUDED",
        label="proprietary store agent excluded",
    )
    _expect_error(
        lambda: browser_bridge.enable_multipost_bridge(
            platform="wechat_article",
            account="x-superplay-1024",
            enabled=True,
            approval=approval,
            as_of=AS_OF,
            proprietary_store_agent=False,
            has_pending_write=True,
            **all_verified,
        ),
        ValueError,
        "PENDING_WRITE_FORBIDS_BRIDGE_SWITCH",
        label="pending write blocks bridge switch",
    )

    for flag in all_verified:
        for bad_value in (False, "true", 1):
            flags = dict(all_verified)
            flags[flag] = bad_value
            _expect_error(
                lambda f=flags: browser_bridge.enable_multipost_bridge(
                    platform="wechat_article",
                    account="x-superplay-1024",
                    enabled=True,
                    approval=approval,
                    as_of=AS_OF,
                    proprietary_store_agent=False,
                    has_pending_write=False,
                    **f,
                ),
                ValueError,
                label=f"missing strict bool evidence {flag}={bad_value!r}",
            )

    result = browser_bridge.enable_multipost_bridge(
        platform="wechat_article",
        account="x-superplay-1024",
        enabled=True,
        approval=approval,
        as_of=AS_OF,
        proprietary_store_agent=False,
        has_pending_write=False,
        **all_verified,
    )
    assert result["live_bridge_executed"] is False, result
    assert result["status"] == "NOT_RUN", result
    print("[ok] 6. browser bridge default WeChatSync and MultiPost gates")


@test
def test_growth_monitor_sliding_window_and_anomaly_pauses() -> None:
    def sample(
        *,
        observed_at: str,
        value: int,
        account: str = "x-superplay-1024",
        metric_definition: str = "views",
        content_id: str = "post-1",
        platform: str = "zhihu",
    ) -> dict:
        return {
            "platform": platform,
            "account": account,
            "content_id": content_id,
            "metric_definition": metric_definition,
            "observed_at": observed_at,
            "value": value,
        }

    # Exact duplicates deduplicate; delta meets threshold -> ALERT.
    alert_samples = [
        sample(observed_at="2026-12-29T10:00:00+00:00", value=100),
        sample(observed_at="2026-12-29T10:00:00+00:00", value=100),
        sample(observed_at="2026-12-29T11:00:00+00:00", value=160),
    ]
    alert_res = growth_monitor.evaluate_sliding_window(
        alert_samples, window_size=2, alert_threshold=50
    )
    assert alert_res["status"] == "ALERT", alert_res
    assert alert_res["series"][0]["delta"] == 60, alert_res
    assert alert_res["series"][0]["sample_count"] == 2, alert_res

    # Below threshold -> NORMAL.
    normal_res = growth_monitor.evaluate_sliding_window(
        [
            sample(observed_at="2026-12-29T10:00:00+00:00", value=100),
            sample(observed_at="2026-12-29T11:00:00+00:00", value=120),
        ],
        window_size=2,
        alert_threshold=50,
    )
    assert normal_res["status"] == "NORMAL", normal_res
    assert normal_res["series"][0]["delta"] == 20, normal_res

    # (a) Insufficient samples (single unique observation).
    insufficient_res = growth_monitor.evaluate_sliding_window(
        [
            sample(observed_at="2026-12-29T10:00:00+00:00", value=100),
            sample(observed_at="2026-12-29T10:00:00+00:00", value=100),
        ],
        window_size=2,
        alert_threshold=50,
    )
    assert insufficient_res["status"] == "PAUSED", insufficient_res
    assert "INSUFFICIENT_SAMPLES" in insufficient_res["blockers"], insufficient_res

    # (b) Counter rollback (100 -> 80).
    rollback_res = growth_monitor.evaluate_sliding_window(
        [
            sample(observed_at="2026-12-29T10:00:00+00:00", value=100),
            sample(observed_at="2026-12-29T11:00:00+00:00", value=80),
        ],
        window_size=2,
        alert_threshold=50,
    )
    assert rollback_res["status"] == "PAUSED", rollback_res
    assert "COUNTER_ROLLBACK_ANOMALY" in rollback_res["blockers"], rollback_res

    # (c) Non-monotonic / invalid timestamps.
    non_monotonic_res = growth_monitor.evaluate_sliding_window(
        [
            sample(observed_at="2026-12-29T11:00:00+00:00", value=100),
            sample(observed_at="2026-12-29T10:30:00+00:00", value=120),
        ],
        window_size=2,
        alert_threshold=10,
    )
    assert non_monotonic_res["status"] == "PAUSED", non_monotonic_res
    assert "TIMESTAMP_ANOMALY" in non_monotonic_res["blockers"], non_monotonic_res

    invalid_ts_res = growth_monitor.evaluate_sliding_window(
        [
            sample(observed_at="not-a-timestamp", value=100),
            sample(observed_at="2026-12-29T11:00:00+00:00", value=120),
        ],
        window_size=2,
        alert_threshold=10,
    )
    assert invalid_ts_res["status"] == "PAUSED", invalid_ts_res
    assert "TIMESTAMP_ANOMALY" in invalid_ts_res["blockers"], invalid_ts_res

    # Isolation across accounts and metric definitions (must never compare across them).
    isolated_res = growth_monitor.evaluate_sliding_window(
        [
            sample(observed_at="2026-12-29T10:00:00+00:00", value=100, account="x-superplay-1024", metric_definition="views"),
            sample(observed_at="2026-12-29T11:00:00+00:00", value=999, account="x-superplay-future-intelligence", metric_definition="views"),
            sample(observed_at="2026-12-29T11:00:00+00:00", value=500, account="x-superplay-1024", metric_definition="likes"),
        ],
        window_size=2,
        alert_threshold=10,
    )
    assert isolated_res["status"] == "PAUSED", isolated_res
    assert "INSUFFICIENT_SAMPLES" in isolated_res["blockers"], isolated_res
    for entry in isolated_res["series"]:
        assert entry["delta"] is None, entry
    print("[ok] 7. growth monitor sliding window, isolation, and anomaly pauses")


@test
def test_online_scraper_default_off() -> None:
    _expect_error(
        lambda: growth_monitor.run_online_scrape(
            platform="zhihu",
            account="x-superplay-1024",
            target_url="https://example.invalid/post",
        ),
        policy.ExtensionDisabledError,
        "ONLINE_SCRAPING_DISABLED_BY_DEFAULT",
        label="run_online_scrape default OFF",
    )
    print("[ok] 8. online scraper default OFF")


@test
def test_unified_inbox_isolation_reply_draft_and_x_manual_only() -> None:
    messages = [
        {
            "message_id": "m1",
            "account": "x-superplay-1024",
            "platform": "zhihu",
            "body": "Great breakdown!",
        },
        {
            "message_id": "fi-m2",
            "account": "x-superplay-future-intelligence",
            "platform": "zhihu",
            "body": "FI_SECRET_BODY",
        },
    ]
    view = unified_inbox.build_inbox_view(messages, account="x-superplay-1024")
    assert len(view["messages"]) == 1, view
    assert view["messages"][0]["message_id"] == "m1", view
    rendered = json.dumps(view, ensure_ascii=False)
    assert "x-superplay-future-intelligence" not in rendered, rendered
    assert "fi-m2" not in rendered, rendered
    assert "FI_SECRET_BODY" not in rendered, rendered

    draft = unified_inbox.create_reply_draft(
        message_id="m1",
        account="x-superplay-1024",
        platform="zhihu",
        text="thanks",
    )
    assert draft["status"] == "draft_only", draft
    assert draft["sent"] is False, draft
    assert draft["auto_reply_used"] is False, draft

    _expect_error(
        lambda: unified_inbox.send_auto_reply(
            platform="zhihu",
            account="x-superplay-1024",
            message_id="m1",
            text="thanks",
        ),
        policy.ExtensionDisabledError,
        "AUTO_REPLY_DISABLED_BY_DEFAULT",
        label="send_auto_reply default OFF",
    )

    valid_x_approval = _make_approval(
        platform="x",
        account="x-superplay-1024",
        action="auto_reply",
        data_scope="reply_only",
    )
    _expect_error(
        lambda: unified_inbox.send_auto_reply(
            platform="x",
            account="x-superplay-1024",
            message_id="mx",
            text="thanks",
            enabled=True,
            approval=valid_x_approval,
            as_of=AS_OF,
        ),
        ValueError,
        "X_MANUAL_ONLY_POLICY",
        label="X stays manual-only even with valid approval",
    )

    frozen = unified_inbox.freeze_auto_reply()
    assert frozen == {"frozen": True, "outbound_blocked": True}, frozen
    print("[ok] 9. unified inbox isolation, reply draft, and X manual-only policy")


@test
def test_account_env_hook_identity_mismatch_and_proxy_default_off() -> None:
    mismatch = account_env_hook.verify_profile_binding(
        expected_account="x-superplay-1024",
        observed_account="x-superplay-future-intelligence",
        platform="zhihu",
    )
    assert mismatch["allowed"] is False, mismatch
    assert "ACCOUNT_IDENTITY_MISMATCH" in mismatch["blockers"], mismatch

    matched = account_env_hook.verify_profile_binding(
        expected_account="x-superplay-1024",
        observed_account="x-superplay-1024",
        platform="zhihu",
    )
    assert matched["allowed"] is True, matched
    assert matched["blockers"] == [], matched

    _expect_error(
        lambda: account_env_hook.enable_proxy_fingerprint(
            account="x-superplay-1024",
            platform="zhihu",
        ),
        policy.ExtensionDisabledError,
        "PROXY_FINGERPRINT_DISABLED_BY_DEFAULT",
        label="enable_proxy_fingerprint default OFF",
    )

    rollback = account_env_hook.rollback_to_standard_profile()
    assert rollback == {
        "proxy_enabled": False,
        "fingerprint_enabled": False,
        "profile_mode": "standard_isolated",
    }, rollback
    print("[ok] 10. account env hook identity check and proxy default OFF")


@test
def test_alert_dispatcher_redacted_preview_and_allowlist_gate() -> None:
    synthetic_secret = "sk-" + "A" * 24
    synthetic_path = r"D:\Projects\secret\a.json"
    raw_summary = f"token {synthetic_secret} at {synthetic_path}"

    for channel in ("feishu", "telegram", "webhook"):
        preview = alert_dispatcher.build_alert_preview(channel=channel, summary=raw_summary)
        assert preview["mode"] == "local_dry_run", preview
        assert preview["outbound_sent"] is False, preview
        assert preview["channel"] == channel, preview
        assert synthetic_secret not in preview["summary"], preview
        assert synthetic_path not in preview["summary"], preview
        assert "<REDACTED>" in preview["summary"], preview
        assert "<PRIVATE_ROOT>" in preview["summary"], preview

    _expect_error(
        lambda: alert_dispatcher.build_alert_preview(channel="sms", summary="hello"),
        ValueError,
        label="unsupported alert channel",
    )

    _expect_error(
        lambda: alert_dispatcher.dispatch_alert(
            channel="feishu",
            recipient="ops-room",
            summary=raw_summary,
            allowlisted_recipients=["ops-room"],
        ),
        policy.ExtensionDisabledError,
        "OUTBOUND_ALERTS_DISABLED_BY_DEFAULT",
        label="dispatch_alert default OFF",
    )

    approval = _make_approval(
        platform="feishu",
        account="x-superplay-1024",
        action="outbound_alert",
        data_scope="redacted_summary_only",
    )
    _expect_error(
        lambda: alert_dispatcher.dispatch_alert(
            channel="feishu",
            recipient="unlisted-room",
            summary=raw_summary,
            allowlisted_recipients=["ops-room"],
            enabled=True,
            approval=approval,
            as_of=AS_OF,
        ),
        ValueError,
        "RECIPIENT_NOT_ALLOWLISTED",
        label="non-allowlisted recipient refused",
    )

    sent_payloads: list[dict] = []

    def _stub_sender(payload: dict) -> dict:
        sent_payloads.append(copy.deepcopy(payload))
        return {"ok": True}

    no_sender_result = alert_dispatcher.dispatch_alert(
        channel="feishu",
        recipient="ops-room",
        summary=raw_summary,
        allowlisted_recipients=["ops-room"],
        enabled=True,
        approval=approval,
        as_of=AS_OF,
    )
    assert no_sender_result["dispatched_to_sender"] is False, no_sender_result
    assert no_sender_result["sender_invoked"] is False, no_sender_result
    assert no_sender_result["outbound_sent"] is False, no_sender_result
    assert no_sender_result["status"] == "NOT_RUN", no_sender_result
    assert sent_payloads == [], sent_payloads

    dispatched = alert_dispatcher.dispatch_alert(
        channel="feishu",
        recipient="ops-room",
        summary=raw_summary,
        allowlisted_recipients=["ops-room"],
        enabled=True,
        approval=approval,
        as_of=AS_OF,
        sender=_stub_sender,
    )
    assert dispatched["dispatched_to_sender"] is True, dispatched
    assert dispatched["sender_invoked"] is True, dispatched
    assert dispatched["outbound_sent"] is True, dispatched
    assert dispatched["status"] == "SENT", dispatched
    assert dispatched["sender_result"] == {"ok": True}, dispatched
    dispatched_serialized = json.dumps(dispatched, ensure_ascii=False)
    assert synthetic_secret not in dispatched_serialized, dispatched_serialized
    assert synthetic_path not in dispatched_serialized, dispatched_serialized
    assert len(sent_payloads) == 1, sent_payloads
    serialized = json.dumps(sent_payloads[0], ensure_ascii=False)
    assert synthetic_secret not in serialized, serialized
    assert synthetic_path not in serialized, serialized
    assert "<REDACTED>" in serialized, serialized
    assert "<PRIVATE_ROOT>" in serialized, serialized

    def _failing_sender(payload: dict) -> dict:
        return {"ok": False, "error": "synthetic transport refusal"}

    failed_send = alert_dispatcher.dispatch_alert(
        channel="feishu",
        recipient="ops-room",
        summary=raw_summary,
        allowlisted_recipients=["ops-room"],
        enabled=True,
        approval=approval,
        as_of=AS_OF,
        sender=_failing_sender,
    )
    assert failed_send["dispatched_to_sender"] is True, failed_send
    assert failed_send["sender_invoked"] is True, failed_send
    assert failed_send["outbound_sent"] is False, failed_send
    assert failed_send["status"] == "SENDER_REPORTED_FAILURE", failed_send
    assert failed_send["sender_result"].get("ok") is False, failed_send

    unknown_send = alert_dispatcher.dispatch_alert(
        channel="feishu",
        recipient="ops-room",
        summary=raw_summary,
        allowlisted_recipients=["ops-room"],
        enabled=True,
        approval=approval,
        as_of=AS_OF,
        sender=lambda _payload: {"ok": "true"},
    )
    assert unknown_send["sender_invoked"] is True, unknown_send
    assert unknown_send["outbound_sent"] is False, unknown_send
    assert unknown_send["status"] == "SENDER_OUTCOME_UNKNOWN", unknown_send

    def _raising_sender(payload: dict) -> dict:
        raise RuntimeError(
            f"transport refused recipient ops-room secret {synthetic_secret} at {synthetic_path}"
        )

    raised = alert_dispatcher.dispatch_alert(
        channel="feishu",
        recipient="ops-room",
        summary=raw_summary,
        allowlisted_recipients=["ops-room"],
        enabled=True,
        approval=approval,
        as_of=AS_OF,
        sender=_raising_sender,
    )
    assert raised["dispatched_to_sender"] is True, raised
    assert raised["sender_invoked"] is True, raised
    assert raised["outbound_sent"] is False, raised
    assert raised["status"] == "SENDER_FAILED", raised
    assert raised["sender_error_type"] == "RuntimeError", raised
    assert "sender_result" not in raised, raised
    raised_serialized = json.dumps(raised, ensure_ascii=False)
    for leaked in (synthetic_secret, synthetic_path, "ops-room", "transport refused", "secret "):
        assert leaked not in raised_serialized, (leaked, raised_serialized)
    print("[ok] 11. alert dispatcher redacted preview and allowlist gate")


@test
def test_all_extensions_offline_and_non_mutating() -> None:
    samples = [
        {
            "platform": "zhihu",
            "account": "x-superplay-1024",
            "content_id": "post-1",
            "metric_definition": "views",
            "observed_at": "2026-12-29T10:00:00+00:00",
            "value": 100,
        },
        {
            "platform": "zhihu",
            "account": "x-superplay-1024",
            "content_id": "post-1",
            "metric_definition": "views",
            "observed_at": "2026-12-29T11:00:00+00:00",
            "value": 140,
        },
    ]
    messages = [
        {
            "message_id": "m1",
            "account": "x-superplay-1024",
            "platform": "zhihu",
            "body": "hi",
        },
        {
            "message_id": "fi-m2",
            "account": "x-superplay-future-intelligence",
            "platform": "zhihu",
            "body": "secret",
        },
    ]
    targets = ["wechat_article", "zhihu"]
    allowlist = ["ops-room"]

    before_samples = copy.deepcopy(samples)
    before_messages = copy.deepcopy(messages)
    before_targets = copy.deepcopy(targets)
    before_allowlist = copy.deepcopy(allowlist)

    growth_monitor.evaluate_sliding_window(samples, window_size=2, alert_threshold=50)
    unified_inbox.build_inbox_view(messages, account="x-superplay-1024")
    plan = staggered_scheduler.plan_staggered_reminders(
        first_release_at="2026-12-30T09:00:00+08:00",
        interval_minutes=60,
        targets=targets,
        planned_content_version="v1",
        current_content_version="v1",
    )
    before_plan = copy.deepcopy(plan)
    staggered_scheduler.pause_and_cancel_pending(plan)
    alert_dispatcher.build_alert_preview(
        channel="feishu",
        summary="token sk-" + "A" * 24 + " at D:\\Projects\\secret\\a.json",
    )
    approval = _make_approval(
        platform="feishu",
        account="x-superplay-1024",
        action="outbound_alert",
        data_scope="redacted_summary_only",
    )
    alert_dispatcher.dispatch_alert(
        channel="feishu",
        recipient="ops-room",
        summary="ok",
        allowlisted_recipients=allowlist,
        enabled=True,
        approval=approval,
        as_of=AS_OF,
        sender=lambda _payload: {"ok": True},
    )

    assert samples == before_samples, "growth_monitor mutated samples"
    assert messages == before_messages, "unified_inbox mutated messages"
    assert targets == before_targets, "staggered_scheduler mutated targets"
    assert plan == before_plan, "pause_and_cancel_pending mutated plan"
    assert allowlist == before_allowlist, "alert_dispatcher mutated allowlist"
    print("[ok] 12. all extension helpers are offline and non-mutating")


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "phase2 extensions")


if __name__ == "__main__":
    sys.exit(main())
