"""Read-only allowlisted MCP router and default-OFF local draft proposal hook."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

from contentops.evidence import diagnostic_bundle
from contentops.extensions import policy
from contentops.platforms import dual_draft_view, unified_matrix

EXTENSION_ID = "readonly_mcp_write"
DISABLED_CODE = "READONLY_MCP_WRITE_DISABLED_BY_DEFAULT"
DRAFT_PROPOSAL_SCHEMA = "contentops.extension-draft-proposal/v1"

ALLOWED_TOOLS: dict[str, frozenset[str]] = {
    "list_platform_matrix": frozenset(
        {
            "graphic_rows",
            "video_rows",
            "video_raw_specs",
            "graphic_excluded",
            "video_excluded",
            "registry_rows",
            "account",
            "grant_scope",
            "live_outcomes",
        }
    ),
    "list_dual_draft_view": frozenset(
        {
            "local_drafts",
            "attempt_records",
            "readbacks",
            "backfills",
            "cache_entries",
            "account",
            "as_of",
        }
    ),
    "build_redacted_diagnostics": frozenset(
        {
            "health_summary",
            "gate_summary",
            "receipt_summaries",
            "observations",
            "generated_at",
        }
    ),
}


def call_tool(tool_name: str, arguments: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an allowlisted read-only, no-network MCP tool."""
    if not isinstance(tool_name, str) or tool_name not in ALLOWED_TOOLS:
        raise ValueError(f"TOOL_NOT_ALLOWED_READONLY_MCP: {tool_name!r}")

    if arguments is None:
        raw_args: dict[str, Any] = {}
    elif isinstance(arguments, Mapping):
        raw_args = copy.deepcopy(dict(arguments))
    else:
        raise ValueError("MCP tool arguments must be a mapping or None")

    non_str_keys = [k for k in raw_args if not isinstance(k, str)]
    if non_str_keys:
        raise ValueError(f"MCP tool {tool_name!r} received non-string argument key(s)")

    allowed_keys = ALLOWED_TOOLS[tool_name]
    unexpected = sorted(k for k in raw_args if k not in allowed_keys)
    if unexpected:
        raise ValueError(f"MCP tool {tool_name!r} received disallowed argument(s): {unexpected}")

    if tool_name == "list_platform_matrix":
        result = unified_matrix.build_unified_matrix(**raw_args)
    elif tool_name == "list_dual_draft_view":
        result = dual_draft_view.build_dual_draft_view(**raw_args)
    elif tool_name == "build_redacted_diagnostics":
        result = diagnostic_bundle.build_diagnostic_bundle(**raw_args)
    else:  # pragma: no cover - guarded by ALLOWED_TOOLS check
        raise ValueError(f"TOOL_NOT_ALLOWED_READONLY_MCP: {tool_name!r}")

    output = copy.deepcopy(result)
    output["read_only"] = True
    output["network_called"] = False
    return output


def propose_local_draft(
    *,
    platform: str,
    account: str,
    title: str,
    body: str,
    enabled: bool = False,
    approval: policy.ExtensionApproval | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Create a non-approving local draft proposal when explicitly enabled and approved."""
    policy.ensure_enabled(EXTENSION_ID, enabled, disabled_code=DISABLED_CODE)
    validated = policy.require_explicit_approval(
        approval,
        platform=platform,
        account=account,
        action="draft",
        as_of=as_of,
        disabled_code=DISABLED_CODE,
    )

    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    if not isinstance(body, str) or not body.strip():
        raise ValueError("body must be a non-empty string")

    return {
        "schema": DRAFT_PROPOSAL_SCHEMA,
        "extension_id": EXTENSION_ID,
        "platform": platform,
        "account": account,
        "title": title,
        "body": body,
        "status": "proposal_only",
        "approved": False,
        "publish_authorized": False,
        "can_approve": False,
        "external_write_executed": False,
        "approver": validated.approver,
        "data_scope": validated.data_scope,
    }
