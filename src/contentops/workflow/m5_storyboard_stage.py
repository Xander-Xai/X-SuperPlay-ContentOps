"""Narration alignment and measured visual-slot helpers (shared after ADR-031).

The legacy M5 storyboard stage that consumed motion receipts and media-use audio
was retired with the residual M5 cluster; retained code (storyboard adapter,
bridge, pronunciation and subtitle stages) still shares these pure helpers.
"""

from __future__ import annotations

import math
from itertools import groupby
from typing import Any, Dict, List


def _measured_lines(narration_lines, blocked_error, *, expected_ids=None, duration_s=None):
    """Validate the ordered single narration lane before grouping any visuals."""
    def refuse(detail):
        raise blocked_error(f"NARRATION_ALIGNMENT_INVALID: {detail}")

    if (not isinstance(narration_lines, list) or not narration_lines
            or any(not isinstance(row, dict) for row in narration_lines)):
        refuse("measured narration rows are missing or invalid")

    ids = []
    tagged = any("line_id" in row or "segment_id" in row for row in narration_lines)
    for index, row in enumerate(narration_lines, 1):
        keys = [row[key] for key in ("line_id", "segment_id") if key in row]
        if tagged and (not keys or any(not isinstance(key, str) or not key.strip() for key in keys)
                       or len(set(keys)) != 1):
            refuse(f"line {index} has missing or conflicting ID")
        ids.append(keys[0] if keys else None)
    if tagged and len(set(ids)) != len(ids):
        refuse("duplicate narration line ID")
    if expected_ids is not None:
        if (len(expected_ids) != len(ids)
                or any(not isinstance(value, str) or not value.strip() for value in expected_ids)
                or len(set(expected_ids)) != len(expected_ids)):
            refuse("unique script line IDs and every measured narration row are required")
        if tagged and ids != expected_ids:
            refuse("measured IDs must match current script IDs in order")

    def number(value):
        if isinstance(value, bool):
            raise ValueError
        value = float(value)
        if not math.isfinite(value):
            raise ValueError
        return value

    bounds = []
    try:
        limit = number(duration_s) if duration_s is not None else None
        if limit is not None and limit <= 0:
            raise ValueError
        for row in narration_lines:
            start, duration = number(row["start"]), number(row["duration"])
            end = start + duration
            if start < 0 or duration <= 0 or not math.isfinite(end):
                raise ValueError
            if "end" in row and abs(number(row["end"]) - end) > 0.001000001:
                raise ValueError
            # Measurements are independently rounded to ms; tolerate only their
            # one-ms boundary noise, not an overlapping/different narration lane.
            if bounds and (round(start * 1000) <= round(bounds[-1][0] * 1000)
                           or start + 0.001000001 < bounds[-1][1]):
                raise ValueError
            if limit is not None and end > limit + 0.001000001:
                raise ValueError
            end = min(end, limit) if limit is not None else end
            if round(end * 1000) <= round(start * 1000):
                raise ValueError
            bounds.append((start, end))
    except (KeyError, ValueError, TypeError, OverflowError):
        refuse("measured times must be finite, ordered, nonoverlapping and within audio duration")
    return ids, bounds


def _visual_groups(shots, expected, blocked_error):
    segments = [row.get("segment_id") for row in shots]
    if any(not isinstance(value, str) or not value.strip() for value in segments):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: a visual placement has no segment ID")
    groups = [(value, list(rows)) for value, rows in groupby(shots, key=lambda row: row["segment_id"])]
    order = [value for value, _ in groups]
    if len(set(order)) != len(order) or (expected is not None and order != expected):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: visual segments must cover each narration ID in order")
    return groups


def validate_script_visual_order(script, *, blocked_error):
    """Refuse malformed authored IDs before a provider or visual engine starts."""
    rows = script.get("lines") if isinstance(script, dict) else None
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: script lines must be objects")
    expected = [row.get("id") for row in rows]
    if (any(not isinstance(value, str) or not value.strip() for value in expected)
            or len(set(expected)) != len(expected)):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: script line IDs must be unique")
    authored = script.get("visual_shots")
    if authored is not None:
        if not isinstance(authored, list) or any(not isinstance(row, dict) for row in authored):
            raise blocked_error("NARRATION_ALIGNMENT_INVALID: visual plan must contain placements")
        shot_ids = [row.get("shot_id") or row.get("placement_id") for row in authored]
        if (any(not isinstance(key, str) or not key.strip() for key in shot_ids)
                or len(set(shot_ids)) != len(shot_ids)):
            raise blocked_error("NARRATION_ALIGNMENT_INVALID: authored visual shot IDs must be unique")
        _visual_groups(authored, expected, blocked_error)
    return expected


def validate_storyboard_inputs(script, narration, *, blocked_error):
    """Check caller-owned timing and authored visual order without opening assets."""
    expected = validate_script_visual_order(script, blocked_error=blocked_error)
    if not isinstance(narration, dict):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: measured narration record required")
    _measured_lines(narration.get("lines"), blocked_error, expected_ids=expected,
                    duration_s=narration.get("duration_s"))


def align_shots_to_narration(
    shots: List[Dict[str, Any]],
    narration_lines: List[Dict[str, Any]],
    *,
    blocked_error: type[Exception],
    duration_s: float | None = None,
) -> List[Dict[str, Any]]:
    """Align visual placements; update caller rows only after every check passes."""
    ids, bounds = _measured_lines(narration_lines, blocked_error, duration_s=duration_s)
    if not shots or any(not isinstance(row, dict) for row in shots):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: storyboard visual placements missing or invalid")
    shot_ids = [row.get("shot_id") for row in shots if row.get("shot_id") is not None]
    if any(not isinstance(value, str) or not value.strip() for value in shot_ids) or len(set(shot_ids)) != len(shot_ids):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: duplicate or invalid visual shot ID")
    if any("segment_id" in row for row in shots):
        groups = _visual_groups(shots, ids if ids[0] else None, blocked_error)
    else:
        groups = [(value or str(index + 1), [row])
                  for index, (value, row) in enumerate(zip(ids, shots))]
    if len(groups) != len(bounds) or sum(len(rows) for _, rows in groups) != len(shots):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: every measured line needs its visual placements")

    updates = []
    for index, ((segment, rows), (start, speech_end)) in enumerate(zip(groups, bounds)):
        end = bounds[index + 1][0] if index + 1 < len(bounds) else speech_end
        weights = []
        for row in rows:
            try:
                raw_weight = row.get("duration_weight", row.get("duration", 1.0))
                if isinstance(raw_weight, bool):
                    raise ValueError
                weight = float(raw_weight)
                if not math.isfinite(weight) or weight <= 0:
                    raise ValueError
            except (TypeError, ValueError, OverflowError):
                raise blocked_error("NARRATION_ALIGNMENT_INVALID: visual weight must be positive and finite") from None
            weights.append(weight)
        scale = max(weights)
        weights = [value / scale for value in weights]
        # Allocate content within the measured semantic span. Leading/trailing
        # silence extends only the outer placements; it cannot move the interior
        # narration-aligned visual boundaries or alter the audio/caption clock.
        cursor = round(start * 1000)
        running = 0.0
        weight_sum = sum(weights)
        for j, (row, weight) in enumerate(zip(rows, weights)):
            running += weight
            boundary = end if j == len(rows) - 1 else start + (end - start) * (running / weight_sum)
            boundary_ms = round(boundary * 1000)
            if boundary_ms <= cursor:
                raise blocked_error("NARRATION_ALIGNMENT_INVALID: a visual placement collapses at millisecond precision")
            actual_start = 0 if duration_s is not None and index == 0 and j == 0 else cursor
            actual_end = (round(float(duration_s) * 1000)
                          if duration_s is not None and index + 1 == len(bounds)
                          and j + 1 == len(rows) else boundary_ms)
            duration = (actual_end - actual_start) / 1000
            updates.append((row, {"segment_id": segment, "start": actual_start / 1000,
                                  "end": actual_end / 1000, "duration": duration,
                                  "duration_s": duration}))
            cursor = boundary_ms
    for row, values in updates:
        row.update(values)
    return shots


def planned_visual_slots(script: Dict[str, Any], narration: Dict[str, Any], *,
                         blocked_error: type[Exception]) -> List[Dict[str, Any]]:
    """One measured clock for the motion planner and the storyboard.

    Existing audio/receipt cues never change. The first/last visual placement
    owns the uncovered lead-in/tail; all intervening weighted boundaries keep
    their narration-relative position. A renderer must supply a clip long
    enough for its slot or fail closed, not freeze/truncate a shorter clip.
    """
    validate_storyboard_inputs(script, narration, blocked_error=blocked_error)
    if narration.get("duration_s") is None:
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: measured total duration is required")
    authored = script.get("visual_shots")
    if authored is not None:
        rows = [{"placement_id": shot.get("shot_id") or shot.get("placement_id"),
                 "segment_id": shot["segment_id"],
                 "duration_weight": shot.get("duration_weight", 1.0)} for shot in authored]
    else:
        rows = [{"placement_id": line["id"], "segment_id": line["id"],
                 "duration_weight": 1.0} for line in script["lines"]]
    align_shots_to_narration(rows, narration["lines"], blocked_error=blocked_error,
                             duration_s=narration["duration_s"])
    return [{key: row[key] for key in ("placement_id", "segment_id", "start", "end",
                                      "duration_s", "duration")} for row in rows]
