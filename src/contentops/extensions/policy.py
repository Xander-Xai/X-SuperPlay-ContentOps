"""Shared policy, descriptors, and strict approval gate for Phase 2 extensions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


class ExtensionDisabledError(RuntimeError):
    """Raised when a default-OFF extension is invoked without explicit approval."""


@dataclass(frozen=True)
class ExtensionApproval:
    """Explicit, scoped, time-bounded human approval for a single extension action."""

    approved: bool
    approver: str
    platform: str
    account: str
    action: str
    data_scope: str
    expires_at: str


@dataclass(frozen=True)
class ExtensionDescriptor:
    """Metadata describing a default-OFF Phase 2 extension boundary."""

    extension_id: str
    default_enabled: bool = False
    risk_summary: str = ""
    rollback_steps: tuple[str, ...] = ()
    license_boundary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "extension_id": self.extension_id,
            "default_enabled": self.default_enabled,
            "risk_summary": self.risk_summary,
            "rollback_steps": list(self.rollback_steps),
            "license_boundary": self.license_boundary,
        }


_EXTENSIONS: tuple[ExtensionDescriptor, ...] = (
    ExtensionDescriptor(
        extension_id="readonly_mcp_write",
        default_enabled=False,
        risk_summary=(
            "Draft-proposal write path could confuse drafting with approval or trigger "
            "unintended local state changes if misconfigured."
        ),
        rollback_steps=(
            "Disable readonly_mcp_write flag and discard unapproved local proposals.",
            "Keep MCP routing restricted to the 3 read-only allowlisted tools.",
        ),
        license_boundary="Internal stdlib-only interface; no third-party MCP server bundled.",
    ),
    ExtensionDescriptor(
        extension_id="auto_publish",
        default_enabled=False,
        risk_summary=(
            "Automated publication bypasses human last-mile review and risks publishing "
            "stale or unapproved content across accounts."
        ),
        rollback_steps=(
            "Call pause_and_cancel_pending() to cancel all pending slots.",
            "Preserve recorded slots for audit and revert to remind_human_only scheduling.",
        ),
        license_boundary="Internal stdlib-only interface; no external scheduler code imported.",
    ),
    ExtensionDescriptor(
        extension_id="multipost_bridge",
        default_enabled=False,
        risk_summary=(
            "Switching browser bridges mid-write can cause duplicate drafts, account "
            "mix-ups, or unverified third-party agent execution."
        ),
        rollback_steps=(
            "Disable multipost_bridge and reconcile any pending write attempts.",
            "Revert to default WeChatSync draft-only bridge descriptor.",
        ),
        license_boundary=(
            "Protocol boundary only; proprietary store agents and external MultiPost "
            "code are strictly excluded."
        ),
    ),
    ExtensionDescriptor(
        extension_id="online_scraper",
        default_enabled=False,
        risk_summary=(
            "Online scraping introduces platform ToS risk, rate-limit bans, and "
            "unverified external data ingestion."
        ),
        rollback_steps=(
            "Disable online_scraper and revoke approval tokens.",
            "Fall back to offline evaluate_sliding_window() over manually supplied samples.",
        ),
        license_boundary="Internal stdlib-only interface; no scraper runtime or crawler code bundled.",
    ),
    ExtensionDescriptor(
        extension_id="auto_reply",
        default_enabled=False,
        risk_summary=(
            "Automated replies risk cross-account leaks, brand damage, and violate "
            "X MANUAL_ONLY editorial policy."
        ),
        rollback_steps=(
            "Call freeze_auto_reply() to block all outbound reply paths immediately.",
            "Keep X permanently manual-only and restrict replies to create_reply_draft().",
        ),
        license_boundary="Internal stdlib-only interface; no automated social API client included.",
    ),
    ExtensionDescriptor(
        extension_id="proxy_fingerprint",
        default_enabled=False,
        risk_summary=(
            "Proxy or browser fingerprint overrides can trigger account locks, "
            "identity mismatches, or platform compliance violations."
        ),
        rollback_steps=(
            "Call rollback_to_standard_profile() to restore standard_isolated mode.",
            "Re-run verify_profile_binding() before any manual session.",
        ),
        license_boundary="Internal stdlib-only hook; no proxy or anti-detect tooling bundled.",
    ),
    ExtensionDescriptor(
        extension_id="outbound_alerts",
        default_enabled=False,
        risk_summary=(
            "Outbound notifications can leak secrets, tokens, or host-local paths "
            "if sent unredacted or to unapproved recipients."
        ),
        rollback_steps=(
            "Disable outbound_alerts and clear recipient allowlists.",
            "Use build_alert_preview() in local_dry_run mode with diagnostic redaction.",
        ),
        license_boundary=(
            "Internal stdlib-only interface reusing local diagnostic_bundle redaction; "
            "no webhook SDK bundled."
        ),
    ),
)


def list_extensions() -> tuple[ExtensionDescriptor, ...]:
    """Return immutable descriptors for all 7 Phase 2 default-OFF extensions."""
    return _EXTENSIONS


def _parse_iso_timestamp(value: Any, *, field_name: str, prefix: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ExtensionDisabledError(f"{prefix}{field_name} must be a non-empty ISO-8601 timestamp")
    text = value.strip()
    if text[-1:] in ("Z", "z"):
        text = f"{text[:-1]}+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ExtensionDisabledError(
            f"{prefix}{field_name} is not a valid ISO-8601 timestamp: {value!r}"
        ) from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ExtensionDisabledError(
            f"{prefix}{field_name} must include an explicit timezone offset: {value!r}"
        )
    return dt.astimezone(timezone.utc)


def _require_nonempty_str(value: Any, *, field_name: str, prefix: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ExtensionDisabledError(f"{prefix}{field_name} must be a non-empty string")
    return value


def ensure_enabled(extension_id: str, enabled: Any, *, disabled_code: str) -> None:
    """Require strict boolean ``enabled is True`` or raise ExtensionDisabledError."""
    if not (isinstance(enabled, bool) and enabled is True):
        raise ExtensionDisabledError(
            f"{disabled_code}: extension {extension_id!r} is disabled by default"
        )


def require_explicit_approval(
    approval: Any,
    *,
    platform: str,
    account: str,
    action: str,
    as_of: str | None = None,
    disabled_code: str | None = None,
) -> ExtensionApproval:
    """Strictly validate an explicit human ExtensionApproval for the exact scope."""
    prefix = f"{disabled_code}: " if disabled_code else ""

    if not isinstance(approval, ExtensionApproval):
        raise ExtensionDisabledError(f"{prefix}explicit ExtensionApproval is required")

    if not (isinstance(approval.approved, bool) and approval.approved is True):
        raise ExtensionDisabledError(f"{prefix}approval.approved must be strictly True")

    _require_nonempty_str(approval.approver, field_name="approval.approver", prefix=prefix)
    _require_nonempty_str(approval.data_scope, field_name="approval.data_scope", prefix=prefix)
    _require_nonempty_str(approval.platform, field_name="approval.platform", prefix=prefix)
    _require_nonempty_str(approval.account, field_name="approval.account", prefix=prefix)
    _require_nonempty_str(approval.action, field_name="approval.action", prefix=prefix)

    if approval.platform != platform:
        raise ExtensionDisabledError(
            f"{prefix}approval.platform {approval.platform!r} does not match {platform!r}"
        )
    if approval.account != account:
        raise ExtensionDisabledError(
            f"{prefix}approval.account {approval.account!r} does not match {account!r}"
        )
    if approval.action != action:
        raise ExtensionDisabledError(
            f"{prefix}approval.action {approval.action!r} does not match {action!r}"
        )

    expires_dt = _parse_iso_timestamp(
        approval.expires_at, field_name="approval.expires_at", prefix=prefix
    )
    if as_of is None:
        as_of_dt = datetime.now(timezone.utc)
    else:
        as_of_dt = _parse_iso_timestamp(as_of, field_name="as_of", prefix=prefix)

    if expires_dt <= as_of_dt:
        raise ExtensionDisabledError(
            f"{prefix}approval expired at {approval.expires_at!r} (as_of={as_of_dt.isoformat()})"
        )

    return approval
