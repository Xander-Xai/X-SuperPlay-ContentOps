"""Record and validate human publication backfill and local metric windows."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from contentops.platforms import video_delivery, video_package

from .pack import DELIVERY_DIR, _load_or_pack, _stored_delivery
from .selection import DeliverySelectionError, _selection_record


def _publication_paths(project: Path, platform: str, content_id: str) -> tuple[Path, Path]:
    from contentops.publish import backfill
    from contentops.workflow.m5_transaction import _safe

    alias = "xiaohongshu" if platform == "xiaohongshu_video" else platform
    canonical = _safe(project, f"receipts/video-published-{platform}.json")
    directory = _safe(project, "receipts/publish_backfill", directory=True)
    previous = backfill._receipt_path(directory, alias, content_id)
    return canonical, _safe(project, previous.relative_to(project))


def _publication_receipt(canonical: Path, previous: Path) -> dict | None:
    from contentops.publish import backfill

    if canonical.is_file():
        record = _selection_record(canonical, "VIDEO_PUBLICATION_UNREADABLE")
        # Projects that recorded a bound backfill after an old unbound marker
        # still have valid publication evidence in their previous location.
        if record.get("schema") == backfill.SCHEMA or not previous.is_file():
            return record
    if previous.is_file():
        return _selection_record(previous, "VIDEO_PUBLICATION_UNREADABLE")
    return None


def _publication_status(project: Path, platform: str, summary: dict) -> dict:
    """Verify the human backfill against the exact current edition."""
    from contentops.publish import backfill
    from contentops.workflow.m5_transaction import _safe, VideoTransactionError
    alias = "xiaohongshu" if platform == "xiaohongshu_video" else platform
    content_id = summary.get("content_id") or project.name
    state = {"state": "NOT_RECORDED", "live_verified": False}
    try:
        canonical, previous = _publication_paths(project, platform, content_id)
        dispatch = _safe(project, f"{DELIVERY_DIR}/dispatch-plan.json")
        record = _publication_receipt(canonical, previous)
        if record is not None:
            if canonical.is_file() and not previous.is_file() and record.get("schema") != backfill.SCHEMA:
                return {**state, "state": "LEGACY_UNBOUND", "reason": "VIDEO_PUBLICATION_RECONCILE"}
            binding = record.get("video_binding")
            if (record.get("schema") != backfill.SCHEMA
                    or record.get("status") not in {backfill.STATUS_RECORDED, backfill.STATUS_VERIFIED}
                    or record.get("platform") != alias or record.get("content_id") != content_id
                    or not isinstance(binding, dict) or binding.get("platform_id") != platform
                    or binding.get("account_slug") != summary.get("account")
                    or binding.get("package_sha256") != summary.get("package_sha256")
                    or binding.get("review_sha256") != (summary.get("review_evidence") or {}).get("review_sha256")
                    or (record.get("published_version") or {}).get("artifact_sha256") != summary.get("video_sha256")
                    or record.get("package_receipt_ref") != "receipts/video-delivery.json"
                    or video_delivery.canonical_video_url(platform, record.get("post_url")) != record.get("post_url")):
                return {**state, "state": "UNBOUND_OR_STALE", "reason": "VIDEO_PUBLICATION_RECONCILE"}
            # A historical timestamp without its original UTC offset cannot
            # safely define an observation cohort. The generic legacy parser
            # otherwise silently assigns UTC to a naive local time.
            import platform_learning_loop as learning
            publication_time = learning._date(record.get("published_at"))
            confirmed_time = learning._date(record.get("confirmed_at"))
            checked = record.get("readback") or {}
            checked_time = learning._date(checked.get("checked_at")) if checked else None
            if (publication_time is None or confirmed_time is None or confirmed_time < publication_time
                    or (checked and (checked_time is None or checked_time < publication_time))):
                return {**state,"state":"UNBOUND_OR_STALE","reason":"VIDEO_PUBLICATION_TIMEZONE_RECONCILE"}
            # Reuse the same named-person / timestamp / URL validation, without writing.
            backfill._validate(record | {"artifact_sha256": summary["video_sha256"]},
                               now=datetime.now(timezone.utc))
            if checked.get("status") in {"FAILED", "UNAVAILABLE"}:
                return {**state, "state": "READBACK_UNCONFIRMED", "reason": "VIDEO_PUBLICATION_RECONCILE"}
            return {"state": "PUBLISHED_MANUAL_READBACK_RECORDED" if (
                        record["status"] == backfill.STATUS_VERIFIED and checked.get("status") == "VERIFIED")
                    else "PUBLISHED_OPERATOR_RECORDED",
                    "live_verified": False, "content_id": content_id, "account": summary["account"],
                    "platform": platform, "url": record["post_url"], "published_at": record["published_at"]}
        if dispatch.is_file():
            attempt = _selection_record(dispatch, "VIDEO_DISPATCH_UNREADABLE")
            if attempt.get("execute") is True and any(
                    row.get("platform_id") == platform and row.get("outcome") not in {"REFUSED", "PACKAGE_ONLY"}
                    for row in attempt.get("results") or [] if isinstance(row, dict)):
                return {**state, "state": "EXTERNAL_RESULT_UNKNOWN", "reason": "VIDEO_PUBLICATION_RECONCILE"}
    except (OSError, ValueError, TypeError, AttributeError, backfill.BackfillError,
            DeliverySelectionError, VideoTransactionError):
        return {**state, "state": "UNBOUND_OR_STALE", "reason": "VIDEO_PUBLICATION_RECONCILE"}
    return state


def _metric_windows(project: Path, publication: dict, metrics_dir: Path | None) -> dict:
    """Read the existing same-age local data only when explicitly selected."""
    unknown = {"state": "UNKNOWN", "windows": {window: "UNKNOWN" for window in ("T+24H", "T+72H", "T+7D")}}
    if not metrics_dir:
        # Legacy exports do not bind current package version or cohort.
        if (project / "receipts/metrics-review.json").is_file():
            unknown["reason"] = "LEGACY_METRICS_UNBOUND"
        return unknown
    import platform_learning_loop as learning
    try:
        directory = Path(metrics_dir)
        learning._local_guard(directory)
        index = learning._load(directory / "content-index.csv", learning.INDEX_COLUMNS)
        snapshots = learning._load(directory / "metric-snapshots.csv", learning.SNAPSHOT_COLUMNS)
        matches = [row for row in index if row["content_id"] == publication["content_id"]
                   and video_package.canonical_platform(row["platform"]) == publication["platform"]
                   and row["account_alias"] == publication["account"]
                   and row["content_format"] == "video"]
        if (len(matches) != 1 or matches[0]["publish_status"] not in learning.VALID_STATUS
                or matches[0]["post_url"] != publication["url"]
                or learning._date(matches[0]["published_at"]) != learning._date(publication["published_at"])):
            return {**unknown, "reason": "CURRENT_CONTENT_INDEX_REQUIRED"}
        record = matches[0]
        now = datetime.now(timezone.utc)
        published = learning._date(record["published_at"])
        if published is None:
            return unknown
        age = (now - published).total_seconds()/3600
        windows = {}
        names = (*learning.METRICS, "likes", "comments", "avg_watch_time", "completion_or_retention")
        for window, (low, high) in learning.WINDOW_HOURS.items():
            rows = [row for row in snapshots if row["content_id"] == publication["content_id"]
                    and video_package.canonical_platform(row["platform"]) == publication["platform"]
                    and row["account_alias"] == publication["account"]
                    and row["content_format"] == "video" and row["post_url"] == publication["url"]
                    and row["window"] == window]
            if rows:
                definitions = set()
                valid = True
                for row in rows:
                    observed = learning._date(row["observed_at"])
                    definition = row["metric_definition_version"]
                    if (observed is None or observed > now
                            or not low <= (observed-published).total_seconds()/3600 <= high
                            or learning._date(row["published_at"]) != published
                            or row["experiment_id"] != record["experiment_id"]
                            or row["data_access"] not in {"available", "partial"}
                            or row["metric_source"] not in {"native_manual", "native_export", "official_api", "api_public"}
                            or not definition or definition in definitions
                            or any(row.get(name) and learning._metric(row.get(name)) is None for name in names)
                            or not any(learning._metric(row.get(name)) is not None for name in names)):
                        valid = False
                        break
                    definitions.add(definition)
                windows[window] = "OBSERVED" if valid else "RECONCILE"
            else:
                windows[window] = "NOT_DUE" if age < low else "DUE_MISSING" if age > high else "DUE"
        return {"state": "RECONCILE" if "RECONCILE" in windows.values() else
                "OBSERVED" if any(v == "OBSERVED" for v in windows.values()) else "UNKNOWN",
                "windows": windows, "inference": "none"}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError):
        return {**unknown, "reason": "METRICS_INPUT_UNAVAILABLE"}


def record(project_dir: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Record a person's exact current native publication using existing backfill.

    Called under the same project lock as pack. It does not check the network,
    write a raw metrics snapshot, or turn an uploader exit code into a post.
    """
    from contentops.publish import backfill
    from contentops.workflow.m5_transaction import _atomic_json, _safe
    import platform_learning_loop as learning
    if (not args.confirm or not str(args.confirmed_by or "").strip()
            or not learning._date(args.published_at) or not args.artifact_sha256):
        raise DeliverySelectionError("VIDEO_PUBLICATION_CONFIRMATION_REQUIRED: named person, time, artifact digest and --confirm")
    if args.metrics:
        raise DeliverySelectionError("VIDEO_METRICS_SEPARATE: use the existing video_metric_intake or real export workflow")
    pid = args.platform
    url = video_delivery.canonical_video_url(pid, args.url)
    if url is None:
        raise DeliverySelectionError("VIDEO_WORK_URL_UNVERIFIED: a direct identifiable work URL is required")
    package_path = _safe(project_dir, f"{DELIVERY_DIR}/video-package.json")
    raw = _selection_record(package_path, "VIDEO_PACK_REQUIRED: create the reviewed local package first")
    query = argparse.Namespace(command="status", platforms="", variant=None, tid="",
                               diagnostic_video="", thumbnails=False, horizontal=False)
    current = _load_or_pack(project_dir, query)
    stored = _stored_delivery(project_dir, raw)
    if current != raw:
        raise DeliverySelectionError("VIDEO_PACK_REVIEW_CHANGED: pack the exact reviewed edition first")
    if (pid not in [r["platform_id"] for r in raw["platforms"] if r["state"] == video_package.STATE_READY]
            or raw.get("video_sha256") != args.artifact_sha256
            or raw.get("video_review") != "APPROVED_CURRENT_VIDEO"):
        raise DeliverySelectionError("VIDEO_PUBLICATION_SCOPE_MISMATCH: selected account/platform/edition differs")
    alias = "xiaohongshu" if pid == "xiaohongshu_video" else pid
    content_id = stored["content_id"]
    target, previous = _publication_paths(project_dir, pid, content_id)
    if target.is_file() or previous.is_file():
        prior = _publication_status(project_dir, pid, stored)
        if (prior["state"].startswith("PUBLISHED_") and prior["url"] == url
                and prior["published_at"] == backfill._now(learning._date(args.published_at))
                and (_publication_receipt(target, previous) or {}).get("confirmed_by") == args.confirmed_by.strip()):
            return {"accepted": True, "state": "ALREADY_RECORDED", "publication": prior,
                    "publish_authorized":False, "production_ready":False}
        raise DeliverySelectionError("VIDEO_PUBLICATION_RECONCILE: existing receipt retained; do not overwrite")
    payload = {"platform": alias, "content_id": content_id, "post_url": url,
               "published_at": args.published_at, "confirmed_by": args.confirmed_by,
               "artifact_sha256": args.artifact_sha256, "package_receipt_ref": "receipts/video-delivery.json",
               "video_binding": {"account_slug": stored["account"], "platform_id": pid,
                                 "package_sha256": stored["package_sha256"],
                                 "review_sha256": stored["review_evidence"]["review_sha256"]}}
    if args.account_handle:
        payload["account_handle"] = args.account_handle
    try:
        document = backfill._validate(payload, now=datetime.now(timezone.utc))
        backfill._check_against_package(document, project_dir)
    except backfill.BackfillError as exc:
        raise DeliverySelectionError("VIDEO_PUBLICATION_BACKFILL_REFUSED: " + exc.code) from None
    _atomic_json(target, document)
    return {"accepted": True, "state": "PUBLISHED_OPERATOR_RECORDED",
            "receipt": target.relative_to(project_dir).as_posix(),
            "live_verified": False, "publish_authorized":False, "production_ready":False}
