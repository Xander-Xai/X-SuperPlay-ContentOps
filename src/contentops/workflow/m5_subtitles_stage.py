"""Subtitle generation helpers (SRT/caption contract, shared after ADR-031)."""

from __future__ import annotations

import hashlib
import json
import math
import unicodedata
import os
import wave
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Callable, Dict


def validate_timings(script: dict, narration: dict, *, blocked_error: type[Exception],
                     require_ids: bool = False) -> None:
    """No dropped cue, invented time, overlap, NaN or out-of-program endpoint."""
    lines, timings = script.get("lines"), narration.get("lines")
    total = narration.get("duration_s")
    if (not isinstance(lines, list) or not lines or not isinstance(timings, list)
            or len(lines) != len(timings) or not all(isinstance(line, dict) for line in lines + timings)
            or isinstance(total, bool) or not isinstance(total, (int, float))
            or not math.isfinite(total) or total <= 0):
        raise blocked_error("NARRATION_CUE_TIMELINE_INVALID: exact cue count and positive measured duration required")
    if require_ids or any("line_id" in row for row in timings):
        ids = [line.get("id") for line in lines]
        if (any(not isinstance(cue, str) or not cue.strip() for cue in ids)
                or len(set(ids)) != len(ids)
                or any(row.get("line_id") != line.get("id") or not row.get("line_id")
                       for row, line in zip(timings, lines))):
            raise blocked_error("NARRATION_CUE_ID_MISMATCH")
    prior = 0.0
    for row in timings:
        start, duration = row.get("start"), row.get("duration")
        if (any(isinstance(v, bool) or not isinstance(v, (int, float))
                or not math.isfinite(v) for v in (start, duration))
                or start < 0 or duration <= 0 or start < prior - 0.000001
                or start + duration > total + 0.001
                or round((start + duration) * 1000) <= round(start * 1000)):
            raise blocked_error("NARRATION_CUE_TIMELINE_INVALID: nonoverlapping positive timings within audio required")
        prior = start + duration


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


def _readability_advice(pressure: list[dict]) -> dict:
    return {
        "state": "REVIEW_SUGGESTED" if pressure else "NO_ESTIMATED_PRESSURE",
        "method": "estimated_display_units_and_measured_cue_duration",
        "flagged": pressure,
        "visual_verified": False,
        "translation_verified": False,
        "next_step": "Split at real spoken boundaries or shorten translated text with author review; do not silently delete words or alter timing.",
    }


def _one_line(value: Any) -> bool:
    return (isinstance(value, str) and bool(value.strip())
            and not any(c in value for c in ("\n", "\r", "{", "}", "\\", "\0"))
            and len(value.splitlines()) == 1
            and not any(ord(c) < 32 for c in value))


def caption_rows(script: dict, *, require_bilingual: bool = False) -> list[dict] | None:
    """Declared bilingual fields are author content, not a translation generator."""
    lines = script.get("lines") or []
    if not isinstance(lines, list) or any(not isinstance(line, dict) for line in lines):
        raise ValueError("BILINGUAL_CAPTION_SCRIPT_INVALID")
    transcript = script.get("caption_transcript_source")
    if (transcript not in (None, "zh_narration") or
            (transcript is None and any("caption_transcript_en" in line for line in lines))):
        raise ValueError("BILINGUAL_CAPTION_TRANSCRIPT_SOURCE_REQUIRED")
    active = bool(transcript) or require_bilingual or any(any(k in line for k in ("caption_zh", "caption_en", "caption_exception"))
                                     for line in lines)
    if not active:
        return None
    rows = []
    for line in lines:
        zh, en, exception = line.get("caption_zh"), line.get("caption_en"), line.get("caption_exception")
        if _one_line(zh) and _one_line(en):
            if exception:
                raise ValueError("CAPTION_EXCEPTION_CONFLICT")
            joined = zh.strip() + " / " + en.strip()
        elif _one_line(exception) and ((_one_line(zh) and not en) or (_one_line(en) and not zh)):
            joined = (zh or en).strip()
        else:
            raise ValueError("BILINGUAL_CAPTION_REQUIRED: provide caption_zh and caption_en or document the specific single-language exception")
        if line.get("caption") != joined:
            raise ValueError("BILINGUAL_CAPTION_MISMATCH: combined caption must equal the two reviewed language fields")
        if transcript:
            # Screen text may be intentionally short. The complete primary track
            # is the actual script, not a second copy/fake transcript. A person
            # supplies the English text; no translation service is invoked here.
            zh, en = line.get("narration"), line.get("caption_transcript_en")
            if not _one_line(zh) or not _one_line(en):
                raise ValueError("BILINGUAL_CAPTION_TRANSCRIPT_REQUIRED")
        rows.append({"combined": joined, "zh": zh.strip() if zh else None,
                     "en": en.strip() if en else None, "exception": exception})
    return rows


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


def _caption_content(project, script, narration, *, format_time, blocked_error):
    from contentops.workflow.m5_storyboard_stage import validate_storyboard_inputs
    validate_storyboard_inputs(script, narration, blocked_error=blocked_error)
    lines, timings = script["lines"], narration["lines"]
    ids = [line.get("id") for line in lines]
    if (len(lines) != len(timings) or not ids
            or any(not isinstance(value, str) or not value.strip() for value in ids)
            or len(set(ids)) != len(ids)):
        raise blocked_error("subtitle line IDs must be unique and all have timings")
    # Historical timing receipts without ANY IDs are positional.
    if any("line_id" in timing for timing in timings) and [t.get("line_id") for t in timings] != ids:
        raise blocked_error("subtitle timing line IDs/order do not match the script")
    try:
        language_rows = caption_rows(script)
    except ValueError as exc:
        raise blocked_error(str(exc)) from None
    if language_rows and [row.get("line_id", row.get("segment_id")) for row in timings] != ids:
        raise blocked_error("BILINGUAL_CAPTION_TIMING_IDS_REQUIRED")
    lane_cues = {"default": []}
    if language_rows:
        lane_cues.update(zh=[], en=[])
    intervals, pressure = [], []
    try:
        total_ms = round(float(narration["duration_s"]) * 1000)
        previous_end = 0
        for index, (line, timing) in enumerate(zip(lines, timings)):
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
                pressure.append({"cue": index + 1, "line_id": line["id"], **alert})
            if language_rows and last // 10 <= first // 10:
                raise blocked_error("BILINGUAL_CAPTION_TOO_SHORT")
            timing_text = f"{format_time(first / 1000)} --> {format_time(last / 1000)}"
            values = {"default": text}
            if language_rows:
                values.update(zh=language_rows[index]["zh"], en=language_rows[index]["en"])
            for lane, value in values.items():
                if value is not None:
                    rows = lane_cues[lane]
                    rows.append(f"{len(rows) + 1}\n{timing_text}\n{value}\n")
        # These validated, disjoint intervals have an exact union length.
        ratio = sum(last - first for first, last in intervals) / total_ms
    except (ValueError, TypeError, KeyError, OverflowError, ZeroDivisionError) as exc:
        raise blocked_error("subtitle cue timing is invalid or overlaps another single-lane cue") from exc
    silence = None
    if ratio < 0.8:
        silence = _verify_uncovered_pcm_silence(project, narration, intervals, total_ms)
        if silence is None:
            raise blocked_error(f"subtitle coverage {ratio:.2f} is below 0.8; uncovered audio is not verified silent")
    return (language_rows, intervals, ratio, silence,
            {lane: "\n".join(rows) for lane, rows in lane_cues.items() if rows},
            _readability_advice(pressure))


def _retire_sidecars(project, bodies, blocked_error):
    """Only a matching prior subtitle receipt owns a sidecar. Never clobber manual files."""
    from contentops.workflow.m5_transaction import _safe
    receipt = _safe(project, "receipts/subtitles.json")
    try:
        previous = json.loads(receipt.read_text(encoding="utf-8")) if receipt.exists() else {}
        tracks = previous.get("tracks", {}) if previous.get("policy") == "AUTHORED_BILINGUAL" else {}
    except (ValueError, AttributeError) as exc:
        raise blocked_error("BILINGUAL_CAPTION_PREVIOUS_RECEIPT_INVALID") from exc
    retired = []
    for lane in ("zh", "en"):
        relative = f"assets/captions/{lane}.srt"
        source = _safe(project, relative)
        if not source.is_file():
            continue
        raw = source.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        owned = isinstance(tracks, dict) and tracks.get(lane) == {"path": relative, "sha256": digest}
        if lane in bodies and not owned:
            raise blocked_error("BILINGUAL_CAPTION_SIDECAR_NOT_OWNED: input is not a current generated track")
        if lane not in bodies and owned:
            target = _safe(project, f"work/caption-history/{digest}/{lane}.srt")
            if target.is_file() and target.read_bytes() != raw:
                raise blocked_error("BILINGUAL_CAPTION_ARCHIVE_CONFLICT")
            retired.append((source, target))
        elif lane not in bodies and isinstance(tracks, dict) and lane in tracks:
            raise blocked_error("BILINGUAL_CAPTION_SIDECAR_NOT_OWNED: manually edited prior track")
    for source, target in retired:
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(source, target)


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
    language_rows, intervals, ratio, silence, bodies, advice = _caption_content(
        project, script, narration, format_time=format_time, blocked_error=blocked_error)
    from contentops.workflow.m5_transaction import _safe
    targets = {lane: _safe(project, f"assets/captions/{lane}.srt") for lane in bodies}
    _retire_sidecars(project, bodies, blocked_error)
    srt = targets["default"]
    srt.parent.mkdir(parents=True, exist_ok=True)
    for lane, body in bodies.items():
        temporary = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                    dir=srt.parent, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(body)
            os.replace(temporary, targets[lane])
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    payload = {
        "schema": "contentops.m5-subtitles/v1",
        "path": srt.relative_to(project).as_posix(),
        "cues": len(intervals),
        "coverage_ratio": round(ratio, 3),
        "audio_duration_s": narration["duration_s"],
    }
    # The original v1 facade promised an exact five-key receipt for bare
    # positional timing. Preserve that seam only where there is no narration
    # identity or tagged clock at all. Current and imported measured receipts,
    # authored language tracks, and verified silence keep their diagnostics.
    legacy_positional = (
        language_rows is None and silence is None
        and set(narration) == {"duration_s", "lines"}
        and all(set(timing) <= {"start", "duration", "end"} for timing in narration["lines"])
    )
    if not legacy_positional:
        payload.update(
            srt_sha256=hashlib.sha256(srt.read_bytes()).hexdigest(),
            readability_advice=advice,
        )
    if silence is not None:
        payload["verified_uncovered_silence"] = silence
    if language_rows:
        payload["policy"] = "AUTHORED_BILINGUAL"
        payload["sidecar_content"] = ("SOURCE_ZH_AND_AUTHORED_TRANSCRIPT_EN"
                                      if script.get("caption_transcript_source") else "AUTHORED_DISPLAY_TEXT")
        payload["tracks"] = {lane: {"path": target.relative_to(project).as_posix(),
                                   "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
                             for lane, target in targets.items()}
        payload["exceptions"] = [{"cue_id": line["id"], "reason": row["exception"]}
                                 for line, row in zip(script["lines"], language_rows) if row["exception"]]
    write_json(_safe(project, "receipts/subtitles.json"), payload)
    return payload


def format_srt_time(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def current_authored_tracks(project: Path, script: dict) -> dict | None:
    """Recompute against current author text, cue time, and local audio; a receipt hash alone is not proof."""
    from contentops.workflow.m5_pronunciation import text_digest
    from contentops.workflow.m5_transaction import _safe
    receipt_path = _safe(project, "receipts/subtitles.json")
    meta = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.is_file() else {}
    if not isinstance(meta, dict) or not isinstance(script, dict):
        raise ValueError("BILINGUAL_CAPTION_RECEIPT_STALE")
    rows = caption_rows(script)
    if rows is None:
        if meta.get("tracks") or meta.get("policy") == "AUTHORED_BILINGUAL":
            raise ValueError("BILINGUAL_CAPTION_SCRIPT_STALE")
        return None
    narration = json.loads(_safe(project, "receipts/narration.json").read_text(encoding="utf-8"))
    if not isinstance(narration, dict):
        raise ValueError("BILINGUAL_CAPTION_NARRATION_STALE")
    audio = _safe(project, "assets/voice/narration.wav")
    with audio.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if (narration.get("audio") != "assets/voice/narration.wav" or narration.get("sha256") != digest
            or narration.get("text_sha256") != text_digest(script)):
        raise ValueError("BILINGUAL_CAPTION_NARRATION_STALE")
    try:
        with wave.open(str(audio), "rb") as stream:
            frames, rate = stream.getnframes(), stream.getframerate()
            frame_bytes = stream.getnchannels() * stream.getsampwidth()
            if stream.getcomptype() != "NONE" or min(frames, rate, frame_bytes) <= 0:
                raise ValueError("BILINGUAL_CAPTION_NARRATION_STALE")
            remaining = frames
            while remaining:
                count = min(8192, remaining)
                if len(stream.readframes(count)) != count * frame_bytes:
                    raise ValueError("BILINGUAL_CAPTION_NARRATION_STALE")
                remaining -= count
            actual_duration = frames / rate
        declared = float(narration["duration_s"])
        if not math.isfinite(declared) or abs(actual_duration - declared) > 0.001001:
            raise ValueError("BILINGUAL_CAPTION_NARRATION_STALE")
    except (EOFError, wave.Error, KeyError, ZeroDivisionError, TypeError) as exc:
        raise ValueError("BILINGUAL_CAPTION_NARRATION_STALE") from exc
    _, intervals, ratio, silence, expected, advice = _caption_content(
        project, script, narration, format_time=format_srt_time, blocked_error=ValueError)
    tracks = meta.get("tracks") or {}
    exceptions = [{"cue_id": line["id"], "reason": row["exception"]}
                  for line, row in zip(script["lines"], rows) if row["exception"]]
    content = "SOURCE_ZH_AND_AUTHORED_TRANSCRIPT_EN" if script.get("caption_transcript_source") else "AUTHORED_DISPLAY_TEXT"
    if (meta.get("sidecar_content") != content or meta.get("schema") != "contentops.m5-subtitles/v1" or meta.get("path") != "assets/captions/default.srt"
            or meta.get("exceptions") != exceptions or meta.get("coverage_ratio") != round(ratio, 3)
            or meta.get("verified_uncovered_silence") != silence
            or meta.get("readability_advice") != advice
            or meta.get("srt_sha256") != hashlib.sha256(expected["default"].encode("utf-8")).hexdigest()
            or meta.get("policy") != "AUTHORED_BILINGUAL" or not isinstance(tracks, dict)
            or set(tracks) != set(expected)
            or meta.get("cues") != len(intervals) or meta.get("audio_duration_s") != narration.get("duration_s")):
        raise ValueError("BILINGUAL_CAPTION_RECEIPT_STALE")
    for lane, body in expected.items():
        relative = f"assets/captions/{lane}.srt"
        raw = _safe(project, relative).read_bytes()
        if (tracks[lane] != {"path": relative, "sha256": hashlib.sha256(raw).hexdigest()}
                or raw != body.encode("utf-8")):
            raise ValueError("BILINGUAL_CAPTION_RECEIPT_STALE")
    return tracks


def single_line_fits(text: str, width: int, font: int) -> bool:
    # Same conservative advance estimate as the existing ASS wrapper. This is
    # a preflight limit, not a perceptual/platform font measurement.
    import unicodedata
    return sum(font if unicodedata.east_asian_width(c) in {"W", "F", "A"} or ord(c) > 0x2E80
               or c in "WM@#" else font * .65 for c in text) <= int(width * 0.86)


def validate_caption_width(rows: list[dict] | None, width: int, height: int) -> None:
    if rows is None:
        return
    font = max(1, int(min(width, height) * .05))
    if any(not single_line_fits(row["combined"], width, font) for row in rows):
        raise ValueError("SINGLE_LINE_CAPTION_TOO_WIDE: shorten or split the spoken beat and re-review; never shrink or truncate")
