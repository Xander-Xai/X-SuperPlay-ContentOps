"""Explicit online ASR egress and cost authorization policy (Issue #320).

Pure, offline policy: it never reads credentials, environment variables or the
network. A caller that wants an online transcription must present a grant bound
to all of:

* ``audio_sha256`` - exact digest of the current audio bytes
* ``processor`` - named external processor identifier
* ``purpose`` - explicit processing purpose
* ``expires_at`` - non-expired UTC/ISO-8601 timestamp with an explicit offset
* ``cost_scope`` - explicit request/byte/cost ceilings

Every check fails closed. Missing, malformed, expired, mismatched or exceeded
fields raise :class:`EgressAuthorizationError` before any credential lookup or
transport call.

An indeterminate transport outcome is represented by ``UNKNOWN`` in the receipt
writer; a reconciliation record keeps the project blocked until a named human
resolves it.
"""

from __future__ import annotations

import hashlib
import json
import math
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
AUDIO_READ_FAILED = "AUDIO_READ_FAILED"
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


def _json_safe(value: Any) -> Any:
    """Coerce receipt values to JSON-safe scalars/containers."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return str(value)


def _parse_utc(value: Any, *, field: str, require_aware: bool = False) -> datetime:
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
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        if require_aware:
            raise EgressAuthorizationError(
                AUTHORIZATION_INVALID,
                f"'{field}' must include a UTC offset or Z",
                field=field,
            )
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
            or not math.isfinite(max_cost)
            or max_cost < 0
        ):
            raise EgressAuthorizationError(
                AUTHORIZATION_INVALID,
                "cost_scope.max_cost_units must be a non-negative finite number",
                field="cost_scope",
            )
        normalised["max_cost_units"] = float(max_cost)
    return normalised


def grant_id_for(grant: Any) -> Optional[str]:
    """Stable digest of a grant's bound fields, used to key persisted usage.

    Best-effort and side-effect free; invalid grants still fall through to
    :func:`validate_grant` for the authoritative denial.
    """
    if not isinstance(grant, Mapping):
        return None
    payload = {name: grant.get(name) for name in REQUIRED_GRANT_FIELDS}
    if isinstance(payload.get("audio_sha256"), str):
        payload["audio_sha256"] = payload["audio_sha256"].strip().lower()
    for field in ("processor", "purpose"):
        if isinstance(payload.get(field), str):
            payload[field] = payload[field].strip()
    expires = payload.get("expires_at")
    if expires is not None:
        try:
            payload["expires_at"] = _parse_utc(
                expires, field="expires_at", require_aware=True
            ).isoformat()
        except EgressAuthorizationError:
            payload["expires_at"] = _json_safe(expires)
    scope = payload.get("cost_scope")
    if scope is not None:
        try:
            payload["cost_scope"] = _normalise_cost_scope(scope)
        except EgressAuthorizationError:
            payload["cost_scope"] = _json_safe(scope)
    canonical = json.dumps(
        _json_safe(payload),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def read_audio_bytes(audio_path: Path) -> bytes:
    """Read the current audio bytes once, failing closed on any read error."""
    path = Path(audio_path)
    if not path.is_file():
        raise EgressAuthorizationError(
            AUDIO_READ_FAILED, "audio file does not exist", field="audio"
        )
    try:
        return path.read_bytes()
    except OSError as exc:
        raise EgressAuthorizationError(
            AUDIO_READ_FAILED, f"audio file could not be read: {exc}", field="audio"
        ) from None


def file_digest(audio_path: Path) -> tuple[str, int]:
    """Return (sha256, byte size) of the current audio bytes."""
    data = read_audio_bytes(audio_path)
    return hashlib.sha256(data).hexdigest(), len(data)


def _require_non_negative_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID,
            f"{name} must be a non-negative integer",
            field="cost_scope",
        )
    return value


def _require_non_negative_number(value: Any, name: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID,
            f"{name} must be a non-negative finite number",
            field="cost_scope",
        )
    return float(value)


def validate_grant(
    grant: Any,
    *,
    audio_sha256: str,
    audio_bytes: int,
    processor: Optional[str],
    purpose: Optional[str],
    requests_used: int = 0,
    recorded_requests_used: int = 0,
    estimated_cost_units: float = 0.0,
    recorded_cost_units_used: float = 0.0,
    now: Optional[Any] = None,
) -> Dict[str, Any]:
    """Verify a grant against the current audio bytes and requested operation.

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

    expires_at = _parse_utc(
        grant.get("expires_at"), field="expires_at", require_aware=True
    )
    current = (
        _parse_utc(now, field="now") if now is not None else datetime.now(timezone.utc)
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

    if isinstance(audio_bytes, bool) or not isinstance(audio_bytes, int) or audio_bytes < 0:
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID,
            "audio_bytes must be a non-negative integer",
            field="audio",
        )
    caller_requests = _require_non_negative_int(requests_used, "requests_used")
    recorded_requests = _require_non_negative_int(
        recorded_requests_used, "recorded_requests_used"
    )
    caller_cost = _require_non_negative_number(
        estimated_cost_units, "estimated_cost_units"
    )
    recorded_cost = _require_non_negative_number(
        recorded_cost_units_used, "recorded_cost_units_used"
    )
    effective_requests = max(caller_requests, recorded_requests)
    if effective_requests + 1 > cost_scope["max_requests"]:
        raise EgressAuthorizationError(
            COST_SCOPE_EXCEEDED,
            f"request would exceed cost_scope.max_requests "
            f"({cost_scope['max_requests']}; used {effective_requests})",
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
        if recorded_cost + caller_cost > cost_scope["max_cost_units"] + 1e-9:
            raise EgressAuthorizationError(
                COST_SCOPE_EXCEEDED,
                f"estimated cost {recorded_cost + caller_cost} exceeds "
                f"cost_scope.max_cost_units ({cost_scope['max_cost_units']})",
                field="cost_scope",
            )

    normalised_for_id = {
        "audio_sha256": actual_sha,
        "processor": granted_processor.strip(),
        "purpose": granted_purpose.strip(),
        "expires_at": expires_at.isoformat(),
        "cost_scope": cost_scope,
    }
    grant_id = hashlib.sha256(
        json.dumps(
            normalised_for_id,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return {
        "schema": AUTH_SCHEMA,
        "status": "AUTHORIZED",
        "grant_bound": True,
        "grant_id": grant_id,
        "audio_sha256": actual_sha,
        "audio_bytes": int(audio_bytes),
        "processor": granted_processor.strip(),
        "purpose": granted_purpose.strip(),
        "expires_at": expires_at.isoformat(),
        "cost_scope": cost_scope,
        "requests_used": effective_requests,
        "recorded_requests_used": recorded_requests,
        "recorded_cost_units_used": recorded_cost,
        "estimated_cost_units": caller_cost,
    }


def authorize_bytes(
    grant: Any,
    data: bytes,
    *,
    processor: Optional[str],
    purpose: Optional[str],
    requests_used: int = 0,
    recorded_requests_used: int = 0,
    estimated_cost_units: float = 0.0,
    recorded_cost_units_used: float = 0.0,
    now: Optional[Any] = None,
) -> Dict[str, Any]:
    """Hash the exact bytes to upload once, then validate the grant against them."""
    if not isinstance(data, (bytes, bytearray)):
        raise EgressAuthorizationError(
            AUTHORIZATION_INVALID, "audio bytes must be bytes", field="audio"
        )
    payload = bytes(data)
    return validate_grant(
        grant,
        audio_sha256=hashlib.sha256(payload).hexdigest(),
        audio_bytes=len(payload),
        processor=processor,
        purpose=purpose,
        requests_used=requests_used,
        recorded_requests_used=recorded_requests_used,
        estimated_cost_units=estimated_cost_units,
        recorded_cost_units_used=recorded_cost_units_used,
        now=now,
    )


def authorize_for_audio(
    grant: Any,
    audio_path: Path,
    *,
    processor: Optional[str],
    purpose: Optional[str],
    requests_used: int = 0,
    recorded_requests_used: int = 0,
    estimated_cost_units: float = 0.0,
    recorded_cost_units_used: float = 0.0,
    now: Optional[Any] = None,
) -> Dict[str, Any]:
    """Read the current audio bytes once and validate the grant against them."""
    return authorize_bytes(
        grant,
        read_audio_bytes(audio_path),
        processor=processor,
        purpose=purpose,
        requests_used=requests_used,
        recorded_requests_used=recorded_requests_used,
        estimated_cost_units=estimated_cost_units,
        recorded_cost_units_used=recorded_cost_units_used,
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
    """JSON-safe machine-readable denial summary for a fail-closed receipt."""
    source = grant if isinstance(grant, Mapping) else {}
    expires = source.get("expires_at")
    if expires is not None and not isinstance(expires, (str, int, float, bool)):
        try:
            expires = _parse_utc(
                expires, field="expires_at", require_aware=True
            ).isoformat()
        except EgressAuthorizationError:
            expires = _json_safe(expires)
    summary: Dict[str, Any] = {
        "schema": AUTH_SCHEMA,
        "status": "DENIED",
        "grant_bound": False,
        "reason": exc.kind,
        "detail": exc.detail,
        "field": exc.field,
        "audio_sha256": _json_safe(source.get("audio_sha256")),
        "processor": _json_safe(
            processor if processor is not None else source.get("processor")
        ),
        "purpose": _json_safe(
            purpose if purpose is not None else source.get("purpose")
        ),
        "expires_at": _json_safe(expires),
        "cost_scope": _json_safe(source.get("cost_scope")),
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
    grant_id: Optional[str] = None,
    estimated_cost_units: float = 0.0,
) -> Dict[str, Any]:
    """Build the persistent UNKNOWN reconciliation-required record."""
    return {
        "schema": RECONCILIATION_SCHEMA,
        "state": "UNKNOWN",
        "reconciled": False,
        "requires_reconciliation": True,
        "grant_id": grant_id,
        "audio_sha256": audio_sha256,
        "processor": processor,
        "purpose": purpose,
        "transport_error": error_kind,
        "detail": detail,
        "attempts": attempts,
        "requests_reserved": 1,
        "cost_units_reserved": float(estimated_cost_units or 0.0),
        "estimated_cost_units": float(estimated_cost_units or 0.0),
        "blind_retry_blocked": True,
        "acceptance_blocked": True,
        "production_ready": False,
        "publish_authorized": False,
        "receipt": "receipts/asr-backcheck.json",
    }
