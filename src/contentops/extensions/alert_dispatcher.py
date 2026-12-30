"""Redacted outbound alert preview and default-OFF allowlisted dispatcher hook."""

from __future__ import annotations

import copy
from collections.abc import Callable, Sequence
from typing import Any

from contentops.evidence import diagnostic_bundle
from contentops.extensions import policy

EXTENSION_ID = "outbound_alerts"
DISABLED_CODE = "OUTBOUND_ALERTS_DISABLED_BY_DEFAULT"
PREVIEW_SCHEMA = "contentops.extension-alert-preview/v1"
PAYLOAD_SCHEMA = "contentops.extension-alert-payload/v1"
SUPPORTED_CHANNELS = frozenset({"feishu", "telegram", "webhook"})


def build_alert_preview(*, channel: str, summary: str) -> dict[str, Any]:
    """Build a local dry-run alert preview redacted via diagnostic_bundle."""
    if not isinstance(channel, str) or channel not in SUPPORTED_CHANNELS:
        raise ValueError(
            f"UNSUPPORTED_ALERT_CHANNEL: {channel!r} not in {sorted(SUPPORTED_CHANNELS)}"
        )
    if not isinstance(summary, str):
        raise ValueError("summary must be a string")

    bundle = diagnostic_bundle.build_diagnostic_bundle(
        receipt_summaries=[{"summary": summary}],
        strict=False,
    )
    redacted_summary = bundle["receipts"][0]["summary"] or ""

    return {
        "schema": PREVIEW_SCHEMA,
        "channel": channel,
        "summary": redacted_summary,
        "mode": "local_dry_run",
        "outbound_sent": False,
        "redaction_summary": copy.deepcopy(bundle["redaction_summary"]),
    }


def dispatch_alert(
    *,
    channel: str,
    recipient: str,
    summary: str,
    allowlisted_recipients: Sequence[str],
    enabled: bool = False,
    approval: policy.ExtensionApproval | None = None,
    account: str | None = None,
    as_of: str | None = None,
    sender: Callable[[dict[str, Any]], Any] | None = None,
) -> dict[str, Any]:
    """Default-OFF alert dispatcher; sends only redacted payloads to allowlisted recipients."""
    if not isinstance(channel, str) or channel not in SUPPORTED_CHANNELS:
        raise ValueError(
            f"UNSUPPORTED_ALERT_CHANNEL: {channel!r} not in {sorted(SUPPORTED_CHANNELS)}"
        )
    if isinstance(allowlisted_recipients, (str, bytes)) or not isinstance(
        allowlisted_recipients, Sequence
    ):
        raise ValueError("allowlisted_recipients must be a sequence of strings")

    allowlist: set[str] = set()
    for entry in allowlisted_recipients:
        if not isinstance(entry, str) or not entry.strip():
            raise ValueError("allowlisted_recipients entries must be non-empty strings")
        allowlist.add(entry)

    if sender is not None and not callable(sender):
        raise ValueError("sender must be callable or None")
    if account is not None and (not isinstance(account, str) or not account.strip()):
        raise ValueError("account must be a non-empty string when provided")

    policy.ensure_enabled(EXTENSION_ID, enabled, disabled_code=DISABLED_CODE)

    target_account = (
        account
        if account is not None
        else (approval.account if isinstance(approval, policy.ExtensionApproval) else "")
    )
    validated = policy.require_explicit_approval(
        approval,
        platform=channel,
        account=target_account,
        action="outbound_alert",
        as_of=as_of,
        disabled_code=DISABLED_CODE,
    )

    if not isinstance(recipient, str) or not recipient.strip() or recipient not in allowlist:
        raise ValueError("RECIPIENT_NOT_ALLOWLISTED")

    recipient_bundle = diagnostic_bundle.build_diagnostic_bundle(
        receipt_summaries=[{"summary": recipient}],
        strict=False,
    )
    recipient_redacted = recipient_bundle["receipts"][0]["summary"] or ""

    preview = build_alert_preview(channel=channel, summary=summary)
    payload = {
        "schema": PAYLOAD_SCHEMA,
        "channel": channel,
        "recipient": recipient,
        "summary": preview["summary"],
        "redaction_summary": copy.deepcopy(preview["redaction_summary"]),
    }

    if sender is not None:
        try:
            sender_result = sender(copy.deepcopy(payload))
        except Exception as exc:  # noqa: BLE001 - report exception type only
            return {
                "schema": PAYLOAD_SCHEMA,
                "extension_id": EXTENSION_ID,
                "channel": channel,
                "recipient_redacted": diagnostic_bundle.REDACTED_TOKEN,
                "summary": preview["summary"],
                "dispatched_to_sender": True,
                "sender_invoked": True,
                "outbound_sent": False,
                "status": "SENDER_FAILED",
                "sender_error_type": type(exc).__name__,
                "approver": validated.approver,
                "data_scope": validated.data_scope,
            }

        if isinstance(sender_result, dict) and sender_result.get("ok") is True:
            outbound_sent = True
            status = "SENT"
        elif isinstance(sender_result, dict) and sender_result.get("ok") is False:
            outbound_sent = False
            status = "SENDER_REPORTED_FAILURE"
        else:
            outbound_sent = False
            status = "SENDER_OUTCOME_UNKNOWN"
        return {
            "schema": PAYLOAD_SCHEMA,
            "extension_id": EXTENSION_ID,
            "channel": channel,
            "recipient_redacted": recipient_redacted,
            "summary": preview["summary"],
            "dispatched_to_sender": True,
            "sender_invoked": True,
            "sender_result": sender_result,
            "outbound_sent": outbound_sent,
            "status": status,
            "approver": validated.approver,
            "data_scope": validated.data_scope,
        }

    return {
        "schema": PAYLOAD_SCHEMA,
        "extension_id": EXTENSION_ID,
        "channel": channel,
        "recipient_redacted": recipient_redacted,
        "summary": preview["summary"],
        "dispatched_to_sender": False,
        "sender_invoked": False,
        "outbound_sent": False,
        "status": "NOT_RUN",
        "approver": validated.approver,
        "data_scope": validated.data_scope,
    }
