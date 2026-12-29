"""Browser bridge protocol defaulting to WeChatSync with gated MultiPost hook."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from contentops.extensions import policy

EXTENSION_ID = "multipost_bridge"
DISABLED_CODE = "MULTIPOST_BRIDGE_DISABLED_BY_DEFAULT"
MULTIPOST_SCHEMA = "contentops.extension-multipost-bridge/v1"

_EVIDENCE_FLAGS = (
    "standalone_oss_build_verified",
    "draft_only_verified",
    "account_identity_verified",
    "idempotency_verified",
)


@runtime_checkable
class BrowserBridgeAdapter(Protocol):
    """Minimal protocol for isolated draft-only browser bridge adapters."""

    bridge_id: str
    default_enabled: bool
    draft_only: bool

    def describe(self) -> dict[str, Any]:
        """Return a read-only descriptor of the bridge adapter."""


@dataclass(frozen=True)
class WeChatSyncBridgeDescriptor:
    """Default draft-only bridge descriptor referencing existing WeChatSync path."""

    bridge_id: str = "wechatsync"
    default_enabled: bool = True
    draft_only: bool = True
    license_boundary: str = "existing_repo_wechatsync_adapter_draft_only"

    def describe(self) -> dict[str, Any]:
        return {
            "bridge_id": self.bridge_id,
            "default_enabled": self.default_enabled,
            "draft_only": self.draft_only,
            "license_boundary": self.license_boundary,
        }


def default_bridge() -> WeChatSyncBridgeDescriptor:
    """Return the default WeChatSync draft-only bridge descriptor."""
    return WeChatSyncBridgeDescriptor()


def enable_multipost_bridge(
    *,
    platform: str,
    account: str,
    standalone_oss_build_verified: Any,
    draft_only_verified: Any,
    account_identity_verified: Any,
    idempotency_verified: Any,
    enabled: bool = False,
    approval: policy.ExtensionApproval | None = None,
    as_of: str | None = None,
    proprietary_store_agent: bool = False,
    has_pending_write: bool = False,
) -> dict[str, Any]:
    """Validate all MultiPost gate checks; remains NOT_RUN with no live bridge execution."""
    policy.ensure_enabled(EXTENSION_ID, enabled, disabled_code=DISABLED_CODE)
    validated = policy.require_explicit_approval(
        approval,
        platform=platform,
        account=account,
        action="multipost_bridge",
        as_of=as_of,
        disabled_code=DISABLED_CODE,
    )

    if not isinstance(proprietary_store_agent, bool):
        raise ValueError("proprietary_store_agent must be a boolean")
    if proprietary_store_agent is True:
        raise ValueError(
            "PROPRIETARY_AGENT_EXCLUDED: proprietary store agent builds are forbidden"
        )

    if not isinstance(has_pending_write, bool):
        raise ValueError("has_pending_write must be a boolean")
    if has_pending_write is True:
        raise ValueError(
            "PENDING_WRITE_FORBIDS_BRIDGE_SWITCH: reconcile pending writes before switching"
        )

    evidence = {
        "standalone_oss_build_verified": standalone_oss_build_verified,
        "draft_only_verified": draft_only_verified,
        "account_identity_verified": account_identity_verified,
        "idempotency_verified": idempotency_verified,
    }
    for flag in _EVIDENCE_FLAGS:
        val = evidence[flag]
        if not (isinstance(val, bool) and val is True):
            raise ValueError(f"MULTIPOST_EVIDENCE_NOT_VERIFIED: {flag} must be strictly True")

    return {
        "schema": MULTIPOST_SCHEMA,
        "extension_id": EXTENSION_ID,
        "bridge_id": "multipost",
        "platform": platform,
        "account": account,
        "draft_only": True,
        "live_bridge_executed": False,
        "status": "NOT_RUN",
        "evidence": {flag: True for flag in _EVIDENCE_FLAGS},
        "approver": validated.approver,
        "data_scope": validated.data_scope,
    }
