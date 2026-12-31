#!/usr/bin/env python3
"""Workbench Project Host CLI — one validated command surface for CLI, web and agents.

    python scripts/workbench.py list
    python scripts/workbench.py status  <project>
    python scripts/workbench.py plan    <project>            # dry-run, plan-first
    python scripts/workbench.py validate <project>
    python scripts/workbench.py ledger  <project> [--events N]
    python scripts/workbench.py review  <project>
    python scripts/workbench.py compliance <project>        # T8 compliance gate (read-only)
    python scripts/workbench.py materials  <project>        # T7 material-needs preview (dry-run)
    python scripts/workbench.py rights     <project>        # T7 evidence/rights ledger (read-only)
    python scripts/workbench.py run-stage <project> --stage produce-video [--dry-run]
    python scripts/workbench.py advance <project> [--dry-run]
    python scripts/workbench.py approve <project> --reviewer "<name>" --confirm --score hook=4
    python scripts/workbench.py reject  <project> --reviewer "<name>" --reason "..." --confirm
    python scripts/workbench.py serve [--port 8790] [--token <token>]

Every write command returns an operation receipt (``contentops.operation-receipt/v1``)
and appends a hash-chained ledger event.  ``approve`` / ``reject`` are a named
human signature: the CLI is the human instrument, the Host refuses any
non-human actor, and an agent has no approval route.  Nothing here publishes.

Exit codes: 0 ok, 4 refused / blocked / failed command.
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

from contentops.ledger import read_events  # noqa: E402
from contentops.workbench.host import (  # noqa: E402
    ACTOR_AGENT,
    ACTOR_HUMAN,
    HostError,
    ProjectHost,
)


def _emit(payload: dict, as_json: bool, text: str) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(text)


def _parse_scores(pairs) -> dict:
    scores = {}
    for item in pairs or []:
        if "=" not in item:
            raise HostError("SCORE_INVALID", f"--score expects key=value, got {item!r}")
        key, _, value = item.partition("=")
        key = key.strip()
        if not key:
            raise HostError("SCORE_INVALID", f"--score expects key=value, got {item!r}")
        raw = value.strip()
        try:
            scores[key] = int(raw)
        except ValueError:
            try:
                scores[key] = float(raw)
            except ValueError:
                scores[key] = raw
    return scores


def _write_exit(result: dict) -> int:
    return 0 if result.get("status") == "OK" or result.get("ok") is True else 4


def _render_write(result: dict) -> str:
    lines = [f"command    {result.get('command')} -> {result.get('status')}"]
    if result.get("stage"):
        lines.append(f"stage      {result.get('stage')}")
    if result.get("error"):
        lines.append(f"refused    {result['error']['code']}: {result['error']['detail']}")
    if result.get("advanced") is not None:
        lines.append(f"advanced   {result.get('advanced')}")
    if result.get("waiting_on"):
        lines.append(f"waiting_on {result.get('waiting_on')}")
    if result.get("decision"):
        lines.append(f"decision   {result.get('decision')} by {result.get('reviewer')}")
    receipt = result.get("operation_receipt")
    if isinstance(receipt, dict):
        lines.append(f"receipt    {receipt.get('receipt')} sha {str(receipt.get('receipt_sha256'))[:12]}")
    return "\n".join(lines)


def _render_status(status: dict) -> str:
    lines = [f"project    {status['project']} ({status['format']})",
             f"waiting_on {status['waiting_on']}",
             f"review     {status['human_review']['state']} approved={status['human_review']['approved']}",
             f"ledger     head {status['ledger']['head_sha256'][:12]} · events "
             f"{(status['ledger']['events'] or {}).get('count')}"]
    for name, stage in status["stages"].items():
        lines.append(f"  {name:12s} {str(stage['state']):24s} ok={stage['ok']}")
    return "\n".join(lines)


def _render_list(payload: dict) -> str:
    lines = [f"projects   {payload['count']}"]
    for item in payload["projects"]:
        lines.append(f"  {item['project']:58s} {item['format']:12s} "
                     f"waiting={item['waiting_on']:16s} review={item['human_review']}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    listing = sub.add_parser("list", help="list projects with their state (read-only)")
    listing.add_argument("--json", action="store_true")

    for name in ("status", "plan", "validate", "review", "compliance", "materials", "rights"):
        command = sub.add_parser(name, help=f"{name} one project (read-only)")
        command.add_argument("project")
        command.add_argument("--json", action="store_true")

    ledger = sub.add_parser("ledger", help="print the unified ledger (read-only)")
    ledger.add_argument("project")
    ledger.add_argument("--events", type=int, default=0, help="also print the last N events")
    ledger.add_argument("--json", action="store_true")

    run = sub.add_parser("run-stage", help="run one allowlisted stage, gated")
    run.add_argument("project")
    run.add_argument("--stage", required=True)
    run.add_argument("--dry-run", action="store_true", help="print the argv only; never execute")
    run.add_argument("--actor", default=ACTOR_AGENT)
    run.add_argument("--actor-name", default="claude-code")
    run.add_argument("--timeout", type=int, default=1800)
    run.add_argument("--json", action="store_true")

    advance = sub.add_parser("advance", help="run the next pending stage, gated")
    advance.add_argument("project")
    advance.add_argument("--dry-run", action="store_true")
    advance.add_argument("--actor", default=ACTOR_AGENT)
    advance.add_argument("--actor-name", default="claude-code")
    advance.add_argument("--timeout", type=int, default=1800)
    advance.add_argument("--json", action="store_true")

    approve = sub.add_parser("approve", help="human signature: APPROVE the pending review")
    approve.add_argument("project")
    approve.add_argument("--reviewer", required=True, help="named human signing the review")
    approve.add_argument("--score", action="append", default=[], metavar="KEY=VALUE")
    approve.add_argument("--note", default="")
    approve.add_argument("--confirm", action="store_true",
                         help="explicit confirmation of the human signature")
    approve.add_argument("--json", action="store_true")

    reject = sub.add_parser("reject", help="human signature: REJECT the pending review")
    reject.add_argument("project")
    reject.add_argument("--reviewer", required=True, help="named human signing the review")
    reject.add_argument("--reason", required=True)
    reject.add_argument("--score", action="append", default=[], metavar="KEY=VALUE")
    reject.add_argument("--note", default="")
    reject.add_argument("--confirm", action="store_true",
                        help="explicit confirmation of the human signature")
    reject.add_argument("--json", action="store_true")

    serve = sub.add_parser("serve", help="serve the loopback web workbench (127.0.0.1 only)")
    serve.add_argument("--port", type=int, default=8790)
    serve.add_argument("--token", help="fixed access token (default: random per start)")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    host = ProjectHost(ROOT)
    try:
        if args.command == "list":
            payload = host.list_projects()
            _emit(payload, args.json, _render_list(payload))
            return 0
        if args.command == "status":
            payload = host.project_status(args.project)
            _emit(payload, args.json, _render_status(payload))
            return 0
        if args.command == "plan":
            payload = host.plan(args.project)
            text = [f"project    {payload['project']} ({payload['format']})",
                    f"waiting_on {payload['waiting_on']}",
                    "dry_run    true (plan-first: nothing executed)"]
            for step in payload["steps"]:
                mark = "human" if not step["runnable"] else (
                    "ready" if step["ready"] else "pending")
                blocked = payload["blockers"].get(step["id"]) or []
                suffix = f"  BLOCKED:{blocked[0]['code']}" if blocked else ""
                text.append(f"  {step['id']:18s} {mark:8s} {' '.join(step['argv'])}{suffix}")
            _emit(payload, args.json, "\n".join(text))
            return 0
        if args.command == "validate":
            payload = host.validate(args.project)
            text = [f"validate   {'OK' if payload['ok'] else 'PROBLEMS'} · "
                    f"receipts {payload['checked']['receipts']} · "
                    f"operations {payload['checked']['operations']} · "
                    f"events {payload['checked']['events']}"]
            text += [f"  - {problem}" for problem in payload["problems"]]
            if payload["unregistered"]:
                text.append("  unregistered: " + ", ".join(payload["unregistered"]))
            _emit(payload, args.json, "\n".join(text))
            return 0 if payload["ok"] else 1
        if args.command == "review":
            payload = host.review(args.project)
            text = [f"review     {payload['state']} (decision {payload.get('decision')}, "
                    f"reviewer {payload.get('reviewer')})",
                    f"video      {payload['video_target']} current={payload['video_current']}",
                    f"evidence   current={payload['quality_evidence_current']}",
                    f"approved   {payload['approved']} ({payload['reason']})",
                    f"can_sign   {payload['can_sign']}"]
            text += [f"  blocker {item['code']}: {item['detail']}" for item in payload["blockers"]]
            _emit(payload, args.json, "\n".join(text))
            return 0
        if args.command == "compliance":
            payload = host.compliance(args.project)
            text = [f"project    {payload['project']} (scoped={payload['scoped']})",
                    f"state      {payload['state']}"]
            for step in payload["steps"]:
                text.append(f"  [{'PASS' if step['ok'] else 'FAIL'}] {step['step']}")
                text += [f"      - {blocker}" for blocker in step["blockers"][:6]]
            _emit(payload, args.json, "\n".join(text))
            return 0 if payload["ok"] else 1
        if args.command == "materials":
            payload = host.materials(args.project)
            doc = payload.get("generated") or {}
            text = [f"project    {payload['project']}",
                    f"plan       present={payload['plan_present']} valid={payload['plan_valid']}",
                    f"preview    {len(doc.get('beats') or [])} beat(s) from {doc.get('source')}"
                    if doc else f"error      {payload.get('error')}"]
            _emit(payload, args.json, "\n".join(text))
            return 0
        if args.command == "rights":
            payload = host.evidence_rights(args.project)
            summary = payload.get("summary") or {}
            text = [f"project    {payload['project']}",
                    f"result     {'OK' if payload['ok'] else 'PROBLEMS'}",
                    f"assets     {summary.get('assets')} (evidence-capable "
                    f"{summary.get('evidence_capable_assets')}, generated {summary.get('generated_assets')}, "
                    f"simulated {summary.get('simulated_recording_assets')})",
                    f"claims     {summary.get('claims')} (disclosure-only "
                    f"{summary.get('disclosure_only_claims')})"]
            text += [f"  - {problem}" for problem in (payload.get("problems") or [])[:20]]
            _emit(payload, args.json, "\n".join(text))
            return 0 if payload["ok"] else 1
        if args.command == "ledger":
            payload = host.ledger(args.project)
            text = [f"project    {payload['project']} ({payload['format']})",
                    f"ledger     head {payload['head_sha256'][:12]} · "
                    f"events {payload['events'].get('count')}",
                    f"review     {payload['human_review']['state']} "
                    f"approved={payload['human_review']['approved']}"]
            for name, stage in payload["stages"].items():
                text.append(f"  {name:12s} {str(stage['state']):24s} ok={stage['ok']}  "
                            + (", ".join(stage["receipts"]) or "-"))
            if args.events:
                project_path = Path(args.project)
                if not project_path.is_absolute():
                    project_path = ROOT / project_path
                events = read_events(project_path)[-args.events:]
                text.append("events:")
                for event in events:
                    text.append(f"  {event.get('seq'):>4} {event.get('at')} "
                                f"{event.get('kind'):18s} {event.get('summary')}")
                payload = {**payload, "recent_events": events}
            _emit(payload, args.json, "\n".join(text))
            return 0
        if args.command == "run-stage":
            result = host.run_stage(args.project, args.stage, actor_kind=args.actor,
                                    actor_name=args.actor_name, execute=not args.dry_run,
                                    timeout=args.timeout)
            _emit(result, args.json, _render_write(result))
            return _write_exit(result)
        if args.command == "advance":
            result = host.advance(args.project, actor_kind=args.actor,
                                  actor_name=args.actor_name,
                                  execute=not args.dry_run, timeout=args.timeout)
            _emit(result, args.json, _render_write(result))
            return _write_exit(result)
        if args.command in ("approve", "reject"):
            scores = _parse_scores(args.score)
            if args.command == "approve":
                result = host.approve(args.project, reviewer=args.reviewer,
                                      scores=scores, note=args.note,
                                      confirm=args.confirm, actor_kind=ACTOR_HUMAN,
                                      actor_name=args.reviewer)
            else:
                result = host.reject(args.project, reviewer=args.reviewer,
                                     reason=args.reason, scores=scores or None,
                                     note=args.note, confirm=args.confirm,
                                     actor_kind=ACTOR_HUMAN, actor_name=args.reviewer)
            _emit(result, args.json, _render_write(result))
            return _write_exit(result)
        if args.command == "serve":
            from contentops.workbench import web
            return web.serve(host, port=args.port, token=args.token)
    except HostError as exc:
        print(json.dumps({"ok": False, "error": exc.code, "detail": exc.detail},
                         ensure_ascii=False, indent=2))
        return 4
    return 4


if __name__ == "__main__":
    raise SystemExit(main())
