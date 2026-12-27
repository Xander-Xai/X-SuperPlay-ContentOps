#!/usr/bin/env python3
"""Audited one-time retry authorization for an unresolved draft attempt."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms import draft_attempts  # noqa: E402
from contentops.platforms import wechat_draft  # noqa: E402

ATTEMPT_ROOT = draft_attempts.ATTEMPT_ROOT


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    supersede = sub.add_parser(
        "supersede", help="authorize one retry after confirming no draft exists")
    supersede.add_argument("--attempt", required=True, help="exact 64-character attempt SHA-256")
    supersede.add_argument("--reviewer", required=True)
    supersede.add_argument("--reason", required=True)
    supersede.add_argument("--confirm-no-draft", action="store_true")
    supersede.add_argument("--store", choices=("graphic", "wechat"), default="graphic",
                           help="Attempt store namespace (default: graphic; use wechat for official API drafts)")
    reconcile = sub.add_parser(
        "reconcile", help="record a human-confirmed existing draft to close an UNKNOWN attempt")
    reconcile.add_argument("--attempt", required=True, help="exact 64-character attempt SHA-256")
    reconcile.add_argument("--reviewer", required=True)
    reconcile.add_argument("--url", default="", help="existing draft URL (graphic store)")
    reconcile.add_argument("--media-id", dest="media_id", default="",
                           help="existing WeChat draft media_id (wechat store)")
    reconcile.add_argument("--store", choices=("graphic", "wechat"), default="graphic",
                           help="Attempt store namespace (default: graphic; use wechat for official API drafts)")
    args = parser.parse_args(argv)

    if not re.fullmatch(r"[0-9a-f]{64}", args.attempt):
        print(json.dumps({"ok": False, "code": "INVALID_ATTEMPT_ID"}, ensure_ascii=False))
        return 2
    root_path = wechat_draft.ATTEMPT_ROOT if args.store == "wechat" else ATTEMPT_ROOT
    root = Path(root_path).resolve()
    marker = Path(root_path) / args.attempt
    if marker.is_symlink() or not marker.is_dir() or marker.resolve().parent != root:
        print(json.dumps({"ok": False, "code": "ATTEMPT_NOT_FOUND"}, ensure_ascii=False))
        return 2
    try:
        if args.command == "reconcile":
            if args.store == "wechat":
                receipt = wechat_draft.record_existing_draft(
                    marker, media_id=args.media_id, reviewer=args.reviewer)
            else:
                draft_attempts.reconcile_draft(
                    marker, confirmed_url=args.url, reviewer=args.reviewer)
                receipt = {"state": "manually_reconciled", "attempt_sha256": marker.name,
                           "reviewer": str(args.reviewer).strip()}
        else:
            authorize = wechat_draft.authorize_retry if args.store == "wechat" else draft_attempts.authorize_retry
            receipt = authorize(marker, reviewer=args.reviewer, reason=args.reason,
                                confirmed_no_draft=args.confirm_no_draft)
    except (OSError, ValueError) as exc:
        code = "RECONCILE_REFUSED" if args.command == "reconcile" else "RETRY_REFUSED"
        print(json.dumps({"ok": False, "code": code, "detail": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({"ok": True, "receipt": receipt}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
