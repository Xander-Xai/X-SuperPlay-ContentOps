#!/usr/bin/env python3
"""Local X writing-experience ledger: record cases, merge experience, retrieve.

Offline only. It reads and writes JSON in an operator-supplied private
directory, performs no network call and no platform action, and never
publishes. ``feedback`` joins the ledger to the existing ``posts.csv`` and
``x-metric-snapshots.csv`` contract; it copies no metric table.
See ``src/contentops/x/experience.py`` for the contract.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.x import experience  # noqa: E402

DEFAULT = ROOT / ".local" / "x-learning"


def _payload(path: Path) -> dict:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise experience.LedgerBlocked("INPUT_SCHEMA", f"{path} must contain one JSON object")
    return document


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="create the ledger files once")
    init.add_argument("--data-dir", type=Path, default=DEFAULT)

    case = commands.add_parser("record-case", help="record one observed case")
    case.add_argument("--data-dir", type=Path, default=DEFAULT)
    case.add_argument("--case", type=Path, required=True)
    case.add_argument("--reviewer", required=True)
    case.add_argument("--confirm", action="store_true")

    exp = commands.add_parser("record-experience", help="create or merge one experience")
    exp.add_argument("--data-dir", type=Path, default=DEFAULT)
    exp.add_argument("--experience", type=Path, required=True)
    exp.add_argument("--reviewer", required=True)
    exp.add_argument("--confirm", action="store_true")

    link = commands.add_parser("link-publication", help="attach a real published post")
    link.add_argument("--data-dir", type=Path, default=DEFAULT)
    link.add_argument("--metrics-dir", type=Path, required=True,
                      help="directory holding the existing posts.csv publication index")
    link.add_argument("--experience-id", required=True)
    link.add_argument("--content-id", required=True)
    link.add_argument("--status-url", required=True)
    link.add_argument("--experiment-variable", required=True)
    link.add_argument("--reviewer", required=True)
    link.add_argument("--ownership-attested", action="store_true",
                      help="the reviewer confirms this status URL is the owner's own post")
    link.add_argument("--mechanism-applied-attested", action="store_true",
                      help="the reviewer confirms the post actually applied this mechanism")
    link.add_argument("--confirm", action="store_true")

    stage = commands.add_parser("set-stage", help="change and record the evidence stage")
    stage.add_argument("--data-dir", type=Path, default=DEFAULT)
    stage.add_argument("--experience-id", required=True)
    stage.add_argument("--stage", required=True)
    stage.add_argument("--note", required=True)
    stage.add_argument("--reviewer", required=True)
    stage.add_argument("--confirm", action="store_true")

    search = commands.add_parser("search", help="retrieve relevant experiences")
    search.add_argument("--data-dir", type=Path, default=DEFAULT)
    search.add_argument("--topic", default="")
    search.add_argument("--audience", default="")
    search.add_argument("--language", default="", choices=("", "zh", "en", "mixed", "any"))
    search.add_argument("--purpose", default="")
    search.add_argument("--format", dest="post_format", default="", choices=("", *experience.POST_FORMATS))
    search.add_argument("--limit", type=int, default=3)
    search.add_argument("--include-paused", action="store_true")
    search.add_argument("--include-anti-pattern", action="store_true",
                        help="risk view only; anti-patterns are never positive advice")

    application = commands.add_parser(
        "record-application", help="record that an original draft used a retrieved experience")
    application.add_argument("--data-dir", type=Path, default=DEFAULT)
    application.add_argument("--application", type=Path, required=True)
    application.add_argument("--reviewer", required=True)
    application.add_argument("--confirm", action="store_true")

    digest = commands.add_parser("digest", help="regenerate the markdown digest")
    digest.add_argument("--data-dir", type=Path, default=DEFAULT)

    feedback = commands.add_parser(
        "feedback", help="join experiences to the existing same-age metric CSVs")
    feedback.add_argument("--data-dir", type=Path, default=DEFAULT)
    feedback.add_argument("--metrics-dir", type=Path, required=True,
                          help="directory holding posts.csv and x-metric-snapshots.csv")
    feedback.add_argument("--window", default="T+24H", choices=("T+24H", "T+72H", "T+7D"))
    feedback.add_argument("--experience-id", default="")
    feedback.add_argument("--reviewer", default="")

    verify = commands.add_parser("verify", help="read the ledger back and report")
    verify.add_argument("--data-dir", type=Path, default=DEFAULT)

    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            result = experience.init(args.data_dir)
        elif args.command == "record-case":
            result = experience.record_case(args.data_dir, _payload(args.case),
                                            reviewer=args.reviewer, confirmed=args.confirm)
        elif args.command == "record-experience":
            result = experience.record_experience(args.data_dir, _payload(args.experience),
                                                  reviewer=args.reviewer,
                                                  confirmed=args.confirm)
        elif args.command == "link-publication":
            result = experience.link_publication(
                args.data_dir, args.experience_id, content_id=args.content_id,
                status_url=args.status_url, experiment_variable=args.experiment_variable,
                reviewer=args.reviewer, confirmed=args.confirm,
                ownership_attested=args.ownership_attested,
                mechanism_applied_attested=args.mechanism_applied_attested,
                metrics_dir=args.metrics_dir)
        elif args.command == "set-stage":
            result = experience.set_stage(
                args.data_dir, args.experience_id, args.stage, note=args.note,
                reviewer=args.reviewer, confirmed=args.confirm)
        elif args.command == "search":
            result = experience.search(
                args.data_dir, topic=args.topic, audience=args.audience,
                language=args.language, purpose=args.purpose, post_format=args.post_format,
                                       limit=args.limit,
                include_paused=args.include_paused,
                include_anti_pattern=args.include_anti_pattern)
        elif args.command == "feedback":
            result = experience.feedback(
                args.data_dir, data_dir=args.metrics_dir, window=args.window,
                experience_id=args.experience_id, reviewer=args.reviewer)
        elif args.command == "record-application":
            result = experience.record_application(
                args.data_dir, _payload(args.application), reviewer=args.reviewer,
                confirmed=args.confirm)
        elif args.command == "digest":
            result = experience.digest(args.data_dir)
        else:
            result = experience.verify(args.data_dir)
    except (experience.LedgerBlocked, ValueError, OSError, json.JSONDecodeError) as exc:
        detail = str(exc) if isinstance(exc, experience.LedgerBlocked) else f"BLOCKED: {exc}"
        print(detail, file=sys.stderr)
        return 4
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 1 if args.command == "verify" and result["status"] != "VERIFIED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
