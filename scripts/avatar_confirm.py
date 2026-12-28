#!/usr/bin/env python3
"""Sign or check the explicit non-interactive avatar confirmation receipt (#254 AC1).

    python scripts/avatar_confirm.py check --project projects/my-video
    python scripts/avatar_confirm.py sign  --project projects/my-video \
        --reviewer "Your Name" --expires-at 2026-12-28T00:00:00Z --confirm

A project whose recorded intent asks for MiniMax H3 presenter bookends
(``make_content.py answer --avatar-intro yes --avatar-quota-budget 7pp``) can
be produced without a terminal only through this explicit receipt:
``receipts/avatar-confirmation.json`` (``contentops.avatar-confirmation/v1``)
bound to the project, the current ``receipts/production-intent.json`` SHA-256,
the named reviewer, the ``minimax-h3`` provider, the exact quota budget and an
expiry timestamp. Without a receipt, ``make_content.py run`` keeps the
fail-closed interactive ``ask`` path; a present but invalid receipt is refused.

The receipt is a bounded execution decision only: it is not copy approval,
production readiness or publication authority, and it never calls a provider.

Exit codes: 0 ok, 2 usage, 4 blocked by the gate.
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
from contentops.paths import resolve_project  # noqa: E402
from contentops.workflow import avatar_confirmation  # noqa: E402

BLOCKED_EXIT = 4


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="validate the avatar confirmation receipt (read-only)")
    check.add_argument("--project", required=True)

    sign = sub.add_parser("sign", help="sign the bounded non-interactive confirmation receipt")
    sign.add_argument("--project", required=True)
    sign.add_argument("--reviewer", required=True, help="named person signing this bounded permission")
    sign.add_argument("--expires-at", required=True,
                      help="aware ISO-8601 timestamp, e.g. 2026-12-28T00:00:00Z")
    sign.add_argument("--quota", default=None,
                      help="task quota budget; defaults to the recorded intent avatar_quota_budget")
    sign.add_argument("--provider", default=avatar_confirmation.PROVIDER,
                      choices=(avatar_confirmation.PROVIDER,))
    sign.add_argument("--opinion", default="")
    sign.add_argument("--confirm", action="store_true",
                      help="explicit confirmation flag (no --force)")
    return parser


def main(argv=None) -> int:
    console_io.configure_stdio()
    args = build_parser().parse_args(argv)
    project = resolve_project(args.project)
    if not project.is_dir():
        console_io.emit_json({"ok": False, "status": "PROJECT_MISSING",
                              "reason": f"project directory not found: {project}"}, indent=2)
        return BLOCKED_EXIT

    if args.command == "check":
        report = avatar_confirmation.check_confirmation(
            project, provider=avatar_confirmation.PROVIDER,
            quota=_intent_quota(project), repo_root=ROOT)
        console_io.emit_json(report, indent=2)
        return 0 if report["ok"] else BLOCKED_EXIT

    if args.command == "sign":
        if not args.confirm:
            console_io.emit_json({
                "ok": False,
                "status": "CONFIRM_FLAG_REQUIRED",
                "reason": "Pass --confirm to sign the bounded non-interactive avatar confirmation.",
            }, indent=2)
            return 2
        try:
            receipt = avatar_confirmation.sign_confirmation(
                project, reviewer=args.reviewer, expires_at=args.expires_at,
                quota=args.quota, provider=args.provider, opinion=args.opinion,
                repo_root=ROOT)
        except avatar_confirmation.AvatarConfirmationError as exc:
            console_io.emit_json({"ok": False, "status": exc.kind, "reason": exc.detail,
                                  "field": exc.field}, indent=2)
            return BLOCKED_EXIT
        console_io.emit_json({"ok": True, "receipt": receipt}, indent=2)
        return 0

    return 2


def _intent_quota(project: Path):
    """The quota budget the recorded intent asks for, when there is one."""
    try:
        intent = json.loads(
            (project / avatar_confirmation.INTENT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(intent, dict) or intent.get("schema") != avatar_confirmation.INTENT_SCHEMA:
        return None
    return intent.get("avatar_quota_budget")


if __name__ == "__main__":
    raise SystemExit(main())
