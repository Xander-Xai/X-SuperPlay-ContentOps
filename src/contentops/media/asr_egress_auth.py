"""Explicit online ASR egress and cost authorization policy (Issue #320).

Pure, offline policy: it never reads credentials, environment variables or the
network. A caller that wants an online transcription must present a grant bound
to all of:

* ``audio_sha256`` - exact digest of the current audio bytes
* ``processor`` - named external processor identifier
* ``purpose`` - explicit processing purpose
* ``expires_at`` - non-expired UTC/ISO-8601 timestamp
* ``cost_scope`` - explicit request/byte/cost ceilings

Every check fails closed. Missing, malformed, expired, mismatched or exceeded
fields raise :class:`EgressAuthorizationError` before any credential lookup or
transport call.

An indeterminate transport outcome is represented by :data:`UNKNOWN` in the
receipt writer; a reconciliation record keeps the project blocked until a named
human resolves it.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

AUTH_SCHEMA = "contentops.asr-egress-auth/v1"
RECONCILIATION_SCHEMA = "contentops.asr-reconciliation/v1"

REQUIRED_GRANT_FIELDS = (
    "audio_sha256",
    "processor",
    "purpose",
    "expires_at",
    "cost_scope",
)

ONLINE_ASR_NOT_OPTED_IN = "ONLINE_ASR_NOT_OPTED_IN"
ONLINE_ASR_BLOCKED = "ONLINE_ASR_BLOCKED"
AUTHORIZATION_MISSING = "AUTHORIZATION_MISSING"
AUTHORIZATION_INVALID = "AUTHORIZATION_INVALID"
AUTHORIZATION_EXPIRED = "AUTHORIZATION_EXPIRED"
AUDIO_SHA_MISMATCH = "AUDIO_SHA_MISMATCH"
PROCESSOR_MISMATCH = "PROCESSOR_MISMATCH"
PURPOSE_MISMATCH = "PURPOSE_MISMATCH"
COST_SCOPE_MISSING = "COST_SCOPE_MISSING"
COST_SCOPE_EXCEEDED = "COST_SCOPE_EXCEEDED"
UNKNOWN_RECONCILIATION_REQUIRED = "UNKNOWN_RECONCILIATION_REQUIRED"

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_UNKNOWN_TRANSPORT_KINDS = frozenset({"UNAVAILABLE", "UNKNOWN"})


class EgressAuthorizationError(RuntimeError):
    """An online ASR request was denied before credentials or transport."""

    def __init__(self, kind: str, detail: str, *, field: Optional[str] = None) -> None:
        self.kind = kind
        self.detail = detail
        self.field = field
        super().__init__(f"{kind}: {detail}")


def _parse_utc(value: Any, *, field: str) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise EgressAuthorizationError(
                AUTHORIZATION_INVALID, f"'{field}' must not be empty", field=field
            )
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            raise EgressAuthorizationError(
                AUTHORIZATION_INVALID,
                f"'{field}' is not a valid ISO-8601 timestamp",
                field=field,
            ) from None
    else:
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID,
            f"'{field}' must be an ISO-8601 string or datetime",
            field=field,
        )
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _normalise_cost_scope(scope: Any) -> Dict[str, Any]:
    if scope is None:
        raise EgressAuthorizationError(
            COST_SCOPE_MISSING,
            "grant is missing required field 'cost_scope'",
            field="cost_scope",
        )
    if not isinstance(scope, Mapping):
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID,
            "cost_scope must be an object with explicit ceilings",
            field="cost_scope",
        )
    max_requests = scope.get("max_requests")
    if (
        isinstance(max_requests, bool)
        or not isinstance(max_requests, int)
        or max_requests < 1
    ):
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID,
            "cost_scope.max_requests must be a positive integer",
            field="cost_scope",
        )
    max_audio_bytes = scope.get("max_audio_bytes")
    if (
        isinstance(max_audio_bytes, bool)
        or not isinstance(max_audio_bytes, int)
        or max_audio_bytes < 1
    ):
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID,
            "cost_scope.max_audio_bytes must be a positive integer",
            field="cost_scope",
        )
    normalised: Dict[str, Any] = {
        "max_requests": max_requests,
        "max_audio_bytes": max_audio_bytes,
    }
    if "max_cost_units" in scope and scope.get("max_cost_units") is not None:
        max_cost = scope.get("max_cost_units")
        if (
            isinstance(max_cost, bool)
            or not isinstance(max_cost, (int, float))
            or max_cost < 0
        ):
            raise EgressAuthorizationError(
                AUTHORIZATION_INVALID,
                "cost_scope.max_cost_units must be a non-negative number",
                field="cost_scope",
            )
        normalised["max_cost_units"] = float(max_cost)
    return normalised


def file_digest(audio_path: Path) -> tuple[str, int]:
    """Return (sha256, byte size) of the current audio bytes."""
    path = Path(audio_path)
    data = path.read_bytes()
    return hashlib.sha256(data).hexdigest(), len(data)


def validate_grant(
    grant: Any,
    *,
    audio_sha256: str,
    audio_bytes: int,
    processor: Optional[str],
    purpose: Optional[str],
    requests_used: int = 0,
    estimated_cost_units: float = 0.0,
    now: Optional[Any] = None,
) -> Dict[str, Any]:
    """Verify a grant against the current audio and requested operation.

    No I/O, credentials or network are touched. Any failure raises
    :class:`EgressAuthorizationError` and the caller must not continue.
    """
    if grant is None:
        raise EgressAuthorizationError(
            AUTHORIZATION_MISSING,
            "an explicit online ASR grant is required",
        )
    if not isinstance(grant, Mapping):
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID, "grant must be an object"
        )

    for name in REQUIRED_GRANT_FIELDS:
        value = grant.get(name)
        if value is None or (isinstance(value, str) and not value.strip()):
            kind = COST_SCOPE_MISSING if name == "cost_scope" else AUTHORIZATION_INVALID
            raise EgressAuthorizationError(
                kind, f"grant is missing required field '{name}'", field=name
            )

    bound_sha = grant.get("audio_sha256")
    if not isinstance(bound_sha, str) or not _HEX64.match(bound_sha.strip().lower()):
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID,
            "grant.audio_sha256 must be a 64-character hex digest",
            field="audio_sha256",
        )

    granted_processor = grant.get("processor")
    if not isinstance(granted_processor, str) or not granted_processor.strip():
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID, "grant.processor must be a non-empty string",
            field="processor",
        )
    granted_purpose = grant.get("purpose")
    if not isinstance(granted_purpose, str) or not granted_purpose.strip():
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID, "grant.purpose must be a non-empty string",
            field="purpose",
        )
    if not isinstance(processor, str) or not processor.strip():
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID, "requested processor is required",
            field="processor",
        )
    if not isinstance(purpose, str) or not purpose.strip():
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID, "requested purpose is required",
            field="purpose",
        )
    if granted_processor.strip() != processor.strip():
        raise EgressAuthorizationError(
            PROCESSOR_MISMATCH,
            "grant.processor does not match the requested processor",
            field="processor",
        )
    if granted_purpose.strip() != purpose.strip():
        raise EgressAuthorizationError(
            PURPOSE_MISMATCH,
            "grant.purpose does not match the requested purpose",
            field="purpose",
        )

    expires_at = _parse_utc(grant.get("expires_at"), field="expires_at")
    current = _parse_utc(now, field="now") if now is not None else datetime.now(
        timezone.utc
    )
    if current >= expires_at:
        raise EgressAuthorizationError(
            AUTHORIZATION_EXPIRED,
            "grant has expired; request a new bounded grant",
            field="expires_at",
        )

    cost_scope = _normalise_cost_scope(grant.get("cost_scope"))
    actual_sha = str(audio_sha256 or "").strip().lower()
    if bound_sha.strip().lower() != actual_sha:
        raise EgressAuthorizationError(
            AUDIO_SHA_MISMATCH,
            "grant.audio_sha256 does not match the current audio bytes",
            field="audio_sha256",
        )

    if requests_used is None or isinstance(requests_used, bool) or requests_used < 0:
        raise EgressAuthorizationError(
            COST_SCOPE_EXCEEDED,
            "requests_used must be a non-negative integer",
            field="cost_scope",
        )
    if requests_used + 1 > cost_scope["max_requests"]:
        raise EgressAuthorizationError(
            COST_SCOPE_EXCEEDED,
            f"request would exceed cost_scope.max_requests "
            f"({cost_scope['max_requests']}; used {requests_used})",
            field="cost_scope",
        )
    if audio_bytes > cost_scope["max_audio_bytes"]:
        raise EgressAuthorizationError(
            COST_SCOPE_EXCEEDED,
            f"audio is {audio_bytes} bytes, above cost_scope.max_audio_bytes "
            f"({cost_scope['max_audio_bytes']})",
            field="cost_scope",
        )
    if "max_cost_units" in cost_scope:
        if (
            estimated_cost_units is None
            or isinstance(estimated_cost_units, bool)
            or not isinstance(estimated_cost_units, (int, float))
            or estimated_cost_units < 0
        ):
            raise EgressAuthorizationError(
                AUTHORIZATION_INVALID,
                "estimated_cost_units must be a non-negative number",
                field="cost_scope",
            )
        if float(estimated_cost_units) > cost_scope["max_cost_units"]:
            raise EgressAuthorizationError(
                COST_SCOPE_EXCEEDED,
                f"estimated cost {estimated_cost_units} exceeds "
                f"cost_scope.max_cost_units ({cost_scope['max_cost_units']})",
                field="cost_scope",
            )

    return {
        "schema": AUTH_SCHEMA,
        "status": "AUTHORIZED",
        "grant_bound": True,
        "audio_sha256": actual_sha,
        "processor": granted_processor.strip(),
        "purpose": granted_purpose.strip(),
        "expires_at": expires_at.isoformat(),
        "cost_scope": cost_scope,
        "requests_used": int(requests_used),
        "estimated_cost_units": float(estimated_cost_units or 0.0),
    }


def authorize_for_audio(
    grant: Any,
    audio_path: Path,
    *,
    processor: Optional[str],
    purpose: Optional[str],
    requests_used: int = 0,
    estimated_cost_units: float = 0.0,
    now: Optional[Any] = None,
) -> Dict[str, Any]:
    """Hash the current audio bytes, then validate the grant against them.

    Reads only the audio file; never credentials, environment or network.
    """
    path = Path(audio_path)
    if not path.is_file():
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID, "audio file does not exist", field="audio"
        )
    digest, size = file_digest(path)
    return validate_grant(
        grant,
        audio_sha256=digest,
        audio_bytes=size,
        processor=processor,
        purpose=purpose,
        requests_used=requests_used,
        estimated_cost_units=estimated_cost_units,
        now=now,
    )


def is_unknown_outcome(exc: BaseException) -> bool:
    """True when a transport error leaves delivery/spend indeterminate."""
    kind = str(getattr(exc, "kind", "") or "")
    return kind in _UNKNOWN_TRANSPORT_KINDS


def denial_summary(
    exc: EgressAuthorizationError,
    *,
    grant: Any = None,
    processor: Any = None,
    purpose: Any = None,
) -> Dict[str, Any]:
    """Machine-readable denial summary for a fail-closed receipt."""
    source = grant if isinstance(grant, Mapping) else {}
    summary: Dict[str, Any] = {
        "schema": AUTH_SCHEMA,
        "status": "DENIED",
        "grant_bound": False,
        "reason": exc.kind,
        "detail": exc.detail,
        "field": exc.field,
        "audio_sha256": source.get("audio_sha256"),
        "processor": processor if processor is not None else source.get("processor"),
        "purpose": purpose if purpose is not None else source.get("purpose"),
        "expires_at": source.get("expires_at"),
        "cost_scope": source.get("cost_scope"),
    }
    return summary


def reconciliation_record(
    *,
    audio_sha256: str,
    processor: Any,
    purpose: Any,
    error_kind: str,
    detail: str,
    attempts: int,
) -> Dict[str, Any]:
    """Build the persistent UNKNOWN reconciliation-required record."""
    return {
        "schema": RECONCILIATION_SCHEMA,
        "state": "UNKNOWN",
        "reconciled": False,
        "requires_reconciliation": True,
        "audio_sha256": audio_sha256,
        "processor": processor,
        "purpose": purpose,
        "transport_error": error_kind,
        "detail": detail,
        "attempts": attempts,
        "blind_retry_blocked": True,
        "acceptance_blocked": True,
        "production_ready": False,
        "publish_authorized": False,
        "receipt": "receipts/asr-backcheck.json",
    }
