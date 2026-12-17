#!/usr/bin/env python3
"""Choose an image provider for one task, run it once, or refuse.

This is the operator surface for :mod:`contentops.media.image_provider_route` and
the only surface that executes a choice. It exists so a coding agent has one
command to run *before* it asks the owner a question, and so the answer is a file
rather than a memory of a conversation.

``--probe`` and ``--plan`` cost nothing; ``--select`` records a person's choice;
``--handoff`` and ``--import`` carry the manual ChatGPT-web path, where a person
makes the picture; ``--execute`` runs the chosen provider once, inside the
approved round and picture budget, under a lease.

Usage
-----
```
python scripts/image_task.py projects/x-growth-en --task cover-01 --probe
python scripts/image_task.py projects/x-growth-en --task cover-01 --plan
python scripts/image_task.py projects/x-growth-en --task cover-01 --select \
    --provider chatgpt_web_manual --images 3 --authorized-by Xander \
    --at 2026-12-12T09:00:00Z
python scripts/image_task.py projects/x-growth-en --task cover-01 --handoff
python scripts/image_task.py projects/x-growth-en --task cover-01 \
    --import --image cover --file assets/image-imports/cover.png
python scripts/image_task.py projects/x-growth-en --task cover-01 --execute
```

Exit codes: ``0`` ok, ``1`` refused, ``2`` unusable input.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from functools import wraps
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from contentops.media import image_execution  # noqa: E402
from contentops.media import image_provider_route as route  # noqa: E402

SELECTION_FILE = "selection.json"
TASK_FILE = "task.json"
HANDOFF_FILE = "handoff.json"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z")


def task_dir(project: Path, task_id: str) -> Path:
    return image_execution.task_dir(project, task_id)


def _read_json(path: Path) -> Dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise route.TaskFormatError(f"{path} is a {type(payload).__name__}, not an object")
    return payload


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    image_execution._write_json(path, payload)


def _task(project: Path, task_id: str) -> Dict[str, Any]:
    path = task_dir(project, task_id) / TASK_FILE
    if not path.is_file():
        # A task with no file is still a real request: the caller described it on
        # the command line. Build a minimal one so --probe and --plan work before
        # anyone has written state.
        return {"task_id": task_id, "images": [], "needs_generative": True}
    task = _read_json(path)
    task.setdefault("task_id", task_id)
    return task


def _selection(project: Path, task_id: str) -> Optional[Dict[str, Any]]:
    path = task_dir(project, task_id) / SELECTION_FILE
    return route.load_selection(path) if path.is_file() else None


def _capabilities(args: argparse.Namespace) -> Dict[str, Dict[str, Any]]:
    host_tools = {name: "declared" for name in (args.host_tool or [])}
    return image_execution.current_probe(host_tools=host_tools)


def action_probe(args: argparse.Namespace) -> Dict[str, Any]:
    return {"action": "probe", "task_id": args.task, "providers": _capabilities(args)}


def action_plan(args: argparse.Namespace) -> Dict[str, Any]:
    project = Path(args.project)
    task = _task(project, args.task)
    selected = _selection(project, args.task)
    if selected and task.get("needs_generative") is not False:
        image_execution.bound_selection(project, args.task, task, selected)
        current_state = image_execution.load_state(project, args.task)
        if current_state.get("status") == "UNKNOWN_OUTCOME":
            raise image_execution.ExecutionBusy("Reconcile unknown outcome before planning")
        if (current_state.get("status") == "HANDOFF_RESERVING"
                and (current_state.get("pending_handoff") or {}).get("grant_id") == selected.get("grant_id")):
            return {"action": "plan", "task_id": args.task, "plan": {
                "action": "RESUME_SAME_HANDOFF",
                "note": "Resume reservation using the original handoff/execute command and the same host. Do not start another generation.",
                "provider_call": False,
            }}
        image_execution.enforce_cash_cap(selected, _capabilities(args).get(selected.get("provider"), {}))
    plan = route.plan_execution(task, selected,
                                _capabilities(args))
    return {"action": "plan", "task_id": args.task, "plan": plan}


def mutates_task(func):
    @wraps(func)
    def wrapped(args):
        with image_execution.task_lock(Path(args.project), args.task):
            return func(args)
    return wrapped


@mutates_task
def action_select(args: argparse.Namespace) -> Dict[str, Any]:
    if not args.provider:
        raise route.TaskFormatError("--select needs --provider")
    if args.images is None:
        raise route.TaskFormatError("--select needs --images (how many pictures)")
    project = Path(args.project)
    base = task_dir(project, args.task)

    if image_execution.load_state(project, args.task).get("status") == "UNKNOWN_OUTCOME":
        raise image_execution.ExecutionBusy("Reconcile the previous provider outcome before a new choice")
    if not (base / TASK_FILE).is_file():
        raise route.TaskFormatError("A selection needs a concrete task with an image list")
    task = _task(project, args.task)
    images = task.get("images")
    if task.get("task_id") != args.task or not isinstance(images, list) or not images or task.get("cancelled"):
        raise route.TaskFormatError("A live, matching task and image list are required")
    content_sha = image_execution.task_digest(task)
    previous = _selection(project, args.task)
    def consent_time(value):
        try:
            stamp = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
            if stamp.utcoffset() is None:
                raise ValueError("ambiguous local time")
            return stamp
        except ValueError as exc:
            raise route.ProviderSelectionRequired("A real choice needs a timezone-aware ISO timestamp") from exc
    when = consent_time(args.at)
    if previous and when <= consent_time(previous.get("authorized_at")):
        raise route.ProviderSelectionRequired("Replaying or backdating consent cannot reset a grant or its budget")

    selection = route.new_selection(
        task_id=args.task,
        provider=args.provider,
        image_count=args.images,
        authorized_by=args.authorized_by or "",
        authorized_at=args.at or "",
        max_rounds=args.max_rounds,
        cash_budget=args.cash_budget,
        currency=args.currency,
        scope=args.scope or "",
        content_sha256=content_sha,
        acknowledge_unknown_cost=bool(args.acknowledge_unknown_cost),
    )
    selection["project_sha256"] = image_execution.project_binding(project)
    selection["grant_id"] = uuid.uuid4().hex
    route.require_selection(selection, task_id=args.task, image_count=len(images))
    problems = route.validate_selection(selection)
    if problems:
        # Do not write a selection that cannot be used: a rejected approval file
        # sitting on disk is worse than none, because the next run would read it.
        raise route.ProviderSelectionRequired("; ".join(problems))
    image_execution.enforce_cash_cap(selection, _capabilities(args).get(args.provider, {}))
    path = base / SELECTION_FILE
    _write_json(path, selection)
    return {"action": "select", "task_id": args.task, "provider": selection["provider"],
            "image_count": selection["image_count"], "path": str(path),
            "content_sha256": selection.get("content_sha256") or None,
            "note": "one task, one choice; a new provider or more pictures needs a "
                    "new answer"}


def action_handoff(args: argparse.Namespace) -> Dict[str, Any]:
    project = Path(args.project)
    task = _task(project, args.task)
    selection = _selection(project, args.task)
    image_execution.bound_selection(project, args.task, task, selection)
    route.require_selection(selection, task_id=args.task, provider=route.CHATGPT_WEB_MANUAL)
    # Never use this command to invoke a paid API, even if reselected between
    # this preliminary check and acquiring the execution lock.
    result = image_execution.execute_task(project, args.task, expected_provider=route.CHATGPT_WEB_MANUAL)
    handoff = result["plan"]["handoff"]
    return {"action": "handoff", "task_id": args.task, "status": handoff["status"],
            "images": [entry["id"] for entry in handoff["images"]],
            "import_dir": handoff["import_dir"], "resume": handoff["resume"],
            "path": str(task_dir(project, args.task) / HANDOFF_FILE)}


@mutates_task
def action_import(args: argparse.Namespace) -> Dict[str, Any]:
    project = Path(args.project)
    if image_execution.load_state(project, args.task).get("status") == "HANDOFF_RESERVING":
        raise image_execution.ExecutionBusy("Complete the same handoff reservation before importing")
    path = task_dir(project, args.task) / HANDOFF_FILE
    if not path.is_file():
        raise route.TaskFormatError(f"{path} does not exist; create the handoff first")
    handoff = route.read_handoff(path)
    task = _task(project, args.task)
    grant = image_execution.bound_selection(project, args.task, task, _selection(project, args.task))
    if (not grant.get("grant_id") or grant.get("grant_id") != handoff.get("grant_id")
            or handoff.get("task_id") != args.task or handoff.get("provider") != grant.get("provider")
            or handoff.get("content_sha256") != grant.get("content_sha256")
            or grant.get("provider") not in {route.CHATGPT_WEB_MANUAL, route.CODEX_IMAGEGEN}):
        raise route.ProviderSelectionRequired("Stale or mismatched handoff; old results cannot be consumed")
    # The batch round was reserved before handoff, not again on each import.
    route.require_selection(grant, task_id=args.task, provider=handoff["provider"],
                            image_count=len(task.get("images", [])), rounds_used=0)
    if not 0 < grant["rounds_used"] <= grant["max_rounds"]:
        raise route.ProviderSelectionRequired("No reserved batch round for this handoff")
    ids = {str(x.get("id") or f"image-{i}") for i, x in enumerate(task["images"], 1)}
    if args.image not in ids or "/" in args.image or chr(92) in args.image:
        raise route.TaskFormatError("Not an approved image slot")
    if not args.image or not args.file:
        raise route.TaskFormatError("--import needs --image and --file")
    receipt = route.import_result(handoff, image_id=args.image,
                                  file_path=Path(args.file), project=project)
    receipt["grant_id"] = grant["grant_id"]
    receipt["content_sha256"] = grant["content_sha256"]
    # Persist the advanced task state on the same file, so the next import
    # resumes the same handoff instead of starting a second one.
    handoff["status"] = receipt["handoff_status"]
    # The handoff owns slot identities, so replay cannot increase a counter.
    count = sum(bool(entry.get("imported")) for entry in handoff["images"])
    if count > grant["image_count"]:
        raise route.ProviderSelectionRequired("Approved image count exhausted")
    # Register origin before the mutable handoff or counters advance; even an
    # interrupted import must never become anonymous local media.
    receipt_path = image_execution.record_asset_return(project, receipt)
    grant["images_delivered"] = count
    _write_json(task_dir(project, args.task) / SELECTION_FILE, grant)
    _write_json(path, handoff)
    image_execution.bound_selection(project, args.task, task, grant)
    return {"action": "import", "task_id": args.task, "image": args.image,
            "status": receipt["handoff_status"],
            "remaining": receipt["remaining_images"],
            "sha256": receipt["sha256"], "receipt": str(receipt_path),
            "note": receipt["note"]}


def action_execute(args: argparse.Namespace) -> Dict[str, Any]:
    project = Path(args.project)
    result = image_execution.execute_task(
        project, args.task,
        host_tools={name: "declared" for name in (args.host_tool or [])},
        out_dir=Path(args.out_dir) if args.out_dir else None,
    )
    return {"action": "execute", "task_id": args.task, **result}


def action_resolve_unknown(args: argparse.Namespace) -> Dict[str, Any]:
    if not args.decision:
        raise route.TaskFormatError("--resolve-unknown needs --decision")
    return image_execution.resolve_unknown(
        Path(args.project), args.task,
        decision=args.decision,
        note=args.note or "",
        resolved_by=args.authorized_by or "",
        image_id=args.image, file_path=Path(args.file) if args.file else None,
        sha256=args.sha256,
    )


def action_break_lease(args: argparse.Namespace) -> Dict[str, Any]:
    project = Path(args.project)
    with image_execution.task_lock(project, args.task, recovery=True):
        lease = image_execution.read_lease(project, args.task)
        if not lease or not str(args.note or "").strip():
            raise route.TaskFormatError("A known stale lease and a written reason are required")
        if lease.get("kernel_guarded") is not True:
            raise image_execution.ExecutionBusy("Legacy/unreadable lease: cannot prove its holder has ended")
        # All marked leases are acquired inside this same OS mutex. Its
        # acquisition proves that the marked local transaction has ended.
        image_execution.release_lease(project, args.task)
    return {"action": "break-lease", "task_id": args.task, "released": lease,
            "note": str(args.note).strip()}


def action_cancel(args: argparse.Namespace) -> Dict[str, Any]:
    project = Path(args.project)
    grant = _selection(project, args.task)
    if not grant:
        raise route.TaskFormatError("No current selection to cancel")
    # Revocation can race with completion but never overwrites its counters.
    # If selection changes concurrently, only the grant actually seen is revoked.
    marker = image_execution.cancellation_path(project, args.task, grant)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch(exist_ok=True)
    return {"action": "cancel", "task_id": args.task, "status": "CANCELLED",
            "note": "Future use is blocked; any previously issued external work is not revoked remotely"}


def action_status(args: argparse.Namespace) -> Dict[str, Any]:
    project = Path(args.project)
    base = task_dir(project, args.task)
    selection = _selection(project, args.task)
    execution = image_execution.load_state(project, args.task)
    lease = image_execution.read_lease(project, args.task)
    handoff_path = base / HANDOFF_FILE
    handoff = route.read_handoff(handoff_path) if handoff_path.is_file() else None
    if selection is None and handoff is None and not (base / TASK_FILE).is_file():
        raise route.TaskFormatError(
            f"{base} holds neither a task, a selection nor a handoff")
    return {
        "action": "status",
        "task_id": args.task,
        "provider": (selection or {}).get("provider") or (handoff or {}).get("provider"),
        "selection": {
            "provider": (selection or {}).get("provider"),
            "image_count": (selection or {}).get("image_count"),
            "rounds_used": (selection or {}).get("rounds_used"),
            "max_rounds": (selection or {}).get("max_rounds"),
            "images_delivered": (selection or {}).get("images_delivered"),
        } if selection else None,
        "handoff_status": (handoff or {}).get("status"),
        "execution_status": ("CANCELLED" if selection and (selection.get("cancelled") or
                             image_execution.cancellation_path(project, args.task, selection).is_file())
                             else execution.get("status")),
        "lease": lease,
        "images": [
            {"id": entry.get("id"),
             "imported": bool(entry.get("imported")),
             "sha256": (entry.get("imported") or {}).get("sha256")}
            for entry in ((handoff or {}).get("images") or [])
        ],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Choose, run or inspect one image task. Never publishes.")
    parser.add_argument("project", help="project directory, e.g. projects/x-growth-en")
    parser.add_argument("--task", required=True, help="image task id")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--probe", action="store_true",
                         help="report provider availability without spending")
    actions.add_argument("--plan", action="store_true",
                         help="what this task may do next")
    actions.add_argument("--select", action="store_true",
                         help="record a person's provider choice for this task")
    actions.add_argument("--handoff", action="store_true",
                         help="create the manual generation task")
    actions.add_argument("--import", action="store_true",
                         help="attach a hand-produced file to the task")
    actions.add_argument("--execute", action="store_true",
                         help="run the chosen provider once, within the approved budget")
    actions.add_argument("--resolve-unknown", action="store_true",
                         help="a person records what happened to an unknown attempt")
    actions.add_argument("--break-lease", action="store_true",
                         help="clear a lease whose process is gone (needs --note)")
    actions.add_argument("--cancel", action="store_true", help="invalidate the current grant")
    actions.add_argument("--status", action="store_true", help="show task state")
    parser.add_argument("--provider", choices=route.PROVIDERS)
    parser.add_argument("--images", type=int, help="how many pictures are approved")
    parser.add_argument("--authorized-by", default="",
                        help="the person who chose or resolved; an assistant may not "
                             "fill this")
    parser.add_argument("--at", default="", help="when the choice was made (ISO-8601)")
    parser.add_argument("--max-rounds", type=int, default=route.DEFAULT_MAX_ROUNDS)
    parser.add_argument("--cash-budget", type=float, default=None)
    parser.add_argument("--currency", default=None)
    parser.add_argument("--acknowledge-unknown-cost", action="store_true",
                        help="records an acknowledgement only; never overrides a hard cash cap")
    parser.add_argument("--decision", choices=("ACCEPT_MISSING", "CONFIRM_DELIVERED"),
                        help="what happened to an unknown attempt")
    parser.add_argument("--note", default="", help="why (required for --resolve-unknown "
                                                   "and --break-lease)")
    parser.add_argument("--out-dir", default=None,
                        help="optional subdirectory inside this task's work area")
    parser.add_argument("--scope", default="", help="what the choice covers")
    parser.add_argument("--host-tool", action="append", default=[],
                        help="a native host tool this session actually exposes "
                             "(e.g. codex_imagegen); only declare what is real")
    parser.add_argument("--image", help="which image slot the file fills")
    parser.add_argument("--file", help="human handoff file or recovered provider output")
    parser.add_argument("--sha256", help="matching SHA-256 of the recovered file for CONFIRM_DELIVERED")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    handlers = {
        "probe": action_probe,
        "plan": action_plan,
        "select": action_select,
        "handoff": action_handoff,
        "import": action_import,
        "execute": action_execute,
        "resolve_unknown": action_resolve_unknown,
        "break_lease": action_break_lease,
        "status": action_status,
        "cancel": action_cancel,
    }
    key = next((name for name in handlers if getattr(args, name)), None)
    if key is None:  # argparse's group already guarantees one
        return 2

    try:
        result = handlers[key](args)
    except (route.TaskFormatError, route.ProviderSelectionRequired,
            route.ProviderUnavailable, image_execution.ExecutionStateError) as exc:
        label = "REFUSED" if isinstance(exc, (route.ProviderSelectionRequired,
                                              image_execution.ExecutionStateError)) \
            else "BLOCKED"
        print(f"[image_task] {label}: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        _print(result)
    return 0


def _print(result: Dict[str, Any]) -> None:
    action = result.get("action")
    if action == "probe":
        print(f"providers for task {result['task_id']}")
        for name, facts in result["providers"].items():
            print(f"  {name:<20} {facts['state']:<20} cost={facts['cost']}")
            print(f"      {facts['detail']}")
        return
    if action == "plan":
        plan = result["plan"]
        print(f"{result['task_id']}: {plan['action']}")
        if plan["action"] == "ASK_OWNER":
            print("  Ask the owner which provider to use. Nothing runs until then.")
            for choice in plan["choices"]:
                print(f"    {choice['provider']:<20} {choice['state']:<20} "
                      f"cost={choice['cost']}")
        else:
            for key, value in plan.items():
                if key in ("action", "task_id"):
                    continue
                print(f"  {key}: {value}")
        return
    if action == "select":
        print(f"recorded {result['provider']} for {result['task_id']} "
              f"({result['image_count']} picture(s))")
        print(f"  {result['path']}")
        print("  One task, one choice. A new provider or more pictures needs a new answer.")
        return
    if action == "handoff":
        print(f"{result['task_id']}: {result['status']}")
        print(f"  waiting for: {', '.join(result['images'])}")
        print(f"  place files in: {result['import_dir']}")
        print(f"  state: {result['path']}")
        print(f"  resume: {result['resume']}")
        return
    if action == "status":
        print(f"{result['task_id']}: {result['handoff_status'] or result['execution_status']} via {result['provider']}")
        for entry in result["images"]:
            state = "imported" if entry["imported"] else "waiting"
            print(f"  {entry['id']:<12} {state}")
        return
    if action == "import":
        print(f"imported {result['image']} -> {result['status']}")
        if result["remaining"]:
            print(f"  still waiting for: {', '.join(result['remaining'])}")
        print(f"  receipt: {result['receipt']}")
        print("  A technical QC pass is not a visual approval.")
        return
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
