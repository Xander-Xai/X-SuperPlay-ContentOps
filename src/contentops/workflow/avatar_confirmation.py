#!/usr/bin/env python3
"""Explicit non-interactive avatar confirmation receipt (Issue #254 AC1).

``make_content.py`` can request MiniMax H3 presenter bookends from a recorded
production intent, but a non-interactive caller has no terminal to answer the
H3 confirmation prompt. That path used to rely on a hardcoded ``"ask"`` choice
which can only fail closed. This module defines the one explicit receipt an
operator may sign instead::

    receipts/avatar-confirmation.json    contentops.avatar-confirmation/v1

The receipt is bound to all of:

* ``project``       - project identity: repo-relative path, or name plus canonical path digest outside the repo
* ``intent_digest`` - SHA-256 of the project's ``receipts/production-intent.json`` bytes
* ``reviewer``      - the named person who signed this bounded permission
* ``provider``      - ``minimax-h3`` only
* ``quota``         - the exact task quota budget, e.g. ``14pp``
* ``expires_at``    - aware ISO-8601 timestamp; an expired receipt is rejected

Every check fails closed: a missing, malformed, expired or mismatched receipt
raises :class:`AvatarConfirmationError` before any H3 consent, provider call or
spend. An absent receipt file is the legacy interactive ``ask`` default; a
present but invalid receipt is a refusal, never a silent downgrade to ``ask``.

The receipt is a bounded execution decision for one project intent. It is not
copy approval, production readiness or publication authority.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

SCHEMA = "contentops.avatar-confirmation/v1"
CHECK_SCHEMA = "contentops.avatar-confirmation-check/v1"
RECEIPT = Path("receipts") / "avatar-confirmation.json"
INTENT_FILE = Path("receipts") / "production-intent.json"
INTENT_SCHEMA = "contentops.production-intent/v1"
PROVIDER = "minimax-h3"
STATUS_CONFIRMED = "CONFIRMED"
ORIGIN = "non_interactive_confirmation_receipt"

REQUIRED_FIELDS = ("project", "intent_digest", "reviewer", "provider", "quota", "expires_at")

AVATAR_CONFIRMATION_MISSING = "AVATAR_CONFIRMATION_MISSING"
AVATAR_CONFIRMATION_MALFORMED = "AVATAR_CONFIRMATION_MALFORMED"
AVATAR_CONFIRMATION_EXPIRED = "AVATAR_CONFIRMATION_EXPIRED"
AVATAR_CONFIRMATION_PROJECT_MISMATCH = "AVATAR_CONFIRMATION_PROJECT_MISMATCH"
AVATAR_CONFIRMATION_INTENT_MISMATCH = "AVATAR_CONFIRMATION_INTENT_MISMATCH"
AVATAR_CONFIRMATION_INTENT_MISSING = "AVATAR_CONFIRMATION_INTENT_MISSING"
AVATAR_CONFIRMATION_PROVIDER_MISMATCH = "AVATAR_CONFIRMATION_PROVIDER_MISMATCH"
AVATAR_CONFIRMATION_QUOTA_MISMATCH = "AVATAR_CONFIRMATION_QUOTA_MISMATCH"
AVATAR_CONFIRMATION_NOT_REQUESTED = "AVATAR_CONFIRMATION_NOT_REQUESTED"
AVATAR_CONFIRMATION_REVIEWER_REQUIRED = "AVATAR_CONFIRMATION_REVIEWER_REQUIRED"

REPO_ROOT = Path(__file__).resolve().parents[3]
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class AvatarConfirmationError(RuntimeError):
    """A non-interactive avatar confirmation receipt was refused."""

    def __init__(self, kind: str, detail: str, *, field: Optional[str] = None) -> None:
        self.kind = kind
        self.code = kind
        self.detail = detail
        self.field = field
        super().__init__(f"{kind}: {detail}")


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_utc(value: Any, *, field: str) -> datetime:
    """Parse an aware ISO-8601 timestamp; naive or malformed values fail closed."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            raise AvatarConfirmationError(
                AVATAR_CONFIRMATION_MALFORMED,
                f"'{field}' is not a valid ISO-8601 timestamp", field=field) from None
    else:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_MALFORMED,
            f"'{field}' must be an ISO-8601 timestamp with a UTC offset or Z", field=field)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_MALFORMED,
            f"'{field}' must include a UTC offset or Z", field=field)
    return parsed.astimezone(timezone.utc)


def project_identity(project: Path, repo_root: Optional[Path] = None) -> str:
    """Stable project label: repo-relative path when inside, else name and path digest."""
    resolved = Path(project).resolve()
    base = Path(repo_root).resolve() if repo_root is not None else REPO_ROOT
    try:
        return resolved.relative_to(base).as_posix()
    except ValueError:
        external = resolved.as_posix()
        if os.name == "nt":
            external = external.casefold()
        digest = hashlib.sha256(external.encode("utf-8")).hexdigest()
        return f"external:{resolved.name}:{digest}"


def intent_digest(project: Path) -> Optional[str]:
    """SHA-256 of the current ``receipts/production-intent.json`` bytes, or None."""
    try:
        return hashlib.sha256((Path(project) / INTENT_FILE).read_bytes()).hexdigest()
    except OSError:
        return None


def _intent_snapshot(project: Path) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        raw = (Path(project) / INTENT_FILE).read_bytes()
    except OSError:
        return None, None
    digest = hashlib.sha256(raw).hexdigest()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None, digest
    if not isinstance(payload, dict) or payload.get("schema") != INTENT_SCHEMA:
        return None, digest
    return payload, digest


def _read_intent(project: Path) -> Optional[Dict[str, Any]]:
    return _intent_snapshot(project)[0]


def _intent_bookend_quota(intent: Dict[str, Any]) -> str:
    """The answered H3 quota when the intent asks for at least one bookend, else raise."""
    intro, outro = intent.get("avatar_intro"), intent.get("avatar_outro")
    if intro != "yes" and outro != "yes":
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_NOT_REQUESTED,
            "the recorded production intent does not enable H3 avatar bookends",
            field="intent_digest")
    return str(intent.get("avatar_quota_budget") or "").strip()


def _present(path: Path) -> bool:
    """True for anything at the path, including a directory or a broken symlink."""
    return path.exists() or path.is_symlink()


def sign_confirmation(
    project: Path,
    *,
    reviewer: str,
    expires_at: Any,
    quota: Optional[str] = None,
    provider: str = PROVIDER,
    opinion: str = "",
    now: Optional[Any] = None,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Write the bounded non-interactive confirmation bound to the current intent."""
    project = Path(project).resolve()
    reviewer_clean = str(reviewer or "").strip()
    if not reviewer_clean:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_REVIEWER_REQUIRED,
            "a named human reviewer is required to sign the avatar confirmation receipt",
            field="reviewer")
    provider_clean = str(provider or "").strip()
    if provider_clean != PROVIDER:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_PROVIDER_MISMATCH,
            f"avatar confirmation receipts support provider {PROVIDER!r} only",
            field="provider")
    intent, digest = _intent_snapshot(project)
    if intent is None or digest is None:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_INTENT_MISSING,
            f"{INTENT_FILE.as_posix()} is missing or not a production intent; run make_content.py answer first",
            field="intent_digest")
    intent_quota = _intent_bookend_quota(intent)
    quota_clean = str(quota if quota is not None else intent_quota or "").strip()
    if not quota_clean or quota_clean != intent_quota:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_QUOTA_MISMATCH,
            f"quota {quota!r} must equal the recorded intent avatar_quota_budget "
            f"{intent_quota!r}; sign the receipt for exactly the budget that was answered",
            field="quota")
    expires = _parse_utc(expires_at, field="expires_at")
    current = (_parse_utc(now, field="now") if now is not None
               else datetime.now(timezone.utc))
    if expires <= current:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_EXPIRED,
            "'expires_at' must be in the future when the receipt is signed",
            field="expires_at")
    record: Dict[str, Any] = {
        "schema": SCHEMA,
        "status": STATUS_CONFIRMED,
        "project": project_identity(project, repo_root),
        "intent_digest": digest,
        "reviewer": reviewer_clean,
        "provider": provider_clean,
        "quota": quota_clean,
        "expires_at": _iso(expires),
        "signed_at": _iso(current),
        "opinion": str(opinion or "").strip() or (
            "Explicit non-interactive MiniMax H3 avatar confirmation for this project intent."),
        "production_ready": False,
        "publish_authorized": False,
        "note": ("Bounded non-interactive H3 avatar confirmation bound to this project, the "
                 "current production intent digest, provider and quota until expires_at. "
                 "It is not production approval, copy approval or publication authority."),
    }
    path = project / RECEIPT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def validate_confirmation(
    receipt: Any,
    *,
    project: Path,
    provider: Optional[str],
    quota: Optional[str],
    now: Optional[Any] = None,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Fail-closed check of a receipt against the current project, intent and request."""
    if receipt is None:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_MISSING,
            "an explicit non-interactive avatar confirmation receipt is required")
    if not isinstance(receipt, Mapping):
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_MALFORMED, "receipt must be a JSON object")
    if receipt.get("schema") != SCHEMA:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_MALFORMED,
            f"receipt schema must be {SCHEMA}", field="schema")
    if receipt.get("status") != STATUS_CONFIRMED:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_MALFORMED,
            f"receipt status must be {STATUS_CONFIRMED}", field="status")
    values: Dict[str, str] = {}
    for name in REQUIRED_FIELDS:
        raw = receipt.get(name)
        if not isinstance(raw, str) or not raw.strip():
            raise AvatarConfirmationError(
                AVATAR_CONFIRMATION_MALFORMED,
                f"receipt is missing required field '{name}'", field=name)
        values[name] = raw.strip()
    bound_digest = values["intent_digest"].lower()
    if not _HEX64.match(bound_digest):
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_MALFORMED,
            "receipt.intent_digest must be a 64-character hex SHA-256",
            field="intent_digest")
    expires = _parse_utc(values["expires_at"], field="expires_at")
    current = (_parse_utc(now, field="now") if now is not None
               else datetime.now(timezone.utc))
    if current >= expires:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_EXPIRED,
            f"receipt expired at {values['expires_at']}; sign a new bounded confirmation",
            field="expires_at")
    expected_project = project_identity(Path(project), repo_root)
    if values["project"] != expected_project:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_PROJECT_MISMATCH,
            f"receipt is bound to project {values['project']!r}, not {expected_project!r}",
            field="project")
    intent, expected_digest = _intent_snapshot(Path(project))
    if expected_digest is None:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_INTENT_MISSING,
            f"{INTENT_FILE.as_posix()} is missing; the receipt cannot be matched to a recorded intent",
            field="intent_digest")
    if bound_digest != expected_digest.casefold():
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_INTENT_MISMATCH,
            "receipt intent_digest does not match the current receipts/production-intent.json; "
            "re-sign after answering the gates again",
            field="intent_digest")
    if intent is None:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_INTENT_MISSING,
            f"{INTENT_FILE.as_posix()} is no longer a readable production intent",
            field="intent_digest")
    expected_quota = _intent_bookend_quota(intent)
    if values["quota"] != expected_quota:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_QUOTA_MISMATCH,
            f"receipt quota {values['quota']!r} does not match the recorded intent "
            f"avatar_quota_budget {expected_quota!r}",
            field="quota")
    requested_provider = str(provider or "").strip()
    if (values["provider"] != PROVIDER or not requested_provider
            or values["provider"] != requested_provider):
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_PROVIDER_MISMATCH,
            f"receipt provider {values['provider']!r} does not match the requested provider {provider!r}",
            field="provider")
    requested_quota = str(quota or "").strip()
    if not requested_quota or values["quota"] != requested_quota:
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_QUOTA_MISMATCH,
            f"receipt quota {values['quota']!r} does not match the requested quota budget {quota!r}",
            field="quota")
    return {
        "schema": SCHEMA,
        "status": STATUS_CONFIRMED,
        "decision": "CONFIRMED",
        "origin": ORIGIN,
        "human_confirmation": True,
        "project": expected_project,
        "intent_digest": expected_digest,
        "reviewer": values["reviewer"],
        "provider": values["provider"],
        "quota": values["quota"],
        "expires_at": _iso(expires),
        "production_ready": False,
        "publish_authorized": False,
    }


def _receipt_path(project: Path, receipt_path: Optional[Path]) -> Path:
    path = Path(receipt_path) if receipt_path is not None else project / RECEIPT
    if not path.is_absolute():
        path = project / path
    return path


def require_confirmation(
    project: Path,
    *,
    receipt_path: Optional[Path] = None,
    provider: Optional[str] = PROVIDER,
    quota: Optional[str] = None,
    now: Optional[Any] = None,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Validate the receipt file and return the confirmed record, or raise."""
    project = Path(project).resolve()
    path = _receipt_path(project, receipt_path)
    if not _present(path):
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_MISSING,
            "explicit non-interactive avatar confirmation receipt is required; "
            "sign one with scripts/avatar_confirm.py sign ... --confirm")
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise AvatarConfirmationError(
            AVATAR_CONFIRMATION_MALFORMED,
            "avatar confirmation receipt is unreadable or not valid JSON") from None
    return validate_confirmation(
        receipt, project=project, provider=provider, quota=quota, now=now, repo_root=repo_root)


def check_confirmation(
    project: Path,
    *,
    receipt_path: Optional[Path] = None,
    provider: Optional[str] = PROVIDER,
    quota: Optional[str] = None,
    now: Optional[Any] = None,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Return a fail-closed report; ``status`` is CONFIRMED, ABSENT or REJECTED.

    ABSENT means no receipt file exists, so the caller keeps the interactive
    ``ask`` default. REJECTED carries the machine ``kind`` of the refusal.
    """
    project = Path(project).resolve()
    path = _receipt_path(project, receipt_path)
    try:
        display = path.resolve().relative_to(project).as_posix()
    except ValueError:
        display = path.name
    report: Dict[str, Any] = {
        "schema": CHECK_SCHEMA,
        "ok": False,
        "status": "ABSENT",
        "kind": AVATAR_CONFIRMATION_MISSING,
        "detail": "no non-interactive avatar confirmation receipt; the run keeps the interactive ask default",
        "receipt": display,
        "project": project_identity(project, repo_root),
        "intent_digest": intent_digest(project),
        "reviewer": None,
        "provider": None,
        "quota": None,
        "expires_at": None,
        "production_ready": False,
        "publish_authorized": False,
    }
    if not _present(path):
        return report
    try:
        confirmed = require_confirmation(
            project, receipt_path=path, provider=provider, quota=quota,
            now=now, repo_root=repo_root)
    except AvatarConfirmationError as exc:
        report.update({"status": "REJECTED", "kind": exc.kind,
                       "detail": exc.detail, "field": exc.field})
        return report
    report.update({
        "ok": True,
        "status": "CONFIRMED",
        "kind": None,
        "detail": "non-interactive avatar confirmation receipt verified",
        "reviewer": confirmed["reviewer"],
        "provider": confirmed["provider"],
        "quota": confirmed["quota"],
        "expires_at": confirmed["expires_at"],
        "intent_digest": confirmed["intent_digest"],
    })
    return report
