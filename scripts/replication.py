#!/usr/bin/env python3
"""CLI entrypoint for reference shot-grammar replication contracts.

Wraps ``contentops.workflow.replication`` (validate, extract-frames, probe,
derive-plan, check) with fail-closed exit codes and JSON output. Never writes
copy, approves review, or authorizes publication.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.workflow import replication as repl  # noqa: E402


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass


def _emit(payload: dict[str, Any], *, as_json: bool, stream: Any = None) -> None:
    target = stream if stream is not None else sys.stdout
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2), file=target)
    else:
        status = payload.get("status") or ("OK" if payload.get("ok") else "BLOCKED")
        print(f"{status}: {payload.get('command', 'replication')}", file=target)
        for err in payload.get("errors") or []:
            print(f"  - {err}", file=target)


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate reference/observation.json")
    p_val.add_argument("project", type=Path)
    p_val.add_argument("--no-require-frames", action="store_true")
    p_val.add_argument("--json", action="store_true")

    p_ext = sub.add_parser("extract-frames", help="Extract midpoint proof frames from reference video")
    p_ext.add_argument("project", type=Path)
    p_ext.add_argument("--json", action="store_true")

    p_probe = sub.add_parser("probe", help="Verify reference film decodability, rights, and frame provenance")
    p_probe.add_argument("project", type=Path)
    p_probe.add_argument("--json", action="store_true")

    p_plan = sub.add_parser("derive-plan", help="Derive DNA-bound pacing plan from verified observation")
    p_plan.add_argument("project", type=Path)
    p_plan.add_argument("--target-seconds", type=float, default=None)
    p_plan.add_argument("--write", action="store_true", help="Write script/replication-plan.json")
    p_plan.add_argument("--json", action="store_true")

    p_chk = sub.add_parser("check", help="Check storyboard and optional rendered cut against plan")
    p_chk.add_argument("project", type=Path)
    p_chk.add_argument("--storyboard", type=Path, default=None)
    p_chk.add_argument("--no-require-render", action="store_true")
    p_chk.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    as_json = bool(args.json)

    try:
        if args.command == "validate":
            errors = repl.validate_observation(
                args.project, require_frames=not args.no_require_frames
            )
            payload = {
                "command": "validate",
                "ok": not errors,
                "status": "OK" if not errors else "BLOCKED",
                "errors": errors,
                "production_ready": False,
                "publish_authorized": False,
            }
            _emit(payload, as_json=as_json, stream=sys.stdout if not errors else sys.stderr)
            return 0 if not errors else 2

        if args.command == "extract-frames":
            errors = repl.extract_frames(args.project)
            payload = {
                "command": "extract-frames",
                "ok": not errors,
                "status": "OK" if not errors else "BLOCKED",
                "errors": errors,
                "production_ready": False,
                "publish_authorized": False,
            }
            _emit(payload, as_json=as_json, stream=sys.stdout if not errors else sys.stderr)
            return 0 if not errors else 2

        if args.command == "probe":
            errors = repl.probe_reference(args.project)
            payload = {
                "command": "probe",
                "ok": not errors,
                "status": "OK" if not errors else "BLOCKED",
                "errors": errors,
                "production_ready": False,
                "publish_authorized": False,
            }
            _emit(payload, as_json=as_json, stream=sys.stdout if not errors else sys.stderr)
            return 0 if not errors else 2

        if args.command == "derive-plan":
            plan = repl.derive_plan(args.project, target_s=args.target_seconds)
            written_rel: str | None = None
            if args.write:
                out_path = repl.write_plan(args.project, plan)
                # ``args.project`` may be relative; resolve the written path too
                # so ``relative_to`` compares two absolute paths.
                written_rel = out_path.resolve().relative_to(args.project.resolve()).as_posix()
            payload = {
                **plan,
                "written": written_rel,
                "production_ready": False,
                "publish_authorized": False,
            }
            _emit(payload, as_json=as_json)
            return 0

        if args.command == "check":
            result = repl.check(
                args.project,
                storyboard=args.storyboard,
                require_render=not args.no_require_render,
            )
            # ``repl.check`` grades the cut and reports its verdict as
            # ``overall``; there is no ``ok`` key to read. The exit code has to
            # follow that verdict, or a passing cut and a failing cut are
            # indistinguishable to anything that only sees the exit code.
            ok = str(result.get("overall") or "") == "PASS"
            payload = {
                **result,
                "command": "check",
                "status": "PASS" if ok else "FAIL",
                "production_ready": False,
                "publish_authorized": False,
            }
            _emit(payload, as_json=as_json, stream=sys.stdout if ok else sys.stderr)
            return 0 if ok else 2

    except (repl.ReplicationError, ValueError, OSError) as exc:
        payload = {
            "command": args.command,
            "ok": False,
            "status": "BLOCKED",
            "errors": [str(exc)],
            "production_ready": False,
            "publish_authorized": False,
        }
        _emit(payload, as_json=as_json, stream=sys.stderr)
        return 2

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
