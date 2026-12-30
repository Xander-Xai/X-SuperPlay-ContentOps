#!/usr/bin/env python3
"""Build the executable terminal capture plan from a brief and a capture spec.

The brief (``script/capture-plan.json``) says what to record; the capture spec
is a human-authored JSON list of allowlisted commands. This entry point joins
them into the executable plan ``scripts/capture_terminal_evidence.py`` accepts
and writes it to ``script/terminal-capture-plan.json`` by default.

It never executes a capture: no wrapper, no recorder, no child process. A plan
with captures is APPROVED only when ``--approve --approved-by --approved-at``
are given together; without them the result is a DRAFT with no captures.

Exit codes: 0 written and valid, 1 refused/invalid, 2 usage or missing input.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.workflow.capture_plan import (  # noqa: E402
    CapturePlanBuildError,
    build_terminal_capture_plan,
)

DEFAULT_OUT = Path("script") / "terminal-capture-plan.json"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass


def _emit(payload: Dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_project_metadata(project: Path) -> Dict[str, Any]:
    path = project / "project.yaml"
    text = path.read_text(encoding="utf-8")
    try:
        import yaml
    except ImportError:
        data: Dict[str, Any] = {}
        for line in text.splitlines():
            if not line or line.startswith((" ", "\t", "#", "-")) or ":" not in line:
                continue
            key, value = line.split(":", 1)
            data[key.strip()] = value.strip().strip("'\"")
        return data
    parsed = yaml.safe_load(text)
    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        raise ValueError("project.yaml top-level must be a mapping")
    return parsed


def main(argv: List[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description="Build and validate the executable terminal capture plan from a "
                    "capture brief and a human-authored capture spec. Never executes a capture.")
    parser.add_argument("--project", required=True,
                        help="project directory with project.yaml and script/capture-plan.json")
    parser.add_argument("--capture-spec", required=True,
                        help="JSON file with the captures list (a list, or an object with 'captures')")
    parser.add_argument("--plan-id", required=True, help="plan_id recorded in the executable plan")
    parser.add_argument("--environment", required=True,
                        help="target environment name recorded in the plan")
    parser.add_argument("--out", default=str(DEFAULT_OUT),
                        help="output path relative to the project "
                             "(default: script/terminal-capture-plan.json)")
    parser.add_argument("--approve", action="store_true",
                        help="emit an APPROVED plan (requires --approved-by and --approved-at)")
    parser.add_argument("--approved-by", default=None, help="named human approver")
    parser.add_argument("--approved-at", default=None,
                        help="ISO UTC approval timestamp ending in Z or +00:00")
    args = parser.parse_args(argv)

    if args.approve and (not args.approved_by or not args.approved_at):
        parser.error("--approve requires --approved-by and --approved-at")
    if not args.approve and (args.approved_by or args.approved_at):
        parser.error("--approved-by and --approved-at require --approve")

    project = Path(args.project).expanduser()
    if not project.is_absolute():
        project = (ROOT / project).resolve()
    project = project.resolve()
    if not project.is_dir():
        _emit({"ok": False, "executed": False,
               "errors": [f"project directory not found: {args.project}"]})
        return 2

    brief_path = project / "script" / "capture-plan.json"
    spec_path = Path(args.capture_spec).expanduser()
    if not spec_path.is_absolute():
        spec_path = (Path.cwd() / spec_path).resolve()
    if not (project / "project.yaml").is_file():
        _emit({"ok": False, "executed": False,
               "errors": [f"project.yaml not found in project: {args.project}"]})
        return 2
    if not brief_path.is_file():
        _emit({"ok": False, "executed": False,
               "errors": [f"capture brief not found: script/capture-plan.json; "
                          f"run scripts/recording_plan.py first"]})
        return 2
    if not spec_path.is_file():
        _emit({"ok": False, "executed": False,
               "errors": [f"capture spec not found: {args.capture_spec}"]})
        return 2

    try:
        metadata = _read_project_metadata(project)
    except (OSError, ValueError, ImportError) as exc:
        _emit({"ok": False, "executed": False,
               "errors": [f"project.yaml unreadable: {exc}"]})
        return 1
    try:
        brief = _read_json(brief_path)
        spec = _read_json(spec_path)
    except (OSError, ValueError) as exc:
        _emit({"ok": False, "executed": False,
               "errors": [f"cannot read JSON input: {exc}"]})
        return 1

    captures = spec.get("captures") if isinstance(spec, dict) else spec
    if not isinstance(captures, list):
        _emit({"ok": False, "executed": False,
               "errors": ["capture spec must be a JSON list or an object with a "
                          "'captures' list"]})
        return 1

    try:
        plan = build_terminal_capture_plan(
            brief,
            project=metadata,
            plan_id=args.plan_id,
            environment=args.environment,
            captures=captures,
            approved_by=args.approved_by if args.approve else None,
            approved_at=args.approved_at if args.approve else None,
        )
    except CapturePlanBuildError as exc:
        _emit({"ok": False, "executed": False, "errors": exc.errors})
        return 1

    # Final gate: the runner's own validator. It also checks that cwd exists
    # inside this repository; it launches nothing.
    try:
        import capture_terminal_evidence as terminal
        terminal.validate_plan(plan)
    except terminal.CaptureRefused as exc:
        _emit({"ok": False, "executed": False,
               "errors": [f"{exc.code}: {exc.detail}"]})
        return 1

    out = Path(args.out).expanduser()
    if not out.is_absolute():
        out = project / out
    out = out.resolve()
    try:
        out_label = out.relative_to(project).as_posix()
    except ValueError:
        _emit({"ok": False, "executed": False,
               "errors": [f"--out must stay inside the project: {args.out}"]})
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _emit({
        "ok": True,
        "plan_status": plan["status"],
        "plan_id": plan["plan_id"],
        "project_id": plan["project_id"],
        "captures": len(plan.get("captures") or []),
        "out": out_label,
        "validated": True,
        "executed": False,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
