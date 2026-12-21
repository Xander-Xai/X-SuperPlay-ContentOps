#!/usr/bin/env python3
"""Read-only daily operations and analytics for the seven-platform graphic matrix."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
from statistics import median
import sys

import editorial_inbox
import editorial_lifecycle
import graphic_daily as daily
import platform_learning_loop as learning
from contentops.platforms import graphic_brief
from contentops.publish.backfill import URL_RULES
from contentops.workflow import shared_copy

SCHEMA = "contentops.graphic-operations/v1"
# Metrics are preferences when the native report supplies them.
# The definition, format and age window still come from each observation.
KPI = {
    "wechat_article": ("views_or_reads", "shares"),
    "zhihu": ("views_or_reads", "saves"),
    "csdn": ("views_or_reads", "saves"),
    "juejin": ("views_or_reads", "saves"),
    "toutiao": ("impressions", "comments"),
    "weibo": ("impressions", "shares"),
    "x": ("impressions", "comments"),
}
REVIEW = {
    "wechat_article": "读者留言与转发问题",
    "zhihu": "评论、追问与回答补充",
    "csdn": "技术复现问题与勘误",
    "juejin": "实现讨论与代码反馈",
    "toutiao": "评论疑问与标题理解偏差",
    "weibo": "评论、转发讨论与澄清",
    "x": "回复、引用帖与作者追问",
}
POSITIONS = {(platform, account) for platform in daily.PLATFORMS for account in daily.ACCOUNTS}
ACCEPTED_SOURCES = {"native_manual", "native_export", "official_api"}


def local_data(root, path):
    local = shared_copy.inside(root, ".local")
    if local not in path.resolve().parents:
        raise ValueError("raw operations data must live under the checkout's .local directory")
    return path.resolve()


def daily_rows(batch):
    if batch.get("schema") != daily.SCHEMA or not isinstance(batch.get("targets"), list):
        raise ValueError("expected a graphic daily plan or build receipt")
    rows = batch["targets"]
    keys = [(row["platform"], row["account"]) for row in rows]
    if set(keys) != POSITIONS or len(keys) != len(POSITIONS):
        raise ValueError("daily operations needs fourteen distinct accounts and platforms")
    if batch.get("publish_authorized") is not False or batch.get("external_action") != "none":
        raise ValueError("daily input must be a local plan or build receipt")
    return rows


def scoped_rows(index, snapshots, stamp):
    def canonical(row):
        # The earlier publication backfill called WeChat gzh. The daily ID is
        # wechat_article; normalize only that known alias.
        return {**row, "platform": "wechat_article"} if row["platform"] == "gzh" else row

    rows = [canonical(row) for row in index]
    duplicate_url = Counter((row["platform"], row["post_url"]) for row in rows)
    posts, observations = defaultdict(list), defaultdict(list)
    rejected = Counter()
    for row in rows:
        key = row["platform"], row["account_alias"]
        if key not in POSITIONS:
            continue
        published = learning._date(row["published_at"])
        if row["publish_status"] not in learning.VALID_STATUS:
            rejected[key, "NOT_PUBLISHED"] += 1
        elif (not published or published > stamp or not row["content_id"]
              or not URL_RULES[key[0]].fullmatch(row["post_url"])):
            rejected[key, "INVALID_PUBLICATION"] += 1
        elif duplicate_url[key[0], row["post_url"]] != 1:
            rejected[key, "DUPLICATE_PUBLICATION"] += 1
        else:
            posts[key].append(row)
    for raw in snapshots:
        row = canonical(raw)
        key = row["platform"], row["account_alias"], row["content_id"], row["post_url"]
        if key[:2] in POSITIONS:
            observations[key].append(row)
    return posts, observations, rejected


def analyze_post(post, observations, stamp, primary, interest):
    """Reuse the lifecycle clock and emit groups only for comparable observations."""
    definitions = {row["metric_definition_version"] for row in observations if row["metric_definition_version"]}
    q = {"account": post["account_alias"], "platform": post["platform"],
         "format": post["content_format"], "topic": post["topic_cluster"]}
    link = {"content_id": post["content_id"], "post_url": post["post_url"], "definition": next(iter(definitions), "")}
    lifecycle = editorial_lifecycle.publication(q, link, [post], observations, stamp)
    if len(definitions) > 1:
        return dict(lifecycle, windows={key: "DEFINITION_REVIEW" for key in learning.WINDOW_HOURS}), []
    samples = []
    for row in observations:
        if (not definitions or lifecycle["windows"].get(row["window"]) != "ORGANIC_OBSERVATION_RECORDED"
                or row["metric_definition_version"] != link["definition"]
                or row["content_format"] != post["content_format"] or row["experiment_id"] != post["experiment_id"]
                or row["metric_source"] not in ACCEPTED_SOURCES):
            continue
        value, event = learning._metric(row[primary]), learning._metric(row[interest])
        if value is None:
            continue
        rate = None
        if value > 0 and event is not None and row["denominator_available"].lower() in {"true", "yes", "1"}:
            rate = event * 1000 / value
        bucket = (row["window"], row["metric_definition_version"], row["content_format"],
                  post["topic_cluster"], post["experiment_id"], row["metric_source"])
        samples.append((bucket, value, rate))
    return lifecycle, samples


def aggregate(samples):
    groups = defaultdict(list)
    for scope, value, rate in samples:
        groups[scope].append((value, rate))
    fields = ("window", "definition", "format", "topic_cluster", "experiment", "metric_source")
    output = []
    for scope, records in sorted(groups.items()):
        rates = [rate for _, rate in records if rate is not None]
        output.append({**dict(zip(fields, scope)), "sample_count": len(records),
                       "primary_median": median(value for value, _ in records),
                       "rate_samples": len(rates),
                       "interest_per_1000_median": round(median(rates), 3) if rates else None,
                       "status": "DESCRIPTIVE_ONLY" if len(records) >= 5 else "INSUFFICIENT_DATA"})
    return output


def report(batch, index, snapshots, feedback, as_of):
    stamp = learning._date(as_of)
    if stamp is None:
        raise ValueError("operations report requires a timezone-aware as-of")
    rows = daily_rows(batch)
    posts, observations, rejected = scoped_rows(index, snapshots, stamp)
    feedback_by_target = defaultdict(list)
    for item in feedback:
        key = item["platform"], item["account"]
        seen = learning._date(item["observed_at"])
        if (key in POSITIONS and item["category"] in editorial_inbox.ACTIONABLE and seen
                and 0 <= (stamp - seen).total_seconds() <= 7 * 86400):
            feedback_by_target[key].append({k: item[k] for k in
                ("feedback_id", "category", "source_url", "observation", "topic")})
    results = []
    for row in rows:
        key = row["platform"], row["account"]
        primary, interest = KPI[key[0]]
        records, samples = [], []
        for post in posts[key]:
            age = (stamp - learning._date(post["published_at"])).total_seconds() / 3600
            if age > max(limit for _, limit in learning.WINDOW_HOURS.values()):
                continue
            post_key = (*key, post["content_id"], post["post_url"])
            lifecycle, observed = analyze_post(post, observations[post_key], stamp, primary, interest)
            records.append({"content_id": post["content_id"], **lifecycle})
            samples.extend(observed)
        current = [post for post in posts[key] if post["content_id"] == row.get("content_id")]
        state = ("PUBLISHED_INDEX_RECORDED" if len(current) == 1 else
                 "PUBLICATION_AMBIGUOUS" if current else
                 "AWAITING_PUBLICATION_RECORD" if row.get("content_id") else "AWAITING_CONTENT_ID")
        results.append({
            "platform": key[0], "account": key[1], "platform_account": row.get("platform_account"),
            "allowed_accounts": list(graphic_brief.allowed_accounts(key[0])),
            "account_allowed": key[1] in graphic_brief.allowed_accounts(key[0]),
            "production_status": row.get("status"), "publication_status": state,
            "publication_tasks": records,
            "feedback_review": {"surface": REVIEW[key[0]], "candidates": feedback_by_target[key],
                                "status": "REVIEW_CANDIDATES" if feedback_by_target[key] else
                                "NO_ACTIONABLE_FEEDBACK_SUPPLIED"},
            "metrics": {"primary": primary, "interest": interest, "groups": aggregate(samples),
                        "status": "OBSERVATIONS_RECORDED" if samples else "NO_COMPARABLE_OBSERVATIONS"},
            "rejected_index_rows": {reason: count for (scope, reason), count in rejected.items() if scope == key},
        })
    return {"schema": SCHEMA, "day": batch.get("day"), "as_of": stamp.isoformat(), "targets": results,
            "coverage": {"production": dict(Counter(row["production_status"] or "UNKNOWN" for row in results)),
                         "publication": dict(Counter(row["publication_status"] for row in results)),
                         "metrics": dict(Counter(row["metrics"]["status"] for row in results)),
                         "feedback": dict(Counter(row["feedback_review"]["status"] for row in results))},
            "data_origin": "LOCAL_OPERATOR_INPUT", "external_action": "none",
            "production_ready": False, "publish_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True, help="Plan or build receipt in projects/_local")
    parser.add_argument("--data-dir", type=Path, default=learning.DEFAULT_DATA)
    parser.add_argument("--feedback-dir", type=Path)
    parser.add_argument("--as-of", default=datetime.now(timezone.utc).isoformat())
    args = parser.parse_args()
    try:
        batch = shared_copy.document(daily.private_path(daily.ROOT, args.batch))
        directory = local_data(daily.ROOT, args.data_dir)
        index = learning._load(shared_copy.inside(directory, "content-index.csv"), learning.INDEX_COLUMNS)
        snapshots = learning._load(shared_copy.inside(directory, "metric-snapshots.csv"), learning.SNAPSHOT_COLUMNS)
        feedback = []
        if args.feedback_dir:
            folder = local_data(daily.ROOT, args.feedback_dir)
            shared_copy.inside(folder, editorial_inbox.NAME)
            feedback = editorial_inbox.read(folder, account_check=editorial_inbox.graphic_account_allows)
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(report(batch, index, snapshots, feedback, args.as_of), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
