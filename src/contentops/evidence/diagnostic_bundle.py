"""Redacted diagnostic bundle with honest cost/latency observations (OSS-05, #523).

Pure, local-only, read-only helper that assembles an allowlisted diagnostic
snapshot from already-collected health, gate, receipt, and step-observation
summaries. Reuses the repository's canonical secret-detection patterns from
``scripts/check_receipt_secrets.py`` without duplicating them.

Guarantees:
- Zero network calls, zero outbound webhooks, zero file writes.
- Caller inputs are never mutated.
- Disallowed and unknown keys are dropped and counted in ``redaction_summary``.
- Secret patterns, URL credentials, and host-local paths inside allowlisted
  text fields are redacted in default mode (``strict=False``) or rejected with
  ``ValueError`` in ``strict=True``.
- Missing cost/latency values force provenance ``"unknown"`` (never
  ``"measured"`` and never ``0``); summary totals aggregate only ``measured``
  observations and remain ``None`` when none are measured.
"""

from __future__ import annotations

import math
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
_SCRIPTS_DIR = str(ROOT / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from check_receipt_secrets import (  # noqa: E402
    CREDENTIAL_KEYS,
    FINGERPRINT_KEYS,
    ID_KEYS,
    KEY_LIKE,
    URL_CREDENTIAL,
)

SCHEMA = "contentops.diagnostic-bundle/v1"
MODE = "local_dry_run"

REDACTED_TOKEN = "<REDACTED>"
PRIVATE_ROOT_TOKEN = "<PRIVATE_ROOT>"

HEALTH_ALLOWLIST = frozenset({"status", "checks_passed", "checks_failed", "notes"})
GATE_ALLOWLIST = frozenset({"status", "blockers", "warnings", "notes"})
RECEIPT_ALLOWLIST = frozenset(
    {
        "receipt_id",
        "platform",
        "account",
        "action",
        "status",
        "summary",
        "timestamp",
    }
)
OBSERVATION_ALLOWLIST = frozenset(
    {
        "step",
        "cost_usd",
        "cost_provenance",
        "latency_ms",
        "latency_provenance",
    }
)
ALLOWED_PROVENANCE = frozenset({"measured", "estimated", "unknown"})
DISALLOWED_KEYS = CREDENTIAL_KEYS | ID_KEYS | FINGERPRINT_KEYS

# Host-local path patterns. Lookbehinds avoid matching plain URL schemes or URL
# sub-paths such as "https://example.invalid/home/alice".
_FILE_URI_PATH = re.compile(
    r"(?i)(?<![A-Za-z0-9_+.\-])file://[^\s\"'`<>|,;]+"
)
_WIN_DRIVE_PATH = re.compile(
    r"(?<![A-Za-z0-9_+.\-])[A-Za-z]:(?:\\[^\s\"'`<>|,;]+|/(?!/)[^\s\"'`<>|,;]+)"
)
_UNC_PATH = re.compile(r"(?<![A-Za-z0-9_\\])\\{2,}[^\s\\]+\\+[^\s\"'`<>|,;]+")
_POSIX_HOST_PATH = re.compile(
    r"(?<![A-Za-z0-9_+.\-:/])/(?:Users|home|root|tmp|var|opt|etc|private/(?:var|tmp|Users)|mnt/[A-Za-z])/[^\s\"'`<>|,;]+"
)


def _sanitize_text(text: str, *, strict: bool, counters: dict[str, int]) -> str:
    """Redact or refuse secrets, URL credentials, and host-local paths."""
    # Check URL credentials before path regexes so URLs are never mangled.
    sanitized, url_hits = URL_CREDENTIAL.subn(REDACTED_TOKEN, text)
    if url_hits:
        if strict:
            raise ValueError("SECRET_DETECTED_IN_DIAGNOSTIC_BUNDLE")
        counters["secrets_redacted"] += url_hits

    sanitized, key_hits = KEY_LIKE.subn(REDACTED_TOKEN, sanitized)
    if key_hits:
        if strict:
            raise ValueError("SECRET_DETECTED_IN_DIAGNOSTIC_BUNDLE")
        counters["secrets_redacted"] += key_hits

    for pattern in (_FILE_URI_PATH, _WIN_DRIVE_PATH, _UNC_PATH, _POSIX_HOST_PATH):
        sanitized, path_hits = pattern.subn(PRIVATE_ROOT_TOKEN, sanitized)
        if path_hits:
            if strict:
                raise ValueError("HOST_PATH_DETECTED_IN_DIAGNOSTIC_BUNDLE")
            counters["paths_redacted"] += path_hits

    return sanitized


def _sanitize_str_field(
    value: Any,
    *,
    field_name: str,
    default: str | None,
    strict: bool,
    counters: dict[str, int],
) -> str | None:
    if value is None:
        return default
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string or None")
    return _sanitize_text(value, strict=strict, counters=counters)


def _sanitize_str_list(
    value: Any,
    *,
    field_name: str,
    strict: bool,
    counters: dict[str, int],
) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ValueError(f"{field_name} must be a sequence of strings or None")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str):
            counters["dropped_fields"] += 1
            continue
        result.append(_sanitize_text(item, strict=strict, counters=counters))
    return result


def _validate_non_negative_int(value: Any, *, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field_name} must be a non-negative integer")
    return value


def _validate_metric(value: Any, *, field_name: str, preserve_int: bool = False) -> int | float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a non-negative finite number or None")
    try:
        is_finite = math.isfinite(value)
    except OverflowError as exc:
        raise ValueError(f"{field_name} must be a non-negative finite number or None") from exc
    if not is_finite or value < 0:
        raise ValueError(f"{field_name} must be a non-negative finite number or None")
    if preserve_int and isinstance(value, int):
        return value
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{field_name} must be a non-negative finite number or None") from exc
    return 0.0 if result == 0.0 else result


def _normalize_provenance(raw: Any, value: int | float | None) -> str:
    if value is None:
        return "unknown"
    if isinstance(raw, str) and raw in ALLOWED_PROVENANCE:
        return raw
    return "unknown"


def _build_health(
    health_summary: Mapping[str, Any] | None,
    *,
    strict: bool,
    counters: dict[str, int],
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": "unknown",
        "checks_passed": 0,
        "checks_failed": 0,
        "notes": [],
    }
    if health_summary is None:
        return result
    if not isinstance(health_summary, Mapping):
        raise ValueError("health_summary must be a mapping or None")
    for key, val in health_summary.items():
        if key not in HEALTH_ALLOWLIST or key in DISALLOWED_KEYS:
            counters["dropped_fields"] += 1
            continue
        if key == "status":
            result["status"] = _sanitize_str_field(
                val, field_name="health.status", default="unknown", strict=strict, counters=counters
            )
        elif key in ("checks_passed", "checks_failed"):
            result[key] = _validate_non_negative_int(val, field_name=f"health.{key}")
        elif key == "notes":
            result["notes"] = _sanitize_str_list(
                val, field_name="health.notes", strict=strict, counters=counters
            )
    return result


def _build_gates(
    gate_summary: Mapping[str, Any] | None,
    *,
    strict: bool,
    counters: dict[str, int],
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": "unknown",
        "blockers": [],
        "warnings": [],
        "notes": [],
    }
    if gate_summary is None:
        return result
    if not isinstance(gate_summary, Mapping):
        raise ValueError("gate_summary must be a mapping or None")
    for key, val in gate_summary.items():
        if key not in GATE_ALLOWLIST or key in DISALLOWED_KEYS:
            counters["dropped_fields"] += 1
            continue
        if key == "status":
            result["status"] = _sanitize_str_field(
                val, field_name="gates.status", default="unknown", strict=strict, counters=counters
            )
        elif key in ("blockers", "warnings", "notes"):
            result[key] = _sanitize_str_list(
                val, field_name=f"gates.{key}", strict=strict, counters=counters
            )
    return result


def _build_receipts(
    receipt_summaries: Sequence[Mapping[str, Any]] | None,
    *,
    strict: bool,
    counters: dict[str, int],
) -> list[dict[str, Any]]:
    if receipt_summaries is None:
        return []
    if isinstance(receipt_summaries, (str, bytes)) or not isinstance(receipt_summaries, Sequence):
        raise ValueError("receipt_summaries must be a sequence of mappings or None")
    rows: list[dict[str, Any]] = []
    for idx, item in enumerate(receipt_summaries):
        if not isinstance(item, Mapping):
            raise ValueError(f"receipt_summaries[{idx}] must be a mapping")
        row: dict[str, Any] = {
            "receipt_id": None,
            "platform": None,
            "account": None,
            "action": None,
            "status": None,
            "summary": None,
            "timestamp": None,
        }
        for key, val in item.items():
            if key not in RECEIPT_ALLOWLIST or key in DISALLOWED_KEYS:
                counters["dropped_fields"] += 1
                continue
            row[key] = _sanitize_str_field(
                val,
                field_name=f"receipts[{idx}].{key}",
                default=None,
                strict=strict,
                counters=counters,
            )
        rows.append(row)
    return rows


def _build_observations(
    observations: Sequence[Mapping[str, Any]] | None,
    *,
    strict: bool,
    counters: dict[str, int],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if observations is None:
        obs_list: list[dict[str, Any]] = []
    else:
        if isinstance(observations, (str, bytes)) or not isinstance(observations, Sequence):
            raise ValueError("observations must be a sequence of mappings or None")
        obs_list = []
        for idx, item in enumerate(observations):
            if not isinstance(item, Mapping):
                raise ValueError(f"observations[{idx}] must be a mapping")
            for key in item.keys():
                if key not in OBSERVATION_ALLOWLIST or key in DISALLOWED_KEYS:
                    counters["dropped_fields"] += 1

            step = _sanitize_str_field(
                item.get("step"),
                field_name=f"observations[{idx}].step",
                default="unknown",
                strict=strict,
                counters=counters,
            )
            cost_usd = _validate_metric(
                item.get("cost_usd"),
                field_name=f"observations[{idx}].cost_usd",
                preserve_int=False,
            )
            cost_provenance = _normalize_provenance(item.get("cost_provenance"), cost_usd)

            latency_ms = _validate_metric(
                item.get("latency_ms"),
                field_name=f"observations[{idx}].latency_ms",
                preserve_int=True,
            )
            latency_provenance = _normalize_provenance(item.get("latency_provenance"), latency_ms)

            obs_list.append(
                {
                    "step": step,
                    "cost_usd": cost_usd,
                    "cost_provenance": cost_provenance,
                    "latency_ms": latency_ms,
                    "latency_provenance": latency_provenance,
                }
            )

    measured_costs: list[float] = []
    estimated_cost_steps = 0
    unknown_cost_steps = 0
    measured_latencies: list[int | float] = []
    estimated_latency_steps = 0
    unknown_latency_steps = 0

    for row in obs_list:
        c_prov = row["cost_provenance"]
        if c_prov == "measured" and row["cost_usd"] is not None:
            measured_costs.append(float(row["cost_usd"]))
        elif c_prov == "estimated" and row["cost_usd"] is not None:
            estimated_cost_steps += 1
        else:
            unknown_cost_steps += 1

        l_prov = row["latency_provenance"]
        if l_prov == "measured" and row["latency_ms"] is not None:
            measured_latencies.append(row["latency_ms"])
        elif l_prov == "estimated" and row["latency_ms"] is not None:
            estimated_latency_steps += 1
        else:
            unknown_latency_steps += 1

    measured_cost_usd: float | None = (
        round(sum(measured_costs), 6) if measured_costs else None
    )
    if not measured_latencies:
        measured_latency_ms: int | float | None = None
    elif all(isinstance(v, int) for v in measured_latencies):
        measured_latency_ms = sum(measured_latencies)
    else:
        measured_latency_ms = round(sum(float(v) for v in measured_latencies), 3)

    summary = {
        "total_steps": len(obs_list),
        "measured_cost_steps": len(measured_costs),
        "estimated_cost_steps": estimated_cost_steps,
        "unknown_cost_steps": unknown_cost_steps,
        "measured_cost_usd": measured_cost_usd,
        "measured_latency_steps": len(measured_latencies),
        "estimated_latency_steps": estimated_latency_steps,
        "unknown_latency_steps": unknown_latency_steps,
        "measured_latency_ms": measured_latency_ms,
    }
    return obs_list, summary


def build_diagnostic_bundle(
    *,
    health_summary: Mapping[str, Any] | None = None,
    gate_summary: Mapping[str, Any] | None = None,
    receipt_summaries: Sequence[Mapping[str, Any]] | None = None,
    observations: Sequence[Mapping[str, Any]] | None = None,
    strict: bool = False,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a redacted, read-only diagnostic bundle without mutating inputs."""
    counters = {
        "dropped_fields": 0,
        "secrets_redacted": 0,
        "paths_redacted": 0,
    }

    if generated_at is None or (isinstance(generated_at, str) and not generated_at.strip()):
        safe_generated_at = "unknown"
    elif isinstance(generated_at, str):
        safe_generated_at = _sanitize_text(generated_at, strict=strict, counters=counters)
    else:
        raise ValueError("generated_at must be a string or None")

    health = _build_health(health_summary, strict=strict, counters=counters)
    gates = _build_gates(gate_summary, strict=strict, counters=counters)
    receipts = _build_receipts(receipt_summaries, strict=strict, counters=counters)
    obs_rows, obs_summary = _build_observations(observations, strict=strict, counters=counters)

    findings_count = (
        counters["dropped_fields"]
        + counters["secrets_redacted"]
        + counters["paths_redacted"]
    )
    redaction_summary = {
        "dropped_fields": counters["dropped_fields"],
        "secrets_redacted": counters["secrets_redacted"],
        "paths_redacted": counters["paths_redacted"],
        "findings_count": findings_count,
    }

    return {
        "schema": SCHEMA,
        "mode": MODE,
        "read_only": True,
        "network_called": False,
        "outbound_sent": False,
        "webhook_enabled": False,
        "generated_at": safe_generated_at,
        "health": health,
        "gates": gates,
        "receipts": receipts,
        "observations": obs_rows,
        "observations_summary": obs_summary,
        "redaction_summary": redaction_summary,
    }


def format_bundle(bundle: Mapping[str, Any]) -> str:
    """Render a diagnostic bundle as concise, human-readable text."""
    health = bundle.get("health", {})
    gates = bundle.get("gates", {})
    receipts = bundle.get("receipts", [])
    observations = bundle.get("observations", [])
    obs_summary = bundle.get("observations_summary", {})
    redaction = bundle.get("redaction_summary", {})

    lines = [
        f"Diagnostic Bundle ({bundle.get('schema', 'unknown')})",
        f"mode: {bundle.get('mode', 'unknown')} | read_only: {bundle.get('read_only')} | "
        f"network_called: {bundle.get('network_called')} | outbound_sent: {bundle.get('outbound_sent')} | "
        f"webhook_enabled: {bundle.get('webhook_enabled')}",
        f"generated_at: {bundle.get('generated_at', 'unknown')}",
        "",
        f"health: status={health.get('status', 'unknown')} "
        f"(passed={health.get('checks_passed', 0)}, failed={health.get('checks_failed', 0)})",
    ]
    for note in health.get("notes", []):
        lines.append(f"  - {note}")

    lines.append(
        f"gates: status={gates.get('status', 'unknown')} "
        f"(blockers={len(gates.get('blockers', []))}, warnings={len(gates.get('warnings', []))})"
    )
    for blocker in gates.get("blockers", []):
        lines.append(f"  - blocker: {blocker}")
    for warning in gates.get("warnings", []):
        lines.append(f"  - warning: {warning}")
    for note in gates.get("notes", []):
        lines.append(f"  - {note}")

    lines.append(f"receipts: {len(receipts)}")
    for item in receipts:
        receipt_fields = [
            item.get(field) if item.get(field) is not None else "-"
            for field in ("receipt_id", "platform", "account", "action", "status", "summary")
        ]
        lines.append(f"  - {' | '.join(receipt_fields)}")

    lines.append(
        "observations: "
        f"total={obs_summary.get('total_steps', 0)} | "
        f"cost(measured={obs_summary.get('measured_cost_steps', 0)}, "
        f"estimated={obs_summary.get('estimated_cost_steps', 0)}, "
        f"unknown={obs_summary.get('unknown_cost_steps', 0)}, "
        f"measured_cost_usd={obs_summary.get('measured_cost_usd')}) | "
        f"latency(measured={obs_summary.get('measured_latency_steps', 0)}, "
        f"estimated={obs_summary.get('estimated_latency_steps', 0)}, "
        f"unknown={obs_summary.get('unknown_latency_steps', 0)}, "
        f"measured_latency_ms={obs_summary.get('measured_latency_ms')})"
    )
    for obs in observations:
        lines.append(
            f"  - {obs.get('step')}: "
            f"cost_usd={obs.get('cost_usd')} ({obs.get('cost_provenance', 'unknown')}), "
            f"latency_ms={obs.get('latency_ms')} ({obs.get('latency_provenance', 'unknown')})"
        )

    lines.append(
        "redaction_summary: "
        f"dropped_fields={redaction.get('dropped_fields', 0)}, "
        f"secrets_redacted={redaction.get('secrets_redacted', 0)}, "
        f"paths_redacted={redaction.get('paths_redacted', 0)}, "
        f"findings_count={redaction.get('findings_count', 0)}"
    )
    return "\n".join(lines)
