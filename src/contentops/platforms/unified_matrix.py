"""Unified read-only platform capability, limit, risk and evidence matrix.

Combines the platform registry, graphic specs and video specs into one offline
view without mutating inputs or upgrading registry claims. No network, no
credential access and no writes.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from contentops.platforms import graphic_specs, video_specs

SCHEMA = "contentops.unified-platform-matrix/v1"
DEFAULT_ROOT = Path(__file__).resolve().parents[3]

SOURCE_PATHS = {
    "registry": "config/registry/platforms.json",
    "graphic_yaml": "config/platforms/graphic-platforms.yaml",
    "video_yaml": "config/platforms/video-platforms.yaml",
    "graphic_specs": "src/contentops/platforms/graphic_specs.py",
    "video_specs": "src/contentops/platforms/video_specs.py",
}


def _read_yaml(path: Path) -> dict[str, Any]:
    import yaml  # noqa: PLC0415

    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _read_json(path: Path) -> dict[str, Any]:
    import json  # noqa: PLC0415

    return json.loads(path.read_text(encoding="utf-8"))


def _nonempty_str(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value
    return None


def _limit_value(source: dict[str, Any], key: str) -> Any:
    value = source.get(key)
    return "unknown" if value is None else value


def _basis(source: dict[str, Any], key: str) -> str:
    return _nonempty_str(source.get(key)) or "unknown"


def _summarize(rows: list[dict[str, Any]], excluded: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "total": len(rows),
        "graphic": sum(1 for r in rows if r.get("track") == "GRAPHIC_TEXT"),
        "video": sum(1 for r in rows if r.get("track") == "VIDEO"),
        "excluded": len(excluded),
        "unregistered": sum(1 for r in rows if not r.get("registry_row_present")),
        "immediate_publish_risk": sum(
            1 for r in rows if "IMMEDIATE_PUBLISH_RISK" in (r.get("blocker_codes") or [])
        ),
        "draft_blocked": sum(1 for r in rows if r.get("draft_grant_blocked")),
    }


def _append_unique(items: list[str], code: str) -> None:
    if code not in items:
        items.append(code)


def _load_live_graphic(repo_root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    yaml_data = _read_yaml(repo_root / "config/platforms/graphic-platforms.yaml")
    yaml_by_id = {r["platform_id"]: r for r in yaml_data.get("platforms", [])}
    rows: list[dict[str, Any]] = []
    for cap in graphic_specs.capability_matrix():
        yaml_row = yaml_by_id.get(cap["platform_id"], {})
        # YAML first, capability_matrix second so channels stay string ids while
        # basis/allowed_accounts/pipeline fields come from the YAML spec.
        rows.append({**copy.deepcopy(yaml_row), **copy.deepcopy(cap)})
    return rows, copy.deepcopy(yaml_data.get("excluded") or [])


def _load_live_video_specs(repo_root: Path) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], list[dict[str, Any]]]:
    yaml_data = _read_yaml(repo_root / "config/platforms/video-platforms.yaml")
    raw_specs = {
        r["platform_id"]: copy.deepcopy(r)
        for r in yaml_data.get("platforms", [])
        if isinstance(r, dict) and r.get("platform_id")
    }
    return video_specs.capability_matrix(), raw_specs, copy.deepcopy(yaml_data.get("excluded") or [])


def _load_live_registry(repo_root: Path) -> dict[str, dict[str, Any]]:
    registry_json = _read_json(repo_root / "config/registry/platforms.json")
    return {
        r["platform_id"]: copy.deepcopy(r)
        for r in registry_json.get("platforms", [])
        if isinstance(r, dict) and r.get("platform_id")
    }


def _graphic_limits(source: dict[str, Any]) -> dict[str, Any]:
    return {
        "title_max_hard": _limit_value(source, "title_max_hard"),
        "title_max_hard_basis": _basis(source, "title_max_hard_basis"),
        "title_max_soft": _limit_value(source, "title_max_soft"),
        "title_max_soft_basis": _basis(source, "title_max_soft_basis"),
        "body_max_hard": _limit_value(source, "body_max_hard"),
        "body_max_hard_basis": _basis(source, "body_max_hard_basis"),
        "body_max_soft": _limit_value(source, "body_max_soft"),
        "body_max_soft_basis": _basis(source, "body_max_soft_basis"),
    }


def _video_limits(raw_spec: dict[str, Any]) -> dict[str, Any]:
    return {
        "max_duration_s": _limit_value(raw_spec, "max_duration_s"),
        "max_duration_basis": _basis(raw_spec, "max_duration_basis"),
        "max_file_mb": _limit_value(raw_spec, "max_file_mb"),
        "max_file_mb_basis": _basis(raw_spec, "max_file_mb_basis"),
        "title_max_hard": _limit_value(raw_spec, "title_max_hard"),
        "title_max_hard_basis": _basis(raw_spec, "title_max_hard_basis"),
        "desc_max_hard": _limit_value(raw_spec, "desc_max_hard"),
        "desc_max_hard_basis": _basis(raw_spec, "desc_max_hard_basis"),
        "tags_max": _limit_value(raw_spec, "tags_max"),
        "tags_basis": _basis(raw_spec, "tags_basis"),
    }


def _apply_common(
    row: dict[str, Any],
    *,
    pid: str,
    registry_rows: dict[str, dict[str, Any]],
    source: dict[str, Any],
    account: str | None,
    live_outcomes: dict[str, str] | None,
) -> None:
    blockers = row["blocker_codes"]
    reg = registry_rows.get(pid)
    registry_accounts = (
        list(reg.get("accounts"))
        if reg is not None and isinstance(reg.get("accounts"), list)
        else []
    )
    row["registry_accounts"] = registry_accounts
    src_accounts = source.get("allowed_accounts") or row.get("allowed_accounts") or []
    if not isinstance(src_accounts, list):
        src_accounts = []

    if row["track"] == "GRAPHIC_TEXT":
        source_refs = [
            "graphic_specs.py::capability_matrix",
            "config/platforms/graphic-platforms.yaml",
        ]
    else:
        source_refs = [
            "video_specs.py::capability_matrix",
            "config/platforms/video-platforms.yaml",
        ]
    if reg is None:
        row["registry_row_present"] = False
        row["registry_status"] = "UNREGISTERED"
        row["registry_publish_mode"] = "UNREGISTERED"
        row["registry_draft_support"] = "UNREGISTERED"
        _append_unique(blockers, "UNREGISTERED_PLATFORM")
    else:
        source_refs.append("config/registry/platforms.json")
        row["registry_row_present"] = True
        row["registry_status"] = reg.get("status") or "unknown"
        row["registry_publish_mode"] = reg.get("publish_mode") or "unknown"
        row["registry_draft_support"] = reg.get("draft_support") or "unknown"
        if row["registry_status"] == "PLANNED":
            _append_unique(blockers, "ACCOUNT_NOT_PUBLIC")
    row["source_refs"] = source_refs

    row["requires"] = (
        copy.deepcopy(source["requires"])
        if isinstance(source.get("requires"), list)
        else []
    )

    provenance = source.get("rules_provenance")
    if not isinstance(provenance, dict):
        provenance = {}
    row["verified_at"] = _nonempty_str(provenance.get("verified_at")) or "unknown"
    row["review_due_at"] = _nonempty_str(provenance.get("review_due_at")) or "unknown"
    row["rate_limit"] = _nonempty_str(source.get("rate_limit")) or "unknown"

    if isinstance(account, str) and account.strip():
        allowed: set[str] = set()
        allowed.update(str(a) for a in src_accounts if str(a).strip())
        allowed.update(str(a) for a in registry_accounts if str(a).strip())
        if allowed and account not in allowed:
            _append_unique(blockers, "ACCOUNT_MISMATCH")
            row["max_allowed_action"] = "blocked"
        if registry_accounts and account not in registry_accounts:
            _append_unique(blockers, "REGISTRY_ACCOUNT_NOT_BOUND")
        if not src_accounts and not registry_accounts:
            _append_unique(blockers, "ACCOUNT_ALLOWLIST_UNDECLARED")

    outcomes = live_outcomes or {}
    outcome_state = outcomes.get(row["row_id"]) or outcomes.get(pid) or "NOT_RUN"
    row["evidence_state"] = "NOT_RUN"
    row["fallback_action"] = row.get("fallback_action") or "manual_review_and_reconcile_before_retry"
    if outcome_state in ("NOT_RUN", "unknown"):
        row["outcome_state"] = outcome_state
    else:
        row["outcome_state"] = "unverified_claim_ignored"
        _append_unique(blockers, "UNVERIFIED_OUTCOME_CLAIM")
        row["auto_retry_allowed"] = False
    if outcome_state == "unknown":
        _append_unique(blockers, "OUTCOME_UNKNOWN_MANUAL_RECONCILE")
        row["auto_retry_allowed"] = False
        row["fallback_action"] = "manual_reconcile_remote_state_no_auto_retry"


def build_unified_matrix(
    *,
    repo_root: Path | None = None,
    graphic_rows: list[dict[str, Any]] | None = None,
    video_rows: list[dict[str, Any]] | None = None,
    video_raw_specs: dict[str, dict[str, Any]] | None = None,
    graphic_excluded: list[dict[str, Any]] | None = None,
    video_excluded: list[dict[str, Any]] | None = None,
    registry_rows: dict[str, dict[str, Any]] | None = None,
    account: str | None = None,
    grant_scope: str | None = None,
    live_outcomes: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build the read-only unified platform matrix from repo files or fixtures."""
    root = Path(repo_root) if repo_root is not None else DEFAULT_ROOT
    rows_injected = any(p is not None for p in (graphic_rows, video_rows, registry_rows))

    live_g_ex: list[dict[str, Any]] = []
    live_v_ex: list[dict[str, Any]] = []

    if graphic_rows is None:
        graphic_rows, live_g_ex = _load_live_graphic(root)
    if video_rows is None or video_raw_specs is None:
        live_video_rows, live_video_raw, live_v_ex = _load_live_video_specs(root)
        if video_rows is None:
            video_rows = live_video_rows
        if video_raw_specs is None:
            video_raw_specs = live_video_raw

    if graphic_excluded is None:
        graphic_excluded = [] if rows_injected else live_g_ex
    if video_excluded is None:
        video_excluded = [] if rows_injected else live_v_ex
    if registry_rows is None:
        registry_rows = {} if rows_injected else _load_live_registry(root)

    rows: list[dict[str, Any]] = []

    for raw in graphic_rows:
        source = copy.deepcopy(raw)
        pid = str(source.get("platform_id") or "")
        allowed_accounts = list(source.get("allowed_accounts") or [])
        base = {
            "platform_id": pid,
            "track": "GRAPHIC_TEXT",
            "allowed_accounts": allowed_accounts,
            "channels": list(source.get("channels") or []),
            "limits": _graphic_limits(source),
            "blocker_codes": [],
            "draft_grant_blocked": False,
            "auto_retry_allowed": False,
            "evidence_state": "NOT_RUN",
            "fallback_action": "manual_review_and_reconcile_before_retry",
        }
        reg_row = registry_rows.get(pid) or {}
        if pid == "x":
            variants = [
                (
                    "x_short_post",
                    "X_SHORT_POST",
                    ["manual_package"],
                    "manual_only",
                    "LOW",
                    "manual_package",
                    False,
                    "manual_package_only_discard_local_bundle",
                    _graphic_limits(source),
                ),
                (
                    "x_article",
                    "X_ARTICLE",
                    list(source.get("channels") or []),
                    "draft_only",
                    "MEDIUM",
                    "draft_only",
                    True,
                    "stop_or_delete_draft_manually_no_auto_publish",
                    _graphic_limits({}),
                ),
            ]
            for (
                row_id, kind, channels, semantics, risk, action,
                supports_draft, rollback_note, limits,
            ) in variants:
                row = {
                    **copy.deepcopy(base),
                    "row_id": row_id,
                    "content_kind": kind,
                    "channels": channels,
                    "limits": limits,
                    "publish_semantics": semantics,
                    "risk_level": risk,
                    "max_allowed_action": action,
                    "supports_draft": supports_draft,
                    "rollback_note": rollback_note,
                }
                _apply_common(
                    row, pid=pid, registry_rows=registry_rows, source=source,
                    account=account, live_outcomes=live_outcomes,
                )
                rows.append(row)
        else:
            kind = (
                reg_row.get("pipeline")
                or source.get("pipeline")
                or source.get("content_kind")
                or "GRAPHIC_TEXT"
            )
            row = {
                **base,
                "row_id": pid,
                "content_kind": kind,
                "publish_semantics": "draft_only",
                "risk_level": "MEDIUM",
                "max_allowed_action": "draft_only",
                "supports_draft": True,
                "rollback_note": "stop_or_delete_draft_manually_no_auto_publish",
            }
            if pid == "wechat_article":
                _append_unique(row["blocker_codes"], "M1_AUTHORIZATION_REQUIRED")
                _append_unique(row["blocker_codes"], "M1_READBACK_REQUIRED")
                row["fallback_action"] = (
                    "require_m1_authorization_and_draft_readback_no_mass_send"
                )
            _apply_common(
                row, pid=pid, registry_rows=registry_rows, source=source,
                account=account, live_outcomes=live_outcomes,
            )
            rows.append(row)

    for raw in video_rows:
        source = copy.deepcopy(raw)
        pid = str(source.get("platform_id") or "")
        raw_spec = copy.deepcopy((video_raw_specs or {}).get(pid) or {})
        prov = source.get("rules_provenance") or raw_spec.get("rules_provenance") or {}
        rate_limit = source.get("rate_limit") or raw_spec.get("rate_limit")
        semantics = raw_spec.get("publish_semantics") or "unknown"

        row = {
            "row_id": pid,
            "platform_id": pid,
            "track": "VIDEO",
            "content_kind": "VIDEO",
            "allowed_accounts": list(
                source.get("allowed_accounts") or raw_spec.get("allowed_accounts") or []
            ),
            "channels": [source["uploader"]] if isinstance(source.get("uploader"), str) else [],
            "limits": _video_limits(raw_spec),
            "publish_semantics": semantics,
            "risk_level": "MEDIUM" if semantics == "immediate_or_draft" else ("HIGH" if semantics == "immediate" else "MEDIUM"),
            "max_allowed_action": "local_package_only",
            "supports_draft": bool(raw_spec.get("supports_draft")),
            "rollback_note": (
                "disable_external_uploader_verify_remote_draft_manually"
                if semantics == "immediate_or_draft"
                else "disable_external_uploader_keep_local_package_only"
            ),
            "draft_grant_blocked": False,
            "auto_retry_allowed": False,
            "evidence_state": "NOT_RUN",
            "blocker_codes": [],
            "fallback_action": "local_package_handoff_manual_upload",
        }
        if semantics == "immediate":
            row["risk_level"] = "HIGH"
            row["draft_grant_blocked"] = True
            _append_unique(row["blocker_codes"], "IMMEDIATE_PUBLISH_RISK")
            if grant_scope == "draft_only":
                _append_unique(row["blocker_codes"], "DRAFT_GRANT_FORBIDS_IMMEDIATE_PUBLISH")
        elif semantics == "immediate_or_draft":
            row["risk_level"] = "MEDIUM"
            reg = registry_rows.get(pid) or {}
            verified_draft = (
                reg.get("publish_mode") == "DRAFT_ONLY"
                and reg.get("draft_support") == "WEIGHT_PLATFORM_DRAFT"
            )
            if not verified_draft:
                row["draft_grant_blocked"] = True
                _append_unique(row["blocker_codes"], "PLATFORM_DRAFT_NOT_VERIFIED")

        prov_source = {
            "rules_provenance": prov,
            "rate_limit": rate_limit,
            "allowed_accounts": row["allowed_accounts"],
        }
        _apply_common(
            row, pid=pid, registry_rows=registry_rows, source=prov_source,
            account=account, live_outcomes=live_outcomes,
        )
        rows.append(row)

    excluded: list[dict[str, Any]] = []
    for track, items in (("GRAPHIC_TEXT", graphic_excluded), ("VIDEO", video_excluded)):
        for item in items:
            entry = copy.deepcopy(item)
            pid = entry.get("platform_id") or entry.get("row_id")
            entry["platform_id"] = pid
            entry["track"] = entry.get("track") or track
            entry["reason"] = entry.get("reason") or "excluded_by_source_spec"
            excluded.append(entry)

    summary = _summarize(rows, excluded)

    return {
        "schema": SCHEMA,
        "read_only": True,
        "network_called": False,
        "registry_modified": False,
        "sources": dict(SOURCE_PATHS),
        "summary": summary,
        "rows": rows,
        "excluded": excluded,
    }


def format_table(matrix: dict[str, Any]) -> str:
    """Render a compact human-readable table plus excluded section."""
    headers = [
        "row_id", "track", "registry_status", "risk_level", "publish_semantics",
        "evidence_state", "max_allowed_action", "rollback_note", "blocker_codes",
    ]
    lines: list[str] = []
    summary = matrix.get("summary") or {}
    lines.append(
        f"unified platform matrix (read_only={matrix.get('read_only')}, "
        f"total={summary.get('total', len(matrix.get('rows') or []))})"
    )
    lines.append("  ".join(f"{h:<24}" for h in headers))
    lines.append("  ".join("-" * 24 for _ in headers))
    for row in matrix.get("rows") or []:
        cells = [
            str(row.get("row_id", "")),
            str(row.get("track", "")),
            str(row.get("registry_status", "")),
            str(row.get("risk_level", "")),
            str(row.get("publish_semantics", "")),
            str(row.get("evidence_state", "")),
            str(row.get("max_allowed_action", "")),
            str(row.get("rollback_note", "")),
            ",".join(str(c) for c in (row.get("blocker_codes") or [])),
        ]
        lines.append("  ".join(f"{c:<24}" for c in cells))

    lines.append("")
    lines.append("excluded:")
    for item in matrix.get("excluded") or []:
        lines.append(f"  - {item.get('platform_id')}: {item.get('reason')}")
    return "\n".join(lines)
