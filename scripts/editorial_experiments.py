#!/usr/bin/env python3
"""Bounded video and graphic editorial experiments; DNA stays immutable."""
import argparse
import hashlib
import json
import math
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import editorial_ops as ops
import editorial_feedback as feedback
import platform_learning_loop as learning

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.platforms import graphic_brief, graphic_specs  # noqa: E402

# Start with expression-only parameters. Rendering, cadence, duration, rights,
# account scope and all other production policies are deliberately not editable.
VARIABLES = {"hook", "title", "cta"}
GRAPHIC_VARIABLES = {"title", "cover", "hook", "cta", "posting_time"}
SOURCE_DIMENSIONS = {"hook_type", "title_promise", "cover_type", "narrative"}
FORMATS = ("video", "graphic")
SCHEMA = "contentops.bounded-editorial-experiment/v1"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def graphic_content_format(platform):
    return "text" if platform in {"weibo", "x"} else "article"


def dna_hash(account, platform, format="video"):
    ops.slug(account)
    if format == "video":
        ops.account_allows(account, platform)
        if platform not in {"bilibili", "douyin"}:
            raise ValueError("video pilot only; X retains its dedicated language-cohort workflow")
        path = ops.ROOT / "config" / "accounts" / (ops.slug(account) + ".json")
        raw = path.read_bytes()
        dna = json.loads(raw)
        if dna.get("schema") == "contentops.x-account/v1":
            raise ValueError("not a video account")
        return digest(raw)
    if format != "graphic":
        raise ValueError("unsupported experiment format")
    if platform not in graphic_specs.platform_ids():
        raise ValueError("graphic platform not in platform spec")
    if account not in graphic_brief.allowed_accounts(platform):
        raise ValueError("account not allowed for graphic platform")
    path = ops.ROOT / "config" / "accounts" / (ops.slug(account) + ".json")
    raw = path.read_bytes()
    dna = json.loads(raw)
    if dna.get("slug") != account:
        raise ValueError("account DNA slug mismatch")
    if dna.get("schema") == "contentops.x-account/v1":
        if platform != "x":
            raise ValueError("not a graphic account")
        role = (dna.get("platform_roles") or {}).get("x")
        if not (isinstance(role, str) and role.strip()):
            raise ValueError("account DNA missing x role")
        return digest(raw)
    role_key = graphic_brief.PLATFORM_ROLE_KEYS.get(platform, platform)
    role = (dna.get("platform_roles") or {}).get(role_key)
    if not (isinstance(role, dict)
            and isinstance(role.get("role"), str) and role["role"].strip()
            and role.get("status") in graphic_brief.ROLE_STATUSES):
        raise ValueError("account DNA not authorized for graphic platform")
    return digest(raw)


def text(value, maximum):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum and not any(ord(c) < 32 for c in value)


GUARDRAIL_FIELDS = {"min_primary_ratio", "min_quality_per_hour_ratio"}


def guardrail_config(primary_ratio=None, quality_ratio=None):
    config = {}
    for key, value in (("min_primary_ratio", primary_ratio),
                       ("min_quality_per_hour_ratio", quality_ratio)):
        if value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= 1:
            raise ValueError("guardrail ratio must be finite and in (0, 1]")
        config[key] = value
    return config


def evaluate_guardrails(config, groups):
    if not isinstance(config, dict) or set(config) - GUARDRAIL_FIELDS:
        raise ValueError("invalid preregistered guardrails")
    if config != guardrail_config(config.get("min_primary_ratio"),
                                  config.get("min_quality_per_hour_ratio")):
        raise ValueError("invalid preregistered guardrails")
    checks = {}
    for key, minimum in config.items():
        metric, count = (("median_primary", "sample_count") if key == "min_primary_ratio" else
                         ("qualified_signals_per_hour", "effort_sample_count"))
        a, b = groups.get("a", {}), groups.get("b", {})
        av, bv = a.get(metric), b.get(metric)
        enough = all(type(g.get(count)) is int and g[count] >= 5 for g in (a, b))
        valid = enough and all(type(x) in (int, float) and math.isfinite(x) and x >= 0
                               for x in (av, bv)) and av > 0
        ratio = bv / av if valid else None
        if ratio is not None and not math.isfinite(ratio):
            ratio = None
        checks[key] = {"baseline_a": av, "candidate_b": bv, "minimum_ratio": minimum,
                       "observed_ratio": ratio, "status": (
                           "INSUFFICIENT_DATA" if ratio is None else
                           "PASS" if ratio >= minimum else "REGRESSION")}
    status = ("NOT_CONFIGURED" if not checks else
              "REGRESSION" if any(x["status"] == "REGRESSION" for x in checks.values()) else
              "INSUFFICIENT_DATA" if any(x["status"] != "PASS" for x in checks.values()) else "PASS")
    return {"status": status, "control_arm": "a", "candidate_arm": "b", "checks": checks}


def _source_pattern_config(source_case_id=None, source_dimension=None, source_pattern=None):
    provided = [v for v in (source_case_id, source_dimension, source_pattern) if v is not None]
    if not provided:
        return None
    if source_case_id is not None:
        ops.slug(source_case_id)
    if source_dimension is not None and source_dimension not in SOURCE_DIMENSIONS:
        raise ValueError("source_dimension must be one of hook_type/title_promise/cover_type/narrative")
    if source_pattern is not None:
        ops.slug(source_pattern)
    if (source_dimension is None) != (source_pattern is None):
        raise ValueError("source_dimension and source_pattern must be supplied together")
    return {
        "case_id": source_case_id,
        "dimension": source_dimension,
        "pattern": source_pattern,
    }


def create(directory, *, experiment, account, platform, topic, variable,
           a, b, hypothesis, start, end, reviewer, confirmed,
           window="T+24H", definition="native_v1", primary="views_or_reads", interest="saves", today=None,
           min_primary_ratio=None, min_quality_per_hour_ratio=None, format="video",
           source_case_id=None, source_dimension=None, source_pattern=None):
    if format not in FORMATS:
        raise ValueError("unsupported experiment format")
    if not confirmed or not feedback.named_reviewer(reviewer):
        raise ValueError("named planning reviewer and confirmation required")
    for v in (experiment, account, platform, topic, definition):
        ops.slug(v)
    variables = VARIABLES if format == "video" else GRAPHIC_VARIABLES
    if variable not in variables:
        raise ValueError("only expression variables hook/title/cta allowed" if format == "video"
                         else "unsupported graphic experiment variable")
    if not all(text(v, 500) for v in (a, b, hypothesis)) or a.strip() == b.strip():
        raise ValueError("two distinct expressions and hypothesis required")
    begin, finish = date.fromisoformat(start), date.fromisoformat(end)
    now = today or datetime.now(timezone.utc).date()
    if begin < now or not 1 <= (finish - begin).days + 1 <= 28:
        raise ValueError("preregister before start; maximum 28 calendar days (UTC)")
    if window not in learning.WINDOW_HOURS or primary not in learning.METRICS or interest not in learning.RATE_METRICS or primary == interest:
        raise ValueError("invalid predeclared metric cohort")
    guardrails = guardrail_config(min_primary_ratio, min_quality_per_hour_ratio)
    source_link = _source_pattern_config(source_case_id, source_dimension, source_pattern)
    fingerprint = dna_hash(account, platform, format=format)
    content_format = "video" if format == "video" else graphic_content_format(platform)
    directory = ops.init(directory)
    record = {"schema": SCHEMA, "status": "PLANNED_NOT_AUTHORIZED", "experiment_id": experiment,
              "account": account, "platform": platform, "format": format, "content_format": content_format,
              "topic": topic, "variable": variable,
              "arms": {"a": a, "b": b}, "hypothesis": hypothesis, "start_utc": start, "end_utc": end,
              "window": window, "definition": definition, "primary": primary, "interest": interest,
              "reviewer": reviewer, "dna_sha256": fingerprint, "minimum_valid_per_arm": 5,
              "guardrails": guardrails,
              "publish_authorized": False, "dna_changed": False}
    if source_link is not None:
        record["source_pattern"] = source_link
    path = ops.safe_file(directory, "experiment-" + experiment + ".json")
    with path.open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return record


def review(directory, metrics, *, experiment, reviewer, confirmed):
    if not confirmed or not feedback.named_reviewer(reviewer):
        raise ValueError("named review and confirmation required")
    directory, metrics = ops.local_dir(directory), ops.local_dir(metrics)
    ops.slug(experiment)
    raw, plan = feedback.read_local_json(ops.safe_file(directory, "experiment-" + experiment + ".json"))
    fmt = plan.get("format") if isinstance(plan, dict) else None
    if fmt not in FORMATS:
        fmt = "video"
    variables = VARIABLES if fmt == "video" else GRAPHIC_VARIABLES
    content_format = "video" if fmt == "video" else (
        plan.get("content_format") or graphic_content_format(plan.get("platform", ""))
    )
    if (not isinstance(plan, dict) or plan.get("schema") != SCHEMA or plan.get("experiment_id") != experiment
            or plan.get("status") != "PLANNED_NOT_AUTHORIZED" or plan.get("publish_authorized") is not False
            or plan.get("dna_changed") is not False or plan.get("variable") not in variables
            or (plan.get("format") or "video") != fmt or content_format not in ops.FORMATS):
        raise ValueError("invalid local experiment plan")
    if dna_hash(plan["account"], plan["platform"], format=fmt) != plan["dna_sha256"]:
        raise ValueError("account DNA changed; plan stale")
    begin, end = date.fromisoformat(plan["start_utc"]), date.fromisoformat(plan["end_utc"])
    if not 1 <= (end - begin).days + 1 <= 28:
        raise ValueError("invalid plan period")
    mapping = feedback.read_links(directory, experiment, plan["variable"])
    index_path = ops.safe_file(metrics, "content-index.csv")
    snapshot_path = ops.safe_file(metrics, "metric-snapshots.csv")
    records = learning._load(index_path, learning.INDEX_COLUMNS)
    for key in mapping:
        matches = [r for r in records if (r["content_id"], r["post_url"]) == key]
        if len(matches) != 1:
            raise ValueError("assignment must match one actual publication record")
        row = matches[0]
        published = learning._date(row["published_at"])
        if (row["platform"], row["account_alias"], row["content_format"], row["topic_cluster"], row["experiment_id"]) != (plan["platform"], plan["account"], content_format, plan["topic"], experiment):
            raise ValueError("assignment outside plan cohort")
        if (row["publish_status"] not in learning.VALID_STATUS or not published
                or not begin <= published.astimezone(timezone.utc).date() <= end):
            raise ValueError("assignment outside publication period")
    before = digest(index_path.read_bytes() + snapshot_path.read_bytes())
    result = feedback.review(directory, metrics, experiment=experiment, variable=plan["variable"],
                             platform=plan["platform"], account=plan["account"], content_format=content_format,
                             topic=plan["topic"], window=plan["window"], definition=plan["definition"],
                             primary=plan["primary"], interest=plan["interest"])
    if result["input_sha256"] != before or before != digest(index_path.read_bytes() + snapshot_path.read_bytes()):
        raise ValueError("metrics changed during review")
    if dna_hash(plan["account"], plan["platform"], format=fmt) != plan["dna_sha256"] or ops.safe_file(directory, "experiment-" + experiment + ".json").read_bytes() != raw:
        raise ValueError("DNA or plan changed during review")
    groups = {g["variant"]: g for g in result["groups"]}
    eligible = result["status"] == "DESCRIPTIVE_ONLY" and set(groups) == {"a", "b"}
    priority = None
    if eligible:
        av, bv = (groups[k]["median_interest_per_1000_post"] for k in ("a", "b"))
        if av != bv:
            priority = "a" if av > bv else "b"
    guardrails = evaluate_guardrails(plan.get("guardrails", {}), groups)
    # This is only a triage decision: no automatic winner or DNA change.
    followup = ("FOUNDER_STRATEGY_REVIEW_REQUIRED" if priority == "a" or
                (priority == "b" and guardrails["status"] == "PASS") else
                "HOLD_FOR_GUARDRAIL_OR_MORE_DATA")
    report = {"schema": "contentops.bounded-experiment-review/v1", "experiment_id": experiment,
              "format": fmt, "status": result["status"], "plan_sha256": digest(raw), "dna_sha256": plan["dna_sha256"],
              "input_sha256": before, "assignment_sha256": result["assignment_sha256"],
              "reviewer": reviewer, "observed_priority": priority, "groups": result["groups"],
              "guardrails": guardrails, "next_action": followup, "dna_changed": False,
              "publish_authorized": False, "finding": "Observational, not randomized or causal; no automatic policy update."}
    if isinstance(plan.get("source_pattern"), dict):
        report["source_pattern"] = plan["source_pattern"]
    ops.write_atomic(directory, "experiment-" + experiment + "-review.json", json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("plan", "review"))
    p.add_argument("--data-dir", type=Path, default=ops.DEFAULT)
    p.add_argument("--metrics-dir", type=Path, default=learning.DEFAULT_DATA)
    p.add_argument("--experiment", required=True)
    for name in ("account", "platform", "topic", "variable", "a", "b", "hypothesis", "start", "end"):
        p.add_argument("--" + name)
    p.add_argument("--reviewer", required=True)
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--window", default="T+24H")
    p.add_argument("--definition", default="native_v1")
    p.add_argument("--primary", default="views_or_reads")
    p.add_argument("--interest", default="saves")
    p.add_argument("--format", choices=FORMATS, default="video")
    p.add_argument("--min-primary-ratio", type=float)
    p.add_argument("--min-quality-per-hour-ratio", type=float)
    p.add_argument("--source-case-id", default=None)
    p.add_argument("--source-dimension", default=None)
    p.add_argument("--source-pattern", default=None)
    args = p.parse_args(argv)
    try:
        if args.command == "plan":
            if not all(getattr(args, n) for n in ("account", "platform", "topic", "variable", "a", "b", "hypothesis", "start", "end")):
                raise ValueError("plan requires scope, two arms, hypothesis and UTC period")
            report = create(args.data_dir, **{n: getattr(args, n) for n in ("experiment", "account", "platform", "topic", "variable", "a", "b", "hypothesis", "start", "end", "reviewer", "window", "definition", "primary", "interest")}, confirmed=args.confirm, format=args.format, min_primary_ratio=args.min_primary_ratio,
                            min_quality_per_hour_ratio=args.min_quality_per_hour_ratio,
                            source_case_id=args.source_case_id, source_dimension=args.source_dimension,
                            source_pattern=args.source_pattern)
        else:
            if args.min_primary_ratio is not None or args.min_quality_per_hour_ratio is not None:
                raise ValueError("guardrails must be preregistered, not chosen during review")
            report = review(args.data_dir, args.metrics_dir, experiment=args.experiment, reviewer=args.reviewer, confirmed=args.confirm)
        print(report["status"])
        return 0
    except (ValueError, OSError, TypeError, KeyError) as exc:
        print("BLOCKED: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
