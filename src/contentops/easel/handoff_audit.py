"""Offline audit for Easel workbench handoff and AGPL exclusion (Issue #173).

This module performs pure, read-only policy checks against the pinned engine
identity loaded from ``runtime/easel-pins.json``. It performs zero network
calls, zero live renders, zero upstream modifications, zero file writes, and
never promotes ``skill_proof`` stages beyond ``NOT_RUN``.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from contentops.easel import pins

__all__ = [
    "ALLOWED_ACCOUNTS",
    "ALLOWED_ACTIONS",
    "SCHEMA",
    "SKILL_PROOF_STAGES",
    "audit_workbench_handoff",
    "format_audit",
    "validate_handoff_request",
]

SCHEMA = "contentops.easel-handoff-audit/v1"
ALLOWED_ACCOUNTS = frozenset({
    "x-superplay-1024",
    "x-superplay-future-intelligence",
})
ALLOWED_ACTIONS = frozenset({
    "plan_handoff",
    "verify_receipt",
    "prepare_brief",
})
SKILL_PROOF_STAGES = (
    "discovered",
    "loaded",
    "invoked",
    "artifact_verified",
    "qc_passed",
    "human_reviewed",
)

_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
_AGPL_TOKEN = "gzh-design"


def _default_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _skill_proof_not_run() -> dict[str, str]:
    return {stage: "NOT_RUN" for stage in SKILL_PROOF_STAGES}


def _normalize_text(value: str) -> str:
    return value.replace("\\", "/").strip().lower()


def _iter_strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _iter_strings(item)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            yield from _iter_strings(item)


def _matches_agpl(value: Any, excluded_paths: tuple[str, ...]) -> bool:
    if not isinstance(value, str):
        return False
    norm = _normalize_text(value)
    if not norm:
        return False
    if _AGPL_TOKEN in norm:
        return True
    stripped = norm.lstrip("./")
    for excl in excluded_paths:
        ne = _normalize_text(excl).rstrip("/")
        if not ne:
            continue
        if norm == ne or norm.startswith(ne + "/"):
            return True
        if stripped == ne or stripped.startswith(ne + "/"):
            return True
    return False


def _canonical_sha256(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _sample_sha(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _default_samples() -> list[dict[str, Any]]:
    return [
        {
            "request_id": "sample-ok-1024",
            "account": "x-superplay-1024",
            "target_account": "x-superplay-1024",
            "action": "plan_handoff",
            "skill_id": "storyboard-outline",
            "skill_path": "skills/builtin/storyboard-outline",
            "inputs": {
                "source_sha256": _sample_sha("synthetic-sample-source-1024"),
                "project_slug": "synthetic-handoff-1024",
            },
        },
        {
            "request_id": "sample-ok-fi",
            "account": "x-superplay-future-intelligence",
            "target_account": "x-superplay-future-intelligence",
            "action": "plan_handoff",
            "skill_id": "architecture-diagram-plan",
            "skill_path": "skills/builtin/architecture-diagram-plan",
            "inputs": {
                "source_sha256": _sample_sha("synthetic-sample-source-fi"),
                "project_slug": "synthetic-handoff-fi",
            },
        },
        {
            "request_id": "sample-neg-account-mismatch",
            "account": "x-superplay-1024",
            "target_account": "x-superplay-future-intelligence",
            "action": "plan_handoff",
            "skill_id": "storyboard-outline",
            "skill_path": "skills/builtin/storyboard-outline",
            "inputs": {
                "source_sha256": _sample_sha("synthetic-sample-mismatch"),
                "project_slug": "synthetic-handoff-mismatch",
            },
        },
        {
            "request_id": "sample-neg-agpl-gzh-design",
            "account": "x-superplay-1024",
            "target_account": "x-superplay-1024",
            "action": "plan_handoff",
            "skill_id": "storyboard-outline",
            "skill_path": "skills/builtin/gzh-design",
            "inputs": {
                "source_sha256": _sample_sha("synthetic-sample-agpl"),
                "project_slug": "synthetic-handoff-agpl",
            },
        },
        {
            "request_id": "sample-neg-action-publish",
            "account": "x-superplay-future-intelligence",
            "target_account": "x-superplay-future-intelligence",
            "action": "publish",
            "skill_id": "architecture-diagram-plan",
            "skill_path": "skills/builtin/architecture-diagram-plan",
            "inputs": {
                "source_sha256": _sample_sha("synthetic-sample-publish"),
                "project_slug": "synthetic-handoff-publish",
            },
        },
        {
            "request_id": "sample-neg-missing-source-sha",
            "account": "x-superplay-1024",
            "target_account": "x-superplay-1024",
            "action": "prepare_brief",
            "skill_id": "storyboard-outline",
            "skill_path": "skills/builtin/storyboard-outline",
            "inputs": {
                "project_slug": "synthetic-handoff-missing-sha",
            },
        },
    ]


def validate_handoff_request(
    request: dict[str, Any],
    *,
    allowed_accounts: Iterable[str] = ALLOWED_ACCOUNTS,
    allowed_actions: Iterable[str] = ALLOWED_ACTIONS,
    agpl_excluded_paths: Iterable[str] = (),
) -> dict[str, Any]:
    """Validate one workbench handoff request without mutating it."""
    if not isinstance(request, dict):
        return {
            "request_id": "",
            "account": "",
            "action": "",
            "allowed": False,
            "blockers": ["REQUIRED_INPUT_MISSING"],
            "request_sha256": "",
            "skill_proof": _skill_proof_not_run(),
        }

    raw_request_id = request.get("request_id")
    request_id = raw_request_id.strip() if isinstance(raw_request_id, str) else ""

    raw_account = request.get("account")
    account = raw_account.strip() if isinstance(raw_account, str) else ""

    has_target = "target_account" in request and request.get("target_account") is not None
    raw_target = request.get("target_account")
    target_account = raw_target.strip() if isinstance(raw_target, str) else None

    raw_action = request.get("action")
    action = raw_action.strip() if isinstance(raw_action, str) else ""

    skill_id = request.get("skill_id")
    skill_path = request.get("skill_path")
    inputs = request.get("inputs")

    blockers: list[str] = []

    allowed_account_set = set(allowed_accounts)
    account_ok = isinstance(raw_account, str) and bool(account) and account in allowed_account_set
    target_ok = (not has_target) or (isinstance(raw_target, str) and target_account == account)
    if not (account_ok and target_ok):
        blockers.append("ACCOUNT_MISMATCH_OR_UNALLOWED")

    excluded_tuple = tuple(p for p in agpl_excluded_paths if isinstance(p, str) and p.strip())
    agpl_hit = _matches_agpl(skill_path, excluded_tuple) or _matches_agpl(skill_id, excluded_tuple)
    if not agpl_hit and inputs is not None:
        agpl_hit = any(_matches_agpl(text, excluded_tuple) for text in _iter_strings(inputs))
    if agpl_hit:
        blockers.append("AGPL_COMPONENT_EXCLUDED")

    allowed_action_set = set(allowed_actions)
    if not (isinstance(raw_action, str) and bool(action) and action in allowed_action_set):
        blockers.append("ACTION_NOT_AUTHORIZED")

    source_sha = inputs.get("source_sha256") if isinstance(inputs, dict) else None
    missing_required = (
        not (isinstance(raw_request_id, str) and bool(request_id))
        or not isinstance(inputs, dict)
        or not (isinstance(source_sha, str) and bool(_HEX64.match(source_sha)))
    )
    if missing_required:
        blockers.append("REQUIRED_INPUT_MISSING")

    normalized_payload = {
        "request_id": request_id,
        "account": account,
        "target_account": target_account if has_target else None,
        "action": action,
        "skill_id": skill_id.strip() if isinstance(skill_id, str) else skill_id,
        "skill_path": skill_path.strip() if isinstance(skill_path, str) else skill_path,
        "inputs": inputs if isinstance(inputs, dict) else None,
    }
    try:
        request_sha256 = _canonical_sha256(normalized_payload)
    except (TypeError, ValueError):
        request_sha256 = ""
        if "REQUIRED_INPUT_MISSING" not in blockers:
            blockers.append("REQUIRED_INPUT_MISSING")

    return {
        "request_id": request_id,
        "account": account,
        "action": action,
        "allowed": not blockers,
        "blockers": blockers,
        "request_sha256": request_sha256,
        "skill_proof": _skill_proof_not_run(),
    }


def audit_workbench_handoff(
    *,
    repo_root: Path | None = None,
    samples: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the read-only workbench handoff & AGPL exclusion audit."""
    root = Path(repo_root) if repo_root is not None else _default_root()
    reg = pins.load(root)
    eng = reg.active

    agpl_excluded = sorted({
        path
        for engine in (eng, *reg.engines.values())
        for path in engine.agpl_vendored
        if isinstance(path, str) and path.strip()
    })

    pinned_engine = {
        "engine_id": eng.engine_id,
        "role": eng.role,
        "license": eng.license_spdx,
        "commit": eng.commit,
        "tree_sha256": eng.tree_sha256,
        "agpl_excluded": agpl_excluded,
    }

    records = _default_samples() if samples is None else samples
    results = [
        validate_handoff_request(
            sample,
            allowed_accounts=ALLOWED_ACCOUNTS,
            allowed_actions=ALLOWED_ACTIONS,
            agpl_excluded_paths=agpl_excluded,
        )
        for sample in records
    ]

    summary = {
        "total": len(results),
        "allowed": sum(1 for row in results if row["allowed"]),
        "refused": sum(1 for row in results if not row["allowed"]),
        "agpl_refused": sum(1 for row in results if "AGPL_COMPONENT_EXCLUDED" in row["blockers"]),
        "account_refused": sum(1 for row in results if "ACCOUNT_MISMATCH_OR_UNALLOWED" in row["blockers"]),
        "action_refused": sum(1 for row in results if "ACTION_NOT_AUTHORIZED" in row["blockers"]),
        "missing_input_refused": sum(1 for row in results if "REQUIRED_INPUT_MISSING" in row["blockers"]),
    }

    return {
        "schema": SCHEMA,
        "read_only": True,
        "network_called": False,
        "upstream_modified": False,
        "publish_authorized": False,
        "production_ready": False,
        "live_workbench_handoff": "NOT_RUN",
        "live_render": "NOT_RUN",
        "pinned_engine": pinned_engine,
        "results": results,
        "summary": summary,
    }


def format_audit(report: dict[str, Any]) -> str:
    """Format an audit report dictionary as concise human-readable text."""
    pe = report.get("pinned_engine", {})
    summary = report.get("summary", {})
    agpl_excluded = pe.get("agpl_excluded", [])
    excluded_text = ", ".join(agpl_excluded) if agpl_excluded else "(none)"

    lines = [
        f"Schema: {report.get('schema', '')}",
        f"Pinned engine: {pe.get('engine_id', '')} ({pe.get('license', '')})",
        f"AGPL excluded: {excluded_text}",
        f"Live workbench handoff: {report.get('live_workbench_handoff', 'NOT_RUN')}",
        f"Live render: {report.get('live_render', 'NOT_RUN')}",
        (
            "Summary: "
            f"total={summary.get('total', 0)} "
            f"allowed={summary.get('allowed', 0)} "
            f"refused={summary.get('refused', 0)} "
            f"agpl_refused={summary.get('agpl_refused', 0)} "
            f"account_refused={summary.get('account_refused', 0)} "
            f"action_refused={summary.get('action_refused', 0)} "
            f"missing_input_refused={summary.get('missing_input_refused', 0)}"
        ),
    ]
    for row in report.get("results", []):
        status = "ALLOW" if row.get("allowed") else "REFUSE"
        blockers = ",".join(row.get("blockers", [])) or "none"
        lines.append(
            f"- {row.get('request_id', '')} [{row.get('account', '')}] "
            f"{row.get('action', '')}: {status} (blockers={blockers})"
        )
    return "\n".join(lines)
