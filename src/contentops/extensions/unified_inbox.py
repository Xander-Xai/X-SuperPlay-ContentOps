"""Account-isolated unified inbox view, reply draft helper, and default-OFF auto-reply."""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from typing import Any

from contentops.extensions import policy

EXTENSION_ID = "auto_reply"
DISABLED_CODE = "AUTO_REPLY_DISABLED_BY_DEFAULT"
INBOX_SCHEMA = "contentops.extension-unified-inbox/v1"
REPLY_DRAFT_SCHEMA = "contentops.extension-reply-draft/v1"


def _is_x_platform(platform: Any) -> bool:
    if not isinstance(platform, str):
        return False
    normalized = platform.strip().lower()
    return normalized in {"x", "twitter", "x.com", "twitter.com"} or normalized.startswith(
        ("x_", "x-", "twitter_", "twitter-")
    )


def build_inbox_view(
    messages: Sequence[Mapping[str, Any]],
    *,
    account: str,
) -> dict[str, Any]:
    """Return a strictly account-isolated copy of inbox messages."""
    if not isinstance(account, str) or not account.strip():
        raise ValueError("account must be a non-empty string")
    if isinstance(messages, (str, bytes)) or not isinstance(messages, Sequence):
        raise ValueError("messages must be a sequence of mappings")

    filtered: list[dict[str, Any]] = []
    for idx, item in enumerate(messages):
        if not isinstance(item, Mapping):
            raise ValueError(f"messages[{idx}] must be a mapping")
        if item.get("account") == account:
            filtered.append(copy.deepcopy(dict(item)))

    return {
        "schema": INBOX_SCHEMA,
        "account": account,
        "read_only": True,
        "network_called": False,
        "messages": filtered,
        "message_count": len(filtered),
    }


def create_reply_draft(
    *,
    message_id: str,
    account: str,
    platform: str,
    text: str,
) -> dict[str, Any]:
    """Create a local unsent reply draft."""
    for name, value in (
        ("message_id", message_id),
        ("account", account),
        ("platform", platform),
        ("text", text),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")

    return {
        "schema": REPLY_DRAFT_SCHEMA,
        "message_id": message_id,
        "account": account,
        "platform": platform,
        "text": text,
        "status": "draft_only",
        "sent": False,
        "auto_reply_used": False,
    }


def send_auto_reply(
    *,
    platform: str,
    account: str,
    message_id: str,
    text: str,
    enabled: bool = False,
    frozen: bool = False,
    approval: policy.ExtensionApproval | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Default-OFF auto-reply hook; X stays unconditionally manual-only."""
    if _is_x_platform(platform):
        raise ValueError("X_MANUAL_ONLY_POLICY: X replies are strictly manual-only")
    if not isinstance(frozen, bool) or frozen is True:
        raise ValueError("AUTO_REPLY_FROZEN: auto-reply is frozen")

    policy.ensure_enabled(EXTENSION_ID, enabled, disabled_code=DISABLED_CODE)
    validated = policy.require_explicit_approval(
        approval,
        platform=platform,
        account=account,
        action="auto_reply",
        as_of=as_of,
        disabled_code=DISABLED_CODE,
    )
    for name, value in (("message_id", message_id), ("text", text)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")
    return {
        "schema": REPLY_DRAFT_SCHEMA,
        "extension_id": EXTENSION_ID,
        "platform": platform,
        "account": account,
        "message_id": message_id,
        "text": text,
        "status": "NOT_RUN",
        "sent": False,
        "auto_reply_executed": False,
        "approver": validated.approver,
        "data_scope": validated.data_scope,
    }


def freeze_auto_reply() -> dict[str, bool]:
    """Rollback helper marking auto-reply frozen with outbound sending blocked."""
    return {"frozen": True, "outbound_blocked": True}
