#!/usr/bin/env python3
"""Write, verify or check a project-level MiniMax ASR authorization policy.

This is the human gate for online ASR egress (Issue #320 boundary + the
2026-12-31 Founder decision to default account projects to MiniMax
subscription ``asr-1.0``). A named reviewer signs an explicit policy with an
expiry and cost ceilings; single-use grants are derived from it at run time.

Usage:
    python scripts/asr_authorize.py --project projects/<slug> \
        --reviewer "<name>" --expires-at 2027-01-31T00:00:00Z \
        --max-requests 20 --max-audio-bytes 52428800 --confirm
    python scripts/asr_authorize.py --project projects/<slug> --check

``--confirm`` is mandatory for writing; ``--check`` is read-only and never
touches credentials or the network.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.media import asr_policy  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Manage the project MiniMax ASR egress authorization policy.")
    parser.add_argument("command", nargs="?", choices=("init",),
                        help="optional 'init' alias for the write path")
    parser.add_argument("--project", required=True, type=Path,
                        help="project directory")
    parser.add_argument("--reviewer", help="named human reviewer (required to write)")
    parser.add_argument("--expires-at", dest="expires_at",
                        help="ISO-8601 UTC expiry with an explicit offset")
    parser.add_argument("--max-requests", dest="max_requests", type=int,
                        default=20, help="maximum transcription requests (default 20)")
    parser.add_argument("--max-audio-bytes", dest="max_audio_bytes", type=int,
                        default=50 * 1024 * 1024,
                        help="maximum bytes per request (default 50 MB)")
    parser.add_argument("--max-cost-units", dest="max_cost_units", type=float,
                        default=None, help="optional total cost/budget ceiling")
    parser.add_argument("--script-sha256", dest="script_sha256", default=None,
                        help="optional script fingerprint the policy binds to")
    parser.add_argument("--note", default="", help="free-text note recorded in the policy")
    parser.add_argument("--confirm", action="store_true",
                        help="required to actually write the policy")
    parser.add_argument("--check", action="store_true",
                        help="read-only verification; prints a JSON report")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    project = args.project.resolve()

    if args.check:
        try:
            policy = asr_policy.load_and_verify_policy(project)
        except asr_policy.AsrPolicyError as exc:
            report = {
                "schema": asr_policy.POLICY_SCHEMA,
                "state": exc.code,
                "detail": exc.detail,
                "ok": False,
                "production_ready": False,
                "publish_authorized": False,
            }
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 4
        print(json.dumps({
            "schema": asr_policy.POLICY_SCHEMA,
            "state": "OK",
            "ok": True,
            "policy": policy,
            "detector_only": True,
            "production_ready": False,
            "publish_authorized": False,
            "note": "A valid policy authorizes ASR egress only; it is never a "
                    "production or publication approval.",
        }, ensure_ascii=False, indent=2))
        return 0

    if not args.confirm:
        print(json.dumps({
            "schema": asr_policy.POLICY_SCHEMA,
            "state": asr_policy.POLICY_CONFIRM_REQUIRED,
            "detail": "writing the policy requires --confirm by the named reviewer",
            "ok": False,
            "production_ready": False,
            "publish_authorized": False,
        }, ensure_ascii=False, indent=2))
        return 4
    if not args.reviewer or not args.expires_at:
        print(json.dumps({
            "schema": asr_policy.POLICY_SCHEMA,
            "state": "POLICY_FIELDS_REQUIRED",
            "detail": "--reviewer and --expires-at are required with --confirm",
            "ok": False,
            "production_ready": False,
            "publish_authorized": False,
        }, ensure_ascii=False, indent=2))
        return 4

    cost_scope = {
        "max_requests": args.max_requests,
        "max_audio_bytes": args.max_audio_bytes,
    }
    if args.max_cost_units is not None:
        cost_scope["max_cost_units"] = args.max_cost_units
    policy = {
        "schema": asr_policy.POLICY_SCHEMA,
        "processor": asr_policy.POLICY_PROCESSOR,
        "purpose": asr_policy.POLICY_PURPOSE,
        "reviewer": args.reviewer,
        "approved_at": datetime.now(timezone.utc).isoformat(),
        "expires_at": args.expires_at,
        "cost_scope": cost_scope,
        "script_sha256": args.script_sha256,
        "note": args.note,
    }
    try:
        path = asr_policy.write_policy(project / asr_policy.POLICY_REL, policy)
    except asr_policy.AsrPolicyError as exc:
        print(json.dumps({
            "schema": asr_policy.POLICY_SCHEMA,
            "state": exc.code,
            "detail": exc.detail,
            "ok": False,
            "production_ready": False,
            "publish_authorized": False,
        }, ensure_ascii=False, indent=2))
        return 4
    print(json.dumps({
        "schema": asr_policy.POLICY_SCHEMA,
        "state": "WRITTEN",
        "ok": True,
        "policy": path.relative_to(project).as_posix()
        if path.is_relative_to(project) else str(path),
        "detector_only": True,
        "production_ready": False,
        "publish_authorized": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
