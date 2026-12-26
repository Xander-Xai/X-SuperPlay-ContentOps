"""Cue-level pronunciation contract; no synthesis or automatic listening.

Opt-in only: a script line may carry ``"pronunciation": [{"anchor": ...,
"reading": ...}]``. The original narration and caption are never rewritten,
anchors must occur exactly once in that cue and rules may not overlap, so a
reading exception never becomes a global dictionary replacement. A nonempty
list requires reviewed existing local audio (provider ``existing``) whose
receipt records a named HUMAN_LISTENING decision bound to the current plan,
audio bytes, script text and per-cue timings. ASR never counts as listening
and no other provider is assumed to control pronunciation.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from contentops.workflow.m5_storyboard_stage import validate_storyboard_inputs


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def text_digest(script: dict) -> str:
    return hashlib.sha256("\n".join(line["narration"] for line in script["lines"])
                          .encode("utf-8")).hexdigest()


def _require(statement: bool, code: str) -> None:
    if not statement:
        raise ValueError(code)


def plan(script: dict, *, require_all: bool = False) -> dict:
    """Validate opt-in per-cue reading rules without changing the script."""
    lines = script.get("lines")
    _require(isinstance(lines, list) and bool(lines), "PRONUNCIATION_SCRIPT_REQUIRED")
    rows = []
    declared = set()
    ids = set()
    for line in lines:
        _require(isinstance(line, dict), "PRONUNCIATION_SCRIPT_INVALID")
        cue = line.get("id")
        narration = line.get("narration")
        if "pronunciation" not in line:
            _require(not require_all,
                     "PRONUNCIATION_PLAN_REQUIRED: inspect each cue and explicitly record [] "
                     "if no special reading")
            continue
        _require(isinstance(cue, str) and bool(cue.strip()) and cue not in ids
                 and isinstance(narration, str) and bool(narration.strip()),
                 "PRONUNCIATION_CUE_INVALID")
        ids.add(cue)
        rules = line["pronunciation"]
        _require(isinstance(rules, list), "PRONUNCIATION_PLAN_INVALID")
        declared.add(cue)
        spans = []
        for rule in rules:
            _require(isinstance(rule, dict)
                     and set(rule) <= {"anchor", "reading", "reason"}
                     and {"anchor", "reading"} <= set(rule),
                     "PRONUNCIATION_PLAN_INVALID")
            anchor, reading = rule["anchor"], rule["reading"]
            _require(isinstance(anchor, str) and bool(anchor.strip())
                     and isinstance(reading, str) and bool(reading.strip()),
                     "PRONUNCIATION_PLAN_INVALID")
            if "reason" in rule:
                _require(isinstance(rule["reason"], str) and bool(rule["reason"].strip()),
                         "PRONUNCIATION_PLAN_INVALID")
            start = narration.find(anchor)
            _require(start >= 0 and start == narration.rfind(anchor),
                     "PRONUNCIATION_ANCHOR_NOT_UNIQUE")
            end = start + len(anchor)
            _require(not any(start < right and end > left for left, right in spans),
                     "PRONUNCIATION_ANCHORS_OVERLAP")
            spans.append((start, end))
        rows.append({"cue_id": cue, "narration": narration, "rules": rules})
    # Empty declared lists are a text-level review, never a claim of voice quality.
    requires_listening = any(row["rules"] for row in rows)
    return {"state": "NEEDS_HUMAN_LISTENING" if requires_listening else
            "NO_SPECIAL_READING_DECLARED" if declared else "NOT_REQUESTED",
            "plan_sha256": digest(rows) if rows else None, "cues": rows,
            "requires_listening": requires_listening}


def material(script: dict, *, audio_sha256: str, timings: list, duration_s: float) -> dict:
    """Pure proof construction. Takes measured metadata; no audio generation."""
    current = plan(script)
    _require(current["requires_listening"], "PRONUNCIATION_NOT_REQUESTED")
    _require(isinstance(audio_sha256, str)
             and bool(re.fullmatch(r"[0-9a-f]{64}", audio_sha256)),
             "PRONUNCIATION_AUDIO_SHA_REQUIRED")
    # Receipt order and unique IDs must attach a real window to every reviewed cue.
    _require(isinstance(timings, list) and len(timings) == len(script["lines"])
             and all(isinstance(row, dict) and row.get("line_id") == line.get("id")
                     for row, line in zip(timings, script["lines"])),
             "PRONUNCIATION_CUE_TIMING_IDS_REQUIRED")
    validate_storyboard_inputs(script, {"lines": timings, "duration_s": duration_s},
                               blocked_error=ValueError)
    return {"plan_sha256": current["plan_sha256"], "audio_sha256": audio_sha256,
            "text_sha256": text_digest(script), "timings_sha256": digest(timings),
            "duration_s": round(float(duration_s), 3)}


def validate_review(script: dict, metadata: dict, *, actual_audio_sha256: str,
                    actual_duration_s: float) -> dict:
    """Validate a claimed HUMAN_LISTENING receipt against current material."""
    expected = material(script, audio_sha256=actual_audio_sha256,
                        timings=metadata.get("lines"), duration_s=actual_duration_s)
    listened = metadata.get("pronunciation_review")
    _require(isinstance(listened, dict) and listened.get("method") == "HUMAN_LISTENING"
             and listened.get("decision") == "ACCEPTED"
             and isinstance(listened.get("reviewer"), str) and bool(listened["reviewer"].strip())
             and metadata.get("sha256") == expected["audio_sha256"]
             and metadata.get("text_sha256") == expected["text_sha256"]
             and all(listened.get(key) == value for key, value in expected.items()),
             "PRONUNCIATION_NEEDS_HUMAN: ASR is not listening; exact cue, timestamp "
             "and audio required")
    try:
        reviewed_at = datetime.fromisoformat(str(listened["reviewed_at"]).replace("Z", "+00:00"))
        _require(reviewed_at.tzinfo is not None and reviewed_at.utcoffset() is not None
                 and reviewed_at <= datetime.now(timezone.utc),
                 "PRONUNCIATION_REVIEW_TIME_REQUIRED")
    except (TypeError, ValueError, KeyError):
        raise ValueError("PRONUNCIATION_REVIEW_TIME_REQUIRED") from None
    return {**expected, **{key: listened[key] for key in
                           ("method", "decision", "reviewer", "reviewed_at")}}


def source_metadata(audio: Path | None, receipt: Path | None, *,
                    sha256: Callable[[Path], str],
                    duration: Callable[[Path], float]) -> tuple[dict, str, float]:
    if (audio is None or receipt is None or not Path(audio).is_file()
            or not Path(receipt).is_file()):
        raise ValueError("PRONUNCIATION_NEEDS_HUMAN: provide authorized existing "
                         "local audio and cue receipt")
    metadata = json.loads(Path(receipt).read_text(encoding="utf-8"))
    _require(isinstance(metadata, dict), "PRONUNCIATION_RECEIPT_INVALID")
    return metadata, sha256(Path(audio)).lower(), duration(Path(audio))


def require_review(script: dict, provider: str | None, audio: Path | None,
                   receipt: Path | None, *, sha256: Callable[[Path], str],
                   duration: Callable[[Path], float], require_all: bool = False,
                   blocked_error: type[Exception] = ValueError) -> dict | None:
    """Fail BEFORE any provider call, asset/voice work or historical reuse."""
    try:
        current = plan(script, require_all=require_all)
        if not current["requires_listening"]:
            return None
        _require(provider == "existing",
                 "PRONUNCIATION_NEEDS_HUMAN: provider cue-level override not verified; "
                 "use reviewed local audio")
        metadata, actual_sha, actual_duration = source_metadata(
            audio, receipt, sha256=sha256, duration=duration)
        return validate_review(script, metadata, actual_audio_sha256=actual_sha,
                               actual_duration_s=actual_duration)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise blocked_error(str(exc)) from None
