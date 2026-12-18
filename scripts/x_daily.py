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
    python scripts/x_daily.py longform --format article --topic "A reader's real question"
    python scripts/x_daily.py review --id 20261030-001
    python scripts/x_daily.py package --id 20261030-001
    python scripts/x_daily.py publish --id 20261030-001 \
        --url https://x.com/<handle>/status/<id> --reviewer <name>
    python scripts/x_daily.py metrics --id 20261030-001 --age-window T+24H \
        --source x_analytics --impressions 1200 --likes 12
    python scripts/x_daily.py discover --editorial-dir <workspace>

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

from contentops.publish.x_formats import LONG_FORM_FORMATS  # noqa: E402
from contentops.workflow import x_daily  # noqa: E402

EXIT_PASS, EXIT_REFUSED, EXIT_MISUSE = 0, 1, 2


def _print_status(state: Dict[str, Any]) -> None:
    print(f"X daily status  {state['as_of']}  ({state['account_slug']})")
    print(f"  workspace : {state['workspace']['state']}"
          + (f" [{state['workspace']['code']}]" if state['workspace'].get('code') else ""))
    budget = state["budget"]
    print(f"  budget    : {budget.get('originals_per_day_target')} original(s)/day, "
          f"{budget.get('minutes_per_original_post')} min each, "
          f"cap {budget.get('max_original_posts_per_day')}")
    counts = ", ".join(f"{name} {len(ids)}" for name, ids in sorted(state["drafts"].items()))
    print(f"  drafts    : {counts or 'none'}")
    formats = ", ".join(fmt["label"] for fmt in state["longform_formats"])
    print(f"  long form : {formats} (local preparation; editor confirmation separate)")
    for item in state.get("draft_grades") or []:
        if item.get("delivery_verdict") and item["delivery_verdict"] != "PUBLICATION_ALREADY_REPORTED":
            print(f"              {item['content_id']} {item['post_format']}: {item['delivery_verdict']}")
    queue = state.get("queue") or {}
    print(f"  queue     : {len(queue.get('pending_drafts') or [])} pending draft(s), "
          f"{len(queue.get('pending_publish_urls') or [])} pending URL(s), "
          f"{len(queue.get('pending_metrics') or [])} pending metric(s), "
          f"{len(queue.get('pending_observations') or [])} awaiting sourced publication time(s), "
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
    if review.get("delivery_verdict"):
        print(f"  delivery: {review['delivery_verdict']}")
    if not review["issues"]:
        print("  no open findings")
    for issue in review["issues"]:
        print(f"  {issue['code']}: {issue['detail']}")


def _print_package(package: Dict[str, Any]) -> None:
    print(f"{package['content_id']}  {package['status']}  (manual publish)")
    if package.get("format") in LONG_FORM_FORMATS:
        print(f"  receipt: {package['receipt']}")
        if package.get("portable_path"):
            print(f"  manual copy and media: {package['portable_path']}")
        return
    inner = package["package"]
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
    parser.add_argument("command", choices=("status", "longform", "review", "package", "publish",
                                            "metrics", "discover", "select", "resume"))
    parser.add_argument("--root", help="repository root (defaults to this checkout)")
    parser.add_argument("--project", help="X project directory")
    parser.add_argument("--id", dest="content_id", help="content id, e.g. 20261030-001")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--format", dest="post_format", choices=LONG_FORM_FORMATS)
    parser.add_argument("--topic", help="the owner-selected topic for a new long form")
    parser.add_argument("--language", choices=("en", "zh"), default="en")
    parser.add_argument("--purpose", choices=("rewards_mainline", "general_writing"),
                        default="rewards_mainline")
    parser.add_argument("--original-input", default="", help="owner artifact reference")
    parser.add_argument("--declared-by", default="", help="who declared the owner artifact")
    parser.add_argument("--url", help="the real x.com/<handle>/status/<id> URL")
    parser.add_argument("--reviewer", help="who confirmed the publication")
    parser.add_argument("--opinion", help="their note, recorded verbatim")
    parser.add_argument("--candidate", help="a local Editorial Ops X candidate ID")
    parser.add_argument("--selected-by", default="", help="name of the human selecting a candidate")
    parser.add_argument("--confirm", action="store_true", help="confirm the human candidate selection")
    parser.add_argument("--editorial-dir", help="a directory scripts/editorial_ops can plan")
    parser.add_argument("--age-window", help="T+2H, T+24H, T+72H or T+7D")
    parser.add_argument("--source", help="where the observed numbers came from")
    parser.add_argument("--observed-at", help="actual ISO-8601 observation time; required for longforms")
    parser.add_argument("--published-at", help="actual published time with offset; first native observation only")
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
                editorial_dir=Path(args.editorial_dir) if args.editorial_dir else None)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                _print_status(result)
            return EXIT_PASS
        if args.command == "longform":
            result = x_daily.draft_long_form(
                root, project, args.topic, post_format=args.post_format,
                content_id=args.content_id, language=args.language, purpose=args.purpose,
                original_input=args.original_input, declared_by=args.declared_by)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(f"{result['content_id']}  {result['format']}  "
                      f"({result['delivery_verdict']})")
                print(result["next"])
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
                published_at=args.published_at, metric_source=args.source,
                missing_reason=args.missing_reason)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return EXIT_PASS
        if args.command in {"select", "resume"}:
            if not args.editorial_dir:
                parser.error("select and resume require --editorial-dir")
            result = x_daily.select_editorial_candidate(
                root, project, Path(args.editorial_dir), args.candidate,
                selected_by=args.selected_by, confirm=args.confirm,
                resume=args.command == "resume")
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return EXIT_PASS
        if args.command == "discover":
            directory = Path(args.editorial_dir) if args.editorial_dir else None
            project = Path(args.project) if args.project else None
            result = x_daily._discovery(root, directory, project=project)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return EXIT_PASS if result.get("available") else EXIT_REFUSED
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
