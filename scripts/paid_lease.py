#!/usr/bin/env python3
"""Inspect and recover durable paid-request reservations.

Every billable MiniMax call claims a :class:`PaidRequestLease` before it sends.
That record survives the process, so a crash can leave an identity blocked; this
console is the supported way to look at one and, deliberately, to resolve it.

It never calls a provider, never publishes and never spends. ``reconcile`` and
``claim`` demand a named operator, a reason and evidence because they are the
only paths that can make a paid identity re-issuable or mark an artifact as the
result of a request that may already have been billed.

Usage
-----
    python scripts/paid_lease.py list
    python scripts/paid_lease.py orphans
    python scripts/paid_lease.py status --key <request-key>
    python scripts/paid_lease.py orphan --key <key> --operator <name> \
        --reason "process died mid-call" --confirm
    python scripts/paid_lease.py claim --key <key> --artifact <path.wav> \
        --operator <name> --reason "verified the paid file" --confirm
    python scripts/paid_lease.py reconcile --key <key> --operator <name> \
        --reason "no task on the account" \
        --evidence "no matching T2A task; balance snapshot unchanged" \
        --evidence-source "provider console, 2026-12-12" \
        --confirm

Exit codes: 0 done, 1 refused, 2 misuse.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.media.paid_lease import (  # noqa: E402
    PaidLeaseBlocked,
    claim_persisted_result,
    default_billing_state_dir,
    describe_request,
    list_requests,
    mark_orphan_ambiguous,
    orphan_requests,
    reconcile_ambiguous_request,
)

EXIT_OK, EXIT_REFUSED, EXIT_MISUSE = 0, 1, 2


def _emit(payload: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    if isinstance(payload, list):
        if not payload:
            print("(no reservations)")
            return
        for item in payload:
            _print_row(item)
        return
    _print_row(payload)


def _print_row(item: Dict[str, Any]) -> None:
    print(f"{item.get('request_key', '?')}")
    print(f"  status   : {item.get('status')}")
    print(f"  provider : {item.get('provider')} / {item.get('modality')} / {item.get('model')}")
    print(f"  attempts : {item.get('attempts')}")
    print(f"  task ref : {'yes' if item.get('has_task_ref') else 'no'}")
    if item.get("result_name"):
        print(f"  result   : {item.get('result_name')} sha256={str(item.get('result_sha256'))[:16]}")
    print(f"  active   : {'yes - a process owns the lock' if item.get('active') else 'no'}")
    if item.get("updated_at"):
        print(f"  updated  : {item.get('updated_at')}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=("list", "orphans", "status", "orphan", "claim", "reconcile"))
    parser.add_argument("--key", help="request key (the 64-hex name of the state file)")
    parser.add_argument("--state-dir", help="override the machine-wide billing state directory")
    parser.add_argument("--operator", help="who is making this decision (recorded verbatim)")
    parser.add_argument("--reason", help="why this decision is safe (recorded verbatim)")
    parser.add_argument("--evidence", help="what was checked (required for reconcile)")
    parser.add_argument("--evidence-source", help="where the evidence came from (required for reconcile)")
    parser.add_argument("--artifact", help="path to a persisted result file (for claim)")
    parser.add_argument("--confirm", action="store_true", help="required for orphan/claim/reconcile")
    parser.add_argument(
        "--running-without-task-ref",
        action="store_true",
        help=(
            "allow reconcile to resolve an unlocked RUNNING record that has no task "
            "reference (the state a crash between the task and its durable record leaves). "
            "Still requires --operator, --reason, --evidence and --evidence-source"
        ),
    )
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def _state_dir(args: argparse.Namespace) -> Path:
    return Path(args.state_dir).expanduser() if args.state_dir else default_billing_state_dir()


def main(argv: Optional[List[str]] = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    state_dir = _state_dir(args)
    try:
        if args.command == "list":
            _emit(list_requests(state_dir), args.json)
            return EXIT_OK
        if args.command == "orphans":
            _emit(orphan_requests(state_dir), args.json)
            return EXIT_OK
        if not args.key:
            parser.error(f"{args.command} requires --key")
        if args.command == "status":
            _emit(describe_request(state_dir, args.key), args.json)
            return EXIT_OK
        if not args.confirm:
            parser.error(f"{args.command} changes durable billing state; pass --confirm")
        if args.command == "orphan":
            payload = mark_orphan_ambiguous(
                state_dir=state_dir, request_key=args.key,
                operator=args.operator or "", reason=args.reason or "",
            )
            _emit(payload, args.json)
            return EXIT_OK
        if args.command == "claim":
            if not args.artifact:
                parser.error("claim requires --artifact <path>")
            artifact = Path(args.artifact).expanduser()
            if not artifact.is_file():
                parser.error(f"artifact not found: {artifact}")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            payload = claim_persisted_result(
                state_dir=state_dir, request_key=args.key,
                result_sha256=digest, result_name=artifact.name,
                operator=args.operator or "", reason=args.reason or "",
            )
            print(f"claimed {artifact.name} ({digest[:16]}) as the result of {args.key}")
            _emit(payload, args.json)
            return EXIT_OK
        if args.command == "reconcile":
            payload = reconcile_ambiguous_request(
                state_dir=state_dir, request_key=args.key,
                operator=args.operator or "", reason=args.reason or "",
                evidence=args.evidence or "", evidence_source=args.evidence_source or "",
                allow_running_without_task_ref=bool(args.running_without_task_ref),
            )
            _emit(payload, args.json)
            return EXIT_OK
    except PaidLeaseBlocked as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    except (OSError, ValueError) as exc:
        print(f"REFUSED: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    parser.error(f"unknown command {args.command!r}")
    return EXIT_MISUSE


if __name__ == "__main__":
    sys.exit(main())
