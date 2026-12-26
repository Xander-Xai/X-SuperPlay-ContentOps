"""Truthful subtitle coverage, burned-caption visibility and HUD safe-zone geometry.

What this module may conclude
-----------------------------
* **Coverage:** how many seconds of measured speech are actually covered by
  non-empty cues, computed as ``duration(union(cues) ∩ union(speech)) /
  duration(union(speech))`` with an O(N log N) sweep line. Overlapping cues are
  counted once, and per-cue completeness is checked against the expected
  narration windows so a shortened cue cannot hide behind a good union ratio.
* **Visibility:** whether sampled frames contain subtitle-like stroke structure
  in the lower band. Flat warm-white frames have no edges and therefore fail;
  brightness alone is never evidence of a burned caption.
* **HUD safe zones:** normalized forbidden polygons per platform. Every profile
  is stamped ``UNVERIFIED_HYPOTHESIS`` until measured on a real device. These
  are geometry checks, not platform policy guarantees.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

__all__ = [
    "Cue",
    "DEFAULT_MIN_COVERAGE_RATIO",
    "HUD_PROFILES",
    "HUD_PROFILE_STATUS",
    "HUD_SAFE_ZONE_PROFILES",
    "SUBTITLE_BAND_TOP",
    "burned_subtitle_visible",
    "caption_boxes_from_ass",
    "check_hud_collisions",
    "coverage_from_srt",
    "cues_from_narration",
    "intersect_duration",
    "merge_intervals",
    "parse_srt",
    "polygons_intersect",
    "subtitle_band_report",
    "subtitle_coverage",
    "union_duration",
]

DEFAULT_MIN_COVERAGE_RATIO = 0.8
DEFAULT_TOLERANCE_SECONDS = 0.05
DEFAULT_MIN_CUE_SECONDS = 0.2
SUBTITLE_BAND_TOP = 0.82
HUD_PROFILE_STATUS = "UNVERIFIED_HYPOTHESIS"

_SRT_TIME = re.compile(
    r"(\d+):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d+):(\d{2}):(\d{2})[,.](\d{3})"
)
_ASS_TIME = re.compile(r"^(\d+):(\d{2}):(\d{2})[.](\d{1,3})$")


@dataclass(frozen=True)
class Cue:
    """One subtitle cue window with its displayed text."""

    start_s: float
    end_s: float
    text: str
    index: int | None = None
    line_id: str | None = None

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s

    @property
    def nonempty(self) -> bool:
        return bool(self.text and self.text.strip()) and self.duration_s > 0


def _finite(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _normalise_cue(value: Any, index: int) -> Cue | None:
    if isinstance(value, Cue):
        return value
    if isinstance(value, dict):
        start = _finite(value.get("start_s", value.get("start")))
        end = _finite(value.get("end_s", value.get("end")))
        if end is None:
            duration = _finite(value.get("duration"))
            if start is not None and duration is not None:
                end = start + duration
        text = value.get("text", value.get("caption", "")) or ""
        cue_index = value.get("index", index)
        return Cue(start, end, str(text), cue_index if isinstance(cue_index, int) else index,
                   value.get("line_id"))
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        start, end = _finite(value[0]), _finite(value[1])
        text = value[2] if len(value) > 2 else ""
        return Cue(start, end, str(text or ""), index)
    return None


# ---------------------------------------------------------------------------
# Interval geometry (O(N log N) sweep line)
# ---------------------------------------------------------------------------


def merge_intervals(intervals: Iterable[Sequence[float]], *, tolerance: float = 1e-9) -> list[tuple[float, float]]:
    """Union of closed intervals, sorted. Invalid or empty spans are dropped."""
    cleaned: list[tuple[float, float]] = []
    for item in intervals:
        start, end = _finite(item[0]), _finite(item[1])
        if start is None or end is None or end - start <= tolerance:
            continue
        cleaned.append((min(start, end), max(start, end)))
    cleaned.sort()
    merged: list[tuple[float, float]] = []
    for start, end in cleaned:
        if merged and start <= merged[-1][1] + tolerance:
            if end > merged[-1][1]:
                merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def union_duration(intervals: Iterable[Sequence[float]]) -> float:
    return sum(end - start for start, end in merge_intervals(intervals))


def intersect_intervals(left: Iterable[Sequence[float]],
                        right: Iterable[Sequence[float]]) -> list[tuple[float, float]]:
    """Two-pointer intersection of two merged interval unions."""
    a = merge_intervals(left)
    b = merge_intervals(right)
    intersections: list[tuple[float, float]] = []
    i = j = 0
    while i < len(a) and j < len(b):
        start = max(a[i][0], b[j][0])
        end = min(a[i][1], b[j][1])
        if end - start > 1e-9:
            intersections.append((start, end))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return intersections


def intersect_duration(left: Iterable[Sequence[float]], right: Iterable[Sequence[float]]) -> float:
    return sum(end - start for start, end in intersect_intervals(left, right))


# ---------------------------------------------------------------------------
# SRT / narration parsing and coverage
# ---------------------------------------------------------------------------


def parse_srt(text: str) -> list[Cue]:
    """Parse SubRip cues; malformed timing blocks are skipped, never guessed."""
    cues: list[Cue] = []
    blocks = re.split(r"\n\s*\n", (text or "").replace("\r\n", "\n").replace("\r", "\n"))
    for block in blocks:
        lines = [line for line in block.split("\n") if line is not None]
        if not any(line.strip() for line in lines):
            continue
        timing_row = None
        timing_index = -1
        for position, line in enumerate(lines):
            if _SRT_TIME.search(line):
                timing_row = _SRT_TIME.search(line)
                timing_index = position
                break
        if timing_row is None:
            continue
        start = (int(timing_row.group(1)) * 3600 + int(timing_row.group(2)) * 60
                 + int(timing_row.group(3)) + int(timing_row.group(4)) / 1000.0)
        end = (int(timing_row.group(5)) * 3600 + int(timing_row.group(6)) * 60
               + int(timing_row.group(7)) + int(timing_row.group(8)) / 1000.0)
        body = "\n".join(line for line in lines[timing_index + 1:] if line.strip())
        cues.append(Cue(start, end, body.strip(), len(cues)))
    return cues


def cues_from_narration(narration: dict, script: dict | None = None) -> list[Cue]:
    """Expected cue windows from measured narration timings and reviewed captions."""
    captions: dict[str, str] = {}
    ordered: list[str] = []
    for line in (script or {}).get("lines") or []:
        if not isinstance(line, dict):
            continue
        text = line.get("caption") or line.get("caption_zh") or ""
        line_id = line.get("id")
        ordered.append(str(text or ""))
        if isinstance(line_id, str):
            captions[line_id] = str(text or "")
    cues: list[Cue] = []
    for position, row in enumerate(narration.get("lines") or []):
        if not isinstance(row, dict):
            continue
        start = _finite(row.get("start"))
        duration = _finite(row.get("duration"))
        if start is None or duration is None:
            continue
        line_id = row.get("line_id")
        text = captions.get(line_id) if isinstance(line_id, str) and line_id in captions else (
            row.get("text") or (ordered[position] if position < len(ordered) else ""))
        cues.append(Cue(start, start + duration, str(text or ""), position,
                        line_id if isinstance(line_id, str) else None))
    return cues


def subtitle_coverage(cues: Sequence[Any], speech_intervals: Sequence[Sequence[float]], *,
                      expected_cues: Sequence[Any] | None = None,
                      min_ratio: float = DEFAULT_MIN_COVERAGE_RATIO,
                      tolerance_s: float = DEFAULT_TOLERANCE_SECONDS,
                      min_cue_seconds: float = DEFAULT_MIN_CUE_SECONDS) -> dict:
    """Duration-weighted interval-union cue coverage plus per-cue completeness."""
    speech = merge_intervals(speech_intervals)
    speech_duration = sum(end - start for start, end in speech)

    normalised: list[Cue] = []
    invalid: list[dict] = []
    for position, raw in enumerate(cues):
        cue = _normalise_cue(raw, position)
        if (cue is None or _finite(cue.start_s) is None or _finite(cue.end_s) is None):
            invalid.append({"index": position, "reason": "invalid_interval"})
            continue
        normalised.append(cue)
    nonempty = [cue for cue in normalised if cue.nonempty]
    cue_union = merge_intervals((cue.start_s, cue.end_s) for cue in nonempty)
    covered = intersect_duration(cue_union, speech)
    ratio = (covered / speech_duration) if speech_duration > 0 else 0.0

    incomplete: list[dict] = []
    truncated: list[dict] = []
    for position, cue in enumerate(normalised):
        index = cue.index if isinstance(cue.index, int) else position
        if not cue.nonempty:
            item = {"index": index, "reason": "empty_text" if not (cue.text or "").strip()
                    else "non_positive_interval",
                    "actual": [cue.start_s, cue.end_s] if cue.duration_s >= 0 else None}
            incomplete.append(item)
            truncated.append(item)
            continue
        if cue.duration_s < min_cue_seconds:
            item = {"index": index, "reason": "display_too_short",
                    "actual": [round(cue.start_s, 6), round(cue.end_s, 6)],
                    "min_seconds": min_cue_seconds}
            incomplete.append(item)
            truncated.append(item)

    if expected_cues is not None:
        expected: list[Cue] = []
        for position, raw in enumerate(expected_cues):
            cue = _normalise_cue(raw, position)
            if cue is not None and _finite(cue.start_s) is not None and _finite(cue.end_s) is not None:
                expected.append(cue)
        for position, want in enumerate(expected):
            index = want.index if isinstance(want.index, int) else position
            match = next((cue for cue in nonempty
                          if (cue.line_id is not None and cue.line_id == want.line_id)
                          or (cue.index is not None and cue.index == index)
                          or (cue.index is None and position < len(nonempty)
                              and nonempty[position] is cue)), None)
            if match is None:
                item = {"index": index, "reason": "missing_cue",
                        "expected": [round(want.start_s, 6), round(want.end_s, 6)],
                        "actual": None}
                incomplete.append(item)
                truncated.append(item)
                continue
            reasons = []
            if match.start_s > want.start_s + tolerance_s:
                reasons.append("starts_after_expected")
            if match.end_s < want.end_s - tolerance_s:
                reasons.append("ends_before_expected")
            if reasons:
                item = {"index": index, "reason": reasons[0], "reasons": reasons,
                        "expected": [round(want.start_s, 6), round(want.end_s, 6)],
                        "actual": [round(match.start_s, 6), round(match.end_s, 6)]}
                incomplete.append(item)
                truncated.append(item)

    problems = list(invalid) + list(incomplete)
    if speech_duration <= 0:
        reason = "NO_SPEECH_INTERVALS"
    elif ratio + 1e-9 < min_ratio:
        reason = "COVERAGE_BELOW_MINIMUM"
    elif problems:
        reason = "INCOMPLETE_CUES"
    else:
        reason = None
    ok = reason is None
    return {
        "schema": "contentops.subtitle-coverage/v1",
        "method": "interval_union_sweep_line/v1",
        "ok": ok,
        "reason": reason,
        "coverage_ratio": round(ratio, 6),
        "speech_duration_s": round(speech_duration, 6),
        "covered_duration_s": round(covered, 6),
        "min_ratio": min_ratio,
        "cue_count": len(normalised),
        "nonempty_cues": len(nonempty),
        "speech_intervals": [[round(s, 6), round(e, 6)] for s, e in speech],
        "cue_intervals": [[round(s, 6), round(e, 6)] for s, e in cue_union],
        "truncated_cues": truncated,
        "incomplete_cues": problems,
    }


def coverage_from_srt(srt_text: str, speech_intervals: Sequence[Sequence[float]], *,
                      expected_cues: Sequence[Any] | None = None,
                      min_ratio: float = DEFAULT_MIN_COVERAGE_RATIO,
                      tolerance_s: float = DEFAULT_TOLERANCE_SECONDS) -> dict:
    return subtitle_coverage(parse_srt(srt_text), speech_intervals,
                             expected_cues=expected_cues, min_ratio=min_ratio,
                             tolerance_s=tolerance_s)


# ---------------------------------------------------------------------------
# Burned-subtitle visibility (stroke structure, never brightness alone)
# ---------------------------------------------------------------------------


def subtitle_band_report(gray: bytes | bytearray | memoryview, width: int, height: int, *,
                         band_top: float = SUBTITLE_BAND_TOP, contrast: int = 32) -> dict:
    """Measure subtitle-like high-contrast stroke structure in the lower band.

    A uniform warm-white frame has zero adjacent-pixel contrast and therefore is
    never reported as carrying a caption, regardless of its mean brightness.
    """
    if width <= 0 or height <= 0 or not isinstance(gray, (bytes, bytearray, memoryview)):
        return {"visible": False, "ok": False, "reason": "invalid_luma",
                "method": "stroke_edge_density/v1"}
    data = bytes(gray)
    if len(data) < width * height:
        return {"visible": False, "ok": False, "reason": "short_luma",
                "method": "stroke_edge_density/v1"}
    top = min(height - 1, max(0, int(height * band_top)))
    band = data[top * width: width * height]
    total = len(band)
    edge_count = rows_with_edges = bright = dark = 0
    minimum = 255
    maximum = 0
    total_luma = 0
    min_x = width
    max_x = -1
    for row_offset in range(height - top):
        row = data[(top + row_offset) * width: (top + row_offset + 1) * width]
        row_min, row_max = min(row), max(row)
        if row_min < minimum:
            minimum = row_min
        if row_max > maximum:
            maximum = row_max
        total_luma += sum(row)
        bright += sum(1 for value in row if value > 200)
        dark += sum(1 for value in row if value < 60)
        row_edges = 0
        for x in range(1, width):
            if abs(row[x] - row[x - 1]) >= contrast:
                row_edges += 1
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
        edge_count += row_edges
        if row_edges >= 2:
            rows_with_edges += 1
    edge_density = edge_count / total if total else 0.0
    span_ratio = ((max_x - min_x + 1) / width) if max_x >= min_x else 0.0
    spread = maximum - minimum
    visible = bool(edge_density >= 0.0008 and rows_with_edges >= 3
                   and span_ratio >= 0.08 and spread >= 40)
    return {
        "visible": visible,
        "ok": visible,
        "method": "stroke_edge_density/v1",
        "edge_density": round(edge_density, 6),
        "rows_with_edges": rows_with_edges,
        "span_ratio": round(span_ratio, 4),
        "luma_spread": int(spread),
        "luma_mean": round(total_luma / total, 2) if total else 0.0,
        "bright_ratio": round(bright / total, 6) if total else 0.0,
        "dark_ratio": round(dark / total, 6) if total else 0.0,
        "band_top": band_top,
    }


def burned_subtitle_visible(gray: bytes | bytearray | memoryview, width: int, height: int,
                            *, band_top: float = SUBTITLE_BAND_TOP) -> bool:
    return bool(subtitle_band_report(gray, width, height, band_top=band_top)["visible"])


# ---------------------------------------------------------------------------
# HUD safe-zone profiles (normalized 0..1 hypotheses, origin top-left)
# ---------------------------------------------------------------------------

def _rect(x0: float, y0: float, x1: float, y1: float) -> list[list[float]]:
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _profile(key: str, orientation: str, regions: list[tuple[str, list[list[float]]]]) -> dict:
    return {
        "profile": key,
        "orientation": orientation,
        "profile_status": HUD_PROFILE_STATUS,
        "coordinate_space": "normalized 0..1, origin top-left",
        "notes": ("hypothesized platform HUD keep-out geometry; device-measure before "
                  "treating it as authoritative"),
        "forbidden_regions": [
            {"name": name, "polygon": polygon} for name, polygon in regions
        ],
    }


HUD_PROFILES: dict[str, dict] = {
    "douyin": _profile("douyin", "vertical", [
        ("top_navigation", _rect(0.0, 0.0, 1.0, 0.09)),
        ("right_interaction_rail", _rect(0.88, 0.42, 1.0, 0.96)),
        ("bottom_caption_bar", _rect(0.0, 0.86, 1.0, 1.0)),
    ]),
    "shipinhao": _profile("shipinhao", "vertical", [
        ("top_navigation", _rect(0.0, 0.0, 1.0, 0.08)),
        ("right_interaction_rail", _rect(0.86, 0.45, 1.0, 0.95)),
        ("bottom_caption_bar", _rect(0.0, 0.88, 1.0, 1.0)),
    ]),
    "xiaohongshu_video": _profile("xiaohongshu_video", "vertical", [
        ("top_navigation", _rect(0.0, 0.0, 1.0, 0.08)),
        ("right_interaction_rail", _rect(0.85, 0.45, 1.0, 0.95)),
        ("bottom_caption_bar", _rect(0.0, 0.87, 1.0, 1.0)),
    ]),
    "bilibili_vertical": _profile("bilibili_vertical", "vertical", [
        ("top_navigation", _rect(0.0, 0.0, 1.0, 0.08)),
        ("right_interaction_rail", _rect(0.88, 0.50, 1.0, 0.95)),
        ("bottom_controls", _rect(0.0, 0.88, 1.0, 1.0)),
    ]),
    "bilibili_horizontal": _profile("bilibili_horizontal", "horizontal", [
        ("top_navigation", _rect(0.0, 0.0, 1.0, 0.06)),
        ("right_interaction_rail", _rect(0.94, 0.55, 1.0, 0.92)),
        ("bottom_controls", _rect(0.0, 0.92, 1.0, 1.0)),
    ]),
    "kuaishou": _profile("kuaishou", "vertical", [
        ("top_navigation", _rect(0.0, 0.0, 1.0, 0.08)),
        ("right_interaction_rail", _rect(0.86, 0.42, 1.0, 0.95)),
        ("bottom_caption_bar", _rect(0.0, 0.86, 1.0, 1.0)),
    ]),
    "youtube": _profile("youtube", "vertical", [
        ("top_navigation", _rect(0.0, 0.0, 1.0, 0.06)),
        ("right_interaction_rail", _rect(0.90, 0.50, 1.0, 0.95)),
        ("bottom_caption_bar", _rect(0.0, 0.90, 1.0, 1.0)),
    ]),
}
HUD_SAFE_ZONE_PROFILES = HUD_PROFILES


def _point_in_polygon(px: float, py: float, polygon: Sequence[Sequence[float]]) -> bool:
    inside = False
    count = len(polygon)
    j = count - 1
    for i in range(count):
        xi, yi = polygon[i][0], polygon[i][1]
        xj, yj = polygon[j][0], polygon[j][1]
        if ((yi > py) != (yj > py)) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _point_on_segment(px: float, py: float, a: Sequence[float], b: Sequence[float],
                      eps: float = 1e-12) -> bool:
    cross = (b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])
    if abs(cross) > eps:
        return False
    return (min(a[0], b[0]) - eps <= px <= max(a[0], b[0]) + eps
            and min(a[1], b[1]) - eps <= py <= max(a[1], b[1]) + eps)


def _segments_intersect(p1: Sequence[float], p2: Sequence[float],
                        q1: Sequence[float], q2: Sequence[float]) -> bool:
    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    o1, o2 = orient(p1, p2, q1), orient(p1, p2, q2)
    o3, o4 = orient(q1, q2, p1), orient(q1, q2, p2)
    if (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0) and o1 and o2 and o3 and o4:
        return True
    for point, a, b in ((q1, p1, p2), (q2, p1, p2), (p1, q1, q2), (p2, q1, q2)):
        if _point_on_segment(point[0], point[1], a, b):
            return True
    return False


def polygons_intersect(poly_a: Sequence[Sequence[float]],
                       poly_b: Sequence[Sequence[float]]) -> bool:
    """True when two simple polygons share any point (including touching edges)."""
    for point in poly_a:
        if _point_in_polygon(point[0], point[1], poly_b) or _point_on_segment(
                point[0], point[1], poly_b[0], poly_b[1]) or any(
                _point_on_segment(point[0], point[1], poly_b[k], poly_b[(k + 1) % len(poly_b)])
                for k in range(len(poly_b))):
            return True
    for point in poly_b:
        if _point_in_polygon(point[0], point[1], poly_a) or any(
                _point_on_segment(point[0], point[1], poly_a[k], poly_a[(k + 1) % len(poly_a)])
                for k in range(len(poly_a))):
            return True
    for i in range(len(poly_a)):
        for j in range(len(poly_b)):
            if _segments_intersect(poly_a[i], poly_a[(i + 1) % len(poly_a)],
                                   poly_b[j], poly_b[(j + 1) % len(poly_b)]):
                return True
    return False


def _normalise_box(value: Any) -> tuple[float, float, float, float]:
    if isinstance(value, dict):
        if "box" in value:
            return _normalise_box(value["box"])
        if all(key in value for key in ("x", "y", "w", "h")):
            x = _finite(value["x"])
            y = _finite(value["y"])
            w = _finite(value["w"])
            h = _finite(value["h"])
            if None in (x, y, w, h) or w <= 0 or h <= 0:
                raise ValueError("INVALID_HUD_BOX")
            return (x, y, x + w, y + h)
        if all(key in value for key in ("x0", "y0", "x1", "y1")):
            return _normalise_box([value["x0"], value["y0"], value["x1"], value["y1"]])
        raise ValueError("INVALID_HUD_BOX")
    if isinstance(value, (list, tuple)) and len(value) == 4:
        numbers = [_finite(item) for item in value]
        if any(item is None for item in numbers):
            raise ValueError("INVALID_HUD_BOX")
        x0, y0, x1, y1 = numbers
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        if x1 - x0 <= 0 or y1 - y0 <= 0:
            raise ValueError("INVALID_HUD_BOX")
        return (x0, y0, x1, y1)
    raise ValueError("INVALID_HUD_BOX")


def check_hud_collisions(platform: str, boxes: Sequence[Any]) -> dict:
    """Check normalized caption bounding boxes against a platform HUD hypothesis."""
    key = str(platform or "").strip().lower()
    profile = HUD_PROFILES.get(key)
    if profile is None:
        return {
            "schema": "contentops.hud-safe-zone/v1",
            "platform": key or None,
            "profile_status": None,
            "code": "UNKNOWN_HUD_PROFILE",
            "safe": False,
            "ok": False,
            "collisions": [],
            "boxes_checked": 0,
        }
    collisions: list[dict] = []
    checked = 0
    for position, raw in enumerate(boxes):
        try:
            x0, y0, x1, y1 = _normalise_box(raw)
        except ValueError:
            collisions.append({"cue_id": position, "region": "INVALID_BOX",
                               "reason": "INVALID_HUD_BOX"})
            continue
        checked += 1
        cue_id = raw.get("cue_id", raw.get("id", f"box-{position}")) if isinstance(raw, dict) else position
        box_polygon = _rect(x0, y0, x1, y1)
        for region in profile["forbidden_regions"]:
            if polygons_intersect(box_polygon, region["polygon"]):
                collisions.append({
                    "cue_id": cue_id,
                    "region": region["name"],
                    "box": [round(x0, 6), round(y0, 6), round(x1, 6), round(y1, 6)],
                    "region_polygon": region["polygon"],
                })
    safe = not collisions
    return {
        "schema": "contentops.hud-safe-zone/v1",
        "platform": key,
        "profile_status": profile["profile_status"],
        "safe": safe,
        "ok": safe,
        "code": None if safe else "HUD_SAFE_ZONE_COLLISION",
        "collisions": collisions,
        "boxes_checked": checked,
        "coordinate_space": profile["coordinate_space"],
    }


# ---------------------------------------------------------------------------
# ASS caption geometry
# ---------------------------------------------------------------------------


def _parse_ass_time(value: str) -> float | None:
    match = _ASS_TIME.match(value.strip())
    if not match:
        return None
    fraction = match.group(4)
    seconds = int(match.group(1)) * 3600 + int(match.group(2)) * 60 + int(match.group(3))
    return seconds + int(fraction) / (10 ** len(fraction))


def _text_advance_em(text: str) -> float:
    import unicodedata
    advance = 0.0
    for char in text:
        if (unicodedata.east_asian_width(char) in {"W", "F", "A"}
                or ord(char) > 0x2E80 or char in "WM@#"):
            advance += 1.0
        else:
            advance += 0.6
    return advance


def caption_boxes_from_ass(ass_text: str, width: int, height: int) -> list[dict]:
    """Estimate normalized caption boxes from ASS styles and dialogue events.

    Coordinates are normalized against PlayResX/PlayResY when declared; the
    supplied output width/height are the fallback coordinate space.
    """
    play_w = float(width)
    play_h = float(height)
    styles: dict[str, dict] = {}
    dialogue_format: list[str] | None = None
    style_format: list[str] | None = None
    boxes: list[dict] = []

    def fields(line: str, prefix: str) -> list[str]:
        return [part.strip() for part in line[len(prefix):].split(",")]

    section = ""
    for raw in (ass_text or "").replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line.strip("[]").strip().lower()
            continue
        if line.startswith("PlayResX:"):
            try:
                play_w = float(line.split(":", 1)[1].strip())
            except ValueError:
                pass
        elif line.startswith("PlayResY:"):
            try:
                play_h = float(line.split(":", 1)[1].strip())
            except ValueError:
                pass
        elif line.startswith("Format:"):
            if section == "v4+ styles":
                style_format = fields(line, "Format:")
            elif section == "events":
                dialogue_format = fields(line, "Format:")
        elif line.startswith("Style:"):
            parts = fields(line, "Style:")
            if style_format and len(parts) == len(style_format):
                row = dict(zip(style_format, parts))
            elif len(parts) >= 22:
                row = {"Name": parts[0], "Fontsize": parts[2], "Outline": parts[16],
                       "Alignment": parts[18], "MarginL": parts[19],
                       "MarginR": parts[20], "MarginV": parts[21]}
            else:
                continue
            try:
                styles[row.get("Name", "Default")] = {
                    "fontsize": max(1.0, float(row.get("Fontsize", 48))),
                    "outline": max(0.0, float(row.get("Outline", 0) or 0)),
                    "alignment": int(float(row.get("Alignment", 2))),
                    "margin_l": max(0.0, float(row.get("MarginL", 0) or 0)),
                    "margin_r": max(0.0, float(row.get("MarginR", 0) or 0)),
                    "margin_v": max(0.0, float(row.get("MarginV", 0) or 0)),
                }
            except (TypeError, ValueError):
                continue
        elif line.startswith("Dialogue:"):
            parts = fields(line, "Dialogue:")
            if dialogue_format and len(parts) >= len(dialogue_format):
                row = dict(zip(dialogue_format, parts))
            elif len(parts) >= 10:
                row = {"Layer": parts[0], "Start": parts[1], "End": parts[2],
                       "Style": parts[3], "Text": ",".join(parts[9:])}
            else:
                continue
            text = re.sub(r"\{[^}]*\}", "", row.get("Text", ""))
            text = text.replace("\\N", "\n").replace("\\n", "\n").strip()
            if not text:
                continue
            style = styles.get(row.get("Style", "Default"), styles.get("Default"))
            if style is None:
                style = {"fontsize": 48.0, "outline": 0.0, "alignment": 2,
                         "margin_l": 0.0, "margin_r": 0.0, "margin_v": 0.0}
            lines = [part for part in text.split("\n") if part.strip()] or [text]
            font = style["fontsize"]
            available = max(1.0, play_w - style["margin_l"] - style["margin_r"])
            widest = max(_text_advance_em(part) * font for part in lines)
            box_w = min(available, widest + 2 * style["outline"])
            box_h = len(lines) * font * 1.2 + 2 * style["outline"]
            alignment = style["alignment"] if 1 <= style["alignment"] <= 9 else 2
            column = (alignment - 1) % 3
            row_band = (alignment - 1) // 3
            if column == 0:
                x0 = style["margin_l"]
            elif column == 2:
                x0 = play_w - style["margin_r"] - box_w
            else:
                x0 = (play_w - box_w) / 2.0
            if row_band == 2:
                y0 = style["margin_v"]
            elif row_band == 1:
                y0 = (play_h - box_h) / 2.0
            else:
                y0 = play_h - style["margin_v"] - box_h
            x0 = max(0.0, min(play_w, x0))
            y0 = max(0.0, min(play_h, y0))
            x1 = max(0.0, min(play_w, x0 + box_w))
            y1 = max(0.0, min(play_h, y0 + box_h))
            if x1 <= x0 or y1 <= y0:
                continue
            start = _parse_ass_time(row.get("Start", ""))
            end = _parse_ass_time(row.get("End", ""))
            normalised = [round(x0 / play_w, 6), round(y0 / play_h, 6),
                          round(x1 / play_w, 6), round(y1 / play_h, 6)]
            boxes.append({
                "cue_id": row.get("Name") or f"dialogue-{len(boxes) + 1}",
                "start_s": start,
                "end_s": end,
                "text": text,
                "style": row.get("Style", "Default"),
                "x0": normalised[0], "y0": normalised[1],
                "x1": normalised[2], "y1": normalised[3],
                "box": normalised,
            })
    return boxes
