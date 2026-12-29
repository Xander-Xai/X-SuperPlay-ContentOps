"""Account profile identity guard and default-OFF proxy/fingerprint hook."""

from __future__ import annotations

from typing import Any

from contentops.extensions import policy

EXTENSION_ID = "proxy_fingerprint"
DISABLED_CODE = "PROXY_FINGERPRINT_DISABLED_BY_DEFAULT"
BINDING_SCHEMA = "contentops.account-profile-binding/v1"


def verify_profile_binding(
    *,
    expected_account: str,
    observed_account: str,
    platform: str,
) -> dict[str, Any]:
    """Verify the observed browser/profile account matches the expected account."""
    for name, value in (
        ("expected_account", expected_account),
        ("observed_account", observed_account),
        ("platform", platform),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")

    matched = expected_account.strip() == observed_account.strip()
    blockers = [] if matched else ["ACCOUNT_IDENTITY_MISMATCH"]

    return {
        "schema": BINDING_SCHEMA,
        "platform": platform,
        "expected_account": expected_account,
        "observed_account": observed_account,
        "allowed": matched,
        "blockers": blockers,
    }


def enable_proxy_fingerprint(
    *,
    account: str,
    platform: str,
    enabled: bool = False,
    approval: policy.ExtensionApproval | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Default-OFF proxy/fingerprint hook; makes no profile or network changes."""
    policy.ensure_enabled(EXTENSION_ID, enabled, disabled_code=DISABLED_CODE)
    validated = policy.require_explicit_approval(
        approval,
        platform=platform,
        account=account,
        action="proxy_fingerprint",
        as_of=as_of,
        disabled_code=DISABLED_CODE,
    )
    return {
        "schema": BINDING_SCHEMA,
        "extension_id": EXTENSION_ID,
        "platform": platform,
        "account": account,
        "status": "NOT_RUN",
        "proxy_enabled": False,
        "fingerprint_enabled": False,
        "approver": validated.approver,
        "data_scope": validated.data_scope,
    }


def rollback_to_standard_profile() -> dict[str, Any]:
    """Rollback helper restoring a standard isolated profile with overrides disabled."""
    return {
        "proxy_enabled": False,
        "fingerprint_enabled": False,
        "profile_mode": "standard_isolated",
    }
