"""v2 master-chain audio pipeline: narration synthesis, word ASR, line alignment.

Business logic absorbed into ``src/`` for the unified v2 HyperFrames master
chain (ADR-031, Spec #582):

- per-line subscription TTS through :class:`MiniMaxMPlanProvider` (cache before
  billing, ``BillingGuard``, founder clone availability guard) joined with a
  fixed inter-line pause into one continuous narration file, returning exact
  measured ``line_timings`` that drive scene boundaries;
- human-signed, per-audio authorized word-level ASR (``asr_policy`` +
  ``asr_egress_auth`` + ``asr_minimax.transcribe_authorized``) writing the shared
  ``receipts/asr-usage.json`` ledger and an UNKNOWN reconciliation record;
- the pure monotonic ``align_lines_to_words`` used when narration audio is
  supplied instead of synthesized.

Nothing here reads a credential or the network on an unauthorized or injected
path; every failure is fail-closed and carries a machine-readable ``code``.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import struct
import sys
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Mapping

from contentops.receipt_io import atomic_write_json

_SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"


def _run() -> Callable[..., Any]:
    """Repository subprocess layer (never bare ``subprocess``)."""
    if str(_SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS_DIR))
    from process_utils import hidden_run  # noqa: E402  (scripts/ import pattern)

    return hidden_run


__all__ = [
    "V2AudioError",
    "VOICE_FOUNDER_CLONE",
    "DEFAULT_MODEL",
    "DEFAULT_PAUSE_S",
    "TIGHT_PAUSE_S",
    "MAX_TIGHT_PAUSE_S",
    "USAGE_SCHEMA",
    "USAGE_REL",
    "RECONCILIATION_REL",
    "resolve_dna_voice",
    "trim_wav_edge_silence",
    "build_line_narration",
    "transcribe_words_authorized",
    "align_lines_to_words",
]

VOICE_FOUNDER_CLONE = "founder_primary_v1"
DEFAULT_MODEL = "speech-2.8-hd"
DEFAULT_PAUSE_S = 0.28
#: Tight inter-line pause (T3 / #599): removes dead air between narration lines.
TIGHT_PAUSE_S = 0.16
#: Upper bound for a "tight" pause; anything longer is not a rhythm tightening.
MAX_TIGHT_PAUSE_S = 0.20
USAGE_SCHEMA = "contentops.asr-usage/v1"
USAGE_REL = Path("receipts") / "asr-usage.json"
RECONCILIATION_REL = Path("receipts") / "asr-reconciliation.json"

#: Characters that can be matched between narration text and ASR tokens.
def _normalize_chars(text: Any) -> str:
    return "".join(ch.lower() for ch in str(text or "") if ch.isalnum())


#: How far ahead in the word stream a line may re-sync after an ASR typo.
_RESYNC_WINDOW = 8
#: Minimum share of a line's effective characters that must match its words.
_MIN_MATCH_RATIO = 0.5


class V2AudioError(RuntimeError):
    """Fail-closed audio pipeline error carrying a machine-readable code."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


# ---------------------------------------------------------------------------
# align_lines_to_words (pure)
# ---------------------------------------------------------------------------

def align_lines_to_words(
    lines: List[Dict[str, Any]],
    words: List[Dict[str, Any]],
    *,
    total_duration_s: float,
) -> List[Dict[str, float]]:
    """Map narration lines onto monotonic ASR word timestamps (pure).

    Each line's normalized characters (whitespace/punctuation dropped, ASCII
    lowercased) are matched in order against the flattened normalized word
    stream. A line's raw span is ``(first matched word.start, last matched
    word.end)``; adjacent line boundaries are the midpoint between the previous
    line's last word end and the next line's first word start. The first line
    starts at ``0.0`` and the last line ends at ``total_duration_s``.

    Raises:
        V2AudioError: ``V2_ASR_LINE_ALIGN_FAILED`` when word timestamps are not
            monotonic, a line matches fewer than 50% of its characters, or the
            derived boundaries are not strictly increasing.
    """
    line_list = list(lines or [])
    if not line_list:
        raise V2AudioError("V2_ASR_LINE_ALIGN_FAILED", "no script lines to align")
    try:
        total = round(float(total_duration_s), 3)
    except (TypeError, ValueError):
        raise V2AudioError(
            "V2_ASR_LINE_ALIGN_FAILED", "total_duration_s must be a number"
        ) from None
    if not total > 0:
        raise V2AudioError(
            "V2_ASR_LINE_ALIGN_FAILED", "total_duration_s must be positive"
        )

    clean_words: List[Dict[str, Any]] = []
    previous_end = 0.0
    for item in words or []:
        if not isinstance(item, dict):
            continue
        text = item.get("text") if item.get("text") is not None else item.get("word")
        try:
            start = float(item.get("start"))
            end = float(item.get("end"))
        except (TypeError, ValueError):
            continue
        if start < 0 or end < start:
            raise V2AudioError(
                "V2_ASR_LINE_ALIGN_FAILED",
                f"word timestamp span is invalid: start={start} end={end}",
            )
        if start < previous_end - 1e-6:
            raise V2AudioError(
                "V2_ASR_LINE_ALIGN_FAILED",
                f"word timestamps are not monotonic: start={start} "
                f"before previous end={previous_end}",
            )
        previous_end = end
        clean_words.append({"start": start, "end": end, "text": str(text or "")})

    stream_chars: List[tuple] = []
    for word_index, word in enumerate(clean_words):
        for ch in _normalize_chars(word["text"]):
            stream_chars.append((ch, word_index))

    pointer = 0
    raw_spans: List[tuple] = []
    for line_number, line in enumerate(line_list, start=1):
        narration = line.get("narration") if isinstance(line, dict) else line
        chars = _normalize_chars(narration)
        if not chars:
            raise V2AudioError(
                "V2_ASR_LINE_ALIGN_FAILED",
                f"line {line_number} has no matchable characters",
            )
        matched = 0
        first_index: Optional[int] = None
        last_index: Optional[int] = None
        for ch in chars:
            found = -1
            for offset in range(0, _RESYNC_WINDOW + 1):
                probe = pointer + offset
                if probe < len(stream_chars) and stream_chars[probe][0] == ch:
                    found = probe
                    break
            if found >= 0:
                word_index = stream_chars[found][1]
                if first_index is None:
                    first_index = word_index
                last_index = word_index
                matched += 1
                pointer = found + 1
        ratio = matched / len(chars)
        if first_index is None or last_index is None or ratio < _MIN_MATCH_RATIO:
            raise V2AudioError(
                "V2_ASR_LINE_ALIGN_FAILED",
                f"line {line_number} matched {matched}/{len(chars)} characters "
                f"(<{int(_MIN_MATCH_RATIO * 100)}%)",
            )
        raw_spans.append(
            (clean_words[first_index]["start"], clean_words[last_index]["end"])
        )

    boundaries: List[float] = [0.0]
    for index in range(len(raw_spans) - 1):
        prev_end = raw_spans[index][1]
        next_start = raw_spans[index + 1][0]
        if next_start < prev_end - 1e-6:
            raise V2AudioError(
                "V2_ASR_LINE_ALIGN_FAILED",
                f"line boundaries are not monotonic: next line starts at "
                f"{next_start} before previous word end {prev_end}",
            )
        boundaries.append(round((prev_end + next_start) / 2.0, 3))
    boundaries.append(total)

    timings: List[Dict[str, float]] = []
    for index in range(len(raw_spans)):
        start = round(boundaries[index], 3)
        end = round(boundaries[index + 1], 3)
        if not end > start:
            raise V2AudioError(
                "V2_ASR_LINE_ALIGN_FAILED",
                f"line {index + 1} boundary is not strictly increasing "
                f"(start={start} end={end})",
            )
        timings.append({
            "start_s": start,
            "end_s": end,
            "duration_s": round(end - start, 3),
        })
    return timings


# ---------------------------------------------------------------------------
# resolve_dna_voice (pure)
# ---------------------------------------------------------------------------

def resolve_dna_voice(account_dna: Mapping[str, Any]) -> tuple:
    """Return ``(voice, model)`` declared by the account DNA ``audio.voice``.

    ``voice_alias`` defaults to the founder clone; ``provider_hint`` like
    ``minimax_m_plan/speech-2.8-hd`` yields its model segment. Missing DNA
    falls back to the same defaults instead of inventing a voice.
    """
    dna = account_dna if isinstance(account_dna, Mapping) else {}
    audio = dna.get("audio") if isinstance(dna.get("audio"), Mapping) else {}
    voice_cfg = audio.get("voice") if isinstance(audio.get("voice"), Mapping) else {}
    voice = str(voice_cfg.get("voice_alias") or "").strip() or VOICE_FOUNDER_CLONE
    hint = str(voice_cfg.get("provider_hint") or "").strip()
    model = hint.rsplit("/", 1)[-1].strip() if hint else ""
    return voice, (model or DEFAULT_MODEL)


# ---------------------------------------------------------------------------
# build_line_narration (seam #1)
# ---------------------------------------------------------------------------

BASE_URL_ENV_VAR = "CONTENTOPS_MINIMAX_BASE_URL"
_UNAVAILABLE_CLONE_STATES = frozenset(
    {"inactive", "expired", "deleted", "disabled", "failed"})
_DURATION_TOLERANCE_S = 0.05


def _resolve_base_url() -> str:
    """Ask the official CLI for its base URL (same idea as the ops script).

    Never imports ``scripts/``; the env override exists so the billing gate can
    be pointed at a local stub instead of the provider.
    """
    override = os.environ.get(BASE_URL_ENV_VAR, "").strip()
    if override:
        return override
    from contentops.media.transport import resolve_cli

    cli = resolve_cli()
    if not cli:
        return ""
    prefix = list(cli) if isinstance(cli, (list, tuple)) else [cli]
    result = _run()(prefix + ["config", "show", "--output", "json"], timeout=60)
    if result.returncode != 0:
        return ""
    try:
        return str(json.loads(result.stdout or "{}").get("base_url") or "")
    except (json.JSONDecodeError, AttributeError):
        return ""


class _ProductionNarrationProvider:
    """Production provider bundle: M Plan speech + read-only clone inventory."""

    def __init__(self, speech: Any, *, resolved: Any, base_url: str) -> None:
        self._speech = speech
        self._resolved = resolved
        self._base_url = base_url

    def synthesize_speech(self, request: Any) -> Any:
        return self._speech.synthesize_speech(request)

    def list_cloned_voices(self) -> List[Dict[str, Any]]:
        from contentops.media.minimax_voice_clone import MiniMaxVoiceCloneProvider

        provider = MiniMaxVoiceCloneProvider(
            credential=self._resolved, base_url=self._base_url)
        return provider.list_cloned_voices()


def _build_default_provider(work_dir: Path, model: str) -> Any:
    """Build the real subscription provider. Only called when no fake is injected."""
    from contentops.media.billing_guard import BillingGuard
    from contentops.media.credentials import resolve_credential
    from contentops.media.minimax_speech import MiniMaxMPlanProvider, resolve_cli

    resolved = resolve_credential()
    base_url = _resolve_base_url()
    guard = BillingGuard(base_url=base_url, credential=resolved.key)
    speech = MiniMaxMPlanProvider(
        guard=guard,
        work_dir=Path(work_dir),
        cli=resolve_cli(),
        model=model,
        transport_credential=resolved,
    )
    return _ProductionNarrationProvider(speech, resolved=resolved, base_url=base_url)


def _require_clone_created_at(entry: Mapping[str, Any], voice: str) -> None:
    """Reject an inventory entry whose creation time cannot be read (voice-clone rule).

    Absorbed from the retired M5 narration stage: a clone without a readable ``created_time``
    is refused because it may be expired; numeric epoch seconds/milliseconds
    and ISO-8601 strings are accepted.
    """
    from datetime import datetime, timezone

    created = entry.get("created_time")
    try:
        numeric = float(created)
        if numeric > 10_000_000_000:
            numeric /= 1000
        datetime.fromtimestamp(numeric, tz=timezone.utc)
        return
    except (TypeError, ValueError, OSError, OverflowError):
        pass
    try:
        datetime.fromisoformat(str(created).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise V2AudioError(
            "V2_VOICE_UNAVAILABLE",
            f"{voice} clone inventory has no readable creation time; "
            "refusing a potentially expired voice; no synthesis was attempted",
        ) from None


def _require_clone_available(entries: Any, voice: str) -> Dict[str, Any]:
    for item in entries or []:
        if not isinstance(item, Mapping):
            continue
        ident = str(item.get("voice_id") or item.get("id") or "")
        if ident != voice:
            continue
        state = str(item.get("status") or item.get("state") or "").casefold()
        if state in _UNAVAILABLE_CLONE_STATES:
            raise V2AudioError(
                "V2_VOICE_UNAVAILABLE",
                f"{voice} inventory status is {state}; no synthesis was attempted",
            )
        _require_clone_created_at(item, voice)
        return dict(item)
    raise V2AudioError(
        "V2_VOICE_UNAVAILABLE",
        f"{voice} is absent from the current MiniMax clone inventory; "
        "no synthesis was attempted",
    )


def _probe_duration(path: Path) -> float:
    from contentops.media.transport import ffprobe_json

    data = ffprobe_json(Path(path))
    duration = float((data.get("format") or {}).get("duration") or 0.0)
    if not duration > 0:
        raise V2AudioError(
            "V2_NARRATION_DURATION_UNKNOWN", f"{Path(path).name} has no duration")
    return round(duration, 3)


def _audio_sample_rate(path: Path) -> int:
    from contentops.media.transport import ffprobe_json

    data = ffprobe_json(Path(path))
    for stream in data.get("streams") or []:
        if stream.get("codec_type") == "audio":
            try:
                return int(stream.get("sample_rate") or 0)
            except (TypeError, ValueError):
                return 0
    return 0


def _concat_with_pauses(
    wavs: List[Path], out_path: Path, *, pause_s: float
) -> Path:
    """Join line WAVs with a fixed silence between them (ffmpeg concat demuxer)."""
    wavs = [Path(w) for w in wavs]
    out_path = Path(out_path)
    if not wavs:
        raise V2AudioError("V2_NARRATION_EMPTY", "no line audio to concatenate")
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    work = out_path.parent
    work.mkdir(parents=True, exist_ok=True)
    run = _run()
    parts: List[str] = []
    silence: Optional[Path] = None
    if len(wavs) > 1 and float(pause_s) > 0:
        sample_rate = _audio_sample_rate(wavs[0]) or 32000
        silence = work / "silence.wav"
        proc = run([
            ffmpeg, "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", f"anullsrc=r={sample_rate}:cl=mono",
            "-t", str(float(pause_s)), "-c:a", "pcm_s16le", str(silence),
        ], timeout=120)
        if proc.returncode != 0 or not silence.is_file():
            raise V2AudioError(
                "V2_NARRATION_CONCAT_FAILED",
                f"cannot generate silence: {(proc.stderr or '')[-300:]}",
            )
    for index, wav in enumerate(wavs):
        if index and silence is not None:
            parts.append(f"file '{silence.as_posix()}'")
        parts.append(f"file '{wav.as_posix()}'")
    listing = work / "concat.txt"
    listing.write_text("\n".join(parts) + "\n", encoding="utf-8")
    proc = run([
        ffmpeg, "-y", "-v", "error", "-nostdin", "-f", "concat", "-safe", "0",
        "-i", str(listing), "-c:a", "pcm_s16le", str(out_path),
    ], timeout=300)
    if proc.returncode != 0 or not out_path.is_file():
        raise V2AudioError(
            "V2_NARRATION_CONCAT_FAILED",
            f"concat failed: {(proc.stderr or '')[-300:]}",
        )
    return out_path


# ---------------------------------------------------------------------------
# trim_wav_edge_silence (T3 / #599 — audio rhythm)
# ---------------------------------------------------------------------------

def _silence_trim_number(value: Any, label: str) -> float:
    """Validate a finite non-bool numeric option for silence trimming."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise V2AudioError(
            "V2_SILENCE_TRIM_INVALID",
            f"{label} must be a finite number, got {value!r}",
        )
    number = float(value)
    if not math.isfinite(number):
        raise V2AudioError(
            "V2_SILENCE_TRIM_INVALID",
            f"{label} must be finite, got {value!r}",
        )
    return number


def _silence_trim_stats(
    *,
    trimmed: bool,
    before: float,
    after: float,
    leading: float,
    trailing: float,
    total_trimmed: float,
) -> Dict[str, Any]:
    return {
        "trimmed": bool(trimmed),
        "before_duration_s": round(before, 3),
        "after_duration_s": round(after, 3),
        "trimmed_leading_s": round(leading, 3),
        "trimmed_trailing_s": round(trailing, 3),
        "trimmed_total_s": round(total_trimmed, 3),
    }


def trim_wav_edge_silence(
    src: Path,
    dst: Path,
    *,
    threshold_db: float = -42.0,
    keep_pad_s: float = 0.03,
) -> Dict[str, Any]:
    """Strip leading/trailing dead air from a PCM16 WAV into ``dst``.

    Pure stdlib (``wave`` + ``struct`` + ``math``): ``src`` is only ever read
    and is never mutated. Any frame whose peak absolute sample reaches the
    linear threshold (``-42 dBFS`` by default) counts as active; frames before
    the first and after the last active frame are trimmed, keeping
    ``keep_pad_s`` of pad on both sides so speech onsets/tails stay intact.

    Returns exact stats: ``trimmed``, ``before_duration_s``,
    ``after_duration_s``, ``trimmed_leading_s``, ``trimmed_trailing_s`` and
    ``trimmed_total_s``. A file that cannot be read as a PCM16 WAV (wrong
    sample width, ``wave.Error``, zero frames) or that is entirely silent is
    copied to ``dst`` unchanged with ``trimmed=False``.

    Raises:
        V2AudioError: ``V2_SILENCE_TRIM_INVALID`` for a non-finite/out-of-range
            threshold or pad, or a missing ``src``.
    """
    src = Path(src)
    dst = Path(dst)
    threshold = _silence_trim_number(threshold_db, "threshold_db")
    if not threshold < 0.0:
        raise V2AudioError(
            "V2_SILENCE_TRIM_INVALID",
            f"threshold_db must be < 0.0 dB, got {threshold_db!r}",
        )
    pad = _silence_trim_number(keep_pad_s, "keep_pad_s")
    if pad < 0.0:
        raise V2AudioError(
            "V2_SILENCE_TRIM_INVALID",
            f"keep_pad_s must be >= 0.0, got {keep_pad_s!r}",
        )
    if not src.is_file():
        raise V2AudioError(
            "V2_SILENCE_TRIM_INVALID", f"source WAV is missing: {src}")

    def _passthrough() -> None:
        """Copy ``src`` to ``dst`` untouched (never mutating ``src``)."""
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.resolve() != dst.resolve():
            shutil.copyfile(src, dst)

    empty_stats = _silence_trim_stats(
        trimmed=False, before=0.0, after=0.0, leading=0.0, trailing=0.0,
        total_trimmed=0.0)

    try:
        magic = src.read_bytes()[:4]
    except OSError:
        magic = b""
    try:
        with wave.open(str(src), "rb") as handle:
            channels = handle.getnchannels()
            sampwidth = handle.getsampwidth()
            rate = handle.getframerate()
            total_frames = handle.getnframes()
            raw = handle.readframes(total_frames) if total_frames > 0 else b""
    except (wave.Error, EOFError, OSError, struct.error) as exc:
        if magic == b"RIFF":
            raise V2AudioError(
                "V2_SILENCE_TRIM_CORRUPT",
                f"corrupt WAV cannot be trimmed ({exc}): {src.name}",
            ) from None
        _passthrough()
        return dict(empty_stats)

    if sampwidth != 2 or channels <= 0 or rate <= 0 or total_frames <= 0:
        if magic == b"RIFF" and total_frames <= 0:
            raise V2AudioError(
                "V2_SILENCE_TRIM_CORRUPT",
                f"WAV has zero audio frames: {src.name}",
            )
        _passthrough()
        return dict(empty_stats)

    frame_bytes = channels * 2
    usable_frames = min(int(total_frames), len(raw) // frame_bytes)
    if usable_frames <= 0:
        _passthrough()
        return dict(empty_stats)
    raw = bytes(raw[:usable_frames * frame_bytes])

    thresh = int(round(32767.0 * (10.0 ** (threshold / 20.0))))
    frame_format = "<%dh" % channels
    first_active = -1
    last_active = -1
    for frame_index, frame in enumerate(struct.iter_unpack(frame_format, raw)):
        peak = 0
        for value in frame:
            if value < 0:
                value = -value
            if value > peak:
                peak = value
        if peak >= thresh:
            if first_active < 0:
                first_active = frame_index
            last_active = frame_index

    before = usable_frames / float(rate)
    if first_active < 0:
        # Entirely silent: nothing is active, so the file is kept unchanged.
        _passthrough()
        return _silence_trim_stats(
            trimmed=False, before=before, after=before, leading=0.0,
            trailing=0.0, total_trimmed=0.0)

    pad_frames = int(round(pad * rate))
    start_frame = max(0, first_active - pad_frames)
    end_frame = min(usable_frames, last_active + 1 + pad_frames)
    kept_frames = end_frame - start_frame
    sliced = raw[start_frame * frame_bytes:end_frame * frame_bytes]

    dst.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dst), "wb") as out_handle:
        out_handle.setnchannels(channels)
        out_handle.setsampwidth(2)
        out_handle.setframerate(rate)
        out_handle.writeframes(sliced)

    return _silence_trim_stats(
        trimmed=bool(start_frame > 0 or end_frame < usable_frames),
        before=before,
        after=kept_frames / float(rate),
        leading=start_frame / float(rate),
        trailing=(usable_frames - end_frame) / float(rate),
        total_trimmed=(usable_frames - kept_frames) / float(rate),
    )


def build_line_narration(
    script_lines: List[Dict[str, Any]],
    *,
    voice: str,
    model: str = DEFAULT_MODEL,
    work_dir: Any,
    pause_s: float = DEFAULT_PAUSE_S,
    provider_factory: Optional[Callable[[], Any]] = None,
    probe_duration_fn: Optional[Callable[[Path], float]] = None,
    concat_fn: Optional[Callable[..., Any]] = None,
    allow_temporary_voice: bool = False,
    tight_silence: bool = False,
    target_pause_s: float = TIGHT_PAUSE_S,
    silence_threshold_db: float = -42.0,
    keep_pad_s: float = 0.03,
) -> Dict[str, Any]:
    """Synthesize each narration line separately and join them with pauses.

    Order is fail-closed and part of the contract:

    1. validate the voice policy (founder clone vs explicit temporary voice);
    2. verify the founder clone is listed and active **once**, before any line;
    3. per line: ``provider.synthesize_speech(SpeechRequest(...))`` (the provider
       checks its cache before its billing gate);
    4. probe each line's real duration, build exact monotonic ``line_timings``;
    5. concatenate with ``pause_s`` silence and verify the measured total agrees
       with the last ``end_s`` within 0.05 s.

    ``tight_silence=True`` (T3 / #599) trims each line's leading/trailing dead
    air into a **separate** ``work_dir/trimmed/`` copy (the provider's WAV is
    never mutated) and uses ``target_pause_s`` (<= ``MAX_TIGHT_PAUSE_S``) as
    the inter-line gap; the returned ``silence_trim`` block records the exact
    before/after/trimmed totals. The default ``tight_silence=False`` keeps the
    original ``pause_s`` behaviour bit-for-bit.

    Returns the narration path, measured total, ``line_timings``, voice/model,
    ``source="minimax-mplan-per-line"``, ``temporary_voice`` and
    ``silence_trim``.
    """
    from contentops.media.contract import SpeechRequest

    lines = list(script_lines or [])
    if not lines:
        raise V2AudioError("V2_NARRATION_EMPTY", "no script lines to narrate")
    voice = str(voice or "").strip()
    if not voice:
        raise V2AudioError(
            "V2_VOICE_REQUIRED", "an explicit narration voice is required")
    model = str(model or "").strip() or DEFAULT_MODEL
    temporary_voice = voice != VOICE_FOUNDER_CLONE
    if voice == VOICE_FOUNDER_CLONE and allow_temporary_voice:
        raise V2AudioError(
            "V2_VOICE_FLAG_INVALID",
            "founder_primary_v1 is the production clone and cannot be labelled "
            "as a temporary system voice",
        )
    if temporary_voice and not allow_temporary_voice:
        raise V2AudioError(
            "V2_TEMPORARY_VOICE_REQUIRED",
            f"voice {voice!r} is not the founder clone; set "
            "allow_temporary_voice=True to use a temporary system voice",
        )

    texts: List[str] = []
    for index, line in enumerate(lines, start=1):
        text = str((line or {}).get("narration") or "").strip()
        if not text:
            raise V2AudioError(
                "V2_NARRATION_LINE_EMPTY",
                f"script line {index} has no narration text",
            )
        texts.append(text)

    # Tight-silence options are validated BEFORE any provider/TTS call so a bad
    # pause can never bill a synthesis.
    effective_pause_s = float(pause_s)
    trim_enabled = bool(tight_silence)
    trim_threshold_db = -42.0
    trim_keep_pad_s = 0.03
    if trim_enabled:
        pause_target = _silence_trim_number(target_pause_s, "target_pause_s")
        if pause_target < 0.0 or pause_target > MAX_TIGHT_PAUSE_S:
            raise V2AudioError(
                "V2_SILENCE_TRIM_INVALID",
                f"target_pause_s={target_pause_s!r} must lie within "
                f"0.0..{MAX_TIGHT_PAUSE_S}s when tight_silence is enabled",
            )
        trim_threshold_db = _silence_trim_number(
            silence_threshold_db, "silence_threshold_db")
        if not trim_threshold_db < 0.0:
            raise V2AudioError(
                "V2_SILENCE_TRIM_INVALID",
                f"silence_threshold_db must be < 0.0 dB, got "
                f"{silence_threshold_db!r}",
            )
        trim_keep_pad_s = _silence_trim_number(keep_pad_s, "keep_pad_s")
        if trim_keep_pad_s < 0.0:
            raise V2AudioError(
                "V2_SILENCE_TRIM_INVALID",
                f"keep_pad_s must be >= 0.0, got {keep_pad_s!r}",
            )
        effective_pause_s = pause_target

    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    provider = (
        provider_factory()
        if provider_factory is not None
        else _build_default_provider(work_dir, model)
    )

    if voice == VOICE_FOUNDER_CLONE:
        lister = getattr(provider, "list_cloned_voices", None)
        if not callable(lister):
            raise V2AudioError(
                "V2_VOICE_UNAVAILABLE",
                "the founder clone inventory cannot be verified with this "
                "provider; no synthesis was attempted",
            )
        try:
            entries = lister()
        except V2AudioError:
            raise
        except Exception as exc:  # noqa: BLE001 - fail closed, never leak details
            raise V2AudioError(
                "V2_VOICE_UNAVAILABLE",
                f"{voice} clone inventory could not be verified "
                f"({type(exc).__name__}); no synthesis was attempted",
            ) from exc
        _require_clone_available(entries, voice)

    probe = probe_duration_fn or _probe_duration
    wavs: List[Path] = []
    durations: List[float] = []
    line_meta: List[Dict[str, Any]] = []
    generated_verdicts: List[str] = []
    trim_before_total = 0.0
    trim_after_total = 0.0
    trim_removed_total = 0.0
    trim_lines_trimmed = 0
    for index, (line, text) in enumerate(zip(lines, texts), start=1):
        spoken = (line or {}).get("spoken_text") or None
        request = SpeechRequest(
            display_text=text,
            spoken_text=spoken,
            voice=voice,
            model=model,
        )
        try:
            outcome = provider.synthesize_speech(request)
        except V2AudioError:
            raise
        except Exception as exc:  # noqa: BLE001 - fail closed with a coded error
            raise V2AudioError(
                "V2_TTS_FAILED",
                f"line {index} synthesis failed ({type(exc).__name__}): "
                f"{str(exc)[:320]}",
            ) from None
        asset = getattr(outcome, "asset", None)
        normalized = str(getattr(asset, "normalized_path", "") or "")
        if not normalized:
            raise V2AudioError(
                "V2_TTS_FAILED", f"line {index} has no normalized WAV")
        audio_path = Path(normalized)
        if not audio_path.is_file():
            raise V2AudioError(
                "V2_TTS_FAILED",
                f"line {index} audio is missing: {audio_path}",
            )
        source_path = audio_path
        trimmed_path: Optional[Path] = None
        trimmed_sha: Optional[str] = None
        before_dur: Optional[float] = None
        if trim_enabled:
            # Trim into a separate work copy; the provider's WAV stays intact.
            trim_path = work_dir / "trimmed" / f"line-{index:03d}.wav"
            trim_stats = trim_wav_edge_silence(
                source_path, trim_path,
                threshold_db=trim_threshold_db, keep_pad_s=trim_keep_pad_s)
            trim_before_total += float(trim_stats["before_duration_s"])
            trim_after_total += float(trim_stats["after_duration_s"])
            trim_removed_total += float(trim_stats["trimmed_total_s"])
            if trim_stats["trimmed"]:
                trim_lines_trimmed += 1
                audio_path = trim_path
                trimmed_path = trim_path
                trimmed_sha = hashlib.sha256(trim_path.read_bytes()).hexdigest()
                before_dur = float(trim_stats["before_duration_s"])
        try:
            duration = float(probe(audio_path))
        except V2AudioError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise V2AudioError(
                "V2_NARRATION_DURATION_UNKNOWN",
                f"line {index} duration could not be measured "
                f"({type(exc).__name__}): {str(exc)[:200]}",
            ) from None
        if not duration > 0:
            raise V2AudioError(
                "V2_NARRATION_DURATION_UNKNOWN",
                f"line {index} has a non-positive duration ({duration})",
            )
        reused = bool(getattr(outcome, "reused", False))
        receipt = getattr(outcome, "receipt", None)
        verdict = str(getattr(receipt, "billing_guard_verdict", "") or "")
        if not reused and verdict:
            generated_verdicts.append(verdict)
        wavs.append(audio_path)
        durations.append(round(duration, 3))
        meta_row: Dict[str, Any] = {
            "line_id": str((line or {}).get("id") or f"l{index}"),
            "audio_path": str(source_path),
            "audio_sha256": getattr(asset, "normalized_sha256", None),
            "duration_s": round(duration, 3),
            "reused": reused,
            "voice": voice,
            "model": model,
        }
        if trimmed_path is not None:
            meta_row["trimmed_audio_path"] = str(trimmed_path)
            meta_row["trimmed_audio_sha256"] = trimmed_sha
            meta_row["before_duration_s"] = before_dur
        line_meta.append(meta_row)

    cursor = 0.0
    timings: List[Dict[str, float]] = []
    for index, duration in enumerate(durations):
        if index:
            cursor = round(cursor + float(effective_pause_s), 3)
        start = round(cursor, 3)
        end = round(start + duration, 3)
        timings.append({
            "start_s": start,
            "end_s": end,
            "duration_s": round(end - start, 3),
        })
        cursor = end
    expected_total = round(cursor, 3)

    out_path = work_dir / "narration.wav"
    concat = concat_fn or _concat_with_pauses
    try:
        concat(wavs, out_path, pause_s=float(effective_pause_s))
    except V2AudioError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise V2AudioError(
            "V2_NARRATION_CONCAT_FAILED",
            f"concat failed ({type(exc).__name__}): {str(exc)[:300]}",
        ) from None
    if not out_path.is_file():
        raise V2AudioError(
            "V2_NARRATION_CONCAT_FAILED",
            f"concatenated narration was not written: {out_path}",
        )
    try:
        measured_total = round(float(probe(out_path)), 3)
    except V2AudioError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise V2AudioError(
            "V2_NARRATION_DURATION_UNKNOWN",
            f"concatenated narration duration could not be measured "
            f"({type(exc).__name__}): {str(exc)[:200]}",
        ) from None
    last_end = timings[-1]["end_s"]
    if abs(measured_total - last_end) > _DURATION_TOLERANCE_S:
        raise V2AudioError(
            "V2_NARRATION_DURATION_MISMATCH",
            f"concatenated narration is {measured_total}s but line timings end "
            f"at {last_end}s (expected {expected_total}s; tolerance "
            f"{_DURATION_TOLERANCE_S}s)",
        )

    reused_count = sum(1 for meta in line_meta if meta["reused"])
    if reused_count == len(wavs):
        billing_verdict = "CACHE_ONLY_NO_NEW_AUTHORIZATION"
    elif generated_verdicts and all(
        verdict == "SAFE_INCLUDED_PLAN" for verdict in generated_verdicts
    ):
        billing_verdict = (
            "MIXED_CACHED_AND_GENERATED" if reused_count else "SAFE_INCLUDED_PLAN"
        )
    else:
        billing_verdict = (
            "MIXED_CACHED_AND_GENERATED"
            if reused_count
            else (generated_verdicts[0] if generated_verdicts else "UNKNOWN")
        )

    if not trim_enabled:
        # Nothing was trimmed: before == after == the measured line audio.
        trim_before_total = float(sum(durations))
        trim_after_total = trim_before_total
        trim_removed_total = 0.0

    return {
        "narration_path": out_path,
        "total_duration_s": measured_total,
        "line_timings": timings,
        "voice": voice,
        "model": model,
        "source": "minimax-mplan-per-line",
        "temporary_voice": temporary_voice,
        "pause_s": float(pause_s),
        "line_count": len(timings),
        "reused_line_count": reused_count,
        "billing_guard_verdict": billing_verdict,
        "silence_trim": {
            "enabled": bool(trim_enabled),
            "target_pause_s": round(float(effective_pause_s), 3),
            "before_duration_s": round(float(trim_before_total), 3),
            "after_duration_s": round(float(trim_after_total), 3),
            "trimmed_s": round(float(trim_removed_total), 3),
            "lines_trimmed": int(trim_lines_trimmed),
        },
        "lines": line_meta,
    }


# ---------------------------------------------------------------------------
# transcribe_words_authorized (seam #2)
# ---------------------------------------------------------------------------

def _write_json_atomic(path: Path, payload: Dict[str, Any]) -> None:
    atomic_write_json(path, payload)


def _load_usage(project: Path) -> Dict[str, Any]:
    path = Path(project) / USAGE_REL
    if not path.is_file():
        return {"schema": USAGE_SCHEMA, "grants": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise V2AudioError(
            "V2_ASR_UNAUTHORIZED",
            f"ASR_USAGE_INVALID: unreadable ASR usage ledger: {exc}; no "
            "credential was read and no transport was called",
        ) from None
    if not isinstance(data, dict):
        raise V2AudioError(
            "V2_ASR_UNAUTHORIZED",
            "ASR_USAGE_INVALID: ASR usage ledger must be an object; no "
            "credential was read and no transport was called",
        )
    grants = data.get("grants")
    if grants is None:
        data["grants"] = {}
    elif not isinstance(grants, dict):
        raise V2AudioError(
            "V2_ASR_UNAUTHORIZED",
            "ASR_USAGE_INVALID: ASR usage ledger grants must be an object; no "
            "credential was read and no transport was called",
        )
    data.setdefault("schema", USAGE_SCHEMA)
    return data


def _pending_reconciliation(path: Path) -> Optional[Dict[str, Any]]:
    path = Path(path)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - unreadable marker still blocks retry
        return {"state": "UNKNOWN", "reconciled": False,
                "detail": "unreadable reconciliation record"}
    if not isinstance(data, dict):
        return {"state": "UNKNOWN", "reconciled": False,
                "detail": "invalid reconciliation record"}
    if data.get("state") == "RECONCILED" or data.get("reconciled") is True:
        return None
    if data.get("state") == "UNKNOWN" or data.get("requires_reconciliation"):
        return data
    return {"state": "UNKNOWN", "reconciled": False,
            "detail": "unrecognised reconciliation state"}


def _norm_words(timestamps: Any) -> List[Dict[str, Any]]:
    """Normalize provider timestamps to ``{start, end, text}`` in seconds."""
    words: List[Dict[str, Any]] = []
    for item in timestamps or []:
        if not isinstance(item, Mapping):
            continue
        text = item.get("text") if item.get("text") is not None else item.get("word")
        try:
            start = float(item.get("start"))
            end = float(item.get("end"))
        except (TypeError, ValueError):
            continue
        if not str(text or "").strip():
            continue
        words.append({"start": start, "end": end, "text": str(text)})
    return words


def _write_reconciliation(
    project: Path,
    *,
    audio_sha256: str,
    processor: Any,
    purpose: Any,
    grant_id: Optional[str],
    estimated_cost_units: float,
    error_kind: str,
    detail: str,
    attempts: int,
) -> Dict[str, Any]:
    from contentops.media import asr_egress_auth as auth

    record = auth.reconciliation_record(
        audio_sha256=audio_sha256,
        processor=processor,
        purpose=purpose,
        grant_id=grant_id,
        estimated_cost_units=estimated_cost_units,
        error_kind=error_kind,
        detail=detail,
        attempts=attempts,
    )
    _write_json_atomic(Path(project) / RECONCILIATION_REL, record)
    return record


def transcribe_words_authorized(
    project: Any,
    audio_path: Any,
    *,
    credential_loader: Optional[Callable[[], str]] = None,
    transport_opener: Optional[Callable[..., Any]] = None,
    now: Optional[Any] = None,
    allow_live_transport: bool = False,
    transcriber: Optional[Callable[..., Any]] = None,
) -> List[Dict[str, Any]]:
    """Run one human-policy-authorized word-level ASR and return word timings.

    Order is fail-closed: the usage ledger is loaded, an unreconciled UNKNOWN
    outcome blocks blind retry, the signed project policy is verified and a
    per-audio grant is derived (binding audio sha256/size and the script sha256
    when the policy binds one) **before** any credential loader or transport
    opener runs. Usage is reserved atomically in ``before_transport``. An
    indeterminate transport outcome writes ``receipts/asr-reconciliation.json``
    so a blind retry is impossible until a named human reconciles it.

    When ``allow_live_transport=True`` and either seam is omitted, the default
    ``asr_minimax.env_credential_loader`` and ``asr_minimax.default_opener``
    are resolved **after** the signed policy and grant succeed (the same
    parameters production passes); the offline default stays
    ``allow_live_transport=False``.

    Returns the normalized ``[{start, end, text}]`` word list (seconds).
    Raises :class:`V2AudioError` with ``code="V2_ASR_UNAUTHORIZED"`` for any
    missing/invalid policy or grant failure, ``V2_ASR_RECONCILIATION_REQUIRED``
    when an UNKNOWN outcome is pending, ``V2_ASR_TRANSPORT_FAILED`` for a
    determinate provider refusal and ``V2_ASR_TRANSPORT_UNKNOWN`` after writing
    the reconciliation record.
    """
    from contentops.media import asr_egress_auth as auth
    from contentops.media import asr_minimax
    from contentops.media import asr_policy as asr_policy_mod

    project = Path(project)
    audio = Path(audio_path)
    if not audio.is_absolute() and not audio.exists():
        candidate = project / audio
        if candidate.exists():
            audio = candidate
    if not audio.is_file():
        raise V2AudioError(
            "V2_ASR_AUDIO_MISSING", f"no narration audio to transcribe: {audio}")
    try:
        audio_sha, audio_bytes = auth.file_digest(audio)
    except Exception as exc:  # noqa: BLE001
        raise V2AudioError(
            "V2_ASR_AUDIO_MISSING",
            f"narration audio is unreadable ({type(exc).__name__}): {audio}",
        ) from None

    usage = _load_usage(project)
    pending = _pending_reconciliation(project / RECONCILIATION_REL)
    if pending is not None:
        raise V2AudioError(
            "V2_ASR_RECONCILIATION_REQUIRED",
            "UNKNOWN_RECONCILIATION_REQUIRED: a previous online ASR attempt "
            "outcome is unknown; blind retry and acceptance are blocked until "
            "a named human reconciles receipts/asr-reconciliation.json",
        )

    try:
        policy = asr_policy_mod.load_and_verify_policy(project, now=now)
    except asr_policy_mod.AsrPolicyError as exc:
        raise V2AudioError(
            "V2_ASR_UNAUTHORIZED",
            f"{exc.code}: {exc.detail}; no credential was read and no "
            "transport was called",
        ) from None

    script_sha: Optional[str] = None
    if policy.get("script_sha256"):
        script_file = project / "script" / "script.json"
        if script_file.is_file():
            script_sha = hashlib.sha256(script_file.read_bytes()).hexdigest()
    try:
        grant = asr_policy_mod.derive_grant(
            policy, audio_sha, audio_bytes, now=now, script_sha256=script_sha)
    except asr_policy_mod.AsrPolicyError as exc:
        raise V2AudioError(
            "V2_ASR_UNAUTHORIZED",
            f"{exc.code}: {exc.detail}; no credential was read and no "
            "transport was called",
        ) from None

    grant_key = auth.grant_id_for(grant)
    stored = usage["grants"].get(grant_key) if grant_key else None
    if stored is not None and not isinstance(stored, dict):
        raise V2AudioError(
            "V2_ASR_UNAUTHORIZED",
            "ASR_USAGE_INVALID: usage entry must be an object; no credential "
            "was read and no transport was called",
        )
    recorded_requests = int((stored or {}).get("requests_used", 0) or 0)
    recorded_cost = float((stored or {}).get("cost_units_used", 0.0) or 0.0)
    usage_state: Dict[str, Any] = {"entry": stored}

    def _reserve_usage(summary: Dict[str, Any]) -> None:
        grants = usage["grants"]
        grant_id = str(summary.get("grant_id") or "")
        if not grant_id:
            raise V2AudioError(
                "V2_ASR_UNAUTHORIZED", "authorization summary has no grant_id")
        current = grants.get(grant_id)
        if not isinstance(current, dict):
            current = {}
        current.update({
            "grant_id": grant_id,
            "audio_sha256": summary.get("audio_sha256"),
            "processor": summary.get("processor"),
            "purpose": summary.get("purpose"),
            "expires_at": summary.get("expires_at"),
            "requests_used": int(current.get("requests_used", 0) or 0) + 1,
            "cost_units_used": float(current.get("cost_units_used", 0.0) or 0.0)
            + float(summary.get("estimated_cost_units", 0.0) or 0.0),
            "attempts": int(current.get("attempts", 0) or 0) + 1,
            "last_outcome": "TRANSPORT_ATTEMPT",
        })
        grants[grant_id] = current
        usage_state["entry"] = current
        _write_json_atomic(project / USAGE_REL, usage)

    effective_loader = credential_loader
    effective_opener = transport_opener
    if allow_live_transport:
        # Defaults are resolved only here, after the signed policy and grant
        # succeeded; taking the function reference reads no credential.
        effective_loader = effective_loader or asr_minimax.env_credential_loader
        effective_opener = effective_opener or asr_minimax.default_opener

    fn = transcriber or asr_minimax.transcribe_authorized
    try:
        authorized = fn(
            audio,
            opt_in=True,
            grant=grant,
            processor=asr_minimax.PROCESSOR,
            purpose=asr_minimax.PURPOSE,
            credential_loader=effective_loader,
            opener=effective_opener,
            now=now,
            timestamp_level="word",
            response_format="verbose_json",
            allow_live_transport=allow_live_transport,
            requests_used=0,
            recorded_requests_used=recorded_requests,
            estimated_cost_units=0.0,
            recorded_cost_units_used=recorded_cost,
            before_transport=_reserve_usage,
        )
    except auth.EgressAuthorizationError as exc:
        raise V2AudioError(
            "V2_ASR_UNAUTHORIZED",
            f"{exc.kind}: {exc.detail}; no credential was read and no "
            "transport was called",
        ) from None
    except Exception as exc:  # noqa: BLE001 - classify transport outcomes
        kind = str(getattr(exc, "kind", "") or type(exc).__name__)
        detail = f"{kind}: {getattr(exc, 'detail', '') or exc}"
        summary = getattr(exc, "authorization", None)
        if not isinstance(summary, dict):
            summary = {
                "grant_id": grant_key,
                "processor": asr_minimax.PROCESSOR,
                "purpose": asr_minimax.PURPOSE,
                "audio_sha256": audio_sha,
            }
        if (isinstance(exc, asr_minimax.AsrTransportError)
                and not auth.is_unknown_outcome(exc)):
            raise V2AudioError("V2_ASR_TRANSPORT_FAILED", detail) from None
        attempts = int(getattr(exc, "attempts", 1) or 1)
        _write_reconciliation(
            project,
            audio_sha256=str(summary.get("audio_sha256") or audio_sha),
            processor=summary.get("processor") or asr_minimax.PROCESSOR,
            purpose=summary.get("purpose") or asr_minimax.PURPOSE,
            grant_id=summary.get("grant_id") or grant_key,
            estimated_cost_units=float(
                summary.get("estimated_cost_units", 0.0) or 0.0),
            error_kind=kind,
            detail=detail,
            attempts=attempts,
        )
        raise V2AudioError(
            "V2_ASR_TRANSPORT_UNKNOWN",
            "UNKNOWN_RECONCILIATION_REQUIRED: online ASR transport outcome is "
            f"unknown ({detail}); blind retry and acceptance are blocked until "
            "a named human reconciles receipts/asr-reconciliation.json",
        ) from None

    transcription = getattr(authorized, "transcription", None)
    timestamps = getattr(transcription, "timestamps", None) or ()
    words = _norm_words(timestamps)
    if not words:
        raise V2AudioError(
            "V2_ASR_EMPTY",
            "authorized transcription returned no word-level timestamps",
        )
    entry = usage_state.get("entry")
    if isinstance(entry, dict):
        entry["last_outcome"] = "SUCCEEDED"
        _write_json_atomic(project / USAGE_REL, usage)
    return words
