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
import console_io
import platform_learning_loop as learning
from contentops.platforms import graphic_brief, graphic_specs
from contentops.publish import backfill, x_account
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


def diagnostic_cues(platform, groups, primary, interest):
    """Build honest, non-prescriptive review cues from comparable metric groups."""
    if not groups:
        return {
            "status": "INSUFFICIENT_DATA",
            "mode": "ADVISORY_ONLY",
            "cues": ["尚无可比原生观测样本；请先完成人工发布并登记 T+24H/T+72H/T+7D 指标。"],
        }
    descriptive = [g for g in groups if g.get("status") == "DESCRIPTIVE_ONLY"]
    if not descriptive:
        return {
            "status": "INSUFFICIENT_DATA",
            "mode": "ADVISORY_ONLY",
            "cues": ["同口径有效样本少于 5 条（INSUFFICIENT_DATA），仅作单篇观察，不做算法归因。"],
        }
    cues = [
        f"对比过去同口径组的 {primary} 中位数：若曝光/阅读低于账号基线，优先复盘标题、封面与发布时段。",
        f"对比每千次 {interest} 转化率（interest_per_1000_median）：若流量正常但深度互动偏低，优先复盘开头 200 字、小标题结构、实操清单价值与结尾提问。",
    ]
    if graphic_specs.compliance(platform).get("first_release_sensitive"):
        cues.append("该平台对首发/原创权益敏感：复盘时同步核对首发顺序、原创声明与 AI 标识状态。")
    return {
        "status": "DESCRIPTIVE_CUES_AVAILABLE",
        "mode": "ADVISORY_ONLY",
        "cues": cues,
    }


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


def publication_evidence(root, row, stamp):
    """Read only publication records belonging to this target project."""
    platform, ident = row["platform"], row.get("content_id", "")
    if not row.get("project") or not daily.CONTENT_ID.fullmatch(ident):
        return None
    project = daily.private_path(root, row["project"])
    if platform == "x":
        path = shared_copy.inside(project, f"receipts/x-publish-{ident}.json")
        if path.is_file():
            receipt = shared_copy.document(path)
            post = shared_copy.document(shared_copy.inside(project, f"posts/{ident}.json"))
            identity = x_account.account_for(project, root=root)
            handle = (identity.get("publication") or {}).get("handle")
            url = receipt.get("status_url", "")
            match = URL_RULES["x"].fullmatch(url)
            recorded = learning._date(receipt.get("recorded_at"))
            if (receipt.get("schema") != "contentops.x-post-gate/v1"
                    or receipt.get("action") != "mark-published" or receipt.get("content_id") != ident
                    or identity.get("slug") != row["account"] or post.get("status") != "published"
                    or post.get("status_url") != url or not handle or not match
                    or match[1].casefold() != handle.casefold() or not recorded or recorded > stamp):
                raise ValueError("X publication receipt does not match target")
            # X records the observation time separately from the actual time of publication.
            return {"post_url": url, "published_at": None, "publish_status": "reported_published"}

    path = shared_copy.inside(project, f"receipts/publish_backfill/backfill-{platform}-{ident}.json")
    if platform == "wechat_article":
        legacy = shared_copy.inside(project, f"receipts/publish_backfill/backfill-gzh-{ident}.json")
        if legacy.is_file():
            if path.is_file() and shared_copy.read(legacy) != shared_copy.read(path):
                raise ValueError("multiple WeChat publication receipts")
            if not path.is_file():
                path = legacy
    if not path.is_file():
        return None
    receipt = shared_copy.document(path)
    published = learning._date(receipt.get("published_at"))
    url = receipt.get("post_url", "")
    handle = str(receipt.get("account_handle") or "").lstrip("@").casefold()
    expected = str(row.get("platform_account") or "").lstrip("@").casefold()
    match = URL_RULES[platform].fullmatch(url)
    if (receipt.get("schema") != backfill.SCHEMA
            or receipt.get("platform") not in {platform, "gzh" if platform == "wechat_article" else platform}
            or receipt.get("content_id") != ident or not expected or handle != expected
            or not receipt.get("confirmed_by") or not match or not published or published > stamp
            or (platform in backfill.HANDLE_BINDING and match[1].casefold() != handle)
            or receipt.get("status") not in {backfill.STATUS_RECORDED, backfill.STATUS_VERIFIED}):
        raise ValueError("publication receipt does not match target")
    readback_state = (receipt.get("readback") or {}).get("status")
    if (readback_state in {"FAILED", "UNAVAILABLE"}
            or (receipt["status"] == backfill.STATUS_VERIFIED and readback_state != "VERIFIED")):
        raise ValueError("publication readback requires reconciliation")
    return {"post_url": url, "published_at": receipt["published_at"],
            "publish_status": "verified_published" if receipt["status"] == backfill.STATUS_VERIFIED
            else "reported_published"}


def target_workflow(root, row, state, windows, post_url, *, research_project=None):
    reasons = list(row.get("blockers") or [])
    if row.get("status") == "SKIPPED":
        reason = str(row.get("skip_reason") or "").strip()
        return {"stage": "SKIPPED", "reasons": [reason]} if reason else {
            "stage": "BLOCKED", "reasons": ["SKIP_REASON_MISSING"]}
    if state in {"PUBLICATION_AMBIGUOUS", "PUBLICATION_RECONCILIATION_REQUIRED"}:
        return {"stage": "RECONCILE_PUBLICATION", "reasons": reasons}
    # Current delivery blockers do not stop tracking an existing publication.
    if state in {"PUBLISHED_INDEX_RECORDED", "PUBLISHED_RECEIPT_RECORDED"}:
        if not windows:
            return {"stage": "AWAITING_PUBLISHED_AT", "reasons": reasons}
        complete = set(windows) == set(learning.WINDOW_HOURS) and all(
            value in {"ORGANIC_OBSERVATION_RECORDED", "OBSERVATION_ONLY", "DATA_UNAVAILABLE"}
            for value in windows.values()
        )
        review = row.get("metrics_review") or {}
        reviewed = (review.get("post_url") == post_url and bool(review.get("reviewer"))
                    and review.get("windows") == windows)
        return {"stage": ("REVIEWED" if reviewed else "AWAITING_METRICS_REVIEW") if complete else "AWAITING_METRICS",
                "reasons": reasons}
    if row.get("status") == "BLOCKED":
        return {"stage": "BLOCKED", "reasons": reasons}
    if row.get("status") == "READY_FOR_COPY_REVIEW":
        return {"stage": "AWAITING_COPY_REVIEW", "reasons": ["RESEARCH_CO_SIGN_WITH_COPY"]}
    ident = row.get("content_id", "")
    if not daily.CONTENT_ID.fullmatch(ident):
        return {"stage": "AWAITING_CONTENT_ID", "reasons": reasons}
    if root is None or not row.get("project"):
        return {"stage": "AWAITING_TARGET", "reasons": reasons}
    project = daily.private_path(root, row["project"])
    platform = row["platform"]
    review_info = None
    review_brief = None
    if platform == "x":
        path = f"deliveries/{ident}/x-delivery-receipt.json"
        review_brief = shared_copy.document(daily.target_metadata(project, row))
    else:
        prefix = "gzh" if platform == "wechat_article" else platform
        path = f"{prefix}-delivery-receipt.json"
        if platform == "weibo":
            path = f"receipts/{path}"
        review_brief = graphic_brief.load_delivery_brief(project, platform)
    review_info = graphic_brief.upstream_review_state(
        project,
        review_brief,
        require=True,
        research_project=research_project,
        root=root,
    )
    if not review_info["ok"]:
        return {"stage": "AWAITING_COPY_REVIEW", "reasons": review_info["blockers"]}
    version = str((review_info.get("copy_review") or {}).get("copy_sha256") or "")
    if not version:
        return {"stage": "AWAITING_COPY_REVIEW", "reasons": ["COPY_REVIEW_FINGERPRINT_MISSING"]}
    delivery = shared_copy.inside(project, path)
    if not delivery.is_file():
        return {"stage": "AWAITING_DELIVERY", "reasons": reasons}
    receipt = shared_copy.document(delivery)
    if receipt.get("account_slug") != row["account"]:
        return {"stage": "RECONCILE_DELIVERY", "reasons": ["DELIVERY_ACCOUNT_MISMATCH"]}
    attempt = receipt.get("attempt")
    if isinstance(attempt, dict) and attempt.get("status") in {
        "unknown_outcome", "reconciliation_required", "manually_reconciled",
    }:
        return {"stage": "RECONCILE_DELIVERY", "reasons": ["DRAFT_ATTEMPT_REQUIRES_RECONCILIATION"]}
    if (receipt.get("failed_stage") in {"draft_readback", "readback_verify"}
            or receipt.get("status") == "DRAFT_UNVERIFIED"):
        return {"stage": "RECONCILE_DELIVERY", "reasons": ["DRAFT_READBACK_UNVERIFIED"]}
    if platform == "x":
        x_draft = (
            receipt.get("delivery_mode") == "wechatsync_article_draft"
            and receipt.get("status") in {"DRAFT_CREATED", "DRAFT_VERIFIED"}
            and receipt.get("published") is False
            and (receipt.get("readback") or {}).get("ok") is True
            and receipt.get("content_id") == ident
        )
        ready = x_draft or (
            receipt.get("schema") == "contentops.x-deliver/v1" and receipt.get("executed") is True
            and receipt.get("verdict") == "READY" and receipt.get("content_id") == ident
        )
        handoff_kind = "DRAFT_READBACK" if x_draft else "MANUAL_PACKAGE"
    else:
        draft = (receipt.get("status") in {"DRAFT_CREATED", "DRAFT_VERIFIED"}
                 and (receipt.get("readback") or {}).get("ok") is True)
        handoff_kind = "DRAFT_READBACK" if draft else "LOCAL_PREVIEW"
        ready = (receipt.get("platform") == platform and receipt.get("published") is False
                 and (draft or receipt.get("status") in {"DRY_RUN_READY", "PREVIEW_ONLY"}))
    handoff = row.get("handoff_review") or {}
    receipt_digest = shared_copy.digest(shared_copy.read(delivery))
    from contentops.graphic import visual_evidence
    if visual_evidence.required(review_brief):
        current_kind = visual_evidence.current_receipt_kind(project, review_brief, receipt, row)
        if not current_kind:
            return {"stage": "RECONCILE_DELIVERY", "reasons": ["VISUAL_RENDITION_MISSING_OR_STALE"]}
        confirmed = (handoff.get("scope") == "target_handoff" and bool(handoff.get("reviewer"))
                     and handoff.get("copy_sha256") == version and handoff.get("receipt_sha256") == receipt_digest
                     and handoff.get("handoff_kind") == current_kind)
        next_stage = "AWAITING_PLATFORM_HANDOFF" if current_kind == "LOCAL_PREVIEW" else "AWAITING_MANUAL_PUBLICATION"
        return {"stage": next_stage if confirmed else "CONFIRM_HANDOFF_VERSION", "reasons": reasons,
                "copy_sha256": version, "receipt_sha256": receipt_digest, "handoff_kind": current_kind,
                "handoff_source": "HANDOFF_REVIEW" if confirmed else None}
    batch_approved = (
        isinstance(review_info, dict)
        and isinstance(review_info.get("copy_review"), dict)
        and review_info["copy_review"].get("ok") is True
        and review_info["copy_review"].get("scope") == "batch"
    )
    confirmed = batch_approved or (
        handoff.get("receipt_sha256") == receipt_digest
        and bool(version) and handoff.get("copy_sha256") == version
        and bool(handoff.get("reviewer"))
    )
    return {"stage": ("AWAITING_MANUAL_PUBLICATION" if confirmed else "CONFIRM_HANDOFF_VERSION")
            if ready else "AWAITING_DELIVERY",
            "reasons": reasons, "copy_sha256": version, "receipt_sha256": receipt_digest,
            "handoff_kind": handoff_kind if ready else None,
            "handoff_source": "BATCH_REVIEW" if (ready and batch_approved) else ("HANDOFF_REVIEW" if (ready and confirmed) else None)}


def report(batch, index, snapshots, feedback, as_of, *, root=None):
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
    evidence = {}
    conflicts = set()
    indexed = set()
    if root is not None:
        for row in rows:
            key = row["platform"], row["account"]
            try:
                item = publication_evidence(root, row, stamp)
            except (ValueError, TypeError, KeyError, OSError, backfill.BackfillError, x_account.Refusal):
                conflicts.add(key)
                continue
            if item:
                evidence[key] = item
        owners = defaultdict(set)
        for row in index:
            if row["publish_status"] in learning.VALID_STATUS:
                platform = "wechat_article" if row["platform"] == "gzh" else row["platform"]
                owners[platform, row["post_url"]].add((row["account_alias"], row["content_id"]))
                indexed.add((platform, row["account_alias"], row["content_id"]))
        for row in rows:
            key = row["platform"], row["account"]
            if key in evidence:
                owners[key[0], evidence[key]["post_url"]].add((key[1], row["content_id"]))
        for row in rows:
            key = row["platform"], row["account"]
            item = evidence.get(key)
            if not item:
                continue
            ident = row["content_id"]
            candidates = [p for p in posts[key] if p["content_id"] == ident]
            claimed = [r for r in index if r["platform"] in {key[0], "gzh" if key[0] == "wechat_article" else key[0]}
                       and r["account_alias"] == key[1] and r["content_id"] == ident
                       and r["publish_status"] in learning.VALID_STATUS]
            if (len(owners[key[0], item["post_url"]]) != 1 or len(claimed) != len(candidates)
                    or len(candidates) > 1 or any(p["post_url"] != item["post_url"]
                    or (item["published_at"] and learning._date(p["published_at"]) != learning._date(item["published_at"]))
                    for p in candidates)):
                conflicts.add(key)
                conflicts.update((key[0], account) for account, _ in owners[key[0], item["post_url"]])
                continue
            if not candidates and item["published_at"]:
                editorial = batch.get("editorial", {}).get(key[1], {})
                posts[key].append({**dict.fromkeys(learning.INDEX_COLUMNS, ""), **item,
                                   "platform": key[0], "account_alias": key[1], "content_id": ident,
                                   "content_format": row.get("content_format", ""),
                                   "topic_cluster": row.get("topic_cluster") or editorial.get("topic", "")})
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
        if key in conflicts:
            state = "PUBLICATION_RECONCILIATION_REQUIRED"
        elif key in evidence and (*key, row.get("content_id")) not in indexed:
            state = "PUBLISHED_RECEIPT_RECORDED"
        windows = {}
        if len(current) == 1 and state in {"PUBLISHED_INDEX_RECORDED", "PUBLISHED_RECEIPT_RECORDED"}:
            post = current[0]
            post_key = (*key, post["content_id"], post["post_url"])
            windows = analyze_post(post, observations[post_key], stamp, primary, interest)[0]["windows"]
        editorial_cfg = (batch.get("editorial") or {}).get(key[1]) or {}
        rp = editorial_cfg.get("research_project") or None
        try:
            workflow = target_workflow(
                root, row, state, windows,
                current[0]["post_url"] if len(current) == 1 else None,
                research_project=rp,
            )
        except (ValueError, TypeError, KeyError, OSError):
            workflow = {"stage": "RECONCILE_DELIVERY", "reasons": ["DELIVERY_EVIDENCE_UNREADABLE"]}
        metric_groups = aggregate(samples)
        results.append({
            "platform": key[0], "account": key[1], "platform_account": row.get("platform_account"),
            "allowed_accounts": list(graphic_brief.allowed_accounts(key[0])),
            "account_allowed": key[1] in graphic_brief.allowed_accounts(key[0]),
            "production_status": row.get("status"), "publication_status": state,
            "content_id": row.get("content_id"), "workflow": workflow,
            "publication_evidence": evidence.get(key) if key not in conflicts else None,
            "metric_windows": windows,
            "publication_tasks": records,
            "compliance": graphic_specs.compliance(key[0]),
            "diagnostics": diagnostic_cues(key[0], metric_groups, primary, interest),
            "feedback_review": {"surface": REVIEW[key[0]], "candidates": feedback_by_target[key],
                                "status": "REVIEW_CANDIDATES" if feedback_by_target[key] else
                                "NO_ACTIONABLE_FEEDBACK_SUPPLIED"},
            "metrics": {"primary": primary, "interest": interest, "groups": metric_groups,
                        "status": "OBSERVATIONS_RECORDED" if samples else "NO_COMPARABLE_OBSERVATIONS"},
            "rejected_index_rows": {reason: count for (scope, reason), count in rejected.items() if scope == key},
        })
    return {"schema": SCHEMA, "day": batch.get("day"), "as_of": stamp.isoformat(), "targets": results,
            "workflow_counts": dict(Counter(row["workflow"]["stage"] for row in results)),
            "batch_complete": all(row["workflow"]["stage"] in {"REVIEWED", "SKIPPED"} for row in results),
            "coverage": {"production": dict(Counter(row["production_status"] or "UNKNOWN" for row in results)),
                         "publication": dict(Counter(row["publication_status"] for row in results)),
                         "metrics": dict(Counter(row["metrics"]["status"] for row in results)),
                         "feedback": dict(Counter(row["feedback_review"]["status"] for row in results))},
            "data_origin": "LOCAL_OPERATOR_INPUT", "external_action": "none",
            "production_ready": False, "publish_authorized": False}


def load_report(batch, data_dir, feedback_dir, as_of, *, root=daily.ROOT):
    directory = local_data(root, data_dir)
    index_path = shared_copy.inside(directory, "content-index.csv")
    metrics_path = shared_copy.inside(directory, "metric-snapshots.csv")
    index = learning._load(index_path, learning.INDEX_COLUMNS) if index_path.exists() else []
    snapshots = learning._load(metrics_path, learning.SNAPSHOT_COLUMNS) if metrics_path.exists() else []
    feedback = []
    if feedback_dir:
        folder = local_data(root, feedback_dir)
        shared_copy.inside(folder, editorial_inbox.NAME)
        feedback = editorial_inbox.read(folder, account_check=editorial_inbox.graphic_account_allows)
    result = report(batch, index, snapshots, feedback, as_of, root=root)
    result["missing_inputs"] = [path.name for path in (index_path, metrics_path) if not path.exists()]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True, help="Plan or build receipt in projects/_local")
    parser.add_argument("--data-dir", type=Path, default=learning.DEFAULT_DATA)
    parser.add_argument("--feedback-dir", type=Path)
    parser.add_argument("--as-of", default=datetime.now(timezone.utc).isoformat())
    args = parser.parse_args()
    try:
        batch = shared_copy.document(daily.private_path(daily.ROOT, args.batch))
        console_io.configure_stdio()
        console_io.emit_json(load_report(batch, args.data_dir, args.feedback_dir, args.as_of), indent=2)
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        console_io.emit_text(f"BLOCKED: {exc}", sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
