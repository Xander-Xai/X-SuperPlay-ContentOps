"""M5 subtitle generation: one measured timeline, optional native bilingual lanes."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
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


def _one_line(value: Any) -> bool:
    return (isinstance(value, str) and bool(value.strip())
            and not any(c in value for c in ("\n", "\r", "{", "}", "\\", "\0"))
            and not any(ord(c) < 32 for c in value))


def caption_rows(script: dict, *, require_bilingual: bool = False) -> list[dict] | None:
    """Declared bilingual fields are author content, not a translation generator."""
    lines = script.get("lines") or []
    active = require_bilingual or any(any(k in line for k in ("caption_zh", "caption_en", "caption_exception"))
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
        rows.append({"combined": joined, "zh": zh.strip() if zh else None,
                     "en": en.strip() if en else None, "exception": exception})
    return rows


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


def format_srt_time(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def _render_tracks(script, rows, timings, format_time):
    def render(values):
        cues = []
        for text, timing in zip(values, timings):
            if text is None:  # Explicitly omitted supplementary language only.
                continue
            if not isinstance(text, str) or not text.strip():
                raise ValueError("SUBTITLE_CUE_EMPTY")
            cues.append(f"{len(cues) + 1}\n{format_time(timing['start'])} --> "
                        f"{format_time(timing['start'] + timing['duration'])}\n{text}\n")
        return "\n".join(cues)

    tracks = {"default": render([line["caption"] for line in script["lines"]])}
    if rows is not None:
        tracks.update(zh=render([row["zh"] for row in rows]),
                      en=render([row["en"] for row in rows]))
    return {lane: body for lane, body in tracks.items() if body}


def stage_subtitles(project: Path, script: Dict[str, Any], narration: Dict[str, Any], *,
                    format_time: Callable[[float], str], blocked_error: type[Exception],
                    write_json: Callable[[Path, Dict[str, Any]], None]) -> Dict[str, Any]:
    """Exact nonoverlapping time windows; bilingual tracks reuse those windows."""
    try:
        rows = caption_rows(script)
    except ValueError as exc:
        raise blocked_error(str(exc)) from None
    validate_timings(script, narration, blocked_error=blocked_error, require_ids=rows is not None)
    if rows is not None and any(round((timing["start"] + timing["duration"]) * 1000) // 10
                                <= round(timing["start"] * 1000) // 10 for timing in narration["lines"]):
        raise blocked_error("BILINGUAL_CAPTION_TOO_SHORT: interval collapses in ASS centiseconds")
    # Duration-weighted interval-union coverage (O(N log N) sweep line): a cue
    # is counted once even if windows overlap, and coverage is measured only
    # inside the narration span.
    from contentops.media.subtitles import Cue, intersect_duration
    speech = [(0.0, float(narration["duration_s"]))]
    cues = [Cue(float(timing["start"]), float(timing["start"] + timing["duration"]),
                str(line.get("caption") or ""), position)
            for position, (line, timing) in enumerate(zip(script["lines"], narration["lines"]))]
    covered = intersect_duration([(cue.start_s, cue.end_s) for cue in cues], speech)
    ratio = covered / narration["duration_s"]
    if ratio < 0.8:
        raise blocked_error(f"subtitle coverage {ratio:.2f} is below 0.8")

    try:
        tracks = _render_tracks(script, rows, narration["lines"], format_time)
    except (ValueError, TypeError, KeyError) as exc:
        raise blocked_error(str(exc)) from None
    srt = project / "assets" / "captions" / "default.srt"
    srt.parent.mkdir(parents=True, exist_ok=True)
    from contentops.workflow.m5_transaction import _safe
    import os
    import tempfile
    for lane, body in tracks.items():
        target = _safe(project, f"assets/captions/{lane}.srt")
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=target.parent, prefix=".srt-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(body)
        try:
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
    payload = {
        "schema": "contentops.m5-subtitles/v1", "path": srt.relative_to(project).as_posix(),
        "cues": len(script["lines"]), "coverage_ratio": round(ratio, 3),
        "audio_duration_s": narration["duration_s"],
    }
    if rows is not None:
        payload["policy"] = "BILINGUAL_SINGLE_LINE"
        # An empty track is explicitly unavailable; never point at an old file.
        payload["tracks"] = {
            lane: {"path": f"assets/captions/{lane}.srt",
                   "sha256": hashlib.sha256((srt.parent / f"{lane}.srt").read_bytes()).hexdigest()}
            for lane, body in tracks.items() if body
        }
        payload["exceptions"] = [
            {"cue_id": line["id"], "reason": row["exception"]}
            for line, row in zip(script["lines"], rows) if row["exception"]
        ]
        payload["timings_sha256"] = hashlib.sha256(json.dumps(
            narration["lines"], sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    write_json(project / "receipts" / "subtitles.json", payload)
    return payload


def current_caption_authority(project: Path, script: dict, sha256: Callable[[Path], str]) -> dict | None:
    """Current files used by the reviewed candidate, not a historical handoff."""
    rows = caption_rows(script)
    if rows is None:
        return None
    from contentops.workflow.m5_transaction import _safe
    receipt = _safe(project, "receipts/subtitles.json")
    narration = _safe(project, "receipts/narration.json")
    audio = _safe(project, "assets/voice/narration.wav")
    meta = json.loads(receipt.read_text(encoding="utf-8"))
    timing_data = json.loads(narration.read_text(encoding="utf-8"))
    from contentops.workflow.m5_pronunciation import text_digest
    if (not audio.is_file() or timing_data.get("sha256") != sha256(audio)
            or timing_data.get("text_sha256") != text_digest(script)
            or meta.get("audio_duration_s") != timing_data.get("duration_s")):
        raise ValueError("BILINGUAL_CAPTION_NARRATION_STALE")
    validate_timings(script, timing_data, blocked_error=ValueError, require_ids=True)
    wanted = {"default"}
    wanted.update(lane for lane in ("zh", "en") if any(row[lane] for row in rows))
    if (meta.get("policy") != "BILINGUAL_SINGLE_LINE" or
            meta.get("cues") != len(rows) or set(meta.get("tracks") or {}) != wanted or
            meta.get("timings_sha256") != hashlib.sha256(json.dumps(
                timing_data["lines"], sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()):
        raise ValueError("BILINGUAL_CAPTION_RECEIPT_STALE")
    expected = _render_tracks(script, rows, timing_data["lines"], format_srt_time)
    for lane, track in meta["tracks"].items():
        path = _safe(project, f"assets/captions/{lane}.srt")
        if (track.get("path") != f"assets/captions/{lane}.srt" or not path.is_file()
                or sha256(path) != track.get("sha256")
                or path.read_text(encoding="utf-8") != expected[lane]):
            raise ValueError("BILINGUAL_CAPTION_RECEIPT_STALE")
    return {"receipt_sha256": sha256(receipt), "narration_sha256": timing_data["sha256"],
            "narration_receipt_sha256": sha256(narration), "tracks": meta["tracks"]}
