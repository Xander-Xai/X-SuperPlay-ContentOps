#!/usr/bin/env python3
"""The X daily-ops console.

One command surface over :mod:`contentops.workflow.x_daily`. It answers "where
does today stand, and what is the one next thing to do"; grades, packages and
records through the existing editorial gate; and appends observed metrics. It
never publishes, never calls the X API and never estimates a number.

Usage
-----
    python scripts/x_daily.py status
    python scripts/x_daily.py status --project projects/x-growth-en --json
    python scripts/x_daily.py review --id 20261030-001
    python scripts/x_daily.py package --id 20261030-001
    python scripts/x_daily.py publish --id 20261030-001 \
        --url https://x.com/<handle>/status/<id> --reviewer <name>
    python scripts/x_daily.py metrics --id 20261030-001 --age-window T+24H \
        --source x_analytics --impressions 1200 --likes 12
    python scripts/x_daily.py discover --editorial-dir <workspace>
    python scripts/x_daily.py start-topic --project <project> --topic <topic> \
        --candidate-id <editorial-candidate> --source-url <url>

Exit codes: 0 pass, 1 refusal, 2 misuse.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.workflow import x_daily  # noqa: E402

EXIT_PASS, EXIT_REFUSED, EXIT_MISUSE = 0, 1, 2


def _print_status(state: Dict[str, Any]) -> None:
    print(f"X daily status  {state['as_of']}  ({state['account_slug']})")
    source = state.get("data_source") or {}
    print(f"  source    : {source.get('kind', 'unknown')}  "
          f"(real_operating_queue={str(bool(source.get('is_real_operating_queue'))).lower()})")
    print(f"  project   : {state.get('project', 'unknown')}")
    print(f"  workspace : {state['workspace']['state']}"
          + (f" [{state['workspace']['code']}]" if state['workspace'].get('code') else ""))
    budget = state["budget"]
    print(f"  budget    : {budget.get('originals_per_day_target')} original(s)/day, "
          f"{budget.get('minutes_per_original_post')} min each, "
          f"cap {budget.get('max_original_posts_per_day')}")
    counts = ", ".join(f"{name} {len(ids)}" for name, ids in sorted(state["drafts"].items()))
    print(f"  drafts    : {counts or 'none'}")
    queue = state.get("queue") or {}
    print(f"  queue     : {len(queue.get('pending_drafts') or [])} pending draft(s), "
          f"{len(queue.get('pending_publish_urls') or [])} pending URL(s), "
          f"{len(queue.get('pending_metrics') or [])} pending metric(s), "
          f"{queue.get('candidates', 0)} candidate(s)")
    print(f"  awaiting  : {len(state['pending_publish_url'])} publication URL(s)")
    metrics = state["metrics"]["summary"]
    print(f"  metrics   : {metrics['due_missing_total']} window(s) due with no observation")
    missing = state.get("missing_inputs") or []
    print("  missing   : " + (", ".join(item.get("code", "?") for item in missing)
                              if missing else "none"))
    action = state["next_action"]
    print(f"  next      : {action['action']}"
          + (f" {action['content_id']}" if action.get("content_id") else ""))
    print(f"              {action['why']}")
    print(f"              {action['command']}")


def _print_review(review: Dict[str, Any]) -> None:
    print(f"{review['content_id']}  {review['verdict']}  ({review['post_schema']}, "
          f"{review['post_status']})")
    if not review["issues"]:
        print("  no open findings")
    for issue in review["issues"]:
        print(f"  {issue['code']}: {issue['detail']}")


def _print_package(package: Dict[str, Any]) -> None:
    inner = package["package"]
    print(f"{package['content_id']}  {package['status']}  (manual publish)")
    for part in inner.get("parts") or []:
        print(f"  [{part.get('length')}] {part.get('text')}")
    print(f"  receipt: {inner.get('receipt')}")


def _build_metrics(args: argparse.Namespace) -> Dict[str, Any]:
    observed: Dict[str, Any] = {}
    for name in x_daily.OBSERVABLE_METRICS:
        value = getattr(args, name.replace("-", "_"), None)
        if value is not None:
            observed[name] = value
    return observed


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("status", "discover", "start-topic", "draft", "reply",
                                            "review", "package", "publish", "metrics"))
    parser.add_argument("--root", help="repository root (defaults to this checkout)")
    parser.add_argument("--project", help="X project directory")
    parser.add_argument("--topic", help="user-approved topic for start-topic")
    parser.add_argument("--candidate-id", default="",
                        help="Editorial Ops candidate id preserved in the ContentIntent")
    parser.add_argument("--content-angle", default="",
                        help="editorial angle/hook preserved in the ContentIntent")
    parser.add_argument("--source-url", action="append", default=[],
                        help="source link preserved in the ContentIntent (repeatable)")
    parser.add_argument("--id", dest="content_id", help="content id, e.g. 20261030-001")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--url", help="the real x.com/<handle>/status/<id> URL")
    parser.add_argument("--reviewer", help="who confirmed the publication")
    parser.add_argument("--opinion", help="their note, recorded verbatim")
    parser.add_argument("--editorial-dir", help="a directory scripts/editorial_ops can plan")
    parser.add_argument("--trendradar-db",
                        help="a local TrendRadar day file or deployment directory "
                             "(defaults to TRENDRADAR_DB_PATH or .runtime/trendradar)")
    parser.add_argument("--angle", help="the one content angle for the topic")
    parser.add_argument("--post-format", default="text", help="text, image or thread")
    parser.add_argument("--language", help="post language (defaults to the account)")
    parser.add_argument("--text", help="the operator's own advisory reply text")
    parser.add_argument("--source-text", help="the post a reply answers")
    parser.add_argument("--evidence",
                        help="the observation backing a first-person claim in a reply")
    parser.add_argument("--age-window", help="T+2H, T+24H, T+72H or T+7D")
    parser.add_argument("--source", help="where the observed numbers came from")
    parser.add_argument("--observed-at", help="ISO-8601 observation time (defaults to now)")
    parser.add_argument("--missing-reason", help="why a metric is unobserved")
    for name in x_daily.OBSERVABLE_METRICS:
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=None,
                            help="observed %s (omit if unobserved)" % name)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else ROOT
    project = Path(args.project) if args.project else None
    try:
        if args.command == "status":
            result = x_daily.today_status(
                root, project,
                editorial_dir=Path(args.editorial_dir) if args.editorial_dir else None,
                trendradar_db=args.trendradar_db or x_daily.default_trendradar_db(root))
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                _print_status(result)
            return EXIT_PASS
        if args.command == "draft":
            started = x_daily.start_topic(
                root, project, args.topic,
                route_mode="HOTSPOT_DISCOVERY" if args.candidate_id else "USER_TOPIC",
                candidate_id=args.candidate_id or None, content_angle=args.angle or args.content_angle,
                sources=args.source_url)
            result = x_daily.draft_post(
                root, project, started["intent"],
                post_format=args.post_format or "text",
                language=args.language or "", content_id=args.content_id)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return EXIT_PASS
        if args.command == "reply":
            result = x_daily.draft_reply(
                root, project, args.text, source_text=args.source_text or "",
                language=args.language, evidence=args.evidence or "")
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return EXIT_PASS
        if args.command == "review":
            result = x_daily.review_post(root, project, args.content_id)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                _print_review(result)
            return EXIT_PASS
        if args.command == "package":
            result = x_daily.package_post(root, project, args.content_id)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                _print_package(result)
            return EXIT_PASS
        if args.command == "publish":
            result = x_daily.record_publish(
                root, project, args.content_id, args.url,
                reviewer=args.reviewer, opinion=args.opinion)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return EXIT_PASS
        if args.command == "metrics":
            result = x_daily.ingest_metrics(
                root, project, args.content_id, _build_metrics(args),
                age_window=args.age_window, observed_at=args.observed_at,
                metric_source=args.source, missing_reason=args.missing_reason)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return EXIT_PASS
        if args.command == "discover":
            directory = Path(args.editorial_dir) if args.editorial_dir else None
            project = Path(args.project) if args.project else None
            result = x_daily._discovery(
                root, directory, project=project,
                trendradar_db=args.trendradar_db or x_daily.default_trendradar_db(root))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return EXIT_PASS if result.get("available") else EXIT_REFUSED
        if args.command == "start-topic":
            result = x_daily.start_topic(
                root, project, args.topic, route_mode="USER_TOPIC",
                candidate_id=args.candidate_id.strip() or None,
                content_angle=args.content_angle.strip() or None,
                sources=list(args.source_url or []))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return EXIT_PASS
    except x_daily.XDailyError as exc:
        payload = {"error": exc.code, "detail": exc.detail}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"REFUSED {exc.code}: {exc.detail}", file=sys.stderr)
        return EXIT_REFUSED
    parser.error(f"unknown command {args.command!r}")
    return EXIT_MISUSE


if __name__ == "__main__":
    sys.exit(main())
