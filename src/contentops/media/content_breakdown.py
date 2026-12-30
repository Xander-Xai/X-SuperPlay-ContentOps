"""Offline 3-tier content breakdown contract (Issue #524 / OSS-06).

Priority order (strict, fail-closed):
1. Provided subtitles (SRT string or normalized segment list)
2. Local ASR callable (injected offline; never online ASR)
3. Optional OCR callable (disabled by default; requires explicit authorization)

Extracted text (``spoken_transcript`` / ``on_screen_text``) and advisory
``model_interpretation`` stay in separate layers. Zero third-party
dependencies, zero network calls, zero paid API calls, and no mutation of
caller inputs.
"""

from __future__ import annotations

import copy
import math
import re
from typing import Any, Callable, Sequence

SCHEMA_VERSION = "contentops.content-breakdown/v1"
OCR_AUTH_REQUIRED_ERROR = (
    "OCR_AUTHORIZATION_REQUIRED: explicit authorization is required before enabling OCR"
)

_NO_TEXT_PENDING = (
    "No text extracted from subtitles, local ASR, or enabled OCR; manual review required."
)
_INTERPRETATION_PENDING = (
    "Model interpretation is advisory only and requires human review."
)

_TIMECODE_RE = re.compile(r"^(\d{2,}):([0-5]\d):([0-5]\d)[,.](\d{3})$")


def _is_non_bool_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_timecode_ms(raw: str) -> int:
    text = raw.strip()
    match = _TIMECODE_RE.match(text)
    if match is None:
        raise ValueError(f"Invalid SRT timecode: {text!r}")
    hours, minutes, seconds, millis = (int(part) for part in match.groups())
    return ((hours * 3600) + (minutes * 60) + seconds) * 1000 + millis


def parse_srt(srt_text: str) -> list[dict[str, Any]]:
    """Parse an SRT string into validated ``{start_ms, end_ms, text}`` cues.

    Accepts LF or CRLF line endings, optional UTF-8 BOM, optional numeric cue
    indices, and ``,`` or ``.`` millisecond separators. Rejects malformed,
    negative, or inverted (``end_ms < start_ms``) timecodes with ``ValueError``.
    """
    if not isinstance(srt_text, str):
        raise ValueError("srt_text must be a string")

    cleaned = srt_text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned:
        return []

    cues: list[dict[str, Any]] = []
    blocks = re.split(r"\n[ \t]*\n", cleaned)
    for block in blocks:
        lines = [line.strip() for line in block.split("\n")]
        while lines and not lines[0]:
            lines.pop(0)
        while lines and not lines[-1]:
            lines.pop()
        if not lines:
            continue

        if lines[0].isascii() and lines[0].isdigit() and len(lines) >= 2:
            lines = lines[1:]

        timing_line = lines[0]
        parts = timing_line.split("-->")
        if len(parts) != 2:
            raise ValueError(f"Invalid SRT timing line: {timing_line!r}")

        start_ms = _parse_timecode_ms(parts[0])
        end_ms = _parse_timecode_ms(parts[1])
        if end_ms < start_ms:
            raise ValueError(
                f"SRT cue end_ms ({end_ms}) must be >= start_ms ({start_ms})"
            )

        cue_text = "\n".join(lines[1:]).strip()
        cues.append({"start_ms": start_ms, "end_ms": end_ms, "text": cue_text})

    return cues


MAX_LEGACY_ASR_MS = 10**12  # bounded safe maximum for legacy seconds -> ms offsets


def _is_non_bool_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _legacy_seconds_to_ms(value: Any, *, idx: int, field: str) -> int:
    try:
        scaled = value * 1000
        if not math.isfinite(scaled) or scaled < 0 or scaled > MAX_LEGACY_ASR_MS:
            raise ValueError(
                f"asr_local segment[{idx}] {field} overflows the bounded millisecond range"
            )
    except OverflowError:
        raise ValueError(
            f"asr_local segment[{idx}] {field} overflows the bounded millisecond range"
        ) from None
    return int(round(scaled))


def segments_from_asr_local(segments: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize ``asr_local``-style segments to validated millisecond ``{start_ms, end_ms, text}``.

    Accepts the real ``asr_local.parse_output`` shape (``start_ms``/``end_ms``
    strict non-negative ints) as well as legacy second-based ``{start, end}``
    numbers. Any ``start_ms``/``end_ms`` key selects the millisecond branch;
    mixed, missing, or invalid keys raise ``ValueError``. Pure helper with no
    dependency on ``asr_local`` and no mutation of inputs.
    """
    if not isinstance(segments, (list, tuple)):
        raise ValueError("asr_local segments must be a list or tuple")

    converted: list[dict[str, Any]] = []
    for idx, item in enumerate(segments):
        if not isinstance(item, dict):
            raise ValueError(f"asr_local segment[{idx}] must be a dict")
        text = item.get("text")

        if "start_ms" in item or "end_ms" in item:
            start_ms = item.get("start_ms")
            end_ms = item.get("end_ms")
            if (
                "start_ms" not in item
                or not _is_non_bool_int(start_ms)
                or start_ms < 0
            ):
                raise ValueError(
                    f"asr_local segment[{idx}] start_ms must be a non-negative int"
                )
            if "end_ms" not in item or not _is_non_bool_int(end_ms) or end_ms < 0:
                raise ValueError(
                    f"asr_local segment[{idx}] end_ms must be a non-negative int"
                )
            if end_ms < start_ms:
                raise ValueError(
                    f"asr_local segment[{idx}] end_ms ({end_ms}) must be >= start_ms ({start_ms})"
                )
            if not isinstance(text, str):
                raise ValueError(f"asr_local segment[{idx}] text must be a string")
            converted.append(
                {"start_ms": start_ms, "end_ms": end_ms, "text": text}
            )
            continue

        start = item.get("start")
        end = item.get("end")

        if not _is_non_bool_number(start) or start < 0:
            raise ValueError(
                f"asr_local segment[{idx}] start must be a non-negative finite number"
            )
        if not _is_non_bool_number(end) or end < 0:
            raise ValueError(
                f"asr_local segment[{idx}] end must be a non-negative finite number"
            )
        if end < start:
            raise ValueError(
                f"asr_local segment[{idx}] end ({end}) must be >= start ({start})"
            )
        if not isinstance(text, str):
            raise ValueError(f"asr_local segment[{idx}] text must be a string")

        start_ms = _legacy_seconds_to_ms(start, idx=idx, field="start")
        end_ms = _legacy_seconds_to_ms(end, idx=idx, field="end")
        converted.append(
            {
                "start_ms": start_ms,
                "end_ms": end_ms,
                "text": text,
            }
        )
    return converted


def _normalize_segments(
    raw_segments: Any,
    *,
    method: str,
    provenance: str,
) -> list[dict[str, Any]]:
    if raw_segments is None:
        return []
    if not isinstance(raw_segments, (list, tuple)):
        raise ValueError(f"{method} segments must be a list or tuple")

    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_segments):
        if not isinstance(item, dict):
            raise ValueError(f"{method} segment[{idx}] must be a dict")
        start_ms = item.get("start_ms")
        end_ms = item.get("end_ms")
        text = item.get("text")

        if not _is_non_bool_int(start_ms) or start_ms < 0:
            raise ValueError(
                f"{method} segment[{idx}] start_ms must be a non-negative int"
            )
        if not _is_non_bool_int(end_ms) or end_ms < 0:
            raise ValueError(
                f"{method} segment[{idx}] end_ms must be a non-negative int"
            )
        if end_ms < start_ms:
            raise ValueError(
                f"{method} segment[{idx}] end_ms ({end_ms}) must be >= start_ms ({start_ms})"
            )
        if not isinstance(text, str):
            raise ValueError(f"{method} segment[{idx}] text must be a string")
        if text.strip() == "":
            continue

        seg_provenance = (
            str(item["provenance"])
            if item.get("provenance") is not None
            else provenance
        )
        normalized.append(
            {
                "start_ms": int(start_ms),
                "end_ms": int(end_ms),
                "text": text,
                "method": method,
                "provenance": seg_provenance,
            }
        )
    return normalized


def _normalize_interpretations(interpretations: Any) -> list[dict[str, Any]]:
    if interpretations is None:
        return []
    if not isinstance(interpretations, (list, tuple)):
        raise ValueError("interpretations must be a list or tuple")

    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(interpretations):
        if not isinstance(item, dict):
            raise ValueError(f"interpretations[{idx}] must be a dict")
        if "evidence_refs" in item:
            raw_refs = item["evidence_refs"]
            if not isinstance(raw_refs, (list, tuple)) or any(
                not isinstance(ref, str) for ref in raw_refs
            ):
                raise ValueError(
                    f"interpretations[{idx}] evidence_refs must be a list or tuple of strings"
                )
        entry = copy.deepcopy(item)
        if "evidence_refs" in entry:
            entry["evidence_refs"] = list(entry["evidence_refs"])
        entry["advisory_only"] = True
        entry["needs_human_review"] = True
        normalized.append(entry)
    return normalized


def build_content_breakdown(
    *,
    source_id: str = "unknown",
    language: str = "unknown",
    duration_ms: int | None = None,
    subtitles: str | Sequence[dict[str, Any]] | None = None,
    local_asr_fn: Callable[[], Sequence[dict[str, Any]] | None] | None = None,
    ocr_enabled: bool = False,
    ocr_authorized: bool = False,
    ocr_fn: Callable[[], Sequence[dict[str, Any]] | None] | None = None,
    interpretations: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build an offline 3-tier content breakdown without mutating inputs."""
    if not isinstance(ocr_enabled, bool):
        raise ValueError("ocr_enabled must be a bool")
    if not isinstance(ocr_authorized, bool):
        raise ValueError("ocr_authorized must be a bool")

    # Authorization guard runs before touching any input or callable.
    if ocr_enabled and not ocr_authorized:
        raise ValueError(OCR_AUTH_REQUIRED_ERROR)

    if duration_ms is not None and (not _is_non_bool_int(duration_ms) or duration_ms < 0):
        raise ValueError("duration_ms must be a non-negative int or None")

    # Normalize subtitles (Tier 1) before deciding whether lower tiers run.
    if subtitles is None:
        raw_subtitles: Any = []
    elif isinstance(subtitles, str):
        raw_subtitles = parse_srt(subtitles)
    else:
        raw_subtitles = subtitles

    subtitle_segments = _normalize_segments(
        raw_subtitles,
        method="subtitles",
        provenance="provided_subtitles",
    )

    extraction_method = "none"
    spoken_transcript: list[dict[str, Any]] = []
    on_screen_text: list[dict[str, Any]] = []
    pending_verification: list[str] = []

    if subtitle_segments:
        extraction_method = "subtitles"
        spoken_transcript = subtitle_segments
        fallback_chain = {
            "subtitles": "used",
            "local_asr": "skipped",
            "ocr": "skipped" if ocr_enabled else "disabled",
        }
    else:
        asr_segments: list[dict[str, Any]] = []
        if local_asr_fn is not None:
            if not callable(local_asr_fn):
                raise ValueError("local_asr_fn must be callable or None")
            raw_asr = local_asr_fn()
            if raw_asr is not None:
                asr_segments = _normalize_segments(
                    segments_from_asr_local(raw_asr),
                    method="local_asr",
                    provenance="local_asr",
                )

        if asr_segments:
            extraction_method = "local_asr"
            spoken_transcript = asr_segments
            fallback_chain = {
                "subtitles": "missing",
                "local_asr": "used",
                "ocr": "skipped" if ocr_enabled else "disabled",
            }
        else:
            ocr_segments: list[dict[str, Any]] = []
            if ocr_enabled and ocr_authorized and ocr_fn is not None:
                if not callable(ocr_fn):
                    raise ValueError("ocr_fn must be callable or None")
                ocr_segments = _normalize_segments(
                    ocr_fn(),
                    method="ocr",
                    provenance="ocr",
                )

            if ocr_segments:
                extraction_method = "ocr"
                on_screen_text = ocr_segments
                fallback_chain = {
                    "subtitles": "missing",
                    "local_asr": "missing",
                    "ocr": "used",
                }
            else:
                extraction_method = "none"
                if not ocr_enabled:
                    ocr_status = "disabled"
                elif ocr_fn is None:
                    ocr_status = "not_configured"
                else:
                    ocr_status = "missing"
                fallback_chain = {
                    "subtitles": "missing",
                    "local_asr": "missing",
                    "ocr": ocr_status,
                }
                pending_verification.append(_NO_TEXT_PENDING)

    model_interpretation = _normalize_interpretations(interpretations)
    if model_interpretation:
        pending_verification.append(_INTERPRETATION_PENDING)

    evidence: list[dict[str, Any]] = []
    for layer_name, prefix, segments in (
        ("spoken_transcript", "seg", spoken_transcript),
        ("on_screen_text", "ocr", on_screen_text),
    ):
        for idx, seg in enumerate(segments):
            evidence.append(
                {
                    "ref": f"{prefix}-{idx}",
                    "layer": layer_name,
                    "method": seg["method"],
                    "start_ms": seg["start_ms"],
                    "end_ms": seg["end_ms"],
                    "provenance": seg["provenance"],
                }
            )

    return {
        "schema": SCHEMA_VERSION,
        "source_id": str(source_id),
        "language": str(language),
        "duration_ms": duration_ms,
        "extraction_method": extraction_method,
        "fallback_chain": fallback_chain,
        "spoken_transcript": spoken_transcript,
        "on_screen_text": on_screen_text,
        "model_interpretation": model_interpretation,
        "evidence": evidence,
        "pending_verification": pending_verification,
        "ocr_enabled": ocr_enabled,
        "online_asr_enabled": False,
        "network_called": False,
        "paid_api_called": False,
        "asr_backcheck_modified": False,
    }


def format_breakdown(breakdown: dict[str, Any]) -> str:
    """Format a content breakdown dictionary into a readable text report."""
    chain = breakdown.get("fallback_chain") or {}
    lines = [
        f"schema: {breakdown.get('schema', SCHEMA_VERSION)}",
        f"source_id: {breakdown.get('source_id', 'unknown')}",
        f"language: {breakdown.get('language', 'unknown')}",
        f"duration_ms: {breakdown.get('duration_ms')}",
        f"extraction_method: {breakdown.get('extraction_method', 'none')}",
        (
            "fallback_chain: "
            f"subtitles={chain.get('subtitles', 'unknown')}, "
            f"local_asr={chain.get('local_asr', 'unknown')}, "
            f"ocr={chain.get('ocr', 'unknown')}"
        ),
        "",
        "spoken_transcript:",
    ]

    spoken = breakdown.get("spoken_transcript") or []
    if spoken:
        for idx, seg in enumerate(spoken):
            lines.append(
                f"  - [seg-{idx}] {seg.get('start_ms')}..{seg.get('end_ms')}ms "
                f"({seg.get('method')}): {seg.get('text', '')}"
            )
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append("on_screen_text:")
    on_screen = breakdown.get("on_screen_text") or []
    if on_screen:
        for idx, seg in enumerate(on_screen):
            lines.append(
                f"  - [ocr-{idx}] {seg.get('start_ms')}..{seg.get('end_ms')}ms "
                f"({seg.get('method')}): {seg.get('text', '')}"
            )
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append("model_interpretation:")
    interps = breakdown.get("model_interpretation") or []
    if interps:
        for item in interps:
            topic = item.get("topic", "note")
            claim = item.get("claim", "")
            refs = ", ".join(str(r) for r in (item.get("evidence_refs") or []))
            lines.append(
                f"  - [{topic}] {claim} (refs: {refs or 'none'}, "
                f"advisory_only={item.get('advisory_only')}, "
                f"needs_human_review={item.get('needs_human_review')})"
            )
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append("pending_verification:")
    pending = breakdown.get("pending_verification") or []
    if pending:
        for item in pending:
            lines.append(f"  - {item}")
    else:
        lines.append("  (none)")

    return "\n".join(lines)
