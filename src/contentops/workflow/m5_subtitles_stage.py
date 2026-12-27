"""M5 subtitle generation stage (Issue #140 slice)."""

from __future__ import annotations

import hashlib
import math
import unicodedata
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Callable, Dict


# These are internal review triggers informed by professional timed text
# practice, NOT the rules of any supported social-media platform. Mixed
# scripts and glyph widths are only estimates and need a real rendered view.
def caption_units(text: str, *, include_spaces: bool = True) -> float:
    units = 0.0
    for ch in text:
        if unicodedata.category(ch) in {"Mn", "Me", "Cf"}:
            continue
        if ch.isspace() and not include_spaces:
            continue
        units += 1 if unicodedata.east_asian_width(ch) in {"W", "F", "A"} else 0.5
    return units


def caption_pressure(text: str, seconds: float) -> dict:
    chars = caption_units(text, include_spaces=False)
    width = caption_units(text)
    pace = chars / seconds
    problems = []
    if width > 16:
        problems.append("REVIEW_SINGLE_LINE")
    if pace > 9:
        problems.append("REVIEW_READING_PACE")
    return {"display_units_estimate": width, "units_per_second_estimate": round(pace, 2),
            "issues": problems}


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
    cues, intervals, pressure = [], [], []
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
            alert = caption_pressure(text, (last - first) / 1000)
            if alert["issues"]:
                pressure.append({"cue": len(cues) + 1, "line_id": line["id"], **alert})
            cues.append(f"{len(cues) + 1}\n{format_time(first / 1000)} --> "
                        f"{format_time(last / 1000)}\n{text}\n")
        # These validated, disjoint intervals have an exact union length.
        ratio = sum(last - first for first, last in intervals) / total_ms
    except (ValueError, TypeError, KeyError, OverflowError, ZeroDivisionError) as exc:
        raise blocked_error("subtitle cue timing is invalid or overlaps another single-lane cue") from exc
    if ratio < 0.8:
        raise blocked_error(f"subtitle coverage {ratio:.2f} is below 0.8")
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
        "srt_sha256": hashlib.sha256(srt.read_bytes()).hexdigest(),
        "readability_advice": {
            "state": "REVIEW_SUGGESTED" if pressure else "NO_ESTIMATED_PRESSURE",
            "method": "estimated_display_units_and_measured_cue_duration",
            "flagged": pressure,
            "visual_verified": False,
            "translation_verified": False,
            "next_step": "Split at real spoken boundaries or shorten translated text with author review; do not silently delete words or alter timing.",
        },
    }
    write_json(project / "receipts" / "subtitles.json", payload)
    return payload
