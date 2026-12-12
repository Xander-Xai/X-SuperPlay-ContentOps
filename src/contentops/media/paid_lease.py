"""Cross-process durable reservations for billable provider requests.

Why this module exists
----------------------
A provider request that costs money must be created at most once per distinct
request identity, across processes, restarts and checkouts. A cache is not a
guard: it can be deleted, and an output file can be missing while the provider
already billed. The only honest primitive is a durable, non-expiring state
record plus an OS advisory lock held for the duration of the call.

States and their meaning
------------------------
``RESERVED``
    A slot has been claimed but no request has been sent.
``RUNNING``
    A request may have left the machine. This state is *unknown billing*, not a
    failure. It is recoverable only through a matching provider task reference.
``SUCCEEDED``
    A billable request produced a result whose digest is recorded.
``DEFINITELY_NOT_SUBMITTED``
    Positive local evidence that no request was sent (for example, the lease was
    still ``RESERVED`` when the caller stopped). Re-issuing the same identity is
    permitted.
``AMBIGUOUS``
    The outcome is not knowable from local evidence -- a transport error after
    the request may have been accepted, a non-zero CLI exit that does not prove
    the provider refused, a provider success with no retrievable result. No new
    create for the same identity is permitted without explicit human
    reconciliation (see :meth:`PaidRequestLease.reconcile_as_not_submitted`).

Cross-process and cross-worktree scope
--------------------------------------
The state directory defaults to one machine-wide, account-scoped location
(``CONTENTOPS_BILLING_STATE_DIR`` overrides it). It is deliberately *not*
derived from the project or worktree, so two worktrees, two projects under the
same account, and two processes all share the same reservation for the same
request identity. Different identities use different keys and never block one
another.

Support boundary: the lock is an OS advisory lock (``msvcrt`` on Windows,
``fcntl`` on POSIX). It is reliable for processes on **one machine under one
OS user**. It is not a distributed lock and does not coordinate separate
machines or separate OS users that share an account; that case requires an
external coordinator and is out of scope here.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional


RESERVED = "RESERVED"
RUNNING = "RUNNING"
SUCCEEDED = "SUCCEEDED"
DEFINITELY_NOT_SUBMITTED = "DEFINITELY_NOT_SUBMITTED"
AMBIGUOUS = "AMBIGUOUS"
VALID_STATES = {RESERVED, RUNNING, SUCCEEDED, DEFINITELY_NOT_SUBMITTED, AMBIGUOUS}


class PaidLeaseBlocked(RuntimeError):
    """The request cannot safely create a new billable operation."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_billing_state_dir() -> Path:
    """The machine-wide, account-scoped billing state directory.

    Deliberately independent of the project and worktree so every checkout on
    this machine shares one reservation per request identity. An explicit
    ``state_dir`` argument or ``CONTENTOPS_BILLING_STATE_DIR`` overrides it.
    """
    configured = os.environ.get("CONTENTOPS_BILLING_STATE_DIR", "").strip()
    if configured:
        return Path(configured).expanduser()
    if os.name == "nt":
        return Path("D:/Data/ContentOps/billing")
    return Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "contentops" / "billing"


#: Backwards-compatible private alias.
_default_state_dir = default_billing_state_dir


def _canonical_digest(value: Dict[str, Any]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _atomic_write(path: Path, payload: Dict[str, Any]) -> None:
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    try:
        descriptor = os.open(temporary, flags, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        if os.name != "nt":
            os.chmod(path, 0o600)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


class PaidRequestLease:
    """A request-scoped OS lock plus a durable non-expiring state record."""

    def __init__(
        self,
        *,
        provider: str,
        modality: str,
        model: str,
        account_scope: str,
        fingerprint: str,
        work_dir: Path,
        state_dir: Optional[Path] = None,
        resume_task_ref_hash: Optional[str] = None,
        allow_explicit_regeneration: bool = False,
    ) -> None:
        if not all(isinstance(value, str) and value.strip() for value in
                   (provider, modality, model, account_scope, fingerprint)):
            raise PaidLeaseBlocked("provider, modality, model, account scope and fingerprint are required")
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", account_scope):
            raise PaidLeaseBlocked("account scope must be a stable non-secret identifier")
        identity = {
            "provider": provider,
            "modality": modality,
            "model": model,
            "account_scope_sha256": hashlib.sha256(account_scope.encode("utf-8")).hexdigest(),
            "fingerprint": fingerprint,
        }
        self.request_key = _canonical_digest(identity)
        self._identity = identity
        self._work_dir = Path(work_dir).expanduser().resolve()
        self._work_scope = hashlib.sha256(str(self._work_dir).encode("utf-8")).hexdigest()
        self._state_dir = Path(state_dir) if state_dir is not None else _default_state_dir()
        self._state_path = self._state_dir / f"{self.request_key}.json"
        self._lock_path = self._state_dir / f"{self.request_key}.lock"
        self._lock_fd: Optional[int] = None
        self._state: Optional[Dict[str, Any]] = None
        self._resume_task_ref_hash = resume_task_ref_hash
        self._allow_explicit_regeneration = allow_explicit_regeneration

    def __enter__(self) -> "PaidRequestLease":
        self._state_dir.mkdir(parents=True, exist_ok=True)
        self._lock_fd = os.open(self._lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            if os.fstat(self._lock_fd).st_size == 0:
                os.write(self._lock_fd, b"0")
                os.fsync(self._lock_fd)
            os.lseek(self._lock_fd, 0, os.SEEK_SET)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self._lock_fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._release_lock()
            raise PaidLeaseBlocked("PAID_REQUEST_BUSY: another process owns this request") from None
        except Exception:
            self._release_lock()
            raise

        try:
            state = self._read_state()
            if state is None:
                if self._matching_attempt_exists():
                    raise PaidLeaseBlocked("billing state is missing for an existing attempt; manual reconciliation required")
                state = {
                    "schema": "contentops.paid-request-lease/v1",
                    "request_key": self.request_key,
                    **self._identity,
                    "status": RESERVED,
                    "attempts": 0,
                    "work_scope_sha256": self._work_scope,
                    "created_at": _now(),
                    "updated_at": _now(),
                    "task_ref_hash": None,
                    "result_sha256": None,
                }
            elif state["status"] == RUNNING:
                resume_hash = self._resume_task_ref_hash
                recorded_hash = state.get("task_ref_hash")
                if not resume_hash or (recorded_hash and recorded_hash != resume_hash):
                    raise PaidLeaseBlocked("paid request is RUNNING without matching recoverable task state")
                if not re.fullmatch(r"sha256:[a-f0-9]{32}", resume_hash):
                    raise PaidLeaseBlocked("recovery task reference hash is invalid")
                # The provider task reference is first written to the private
                # recovery record and then bound here. If the process died in
                # that narrow gap, a caller that has independently verified its
                # private state can complete the missing binding without a new
                # create. A recorded but different hash always refuses.
                if not recorded_hash:
                    state["task_ref_hash"] = resume_hash
                    state["updated_at"] = _now()
                    _atomic_write(self._state_path, state)
                self._state = state
                return self
            elif state["status"] in {AMBIGUOUS, SUCCEEDED}:
                if not (self._allow_explicit_regeneration and state["status"] == SUCCEEDED):
                    raise PaidLeaseBlocked(
                        f"paid request is already {state['status']}; refusing another create"
                    )
            state["status"] = RESERVED
            state["attempts"] = int(state.get("attempts", 0)) + 1
            state["work_scope_sha256"] = self._work_scope
            state["updated_at"] = _now()
            _atomic_write(self._state_path, state)
            self._state = state
            return self
        except Exception:
            self._release_lock()
            raise

    def __exit__(self, exc_type, exc, traceback) -> None:
        self._release_lock()

    def _release_lock(self) -> None:
        descriptor = self._lock_fd
        self._lock_fd = None
        if descriptor is None:
            return
        try:
            os.lseek(descriptor, 0, os.SEEK_SET)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(descriptor, fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            os.close(descriptor)

    def _read_state(self) -> Optional[Dict[str, Any]]:
        if not self._state_path.exists():
            return None
        try:
            payload = json.loads(self._state_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            raise PaidLeaseBlocked("billing state is corrupt; manual reconciliation required") from None
        if (not isinstance(payload, dict)
                or payload.get("schema") != "contentops.paid-request-lease/v1"
                or payload.get("request_key") != self.request_key
                or any(payload.get(key) != value for key, value in self._identity.items())
                or payload.get("status") not in VALID_STATES
                or not isinstance(payload.get("attempts"), int)):
            raise PaidLeaseBlocked("billing state is invalid or mismatched; manual reconciliation required")
        return payload

    def _matching_attempt_exists(self) -> bool:
        attempts = self._work_dir / "attempts"
        if not attempts.is_dir():
            return False
        for path in attempts.glob("*.json"):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                raise PaidLeaseBlocked("an attempt record is unreadable; billing state cannot be trusted") from None
            if (isinstance(payload, dict)
                    and payload.get("provider") == self._identity["provider"]
                    and payload.get("modality") == self._identity["modality"]
                    and payload.get("fingerprint") == self._identity["fingerprint"]):
                return True
        return False

    def _save(self, status: str, **fields: Any) -> None:
        if self._lock_fd is None or self._state is None:
            raise PaidLeaseBlocked("paid request lease is not held")
        if status not in VALID_STATES:
            raise ValueError(f"invalid paid request state: {status}")
        self._state.update(fields)
        self._state["status"] = status
        self._state["updated_at"] = _now()
        _atomic_write(self._state_path, self._state)

    @property
    def status(self) -> Optional[str]:
        return self._state.get("status") if self._state else None

    def record_task_ref(self, task_ref_hash: str) -> None:
        if self._state is None or self._state["status"] != RUNNING:
            raise PaidLeaseBlocked("only a running request may bind a provider task")
        if not re.fullmatch(r"sha256:[a-f0-9]{32}", task_ref_hash):
            raise ValueError("task_ref_hash must be a salted opaque task reference")
        self._save(RUNNING, task_ref_hash=task_ref_hash)

    def record_recovery_artifact(self, name: str) -> None:
        """Record that a provider-specific recovery record now exists.

        H3 writes the raw task id to a private attempt record before it can bind
        a task reference here. If the process dies in that gap the lease has no
        task reference while a resumable task exists, so an operator must not
        treat the record as discardable. Marking the artifact makes that gap
        visible to :func:`mark_orphan_ambiguous`.
        """
        if self._state is None or self._state["status"] != RUNNING:
            raise PaidLeaseBlocked("only a running request may record a recovery artifact")
        self._save(RUNNING, recovery_artifact=_safe_result_name(name))

    def mark_running(self, *, task_ref_hash: Optional[str] = None) -> None:
        if self._state is None or self._state["status"] != RESERVED:
            raise PaidLeaseBlocked("only a reserved request may enter RUNNING")
        self._save(RUNNING, task_ref_hash=task_ref_hash)

    def mark_succeeded(
        self,
        result_sha256: str,
        *,
        task_ref_hash: Optional[str] = None,
        result_name: Optional[str] = None,
    ) -> None:
        if not re.fullmatch(r"[a-f0-9]{64}", result_sha256):
            raise ValueError("result_sha256 must be a lowercase SHA-256 digest")
        if self._state is None or self._state["status"] != RUNNING:
            raise PaidLeaseBlocked("only a running request may enter SUCCEEDED")
        fields: Dict[str, Any] = {"result_sha256": result_sha256}
        if task_ref_hash is not None:
            fields["task_ref_hash"] = task_ref_hash
        if result_name is not None:
            fields["result_name"] = _safe_result_name(result_name)
        self._save(SUCCEEDED, **fields)

    def claim_succeeded(
        self,
        result_sha256: str,
        *,
        result_name: str,
        operator: str,
        reason: str,
    ) -> None:
        """Bind an artifact already on disk to this request as ``SUCCEEDED``.

        Only usable while the caller does **not** already hold this lease: the
        claim takes the same per-request OS lock. Recover a persisted result
        from outside the lease, for example through ``scripts/paid_lease.py
        claim`` or :func:`claim_persisted_result`.
        """
        payload = claim_persisted_result(
            state_dir=self._state_dir,
            request_key=self.request_key,
            result_sha256=result_sha256,
            result_name=result_name,
            operator=operator,
            reason=reason,
        )
        if self._state is not None:
            self._state.update(payload)

    def mark_definitely_not_submitted(self) -> None:
        if self._state is None or self._state["status"] not in {RESERVED, RUNNING}:
            raise PaidLeaseBlocked("only a reserved or running request may be marked definitely not submitted")
        self._save(DEFINITELY_NOT_SUBMITTED)

    def mark_ambiguous(self, *, task_ref_hash: Optional[str] = None) -> None:
        if self._state is None or self._state["status"] != RUNNING:
            raise PaidLeaseBlocked("only a running request may become ambiguous")
        self._save(AMBIGUOUS, task_ref_hash=task_ref_hash)

    @property
    def state_dir(self) -> Path:
        return self._state_dir

    @property
    def state_path(self) -> Path:
        return self._state_path


def _safe_result_name(value: str) -> str:
    """A basename that cannot leak a host path into a shared state record."""
    name = Path(str(value)).name
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)[:120]
    if not name or name in {".", ".."}:
        raise ValueError("result_name must be a plain file name")
    return name


@contextmanager
def _request_lock(state_dir: Path, request_key: str) -> Iterator[int]:
    """Take the same OS lock a live :class:`PaidRequestLease` holds."""
    base = Path(state_dir).expanduser()
    base.mkdir(parents=True, exist_ok=True)
    lock_path = base / f"{request_key}.lock"
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        if os.fstat(descriptor).st_size == 0:
            os.write(descriptor, b"0")
            os.fsync(descriptor)
        os.lseek(descriptor, 0, os.SEEK_SET)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(descriptor)
        raise PaidLeaseBlocked("PAID_REQUEST_BUSY: another process owns this request") from None
    except Exception:
        os.close(descriptor)
        raise
    try:
        yield descriptor
    finally:
        try:
            os.lseek(descriptor, 0, os.SEEK_SET)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(descriptor, fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            os.close(descriptor)


def _lock_is_held(state_dir: Path, request_key: str) -> bool:
    """True when some process currently owns this request's OS lock.

    The probe itself briefly takes the lock, so two probes running at the same
    instant can each observe the other and report ``True`` for an idle request,
    and a probe overlapping a live ``PaidRequestLease.__enter__`` can make that
    call raise ``PAID_REQUEST_BUSY``. That errs toward "active", which is the
    safe direction: an idle request is at most treated as busy for one probe,
    never the reverse.
    """
    lock_path = Path(state_dir).expanduser() / f"{request_key}.lock"
    if not lock_path.exists():
        return False
    try:
        descriptor = os.open(lock_path, os.O_RDWR)
    except OSError:
        return True
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
            msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        return False
    except OSError:
        return True
    finally:
        os.close(descriptor)


def _load_state_record(state_dir: Path, request_key: str) -> Dict[str, Any]:
    if not re.fullmatch(r"[a-f0-9]{64}", request_key or ""):
        raise PaidLeaseBlocked("request_key must be a lowercase SHA-256 digest")
    state_path = Path(state_dir).expanduser() / f"{request_key}.json"
    try:
        payload = json.loads(state_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise PaidLeaseBlocked("no billing state for this request key") from None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise PaidLeaseBlocked("billing state is missing or unreadable") from None
    if (
        not isinstance(payload, dict)
        or payload.get("schema") != "contentops.paid-request-lease/v1"
        or payload.get("request_key") != request_key
    ):
        raise PaidLeaseBlocked("billing state does not match the request key")
    return payload


def describe_request(state_dir: Path, request_key: str) -> Dict[str, Any]:
    """Sanitised, read-only view of one reservation.

    Returns no credential, task id or host path -- only the state, the attempt
    count, whether a recoverable task reference exists, and whether a live
    process currently owns the lock.
    """
    payload = _load_state_record(state_dir, request_key)
    return {
        "request_key": request_key,
        "provider": payload.get("provider"),
        "modality": payload.get("modality"),
        "model": payload.get("model"),
        "account_scope_sha256_12": str(payload.get("account_scope_sha256") or "")[:12] or None,
        "status": payload.get("status"),
        "attempts": payload.get("attempts"),
        "has_task_ref": bool(payload.get("task_ref_hash")),
        "has_recovery_artifact": bool(payload.get("recovery_artifact")),
        "recovery_artifact": payload.get("recovery_artifact"),
        "result_sha256": payload.get("result_sha256"),
        "result_name": payload.get("result_name"),
        "created_at": payload.get("created_at"),
        "updated_at": payload.get("updated_at"),
        "reconciled_from": payload.get("reconciled_from"),
        "active": _lock_is_held(state_dir, request_key),
    }


def list_requests(state_dir: Path) -> List[Dict[str, Any]]:
    base = Path(state_dir).expanduser()
    if not base.is_dir():
        return []
    described: List[Dict[str, Any]] = []
    for path in sorted(base.glob("*.json")):
        key = path.stem
        if not re.fullmatch(r"[a-f0-9]{64}", key):
            continue
        try:
            described.append(describe_request(base, key))
        except PaidLeaseBlocked:
            described.append({"request_key": key, "status": "UNREADABLE", "active": False})
    return described


def orphan_requests(state_dir: Path) -> List[Dict[str, Any]]:
    """``RUNNING`` records that no live process holds.

    An orphan proves only that no process owns the lock any more. It stays
    blocked until a named operator either resumes a task it can prove or turns
    it into ``AMBIGUOUS`` and reconciles with evidence.
    """
    return [item for item in list_requests(state_dir)
            if item.get("status") == RUNNING and not item.get("active")]


def mark_orphan_ambiguous(
    *,
    state_dir: Path,
    request_key: str,
    operator: str,
    reason: str,
) -> Dict[str, Any]:
    """Turn an orphan ``RUNNING`` with no task reference into ``AMBIGUOUS``."""
    if not str(operator or "").strip() or not str(reason or "").strip():
        raise PaidLeaseBlocked("orphaning a running request requires a named operator and reason")
    state_path = Path(state_dir).expanduser() / f"{request_key}.json"
    with _request_lock(state_dir, request_key):
        payload = _load_state_record(state_dir, request_key)
        if payload.get("status") != RUNNING:
            raise PaidLeaseBlocked(
                f"only a running request may be orphaned; status is {payload.get('status')!r}"
            )
        if payload.get("task_ref_hash"):
            raise PaidLeaseBlocked(
                "this request has a recoverable task reference; resume that task instead of discarding it"
            )
        if payload.get("recovery_artifact"):
            raise PaidLeaseBlocked(
                "this request recorded a provider recovery artifact; inspect it and resume "
                "the existing task. If that record does not describe a usable task, "
                "`paid_lease.py reconcile --running-without-task-ref` with evidence is the "
                "supported exit"
            )
        payload["status"] = AMBIGUOUS
        payload["orphaned_at"] = _now()
        payload["orphaned_by"] = operator.strip()[:200]
        payload["orphan_reason"] = reason.strip()[:500]
        payload["updated_at"] = _now()
        _atomic_write(state_path, payload)
        return payload


def reconcile_ambiguous_request(
    *,
    state_dir: Path,
    request_key: str,
    operator: str,
    reason: str,
    evidence: str,
    evidence_source: str,
    allow_running_without_task_ref: bool = False,
) -> Dict[str, Any]:
    """Explicitly reconcile an unknown-billing reservation as not submitted.

    This is the only supported way to make an unknown-billing identity
    re-issuable. It is deliberately standalone: :meth:`PaidRequestLease.__enter__`
    refuses ``AMBIGUOUS`` and an unrecoverable ``RUNNING``, so a caller cannot
    "reconcile" merely by opening the lease again.

    Three things are mandatory, because a single sentence is not evidence:

    * a named ``operator``;
    * a ``reason`` describing the decision;
    * ``evidence`` naming what was checked (for example the absence of a task in a
      listing the operator actually opened);
    * ``evidence_source`` naming where that evidence came from (the console, a
      task listing, a support answer or a balance snapshot).

    ``RUNNING`` is accepted only with ``allow_running_without_task_ref`` and only
    when the record has no task reference. A ``RUNNING`` record *with* a task
    reference must be resumed through it, never reconciled away.

    ``force`` is *not* a path to this function: an already-``SUCCEEDED`` request
    may be regenerated with explicit force intent, but an unknown request needs
    a human to check the provider account and name the reason.
    """
    if not re.fullmatch(r"[a-f0-9]{64}", request_key or ""):
        raise PaidLeaseBlocked("request_key must be a lowercase SHA-256 digest")
    if not isinstance(operator, str) or not operator.strip():
        raise PaidLeaseBlocked("reconciliation requires a named operator")
    if not isinstance(reason, str) or not reason.strip():
        raise PaidLeaseBlocked("reconciliation requires a named reason")
    if not isinstance(evidence, str) or len(evidence.strip()) < 12:
        raise PaidLeaseBlocked(
            "reconciliation requires recorded evidence (what was checked, and where); "
            "a bare assertion that nothing was billed is not enough"
        )
    if not isinstance(evidence_source, str) or len(evidence_source.strip()) < 6:
        raise PaidLeaseBlocked(
            "reconciliation requires an evidence source: the console, task listing, "
            "support answer or balance snapshot the evidence came from"
        )

    state_path = Path(state_dir).expanduser() / f"{request_key}.json"
    with _request_lock(state_dir, request_key):
        payload = _load_state_record(state_dir, request_key)
        status = payload.get("status")
        if status == RUNNING:
            if not allow_running_without_task_ref:
                raise PaidLeaseBlocked(
                    "this request is RUNNING; run the orphan step first, or pass "
                    "--running-without-task-ref when it has no task reference and no usable "
                    "recovery record -- either path still requires your evidence"
                )
            if payload.get("task_ref_hash"):
                raise PaidLeaseBlocked(
                    "this RUNNING request has a recoverable task reference; resume that task, "
                    "do not reconcile it away"
                )
        elif status != AMBIGUOUS:
            raise PaidLeaseBlocked(
                f"only an ambiguous request may be reconciled; status is {status!r}"
            )
        payload["status"] = DEFINITELY_NOT_SUBMITTED
        payload["reconciled_from"] = status
        payload["reconciled_by"] = operator.strip()[:200]
        payload["reconcile_reason"] = reason.strip()[:500]
        payload["reconcile_evidence"] = evidence.strip()[:1000]
        payload["reconcile_evidence_source"] = evidence_source.strip()[:300]
        payload["reconciled_at"] = _now()
        payload["updated_at"] = _now()
        _atomic_write(state_path, payload)
        return payload


def claim_persisted_result(
    *,
    state_dir: Path,
    request_key: str,
    result_sha256: str,
    result_name: str,
    operator: str,
    reason: str,
) -> Dict[str, Any]:
    """Record an artifact that is already on disk as this request's result.

    The operator supplies the digest of a file they can see; this function does
    not read or trust a path. It only refuses to invent anything: a state that
    is not ``RUNNING`` or ``AMBIGUOUS`` cannot be claimed, and a claim always
    carries who claimed it and why.
    """
    if not re.fullmatch(r"[a-f0-9]{64}", result_sha256 or ""):
        raise PaidLeaseBlocked("result_sha256 must be a lowercase SHA-256 digest")
    if not str(operator or "").strip() or not str(reason or "").strip():
        raise PaidLeaseBlocked("claiming a persisted result requires a named operator and reason")
    state_path = Path(state_dir).expanduser() / f"{request_key}.json"
    with _request_lock(state_dir, request_key):
        payload = _load_state_record(state_dir, request_key)
        if payload.get("status") not in {RUNNING, AMBIGUOUS}:
            raise PaidLeaseBlocked(
                f"only a running or ambiguous request may claim a persisted result; "
                f"status is {payload.get('status')!r}"
            )
        if payload.get("status") == RUNNING and payload.get("task_ref_hash"):
            raise PaidLeaseBlocked(
                "this RUNNING request has a recoverable provider task reference; resume "
                "and download that task instead of binding a different file as its result"
            )
        if payload.get("status") == RUNNING and payload.get("recovery_artifact"):
            raise PaidLeaseBlocked(
                "this RUNNING request names a provider recovery record "
                f"({payload.get('recovery_artifact')!r}); inspect it and resume the existing "
                "task, or reconcile the request with evidence and --running-without-task-ref"
            )
        payload["status"] = SUCCEEDED
        payload["result_sha256"] = result_sha256
        payload["result_name"] = _safe_result_name(result_name)
        payload["claimed_by"] = operator.strip()[:200]
        payload["claim_reason"] = reason.strip()[:500]
        payload["claimed_at"] = _now()
        payload["updated_at"] = _now()
        _atomic_write(state_path, payload)
        return payload
