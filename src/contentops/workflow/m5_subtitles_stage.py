"""M5 subtitle generation stage (Issue #140 slice)."""

from __future__ import annotations

import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Callable, Dict


def _verify_uncovered_pcm_silence(project: Path, narration: Dict[str, Any],
                                  intervals: list[tuple[int, int]], total_ms: int) -> Dict[str, Any] | None:
    """A deliberate silent reading hold is not missing speech captions.

    This is an exception only for current, project-local uncompressed PCM16
    audio. Verify every gap interior on every channel; ≤1ms at measured cue
    boundaries is timestamp-rounding uncertainty, not a configurable silence
    threshold. Unknown, stale, linked or nonzero gap audio stays blocked.
    """
    import hashlib
    import wave
    from contentops.easel.path_safety import is_linklike, linked_component
    expected = narration.get("sha256")
    if (not isinstance(expected, str) or len(expected) != 64
            or narration.get("audio") != "assets/voice/narration.wav"
            or is_linklike(project)):
        return None
    root = project.resolve()
    wav = root / "assets/voice/narration.wav"
    if linked_component(root, wav) is not None or not wav.is_file():
        return None
    def digest():
        with wav.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    gaps = []
    cursor = 0
    for first, last in intervals:
        if first > cursor:
            gaps.append((cursor, first))
        cursor = last
    if cursor < total_ms:
        gaps.append((cursor, total_ms))
    try:
        if digest() != expected:
            return None
        with wave.open(str(wav), "rb") as stream:
            channels, width, rate, frames = (stream.getnchannels(), stream.getsampwidth(),
                                            stream.getframerate(), stream.getnframes())
            if (stream.getcomptype() != "NONE" or width != 2 or channels <= 0 or rate <= 0
                    or frames <= 0 or abs(frames * 1000 / rate - total_ms) > 1.001):
                return None
            for first, last in gaps:
                # At file endpoints there is no cue-edge rounding uncertainty.
                begin = 0 if first == 0 else math.ceil((first + 1) * rate / 1000)
                end = frames if last == total_ms else math.floor((last - 1) * rate / 1000)
                if end <= begin:
                    # A sub-millisecond boundary gap carries no independently
                    # checkable interior, but must not be counted as a hold.
                    if last - first > 2:
                        return None
                    continue
                if begin < 0 or end > frames:
                    return None
                stream.setpos(begin)
                remaining = end - begin
                while remaining:
                    count = min(8192, remaining)
                    raw = stream.readframes(count)
                    if len(raw) != count * channels * width or any(raw):
                        return None
                    remaining -= count
        if digest() != expected or linked_component(root, wav) is not None:
            return None
    except (OSError, ValueError, EOFError, wave.Error):
        return None
    return {"state": "VERIFIED_PCM16_ZERO_GAPS", "audio_sha256": expected,
            "uncovered_ms": sum(last-first for first,last in gaps),
            "gap_count": len(gaps), "cue_edge_rounding_uncertainty_ms": 1,
            "human_pace_review_required": True}


def stage_subtitles(
    project: Path,
    script: Dict[str, Any],
    narration: Dict[str, Any],
    *,
    format_time: Callable[[float], str],
    blocked_error: type[Exception],
    write_json: Callable[[Path, Dict[str, Any]], None],
) -> Dict[str, Any]:
    """Write caption SRT and its historical receipt, then enforce coverage."""
    lines, timings = script["lines"], narration["lines"]
    ids = [line.get("id") for line in lines]
    if (len(lines) != len(timings) or not ids
            or any(not isinstance(value, str) or not value.strip() for value in ids)
            or len(set(ids)) != len(ids)):
        raise blocked_error("subtitle line IDs must be unique and all have timings")
    # Historical timing receipts without ANY IDs are positional.
    if any("line_id" in timing for timing in timings) and [t.get("line_id") for t in timings] != ids:
        raise blocked_error("subtitle timing line IDs/order do not match the script")
    cues, intervals = [], []
    try:
        total_ms = round(float(narration["duration_s"]) * 1000)
        previous_end = 0
        for line, timing in zip(lines, timings):
            start, duration = float(timing["start"]), float(timing["duration"])
            end = start + duration
            if not all(math.isfinite(value) for value in (start, duration, end)):
                raise ValueError
            first, last = round(start * 1000), round(end * 1000)
            if start < 0 or first < previous_end or last > total_ms + 1:
                raise ValueError
            last = min(last, total_ms)
            if last <= first:
                raise ValueError
            previous_end = last
            caption = line.get("caption")
            text = " ".join(caption.split()) if isinstance(caption, str) else ""
            if not text:
                raise blocked_error("subtitle cue is empty")
            intervals.append((first, last))
            cues.append(f"{len(cues) + 1}\n{format_time(first / 1000)} --> "
                        f"{format_time(last / 1000)}\n{text}\n")
        # These validated, disjoint intervals have an exact union length.
        ratio = sum(last - first for first, last in intervals) / total_ms
    except (ValueError, TypeError, KeyError, OverflowError, ZeroDivisionError) as exc:
        raise blocked_error("subtitle cue timing is invalid or overlaps another single-lane cue") from exc
    silence = None
    if ratio < 0.8:
        silence = _verify_uncovered_pcm_silence(project, narration, intervals, total_ms)
        if silence is None:
            raise blocked_error(f"subtitle coverage {ratio:.2f} is below 0.8; uncovered audio is not verified silent")
    srt = project / "assets" / "captions" / "default.srt"
    srt.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                dir=srt.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write("\n".join(cues))
        os.replace(temporary, srt)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    payload = {
        "schema": "contentops.m5-subtitles/v1",
        "path": srt.relative_to(project).as_posix(),
        "cues": len(cues),
        "coverage_ratio": round(ratio, 3),
        "audio_duration_s": narration["duration_s"],
        **({"verified_uncovered_silence": silence} if silence is not None else {}),
    }
    write_json(project / "receipts" / "subtitles.json", payload)
    return payload
