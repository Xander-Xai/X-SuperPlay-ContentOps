"""Turn an approved image task into at most one provider call, and record it.

The gate in :mod:`contentops.media.image_provider_route` answers two questions:
*may this task run a provider at all*, and *which provider did the owner choose*.
It deliberately plans and refuses; it never executes. That left a hole: the only
real MiniMax entry, ``scripts/generate_image.py``, called the provider directly
and never asked the gate anything, so a normal production run spent quota with no
recorded choice.

This module is the execution half, and the only place that turns a plan into a
call. Everything it does is one of the four rules the gate already states:

1. **No selection, no call.** :func:`execute_task` raises before any provider is
   constructed when the task has no valid selection.
2. **Budget is consumed at dispatch, not described.** A round is written to disk
   *before* the provider is called, so a crash cannot refund it silently. A
   failure that provably never created a provider task is the one case that
   refunds, and the attempt record proves which case it was.
3. **One task, one runner.** A lease file is created with ``O_EXCL``. A second
   process, or a second attempt after an unknown outcome, is refused rather than
   racing.
4. **Unknown stays unknown.** A timeout or an interrupt after dispatch leaves an
   ``UNKNOWN_OUTCOME`` state that only a person can resolve, because the honest
   answer is "an image may exist and may have cost something".

What this module does not do
----------------------------
It does not call a provider by itself except through the injected factory, does
not hold a credential value, does not write a browser session, and does not
authorise anything. It also does not generate for the two non-spending choices:
``chatgpt_web_manual`` is a handoff and ``codex_imagegen`` is a host call, and
both return their plan rather than a picture.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from contentops.media import image_provider_route as route
from contentops.media.attempts import (
    STATUS_FAILED,
    STATUS_STARTED,
    STATUS_SUCCEEDED,
    GenerationAttemptRecord,
)

__all__ = [
    "EXECUTION_SCHEMA",
    "LEASE_SCHEMA",
    "RESOLUTION_SCHEMA",
    "ExecutionBusy",
    "ExecutionStateError",
    "acquire_lease",
    "build_minimax_provider",
    "default_provider_factory",
    "execute_task",
    "lease_path",
    "load_state",
    "read_lease",
    "release_lease",
    "resolve_unknown",
    "state_path",
    "task_digest",
    "task_dir",
]

EXECUTION_SCHEMA = "contentops.image-execution/v1"
LEASE_SCHEMA = "contentops.image-execution-lease/v1"
RESOLUTION_SCHEMA = "contentops.image-execution-resolution/v1"

#: Where one task's state lives, relative to the project. Mirrors
#: ``scripts/image_task.py`` so both surfaces read the same files.
TASK_ROOT = Path("image-tasks")
STATE_FILE = "execution.json"
LEASE_FILE = "lease.json"
TASK_FILE = "task.json"
SELECTION_FILE = "selection.json"

#: A lease older than this is not taken over automatically; a person is told how
#: to inspect and clear it. The number only decides when to raise the question.
LEASE_TTL_SECONDS = 30 * 60


class ExecutionStateError(RuntimeError):
    """The task cannot be executed in its current state."""


class ExecutionBusy(ExecutionStateError):
    """Another run holds the lease, or an unknown outcome is unresolved."""


def _now(now: Optional[datetime] = None) -> str:
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z")


def _read_json(path: Path) -> Dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ExecutionStateError(
            f"{path} is a {type(payload).__name__}, not an object")
    return payload


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(dict(payload), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    os.replace(temporary, path)


# ---------------------------------------------------------------------------
# locations
# ---------------------------------------------------------------------------


def task_dir(project: Path, task_id: str) -> Path:
    task_id = str(task_id or "").strip()
    if not task_id or "/" in task_id or "\\" in task_id or task_id in (".", ".."):
        raise route.TaskFormatError(
            f"task id {task_id!r} is not one path component")
    return Path(project) / TASK_ROOT / task_id


def state_path(project: Path, task_id: str) -> Path:
    return task_dir(project, task_id) / STATE_FILE


def lease_path(project: Path, task_id: str) -> Path:
    return task_dir(project, task_id) / LEASE_FILE


def task_digest(task: Mapping[str, Any]) -> str:
    """A stable digest of the task the owner approved.

    The selection binds this digest, so editing the prompts, the picture count or
    the import directory after the choice cancels the choice instead of quietly
    reusing an approval for different work.
    """
    canonical = json.dumps(dict(task), sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_state(project: Path, task_id: str) -> Dict[str, Any]:
    path = state_path(project, task_id)
    if not path.is_file():
        return {
            "schema": EXECUTION_SCHEMA,
            "task_id": str(task_id),
            "status": "NOT_STARTED",
            "runs": [],
        }
    return _read_json(path)


# ---------------------------------------------------------------------------
# the lease
# ---------------------------------------------------------------------------


def read_lease(project: Path, task_id: str) -> Optional[Dict[str, Any]]:
    path = lease_path(project, task_id)
    if not path.is_file():
        return None
    try:
        return _read_json(path)
    except (OSError, ValueError, ExecutionStateError):
        return {"schema": LEASE_SCHEMA, "unreadable": True, "path": str(path)}


def acquire_lease(project: Path, task_id: str, *,
                  now: Optional[datetime] = None) -> Dict[str, Any]:
    """Create the one lease for this task, or refuse.

    ``O_EXCL`` is the whole mechanism: two processes cannot both win, and there
    is no read-then-write window. A stale lease is reported with the exact file
    to inspect; this module never deletes another run's evidence on its own.
    """
    path = lease_path(project, task_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    lease = {
        "schema": LEASE_SCHEMA,
        "task_id": str(task_id),
        "pid": os.getpid(),
        "started_at": _now(now),
    }
    try:
        descriptor = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        existing = read_lease(project, task_id) or {}
        raise ExecutionBusy(
            f"task {task_id!r} is already leased by pid {existing.get('pid')} "
            f"since {existing.get('started_at')}; a second run would race and "
            "could pay twice. If that process is gone, inspect "
            f"{path} and clear it with `--break-lease --note ...`"
        ) from exc
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(lease, indent=2) + "\n")
    return lease


def release_lease(project: Path, task_id: str) -> None:
    path = lease_path(project, task_id)
    try:
        path.unlink()
    except FileNotFoundError:
        return


# ---------------------------------------------------------------------------
# provider construction
# ---------------------------------------------------------------------------


def build_minimax_provider(work_dir: Path) -> Any:
    """The real MiniMax provider, wired exactly as the ops entry wired it.

    Kept here so the credential, the billing guard and the transport are resolved
    once and the gate and the child cannot disagree about which key is in force.
    """
    from contentops.media.billing_guard import BillingGuard
    from contentops.media.credentials import resolve_credential
    from contentops.media.minimax_image import MiniMaxMPlanImageProvider
    from contentops.media.transport import resolve_cli

    resolved = resolve_credential()
    guard = BillingGuard(base_url=_resolve_base_url(), credential=resolved.key)
    return MiniMaxMPlanImageProvider(
        guard=guard,
        work_dir=Path(work_dir),
        cli=resolve_cli(),
        transport_credential=resolved,
    )


def _resolve_base_url() -> str:
    base = (os.environ.get("CONTENTOPS_MINIMAX_BASE_URL") or "").strip()
    if base:
        return base
    from contentops.media.transport import resolve_cli

    cli = resolve_cli()
    if not cli:
        return ""
    from process_utils import hidden_run

    prefix = list(cli) if isinstance(cli, (list, tuple)) else [cli]
    result = hidden_run(prefix + ["config", "show", "--output", "json"], timeout=60)
    if result.returncode != 0:
        return ""
    try:
        return str(json.loads(result.stdout or "{}").get("base_url") or "")
    except json.JSONDecodeError:
        return ""


def default_provider_factory(work_dir: Path) -> Callable[[], Any]:
    return lambda: build_minimax_provider(work_dir)


# ---------------------------------------------------------------------------
# execution
# ---------------------------------------------------------------------------


def _record_round(selection: Mapping[str, Any], *, delta: int) -> Dict[str, Any]:
    updated = dict(selection)
    used = updated.get("rounds_used", 0)
    if not isinstance(used, int) or isinstance(used, bool):
        used = 0
    updated["rounds_used"] = max(0, used + delta)
    return updated


def _write_selection(project: Path, task_id: str, selection: Mapping[str, Any]) -> Path:
    path = task_dir(project, task_id) / SELECTION_FILE
    _write_json(path, selection)
    return path


def _append_run(state: Dict[str, Any], run: Mapping[str, Any]) -> Dict[str, Any]:
    updated = dict(state)
    runs = list(updated.get("runs") or [])
    runs.append(dict(run))
    updated["runs"] = runs
    updated["status"] = run.get("status")
    updated["updated_at"] = run.get("at")
    return updated


def execute_task(
    project: Path,
    task_id: str,
    *,
    now: Optional[datetime] = None,
    environment: Optional[Mapping[str, str]] = None,
    host_tools: Optional[Mapping[str, str]] = None,
    provider_factory: Optional[Callable[[], Any]] = None,
    request_factory: Optional[Callable[[Mapping[str, Any]], Any]] = None,
    out_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run the chosen provider once, or refuse with the reason.

    ``provider_factory`` and ``request_factory`` exist so a test can prove a
    refused task never reaches the provider: substitute a spy and assert it was
    never constructed.
    """
    project = Path(project)
    task_id = str(task_id or "").strip()
    base = task_dir(project, task_id)

    task_path = base / TASK_FILE
    if not task_path.is_file():
        raise route.TaskFormatError(
            f"{task_path} does not exist; an executable task has at least one "
            "image entry, and a command line is not a task file")
    task = _read_json(task_path)
    task.setdefault("task_id", task_id)
    images = task.get("images")
    if (not isinstance(images, list) or not images) and \
            task.get("needs_generative") is False:
        return {
            "action": "DETERMINISTIC_ONLY",
            "task_id": task_id,
            "note": ("this task needs no generative picture, so no provider choice "
                     "and no round are involved"),
        }
    if not isinstance(images, list) or not images:
        raise route.TaskFormatError(
            f"{task_path} declares no images; there is nothing to generate")

    selection_path = base / SELECTION_FILE
    if not selection_path.is_file():
        raise route.ProviderSelectionRequired(
            "no recorded provider choice for this task. Ask the owner to choose: "
            f"{list(route.PROVIDERS)}")
    selection = route.load_selection(selection_path)

    if str(selection.get("content_sha256") or "") and \
            str(selection.get("content_sha256")) != task_digest(task):
        raise route.ProviderSelectionRequired(
            "SELECTION_CONTENT_CHANGED: the task was edited after the owner chose "
            "a provider, so that choice covered different work; ask again")

    state = load_state(project, task_id)
    if str(state.get("status") or "") == "UNKNOWN_OUTCOME":
        raise ExecutionBusy(
            "this task's last attempt ended in an unknown outcome; an image may "
            "exist and may have cost quota. A person must reconcile it with "
            "`--resolve-unknown` before another round is authorised")

    route.require_selection(
        selection,
        task_id=task_id,
        image_count=len(images),
        rounds_used=selection.get("rounds_used", 0),
    )

    capabilities = route.probe(environment=environment, host_tools=host_tools)
    plan = route.plan_execution(task, selection, capabilities)
    if plan.get("action") != "PROVIDER_CALL":
        # Deterministic, host-native or manual: nothing is dispatched here and no
        # round is consumed.
        state = _append_run(state, {
            "schema": EXECUTION_SCHEMA,
            "at": _now(now),
            "status": str(plan.get("action")),
            "provider": plan.get("provider"),
            "provider_call": False,
            "rounds_used": selection.get("rounds_used", 0),
            "note": plan.get("note", ""),
        })
        _write_json(state_path(project, task_id), state)
        return {"action": str(plan.get("action")), "plan": plan, "state": state}

    provider_name = str(selection.get("provider") or "")
    capability = capabilities.get(provider_name, {})
    if str(capability.get("cost") or "") == "UNKNOWN" and \
            selection.get("cash_budget") is not None and \
            not selection.get("acknowledge_unknown_cost"):
        raise route.ProviderSelectionRequired(
            "SELECTION_BUDGET_UNMEASURABLE: this provider's cost is UNKNOWN, so a "
            "cash budget cannot stop it. Record the choice with "
            "`--acknowledge-unknown-cost` or remove the cash budget; a budget that "
            "cannot be enforced must not look like one that is")

    work_dir = Path(out_dir) if out_dir is not None else base / "work"
    attempt = GenerationAttemptRecord(
        provider=provider_name,
        modality="image",
        fingerprint=task_digest(task),
        attempt_number=int(selection.get("rounds_used") or 0) + 1,
    )
    reserved: Dict[str, Any] = dict(selection)
    outcome: Optional[Any] = None
    failure: Optional[BaseException] = None
    leased = False
    try:
        acquire_lease(project, task_id, now=now)
        leased = True
        reserved = _record_round(selection, delta=1)
        reserved["last_reserved_at"] = _now(now)
        _write_selection(project, task_id, reserved)
        attempt.write(work_dir)
        attempt.task_created = False

        outcome = _dispatch(
            task, selection, work_dir=work_dir,
            provider_factory=provider_factory, request_factory=request_factory,
            attempt=attempt,
        )
    except BaseException as exc:  # noqa: BLE001 - the lease must be released
        failure = exc
    finally:
        try:
            if outcome is not None:
                attempt.mark_succeeded(
                    _asset_sha256(outcome), _receipt_ref(outcome))
                attempt.write(work_dir)
                final = _record_delivery(reserved, count=1, at=_now(now))
                _write_selection(project, task_id, final)
                state = _append_run(state, {
                    "schema": EXECUTION_SCHEMA,
                    "at": _now(now),
                    "status": "SUCCEEDED",
                    "provider": provider_name,
                    "provider_call": not bool(getattr(outcome, "reused", False)),
                    "reused": bool(getattr(outcome, "reused", False)),
                    "asset_sha256": _asset_sha256(outcome),
                    "attempt_id": attempt.attempt_id,
                    "rounds_used": final.get("rounds_used"),
                    "images_delivered": final.get("images_delivered"),
                })
            elif failure is not None and leased:
                attempt.mark_failed(type(failure).__name__, str(failure))
                attempt.write(work_dir)
                unknown = attempt.task_created and isinstance(
                    failure, (TimeoutError, KeyboardInterrupt))
                refunded = not attempt.task_created
                final = _record_round(reserved, delta=-1) if refunded else reserved
                final["last_failed_at"] = _now(now)
                _write_selection(project, task_id, final)
                state = _append_run(state, {
                    "schema": EXECUTION_SCHEMA,
                    "at": _now(now),
                    "status": "UNKNOWN_OUTCOME" if unknown else "FAILED",
                    "provider": provider_name,
                    "provider_call": bool(attempt.task_created),
                    "failure_class": type(failure).__name__,
                    "refunded": refunded,
                    "attempt_id": attempt.attempt_id,
                    "rounds_used": final.get("rounds_used"),
                    "detail": str(failure)[:400],
                })
            if outcome is not None or (failure is not None and leased):
                _write_json(state_path(project, task_id), state)
        finally:
            if leased:
                release_lease(project, task_id)

    if failure is not None:
        raise failure
    return {
        "action": "PROVIDER_CALL",
        "task_id": task_id,
        "provider": provider_name,
        "status": "SUCCEEDED",
        "reused": bool(getattr(outcome, "reused", False)),
        "asset_sha256": _asset_sha256(outcome),
        "attempt_id": attempt.attempt_id,
        "rounds_used": state.get("runs", [{}])[-1].get("rounds_used"),
        "images_delivered": state.get("runs", [{}])[-1].get("images_delivered"),
        "state": state,
    }


def _record_delivery(selection: Mapping[str, Any], *, count: int,
                     at: str) -> Dict[str, Any]:
    updated = dict(selection)
    delivered = updated.get("images_delivered", 0)
    if not isinstance(delivered, int) or isinstance(delivered, bool):
        delivered = 0
    updated["images_delivered"] = delivered + count
    updated["last_delivered_at"] = at
    return updated


def _dispatch(task: Mapping[str, Any], selection: Mapping[str, Any], *,
              work_dir: Path,
              provider_factory: Optional[Callable[[], Any]],
              request_factory: Optional[Callable[[Mapping[str, Any]], Any]],
              attempt: GenerationAttemptRecord) -> Any:
    entries = [entry for entry in (task.get("images") or []) if isinstance(entry, dict)]
    approved = selection.get("image_count")
    if isinstance(approved, int) and len(entries) > approved:
        raise route.ProviderSelectionRequired(
            f"SELECTION_COUNT_EXCEEDED: the task asks for {len(entries)} picture(s) "
            f"against an approved {approved}")
    delivered = selection.get("images_delivered", 0) or 0
    if isinstance(approved, int) and isinstance(delivered, int) and \
            delivered >= approved:
        raise route.ProviderSelectionRequired(
            f"SELECTION_COUNT_EXHAUSTED: {delivered} of {approved} approved "
            "picture(s) already delivered; another needs a new answer")

    entry = entries[min(delivered, len(entries) - 1)]
    request = (request_factory or _default_request)(entry)

    factory = provider_factory or default_provider_factory(work_dir)
    provider = factory()
    # From here a provider task may exist: a failure is a recovery problem, not
    # a free retry.
    attempt.task_created = True
    attempt.write(work_dir)
    return provider.generate_image(request)


def _default_request(entry: Mapping[str, Any]) -> Any:
    from contentops.media.image_contract import ImageRequest

    return ImageRequest(
        prompt=str(entry.get("prompt") or ""),
        width=int(entry.get("width") or 0) or None,
        height=int(entry.get("height") or 0) or None,
        seed=entry.get("seed"),
    )


def _asset_sha256(outcome: Any) -> Optional[str]:
    receipt = getattr(outcome, "receipt", None)
    if receipt is None:
        return None
    return str(getattr(receipt, "output_sha256", "") or "") or None


def _receipt_ref(outcome: Any) -> Optional[str]:
    receipt = getattr(outcome, "receipt", None)
    if receipt is None:
        return None
    path = getattr(receipt, "canonical_path", "") or ""
    return str(path) or None


# ---------------------------------------------------------------------------
# human resolution of an unknown outcome
# ---------------------------------------------------------------------------


def resolve_unknown(project: Path, task_id: str, *, decision: str, note: str,
                    resolved_by: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Record a person's answer about an attempt that may have produced a file.

    Only a human may call this. ``ACCEPT_MISSING`` says no image exists and the
    quota is written off; ``CONFIRM_DELIVERED`` says the file was found and the
    delivery is counted. The round is never refunded here: an unknown outcome
    that turned out fine still cost a round, and one that produced nothing still
    cannot be proven not to have.
    """
    project = Path(project)
    state = load_state(project, task_id)
    if str(state.get("status") or "") != "UNKNOWN_OUTCOME":
        raise ExecutionStateError(
            f"task {task_id!r} is {state.get('status')!r}, not UNKNOWN_OUTCOME; "
            "there is nothing to resolve")
    if decision not in ("ACCEPT_MISSING", "CONFIRM_DELIVERED"):
        raise ExecutionStateError(
            f"decision {decision!r} must be ACCEPT_MISSING or CONFIRM_DELIVERED")
    if not str(resolved_by or "").strip() or route.names_an_assistant(resolved_by):
        raise route.ProviderSelectionRequired(
            "an assistant may not resolve an unknown provider outcome; a person "
            "must state what happened")
    if not str(note or "").strip():
        raise ExecutionStateError("a resolution needs a written note")

    receipt = {
        "schema": RESOLUTION_SCHEMA,
        "task_id": str(task_id),
        "decision": decision,
        "note": str(note).strip(),
        "resolved_by": str(resolved_by).strip(),
        "resolved_at": _now(now),
    }
    state = _append_run(state, {
        "schema": EXECUTION_SCHEMA,
        "at": receipt["resolved_at"],
        "status": "RESOLVED",
        "provider_call": False,
        "decision": decision,
        "resolved_by": receipt["resolved_by"],
    })
    _write_json(state_path(project, task_id), state)

    receipts = project / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    target = receipts / f"image-execution-resolution-{task_id}.json"
    _write_json(target, receipt)
    return {"action": "resolve-unknown", "task_id": task_id, "receipt": receipt,
            "state": state}
