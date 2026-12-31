#!/usr/bin/env python3
"""Offline post-publish 48h feedback loop: import -> ANALYSIS -> LEARNING_FEEDBACK.

No network, login, OAuth, scraping, paid calls or publication. The operator
transcribes numbers from the platform creator centre (manual export or reading a
screenshot). That is an **operator attestation**, not platform proof of account
ownership, organic delivery or publication. Every output records
``data_origin: LOCAL_USER_SUPPLIED_UNVERIFIED`` and keeps production and
publication unauthorized.

The analysis is descriptive only: videos are compared with other 48h records
from the same platform/account and the same duration band. There is no absolute
numeric cutoff and no automatic decision; the feedback template is a fill-in
form that a named human reviewer signs.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

import editorial_ops as ops
import platform_learning_loop as learning

MAX_BYTES = 2_000_000
INPUT_SCHEMA = "contentops.video-feedback-48h-input/v1"
RECORD_SCHEMA = "contentops.video-feedback-48h-record/v1"
IMPORT_SCHEMA = "contentops.video-feedback-48h-import/v1"
ANALYSIS_SCHEMA = "contentops.video-feedback-48h-analysis/v1"
TEMPLATE_SCHEMA = "contentops.learning-feedback-48h/v1"
WINDOW = "T+48H"
METRIC_DEFINITION = "creator_center_48h_v1"
METRIC_SOURCE = "native_manual"
PLATFORMS = ("douyin", "bilibili")
SOURCE_KINDS = frozenset({
    "creator_center_manual_export",
    "creator_center_screenshot_transcription",
    "creator_center_manual_reading",
    "operator_manual_transcription",
})
# Comparable-sample floor, aligned with platform_learning_loop's >=5 rule.
MIN_BAND_SAMPLE = 5
MAX_KEYWORDS = 50
MAX_KEYWORD_CHARS = 40
MAX_NOTE_CHARS = 500
# Duration bands in seconds. Lower bound is exclusive, upper bound inclusive;
# gt_300s has no upper bound. Bands are one documented constant so the same
# length bucket is used by analysis and by the feedback template.
DURATION_BANDS = (
    ("le_30s", 0, 30),
    ("31_60s", 30, 60),
    ("61_120s", 60, 120),
    ("121_300s", 120, 300),
    ("gt_300s", 300, None),
)
CANONICAL_HOSTS = {"douyin": "www.douyin.com", "bilibili": "www.bilibili.com"}
CANONICAL_BASE = {
    "douyin": "https://www.douyin.com/video/",
    "bilibili": "https://www.bilibili.com/video/",
}
VIDEO_PATH = {
    "douyin": re.compile(r"^/video/([0-9]{1,24})$"),
    "bilibili": re.compile(r"^/video/(BV[0-9A-Za-z]{10})$"),
}
RECORD_REQUIRED = (
    "schema", "snapshot_id", "platform", "account", "content_id", "post_url",
    "published_at", "observed_at", "window", "metric_definition_version",
    "duration_s", "retention_3s_pct", "completion_rate_pct", "avg_play_s",
    "comment_keywords", "source", "organic", "input_sha256", "imported_at",
)


def _fmt(value):
    """CSV-safe deterministic number text for ints/floats."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _real(value, label):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(label + " must be a finite number")
    return value


def _bounded_pct(value, label):
    number = _real(value, label)
    if not 0 <= number <= 100:
        raise ValueError(label + " must be within 0..100")
    return number


def _nonneg_int(value, label):
    if type(value) is not int or value < 0:
        raise ValueError(label + " must be a non-negative integer")
    return value


def _round(value):
    return round(float(value), 4)


def duration_band(duration):
    """Map a positive duration in seconds to exactly one documented band."""
    value = _real(duration, "duration_s")
    if value <= 0:
        raise ValueError("duration_s must be > 0")
    for name, low, high in DURATION_BANDS:
        if high is None:
            if value > low:
                return name
        elif low < value <= high:
            return name
    raise ValueError("duration_s outside defined bands")


def parse_post_url(platform, value):
    """Accept only the platform's canonical HTTPS video URL.

    Canonical rule (no credentials, query, fragment, port or extra path):
      douyin   https://www.douyin.com/video/<digits, 1..24>
      bilibili https://www.bilibili.com/video/BV<10 alphanumerics>
    """
    if platform not in PLATFORMS:
        raise ValueError("unsupported platform")
    if not isinstance(value, str) or not value:
        raise ValueError("post_url must be a canonical platform video URL")
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        raise ValueError("post_url must be a canonical platform video URL")
    if (parts.scheme != "https" or parts.netloc != CANONICAL_HOSTS[platform]
            or parts.username or parts.password or port is not None
            or parts.query or parts.fragment):
        raise ValueError("post_url must be a canonical platform video URL")
    match = VIDEO_PATH[platform].fullmatch(parts.path)
    if not match:
        raise ValueError("post_url must be a canonical platform video URL")
    video_id = match.group(1)
    canonical = CANONICAL_BASE[platform] + video_id
    if value != canonical:
        raise ValueError("post_url must be a canonical platform video URL")
    return canonical, video_id


def _check_account(account, platform):
    """Account slug must be registered and allow the platform in its DNA."""
    try:
        ops.slug(account)
        ops.account_allows(account, platform)
    except OSError:
        raise ValueError("account profile is not registered or does not allow this platform")


def parse_time(value, label):
    if not isinstance(value, str):
        raise ValueError(label + " must be a timezone-aware ISO timestamp")
    stamp = learning._date(value)
    if stamp is None:
        raise ValueError(label + " must be a timezone-aware ISO timestamp")
    return stamp


def normalize_keywords(raw):
    """Trim, truncate to 40 chars, dedupe in order and cap at 50 entries."""
    if not isinstance(raw, list):
        raise ValueError("comment_keywords must be a list of strings")
    seen = set()
    result = []
    for item in raw:
        if not isinstance(item, str):
            raise ValueError("comment_keywords must be strings")
        text = item.strip()
        if not text:
            raise ValueError("comment_keywords must be non-empty strings")
        text = text[:MAX_KEYWORD_CHARS]
        if text in seen:
            continue
        seen.add(text)
        result.append(text)
        if len(result) >= MAX_KEYWORDS:
            break
    return result


def parse_input(raw):
    """Validate one operator-transcribed 48h JSON input document."""
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("empty or oversized input")
    try:
        document = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("invalid JSON input")
    if not isinstance(document, dict):
        raise ValueError("invalid input document")
    if document.get("schema") != INPUT_SCHEMA:
        raise ValueError("input schema must be " + INPUT_SCHEMA)
    platform = document.get("platform")
    if platform not in PLATFORMS:
        raise ValueError("unsupported platform")
    account = document.get("account")
    if not isinstance(account, str):
        raise ValueError("account slug required")
    ops.slug(account)
    content_id = document.get("content_id")
    if not isinstance(content_id, str):
        raise ValueError("content_id slug required")
    ops.slug(content_id)
    canonical, video_id = parse_post_url(platform, document.get("post_url"))
    # Organic traffic must be explicitly attested; missing/false/truthy non-bool
    # values are refused rather than treated as organic.
    if document.get("organic") is not True:
        raise ValueError("organic must be literally true (operator attestation); "
                         "paid, mixed or unknown traffic is refused")
    source = document.get("source")
    if not isinstance(source, str) or source not in SOURCE_KINDS:
        raise ValueError("source must name an offline transcription kind")
    note = document.get("note", "")
    if not isinstance(note, str) or len(note) > MAX_NOTE_CHARS:
        raise ValueError("note must be a string of at most 500 characters")
    published = parse_time(document.get("published_at"), "published_at")
    observed = parse_time(document.get("observed_at"), "observed_at")
    low, high = learning.WINDOW_HOURS[WINDOW]
    age = (observed - published).total_seconds() / 3600
    if not low <= age <= high:
        raise ValueError("observed_at must fall in the T+48H window "
                         "(36-60h after published_at)")
    duration = _real(document.get("duration_s"), "duration_s")
    if duration <= 0:
        raise ValueError("duration_s must be > 0")
    band = duration_band(duration)
    metrics_raw = document.get("metrics")
    if not isinstance(metrics_raw, dict):
        raise ValueError("metrics object required")
    allowed = {"retention_3s_pct", "completion_rate_pct", "avg_play_s",
               "plays", "likes", "comments"}
    unexpected = set(metrics_raw) - allowed
    if unexpected:
        raise ValueError("unexpected metric field: " + sorted(unexpected)[0])
    for key in ("retention_3s_pct", "completion_rate_pct", "avg_play_s"):
        if key not in metrics_raw:
            raise ValueError("metrics require " + key)
    metrics = {
        "retention_3s_pct": _bounded_pct(metrics_raw["retention_3s_pct"], "retention_3s_pct"),
        "completion_rate_pct": _bounded_pct(metrics_raw["completion_rate_pct"], "completion_rate_pct"),
        "avg_play_s": _real(metrics_raw["avg_play_s"], "avg_play_s"),
    }
    if not 0 <= metrics["avg_play_s"] <= duration:
        raise ValueError("avg_play_s must be within 0..duration_s")
    for key in ("plays", "likes", "comments"):
        if key in metrics_raw:
            metrics[key] = _nonneg_int(metrics_raw[key], key)
    keywords = normalize_keywords(document.get("comment_keywords"))
    return {
        "platform": platform,
        "account": account,
        "content_id": content_id,
        "canonical_url": canonical,
        "video_id": video_id,
        "duration_s": duration,
        "duration_band": band,
        "published_at": published,
        "observed_at": observed,
        "metrics": metrics,
        "comment_keywords": keywords,
        "source": source,
        "note": note.strip(),
    }


def _record_line(record):
    return json.dumps(record, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _load_records(path):
    if not path.is_file():
        return []
    if path.stat().st_size > 25_000_000:
        raise ValueError("48h feedback record file too large")
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            text = line.strip()
            if not text:
                continue
            try:
                item = json.loads(text)
            except json.JSONDecodeError:
                raise ValueError("malformed 48h feedback record at line " + str(line_no))
            if not isinstance(item, dict) or item.get("schema") != RECORD_SCHEMA:
                raise ValueError("malformed 48h feedback record at line " + str(line_no))
            records.append(item)
    return records


def _validated_record(record):
    if not isinstance(record, dict):
        raise ValueError("malformed 48h feedback record")
    for key in RECORD_REQUIRED:
        if key not in record:
            raise ValueError("48h feedback record missing field: " + key)
    if record.get("platform") not in PLATFORMS:
        raise ValueError("48h feedback record has unsupported platform")
    if record.get("window") != WINDOW or record.get("metric_definition_version") != METRIC_DEFINITION:
        raise ValueError("48h feedback record has unexpected window or definition")
    if record.get("organic") is not True:
        raise ValueError("48h feedback record is missing organic attestation")
    if record.get("source") not in SOURCE_KINDS:
        raise ValueError("48h feedback record has unsupported source")
    duration = _real(record["duration_s"], "duration_s")
    if duration <= 0:
        raise ValueError("duration_s must be > 0")
    duration_band(duration)
    for key in ("retention_3s_pct", "completion_rate_pct"):
        _bounded_pct(record[key], key)
    avg_play = _real(record["avg_play_s"], "avg_play_s")
    if not 0 <= avg_play <= duration:
        raise ValueError("avg_play_s must be within 0..duration_s")
    for key in ("plays", "likes", "comments"):
        if key in record:
            _nonneg_int(record[key], key)
    if not isinstance(record["comment_keywords"], list) or any(
            not isinstance(word, str) for word in record["comment_keywords"]):
        raise ValueError("comment_keywords must be a list of strings")
    return record


def _comparable_record(record):
    return {key: value for key, value in record.items() if key != "imported_at"}


def _source_digest(directory):
    digest = hashlib.sha256()
    for path in (directory / "feedback-48h" / "records.jsonl",
                 directory / "metric-snapshots.csv"):
        try:
            digest.update(path.read_bytes())
        except OSError:
            digest.update(b"")
    return digest.hexdigest()


def _write_text(path, text):
    if path.is_symlink():
        raise ValueError("unsafe output path")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    if tmp.is_symlink():
        raise ValueError("unsafe output path")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _json_text(payload):
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def import_feedback(directory, raw):
    """Import one operator-attested 48h transcription into local storage.

    Writes one ``metric-snapshots.csv`` row (T+48H, native_manual) and one
    canonical record line to ``feedback-48h/records.jsonl``. Identical replay is
    a no-op (REPLAYED); a different value for the same identity is refused for
    manual reconciliation rather than overwritten.
    """
    parsed = parse_input(raw)
    platform, account, content_id = parsed["platform"], parsed["account"], parsed["content_id"]
    _check_account(account, platform)
    directory = ops.local_dir(directory)
    index = ops.safe_file(directory, "content-index.csv")
    snapshots = ops.safe_file(directory, "metric-snapshots.csv")
    records = learning._load(index, learning.INDEX_COLUMNS)
    matches = [row for row in records if row["content_id"] == content_id
               and row["platform"] == platform
               and row["account_alias"] == account
               and row["content_format"] == "video"]
    if len(matches) != 1 or matches[0]["publish_status"] not in learning.VALID_STATUS:
        raise ValueError("unique existing published index entry required")
    item = matches[0]
    if item["post_url"].rstrip("/") != parsed["canonical_url"]:
        raise ValueError("publication URL differs from canonical platform video URL")
    published = parse_time(item["published_at"], "index published_at")
    if published != parsed["published_at"]:
        raise ValueError("published_at differs from publication index")

    metrics = parsed["metrics"]
    source_hash = hashlib.sha256(raw).hexdigest()
    identity = hashlib.sha256(json.dumps(
        [platform, account, content_id, parsed["canonical_url"], WINDOW, METRIC_DEFINITION],
        separators=(",", ":")).encode()).hexdigest()[:24]
    snapshot_id = "video48-" + identity
    row = {key: "" for key in learning.SNAPSHOT_COLUMNS}
    row.update(
        metric_snapshot_id=snapshot_id,
        content_id=content_id,
        experiment_id=item["experiment_id"],
        platform=platform,
        observed_at=parsed["observed_at"].isoformat(),
        published_at=parsed["published_at"].isoformat(),
        post_url=item["post_url"],
        account_alias=account,
        content_format="video",
        window=WINDOW,
        metric_source=METRIC_SOURCE,
        metric_definition_version=METRIC_DEFINITION,
        data_access="available",
        missing_reason="",
        organic_paid="organic",
        timezone=str(parsed["observed_at"].tzinfo),
        denominator_available="yes" if "plays" in metrics else "no",
        views_or_reads=_fmt(metrics["plays"]) if "plays" in metrics else "",
        avg_watch_time=_fmt(metrics["avg_play_s"]),
        completion_or_retention=_fmt(metrics["completion_rate_pct"]),
        likes=_fmt(metrics["likes"]) if "likes" in metrics else "",
        comments=_fmt(metrics["comments"]) if "comments" in metrics else "",
        notes=("operator-attested offline transcription; organic=organic; "
               f"source={parsed['source']}; sha256:{source_hash}"),
    )
    record = {
        "schema": RECORD_SCHEMA,
        "snapshot_id": snapshot_id,
        "platform": platform,
        "account": account,
        "content_id": content_id,
        "post_url": item["post_url"],
        "published_at": parsed["published_at"].isoformat(),
        "observed_at": parsed["observed_at"].isoformat(),
        "window": WINDOW,
        "metric_definition_version": METRIC_DEFINITION,
        "duration_s": parsed["duration_s"],
        "retention_3s_pct": metrics["retention_3s_pct"],
        "completion_rate_pct": metrics["completion_rate_pct"],
        "avg_play_s": metrics["avg_play_s"],
        "comment_keywords": parsed["comment_keywords"],
        "source": parsed["source"],
        "organic": True,
        "input_sha256": source_hash,
        "imported_at": datetime.now(timezone.utc).isoformat(),
    }
    for key in ("plays", "likes", "comments"):
        if key in metrics:
            record[key] = metrics[key]
    if parsed["note"]:
        record["note"] = parsed["note"]

    # Share the existing snapshot CSV writer lock so both intakes serialize.
    lock = ops.safe_file(directory, "video-metric-intake.lock")
    with lock.open("x", encoding="utf-8") as handle:
        handle.write("single local writer; do not edit metrics concurrently\n")
    try:
        old_snapshots = snapshots.read_bytes()
        index_bytes = index.read_bytes()
        if learning._load(index, learning.INDEX_COLUMNS) != records:
            raise ValueError("publication index changed")
        with snapshots.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != list(learning.SNAPSHOT_COLUMNS):
                raise ValueError("snapshot columns must exactly match existing schema")
            existing = list(reader)
        if any(None in x or any(v is None for v in x.values()) for x in existing):
            raise ValueError("malformed snapshot CSV")
        same = [x for x in existing
                if x["metric_snapshot_id"] == snapshot_id
                or (x["content_id"], x["platform"], x["account_alias"],
                    x["post_url"].rstrip("/"), x["window"],
                    x["metric_definition_version"]) == (
                        content_id, platform, account, parsed["canonical_url"],
                        WINDOW, METRIC_DEFINITION)]
        if same:
            if same != [row]:
                raise ValueError("conflicting existing observation; reconcile manually")
            snapshot_changed = False
        else:
            buf = io.StringIO(newline="")
            writer = csv.DictWriter(buf, fieldnames=learning.SNAPSHOT_COLUMNS,
                                    lineterminator="\n")
            writer.writeheader()
            writer.writerows(existing + [row])
            if len(buf.getvalue().encode("utf-8")) > 25_000_000:
                raise ValueError("snapshot size exceeds local reader limit")
            snapshot_changed = True

        records_dir = ops.local_dir(directory / "feedback-48h")
        records_dir.mkdir(parents=True, exist_ok=True)
        records_file = ops.safe_file(records_dir, "records.jsonl")
        existing_records = _load_records(records_file)
        same_records = [r for r in existing_records
                        if r.get("snapshot_id") == snapshot_id
                        or (r.get("platform"), r.get("account"), r.get("content_id"),
                            str(r.get("post_url", "")).rstrip("/"),
                            r.get("window"), r.get("metric_definition_version")) == (
                                platform, account, content_id,
                                parsed["canonical_url"], WINDOW, METRIC_DEFINITION)]
        if same_records:
            if [_comparable_record(r) for r in same_records] != [_comparable_record(record)]:
                raise ValueError("conflicting existing 48h record; reconcile manually")
            record_changed = False
            content = ""
        else:
            record_changed = True
            content = "\n".join(
                [_record_line(r) for r in existing_records] + [_record_line(record)]
            ) + "\n"
            if len(content.encode("utf-8")) > 25_000_000:
                raise ValueError("48h record file exceeds local reader limit")

        if not snapshot_changed and not record_changed:
            replayed = True
        else:
            if index.read_bytes() != index_bytes or snapshots.read_bytes() != old_snapshots:
                raise ValueError("local source changed; no write")
            if snapshot_changed:
                ops.write_atomic(directory, "metric-snapshots.csv", buf.getvalue())
            if record_changed:
                ops.write_atomic(records_dir, "records.jsonl", content)
            replayed = False
    finally:
        lock.unlink()
    return {
        "schema": IMPORT_SCHEMA,
        "status": "REPLAYED" if replayed else "IMPORTED",
        "snapshot_id": snapshot_id,
        "platform": platform,
        "account": account,
        "content_id": content_id,
        "window": WINDOW,
        "metric_definition_version": METRIC_DEFINITION,
        "input_sha256": source_hash,
        "organic": True,
        "data_origin": "LOCAL_USER_SUPPLIED_UNVERIFIED",
        "attestation": "Operator-transcribed creator-centre values; not platform proof.",
        "production_authorized": False,
        "publish_authorized": False,
        "network_used": False,
        "external_action": "none",
    }


# Explicit alias for callers that mirror video_metric_intake.import_observation.
import_48h = import_feedback


def _cohort_summary(band, members, platform, account, window):
    retentions = [float(r["retention_3s_pct"]) for r in members]
    completions = [float(r["completion_rate_pct"]) for r in members]
    avg_plays = [float(r["avg_play_s"]) for r in members]
    durations = [float(r["duration_s"]) for r in members]
    ratios = [play / duration for play, duration in zip(avg_plays, durations)]
    keyword_counts = Counter()
    for r in members:
        for word in r["comment_keywords"]:
            keyword_counts[word] += 1
    top_keywords = [
        {"keyword": word, "count": count}
        for word, count in sorted(keyword_counts.items(),
                                  key=lambda pair: (-pair[1], pair[0]))[:10]
    ]
    return {
        "duration_band": band,
        "platform": platform,
        "account": account,
        "window": window,
        "metric_definition_version": METRIC_DEFINITION,
        "sample_count": len(members),
        "min_band_sample": MIN_BAND_SAMPLE,
        "status": "DESCRIPTIVE_ONLY" if len(members) >= MIN_BAND_SAMPLE else "INSUFFICIENT_DATA",
        "median_retention_3s_pct": _round(median(retentions)),
        "median_completion_rate_pct": _round(median(completions)),
        "median_avg_play_ratio": _round(median(ratios)),
        "median_avg_play_s": _round(median(avg_plays)),
        "median_duration_s": _round(median(durations)),
        "top_comment_keywords": top_keywords,
        "content_ids": sorted(str(r["content_id"]) for r in members),
    }


def _record_view(record, cohort):
    duration = float(record["duration_s"])
    avg_play = float(record["avg_play_s"])
    ratio = avg_play / duration
    band = duration_band(duration)
    deltas = None
    if cohort["status"] == "DESCRIPTIVE_ONLY":
        deltas = {
            "retention_3s_pct": _round(float(record["retention_3s_pct"]) - cohort["median_retention_3s_pct"]),
            "completion_rate_pct": _round(float(record["completion_rate_pct"]) - cohort["median_completion_rate_pct"]),
            "avg_play_ratio": _round(ratio - cohort["median_avg_play_ratio"]),
        }
    view = {
        "content_id": record["content_id"],
        "post_url": record.get("post_url", ""),
        "published_at": record.get("published_at"),
        "observed_at": record.get("observed_at"),
        "duration_s": record["duration_s"],
        "duration_band": band,
        "bands_compared_within": band,
        "retention_3s_pct": record["retention_3s_pct"],
        "completion_rate_pct": record["completion_rate_pct"],
        "avg_play_s": record["avg_play_s"],
        "avg_play_ratio": _round(ratio),
        "comment_keywords": list(record["comment_keywords"]),
        "cohort_sample_count": cohort["sample_count"],
        "cohort_status": cohort["status"],
        "deltas_vs_band_median": deltas,
    }
    for key in ("plays", "likes", "comments"):
        if key in record:
            view[key] = record[key]
    return view


def analyze_48h(data_dir, *, platform, account, content_id=None, window=WINDOW):
    """Analyze local 48h records within same-length bands (descriptive only).

    The cohort of a video is every 48h record for the same
    (platform, account, window, metric_definition_version, duration_band).
    Medians and per-video deltas are reported only as DESCRIPTIVE_ONLY when the
    cohort has at least MIN_BAND_SAMPLE records; otherwise INSUFFICIENT_DATA.
    Different duration bands are never compared with each other. No absolute
    numeric cutoff and no pass/fail decision is produced.
    """
    if platform not in PLATFORMS:
        raise ValueError("unsupported platform")
    _check_account(account, platform)
    if window != WINDOW:
        raise ValueError("video feedback analysis supports only the T+48H window")
    if content_id is not None:
        if not isinstance(content_id, str):
            raise ValueError("content_id must be a slug")
        ops.slug(content_id)
    directory = ops.local_dir(data_dir)
    learning._local_guard(directory)
    records_path = ops.safe_file(ops.local_dir(directory / "feedback-48h"), "records.jsonl")
    all_records = _load_records(records_path)
    scoped = [_validated_record(r) for r in all_records
              if r.get("platform") == platform and r.get("account") == account
              and r.get("window") == window
              and r.get("metric_definition_version") == METRIC_DEFINITION]
    if content_id is not None:
        target = [r for r in scoped if r["content_id"] == content_id]
        if not target:
            raise ValueError("content_id not found among local 48h feedback records")
    else:
        target = list(scoped)

    cohorts = {}
    for band in [name for name, _, _ in DURATION_BANDS]:
        members = [r for r in scoped if duration_band(float(r["duration_s"])) == band]
        if members:
            cohorts[band] = _cohort_summary(band, members, platform, account, window)
    band_list = [cohorts[name] for name, _, _ in DURATION_BANDS if name in cohorts]
    record_views = [
        _record_view(record, cohorts[duration_band(float(record["duration_s"]))])
        for record in target
    ]
    target_bands = {duration_band(float(r["duration_s"])) for r in target}
    if content_id is not None:
        status = cohorts[duration_band(float(target[0]["duration_s"]))]["status"]
    else:
        status = ("DESCRIPTIVE_ONLY"
                  if any(cohorts[band]["status"] == "DESCRIPTIVE_ONLY" for band in target_bands)
                  else "INSUFFICIENT_DATA")
    input_sha = _source_digest(directory)
    report_id = "FB48-" + hashlib.sha256(json.dumps(
        [platform, account, window, METRIC_DEFINITION, content_id,
         [view["content_id"] for view in record_views],
         [band["sample_count"] for band in band_list], input_sha],
        sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    report = {
        "schema": ANALYSIS_SCHEMA,
        "stage": "ANALYSIS",
        "status": status,
        "report_id": report_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "platform": platform,
        "account": account,
        "window": window,
        "metric_definition_version": METRIC_DEFINITION,
        "min_band_sample": MIN_BAND_SAMPLE,
        "duration_bands": [
            {"name": name, "min_exclusive_s": low, "max_inclusive_s": high}
            for name, low, high in DURATION_BANDS
        ],
        "records": record_views,
        "bands": band_list,
        "input_sha256": input_sha,
        "data_origin": "LOCAL_USER_SUPPLIED_UNVERIFIED",
        "attestation": "Operator-transcribed creator-centre values; not platform proof "
                       "of account ownership, organic delivery or publication.",
        "method_note": "Descriptive comparison within the same duration band only; "
                       "no absolute numeric cutoff.",
        "network_used": False,
        "production_authorized": False,
        "publish_authorized": False,
        "external_action": "none",
    }
    output = directory / "learning" / "feedback-48h"
    _write_text(output / "latest.json", _json_text(report))
    history = output / "history"
    archive = history / (report_id + ".json")
    if not archive.exists():
        _write_text(archive, _json_text(report))
    return report


def build_feedback_template(report, data_dir=None):
    """Build the fill-in LEARNING_FEEDBACK template from an ANALYSIS report.

    The template copies factual observations only. Interpretation, the single
    next variable and the decision stay blank for a named human reviewer. When
    ``data_dir`` is supplied the template is also written to
    ``learning/feedback-48h/<report_id>.template.{json,md}`` and ``latest.template.*``.
    """
    if (not isinstance(report, dict) or report.get("schema") != ANALYSIS_SCHEMA
            or report.get("stage") != "ANALYSIS"):
        raise ValueError("48h ANALYSIS report required")
    report_id = report.get("report_id")
    if not isinstance(report_id, str) or not re.fullmatch(r"FB48-[0-9a-f]{16}", report_id):
        raise ValueError("invalid ANALYSIS report id")
    observations = {
        "source_report_id": report_id,
        "analysis_status": report.get("status"),
        "platform": report.get("platform"),
        "account": report.get("account"),
        "window": report.get("window"),
        "metric_definition_version": report.get("metric_definition_version"),
        "data_origin": report.get("data_origin"),
        "attestation": report.get("attestation"),
        "records": [
            {key: view.get(key) for key in (
                "content_id", "duration_s", "duration_band", "retention_3s_pct",
                "completion_rate_pct", "avg_play_s", "avg_play_ratio",
                "comment_keywords", "cohort_sample_count", "cohort_status",
                "deltas_vs_band_median")}
            for view in report.get("records", [])
        ],
        "cohorts": [
            {key: band.get(key) for key in (
                "duration_band", "sample_count", "status",
                "median_retention_3s_pct", "median_completion_rate_pct",
                "median_avg_play_ratio", "top_comment_keywords")}
            for band in report.get("bands", [])
        ],
        "note": "Copied from ANALYSIS only; no interpretation.",
    }
    template = {
        "schema": TEMPLATE_SCHEMA,
        "stage": "LEARNING_FEEDBACK",
        "report_id": report_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "AWAITING_HUMAN_REVIEW",
        "platform": report.get("platform"),
        "account": report.get("account"),
        "window": report.get("window"),
        "metric_definition_version": report.get("metric_definition_version"),
        "data_origin": "LOCAL_USER_SUPPLIED_UNVERIFIED",
        "observations": observations,
        "interpretation_hypothesis": {
            "prompt": "In your own words, what might explain the difference between "
                      "this video and its same-length band? Quote numbers only from "
                      "observations; do not invent data.",
            "response": "",
        },
        "next_single_variable": {
            "prompt": "Name exactly ONE variable to test in the next video (for example "
                      "hook, opening 3 seconds, pacing or topic). Leave blank when the "
                      "cohort is INSUFFICIENT_DATA or evidence is too weak.",
            "response": "",
        },
        "guardrails": [
            "No absolute thresholds: compare only within the same duration band; "
            "never judge a metric against a fixed numeric cutoff.",
            "No claim without evidence: every statement must trace to a copied "
            "ANALYSIS number or a named source.",
            "No auto-publish: this template never authorizes publication, network "
            "calls or external action.",
            "Human review required: a named reviewer must fill the decision, sign "
            "and date.",
        ],
        "decision": {
            "choice": "",
            "allowed_choices": list(learning.DECISIONS),
            "reviewer": "",
            "date": "",
            "rationale": "",
        },
        "human_review": "REQUIRED",
        "production_authorized": False,
        "publish_authorized": False,
        "network_used": False,
        "external_action": "none",
    }
    if data_dir is not None:
        _write_template_files(data_dir, template)
    return template


def _template_markdown(template):
    obs = template["observations"]
    lines = [
        "# 48h feedback template (fill-in, human review required)",
        "",
        f"Report: {template['report_id']}",
        f"Platform/account: {template['platform']} / {template['account']}",
        f"Window: {template['window']}; metric definition: {template['metric_definition_version']}",
        f"Analysis status: {obs['analysis_status']}; data origin: {template['data_origin']}",
        "",
        "> Operator-attested offline transcription; not platform proof. "
        "No network was used and nothing is published automatically.",
        "",
        "## Observations (copied from ANALYSIS; no interpretation)",
        "",
        "| Content | Duration s | Band | 3s retention % | Completion % | Avg play s | Avg play ratio | Cohort n | Cohort status |",
        "|---|---:|---|---:|---:|---:|---:|---:|---|",
    ]
    for row in obs["records"]:
        lines.append(
            f"| {row['content_id']} | {row['duration_s']} | {row['duration_band']} | "
            f"{row['retention_3s_pct']} | {row['completion_rate_pct']} | "
            f"{row['avg_play_s']} | {row['avg_play_ratio']} | "
            f"{row['cohort_sample_count']} | {row['cohort_status']} |")
    lines += [
        "",
        "Band cohorts (same platform, account, window, definition and duration band):",
        "",
        "| Band | N | Status | Median 3s retention % | Median completion % | Median avg play ratio |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for band in obs["cohorts"]:
        lines.append(
            f"| {band['duration_band']} | {band['sample_count']} | {band['status']} | "
            f"{band['median_retention_3s_pct']} | {band['median_completion_rate_pct']} | "
            f"{band['median_avg_play_ratio']} |")
    lines += [
        "",
        "This is descriptive only; bands are never compared with each other.",
        "",
        "## Interpretation hypothesis",
        "",
        template["interpretation_hypothesis"]["prompt"],
        "",
        "Response: ",
        "",
        "## Next single variable",
        "",
        template["next_single_variable"]["prompt"],
        "",
        "Variable: ",
        "",
        "## Guardrails",
        "",
    ]
    lines += ["- " + item for item in template["guardrails"]]
    decision = template["decision"]
    lines += [
        "",
        "## Decision (blank; to be filled by a named human reviewer)",
        "",
        "Choice (CONTINUE / ADJUST / PAUSE / INCONCLUSIVE): ",
        "Reviewer: ",
        "Date: ",
        "Rationale: ",
        "",
        f"Allowed choices: {', '.join(decision['allowed_choices'])}",
        f"Human review: {template['human_review']}",
        "Production authorized: false; publish authorized: false.",
        "",
    ]
    return "\n".join(lines)


def _write_template_files(data_dir, template):
    directory = ops.local_dir(data_dir)
    learning._local_guard(directory)
    output = directory / "learning" / "feedback-48h"
    report_id = template["report_id"]
    json_text = _json_text(template)
    markdown = _template_markdown(template)
    _write_text(output / (report_id + ".template.json"), json_text)
    _write_text(output / (report_id + ".template.md"), markdown)
    _write_text(output / "latest.template.json", json_text)
    _write_text(output / "latest.template.md", markdown)


def template_from_dir(data_dir):
    """Load the latest ANALYSIS report and write the fill-in template files."""
    directory = ops.local_dir(data_dir)
    learning._local_guard(directory)
    latest = directory / "learning" / "feedback-48h" / "latest.json"
    if latest.is_symlink() or not latest.is_file():
        raise ValueError("analyze first; latest 48h ANALYSIS report not found")
    try:
        report = json.loads(latest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise ValueError("invalid latest 48h ANALYSIS report")
    if (not isinstance(report, dict) or report.get("schema") != ANALYSIS_SCHEMA
            or report.get("stage") != "ANALYSIS"):
        raise ValueError("latest 48h report is not an ANALYSIS report")
    if report.get("input_sha256") != _source_digest(directory):
        raise ValueError("source records changed since this ANALYSIS; re-run analyze")
    return build_feedback_template(report, data_dir=directory)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("import", "analyze", "template"))
    parser.add_argument("--data-dir", type=Path, default=learning.DEFAULT_DATA)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--platform")
    parser.add_argument("--account")
    parser.add_argument("--content-id")
    parser.add_argument("--json", action="store_true",
                        help="print machine-readable JSON (the default)")
    args = parser.parse_args(argv)
    try:
        if args.command == "import":
            if args.input is None:
                raise ValueError("--input is required")
            if args.input.is_symlink():
                raise ValueError("symlink input refused")
            ops.local_dir(args.input.resolve().parent)
            if not args.input.is_file():
                raise ValueError("input file not found")
            with args.input.open("rb") as handle:
                raw = handle.read(MAX_BYTES + 1)
            result = import_feedback(args.data_dir, raw)
        elif args.command == "analyze":
            if not args.platform or not args.account:
                raise ValueError("analyze requires --platform and --account")
            result = analyze_48h(args.data_dir, platform=args.platform,
                                 account=args.account, content_id=args.content_id)
        else:
            result = template_from_dir(args.data_dir)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (ValueError, OSError, csv.Error, TypeError, KeyError, OverflowError) as exc:
        print(json.dumps({"status": "BLOCKED", "reason": str(exc),
                          "network_used": False}, ensure_ascii=False),
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
