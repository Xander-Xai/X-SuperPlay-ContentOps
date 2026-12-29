"""Offline sliding-window growth monitor and default-OFF online scraper hook."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from contentops.extensions import policy

EXTENSION_ID = "online_scraper"
DISABLED_CODE = "ONLINE_SCRAPING_DISABLED_BY_DEFAULT"
WINDOW_SCHEMA = "contentops.growth-monitor-window/v1"


def _parse_ts(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if text[-1:] in ("Z", "z"):
        text = f"{text[:-1]}+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_valid_value(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def _require_identity(item: Mapping[str, Any], field_name: str) -> str:
    value = item.get(field_name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"INVALID_GROWTH_SAMPLE_IDENTITY: {field_name} must be a non-empty string")
    return value


def _values_equal(left: Any, right: Any) -> bool:
    if not _is_valid_value(left) or not _is_valid_value(right):
        return False
    return left == right


def evaluate_sliding_window(
    samples: Sequence[Mapping[str, Any]],
    *,
    window_size: int,
    alert_threshold: int | float,
) -> dict[str, Any]:
    """Evaluate isolated metric series over a trailing sliding window without mutation."""
    if isinstance(window_size, bool) or not isinstance(window_size, int) or window_size < 2:
        raise ValueError("window_size must be an integer >= 2")
    if not _is_valid_value(alert_threshold) or alert_threshold < 0:
        raise ValueError("alert_threshold must be a non-negative finite number")
    if isinstance(samples, (str, bytes)) or not isinstance(samples, Sequence):
        raise ValueError("samples must be a sequence of mappings")

    grouped: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    seen_by_ts: dict[tuple[str, str, str, str], dict[datetime, Any]] = {}
    ts_conflicts: set[tuple[str, str, str, str]] = set()

    for idx, item in enumerate(samples):
        if not isinstance(item, Mapping):
            raise ValueError(f"samples[{idx}] must be a mapping")
        platform = _require_identity(item, "platform")
        account = _require_identity(item, "account")
        content_id = _require_identity(item, "content_id")
        metric_definition = _require_identity(item, "metric_definition")
        observed_at = item.get("observed_at")
        value = item.get("value")
        parsed_dt = _parse_ts(observed_at)

        series_key = (platform, account, content_id, metric_definition)
        bucket = grouped.setdefault(series_key, [])
        seen = seen_by_ts.setdefault(series_key, {})

        if parsed_dt is not None:
            if parsed_dt in seen:
                if _values_equal(seen[parsed_dt], value):
                    continue
                ts_conflicts.add(series_key)
            else:
                seen[parsed_dt] = value

        bucket.append({"observed_at": observed_at, "parsed_ts": parsed_dt, "value": value})

    series_results: list[dict[str, Any]] = []
    all_blockers: list[str] = []

    for series_key in sorted(grouped):
        platform, account, content_id, metric_definition = series_key
        entries = grouped[series_key]
        blockers: list[str] = []

        parsed_ts: list[datetime] = []
        ts_anomaly = series_key in ts_conflicts
        if not ts_anomaly:
            for entry in entries:
                dt = entry["parsed_ts"]
                if dt is None:
                    ts_anomaly = True
                    break
                if parsed_ts and dt <= parsed_ts[-1]:
                    ts_anomaly = True
                    break
                parsed_ts.append(dt)

        if ts_anomaly:
            blockers.append("TIMESTAMP_ANOMALY")

        if len(entries) < window_size:
            blockers.append("INSUFFICIENT_SAMPLES")

        all_values = [e["value"] for e in entries]
        invalid_value = not all(_is_valid_value(v) for v in all_values)
        rollback = (
            not invalid_value
            and "TIMESTAMP_ANOMALY" not in blockers
            and any(all_values[i] < all_values[i - 1] for i in range(1, len(all_values)))
        )
        if invalid_value or rollback:
            blockers.append("COUNTER_ROLLBACK_ANOMALY")

        delta: int | float | None = None
        if not blockers:
            window_values = all_values[-window_size:]
            delta = window_values[-1] - window_values[0]

        if blockers:
            status = "PAUSED"
            for code in blockers:
                if code not in all_blockers:
                    all_blockers.append(code)
        elif delta is not None and delta >= alert_threshold:
            status = "ALERT"
        else:
            status = "NORMAL"

        series_results.append(
            {
                "platform": platform,
                "account": account,
                "content_id": content_id,
                "metric_definition": metric_definition,
                "sample_count": len(entries),
                "delta": delta,
                "status": status,
                "blockers": blockers,
            }
        )

    if not series_results:
        all_blockers.append("INSUFFICIENT_SAMPLES")
        overall_status = "PAUSED"
    elif all_blockers:
        overall_status = "PAUSED"
    elif any(entry["status"] == "ALERT" for entry in series_results):
        overall_status = "ALERT"
    else:
        overall_status = "NORMAL"

    return {
        "schema": WINDOW_SCHEMA,
        "status": overall_status,
        "window_size": window_size,
        "alert_threshold": alert_threshold,
        "blockers": all_blockers,
        "network_called": False,
        "series": series_results,
    }


def run_online_scrape(
    *,
    platform: str,
    account: str,
    target_url: str,
    enabled: bool = False,
    approval: policy.ExtensionApproval | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Default-OFF online scraping hook; never performs network requests offline."""
    policy.ensure_enabled(EXTENSION_ID, enabled, disabled_code=DISABLED_CODE)
    validated = policy.require_explicit_approval(
        approval,
        platform=platform,
        account=account,
        action="online_scraper",
        as_of=as_of,
        disabled_code=DISABLED_CODE,
    )
    if not isinstance(target_url, str) or not target_url.strip():
        raise ValueError("target_url must be a non-empty string")
    return {
        "schema": WINDOW_SCHEMA,
        "extension_id": EXTENSION_ID,
        "platform": platform,
        "account": account,
        "target_url": target_url,
        "status": "NOT_RUN",
        "network_called": False,
        "scrape_executed": False,
        "approver": validated.approver,
        "data_scope": validated.data_scope,
    }
