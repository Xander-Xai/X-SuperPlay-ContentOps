"""MiniMax subscription ASR (``asr-1.0``) adapter with bounded authorization.

The public adapter refuses before reading audio or credentials. An online
transcription runs only through :func:`transcribe_authorized`, which validates
an explicit grant bound to the current audio digest, processor, purpose, expiry
and cost scope **before** any credential lookup or transport call. The real
urllib opener lives here and is used only when the caller explicitly passes
``allow_live_transport=True`` (production M5 after policy authorization);
tests always inject a fake opener. Missing evidence is never approval.
"""

from __future__ import annotations

import hashlib
import json
import socket
import urllib.error
import urllib.request
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from contentops.media import asr_egress_auth

__all__ = [
    "API_KEY_ENV",
    "DEFAULT_ENDPOINT",
    "DEFAULT_MODEL",
    "DEFAULT_LANGUAGE",
    "MAX_DURATION_S",
    "MAX_FILE_BYTES",
    "PROCESSOR",
    "PURPOSE",
    "AsrTransportError",
    "AuthorizedTranscription",
    "Transcription",
    "default_opener",
    "env_credential_loader",
    "redact",
    "transcribe",
    "transcribe_authorized",
]

#: Official MiniMax speech-to-text endpoint (verified against the vendor API).
DEFAULT_ENDPOINT = "https://api.minimax.cn/v1/speech_to_text"
DEFAULT_MODEL = "asr-1.0"
DEFAULT_LANGUAGE = "zh"

API_KEY_ENV = "MINIMAX_API_KEY"

PROCESSOR = "minimax"
PURPOSE = "narration-backcheck"

#: Vendor-documented upload ceiling: 50 MB and 500 seconds per request.
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_DURATION_S = 500

#: Error kinds. Values match :mod:`asr_siliconflow` so the M5 stage handles
#: both providers with the same dispatch table.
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


def env_credential_loader() -> str:
    """Read the subscription key from the environment. Never logs its value."""
    return os.environ.get(API_KEY_ENV, "")


def _resolve_key(api_key: Optional[str]) -> str:
    key = (api_key or "").strip()
    if not key:
        raise AsrTransportError(
            MISSING_CREDENTIAL,
            "no MiniMax credential was supplied; no transcription was attempted",
        )
    return key


def _default_opener(request: urllib.request.Request, timeout: float) -> Tuple[int, bytes]:
    """Real urllib transport returning ``(status, body)`` and classifying errors.

    A non-200 response is never retried: the body is read and re-raised as an
    :class:`AsrTransportError` with the vendor's error snippet (redacted by the
    caller). An indeterminate socket/timeout outcome is ``UNAVAILABLE`` so the
    caller must reconcile before another attempt.
    """
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return int(response.status), response.read()
    except urllib.error.HTTPError as exc:
        body = b""
        try:
            body = exc.read()
        except Exception:  # noqa: BLE001 - reading the error body is best effort
            pass
        auth_header = (
            request.get_header("Authorization")
            or request.get_header("authorization")
            or ""
        )
        bearer_key = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else None
        snippet = redact(body.decode("utf-8", errors="replace")[:200], bearer_key)
        raise AsrTransportError(
            _classify_status(int(exc.code)),
            f"HTTP {exc.code}: {snippet}",
            status=int(exc.code),
            attempts=1,
        ) from None
    except (socket.timeout, TimeoutError, OSError):
        raise AsrTransportError(
            UNAVAILABLE, "transport outcome unknown; reconcile before another attempt",
            attempts=1,
        ) from None


#: Public name used by the M5 stage when no injected opener is supplied.
default_opener = _default_opener


def _multipart(
    *,
    fields: Dict[str, str],
    file_name: str,
    file_bytes: bytes,
    boundary: str,
) -> bytes:
    """Build a multipart/form-data body with the standard library only."""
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


def _validate_body(
    payload: Any, redacted: Optional[str] = None
) -> Tuple[str, Tuple[Dict[str, Any], ...], Optional[float], Optional[str]]:
    """Check the response shape without inventing fields the vendor omits."""
    if not isinstance(payload, dict):
        raise AsrTransportError(
            PROTOCOL, "response is not a JSON object: "
            + redact(str(payload)[:200], redacted)
        )

    text = payload.get("text")
    if not isinstance(text, str):
        raise AsrTransportError(PROTOCOL, "response has no string 'text' field")
    if not text.strip():
        raise AsrTransportError(EMPTY_TRANSCRIPT, "provider returned an empty transcript")

    segments: Tuple[Dict[str, Any], ...] = ()
    candidate = payload.get("segments")
    if candidate is not None:
        if not isinstance(candidate, list):
            raise AsrTransportError(PROTOCOL, "'segments' is present but is not a list")
        segments = tuple(item for item in candidate if isinstance(item, dict))

    duration = payload.get("duration")
    if duration is not None and (isinstance(duration, bool) or not isinstance(duration, (int, float))):
        raise AsrTransportError(PROTOCOL, "'duration' is present but is not a number")

    trace_id = payload.get("trace_id")
    if trace_id is not None and not isinstance(trace_id, str):
        raise AsrTransportError(PROTOCOL, "'trace_id' is present but is not a string")

    return text, segments, (float(duration) if duration is not None else None), trace_id


def transcribe(audio_path: Path, **kwargs: Any) -> Transcription:
    """Online ASR is unavailable until current transfer and spend grants bind the request."""
    raise AsrTransportError("ONLINE_ASR_BLOCKED",
                            "independent audio transfer and cost authorization is not implemented")


@dataclass(frozen=True)
class AuthorizedTranscription:
    """An authorized transcription plus the grant binding that allowed it."""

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
    response_format: str = "verbose_json",
    timestamp_level: str = "word",
    language: str = DEFAULT_LANGUAGE,
    timeout: float = 180.0,
    allow_live_transport: bool = False,
    now: Optional[Any] = None,
    requests_used: int = 0,
    recorded_requests_used: int = 0,
    estimated_cost_units: float = 0.0,
    recorded_cost_units_used: float = 0.0,
    before_transport: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> AuthorizedTranscription:
    """Run one explicitly authorized online transcription.

    The current audio bytes are read **once**, hashed, and validated together
    with the grant, processor, purpose, expiry and persisted cost/usage state
    **before** the credential loader is called and **before** the transport
    opener runs. Those exact verified bytes are then placed in the request
    body, so a file swap during credential lookup cannot change the payload.
    Without ``opt_in`` the request never reaches the transport. The real
    network opener is only used when ``allow_live_transport`` is True and no
    injected opener is supplied; tests must keep the default (False).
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
            if not allow_live_transport:
                raise AsrTransportError(
                    "ONLINE_ASR_BLOCKED",
                    "no authorized transport opener was supplied and live transport "
                    "is not enabled; no request was made",
                    authorization=summary,
                )
            opener = _default_opener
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
        transcription = _transcribe_once(
            Path(audio_path),
            model=model,
            api_key=key,
            endpoint=endpoint,
            response_format=response_format,
            timestamp_level=timestamp_level,
            language=language,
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


def _transcribe_once(
    audio_path: Path,
    *,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    endpoint: Optional[str] = None,
    response_format: str = "verbose_json",
    timestamp_level: str = "word",
    language: str = DEFAULT_LANGUAGE,
    timeout: float = 180.0,
    opener: Callable[[urllib.request.Request, float], Tuple[int, bytes]],
    audio_data: Optional[bytes] = None,
) -> Transcription:
    """Exercise one authorized transport attempt. Raises on any doubt.

    ``language`` travels as an HTTP request header (the official contract);
    it is deliberately never placed in the form body.
    """
    audio = Path(audio_path)
    verified_bytes: Optional[bytes] = None
    if audio_data is None:
        if not audio.is_file():
            raise AsrTransportError(REQUEST, "audio file does not exist")
        size = audio.stat().st_size
        if size <= 0:
            raise AsrTransportError(REQUEST, "audio file is empty")
        verified_bytes = audio.read_bytes()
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

    resolved_model = (model or DEFAULT_MODEL).strip()
    if not resolved_model:
        raise AsrTransportError(REQUEST, "no ASR model id was supplied")
    resolved_endpoint = (endpoint or DEFAULT_ENDPOINT).strip()
    resolved_format = (response_format or "verbose_json").strip()
    resolved_level = (timestamp_level or "").strip()
    resolved_language = (language or "").strip()

    key = _resolve_key(api_key)

    fields = {"model": resolved_model, "response_format": resolved_format}
    if resolved_level and resolved_format == "verbose_json":
        fields["timestamp_level"] = resolved_level
    boundary = f"----contentops{uuid.uuid4().hex}"
    body = _multipart(
        fields=fields,
        file_name=audio.name,
        file_bytes=verified_bytes,
        boundary=boundary,
    )

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Accept": "application/json",
    }
    if resolved_language:
        headers["language"] = resolved_language

    request = urllib.request.Request(
        resolved_endpoint,
        data=body,
        method="POST",
        headers=headers,
    )
    try:
        status, raw = opener(request, timeout)
    except AsrTransportError as exc:
        exc.detail = redact(exc.detail, key)
        raise
    except Exception:
        raise AsrTransportError(
            UNAVAILABLE, "transport outcome unknown; reconcile before another attempt",
            attempts=1,
        ) from None

    if status == 200:
        try:
            payload = json.loads(raw.decode("utf-8", errors="replace") or "{}")
        except ValueError as exc:
            raise AsrTransportError(
                PROTOCOL, f"response is not valid JSON: {redact(str(exc), key)}",
                status=status, attempts=1,
            ) from None
        text, segments, duration, trace_id = _validate_body(payload, key)
        if duration is not None and float(duration) > MAX_DURATION_S:
            raise AsrTransportError(
                OVERSIZE,
                f"audio duration {duration}s exceeds {MAX_DURATION_S}s limit",
                status=status, attempts=1,
            )
        return Transcription(
            text=text,
            model=resolved_model,
            endpoint=resolved_endpoint,
            attempts=1,
            language=resolved_language or None,
            timestamps=segments,
            capabilities={
                "text": True,
                "timestamps": bool(segments),
                "language": bool(resolved_language),
                "timestamp_level": resolved_level or None,
                "response_format": resolved_format,
                "duration": duration,
                "billed_duration_s": duration,
                "role": "DETECTOR_ONLY",
                "can_approve_quality": False,
            },
            request_id=trace_id,
        )

    kind = _classify_status(int(status))
    snippet = redact(raw.decode("utf-8", errors="replace")[:200], key)
    detail = f"HTTP {status}: {snippet}"
    if kind == UNAVAILABLE:
        detail += "; transport outcome unknown; reconcile before another attempt"
    raise AsrTransportError(kind, detail, status=int(status), attempts=1)
