#!/usr/bin/env python3
"""Read and snapshot the unified project ledger (Issue #550 T4).

    python scripts/project_ledger.py show --project projects/<slug>
    python scripts/project_ledger.py events --project projects/<slug> [--limit 20]
    python scripts/project_ledger.py refresh --project projects/<slug> [--actor <name>]
    python scripts/project_ledger.py verify --project projects/<slug>

``show`` / ``events`` / ``verify`` are read-only: they derive the ledger from
``receipts/`` and never write.  ``refresh`` snapshots the current view into
``ledger/ledger.json`` and appends one hash-chained checkpoint to
``ledger/events.jsonl``; every observed receipt version is archived under
``ledger/archive/<sha256>/`` so an overwritten receipt is kept, not lost.

Exit codes: 0 ok, 4 blocked (bad project / refused ledger operation), 1 verify
found problems.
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

from contentops.ledger import (  # noqa: E402
    LedgerError,
    build_ledger,
    read_events,
    refresh_ledger,
    verify_ledger,
)
from contentops.paths import trusted_project_root  # noqa: E402


def _emit(payload: dict, as_json: bool, text: str) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(text)


def _resolve(value: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    candidate = candidate.resolve()
    if not candidate.is_dir():
        raise LedgerError("PROJECT_MISSING", f"{value} is not a directory")
    if (ROOT not in candidate.parents
            and trusted_project_root(candidate, ROOT) is None):
        raise LedgerError("PROJECT_OUTSIDE_REPO",
                          "the ledger only reads projects inside the repository "
                          "or the configured workspace root")
    return candidate


def _label(project: Path) -> str:
    try:
        return project.relative_to(ROOT).as_posix()
    except ValueError:
        return project.name


def _render_ledger(ledger: dict) -> str:
    lines = [f"project    {ledger['project']} ({ledger['format']})",
             f"ledger     head {ledger['head_sha256'][:12]} · "
             f"events {ledger['events'].get('count')} · "
             f"production_ready {ledger['production_ready']}",
             f"review     {ledger['human_review']['state']} "
             f"(decision {ledger['human_review']['decision']}, "
             f"reviewer {ledger['human_review']['reviewer']})",
             f"cost       calls {ledger['cost']['external_provider_calls']} · "
             f"{ledger['cost']['external_cost']} {ledger['cost']['currency']}"]
    for name, stage in ledger["stages"].items():
        receipts = ", ".join(stage["receipts"]) or "-"
        lines.append(f"  {name:12s} {str(stage['state']):24s} ok={stage['ok']}  {receipts}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (("show", "print the current ledger (read-only)"),
                            ("events", "print the append-only event log (read-only)"),
                            ("refresh", "snapshot the ledger and append a checkpoint"),
                            ("verify", "check the event chain, ledger head and archive")):
        command = sub.add_parser(name, help=help_text)
        command.add_argument("--project", required=True)
        command.add_argument("--json", action="store_true")
        if name == "events":
            command.add_argument("--limit", type=int, default=20)
        if name == "refresh":
            command.add_argument("--actor", default="project_ledger")
            command.add_argument("--command", dest="command_name", default="refresh")
    args = parser.parse_args(argv)

    try:
        project = _resolve(args.project)
        if args.command == "show":
            ledger = build_ledger(project, root=ROOT)
            _emit(ledger, args.json, _render_ledger(ledger))
            return 0
        if args.command == "events":
            events = read_events(project)
            if args.limit and args.limit > 0:
                events = events[-args.limit:]
            payload = {"schema": "contentops.ledger-event-list/v1",
                       "project": _label(project), "events": events}
            lines = [f"events     {len(events)}"]
            for event in events:
                lines.append(f"  {event.get('seq'):>4} {event.get('at')} "
                             f"{event.get('kind'):18s} {event.get('actor')} · "
                             f"{event.get('summary')}")
            _emit(payload, args.json, "\n".join(lines))
            return 0
        if args.command == "refresh":
            result = refresh_ledger(project, root=ROOT, actor=args.actor,
                                    command=args.command_name)
            checkpoint = result["checkpoint"]
            text = (f"ledger     head {result['ledger']['head_sha256'][:12]} · "
                    f"checkpoint {'appended seq ' + str(checkpoint.get('seq')) if checkpoint['appended'] else 'unchanged'}"
                    f" · archived {len(checkpoint['archived'])} new · "
                    f"changed {len(checkpoint['changed'])}")
            _emit({"schema": "contentops.ledger-refresh/v1",
                   "project": _label(project), **result}, args.json, text)
            return 0
        result = verify_ledger(project, root=ROOT)
        lines = [f"verify     {'OK' if result['ok'] else 'PROBLEMS'} · "
                 f"events {result['events']['count']} · "
                 f"ledger head {result['ledger']['head_sha256'][:12]}"]
        lines += [f"  - {problem}" for problem in result["problems"]]
        _emit(result, args.json, "\n".join(lines))
        return 0 if result["ok"] else 1
    except LedgerError as exc:
        print(json.dumps({"ok": False, "error": exc.code, "detail": exc.detail},
                         ensure_ascii=False, indent=2))
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
