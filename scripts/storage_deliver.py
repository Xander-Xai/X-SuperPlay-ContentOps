#!/usr/bin/env python3
"""Choose where a finished artifact is stored and deliver it there.

Commands
--------
  destinations  List configured destinations and their local availability.
  deliver       Plan (default) or apply a controlled copy of a file or
                directory to a destination, with a receipt.
  verify        Read-only re-check of an already delivered artifact against
                the source manifest.

The destination registry is ``config/storage/destinations.json``. Without
``--apply`` nothing is written anywhere; the receipt reports what would
happen and what would block it. A cloud upload always requires ``--apply``,
and overwrite/cross-border transfers need their own explicit flags.

Exit codes: 0 ok / dry-run / delivered / verified; 2 blocked or mismatch;
1 failed or invalid input.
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

import console_io  # noqa: E402
from contentops.storage import (  # noqa: E402
    SENSITIVITY_LEVELS,
    StorageError,
    deliver,
    destination_statuses,
    verify_delivery,
)


def _write_receipt(path: str | None, payload: dict) -> None:
    if not path:
        return
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _cmd_destinations(args: argparse.Namespace) -> int:
    try:
        report = destination_statuses()
    except StorageError as exc:
        console_io.emit_json({"status": "BLOCKED", "blockers": [exc.as_blocker()]}, indent=2)
        return 2
    console_io.emit_json(report, indent=2)
    return 0


def _cmd_deliver(args: argparse.Namespace) -> int:
    receipt = deliver(
        Path(args.source),
        destination=args.destination,
        target=args.target,
        sensitivity=args.sensitivity,
        dry_run=not args.apply,
        approve_overwrite=args.approve_overwrite,
        authorize_cross_border=args.authorize_cross_border,
        retention=args.retention,
        backup_policy=args.backup_policy,
        owner=args.owner,
    )
    _write_receipt(args.receipt, receipt)
    console_io.emit_json(receipt, indent=2)
    if receipt["status"] in {"DRY_RUN", "DELIVERED"}:
        return 0
    return 2 if receipt["status"] == "BLOCKED" else 1


def _cmd_verify(args: argparse.Namespace) -> int:
    receipt = verify_delivery(
        Path(args.source),
        destination=args.destination,
        target=args.target,
    )
    _write_receipt(args.receipt, receipt)
    console_io.emit_json(receipt, indent=2)
    if receipt["status"] == "VERIFIED":
        return 0
    return 2 if receipt["status"] in {"BLOCKED", "MISMATCH"} else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("destinations", help="list destinations and availability")
    p_list.set_defaults(func=_cmd_destinations)

    p_deliver = sub.add_parser("deliver", help="plan or apply a delivery")
    p_deliver.add_argument("--source", required=True, help="file or directory to deliver")
    p_deliver.add_argument("--destination", default=None, help="destination id from the registry (default: registry default)")
    p_deliver.add_argument("--target", default=None, help="destination-relative target path (default: YYYY-MM-DD/<name>)")
    p_deliver.add_argument("--sensitivity", default="L1", choices=list(SENSITIVITY_LEVELS), help="data sensitivity level (default: L1)")
    p_deliver.add_argument("--apply", action="store_true", help="perform the copy; without it this is a dry run")
    p_deliver.add_argument("--approve-overwrite", action="store_true", help="allow replacing an existing target")
    p_deliver.add_argument("--authorize-cross-border", action="store_true", help="explicitly authorise L2+ cross-border transfer")
    p_deliver.add_argument("--retention", default="long_term", help="asset record retention hint (default: long_term)")
    p_deliver.add_argument("--backup-policy", default="standard", help="asset record backup policy hint (default: standard)")
    p_deliver.add_argument("--owner", default="X-SuperPlay-ContentOps", help="asset record owner")
    p_deliver.add_argument("--receipt", default=None, help="write the receipt JSON to this path")
    p_deliver.set_defaults(func=_cmd_deliver)

    p_verify = sub.add_parser("verify", help="verify a delivered artifact against the source manifest")
    p_verify.add_argument("--source", required=True, help="original file or directory")
    p_verify.add_argument("--destination", default=None, help="destination id (default: registry default)")
    p_verify.add_argument("--target", default=None, help="destination-relative target path")
    p_verify.add_argument("--receipt", default=None, help="write the verification receipt JSON to this path")
    p_verify.set_defaults(func=_cmd_verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    console_io.configure_stdio()
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except StorageError as exc:
        console_io.emit_json({"status": "BLOCKED", "blockers": [exc.as_blocker()]}, indent=2)
        return 2
    except Exception as exc:  # noqa: BLE001 - CLI boundary reports a failed receipt, never a false success
        console_io.emit_json({"status": "FAILED", "error": type(exc).__name__}, indent=2)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
