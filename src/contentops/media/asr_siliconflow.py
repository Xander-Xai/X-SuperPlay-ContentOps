"""Disabled online ASR boundary and private fake-transport protocol tests.

The public adapter refuses before reading audio or credentials; the project
does not yet have trusted independent transfer and cost authorization for the
current audio. Nothing in this module supplies a network opener. The private
injected protocol helper exercises synthetic responses in tests only. Missing
evidence is never approval.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from contentops.media import asr_egress_auth

__all__ = [
    "API_KEY_ENV",
    "DEFAULT_ENDPOINT",
    "DEFAULT_MODEL",
    "ENDPOINT_ENV",
    "MAX_FILE_BYTES",
    "MODEL_ENV",
    "AsrTransportError",
    "AuthorizedTranscription",
    "Transcription",
    "redact",
    "transcribe",
    "transcribe_authorized",
]

#: Historical provider defaults used as constants in protocol fixtures only.
DEFAULT_ENDPOINT = "https://api.siliconflow.cn/v1/audio/transcriptions"
DEFAULT_MODEL = "XingChenAGI/XingChenASR-V3.2"

API_KEY_ENV = "SILICONFLOW_API_KEY"
ENDPOINT_ENV = "SILICONFLOW_ASR_ENDPOINT"
MODEL_ENV = "SILICONFLOW_ASR_MODEL"

#: Vendor-documented upload ceiling. A narration track for a few minutes is far
#: below this; the check exists so an unexpected input fails loudly and early
#: instead of being silently truncated or rejected by the server as a 413.
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_DURATION_S = 3600

#: Error kinds. The caller distinguishes them because the right operator action
#: differs: a missing credential is a configuration task, while an outage or
#: unknown outcome requires reconciliation before any retry, and a protocol
#: error means the provider changed its contract.
MISSING_CREDENTIAL = "MISSING_CREDENTIAL"
CREDENTIAL = "CREDENTIAL"
UNAVAILABLE = "UNAVAILABLE"
REQUEST = "REQUEST"
OVERSIZE = "OVERSIZE"
PROTOCOL = "PROTOCOL"
EMPTY_TRANSCRIPT = "EMPTY_TRANSCRIPT"


class AsrTransportError(RuntimeError):
    """A transcription could not be obtained. Never a passing result."""

    def __init__(
        self,
        kind: str,
        detail: str,
        *,
        status: Optional[int] = None,
        attempts: int = 1,
        authorization: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.kind = kind
        self.detail = detail
        self.status = status
        self.attempts = attempts
        self.authorization = authorization
        super().__init__(f"{kind}: {detail}")


@dataclass(frozen=True)
class Transcription:
    """A validated transcript plus what the provider actually gave us."""

    text: str
    model: str
    endpoint: str
    attempts: int
    language: Optional[str] = None
    timestamps: Tuple[Dict[str, Any], ...] = ()
    capabilities: Dict[str, Any] = field(default_factory=dict)
    request_id: Optional[str] = None


def redact(value: str, api_key: Optional[str] = None) -> str:
    """Remove a credential from text that is about to be logged or receipted."""
    text = str(value or "")
    secrets: List[str] = []
    if api_key:
        secrets.append(api_key)
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[redacted]")
    return text


def _resolve_key(api_key: Optional[str]) -> str:
    key = (api_key or "").strip()
    if not key:
        raise AsrTransportError(
            MISSING_CREDENTIAL,
            "no synthetic test credential was supplied; no transcription was attempted",
        )
    return key


def _multipart(
    *,
    fields: Dict[str, str],
    file_name: str,
    file_bytes: bytes,
    boundary: str,
) -> bytes:
    """Build a multipart/form-data body with the standard library only.

    ``requests`` is deliberately not introduced: adding a dependency to move one
    request would be a change bigger than the feature.
    """
    chunks: List[bytes] = []
    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8")
        )
        chunks.append(str(value).encode("utf-8"))
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}\r\n".encode("utf-8"))
    chunks.append(
        f'Content-Disposition: form-data; name="file"; filename="{file_name}"\r\n'.encode(
            "utf-8"
        )
    )
    chunks.append(b"Content-Type: application/octet-stream\r\n\r\n")
    chunks.append(file_bytes)
    chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks)


def _classify_status(status: int) -> str:
    if status in (401, 403):
        return CREDENTIAL
    if status == 413:
        return OVERSIZE
    if status == 429 or 500 <= status < 600:
        return UNAVAILABLE
    return REQUEST


def _validate_body(payload: Any) -> Tuple[str, Optional[str], Tuple[Dict[str, Any], ...]]:
    """Check the response shape without inventing fields the vendor omits."""
    if not isinstance(payload, dict):
        raise AsrTransportError(PROTOCOL, "response is not a JSON object")

    text = payload.get("text")
    if not isinstance(text, str):
        raise AsrTransportError(
            PROTOCOL, "response has no string 'text' field"
        )
    if not text.strip():
        raise AsrTransportError(EMPTY_TRANSCRIPT, "provider returned an empty transcript")

    language = payload.get("language")
    if language is not None and not isinstance(language, str):
        raise AsrTransportError(PROTOCOL, "'language' is present but is not a string")

    words: Tuple[Dict[str, Any], ...] = ()
    for key in ("words", "segments"):
        candidate = payload.get(key)
        if candidate is None:
            continue
        if not isinstance(candidate, list):
            raise AsrTransportError(PROTOCOL, f"'{key}' is present but is not a list")
        words = tuple(item for item in candidate if isinstance(item, dict))
        break

    return text, language, words


def transcribe(audio_path: Path, **kwargs: Any) -> Transcription:
    """Online ASR is unavailable until current transfer and spend grants bind the request."""
    raise AsrTransportError("ONLINE_ASR_BLOCKED",
                            "independent audio transfer and cost authorization is not implemented")


@dataclass(frozen=True)
class AuthorizedTranscription:
    """A fake-transport transcription plus the grant binding that allowed it."""

    transcription: Transcription
    authorization: Dict[str, Any]


def transcribe_authorized(
    audio_path: Path,
    *,
    opt_in: bool,
    grant: Optional[Mapping[str, Any]],
    processor: Optional[str],
    purpose: Optional[str],
    credential_loader: Optional[Callable[[], str]] = None,
    opener: Optional[Callable[[urllib.request.Request, float], Tuple[int, bytes]]] = None,
    model: Optional[str] = None,
    endpoint: Optional[str] = None,
    timeout: float = 180.0,
    now: Optional[Any] = None,
    requests_used: int = 0,
    recorded_requests_used: int = 0,
    estimated_cost_units: float = 0.0,
    recorded_cost_units_used: float = 0.0,
    before_transport: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> AuthorizedTranscription:
    """Run one explicitly authorized online transcription through a fake opener.

    The current audio bytes are read **once**, hashed, and validated together
    with the grant, processor, purpose, expiry and persisted cost/usage state
    **before** the credential loader is called and **before** the transport
    opener runs. Those exact verified bytes are then placed in the request
    body, so a file swap during credential lookup cannot change the payload.
    Without ``opt_in`` the request never reaches the transport. No network
    opener exists in this module.
    """
    if not opt_in:
        raise asr_egress_auth.EgressAuthorizationError(
            asr_egress_auth.ONLINE_ASR_NOT_OPTED_IN,
            "online ASR requires an explicit opt-in request",
        )
    data = asr_egress_auth.read_audio_bytes(Path(audio_path))
    summary = asr_egress_auth.authorize_bytes(
        grant,
        data,
        processor=processor,
        purpose=purpose,
        requests_used=requests_used,
        recorded_requests_used=recorded_requests_used,
        estimated_cost_units=estimated_cost_units,
        recorded_cost_units_used=recorded_cost_units_used,
        now=now,
    )
    try:
        if opener is None:
            raise AsrTransportError(
                "ONLINE_ASR_BLOCKED",
                "no authorized fake transport opener was supplied; no request was made",
                authorization=summary,
            )
        if credential_loader is None:
            raise AsrTransportError(
                MISSING_CREDENTIAL,
                "no credential loader was supplied; no request was made",
                authorization=summary,
            )
        key = _resolve_key(credential_loader())
        if (
            hashlib.sha256(data).hexdigest() != summary["audio_sha256"]
            or len(data) != summary["audio_bytes"]
        ):
            raise asr_egress_auth.EgressAuthorizationError(
                asr_egress_auth.AUDIO_SHA_MISMATCH,
                "authorized audio bytes do not match the request payload",
                field="audio_sha256",
            )
        if before_transport is not None:
            before_transport(summary)
        transcription = _transcribe_with_test_transport(
            Path(audio_path),
            model=model,
            api_key=key,
            endpoint=endpoint,
            timeout=timeout,
            opener=opener,
            audio_data=data,
        )
    except asr_egress_auth.EgressAuthorizationError:
        raise
    except AsrTransportError as exc:
        if getattr(exc, "authorization", None) is None:
            exc.authorization = summary
        raise
    except Exception as exc:
        try:
            setattr(exc, "authorization", summary)
        except Exception:
            pass
        raise
    return AuthorizedTranscription(transcription=transcription, authorization=summary)


def _transcribe_with_test_transport(
    audio_path: Path,
    *,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    endpoint: Optional[str] = None,
    timeout: float = 180.0,
    opener: Callable[[urllib.request.Request, float], Tuple[int, bytes]],
    audio_data: Optional[bytes] = None,
) -> Transcription:
    """Exercise an injected fake transport only. Raises :class:`AsrTransportError` on any doubt.

    Args:
        audio_path: the narration track to transcribe.
        model: fixture model id, defaulting to DEFAULT_MODEL.
        api_key: synthetic test key; never read production environment.
        endpoint: optional fixture URL for constructing a test request.
        timeout: single simulated attempt timeout.
        opener: fake transport returning ``(status, body)``. No retries.
        audio_data: already-verified bytes supplied by an authorized caller; when
            present the file is never re-read for the request body.
    """
    audio = Path(audio_path)
    verified_bytes: Optional[bytes] = None
    if audio_data is None:
        if not audio.is_file():
            raise AsrTransportError(REQUEST, "audio file does not exist")
        size = audio.stat().st_size
        if size <= 0:
            raise AsrTransportError(REQUEST, "audio file is empty")
        if size > MAX_FILE_BYTES:
            raise AsrTransportError(
                OVERSIZE,
                f"audio is {size} bytes, above the {MAX_FILE_BYTES}-byte upload ceiling",
            )
    else:
        verified_bytes = bytes(audio_data)
        size = len(verified_bytes)
        if size <= 0:
            raise AsrTransportError(REQUEST, "audio file is empty")
        if size > MAX_FILE_BYTES:
            raise AsrTransportError(
                OVERSIZE,
                f"audio is {size} bytes, above the {MAX_FILE_BYTES}-byte upload ceiling",
            )

    resolved_model = (
        model or DEFAULT_MODEL
    ).strip()
    if not resolved_model:
        raise AsrTransportError(REQUEST, "no ASR model id was supplied")
    resolved_endpoint = (
        endpoint or DEFAULT_ENDPOINT
    ).strip()

    key = _resolve_key(api_key)
    perform = opener

    fields = {"model": resolved_model}
    boundary = f"----contentops{uuid.uuid4().hex}"
    body = _multipart(
        fields=fields,
        file_name=audio.name,
        file_bytes=verified_bytes if verified_bytes is not None else audio.read_bytes(),
        boundary=boundary,
    )

    request = urllib.request.Request(
        resolved_endpoint,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
    )
    try:
        status, raw = perform(request, timeout)
    except Exception:
        raise AsrTransportError(
            UNAVAILABLE, "transport outcome unknown; reconcile before another attempt", attempts=1
        ) from None

    if status == 200:
        try:
            payload = json.loads(raw.decode("utf-8", errors="replace") or "{}")
        except ValueError as exc:
            raise AsrTransportError(
                PROTOCOL, f"response is not valid JSON: {exc}", status=status,
                attempts=1,
            ) from None
        text, language, words = _validate_body(payload)
        return Transcription(
            text=text,
            model=resolved_model,
            endpoint=resolved_endpoint,
            attempts=1,
            language=language,
            timestamps=words,
            capabilities={
                "text": True,
                "timestamps": bool(words),
                "language": language is not None,
                "role": "DETECTOR_ONLY",
                "can_approve_quality": False,
            },
            request_id=payload.get("trace_id") if isinstance(payload, dict) else None,
        )

    kind = _classify_status(status)
    snippet = redact(raw.decode("utf-8", errors="replace")[:200], key)
    detail = f"HTTP {status}: {snippet}"
    if kind == UNAVAILABLE:
        detail += "; transport outcome unknown; reconcile before another attempt"
    raise AsrTransportError(kind, detail, status=status, attempts=1)
