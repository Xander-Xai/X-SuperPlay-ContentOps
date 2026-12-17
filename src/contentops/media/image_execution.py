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
import re
import uuid
from contextlib import contextmanager
from functools import wraps
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from contentops.media import image_provider_route as route
from contentops.media.paid_lease import PaidLeaseBlocked, _request_lock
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
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(dict(payload), stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# locations
# ---------------------------------------------------------------------------


def task_dir(project: Path, task_id: str) -> Path:
    task_id = str(task_id or "").strip()
    if not task_id or Path(task_id).name != task_id or "/" in task_id or "\\" in task_id or task_id in (".", ".."):
        raise route.TaskFormatError(
            f"task id {task_id!r} is not one path component")
    path = Path(project) / TASK_ROOT / task_id
    if (path.resolve().parent != (Path(project).resolve() / TASK_ROOT) or path.is_symlink()):
        raise route.TaskFormatError("Task storage must be inside the selected project")
    return path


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
                  now: Optional[datetime] = None, kernel_guarded: bool = False) -> Dict[str, Any]:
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
        "kernel_guarded": kernel_guarded,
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


@contextmanager
def task_lock(project, task_id, *, recovery=False):
    """Share the existing cross-platform, kernel-released billing mutex."""
    try:
        with _request_lock(task_dir(project, task_id), "image-task"):
            if not recovery and read_lease(project, task_id) is not None:
                raise ExecutionBusy("A task lease remains; reconcile before continuing")
            yield
    except PaidLeaseBlocked as exc:
        raise ExecutionBusy("Another operation owns this image task") from exc


def serialized(func):
    @wraps(func)
    def locked(project, task_id, *args, **kwargs):
        with task_lock(project, task_id):
            return func(project, task_id, *args, **kwargs)
    return locked


def project_binding(project):
    return hashlib.sha256(os.fsencode(os.path.normcase(str(Path(project).resolve())))).hexdigest()


def cancellation_path(project, task_id, grant):
    # Hash the grant identifier: local metadata must never become a path component.
    key = hashlib.sha256(str(grant.get("grant_id") or "").encode("utf-8")).hexdigest()
    return task_dir(project, task_id) / "revoked" / key


def bound_selection(project, task_id, task, selection):
    if (not selection or not selection.get("grant_id") or str(task.get("task_id")) != task_id
            or selection.get("project_sha256") != project_binding(project)
            or selection.get("content_sha256") != task_digest(task)):
        raise route.ProviderSelectionRequired("SELECTION_CONTENT_CHANGED: obtain a current project/task-bound choice")
    if (selection.get("cancelled") or task.get("cancelled") or
            cancellation_path(project, task_id, selection).is_file()):
        raise route.ProviderSelectionRequired("This task or grant is cancelled")
    return selection


def current_probe(*, environment=None, host_tools=None):
    return route.probe(environment=environment, host_tools=host_tools,
                       credential_resolver=route.official_credential_resolver
                       if environment is None else None)


def enforce_cash_cap(selection, capability):
    if selection.get("cash_budget") is not None and capability.get("cost") == "UNKNOWN":
        raise route.ProviderSelectionRequired("SELECTION_BUDGET_UNMEASURABLE: cannot enforce a hard cash cap; stop or obtain a different explicit grant")


def _result_receipt_dir(project: Path, task_id: str) -> Path:
    key = hashlib.sha256(task_id.encode("utf-8")).hexdigest()
    return Path(project) / "receipts" / "image-returns" / key


def result_receipt_path(project: Path, task_id: str, image_id: str) -> Path:
    key = hashlib.sha256(image_id.encode("utf-8")).hexdigest()
    return _result_receipt_dir(project, task_id) / f"{key}.json"


def _slot_receipt(project: Path, task_id: str, image_id: str) -> Dict[str, Any]:
    current = result_receipt_path(project, task_id, image_id)
    if current.is_file():
        return _read_json(current)
    # Read older flat receipts only when their exact tuple matches the request.
    # Never write that ambiguous legacy path again.
    legacy = Path(project) / "receipts" / f"image-import-{task_id}-{image_id}.json"
    entry = _read_json(legacy)
    if entry.get("task_id") != task_id or entry.get("image_id") != image_id:
        raise ExecutionStateError("No receipt matching this exact image task and slot")
    return entry


def _ensure_distinct_return(project: Path, asset: Mapping[str, Any]) -> None:
    from itertools import chain
    task = asset["task_id"]
    current = _result_receipt_dir(project, task).glob("*.json")
    legacy = (Path(project) / "receipts").glob("image-import-*.json")
    for previous in chain(current, legacy):
        other = _read_json(previous)
        if (other.get("task_id") == task and other.get("grant_id") == asset["grant_id"]
                and other.get("image_id") != asset["image_id"]
                and other.get("sha256") == asset["sha256"]):
            raise ExecutionStateError("This result is already counted for another slot")


def record_asset_return(project: Path, receipt: Mapping[str, Any]) -> Path:
    """Keep a content-addressed origin even if the mutable slot is redelivered."""
    project = Path(project).resolve()
    digest = str(receipt["sha256"])
    path = (project / receipt["path"]).resolve()
    if (not re.fullmatch(r"[0-9a-f]{64}", digest) or not path.is_relative_to(project)
            or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
        raise ExecutionStateError("Returned asset and receipt digest must match")
    _ensure_distinct_return(project, receipt)
    origin = project / "receipts" / "image-origins" / digest
    # Use stable, path-independent content recognition without making one
    # task's mutable slot record the only evidence of the asset's origin.
    identity = json.dumps([receipt[k] for k in ("task_id", "image_id", "grant_id")],
                          ensure_ascii=False).encode("utf-8")
    _write_json(origin / (hashlib.sha256(identity).hexdigest() + ".json"), receipt)
    target = result_receipt_path(project, receipt["task_id"], receipt["image_id"])
    _write_json(target, receipt)
    return target


def is_known_provider_asset(project: Path, path: Path) -> bool:
    """Recognize moved/copied bytes for this project, plus legacy slot receipts."""
    project, path = Path(project).resolve(), Path(path).resolve()
    receipts = project / "receipts"
    current = tuple(receipts.glob("image-import-*.json"))
    archive = receipts / "image-origins"
    if not current and not archive.is_dir():
        return False
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if any((archive / digest).glob("*.json")):
        return True
    for candidate in current:
        rec = _read_json(candidate)
        if (rec.get("schema") == route.IMPORT_SCHEMA and rec.get("generated") is True
                and (rec.get("sha256") == digest or
                     isinstance(rec.get("path"), str) and (project / rec["path"]).resolve() == path)):
            return True
    return False


def _provider_result(task_id, image_id, selection, project, path, digest, quality, *, kind="provider_call"):
    return {"schema": route.IMPORT_SCHEMA, "task_id": task_id, "image_id": image_id,
            "grant_id": selection["grant_id"], "content_sha256": selection["content_sha256"],
            "provider": selection["provider"], "provider_kind": kind,
            "path": path.relative_to(project.resolve()).as_posix(), "sha256": digest,
            "technical_qc": quality, "generated": True, "evidence_capable": False,
            "production_ready": False, "human_review": "PENDING_FOUNDER_REVIEW"}


@serialized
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
    expected_provider: Optional[str] = None,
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
    if task.get("needs_generative") is False:
        return {
            "action": "DETERMINISTIC_ONLY",
            "task_id": task_id,
            "note": ("this task needs no generative picture, so no provider choice "
                     "and no round are involved"),
        }
    if not isinstance(images, list) or not images or any(not isinstance(e, dict) for e in images):
        raise route.TaskFormatError(
            f"{task_path} declares no images; there is nothing to generate")

    slot_ids = [str(e.get("id") or f"image-{i}") for i, e in enumerate(images, 1)]
    if (len(set(slot_ids)) != len(slot_ids) or
            any(not e or Path(e).name != e or "/" in e or chr(92) in e or e in (".", "..")
                for e in slot_ids)):
        raise route.TaskFormatError("Image slots must have distinct, plain identifiers")

    selection_path = base / SELECTION_FILE
    if not selection_path.is_file():
        raise route.ProviderSelectionRequired(
            "no recorded provider choice for this task. Ask the owner to choose: "
            f"{list(route.PROVIDERS)}")
    selection = route.load_selection(selection_path)

    bound_selection(project, task_id, task, selection)

    state = load_state(project, task_id)
    if str(state.get("status") or "") == "UNKNOWN_OUTCOME":
        raise ExecutionBusy(
            "this task's last attempt ended in an unknown outcome; an image may "
            "exist and may have cost quota. A person must reconcile it with "
            "`--resolve-unknown` before another round is authorised")

    pending = state.get("pending_handoff")
    if pending is not None and not isinstance(pending, dict):
        raise ExecutionStateError("Unreadable in-progress handoff")
    if pending and pending.get("grant_id") != selection.get("grant_id"):
        # An explicit new grant may supersede an interrupted reservation. It
        # cannot inherit the old runner's plan or its counters.
        state = {key: value for key, value in state.items() if key != "pending_handoff"}
        pending = None
    rounds_before = selection.get("rounds_used", 0)
    if pending:
        before = pending.get("rounds_before")
        if (type(before) is not int or before < 0 or rounds_before not in (before, before + 1)
                or pending.get("task_id") != task_id
                or pending.get("provider") != selection.get("provider")
                or pending.get("content_sha256") != task_digest(task)):
            raise ExecutionStateError("Handoff reservation does not match this task and round")
        rounds_before = before
    planning_selection = {**selection, "rounds_used": rounds_before}
    route.require_selection(
        planning_selection,
        task_id=task_id,
        image_count=len(images),
        provider=expected_provider,
    )

    capabilities = current_probe(environment=environment, host_tools=host_tools)
    enforce_cash_cap(selection, capabilities.get(selection.get("provider"), {}))
    plan = route.plan_execution(task, planning_selection, capabilities)
    if plan["action"] != "DETERMINISTIC_ONLY" and any(
            str(e.get("role", "")).strip().casefold() in {"data", "evidence", "screenshot"} for e in images):
        raise route.TaskFormatError("Data/evidence slots require deterministic or genuine media; split them from the generation batch")
    if pending and pending.get("action") != plan["action"]:
        raise ExecutionStateError("Cannot change an interrupted handoff's action")
    if plan["action"] in {"HOST_NATIVE_CALL", "CREATE_HANDOFF"}:
        # Commit the intended handoff before reserving quota. No instruction
        # leaves this call until both files and final state have been written.
        path = base / "handoff.json"
        previous = _read_json(path) if path.is_file() else None
        same_grant = previous is not None and previous.get("grant_id") == selection.get("grant_id")
        if same_grant and pending is None:
            raise ExecutionBusy("Handoff already issued for this grant; inspect status/import, do not regenerate")
        if pending is None:
            pending = {"task_id": task_id, "grant_id": selection["grant_id"],
                       "provider": selection["provider"], "content_sha256": task_digest(task),
                       "action": plan["action"], "rounds_before": rounds_before, "at": _now(now)}
        handoff = route.new_handoff(task, planning_selection, created_at=pending["at"],
                                    host_native=plan["action"] == "HOST_NATIVE_CALL")
        if same_grant and previous != handoff:
            raise ExecutionStateError("The existing handoff differs from its reservation; inspect it")
        if "pending_handoff" not in state:
            state = {**state, "status": "HANDOFF_RESERVING", "pending_handoff": pending}
            _write_json(state_path(project, task_id), state)
        if selection.get("rounds_used", 0) == rounds_before:
            _write_selection(project, task_id, _record_round(planning_selection, delta=1))
        if not same_grant:
            _write_json(path, handoff)
        plan["handoff"] = handoff
        plan["quota_reserved"] = True
        plan["provider_called_here"] = False
        state.pop("pending_handoff", None)

    if plan.get("action") != "PROVIDER_CALL":
        # No external provider is dispatched here. A native/manual handoff does
        # reserve exactly one owner-approved batch round, however.
        state = _append_run(state, {
            "schema": EXECUTION_SCHEMA,
            "at": _now(now),
            "status": str(plan.get("action")),
            "provider": plan.get("provider"),
            "provider_call": False,
            "rounds_used": rounds_before + int(bool(plan.get("quota_reserved"))),
            "note": plan.get("note", ""),
        })
        _write_json(state_path(project, task_id), state)
        bound_selection(project, task_id, task, selection)
        return {"action": str(plan.get("action")), "plan": plan, "state": state}

    provider_name = str(selection.get("provider") or "")
    task_work = base.resolve() / "work"
    work_dir = Path(out_dir).resolve() if out_dir is not None else task_work.resolve()
    if not work_dir.is_relative_to(task_work):
        raise route.TaskFormatError("Output must stay inside this task's image-tasks/<id>/work subtree")
    slot_index = int(selection.get("images_delivered", 0))
    if slot_index >= len(slot_ids):
        raise route.ProviderSelectionRequired("Every requested slot is already delivered")
    slot_id = slot_ids[slot_index]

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
        acquire_lease(project, task_id, now=now, kernel_guarded=True)
        leased = True
        reserved = _record_round(selection, delta=1)
        reserved["last_reserved_at"] = _now(now)
        # Write ahead of both budget reservation and dispatch. A killed process
        # cannot present an inconclusive call as retryable. Resolution sets
        # absolute counters idempotently, even after an interrupted multi-file save.
        pending = {"schema": EXECUTION_SCHEMA, "at": _now(now), "status": "UNKNOWN_OUTCOME",
                   "attempt_id": attempt.attempt_id, "rounds_used": reserved["rounds_used"],
                   "images_before": selection.get("images_delivered", 0),
                   "provider": provider_name, "image_id": slot_id,
                   "grant_id": selection["grant_id"], "content_sha256": task_digest(task),
                   "work_dir": work_dir.relative_to(project.resolve()).as_posix()}
        _write_json(state_path(project, task_id), _append_run(state, pending))
        _write_selection(project, task_id, reserved)
        attempt.write(work_dir)
        attempt.task_created = False

        bound_selection(project, task_id, task, selection)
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
                asset = getattr(outcome, "asset", None)
                if asset is None:
                    raise ExecutionStateError("Provider result needs reconciliation: no usable image asset")
                output_path = Path(asset.canonical_path).resolve()
                if not output_path.is_relative_to(work_dir):
                    raise ExecutionStateError("Provider result needs reconciliation: unbound output directory")
                record_asset_return(project, _provider_result(
                    task_id, slot_id, selection, project, output_path,
                    _asset_sha256(outcome), asset.technical_qc))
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
                unknown = attempt.task_created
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
                    "images_before": selection.get("images_delivered", 0),
                    "image_id": slot_id, "grant_id": selection["grant_id"],
                    "content_sha256": task_digest(task),
                    "work_dir": work_dir.relative_to(project.resolve()).as_posix(),
                    "attempt_id": attempt.attempt_id,
                    "rounds_used": final.get("rounds_used"),
                    "detail": attempt.failure_reason,
                })
            if outcome is not None or (failure is not None and leased):
                _write_json(state_path(project, task_id), state)
        finally:
            if leased:
                release_lease(project, task_id)

    if failure is not None:
        raise failure
    bound_selection(project, task_id, task, selection)  # do not hand out revoked results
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


@serialized
def returned_asset(project: Path, task_id: str, image_id: str) -> Dict[str, Any]:
    """Validated technical input for an existing consumer, never rights/human approval."""
    project = Path(project)
    base = task_dir(project, task_id)
    task = _read_json(base / TASK_FILE)
    task.setdefault("task_id", task_id)
    grant = bound_selection(project, task_id, task, route.load_selection(base / SELECTION_FILE))
    ids = {str(e.get("id") or f"image-{i}") for i, e in enumerate(task["images"], 1)}
    if image_id not in ids or "/" in image_id or chr(92) in image_id:
        raise route.TaskFormatError("Not a current image slot")
    state = load_state(project, task_id)
    if state.get("status") == "UNKNOWN_OUTCOME":
        raise ExecutionBusy("Unreconciled provider outcome")
    if state.get("status") == "HANDOFF_RESERVING":
        raise ExecutionBusy("Finish the interrupted handoff reservation before consuming results")
    rec = _slot_receipt(project, task_id, image_id)
    if any(rec.get(k) != val for k, val in (("schema", route.IMPORT_SCHEMA),
           ("grant_id", grant["grant_id"]), ("content_sha256", task_digest(task)),
           ("provider", grant["provider"]), ("task_id", task_id), ("image_id", image_id))):
        raise route.TaskFormatError("Result does not match the current grant and slot")
    if grant["provider"] in {route.CHATGPT_WEB_MANUAL, route.CODEX_IMAGEGEN}:
        handoff = _read_json(base / "handoff.json")
        if not any(e.get("id") == image_id and (e.get("imported") or {}).get("sha256") == rec.get("sha256")
                   for e in handoff["images"]):
            raise route.TaskFormatError("Return not committed to this handoff")
    path = (project / rec["path"]).resolve()
    if (not path.is_relative_to(project.resolve()) or not path.is_file() or
            hashlib.sha256(path.read_bytes()).hexdigest() != rec.get("sha256")):
        raise route.TaskFormatError("Returned asset missing or changed")
    return rec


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

    if delivered >= len(entries):
        raise route.ProviderSelectionRequired("Every requested slot is already delivered")
    entry = entries[delivered]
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


@serialized
def resolve_unknown(project: Path, task_id: str, *, decision: str, note: str,
                    resolved_by: str, now: Optional[datetime] = None, image_id: Optional[str] = None,
                    file_path: Optional[Path] = None, sha256: Optional[str] = None) -> Dict[str, Any]:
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

    run = state["runs"][-1]
    base = task_dir(project, task_id)
    task = _read_json(base / TASK_FILE)
    task.setdefault("task_id", task_id)
    grant = route.load_selection(base / SELECTION_FILE)
    if ("images_before" not in run or "rounds_used" not in run or
            run.get("grant_id") != grant.get("grant_id") or
            run.get("provider") != grant.get("provider")):
        raise ExecutionStateError("Unknown attempt lacks matching grant reservation; reconcile offline")

    result = None
    if decision == "CONFIRM_DELIVERED":
        bound_selection(project, task_id, task, grant)
        if (image_id != run.get("image_id") or not image_id or not file_path
                or not re.fullmatch(r"[0-9a-f]{64}", str(sha256 or ""))
                or run.get("content_sha256") != task_digest(task)):
            raise ExecutionStateError("CONFIRM_DELIVERED needs the reserved --image, actual --file and its --sha256")
        path = (project / file_path).resolve()
        work = (project / run["work_dir"]).resolve()
        if (not work.is_relative_to(base.resolve() / "work") or not path.is_relative_to(work)
                or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != sha256):
            raise ExecutionStateError("Recovered file not in the attempt output directory or SHA does not match")
        from contentops.media.image_qc import measure_image
        qc = measure_image(path)
        slot = task["images"][run["images_before"]]
        if (not qc.approved or any(slot.get(d) and slot[d] != getattr(qc, d) for d in ("width", "height"))
                or run["images_before"] + 1 > grant["image_count"]):
            raise ExecutionStateError("Recovered file failed decode, slot dimensions or authorized image count")
        result = _provider_result(task_id, image_id, grant, project, path, sha256,
                                  qc.as_dict(), kind="operator_reconciled")
        _ensure_distinct_return(project, result)
    elif image_id is not None or file_path is not None or sha256 is not None:
        raise ExecutionStateError("ACCEPT_MISSING cannot carry a delivered asset")

    receipt = {"schema": RESOLUTION_SCHEMA, "task_id": task_id, "decision": decision,
               "note": str(note).strip(), "resolved_by": str(resolved_by).strip(),
               "resolved_at": _now(now), "attempt_id": run["attempt_id"],
               "result": result}
    existing = state.get("pending_resolution")
    if existing is not None:
        comparables = ("decision", "attempt_id", "resolved_by", "result")
        if any(existing.get(key) != receipt[key] for key in comparables):
            raise ExecutionStateError("An interrupted resolution must resume with the same evidence and outcome")
        receipt = existing
    else:
        # Commit the intended resolution first. All subsequent records are
        # idempotent writes; consumers remain blocked until final state.
        state = {**state, "pending_resolution": receipt}
        _write_json(state_path(project, task_id), state)

    if result is not None:
        record_asset_return(project, result)
    grant["rounds_used"] = max(grant.get("rounds_used", 0), run["rounds_used"])
    if result is not None:
        grant["images_delivered"] = max(grant.get("images_delivered", 0), run["images_before"] + 1)
    _write_selection(project, task_id, grant)
    state = _append_run(state, {
        "schema": EXECUTION_SCHEMA, "at": receipt["resolved_at"], "status": "RESOLVED",
        "provider_call": False, "decision": decision, "resolved_by": receipt["resolved_by"],
        "attempt_id": run["attempt_id"], "image_id": image_id, "asset_sha256": sha256,
        "rounds_used": grant["rounds_used"], "images_delivered": grant.get("images_delivered", 0)})
    state.pop("pending_resolution", None)
    receipts = project / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    target = receipts / f"image-execution-resolution-{task_id}.json"
    _write_json(target, receipt)
    _write_json(state_path(project, task_id), state)
    return {"action": "resolve-unknown", "task_id": task_id, "receipt": receipt,
            "state": state}
