"""Human-reminder staggered scheduler and default-OFF auto-publish hook."""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any

from contentops.extensions import policy

EXTENSION_ID = "auto_publish"
DISABLED_CODE = "AUTO_PUBLISH_DISABLED_BY_DEFAULT"
PLAN_SCHEMA = "contentops.staggered-reminder-plan/v1"


def _parse_release_time(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("first_release_at must be a non-empty ISO-8601 timestamp")
    text = value.strip()
    if text[-1:] in ("Z", "z"):
        text = f"{text[:-1]}+00:00"
    return datetime.fromisoformat(text)


def plan_staggered_reminders(
    *,
    first_release_at: str,
    interval_minutes: int,
    targets: Sequence[str],
    planned_content_version: str,
    current_content_version: str,
) -> dict[str, Any]:
    """Build a human-reminder-only staggered schedule without mutating inputs."""
    start_dt = _parse_release_time(first_release_at)
    if isinstance(interval_minutes, bool) or not isinstance(interval_minutes, int) or interval_minutes < 0:
        raise ValueError("interval_minutes must be a non-negative integer")
    if isinstance(targets, (str, bytes)) or not isinstance(targets, Sequence):
        raise ValueError("targets must be a sequence of platform names")

    target_list: list[str] = []
    for target in targets:
        if not isinstance(target, str) or not target.strip():
            raise ValueError("each target must be a non-empty string")
        target_list.append(target)

    if not isinstance(planned_content_version, str) or not planned_content_version.strip():
        raise ValueError("planned_content_version must be a non-empty string")
    if not isinstance(current_content_version, str) or not current_content_version.strip():
        raise ValueError("current_content_version must be a non-empty string")

    stale = planned_content_version != current_content_version
    blockers = ["STALE_COPY_REQUIRES_REAPPROVAL"] if stale else []

    slots = [
        {
            "slot_index": idx,
            "target": target,
            "scheduled_at": (start_dt + timedelta(minutes=interval_minutes * idx)).isoformat(),
            "action": "remind_human_only",
            "status": "pending",
            "auto_publish_executed": False,
        }
        for idx, target in enumerate(target_list)
    ]

    return {
        "schema": PLAN_SCHEMA,
        "planned_content_version": planned_content_version,
        "current_content_version": current_content_version,
        "interval_minutes": interval_minutes,
        "stale": stale,
        "blockers": blockers,
        "paused": False,
        "auto_publish_executed": False,
        "slots": slots,
    }


def execute_auto_publish(
    plan: Mapping[str, Any],
    *,
    enabled: bool = False,
    approval: policy.ExtensionApproval | None = None,
    platform: str = "",
    account: str = "",
    as_of: str | None = None,
) -> dict[str, Any]:
    """Default-OFF auto-publish hook; refuses execution unless explicitly approved."""
    policy.ensure_enabled(EXTENSION_ID, enabled, disabled_code=DISABLED_CODE)
    validated = policy.require_explicit_approval(
        approval,
        platform=platform,
        account=account,
        action="auto_publish",
        as_of=as_of,
        disabled_code=DISABLED_CODE,
    )
    if not isinstance(plan, Mapping):
        raise ValueError("plan must be a mapping")

    planned_version = plan.get("planned_content_version")
    current_version = plan.get("current_content_version")
    if (
        plan.get("stale") is not False
        or not isinstance(planned_version, str)
        or not planned_version.strip()
        or not isinstance(current_version, str)
        or not current_version.strip()
        or planned_version != current_version
    ):
        raise ValueError(
            "STALE_COPY_REQUIRES_REAPPROVAL: cannot execute stale or version-mismatched plan"
        )
    if plan.get("paused") is not False or bool(plan.get("blockers")):
        raise ValueError("PLAN_PAUSED_OR_BLOCKED: cannot execute paused or blocked plan")

    slots = plan.get("slots")
    has_pending_slot = (
        isinstance(slots, Sequence)
        and not isinstance(slots, (str, bytes))
        and any(
            isinstance(slot, Mapping)
            and slot.get("status") == "pending"
            and slot.get("target") == platform
            for slot in slots
        )
    )
    if not has_pending_slot:
        raise ValueError(f"NO_PENDING_SLOT_FOR_PLATFORM: no pending slot for {platform!r}")

    return {
        "schema": PLAN_SCHEMA,
        "extension_id": EXTENSION_ID,
        "status": "NOT_RUN",
        "auto_publish_executed": False,
        "live_execution": False,
        "approver": validated.approver,
        "data_scope": validated.data_scope,
    }


def pause_and_cancel_pending(plan: Mapping[str, Any]) -> dict[str, Any]:
    """Return a paused copy with pending slots cancelled and recorded slots preserved."""
    updated = copy.deepcopy(dict(plan))
    updated["paused"] = True
    slots = updated.get("slots")
    if isinstance(slots, list):
        for slot in slots:
            if isinstance(slot, dict) and slot.get("status") == "pending":
                slot["status"] = "cancelled"
    return updated
