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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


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
                if not self._resume_task_ref_hash or state.get("task_ref_hash") != self._resume_task_ref_hash:
                    raise PaidLeaseBlocked("paid request is RUNNING without matching recoverable task state")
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

    def mark_running(self, *, task_ref_hash: Optional[str] = None) -> None:
        if self._state is None or self._state["status"] != RESERVED:
            raise PaidLeaseBlocked("only a reserved request may enter RUNNING")
        self._save(RUNNING, task_ref_hash=task_ref_hash)

    def mark_succeeded(self, result_sha256: str, *, task_ref_hash: Optional[str] = None) -> None:
        if not re.fullmatch(r"[a-f0-9]{64}", result_sha256):
            raise ValueError("result_sha256 must be a lowercase SHA-256 digest")
        if self._state is None or self._state["status"] != RUNNING:
            raise PaidLeaseBlocked("only a running request may enter SUCCEEDED")
        fields = {"result_sha256": result_sha256}
        if task_ref_hash is not None:
            fields["task_ref_hash"] = task_ref_hash
        self._save(SUCCEEDED, **fields)

    def mark_definitely_not_submitted(self) -> None:
        if self._state is None or self._state["status"] not in {RESERVED, RUNNING}:
            raise PaidLeaseBlocked("only a reserved or running request may be marked definitely not submitted")
        self._save(DEFINITELY_NOT_SUBMITTED)

    def mark_ambiguous(self, *, task_ref_hash: Optional[str] = None) -> None:
        if self._state is None or self._state["status"] != RUNNING:
            raise PaidLeaseBlocked("only a running request may become ambiguous")
        self._save(AMBIGUOUS, task_ref_hash=task_ref_hash)


def reconcile_ambiguous_request(
    *,
    state_dir: Path,
    request_key: str,
    reason: str,
) -> Dict[str, Any]:
    """Explicitly reconcile an ``AMBIGUOUS`` reservation as not submitted.

    This is the only supported way to make an unknown-billing identity
    re-issuable. It is deliberately standalone: :meth:`PaidRequestLease.__enter__`
    refuses an ``AMBIGUOUS`` state, so a caller cannot "reconcile" merely by
    opening the lease again. It takes the OS lock, requires a named reason and
    records ``reconciled_from``/``reconcile_reason``/``reconciled_at`` so the
    transition is auditable.

    ``force`` is *not* a path to this function: an already-``SUCCEEDED`` request
    may be regenerated with explicit force intent, but an unknown (``AMBIGUOUS``)
    request needs a human to check the provider account and name the reason.
    """
    if not re.fullmatch(r"[a-f0-9]{64}", request_key or ""):
        raise PaidLeaseBlocked("request_key must be a lowercase SHA-256 digest")
    if not isinstance(reason, str) or not reason.strip():
        raise PaidLeaseBlocked("reconciliation requires a named reason")

    state_dir = Path(state_dir).expanduser()
    state_path = state_dir / f"{request_key}.json"
    lock_path = state_dir / f"{request_key}.lock"
    state_dir.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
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
            raise PaidLeaseBlocked(
                "PAID_REQUEST_BUSY: cannot reconcile while another process owns this request"
            ) from None
        try:
            payload = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            raise PaidLeaseBlocked("billing state is missing or unreadable; nothing to reconcile") from None
        if (
            not isinstance(payload, dict)
            or payload.get("schema") != "contentops.paid-request-lease/v1"
            or payload.get("request_key") != request_key
        ):
            raise PaidLeaseBlocked("billing state does not match the request key")
        if payload.get("status") != AMBIGUOUS:
            raise PaidLeaseBlocked(
                f"only an ambiguous request may be reconciled; status is {payload.get('status')!r}"
            )
        payload["status"] = DEFINITELY_NOT_SUBMITTED
        payload["reconciled_from"] = AMBIGUOUS
        payload["reconcile_reason"] = reason.strip()[:500]
        payload["reconciled_at"] = _now()
        payload["updated_at"] = _now()
        _atomic_write(state_path, payload)
        return payload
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
        os.close(descriptor)
